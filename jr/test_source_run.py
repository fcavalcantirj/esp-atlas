"""jr/source_run.py — the daily dead-source report (SPEC-demand-work-consumer.md "Dead-source work"): every cited
sources[].url checked by scripts/check_sources_live.check_url's own rule; a url is listed for work only when it was
DEAD in this run AND in the previous committed report; INCONCLUSIVE is never listed; an incomplete run starts no
work. Offline: the HTTP client is a fake that answers status codes, sleeps are no-ops."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx

import check_sources_live
import source_run

NOW = datetime(2026, 12, 12, 11, 15, tzinfo=timezone.utc)
NEXT = datetime(2026, 12, 13, 11, 15, tzinfo=timezone.utc)
PAGE = "https://docs.waveshare.com/ESP32-S3-RLCD-4.2"
ASSET = "https://docs.waveshare.com/assets/images/ESP32-S3-RLCD-4.2-IntfIntro-e8c3.webp"
SHOP = "https://www.waveshare.com/esp32-s3-rlcd-4.2.htm"
OTHER = "https://www.waveshare.com/esp32-s3-touch-lcd-3.49.htm"
REC = "data/boards/waveshare/waveshare-esp32-s3-rlcd-42/board.md"
REC2 = "data/boards/waveshare/waveshare-esp32-s3-touch-lcd-349/board.md"


def board(bid, sources):
    rows = "".join(f"- field: '{f}'\n  url: {u}\n  verified: '2026-09-30'\n" for f, u in sources)
    return f"---\nid: {bid}\ntype: board\nbrand: waveshare\nname: {bid}\nsoc: esp32-s3\nsources:\n{rows}---\n\nBody.\n"


def worktree(tmp_path, *, second_cites_asset=False):
    one = tmp_path / REC
    one.parent.mkdir(parents=True)
    one.write_text(board("waveshare-esp32-s3-rlcd-42", [("*", SHOP), ("getting_started", PAGE), ("images.pinout", ASSET)]))
    two = tmp_path / REC2
    two.parent.mkdir(parents=True)
    two.write_text(board("waveshare-esp32-s3-touch-lcd-349",
                         [("*", OTHER)] + ([("images.pinout", ASSET)] if second_cites_asset else [])))
    (tmp_path / "docs" / "demand").mkdir(parents=True)
    return tmp_path


class Client:
    """httpx.Client's .get as check_url calls it: a status code per url (200 by default), or an exception."""
    def __init__(self, codes=None):
        self.codes, self.calls = dict(codes or {}), []

    def get(self, url, follow_redirects=False):
        self.calls.append((url, follow_redirects))
        code = self.codes.get(url, 200)
        if isinstance(code, BaseException):
            raise code
        return SimpleNamespace(status_code=code, headers={})


def refresh(wt, client, now=NOW, **kw):
    return source_run.refresh_worktree(wt, now=now, client=client, sleep=lambda s: None, **kw)


def report(wt):
    return json.loads((wt / source_run.STATE_PATH).read_text())


# --- the two-run rule -----------------------------------------------------------------------------------------

def test_a_url_dead_in_one_run_is_remembered_but_not_listed(tmp_path):
    wt = worktree(tmp_path)
    res = refresh(wt, Client({ASSET: 404}))
    assert res.status == "updated" and res.changed_paths == (source_run.STATE_PATH,) and res.complete
    doc = report(wt)
    assert doc["version"] == 1 and doc["date"] == "2026-12-12" and doc["complete"] is True
    assert doc["dead"] == [{"url": ASSET, "detail": "HTTP 404", "records": [REC]}]
    assert doc["records"] == []                                       # one run is no evidence of a dead link
    assert doc["counts"]["urls"] == 4 and doc["counts"]["dead"] == 1 and doc["counts"]["listed"] == 0


def test_a_url_dead_in_two_consecutive_runs_is_listed_with_its_field_and_status(tmp_path):
    wt = worktree(tmp_path)
    refresh(wt, Client({ASSET: 404}))
    res = refresh(wt, Client({ASSET: 404}), now=NEXT)
    assert res.status == "updated" and res.complete
    doc = report(wt)
    assert doc["date"] == "2026-12-13"
    assert doc["records"] == [{"record": REC, "id": "waveshare-esp32-s3-rlcd-42",
                               "dead": [{"field": "images.pinout", "url": ASSET, "detail": "HTTP 404"}]}]
    assert doc["counts"]["listed"] == 1 and doc["counts"]["records"] == 1


def test_every_record_citing_a_twice_dead_url_is_listed(tmp_path):
    wt = worktree(tmp_path, second_cites_asset=True)
    refresh(wt, Client({ASSET: 410}))
    refresh(wt, Client({ASSET: 410}), now=NEXT)
    assert [r["record"] for r in report(wt)["records"]] == [REC, REC2]


def test_a_url_that_answers_in_between_starts_over(tmp_path):
    wt = worktree(tmp_path)
    refresh(wt, Client({ASSET: 404}))
    refresh(wt, Client({}), now=NEXT)                                 # alive again: the memory is cleared
    assert report(wt)["dead"] == [] and report(wt)["records"] == []
    refresh(wt, Client({ASSET: 404}), now=datetime(2026, 12, 14, 11, 15, tzinfo=timezone.utc))
    assert report(wt)["records"] == []                                # dead again, but only once in a row


