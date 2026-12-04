"""jr/key_proxy.py — the only process that holds the OpenAI key (SPEC-model-providers.md rule 5, amended 2026-11-30).

It listens on 127.0.0.1, adds the Authorization header, forwards only POST /v1/responses and GET /v1/models to one
fixed upstream, refuses any other path or an absolute-form target (another host), and stops at a daily request cap.
"""
from __future__ import annotations

import http.client
import http.server
import json
import threading
from datetime import datetime, timezone

import pytest

import key_proxy as kp

KEY = "sk-test-" + "k" * 40


class _Upstream(http.server.BaseHTTPRequestHandler):
    seen: list = []

    def _answer(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        type(self).seen.append({"method": self.command, "path": self.path, "auth": self.headers.get("Authorization"),
                                "body": body, "headers": dict(self.headers)})
        out = json.dumps({"ok": True, "path": self.path}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    do_GET = do_POST = do_DELETE = _answer

    def log_message(self, *a):
        pass


def _serve(handler_cls):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture
def proxy(tmp_path):
    _Upstream.seen = []
    up = _serve(_Upstream)
    cap = kp.DayCap(tmp_path / "cap.json", limit=3, now=lambda: datetime(2026, 11, 30, 12, tzinfo=timezone.utc))
    srv = kp.make_server("127.0.0.1", 0, key=KEY, cap=cap, upstream=f"http://127.0.0.1:{up.server_address[1]}")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv, cap
    srv.shutdown()
    up.shutdown()


def _req(srv, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
    c.request(method, path, body=body, headers=headers or {})
    r = c.getresponse()
    return r.status, r.read()


def test_an_allowed_call_is_forwarded_with_the_key_the_client_never_had(proxy):
    srv, _ = proxy
    status, body = _req(srv, "POST", "/v1/responses", body=b'{"model":"m"}',
                        headers={"Content-Type": "application/json", "Authorization": "Bearer via-proxy"})
    assert status == 200 and json.loads(body)["path"] == "/v1/responses"
    assert _Upstream.seen[0]["auth"] == f"Bearer {KEY}"            # the client's own header is replaced
    assert _Upstream.seen[0]["body"] == b'{"model":"m"}'
    assert KEY.encode() not in body


def test_models_is_allowed_too(proxy):
    srv, _ = proxy
    assert _req(srv, "GET", "/v1/models")[0] == 200


@pytest.mark.parametrize("method,path", [("POST", "/v1/files"), ("GET", "/v1/responses"), ("DELETE", "/v1/models"),
                                         ("POST", "/v1/responses/../files"), ("POST", "/v1/responses?x=1"),
                                         ("GET", "/"), ("POST", "/v1/chat/completions")])
def test_any_other_path_or_method_is_refused_and_never_reaches_upstream(proxy, method, path):
    srv, _ = proxy
    status, body = _req(srv, method, path, body=b"{}")
    assert status == 403 and _Upstream.seen == []
    assert KEY.encode() not in body


def test_an_absolute_form_target_for_another_host_is_refused(proxy):
    srv, _ = proxy
    status, _ = _req(srv, "POST", "http://evil.example/v1/responses", body=b"{}")
    assert status == 403 and _Upstream.seen == []


def test_the_daily_cap_stops_forwarding_and_survives_a_restart(proxy, tmp_path):
    srv, cap = proxy
    assert [_req(srv, "GET", "/v1/models")[0] for _ in range(4)] == [200, 200, 200, 429]
    assert len(_Upstream.seen) == 3
    again = kp.DayCap(tmp_path / "cap.json", limit=3, now=lambda: datetime(2026, 11, 30, 23, tzinfo=timezone.utc))
    assert again.take() is False                                    # same UTC day, from the file
    tomorrow = kp.DayCap(tmp_path / "cap.json", limit=3, now=lambda: datetime(2026, 12, 1, 0, tzinfo=timezone.utc))
    assert tomorrow.take() is True


def test_an_unreadable_cap_file_refuses_rather_than_resetting(tmp_path):
    (tmp_path / "cap.json").write_text("{not json")
    cap = kp.DayCap(tmp_path / "cap.json", limit=3, now=lambda: datetime(2026, 11, 30, tzinfo=timezone.utc))
    assert cap.take() is False


def test_the_proxy_refuses_to_start_without_a_key_or_on_a_non_loopback_address(tmp_path, capsys):
    assert kp.main(["--state", str(tmp_path / "c.json"), "--max-per-day", "5"], env={}) == 2
    assert "OPENAI_API_KEY" in capsys.readouterr().err
    assert kp.main(["--host", "0.0.0.0", "--state", str(tmp_path / "c.json"), "--max-per-day", "5"],
                   env={"OPENAI_API_KEY": KEY}) == 2


def test_the_cap_defaults_to_the_policy_file():
    assert kp.policy_cap() == json.loads((kp.REPO / "jr" / "providers.json").read_text())["max_proxy_requests_per_day"]


def test_the_upstream_is_fixed_to_openai():
    assert kp.UPSTREAM == "https://api.openai.com"
    assert kp.ALLOWED == {("POST", "/v1/responses"), ("GET", "/v1/models")}
