"""scripts/check_sources_live.py — `status_verdict` is the one status rule: check_url applies it, and the dead-source
closure (jr/demand_closure.py) judges a getter's status by it. Offline: a fake client answers status codes."""
from __future__ import annotations

from types import SimpleNamespace

import check_sources_live as csl


class Client:
    def __init__(self, code):
        self.code, self.calls = code, 0

    def get(self, url, follow_redirects=False):
        self.calls += 1
        return SimpleNamespace(status_code=self.code, headers={})


def test_status_verdict_is_the_scripts_status_sets():
    assert {c: csl.status_verdict(c) for c in (200, 301, 302, 403)} == dict.fromkeys((200, 301, 302, 403), "ALIVE")
    assert {c: csl.status_verdict(c) for c in (404, 410)} == dict.fromkeys((404, 410), "DEAD")
    for code in (429, 500, 502, 503, 504, 307, 308, 401, 418):
        assert csl.status_verdict(code) == "INCONCLUSIVE", code      # declined or unexpected: never DEAD


def test_check_url_answers_exactly_what_status_verdict_says():
    for code in (200, 301, 302, 403, 404, 410, 429, 503, 307, 401):
        client = Client(code)
        status, detail = csl.check_url(client, "https://example.com/x", sleep=lambda s: None)
        assert status == csl.status_verdict(code) and detail == f"HTTP {code}", code
        assert client.calls == (csl.MAX_RETRIES if code in csl.INCONCLUSIVE_STATUS_CODES else 1), code
