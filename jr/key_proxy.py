"""EspAtlas Jr — the OpenAI key proxy (jr/key_proxy.py; SPEC-model-providers.md rule 5, amended 2026-11-30).

The ONLY process that holds the OpenAI key. It runs as a separate key user (never the user that runs agents, tests or
PR code), listens on 127.0.0.1, and for each request:
  - refuses anything but POST /v1/responses and GET /v1/models (exact paths, no query), and any absolute-form target
    (a request aimed at another host);
  - refuses once the UTC day's request cap is spent (429), the count kept in a file that survives a restart;
  - forwards to the one fixed upstream, https://api.openai.com, with a fresh header set: its own Authorization,
    the client's Content-Type and Accept, nothing else of the client's.
It never logs a header or a body. The agents and their tools reach OpenAI with `base_url=http://127.0.0.1:<port>/v1`
and a dummy key; none of them can read this process's environment or its env file.

    OPENAI_API_KEY=… python3 -I jr/key_proxy.py --port 18765 --state <key user's state dir>/proxy-cap.json

Run it from main's code (on Actions: from the jr-trusted tag), never from a PR or work branch: a PR's copy could
be edited to leak the key.
"""
from __future__ import annotations

import argparse
import http.server
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
UPSTREAM = "https://api.openai.com"
ALLOWED = {("POST", "/v1/responses"), ("GET", "/v1/models")}
MAX_BODY = 8 * 1024 * 1024
UPSTREAM_TIMEOUT = 600
LOOPBACK = ("127.0.0.1", "::1", "localhost")


def policy_cap(path: Path | None = None) -> int:
    """The day cap the committed policy sets (jr/providers.json `max_proxy_requests_per_day`)."""
    doc = json.loads((path or REPO / "jr" / "providers.json").read_text(encoding="utf-8"))
    cap = doc.get("max_proxy_requests_per_day")
    if not isinstance(cap, int) or isinstance(cap, bool) or cap < 0:
        raise ValueError("max_proxy_requests_per_day must be a non-negative integer")
    return cap


class DayCap:
    """At most `limit` forwarded requests per UTC day, counted in `path`. An unreadable file refuses (never resets)."""

    def __init__(self, path: Path, limit: int, now=None):
        self.path, self.limit = Path(path), limit
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.lock = threading.Lock()

    def take(self) -> bool:
        with self.lock:
            day = self.now().astimezone(timezone.utc).date().isoformat()
            try:
                doc = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
            except (OSError, ValueError):
                return False
            if not isinstance(doc, dict):
                return False
            count = doc.get("count") if doc.get("day") == day else 0
            if not isinstance(count, int) or count >= self.limit:
                return False
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"day": day, "count": count + 1}), encoding="utf-8")
            os.replace(tmp, self.path)
            return True


def make_handler(key: str, cap: DayCap, upstream: str = UPSTREAM, opener=urllib.request.urlopen):
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "jr-key-proxy"
        sys_version = ""

        def _reply(self, status: int, body: bytes, ctype: str = "application/json") -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _refuse(self, status: int, why: str) -> None:
            n = int(self.headers.get("Content-Length") or 0)
            if 0 < n <= MAX_BODY:
                self.rfile.read(n)                      # drain, so the connection stays sane
            self._reply(status, json.dumps({"error": {"message": f"key proxy: {why}"}}).encode())

        def _forward(self) -> None:
            if (self.command, self.path) not in ALLOWED:  # exact: no query, no `..`, no absolute-form target
                return self._refuse(403, "path not allowed")
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                return self._refuse(413, "body too large")
            body = self.rfile.read(n) if n else None
            if not cap.take():
                return self._reply(429, json.dumps({"error": {"message": "key proxy: daily request cap reached"}}).encode())
            headers = {"Authorization": f"Bearer {key}", "User-Agent": "espatlas-jr-key-proxy"}
            for h in ("Content-Type", "Accept"):
                if self.headers.get(h):
                    headers[h] = self.headers[h]
            req = urllib.request.Request(upstream + self.path, data=body, method=self.command, headers=headers)
            try:
                with opener(req, timeout=UPSTREAM_TIMEOUT) as r:
                    self._reply(r.status, r.read(), r.headers.get("Content-Type") or "application/json")
            except urllib.error.HTTPError as e:
                self._reply(e.code, e.read() or b"{}", e.headers.get("Content-Type") or "application/json")
            except (urllib.error.URLError, TimeoutError, OSError):
                self._reply(502, json.dumps({"error": {"message": "key proxy: upstream unreachable"}}).encode())

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _forward

        def log_message(self, fmt, *args):            # method and path only: never a header or a body
            sys.stderr.write(f"key-proxy {self.command} {self.path[:80]}\n")

    return Handler


def make_server(host: str, port: int, *, key: str, cap: DayCap, upstream: str = UPSTREAM):
    return http.server.ThreadingHTTPServer((host, port), make_handler(key, cap, upstream))


def main(argv=None, env=None) -> int:
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=18765)
    ap.add_argument("--state", type=Path, required=True, help="the day-cap file (in the key user's own state dir)")
    ap.add_argument("--max-per-day", type=int, default=None, help="default: jr/providers.json max_proxy_requests_per_day")
    a = ap.parse_args(argv)
    key = env.get("OPENAI_API_KEY") or ""
    if not key:
        print("key-proxy: OPENAI_API_KEY is not set in this process's environment", file=sys.stderr)
        return 2
    if a.host not in LOOPBACK:
        print(f"key-proxy: refusing to listen on {a.host}: loopback only", file=sys.stderr)
        return 2
    cap = DayCap(a.state, a.max_per_day if a.max_per_day is not None else policy_cap())
    srv = make_server(a.host, a.port, key=key, cap=cap)
    print(f"key-proxy: listening on {a.host}:{srv.server_address[1]}, cap {cap.limit}/day", file=sys.stderr, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
