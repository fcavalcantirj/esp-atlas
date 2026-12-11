"""Sequential multi-tick regressions for the repeat jr-review bug (SPEC-jr-review-routing.md §5).

Since 2026-12-11 the question routes nothing (§1): the tick PR that records it goes on its files alone, so
a decision-only PR is bookkeeping and merges, and main's ledger holds the decision. The properties are
unchanged: never admitted, asked once, held while its PR is open or after it merged, reconsidered only
when the decision expires or the evidence meaningfully changes. Legacy jr-review PRs still hold theirs.

Every hourly tick re-opened a bookkeeping-only jr-review PR for gdantas04/cardputer-system-monitor
(#1478 … #1488, #1490): the needs_review decision only ever lived in the unmerged review PR's
ledger, so main never learnt it. Here a small simulated GitHub keeps PRs (number, state, labels,
body) and main's ledger across ticks; a review PR waits for the owner, an AUTO PR merges and lands
its committed ledger on main. Each tick runs the REAL jr/tick.py + jr/stage_admit.py from a fresh
"worktree" written from main — so a new GitHubSim over the same state is a restart. Fake gh/git
only; every file under tmp_path.

Run: cd jr && python3 -m pytest test_tick_review_dedup.py -v
"""
from __future__ import annotations

import copy
import json
import shutil
from datetime import datetime, timedelta, timezone

import memory
import pending_prs
import review_routing
import stage_admit
import tools
from test_stage_admit import _entry, _meta
from test_stage_admit_device_gate import RELEASES, TREE, _raw, _tree
from test_tick import REAL_REPO, Proc, checkout, gh_ok, run, wt_dir  # noqa: F401 — checkout/wt_dir are fixtures

T0 = datetime(2026, 11, 6, 15, 0, tzinfo=timezone.utc)
FID, REPO, RID = "cardputer-system-monitor", "gdantas04/cardputer-system-monitor", 831377003
SIGNALS = "data/firmware/acid-drop/signals.json"
MAIN_EXPIRED = {"expired_at": "2026-11-05T19:01:17.341039+00:00", "expires": "2026-11-05T19:00:58.979878+00:00",
                "id": FID, "pr_ref": None, "reason": "below_floor: 24 stars / 2 forks", "repo": REPO,
                "repo_id": RID, "status": "expired", "timestamp": "2026-10-06T19:00:58.979878+00:00"}
LEGACY_BODY = ("### Needs owner review — no ESP target stated (not admitted)\n"
               f"- `{REPO}` (`{FID}`) — arduino_sketch https://github.com/{REPO}/blob/main/serial_receiver.ino: "
               "a .ino but no ESP board named\nRe-checked after the reject TTL; admit by hand if it does target an ESP.\n")


def _iso(dt):
    return dt.isoformat().replace("+00:00", "Z")


