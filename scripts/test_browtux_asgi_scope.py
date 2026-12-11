"""The Python API's browtux middleware sends only state-changing requests to the decision service (2026-12-11).

A check costs the defender's Redis one EVAL plus each redis.call inside it (Upstash billing), about 11 commands. Guarding
every read of the public API in observe mode spent a shared free 500k/month store in days while blocking nothing. The
rule mirrors apps/web/lib/browtux.ts isStateChangingRequest: any method but GET/HEAD/OPTIONS, plus /api/newsletter*.
"""
from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parent.parent / "apps" / "web" / "api" / "_browtux_guard.py"
spec = importlib.util.spec_from_file_location("browtux_guard_under_test", GUARD)
bg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bg)


class FakeGuard:
    def __init__(self):
        self.calls = []

    async def inspect(self, **kw):
        self.calls.append((kw["method"], kw["path"]))
        return None, None


def _run(method, path):
    seen, guard = [], FakeGuard()

    async def app(scope, receive, send):
        seen.append(scope["path"])

    mw = bg.BrowtuxASGIMiddleware(app, guard=guard)
    scope = {"type": "http", "method": method, "path": path, "raw_path": path.encode(), "headers": [(b"host", b"site.example")],
             "scheme": "https", "server": ("site.example", 443)}
    asyncio.run(mw(scope, None, None))
    return guard.calls, seen


@pytest.mark.parametrize("method, path", [("GET", "/api/parts/m5stick-s3"), ("HEAD", "/api/health"), ("OPTIONS", "/api/wizard"),
                                          ("get", "/api/search")])
def test_a_read_never_reaches_the_decision_service(method, path):
    calls, seen = _run(method, path)
    assert calls == [] and seen == [path]


@pytest.mark.parametrize("method, path", [("POST", "/api/wizard"), ("POST", "/api/intent"), ("DELETE", "/api/x"), ("PURGE", "/api/x"),
                                          ("GET", "/api/newsletter/confirm"), ("GET", "/API/Newsletter/confirm"),
                                          ("GET", "/api/newsletter%2Fconfirm"), ("GET", "/%61pi/newsletter/confirm")])
def test_a_state_changing_request_is_still_inspected(method, path):
    calls, seen = _run(method, path)
    assert calls == [(method.upper(), path)] and seen == [path]


@pytest.mark.parametrize("method, path, expected", [
    ("GET", "/", False), ("POST", "/", True), ("GET", "/api/newsletter", True), ("GET", "/api/newsletterish", False),
    ("GET", "/%61pi/newsletter/confirm", True), ("GET", "/api/%E0%A4%A", True),
])
def test_the_rule_matches_the_typescript_one(method, path, expected):
    assert bg.is_state_changing_request(method, path) is expected
