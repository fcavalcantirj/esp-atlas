"""Google Trends answers 429 to the runner's first call and accepts a retry a minute later (measured 2026-12-04).
fetch_trends_checked retries a 429, never another failure, and says why it is empty; demand snapshots record it."""
import json

import pandas as pd

import analytics_cross as ac
import demand


class FakeClient:
    def __init__(self, outcomes):
        self.outcomes = outcomes

    def build_payload(self, terms, timeframe):
        self.terms = terms

    def interest_over_time(self):
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def frame(term, value):
    return pd.DataFrame({term: [value - 5, value], "isPartial": [False, False]})


def test_a_429_is_retried_after_the_wait_and_then_succeeds():
    outcomes = [RuntimeError("The request failed: Google returned a response with code 429"), frame("esp32 c6", 40)]
    slept = []
    scores, error = ac.fetch_trends_checked(["esp32 c6"], sleep=slept.append, client_factory=lambda: FakeClient(outcomes))
    assert scores == {"esp32 c6": 40} and error is None
    assert slept == [ac.TRENDS_RETRY_WAIT_S]


def test_another_failure_is_not_retried_and_is_named():
    slept = []
    scores, error = ac.fetch_trends_checked(["x"], sleep=slept.append,
                                            client_factory=lambda: FakeClient([ValueError("bad payload")]))
    assert scores == {} and error == "ValueError: bad payload" and slept == []


def test_a_persistent_429_gives_up_after_the_retries_and_says_so():
    outcomes = [RuntimeError("code 429")] * (ac.TRENDS_RETRIES + 1)
    slept = []
    scores, error = ac.fetch_trends_checked(["x"], sleep=slept.append, client_factory=lambda: FakeClient(list(outcomes)))
    assert scores == {} and "429" in error and len(slept) == ac.TRENDS_RETRIES


def test_the_snapshot_records_whether_trends_was_read(tmp_path):
    demand.write_snapshot([], False, {"start": "a", "end": "b"}, "2026-12-04", tmp_path, trends_error="RuntimeError: code 429")
    snap = json.loads((tmp_path / "2026-12-04.json").read_text())
    assert snap["trends_ok"] is False and "429" in snap["trends_error"]
    demand.write_snapshot([], False, {"start": "a", "end": "b"}, "2026-12-05", tmp_path)
    assert json.loads((tmp_path / "2026-12-05.json").read_text())["trends_ok"] is True
