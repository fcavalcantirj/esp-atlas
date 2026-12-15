"""GUARD store, report and act (jr/judge_store.py) on fakes: no network, no git, no posting."""
from __future__ import annotations

import json
from datetime import date, timedelta

import judge_detect as jd
import judge_store as js

TODAY = date(2026, 12, 4)
END = TODAY - timedelta(days=3)
TH = {**jd.load_thresholds()}


SEARCH_ROWS = [("(not set)", "4"), ("ESP32-C6", "2")]


def fake_ex(clicks_per_day=lambda i: 20):
    def ex(slug, args):
        if slug == "GOOGLE_SEARCH_CONSOLE_SEARCH_ANALYTICS_QUERY":
            dims, start = args["dimensions"], date.fromisoformat(args["startDate"])
            n = (date.fromisoformat(args["endDate"]) - start).days + 1
            if dims == ["date"]:
                return {"rows": [{"keys": [(start + timedelta(i)).isoformat()], "clicks": clicks_per_day(i), "impressions": 300} for i in range(n)]}
            if dims == ["page"]:
                return {"rows": [{"keys": ["https://esp-atlas.com/firmware/bruce"], "clicks": 90, "impressions": 900, "ctr": 0.1, "position": 6.2},
                                 {"keys": ["https://esp-atlas.com/parts/quiet/"], "clicks": 0, "impressions": 3, "ctr": 0, "position": 40}]}
            if dims == ["query"]:
                return {"rows": [{"keys": ["bruce esp"], "clicks": 30, "impressions": 300, "ctr": 0.1, "position": 8.6}]}
            if dims == ["page", "date"]:
                return {"rows": [{"keys": ["https://esp-atlas.com/firmware/bruce", (start + timedelta(i)).isoformat()], "clicks": 3} for i in range(n)]}
            if dims == ["page", "query"]:
                return {"rows": [{"keys": ["https://esp-atlas.com/firmware/bruce", "bruce esp"], "impressions": 306},
                                 {"keys": ["https://esp-atlas.com/firmware/bruce", "bruce flasher"], "impressions": 7}]}
        if slug == "GOOGLE_ANALYTICS_RUN_REPORT":
            dims = [d["name"] for d in args["dimensions"]]
            start = date.fromisoformat(args["dateRanges"][0]["startDate"])
            if dims == ["date"]:
                flashes = "andGroup" in args["dimensionFilter"]
                vals = ["2"] if flashes else ["15", "12"]
                days = [i for i in range(63) if not (flashes and i == 10)]   # no row on day 10: no flash that day
                return {"rows": [{"dimensionValues": [{"value": (start + timedelta(i)).strftime("%Y%m%d")}],
                                  "metricValues": [{"value": v} for v in vals]} for i in days]}
            if dims == ["customEvent:q"]:                 # site search submits; q only for a known public model token
                return {"rows": [{"dimensionValues": [{"value": v}], "metricValues": [{"value": n}]}
                                 for v, n in SEARCH_ROWS]}
            return {"rows": [{"dimensionValues": [{"value": "/firmware/bruce"}], "metricValues": [{"value": "40"}, {"value": "33"}]}]}
        raise AssertionError(slug)
    return ex


def fake_fetch(url):
    if url.endswith("/broken"):
        return 500, ""
    return 200, "<html><title>Bruce — flash guide, 12 boards · esp-atlas</title></html>"


def test_the_snapshot_holds_the_site_series_pages_queries_and_status():
    snap = js.snapshot(fake_ex(), TODAY, "sc-domain:esp-atlas.com", "properties/1", fetch=fake_fetch, th=TH)
    assert snap["gsc_end"] == END.isoformat() and len(snap["site_daily"]) == 63
    assert snap["site_daily"][END.isoformat()] == {"clicks": 20, "impressions": 300, "engaged": 15, "users": 12, "flashes": 2}
    assert snap["site_daily"][(END - timedelta(days=52)).isoformat()]["flashes"] == 0     # a quiet day is 0, not missing
    assert [p["page"] for p in snap["pages_28d"]] == ["/firmware/bruce", "/parts/quiet"]
    assert list(snap["page_daily"]) == ["/firmware/bruce"] and snap["page_top_query"] == {"/firmware/bruce": ["bruce esp", 306]}
    assert snap["indexed_proxy"] == 2
    assert {c["url"]: c["status"] for c in snap["status"]} == {"/": 200, "/firmware/bruce": 200, "/parts/quiet": 200}
    assert snap["status"][1]["title"].startswith("Bruce")