def test_an_unreadable_previous_report_confirms_nothing(tmp_path):
    wt = worktree(tmp_path)
    (wt / source_run.STATE_PATH).write_text("{not json")
    refresh(wt, Client({ASSET: 404}))
    assert report(wt)["records"] == [] and [d["url"] for d in report(wt)["dead"]] == [ASSET]


# --- INCONCLUSIVE is never listed; an incomplete run starts no work ---------------------------------------------

def test_inconclusive_is_never_listed_neither_as_dead_nor_for_work(tmp_path):
    wt = worktree(tmp_path)
    refresh(wt, Client({ASSET: 503}))                                  # a 5xx after the script's retries
    refresh(wt, Client({ASSET: httpx.ConnectTimeout("slow")}), now=NEXT)   # a timeout
    doc = report(wt)
    assert doc["dead"] == [] and doc["records"] == [] and doc["complete"] is True
    assert doc["counts"]["inconclusive"] == 1 and "inconclusive" not in doc   # counted, never listed


def test_more_than_a_quarter_inconclusive_is_network_trouble_and_incomplete(tmp_path):
    wt = worktree(tmp_path)
    refresh(wt, Client({ASSET: 404}))
    res = refresh(wt, Client({ASSET: 404, PAGE: 503, SHOP: 503}), now=NEXT)   # 2 of 4 inconclusive
    assert res.complete is False and report(wt)["complete"] is False
    assert report(wt)["records"] == [{"record": REC, "id": "waveshare-esp32-s3-rlcd-42",
                                      "dead": [{"field": "images.pinout", "url": ASSET, "detail": "HTTP 404"}]}]


def test_a_budget_that_runs_out_is_incomplete(tmp_path):
    wt = worktree(tmp_path)
    ticks = iter([0.0] + [1000.0] * 50)
    res = refresh(wt, Client({ASSET: 404}), clock=lambda: next(ticks), budget_seconds=10.0)
    assert res.status == "updated" and res.complete is False and report(wt)["complete"] is False


# --- landing discipline ----------------------------------------------------------------------------------------

def test_the_same_lists_again_are_unchanged_and_counts_alone_never_land(tmp_path):
    wt = worktree(tmp_path)
    refresh(wt, Client({ASSET: 404}))
    refresh(wt, Client({ASSET: 404}), now=NEXT)
    before = (wt / source_run.STATE_PATH).read_bytes()
    res = refresh(wt, Client({ASSET: 404, OTHER: 429}), now=datetime(2026, 12, 14, 11, 15, tzinfo=timezone.utc))
    assert res.status == "unchanged" and res.changed_paths == () and res.counts["inconclusive"] == 1
    assert (wt / source_run.STATE_PATH).read_bytes() == before


def test_an_unreadable_record_is_a_deferral_and_the_previous_report_stays(tmp_path):
    wt = worktree(tmp_path)
    refresh(wt, Client({ASSET: 404}))
    before = (wt / source_run.STATE_PATH).read_bytes()
    (wt / REC2).write_text("---\nid: [unterminated\n---\n")
    res = refresh(wt, Client({ASSET: 404}), now=NEXT)
    assert res.status == "deferred" and res.error and res.changed_paths == ()
    assert (wt / source_run.STATE_PATH).read_bytes() == before


def test_an_unexpected_error_on_one_url_is_inconclusive_for_that_url_only(tmp_path):
    wt = worktree(tmp_path)
    res = refresh(wt, Client({ASSET: RuntimeError("boom"), SHOP: 404}))
    assert res.status == "updated" and res.counts["inconclusive"] == 1
    assert [d["url"] for d in report(wt)["dead"]] == [SHOP]


# --- the rule is check_sources_live's own ---------------------------------------------------------------------

def test_the_status_rule_is_check_sources_live_check_url_unforked(tmp_path, monkeypatch):
    wt = worktree(tmp_path)
    seen = []
    real = check_sources_live.check_url

    def spy(client, url, sleep=None):
        seen.append(url)
        return real(client, url, sleep=sleep)
    monkeypatch.setattr(check_sources_live, "check_url", spy)
    client = Client({ASSET: 404, SHOP: 403, OTHER: 301})
    refresh(wt, client)
    assert sorted(seen) == sorted({SHOP, PAGE, ASSET, OTHER})         # each url once, de-duplicated
    assert all(fr is False for _u, fr in client.calls)               # the script's own request: no redirects followed
    assert [d["url"] for d in report(wt)["dead"]] == [ASSET]          # 403 and 301 are ALIVE by its rule


def test_without_httpx_the_report_defers(tmp_path, monkeypatch):
    wt = worktree(tmp_path)
    monkeypatch.setattr(check_sources_live, "httpx", None)
    res = source_run.refresh_worktree(wt, now=NOW)
    assert res.status == "deferred" and "httpx" in res.error and not (wt / source_run.STATE_PATH).exists()