class GitHubSim:
    """origin/main's ledger + the PRs, shared across ticks. `gh` / `git` are the tick's fakes."""

    def __init__(self, wt, main_ledger, stars=30, pushed="2026-10-01T00:00:00Z"):
        self.wt, self.main, self.prs, self.n = wt, main_ledger, [], 1480
        self.stars, self.pushed, self.list_rc = stars, pushed, 0
        self.hold_merges = False          # True: auto-merge armed, checks still running, the PR stays open
        self.base, self.calls, self.committed = gh_ok(), [], None

    # -- GitHub -----------------------------------------------------------------------------------
    def _metas(self):
        meta = _meta(REPO, stars=self.stars, forks=2, rid=RID, description="M5Stack Cardputer system monitor")
        meta["pushed_at"] = self.pushed
        return {f"repos/{REPO}": meta, TREE.format(REPO): _tree("README.md", "serial_receiver.ino"),
                RELEASES.format(REPO): [], "repos/t/tiny": _meta("t/tiny", stars=1, rid=77)}

    def open_prs(self):
        """As `gh pr list --json …,files,changedFiles` lists them."""
        return [{**p, "files": [{"path": f} for f in p["files"]], "changedFiles": len(p["files"]),
                 "headRefOid": f"oid{p['number']}"} for p in self.prs if p["state"] == "OPEN"]

    def review_prs(self):
        return [p for p in self.prs if review_routing.has_review_label(p)]

    def gh(self, *a):
        self.calls.append(a)
        if a[:2] == ("api", "rate_limit"):
            return Proc(stdout="4999\n")
        if a[:4] == ("pr", "list", "--state", "open"):
            return Proc(stdout=json.dumps(self.open_prs()))
        if a[:4] == ("pr", "list", "--state", "all"):
            return Proc(returncode=self.list_rc, stdout=json.dumps(self.review_prs()) if self.list_rc == 0 else "")
        if a[:2] == ("pr", "view") and a[3:] == ("--json", "files"):
            pr = next(p for p in self.prs if p["number"] == int(a[2]))
            return Proc(stdout=json.dumps({"files": [{"path": f} for f in pr["files"]]}))
        if a[:3] == ("api", "-H", pending_prs.RAW_MEDIA):     # the ledger committed at a PR's head, raw
            return Proc(stdout=self._pr(a[3].split("?ref=oid")[1])["ledger"])
        if a[:2] == ("pr", "create"):
            self.n += 1
            self.prs.append({"number": self.n, "state": "OPEN", "createdAt": _iso(self.now), "mergedAt": None,
                             "headRefName": a[a.index("--head") + 1], "mergeable": "MERGEABLE", "labels": [],
                             "body": a[a.index("--body") + 1], "files": list(self.staged), "ledger": self.committed})
            return Proc(stdout=f"https://github.com/o/r/pull/{self.n}\n")
        if a[:2] == ("pr", "edit") and "--add-label" in a:
            self._pr(a[2])["labels"].append({"name": a[a.index("--add-label") + 1]})
            return Proc()
        if a[:2] == ("pr", "merge"):
            pr = self._pr(a[2])
            if self.hold_merges:
                return Proc()
            pr.update(state="MERGED", mergedAt=_iso(self.now))
            self.main = json.loads(pr["ledger"])
            return Proc()
        if a[:1] == ("api",) and a[1] in self._metas():
            return Proc(stdout=json.dumps(self._metas()[a[1]]))
        if a[:1] == ("api",) and a[1].startswith("repos/") and "/o/r" not in f"/{a[1]}":
            return Proc(returncode=1, stderr="404 not found")
        return self.base(*a)

    def _pr(self, url):
        return next(p for p in self.prs if p["number"] == int(str(url).rstrip("/").split("/")[-1]))

    # -- git: a fresh worktree from main, the staged diff, the commit ------------------------------
    def git(self, *a):
        norm = a[2:] if a[:1] == ("-C",) else a
        if norm[:2] == ("worktree", "add"):
            shutil.rmtree(self.wt, ignore_errors=True)
            (self.wt / "jr").mkdir(parents=True)
            (self.wt / "data" / "firmware").mkdir(parents=True)
            for sub in ("boards", "modules"):                              # read-only copies: the scorer reads boards
                shutil.copytree(REAL_REPO / "data" / sub, self.wt / "data" / sub)
            (self.wt / "jr" / "proposed_ledger.json").write_text(json.dumps(self.main, indent=2, sort_keys=True) + "\n")
            return Proc()
        if norm[:3] == ("remote", "get-url", "origin"):
            return Proc(stdout="https://github.com/o/r.git\n")
        if norm[:1] == ("rev-parse",):                                     # incl. publish's `--verify …^{commit}`
            return Proc(stdout="6190d21abc\n")
        if norm[:3] == ("diff", "--cached", "--quiet"):
            return Proc(returncode=1)
        if norm[:3] == ("diff", "--cached", "--name-status"):
            return Proc(stdout="".join(f"M\0{p}\0" for p in self.staged))
        if norm[:1] == ("commit",):
            self.committed = (self.wt / "jr" / "proposed_ledger.json").read_text()
        return Proc()

    # -- one tick -------------------------------------------------------------------------------------
    def tick(self, now, signals=True):
        self.now = now
        self.staged = ["jr/proposed_ledger.json"] + ([SIGNALS] if signals else [])
        stages = [lambda ctx: stage_admit.run(ctx, budget=3, raw=_raw({}))]
        if signals:
            stages.append(lambda ctx: _signals_stage(ctx))
        return run(git=self.git, gh=self.gh, now=now, stages=stages)

    def owner_closes(self, number):
        next(p for p in self.prs if p["number"] == number)["state"] = "CLOSED"

    def main_rec(self, fid=FID):
        return self.main["by_id"].get(fid)

    def device_calls(self):
        return [c for c in self.calls if c[:2] == ("api", TREE.format(REPO))]