def test_a_real_drop_alarms_freezes_align_for_the_day_and_says_what_moved(tmp_path):
    drop = js.snapshot(fake_ex(lambda i: 30 if i < 56 else 12), TODAY, "s", "p", fetch=fake_fetch, th=TH)
    recent = [{"sha": "a1", "day": "2026-11-30", "subject": "feat(jr): tick", "paths": ["data/firmware/bruce/firmware.md"],
               "pages": ["/firmware/bruce"]}]
    result = js.evaluate(drop, None, recent, TH, set())
    assert result["level"] == "ALARM" and result["site"]["metrics"]["clicks"]["level"] == "ALARM"
    actions = js.act(result, TODAY, tmp_path, dry_run=False)
    assert (tmp_path / "align-freeze-2026-12-04.json").exists() and actions[0].startswith("ALIGN frozen for 2026-12-04")
    text = js.daily_text(drop, result, actions, [])
    assert "ALARM -20% (both comparisons)" in text and "min base 100/7d" in text
    assert "ALIGN detection: no page whose top query differs" in text and "shipped yesterday: nothing" in text


def test_a_dry_run_or_a_calm_day_acts_on_nothing(tmp_path):
    calm = js.snapshot(fake_ex(), TODAY, "s", "p", fetch=fake_fetch, th=TH)
    result = js.evaluate(calm, None, [], TH, set())
    assert result["level"] == "OK" and js.act(result, TODAY, tmp_path, dry_run=False) == []
    assert not list(tmp_path.iterdir())


def test_changes_map_records_to_pages_and_flag_web_deploys():
    log = ("@@ a1 2026-11-30T10:00:00+00:00 feat(jr): tick 2026-11-30\ndata/firmware/bruce/firmware.md\n"
           "@@ b2 2026-11-29T09:00:00+00:00 feat(web): home\napps/web/app/page.tsx\n")
    got = js.changes(log)
    assert got[0]["pages"] == ["/firmware/bruce"] and got[1]["paths"] == ["apps/web/app/page.tsx"] and got[1]["day"] == "2026-11-29"


def test_the_weekly_report_gives_the_curve_and_a_one_line_verdict():
    up = js.snapshot(fake_ex(lambda i: 10 if i < 56 else 30), TODAY, "s", "p", fetch=fake_fetch, th=TH)
    text = js.weekly_text(up, [], TH)
    assert text.splitlines()[0].startswith("GUARD weekly 2026-12-04: the week is ") and "8 weeks:" in text


def test_the_tick_copies_each_missing_snapshot_into_git(tmp_path):
    state, repo = tmp_path / "state", tmp_path / "repo"
    state.mkdir(); repo.mkdir()
    (state / "judge-2026-12-03.json").write_text("{}")
    (state / "judge-2026-12-04.json").write_text("{}")
    (repo / "2026-12-03.json").write_text("{}")
    assert [(s.name, d.name) for s, d in js.pending_snapshots(repo, state)] == [("judge-2026-12-04.json", "2026-12-04.json")]


# --- S2 site search (docs/DARK-FACTORY.md ①, 2026-12-05) ---------------------------------------------------------
# [REAL] spike 2026-12-05, GA4 properties/551132215, 2026-11-06..12-03: search_submit 6, search_empty 3, search_results 4;
# every submit's customEvent:q is "(not set)" (the site sends q only for a known public model token).

def _queue_file(tmp_path, statuses):
    p = tmp_path / "research-queue.json"
    rows = {f"t{i}": {"term": f"t{i}", "source": src, "status": st} for i, (src, st) in enumerate(statuses)}
    p.write_text(json.dumps({"version": 1, "candidates": rows}))
    return p


def test_the_snapshot_counts_site_search_submits_and_the_open_zero_result_queue(tmp_path):
    q = _queue_file(tmp_path, [("ga4 search_empty", "new"), ("ga4 search_submit (unknown word)", "closed"),
                               ("gsc_query", "new")])
    snap = js.snapshot(fake_ex(), TODAY, "s", "p", fetch=fake_fetch, th=TH, research_queue=q)
    assert snap["site_search"] == {"events_28d": 6, "with_term_28d": 2, "zero_result_queue": 1}


def test_the_site_search_query_is_search_submit_over_28_days_without_automation_countries(tmp_path):
    seen = []
    ex = fake_ex()

    def spy(slug, args):
        if slug == "GOOGLE_ANALYTICS_RUN_REPORT" and [d["name"] for d in args["dimensions"]] == ["customEvent:q"]:
            seen.append(args)
        return ex(slug, args)
    js.snapshot(spy, TODAY, "s", "p", fetch=fake_fetch, th=TH, research_queue=_queue_file(tmp_path, []))
    (args,) = seen
    rng = args["dateRanges"][0]
    assert (date.fromisoformat(rng["endDate"]) - date.fromisoformat(rng["startDate"])).days == 27
    flt = json.dumps(args["dimensionFilter"])
    assert '"search_submit"' in flt and "China" in flt and "Singapore" in flt


