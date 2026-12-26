"""jr/lab/feeder.py — the lab's queue, written by the tick (docs/handovers/2026-11-30-jr-hardware-lab, S3 + the owner's
framing: "a process on the raspberry that gets jobs from somewhere ... NO LLM involved in the never-ending loop").

Deterministic rules over a recipe's latest GitHub release, for each recipe on a board listed in jr/lab_boards.json:
the `.bin` assets whose header is a merged image (0xE9 at 0x0, 0xAA50 at 0x8000) for the board's chip; more than one ->
keep those named with the board's `asset_words`; dedupe by GitHub's sha256 digest; exactly one -> a queue item at 0x0;
otherwise a recorded refusal. A (recipe, sha256) the lab already has a result for is done. Fixtures: the 2026-11-30
measurement of the Cardputer-ADV recipes' releases (jr/fixtures/lab/releases.json)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from lab import feeder

FIX = json.loads((Path(__file__).resolve().parent / "fixtures" / "lab" / "releases.json").read_text())
NOW = datetime(2026, 12, 1, 6, tzinfo=timezone.utc)
ADV = {"serial": "S", "board": "m5cardputer-adv", "soc": "esp32-s3", "asset_words": ["cardputeradv", "cpadv"]}


def releases(repo):
    return FIX["releases"].get(repo)


def probe(url):
    k = FIX["probe"].get(url)
    return (k[0], k[1]) if k else ("unreadable", None)


@pytest.mark.parametrize("repo,expect", [
    ("lshaf/unigeek", ("unigeek-m5_cardputer_adv.bin", None)),           # two merged: the board-named one
    ("o/meshtastic-adv", ("meshtastic-adv-cardputer-adv-merged.bin", None)),
    ("o/cardbuddy", ("cardbuddy.bin", None)),                           # a single merged image, generic name
    ("o/raising-hell", ("raising_hell_cpADV_v3.0.0.bin", None)),          # cpADV is the board's word too
    ("o/m5monsterc5", (None, "ambiguous_variants")),                      # adv-full twins dedupe, k132 remains
    ("o/marauder", (None, "app_only")),
    ("o/ghostesp", (None, "no_asset")),
    ("o/nerdminer", (None, "ambiguous_board")),                           # two merged, neither names the board
    ("o/wrongchip", (None, "no_image_for_chip")),
])
def test_the_asset_rules_on_the_measured_releases(repo, expect):
    asset, why = feeder.pick(releases(repo)["assets"], ADV, probe)
    assert ((asset or {}).get("name"), why) == expect


def recipe(rid, fw, board="m5cardputer-adv", tested=None):
    return {"id": rid, "board": board, "firmware": fw, "tested": tested}


RECIPES = [recipe("m5cardputer-adv__unigeek", "unigeek"), recipe("m5cardputer-adv__cardbuddy", "cardbuddy"),
           recipe("m5cardputer-adv__marauder", "marauder"), recipe("m5cardputer__unigeek", "unigeek", board="m5cardputer")]
REPOS = {"unigeek": "lshaf/unigeek", "cardbuddy": "o/cardbuddy", "marauder": "o/marauder"}
STARS = {"unigeek": 95, "cardbuddy": 400, "marauder": 9000}


def build(**kw):
    args = dict(recipes=RECIPES, boards={"boards": [ADV]}, repos=REPOS, stars=STARS, results=set(), previous=None,
                releases=releases, probe=probe, now=NOW, order=None)
    args.update(kw)
    return feeder.build_queue(**args)


def test_the_queue_holds_one_item_per_testable_recipe_on_a_listed_board_in_demand_order():
    q = build()
    items = q["items"]
    assert [i["recipe"] for i in items] == ["m5cardputer-adv__cardbuddy", "m5cardputer-adv__unigeek"]   # stars order
    it = items[1]
    assert it == {"recipe": "m5cardputer-adv__unigeek", "board": "m5cardputer-adv", "firmware": "unigeek",
                  "repo": "lshaf/unigeek", "release": "1.9.0", "asset_name": "unigeek-m5_cardputer_adv.bin",
                  "asset_url": "https://github.com/lshaf/unigeek/releases/download/1.9.0/unigeek-m5_cardputer_adv.bin",
                  "sha256": "2" * 64, "offset": "0x0", "queued_at": "2026-12-01T06:00:00Z", "version": "1.9.0"}
    assert q["refused"] == [{"recipe": "m5cardputer-adv__marauder", "release": "v1.21.0", "reason": "app_only"}]
    assert all(i["board"] == "m5cardputer-adv" for i in items)         # the original Cardputer is not a lab board


def test_an_explicit_demand_order_wins_over_stars():
    q = build(order=["unigeek", "cardbuddy"])
    assert [i["recipe"] for i in q["items"]] == ["m5cardputer-adv__unigeek", "m5cardputer-adv__cardbuddy"]


def test_a_result_or_a_tested_fact_for_the_same_bytes_is_done():
    assert [i["recipe"] for i in build(results={("m5cardputer-adv__unigeek", "2" * 64)})["items"]] == \
        ["m5cardputer-adv__cardbuddy"]
    tested = {"sha256": "4" * 64, "status": "boots"}
    recs = [recipe("m5cardputer-adv__cardbuddy", "cardbuddy", tested=tested), RECIPES[0]]
    assert [i["recipe"] for i in build(recipes=recs)["items"]] == ["m5cardputer-adv__unigeek"]


def test_a_new_release_requeues_a_tested_recipe():
    tested = {"sha256": "0" * 64, "status": "boots"}                    # an older version was tested
    recs = [recipe("m5cardputer-adv__cardbuddy", "cardbuddy", tested=tested)]
    assert [i["recipe"] for i in build(recipes=recs)["items"]] == ["m5cardputer-adv__cardbuddy"]


def test_an_unchanged_release_is_not_probed_again_and_keeps_its_queued_at():
    first = build()
    calls = []
    second = build(previous=first, probe=lambda u: calls.append(u) or probe(u),
                   now=datetime(2026, 12, 2, tzinfo=timezone.utc))
    assert calls == [] and second["items"] == first["items"]


def test_a_failed_release_listing_is_recorded_not_dropped_silently():
    q = build(releases=lambda repo: None)
    assert q["items"] == [] and {r["reason"] for r in q["refused"]} == {"release_unreadable"}


def test_the_queue_file_is_deterministic_json(tmp_path):
    p = tmp_path / "queue.json"
    feeder.write(p, build())
    a = p.read_text()
    feeder.write(p, build())
    assert a == p.read_text() and json.loads(a)["items"]


def test_the_queue_path_is_tick_bookkeeping():
    import review_routing
    assert review_routing.is_bookkeeping(feeder.RELPATH) and feeder.RELPATH == "docs/lab/queue.json"


# --- the tick's daily write --------------------------------------------------------------------------------------------
def _root(tmp_path, boards):
    (tmp_path / "jr").mkdir()
    (tmp_path / "jr" / "lab_boards.json").write_text(json.dumps(boards))
    rd = tmp_path / "data" / "recipes" / "m5cardputer-adv__unigeek"
    rd.mkdir(parents=True)
    rd.joinpath("recipe.md").write_text("---\nid: m5cardputer-adv__unigeek\ntype: recipe\nboard: m5cardputer-adv\n"
                                        "firmware: unigeek\nstatus: unverified\nchip_family: esp32-s3\nsources: []\n---\n")
    fd = tmp_path / "data" / "firmware" / "unigeek"
    fd.mkdir(parents=True)
    fd.joinpath("signals.json").write_text(json.dumps({"repo": "lshaf/unigeek"}))
    fd.joinpath("firmware.md").write_text("---\nid: unigeek\npopularity:\n  stars: 95\n---\n")
    return tmp_path


def test_the_tick_writes_the_queue_once_a_day_and_never_without_a_lab_board(tmp_path):
    root = _root(tmp_path, {"boards": [ADV]})
    at5 = datetime(2026, 12, 1, 5, tzinfo=timezone.utc)
    assert feeder.maybe_write(root, at5, releases=releases, probe=probe) is True
    q = json.loads((root / feeder.RELPATH).read_text())
    assert [i["recipe"] for i in q["items"]] == ["m5cardputer-adv__unigeek"]
    assert feeder.maybe_write(root, at5, releases=releases, probe=probe) is False          # unchanged: no change
    assert feeder.maybe_write(root, datetime(2026, 12, 1, 9, tzinfo=timezone.utc), releases=releases, probe=probe) is False
    empty = _root(tmp_path / "e", {"boards": []}) if (tmp_path / "e").mkdir() is None else None
    assert feeder.maybe_write(empty, at5, releases=releases, probe=probe) is False
    assert not (empty / feeder.RELPATH).exists()


def test_every_item_carries_the_version_run_py_writes_into_the_result():
    """#2301 review: jr/lab/run.py builds the result's `version` from item["version"]; an item without it published
    `tested.version: 'None'` and a badge saying 'version None booted'. Also on an item kept from the previous queue."""
    q = build()
    assert all(i["version"] == i["release"] for i in q["items"])
    legacy = [{k: v for k, v in i.items() if k != "version"} for i in q["items"]]
    again = build(previous={**q, "items": legacy})
    assert all(i["version"] == i["release"] for i in again["items"])


# A failed probe is not a fact (review of #2301 at 7dfa4989): one flaky range request on the board's own asset left the
# other board's image as the only "merged" one, so the feeder picked it and cached that choice for the release.
ADV_BIN = "https://github.com/lshaf/unigeek/releases/download/1.9.0/unigeek-m5_cardputer_adv.bin"


def flaky(url):
    return ("unreadable", None) if url == ADV_BIN else probe(url)


def test_an_unreadable_asset_makes_the_release_inconclusive_never_a_pick_of_another_asset():
    assert feeder.pick(releases("lshaf/unigeek")["assets"], ADV, flaky) == (None, "asset_unreadable")


def test_an_inconclusive_release_is_not_cached_and_the_next_feed_probes_it_again():
    first = build(probe=flaky)
    assert "m5cardputer-adv__unigeek" not in [i["recipe"] for i in first["items"]]
    assert {"recipe": "m5cardputer-adv__unigeek", "release": "1.9.0", "reason": "asset_unreadable"} in first["refused"]
    second = build(previous=first, now=datetime(2026, 12, 2, 5, tzinfo=timezone.utc))
    item = next(i for i in second["items"] if i["recipe"] == "m5cardputer-adv__unigeek")
    assert item["asset_name"] == "unigeek-m5_cardputer_adv.bin"


class _Resp:
    def __init__(self, url, body, *, content_range=None):
        self.url, self.body, self.status = url, body, 206
        self.headers = {"Content-Range": content_range} if content_range else {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n):
        return self.body[:n]

    def geturl(self):
        return self.url


def test_a_failed_partition_table_read_is_unreadable_not_an_app_image(monkeypatch):
    head = bytes([0xE9]) + bytes(11) + (9).to_bytes(2, "little") + bytes(2)

    def urlopen(req, timeout):
        if req.headers["Range"].startswith("bytes=0-"):
            return _Resp(req.full_url, head, content_range="bytes 0-15/4194304")
        raise OSError("timed out")
    monkeypatch.setattr(feeder.urllib.request, "urlopen", urlopen)
    assert feeder.probe_http(ADV_BIN) == ("unreadable", None)
