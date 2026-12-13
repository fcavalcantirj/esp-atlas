"""jr/report_360.py: the weekly 360 (docs/DARK-FACTORY.md ⑦, "the queries of the 2026-12-04 study as a script").

Every line re-reads its number from its own source: committed files (docs/demand, docs/telemetry, data/), first-parent
git history, the judge's snapshot, the runner's state dir, the GitHub API, the host. A source that cannot be read makes
its line say "unavailable (<why>)", never a zero, and never stops the rest of the report. The judge-weekly job posts it
after the judge's curves."""
from __future__ import annotations

import importlib
import json
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 6)


def _r():
    return importlib.import_module("report_360")


def _w(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")
    return path


def _jsonl(path: Path, rows: list) -> Path:
    return _w(path, "".join(json.dumps(r) + "\n" for r in rows))


# ─── JUDGE: 28 days against the 28 before, from the judge's snapshot ─────────────────────────────────────────────────

def _snap(days: int, per_day: dict, change_on: int | None = None, later: dict | None = None) -> dict:
    start = TODAY - timedelta(days=days)
    sd = {}
    for k in range(days):
        sd[(start + timedelta(days=k)).isoformat()] = dict(later if change_on is not None and k >= change_on else per_day)
    return {"date": TODAY.isoformat(), "site_daily": sd}


def test_the_judge_line_compares_the_last_28_days_with_the_28_before():
    snap = _snap(56, {"clicks": 1, "impressions": 10, "engaged": 2, "users": 3, "flashes": 1}, change_on=28,
                 later={"clicks": 2, "impressions": 30, "engaged": 5, "users": 4, "flashes": 0})
    line = _r().judge_line(snap)
    for want in ("clicks 56 (28)", "impressions 840 (280)", "engaged sessions 140 (56)", "users 112 (84)",
                 "flash_open 0 (28)"):
        assert want in line, line


@pytest.mark.parametrize("snap", [None, _snap(30, {"clicks": 1, "impressions": 1, "engaged": 1, "users": 1, "flashes": 1})])
def test_the_judge_line_needs_a_snapshot_with_56_days(snap):
    assert "unavailable" in _r().judge_line(snap)


# ─── SENSE ───────────────────────────────────────────────────────────────────────────────────────────────────────────

def _demand(repo: Path, day: str, items: list, **extra):
    return _w(repo / "docs" / "demand" / f"{day}.json", {"count": len(items), "items": items, **extra})


def test_the_demand_line_reads_the_latest_snapshot_and_its_gap_classes(tmp_path):
    _demand(tmp_path, "2026-12-01", [{"term": "old", "gap": "UNCOVERED"}])
    items = ([{"term": f"t{i}", "gap": "COVERED_OK", "trends_interest": 0} for i in range(23)]
             + [{"term": "esp32 s2", "gap": "RANKS_POORLY", "impressions": 55, "position": 57.6, "trends_interest": 12},
                {"term": "esp32 c6", "gap": "RANKS_POORLY", "impressions": 102, "position": 20.2}]
             + [{"term": "advanceos cardputer", "gap": "UNCOVERED"}]
             + [{"term": f"u{i}", "gap": "UNRESOLVED"} for i in range(6)])
    _demand(tmp_path, "2026-12-05", items, trends_ok=False, trends_error="429 Too Many Requests")
    line = _r().demand_line(tmp_path, TODAY)
    for want in ("32 terms", "2026-12-05", "23 covered", "2 rank poorly", "1 uncovered", "6 unresolved",
                 "esp32 c6 102 imp pos 20", "esp32 s2 55 imp pos 58", "Trends error: 429 Too Many Requests",
                 "nonzero on 1/32"):
        assert want in line, line


def test_the_queues_line_counts_open_research_and_pam_gaps(tmp_path):
    _w(tmp_path / "docs/demand/research-queue.json",
       {"candidates": {"a": {"status": "closed"}, "b": {"status": "linked"}, "c": {"status": "new"}}})
    _w(tmp_path / "docs/demand/pam-leads.json",
       {"leads": [{"name_hint": "ESP32-CAM", "status": "potential_identity_gap"},
                  {"name_hint": "Freenove WROVER kit", "status": "potential_identity_gap"},
                  {"name_hint": "XIAO", "status": "possible_match"}]})
    line = _r().queues_line(tmp_path)
    for want in ("research queue 2 open of 3", "PAM 2 gaps of 3 leads", "ESP32-CAM", "Freenove WROVER kit"):
        assert want in line, line


def _tick_rows(stamp: str, admit=(2, 0), topics=(2, 0), calls=115, backlog=None):
    counts = {} if backlog is None else {"backlog": backlog}
    return [{"tick": stamp, "stage": "admit", "units": admit[0], "produced": admit[1], "counts": counts, "calls": calls},
            {"tick": stamp, "stage": "admit_topics", "units": topics[0], "produced": topics[1], "counts": {},
             "calls": calls}]


def test_the_supply_line_reads_the_launcher_backlog_and_seven_days_of_admits(tmp_path):
    rows = _tick_rows("2026-11-20T10:00Z", admit=(2, 9), backlog=40)                     # older than 7 days
    for h in range(24):
        rows += _tick_rows(f"2026-12-05T{h:02d}:00Z", admit=(2, 1 if h == 3 else 0), topics=(2, 1 if h < 2 else 0),
                           backlog=0)
    _jsonl(tmp_path / "docs/telemetry/yield.jsonl", rows)
    line = _r().supply_line(tmp_path, TODAY)
    for want in ("launcher backlog 0 undecided", "admit 1 of 48 units in 7 d", "topics 2 of 48 units (last 24 ticks)"):
        assert want in line, line


def test_the_supply_line_says_when_no_backlog_was_recorded(tmp_path):
    _jsonl(tmp_path / "docs/telemetry/yield.jsonl", _tick_rows("2026-12-05T10:00Z"))
    assert "launcher backlog not recorded" in _r().supply_line(tmp_path, TODAY)


def test_the_tick_records_the_admit_backlog_in_its_yield_row():
    import datetime as dt
    import yield_ledger
    stages = [{"name": "admit", "produced": 0, "paths": [], "counts": {}, "backlog": 7}]
    rows = yield_ledger.rows_for_tick(stages, {"firmware": 4, "backfill": 2}, dt.datetime(2026, 12, 5, 10))
    assert rows[0]["counts"] == {"backlog": 7}


# ─── ACT: records added, by lane and type, from first-parent history ────────────────────────────────────────────────

def _commit(repo: Path, subject: str, when: str, files: list[str]):
    for f in files:
        p = repo / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("---\nid: x\n---\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    env = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when, "PATH": "/usr/bin:/bin:/usr/local/bin"}
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", subject], cwd=repo,
                   check=True, env=env)


def test_the_records_line_counts_adds_by_lane_and_type_over_7_and_30_days(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    _commit(tmp_path, "feat(jr): tick 2026-11-10 (#1)", "2026-11-10T10:00:00Z",
            ["data/firmware/a/firmware.md", "data/recipes/b1__a/recipe.md"])
    _commit(tmp_path, "feat(jr): tick 2026-12-04 (#2)", "2026-12-04T10:00:00Z", ["data/firmware/c/firmware.md"])
    _commit(tmp_path, "Merge pull request #3 from o/jr/research-abc", "2026-12-03T10:00:00Z",
            ["data/boards/x/b2/board.md"])
    _commit(tmp_path, "Merge pull request #4 from o/feat/new-board", "2026-11-20T10:00:00Z",
            ["data/boards/y/b3/board.md", "data/recipes/b3__c/recipe.md"])
    line = _r().records_line(tmp_path, TODAY, ref="HEAD")
    for want in ("tick firmware 1/2", "tick recipe 0/1", "demand board 1/1", "person board 0/1", "person recipe 0/1",
                 "6 of the last 7 days with no tick record"):
        assert want in line, line


class _Gh:
    """A fake `gh api` runner: canned JSON per query fragment, and every call recorded."""
    def __init__(self, answers: dict, fail: bool = False):
        self.answers, self.fail, self.calls = answers, fail, []

    def __call__(self, path: str) -> dict:
        self.calls.append(path)
        if self.fail:
            raise RuntimeError("gh: HTTP 401")
        for frag, ans in self.answers.items():
            if frag in path:
                return ans
        raise AssertionError(f"unexpected gh call {path}")


def test_the_prs_line_counts_jr_prs_merged_closed_and_timed_out_in_30_days():
    gh = _Gh({"is%3Amerged": {"total_count": 440}, "is%3Aunmerged": {"total_count": 31},
              "label%3Ajr-timeout": {"total_count": 4}})
    line = _r().prs_line(gh, TODAY, "o/r")
    assert "440 merged" in line and "31 closed unmerged (4 timeouts)" in line, line
    assert all("head%3Ajr" in c and "2026-11-06" in c and "repo%3Ao%2Fr" in c for c in gh.calls), gh.calls


def test_a_github_failure_makes_its_line_unavailable_not_zero():
    line = _r().prs_line(_Gh({}, fail=True), TODAY, "o/r")
    assert "unavailable" in line and "401" in line and " 0 merged" not in line


# ─── DEEPEN ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def _trend(day: str, pct: float, counts: dict, zero_fw: int) -> dict:
    return {"date": day, "finite_overall_pct": pct, "boards_zero_firmware": zero_fw,
            "entity_fields": {"boards": {k: {"count": v} for k, v in counts.items()}}}


def test_the_gauge_line_reads_the_trend_its_week_delta_and_the_photos(tmp_path):
    base = {"pinout": 21, "download_mode": 38, "usb_serial": 68, "dimensions_mm": 67, "images": 110}
    _jsonl(tmp_path / "docs/telemetry/data-trend.jsonl", [
        _trend("2026-11-28", 77.9, base, 60), _trend("2026-11-29", 78.0, base, 60),
        _trend("2026-12-06", 78.3, {**base, "images": 112}, 59)])
    _w(tmp_path / "data/boards/a/one/board.md", "---\nid: one\nimages:\n  photo: https://x/a.jpg\n---\n")
    _w(tmp_path / "data/boards/a/two/board.md", "---\nid: two\nimages:\n  pinout: https://x/p.png\n---\n")
    _w(tmp_path / "data/boards/b/three/board.md", "---\nid: three\n---\n")
    line = _r().gauge_line(tmp_path, TODAY)
    for want in ("gauge 78.3 % (Δ7d +0.3)", "pinout 21", "download_mode 38", "usb_serial 68", "dimensions 67",
                 "images 112", "photo 1 of 3 boards", "zero-firmware boards 59"):
        assert want in line, line


def test_the_resolver_line_counts_reservations_without_a_pr_and_the_oldest(tmp_path):
    _w(tmp_path / "docs/demand/work-receipts.json", {"receipts": [
        {"branch": "jr/research-resolver-a", "state": "reserved", "pr_url": None, "started_on": "2026-12-01"},
        {"branch": "jr/research-resolver-b", "state": "reserved", "pr_url": None, "started_on": "2026-12-03"},
        {"branch": "jr/research-resolver-c", "state": "reserved", "pr_url": "https://github.com/o/r/pull/1",
         "started_on": "2026-11-01"},
        {"branch": "jr/research-pam-d", "state": "reserved", "pr_url": None, "started_on": "2026-11-01"}]})
    line = _r().resolver_line(tmp_path, TODAY)
    assert "resolver reservations without a PR: 2 (oldest 5 d)" in line, line


# ─── VERIFY · MEASURE · OBSERVE ──────────────────────────────────────────────────────────────────────────────────────

def test_the_state_lines_read_the_runner_state(tmp_path):
    _w(tmp_path / "lab.json", {"published": {"a": 1, "b": 1}, "parked": {"c": 1}, "inconclusive": {"d": 2, "e": 1},
                               "stranded": {}})
    _w(tmp_path / "heal-incidents.json", {"incidents": {
        "1": {"state": "resolved"}, "2": {"state": "resolved"}, "3": {"state": "abandoned"},
        "4": {"state": "needs_human"}},
        "scoreboard": [{"day": f"2026-12-0{d}", "ok": d % 2 == 0} for d in range(1, 7)]})
    _w(tmp_path / "model-lanes.json", {"day": "2026-12-06", "runs": {"coding:openai": 1, "coding:anthropic": 1,
                                                                     "review:openai": 3}})
    r = _r()
    assert "lab: published 2, parked 1, inconclusive 2" in r.lab_line(tmp_path)
    heal = r.heal_line(tmp_path, TODAY)
    assert "4 incidents" in heal and "resolved 2" in heal and "abandoned 1" in heal and "needs-human open 1" in heal
    assert "scoreboard ok 3 of the last 7 days" in heal
    assert "LLM runs today: coding 2/3, research 0/3, review 3/12" in r.llm_line(tmp_path, REPO, TODAY)


def _operator_state(d: Path, day: str = "2026-12-06") -> Path:
    """lab.json, heal-incidents.json and model-lanes.json, as the operator's jobs write them."""
    _w(d / "lab.json", {"published": {"a": 1, "b": 1}, "parked": {"c": 1}, "inconclusive": {"d": 2, "e": 1}, "stranded": {}})
    _w(d / "heal-incidents.json", {"incidents": {"1": {"state": "resolved"}, "2": {"state": "resolved"},
                                                 "3": {"state": "abandoned"}, "4": {"state": "needs_human"}}, "scoreboard": []})
    _w(d / "model-lanes.json", {"day": day, "runs": {"coding:openai": 1, "coding:anthropic": 1, "review:openai": 3}})
    return d


def test_the_lab_heal_and_llm_lines_read_the_operator_state_dir_when_the_judge_has_its_own(tmp_path):
    # 2026-12-06 20:05Z, the first natural weekly run [REAL]: the judge runs with its own JR_STATE_DIR, but lab.json,
    # heal-incidents.json and model-lanes.json are written by the operator's jobs into the operator's state dir, so all
    # three lines said "unavailable (<file> not in <the judge's state dir>)".
    judge, operator = tmp_path / "judge", _operator_state(tmp_path / "operator")
    judge.mkdir()
    _w(tmp_path / "jr" / "providers.json", (REPO / "jr" / "providers.json").read_text(encoding="utf-8"))   # the LLM caps
    text = _r().report(tmp_path, judge, TODAY, None, gh=_Gh({}, fail=True), host=lambda: {}, operator_state=operator)
    assert "lab: published 2, parked 1, inconclusive 2" in text, text
    assert "4 incidents" in text and "resolved 2" in text, text
    assert "LLM runs today: coding 2/3, research 0/3, review 3/12" in text, text


def test_the_judge_passes_the_operator_state_dir_and_falls_back_to_its_own(tmp_path, monkeypatch):
    import judge_store
    import report_360
    seen = []
    monkeypatch.setattr(report_360, "report", lambda repo, state, today, snap, **kw: seen.append(kw.get("operator_state")) or "360")
    monkeypatch.setenv("JR_OPERATOR_STATE_DIR", str(tmp_path / "operator"))
    assert judge_store.report_360_text(None, tmp_path / "judge") == "360"
    monkeypatch.delenv("JR_OPERATOR_STATE_DIR")
    monkeypatch.setenv("JR_STATE_DIR", str(tmp_path / "judge"))
    judge_store.report_360_text(None, tmp_path / "judge")
    assert seen == [tmp_path / "operator", tmp_path / "judge"]


def test_a_missing_state_file_makes_its_line_unavailable(tmp_path):
    r = _r()
    for line in (r.lab_line(tmp_path), r.heal_line(tmp_path, TODAY), r.llm_line(tmp_path, REPO, TODAY)):
        assert "unavailable" in line and str(tmp_path) in line, line


def test_the_ci_line_is_the_median_of_the_last_pr_runs():
    runs = [{"run_started_at": "2026-12-05T10:00:00Z", "updated_at": f"2026-12-05T10:{m:02d}:00Z"}
            for m in (8, 9, 10, 12, 31)]
    line = _r().ci_line(_Gh({"actions/workflows/validate.yml/runs": {"workflow_runs": runs}}), "o/r")
    assert "CI median 10 min over the last 5 PR runs" in line, line


def test_the_yield_line_reads_the_latest_week_of_lane_yield(tmp_path):
    _jsonl(tmp_path / "docs/telemetry/lane-yield.jsonl", [
        {"lane": "grow", "week": "2026-W48", "pages": 9, "per_page": 1.0},
        {"lane": "grow", "week": "2026-W49", "pages": 183, "per_page": 14.61},
        {"lane": "person", "week": "2026-W49", "pages": 54, "per_page": 32.77}])
    line = _r().yield_line(tmp_path)
    assert "2026-W49" in line and "grow 14.6 (183 pages)" in line and "person 32.8 (54 pages)" in line, line


def test_the_host_and_budget_lines(tmp_path):
    r = _r()
    host = r.host_line(lambda: {"load": 0.02, "ram_used_gb": 1.5, "ram_total_gb": 8.0, "disk_pct": 88})
    assert "load 0.02, RAM 1.5/8.0 GB, disk 88 %" in host, host
    _jsonl(tmp_path / "docs/telemetry/yield.jsonl", _tick_rows("2026-12-05T23:00Z", calls=115))
    assert "gh calls last tick 115/150" in r.budget_line(tmp_path)


# ─── the report and its caller ───────────────────────────────────────────────────────────────────────────────────────

def test_the_report_is_one_message_with_every_section_and_a_broken_measure_never_stops_it(tmp_path, monkeypatch):
    r = _r()
    monkeypatch.setattr(r, "demand_line", lambda *a, **k: (_ for _ in ()).throw(ValueError("boom")))
    text = r.report(tmp_path, tmp_path, TODAY, None, gh=_Gh({}, fail=True), host=lambda: {})
    assert text.startswith("360 ")
    for section in ("JUDGE", "SENSE", "ACT", "DEEPEN", "VERIFY", "MEASURE", "OBSERVE"):
        assert f"\n{section}" in text, section
    assert "demand: unavailable (ValueError: boom)" in text
    assert len(text) <= 3800


def test_the_weekly_judge_posts_the_360_after_its_curves(tmp_path, monkeypatch):
    import judge_store
    posted = []
    monkeypatch.setattr(judge_store, "post", posted.append)
    monkeypatch.setattr(judge_store, "state_dir", lambda: tmp_path)
    monkeypatch.setattr(judge_store, "git_changes", lambda days=14, repo=None: [])
    monkeypatch.setattr(judge_store, "weekly_text", lambda snap, recent, th: "JUDGE weekly")
    monkeypatch.setattr(judge_store, "report_360_text", lambda snap, state: "360 report")
    today = judge_store.datetime.now(judge_store.timezone.utc).date().isoformat()
    _w(tmp_path / f"judge-{today}.json", {"site_daily": {}})
    assert judge_store.main(["weekly"]) == 0
    assert posted == ["JUDGE weekly", "360 report"]


def test_the_360_is_posted_even_when_the_judge_has_no_snapshot(tmp_path, monkeypatch):
    import judge_store
    posted = []
    monkeypatch.setattr(judge_store, "post", posted.append)
    monkeypatch.setattr(judge_store, "state_dir", lambda: tmp_path)
    monkeypatch.setattr(judge_store, "REPO", tmp_path)
    monkeypatch.setattr(judge_store, "report_360_text", lambda snap, state: f"360 report snap={snap}")
    assert judge_store.main(["weekly"]) == 1
    assert posted == ["360 report snap=None"]


def test_the_weekly_job_names_the_360_module():
    jobs = {j["name"]: j for j in json.loads((REPO / "ops/runner/jobs.json").read_text())["jobs"]}
    assert "jr/report_360.py" in jobs["judge-weekly"]["scan"]