def test_the_daily_post_carries_the_site_search_line(tmp_path):
    snap = js.snapshot(fake_ex(), TODAY, "s", "p", fetch=fake_fetch, th=TH, research_queue=_queue_file(tmp_path, []))
    result = js.evaluate(snap, None, [], TH, set())
    text = js.daily_text(snap, result, [], [])
    assert "\nsite search: 6 submits/28 d (2 with a term), queue 0" in text


def test_no_submit_in_28_days_says_the_ask_box_is_unused(tmp_path, monkeypatch):
    monkeypatch.setattr(__import__(__name__), "SEARCH_ROWS", [])
    snap = js.snapshot(fake_ex(), TODAY, "s", "p", fetch=fake_fetch, th=TH, research_queue=_queue_file(tmp_path, []))
    assert snap["site_search"]["events_28d"] == 0
    text = js.daily_text(snap, js.evaluate(snap, None, [], TH, set()), [], [])
    assert "\nsite search: ask box unused (0 submits/28 d), queue 0" in text


def test_an_older_snapshot_without_site_search_posts_no_line():
    snap = js.snapshot(fake_ex(), TODAY, "s", "p", fetch=fake_fetch, th=TH)
    snap.pop("site_search", None)
    assert "site search" not in js.daily_text(snap, js.evaluate(snap, None, [], TH, set()), [], [])


# --- S5 zero-impression pages and the ALIGN rule (docs/DARK-FACTORY.md ①/④, 2026-12-05) -------------------------