def _signals_stage(ctx):
    import tick
    return tick.StageResult("boardmap", paths=[SIGNALS], summary="acid-drop: +0 recipe(s), 3 signals")


def _launcher(monkeypatch):
    monkeypatch.setattr(tools, "fetch_launcher_catalog", lambda: [
        _entry("Cardputer System Monitor", f"https://github.com/{REPO}"),
        _entry("Tiny", "https://github.com/t/tiny")])                    # unrelated: a floor reject (bookkeeping)


def _sim(wt_dir, monkeypatch, main=None, **kw):
    _launcher(monkeypatch)
    led = main or {"by_id": {FID: copy.deepcopy(MAIN_EXPIRED)}, "by_repo": {REPO: FID}}
    return GitHubSim(wt_dir, led, **kw)


def _routes(*reports):
    return [(r.publish or {}).get("route") for r in reports]


def _raised(pr):
    """This tick PR recorded the question (its body lists the target)."""
    return f"`{REPO}` (`{FID}`)" in (pr.get("body") or "")


def _asked_after(gh, number):
    return [p["number"] for p in gh.prs if p["number"] > number and _raised(p)]


# --- the incident: a question is recorded once and never re-asked -------------------------------------

def test_a_question_is_recorded_once_and_its_decision_lands_on_main_with_the_tick_pr(wt_dir, monkeypatch):
    gh = _sim(wt_dir, monkeypatch)
    r1 = gh.tick(T0)
    assert r1.publish["route"] == "auto" and gh.review_prs() == [] and _raised(gh.prs[-1])
    assert gh.prs[-1]["state"] == "MERGED"                                 # no person holds it
    rec = gh.main_rec()
    assert rec["status"] == "rejected" and rec["repo_id"] == RID and rec["reason"].startswith("needs_review_target:")
    assert rec["history"][0] == MAIN_EXPIRED                               # appended, never deleted
    r2 = gh.tick(T0 + timedelta(hours=1))
    r3 = gh.tick(T0 + timedelta(hours=2))
    assert not (r2.aborted or r3.aborted) and _routes(r2, r3) == ["auto", "auto"]
    assert _asked_after(gh, 1481) == [] and gh.review_prs() == []         # asked once
    assert gh.main_rec()["status"] == "rejected" and gh.main_rec()["reason"].startswith("needs_review_target:")
    # unrelated bookkeeping in the same ticks shipped on the AUTO path too
    assert gh.main_rec("tiny")["reason"].startswith("below_floor") and SIGNALS in gh.prs[-1]["files"]


def test_a_restart_reads_the_same_decision_from_main(wt_dir, monkeypatch):
    gh = _sim(wt_dir, monkeypatch)
    gh.tick(T0)
    restarted = GitHubSim(wt_dir, gh.main)                                 # a new process: only GitHub + main survive
    restarted.prs, restarted.n = gh.prs, gh.n
    r = restarted.tick(T0 + timedelta(hours=1))
    assert r.publish["route"] == "auto" and _asked_after(restarted, 1481) == [] and restarted.device_calls() == []


def test_an_unchanged_decision_on_main_is_quiet_no_rewrite_no_rebuild_evidence(wt_dir, monkeypatch):
    gh = _sim(wt_dir, monkeypatch)
    gh.tick(T0)
    gh.tick(T0 + timedelta(hours=1))
    settled = copy.deepcopy(gh.main_rec())
    gh.calls.clear()
    r = gh.tick(T0 + timedelta(hours=2))
    assert r.publish["route"] == "auto" and gh.main_rec() == settled and gh.device_calls() == []


# --- closed unmerged ----------------------------------------------------------------------------