def _record(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def test_catalog_pages_are_every_part_and_firmware_page(tmp_path):
    _record(tmp_path, "data/boards/acme/acme-s3/board.md", "---\nid: acme-s3\n---\n")
    _record(tmp_path, "data/modules/esp32-wroom-32e/module.md", "---\nid: esp32-wroom-32e\n---\n")
    _record(tmp_path, "data/socs/esp32-c6/chip.md", "---\nid: esp32-c6\n---\n")
    _record(tmp_path, "data/firmware/bruce/firmware.md", "---\nid: bruce\n---\n")
    assert js.catalog_pages(tmp_path) == ["/firmware/bruce", "/parts/acme-s3", "/parts/esp32-c6", "/parts/esp32-wroom-32e"]


def test_the_snapshot_lists_catalog_pages_with_no_impression_in_28_days_and_the_daily_line_counts_them(tmp_path):
    catalog = ["/firmware/bruce", "/parts/quiet", "/parts/silent", "/firmware/nobody"]
    snap = js.snapshot(fake_ex(), TODAY, "s", "p", fetch=fake_fetch, th=TH, research_queue=_queue_file(tmp_path, []),
                       catalog=catalog)
    assert snap["zero_impression_28d"] == ["/firmware/nobody", "/parts/silent"]
    text = js.daily_text(snap, js.evaluate(snap, None, [], TH, set()), [], [])
    assert "\nS5: 2 pages earned nothing in 28 d (of 4 catalog pages)" in text


AREA = ("---\nid: area512\ntype: firmware\nname: Area512 for Cardputer ADV\n{aka}sources:\n"
        "- field: '*'\n  url: https://github.com/engneer-hamachan/area512\n  verified: '2026-09-19'\n{src}---\n")
CANDIDATE = {"page": "/firmware/area512", "query": "term512", "impressions": 71, "missing": ["term512"],
             "title": "Area512 for Cardputer ADV", "kind": "rename"}


def test_no_cited_name_carrying_the_phrase_means_no_change(tmp_path):
    _record(tmp_path, "data/firmware/area512/firmware.md", AREA.format(aka="", src=""))
    (row,) = js.align_changes([CANDIDATE], tmp_path)
    assert row["change"] is None and row["why"] == "no cited name carries 'term512'"
    assert js.align_line([row]) == ("align: 1 candidate, 0 changes (/firmware/area512 ← \"term512\": "
                                    "no cited name carries 'term512')")


def test_a_cited_aka_that_covers_the_phrase_is_the_new_slug(tmp_path):
    _record(tmp_path, "data/firmware/area512/firmware.md", AREA.format(
        aka="aka:\n- Term512\n", src="- field: aka\n  url: https://github.com/engneer-hamachan/area512\n  verified: '2026-12-05'\n"))
    (row,) = js.align_changes([CANDIDATE], tmp_path)
    assert row["change"] == {"from": "/firmware/area512", "to": "/firmware/term512", "name": "Term512"}
    assert js.align_line([row]) == "align: 1 candidate, 1 change (/firmware/area512 → /firmware/term512)"


def test_an_uncited_aka_never_renames(tmp_path):
    _record(tmp_path, "data/firmware/area512/firmware.md", AREA.format(aka="aka:\n- Term512\n", src=""))
    (row,) = js.align_changes([CANDIDATE], tmp_path)
    assert row["change"] is None


def test_no_candidate_says_so():
    assert js.align_line([]) == "align: 0 candidates, 0 changes"


def test_the_daily_post_carries_the_align_line(tmp_path):
    snap = js.snapshot(fake_ex(), TODAY, "s", "p", fetch=fake_fetch, th=TH, research_queue=_queue_file(tmp_path, []),
                       catalog=[])
    result = js.evaluate(snap, None, [], TH, set())
    assert "\nalign: " in js.daily_text(snap, result, [], [])


# --- the runner's interpreter (2026-12-05 dress rehearsal as `jr`) ------------------------------------------------
# The judge jobs run `@COMPOSIO_PYTHON@ jr/judge_store.py <cmd>`: no PYTHONPATH, and the composio venv has no
# esp_atlas_core. `daily` crashed in align_changes (`from esp_atlas_core.frontmatter import …`: ModuleNotFoundError)
# and the 20:00Z post would have been nothing. CI's PYTHONPATH=apps/core/src hid it. `-S` drops every installed
# package and PYTHONPATH holds PyYAML alone, so the subprocess sees what the composio venv has: yaml, no core.

def test_daily_runs_with_no_pythonpath_and_no_installed_core(tmp_path):
    import os
    import subprocess
    import sys
    from datetime import datetime, timezone
    from pathlib import Path
    today = datetime.now(timezone.utc).date()
    snap = js.snapshot(fake_ex(), today, "s", "p", fetch=fake_fetch, th=TH, research_queue=_queue_file(tmp_path, []),
                       catalog=["/firmware/bruce"])
    snap["page_top_query"] = {"/firmware/area512": ["term512", 71]}           # one ALIGN candidate: reads a record
    snap["status"] = [*snap["status"], {"url": "/firmware/area512", "status": 200, "title": "Area512 for Cardputer ADV"}]
    state = tmp_path / "state"
    state.mkdir()
    (state / f"judge-{today.isoformat()}.json").write_text(json.dumps(snap))
    import yaml                              # the composio venv has PyYAML (its `snapshot` ran), not esp_atlas_core
    only = tmp_path / "site"
    only.mkdir()
    (only / "yaml").symlink_to(Path(yaml.__file__).resolve().parent, target_is_directory=True)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    env.update(JR_STATE_DIR=str(state), PYTHONPATH=str(only))
    repo = Path(js.__file__).resolve().parent.parent
    p = subprocess.run([sys.executable, "-S", "jr/judge_store.py", "daily", "--dry-run"], cwd=repo, env=env,
                       capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr[-2000:]
    assert "\nalign: 1 candidate, 0 changes (/firmware/area512 ← \"term512\": no cited name carries 'term512')" in p.stdout


def test_the_daily_reads_the_week_ago_snapshot_from_its_own_state_dir_when_git_has_no_copy(tmp_path, monkeypatch):
    # 2026-12-05..14: the judge runs as its own user and writes judge-<date>.json in its state dir; the git copy
    # (docs/telemetry/judge/) stayed empty, so every daily said "INSUFFICIENT 233 vs None a week ago".
    state, repo = tmp_path / "state", tmp_path / "repo"
    state.mkdir()
    repo.mkdir()
    for day, proxy in ((TODAY, 233), (TODAY - timedelta(days=7), 234)):
        snap = js.snapshot(fake_ex(), day, "s", "p", fetch=fake_fetch, th=TH, research_queue=_queue_file(tmp_path, []))
        snap["indexed_proxy"] = proxy
        (state / f"judge-{day.isoformat()}.json").write_text(json.dumps(snap))

    class FixedNow(js.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(TODAY.year, TODAY.month, TODAY.day, 20, 0, tzinfo=tz)

    said = []
    monkeypatch.setenv("JR_STATE_DIR", str(state))
    monkeypatch.setattr(js, "REPO", repo)
    monkeypatch.setattr(js, "datetime", FixedNow)
    monkeypatch.setattr(js, "git_changes", lambda days=14, repo=None: [])
    monkeypatch.setattr(js, "other_records", lambda repo=None: set())
    monkeypatch.setattr(js, "review_queue_line", lambda listing=None: "")
    monkeypatch.setattr(js, "_say", lambda text, dry_run: said.append(text))
    assert js.main(["daily", "--dry-run"]) == 0
    line = next(l for l in said[0].splitlines() if l.startswith("indexed proxy"))
    assert line.endswith("OK 233 vs 234 a week ago"), line