def test_a_legacy_review_pr_closed_unmerged_keeps_the_decision_and_is_not_reasked(wt_dir, monkeypatch):
    gh = _sim(wt_dir, monkeypatch)
    gh.prs.append({"number": 1470, "state": "CLOSED", "createdAt": _iso(T0 - timedelta(hours=1)), "mergedAt": None,
                   "headRefName": "jr/tick-20261106-1400", "mergeable": "MERGEABLE",
                   "labels": [{"name": "jr-review"}], "body": LEGACY_BODY, "files": [SIGNALS], "ledger": None})
    gh.n = 1470
    r2 = gh.tick(T0)
    r3 = gh.tick(T0 + timedelta(hours=1))
    assert _routes(r2, r3) == ["auto", "auto"] and _asked_after(gh, 1470) == []
    assert gh.main_rec()["review"]["outcome"] == "closed" and gh.main_rec()["status"] == "rejected"


def test_the_incident_legacy_open_review_prs_without_a_marker_stop_the_repeat(wt_dir, monkeypatch):
    gh = _sim(wt_dir, monkeypatch)
    for n, h in ((1488, -1), (1490, 0)):
        gh.prs.append({"number": n, "state": "OPEN", "createdAt": _iso(T0 + timedelta(hours=h)), "mergedAt": None,
                       "headRefName": f"jr/tick-20261106-{15 + h}00", "mergeable": "MERGEABLE",
                       "labels": [{"name": "jr-review"}], "body": LEGACY_BODY, "files": [SIGNALS], "ledger": None})
    gh.n = 1490
    r = gh.tick(T0 + timedelta(hours=1))
    assert r.publish["route"] == "auto" and len(gh.review_prs()) == 2
    assert gh.main_rec()["review"]["pr_ref"] == "#1490" and gh.main_rec()["review"]["evidence_rev"]   # backfilled


# --- what IS reconsidered ---------------------------------------------------------------------------

def test_an_expired_decision_is_reconsidered_and_recorded_again(wt_dir, monkeypatch):
    gh = _sim(wt_dir, monkeypatch)
    gh.tick(T0)
    gh.tick(T0 + timedelta(hours=1))
    later = T0 + timedelta(days=memory.NO_BUILD_SIGNAL_DAYS, hours=2)
    r = gh.tick(later)
    assert r.publish["route"] == "auto" and _raised(gh.prs[-1]) and r.admitted == 0
    asked = gh.prs[-1]["number"]
    nxt = gh.tick(later + timedelta(hours=1))                             # …and then held again
    assert nxt.publish["route"] == "auto" and _asked_after(gh, asked) == [] and gh.review_prs() == []


def test_meaningful_new_evidence_is_reconsidered_once_a_star_is_not(wt_dir, monkeypatch):
    gh = _sim(wt_dir, monkeypatch)
    gh.tick(T0)
    gh.tick(T0 + timedelta(hours=1))
    gh.stars = 31                                                          # not news
    assert gh.tick(T0 + timedelta(hours=2)).publish["route"] == "auto" and _asked_after(gh, 1481) == []
    gh.pushed = "2026-11-06T16:30:00Z"                                     # a new source revision is
    r = gh.tick(T0 + timedelta(hours=3))
    assert r.publish["route"] == "auto" and _raised(gh.prs[-1]) and "jr-review-targets" in gh.prs[-1]["body"]
    assert not review_routing.has_review_label(gh.prs[-1]) and r.admitted == 0
    asked = gh.prs[-1]["number"]
    assert gh.tick(T0 + timedelta(hours=4)).publish["route"] == "auto" and _asked_after(gh, asked) == []


# --- nothing weakened -------------------------------------------------------------------------------

def test_the_first_raise_never_admits_asks_no_one_and_routes_on_its_files(wt_dir, monkeypatch):
    gh = _sim(wt_dir, monkeypatch)
    r = gh.tick(T0)
    assert r.publish["route"] == "auto" and r.publish["auto_merge"] and r.admitted == 0
    assert not any(REPO in x for x in r.publish.get("review_reasons") or [])
    body = gh.prs[-1]["body"]
    assert f"`{REPO}`" in body and "jr-review-targets" in body and str(RID) in body
    assert "### Not admitted — no ESP target stated" in body and "Needs owner review" not in body


def test_a_failed_review_lookup_warns_and_never_aborts(wt_dir, monkeypatch):
    gh = _sim(wt_dir, monkeypatch)
    gh.list_rc = 1
    r = gh.tick(T0)
    assert not r.aborted and any("jr-review decisions" in w for w in r.warnings)
