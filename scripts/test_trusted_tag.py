"""scripts/trusted_tag.py — the machine moves `jr-trusted` (DEPLOY.md "Moving jr-trusted", plan of 2026-12-12).

Every rule is exercised against a real git history in a temp repo (ancestry, committer dates and the gates' import
closure are git's own answers); GitHub, the remote tag and the push are fakes, so nothing here touches the network."""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

import agent_review
import code_canary as cc
import trusted_closure as tc
import trusted_tag as tt

REPO = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
SLUG = "o/r"
OWNER = "fcavalcantirj"


# --- a real git history -------------------------------------------------------------------------------------------
def _env(when: datetime | None = None, committer: tuple = ("t", "t@t")) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": committer[0],
                "GIT_COMMITTER_EMAIL": committer[1], "GIT_CONFIG_NOSYSTEM": "1", "HOME": os.environ.get("HOME", "/tmp")})
    if when is not None:
        stamp = f"@{int(when.timestamp())} +0000"
        env.update({"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp})
    return env


class History:
    """A repo whose one gate (scripts/check_claims.py) imports jr/helper.py; jr/other.py and data/ are outside it."""

    def __init__(self, path: Path):
        self.path = path
        path.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q", "-b", "main")
        self.tag = self.commit({"scripts/check_claims.py": "import helper\n", "jr/helper.py": "A = 1\n",
                                "jr/other.py": "B = 1\n", "data/x.md": "x\n"}, hours_ago=72)
        self.git("tag", "jr-trusted", self.tag)

    def git(self, *args, when=None, committer=("t", "t@t")) -> str:
        return subprocess.run(["git", *args], cwd=self.path, env=_env(when, committer), check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, files: dict, hours_ago: float, msg: str = "c", committer=("t", "t@t")) -> str:
        for rel, text in files.items():
            p = self.path / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-qm", msg, when=NOW - timedelta(hours=hours_ago), committer=committer)
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def h(tmp_path):
    return History(tmp_path / "repo")


# --- the fakes ----------------------------------------------------------------------------------------------------
def green(sha, conclusion="success", status="completed", run_id=1):
    return [{"id": run_id, "head_sha": sha, "event": "push", "status": status, "conclusion": conclusion,
             "head_branch": "main"}]


def verdict_comment(head, verdict="PASS", login="espatlas-jr"):
    body = agent_review.render_comment({"verdict": verdict, "head": head, "findings": [], "checked": ["pytest"]},
                                       "subscription")
    return {"user": {"login": login}, "body": body}


class GH:
    def __init__(self):
        self.runs, self.pulls, self.prs, self.comments, self.calls = {}, {}, {}, {}, []

    def merged(self, sha, number, by, head="a" * 40, comments=()):
        """`sha` is the merge commit of PR `number`, merged by `by` at PR head `head`."""
        self.pulls[sha] = [{"number": number, "merge_commit_sha": sha, "merged_at": "2026-12-12T00:00:00Z",
                            "head": {"sha": head}}]
        self.prs[number] = {"number": number, "merge_commit_sha": sha, "merged_at": "2026-12-12T00:00:00Z",
                            "merged_by": {"login": by}, "head": {"sha": head}}
        self.comments[number] = list(comments)

    def __call__(self, *args):
        self.calls.append(args)
        assert args[0] == "api", args
        path = args[1]
        m = re.fullmatch(rf"repos/{SLUG}/actions/workflows/validate\.yml/runs\?head_sha=([0-9a-f]{{40}})&event=push.*", path)
        if m:
            return json.dumps({"total_count": len(self.runs.get(m[1], [])), "workflow_runs": self.runs.get(m[1], [])})
        m = re.fullmatch(rf"repos/{SLUG}/commits/([0-9a-f]{{40}})/pulls.*", path)
        if m:
            return json.dumps(self.pulls.get(m[1], []))
        m = re.fullmatch(rf"repos/{SLUG}/pulls/(\d+)", path)
        if m:
            return json.dumps(self.prs[int(m[1])])
        m = re.fullmatch(rf"repos/{SLUG}/issues/(\d+)/comments.*", path)
        if m:
            return json.dumps(self.comments.get(int(m[1]), []))
        raise AssertionError(f"unexpected gh call {args}")


class Remote:
    def __init__(self, sha):
        self.sha, self.reads = sha, 0

    def __call__(self):
        self.reads += 1
        return self.sha


class Push:
    def __init__(self, remote, fail=None, lands=True):
        self.remote, self.fail, self.lands, self.calls = remote, fail, lands, []

    def __call__(self, sha, old):
        self.calls.append((sha, old))
        if self.fail:
            raise RuntimeError(self.fail)
        if self.lands:
            self.remote.sha = sha


def never(*_a, **_k):
    raise AssertionError("must not be called")


@pytest.fixture
def switch(tmp_path):
    def write(on=True):
        f = tmp_path / "autonomy.json"
        f.write_text(json.dumps({"trusted_tag_automove": on}))
        return f
    return write


def run(h, gh, switch_path, env=None, remote=None, push=None, dry_run=False, log=None):
    remote = remote or Remote(h.tag)
    return tt.decide(repo=h.path, slug=SLUG, now=NOW, env=env or {}, autonomy_path=switch_path, gh=gh,
                     remote_tag=remote, push=push if push is not None else Push(remote), main_ref="main",
                     dry_run=dry_run, log=log if log is not None else [])


# --- T1 switches --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("on", [False, None, "true"])
def test_switch_off_makes_no_github_call_and_no_push(h, switch, tmp_path, on):
    h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30)
    path = switch(on) if on is not None else tmp_path / "missing.json"
    log = []
    assert tt.decide(repo=h.path, slug=SLUG, now=NOW, env={}, autonomy_path=path, gh=never, remote_tag=never,
                     push=never, main_ref="main", log=log) == "off"
    assert log and log[0].startswith("T1 ")


def test_the_variable_at_0_is_the_kill(h, switch):
    log = []
    assert tt.decide(repo=h.path, slug=SLUG, now=NOW, env={"JR_TAG_AUTOMOVE": "0"}, autonomy_path=switch(True),
                     gh=never, remote_tag=never, push=never, main_ref="main", log=log) == "off"
    assert "JR_TAG_AUTOMOVE=0" in log[0] and log[0].startswith("T1 ")


# --- T2 the candidate ---------------------------------------------------------------------------------------------
def test_a_commit_younger_than_24_hours_is_no_candidate(h, switch):
    h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=23)
    gh, log = GH(), []
    assert run(h, gh, switch(), log=log) == "noop"
    assert gh.calls == []                                 # the soak is read from git; no run is even asked about
    assert any(line.startswith("T2 ") and "24 h" in line for line in log)


def test_a_failed_run_or_no_run_skips_to_an_older_green_commit(h, switch):
    older = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=40)
    no_run = h.commit({"data/x.md": "y\n"}, hours_ago=35)
    failed = h.commit({"data/x.md": "z\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {older: green(older), failed: green(failed, conclusion="failure")}
    gh.merged(older, 10, OWNER)
    remote = Remote(h.tag)
    push = Push(remote)
    log = []
    assert run(h, gh, switch(), remote=remote, push=push, log=log) == "moved"
    assert push.calls == [(older, h.tag)]
    assert any(failed[:8] in line and "failure" in line for line in log)
    assert any(no_run[:8] in line and "no validate push run" in line for line in log)


def test_an_unfinished_run_is_not_green(h, switch):
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {x: green(x, conclusion=None, status="in_progress")}
    assert run(h, gh, switch()) == "noop"


def test_no_green_commit_at_all_is_a_noop(h, switch):
    a = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=40)
    h.commit({"jr/helper.py": "A = 3\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {a: green(a, conclusion="failure")}
    log = []
    assert run(h, gh, switch(), log=log) == "noop"
    assert any(line.startswith("T2 ") and "no commit" in line for line in log)


def test_the_tag_at_or_past_the_newest_soaked_commit_is_a_noop(h, switch):
    h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30)
    young = h.commit({"jr/helper.py": "A = 3\n"}, hours_ago=2)
    gh = GH()
    assert run(h, gh, switch(), remote=Remote(young)) == "noop"   # a person moved it by hand: nothing to do
    assert gh.calls == []


def test_a_tag_that_is_not_an_ancestor_of_the_candidate_is_refused(h, switch):
    # the tag sits on a side branch that main merged AFTER the candidate: moving it to X would drop code back
    h.git("checkout", "-q", "-b", "side", h.tag)
    side = h.commit({"jr/other.py": "B = 9\n"}, hours_ago=60)
    h.git("checkout", "-q", "main")
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=50)
    h.git("merge", "-q", "--no-ff", "-m", "merge side", "side", when=NOW - timedelta(hours=2))
    gh = GH()
    gh.runs = {x: green(x)}
    log = []
    assert run(h, gh, switch(), remote=Remote(side), push=never, log=log) == "refuse"
    assert any(line.startswith("T2 ") and "not an ancestor" in line for line in log)


def test_a_tag_off_main_s_history_is_refused(h, switch):
    h.git("checkout", "-q", "-b", "elsewhere", h.tag)
    stray = h.commit({"jr/helper.py": "A = 7\n"}, hours_ago=60)
    h.git("checkout", "-q", "main")
    h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30)
    log = []
    assert run(h, GH(), switch(), remote=Remote(stray), push=never, log=log) == "refuse"
    assert any(line.startswith("T2 ") and "main" in line for line in log)


# --- T3 the closure diff ------------------------------------------------------------------------------------------
def test_an_unchanged_closure_is_a_noop(h, switch):
    x = h.commit({"jr/other.py": "B = 2\n", "data/x.md": "y\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {x: green(x)}
    log = []
    assert run(h, gh, switch(), push=never, log=log) == "noop"
    assert any(line.startswith("T3 ") and "unchanged" in line for line in log)


# --- T4 provenance ------------------------------------------------------------------------------------------------
def test_an_owner_merged_closure_commit_is_accepted_and_the_tag_moves(h, switch, tmp_path):
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {x: green(x)}
    gh.merged(x, 2731, OWNER)
    remote = Remote(h.tag)
    push = Push(remote)
    log = []
    assert run(h, gh, switch(), remote=remote, push=push, log=log) == "moved"
    assert push.calls == [(x, h.tag)] and remote.sha == x
    t3 = next(line for line in log if line.startswith("T3 closure"))
    files = ["jr/helper.py", "scripts/check_claims.py"]
    old_hash = tc.closure_hash(files, tc.read_ref(h.path, h.tag))
    new_hash = tc.closure_hash(files, tc.read_ref(h.path, x))
    assert old_hash in t3 and new_hash in t3 and old_hash != new_hash
    assert any(line.strip() == "jr/helper.py" for line in log)                     # the differing file is named
    assert any(line.startswith("T4 ") and "#2731" in line and "accepted" in line and OWNER in line for line in log)
    assert any(line.startswith("T5 ") and h.tag in line and x in line for line in log)


def test_a_canary_merge_with_a_trusted_pass_at_its_exact_head_is_accepted(h, switch):
    head = "b" * 40
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {x: green(x)}
    gh.merged(x, 2748, "github-actions[bot]", head=head, comments=[verdict_comment(head)])
    remote = Remote(h.tag)
    log = []
    assert run(h, gh, switch(), remote=remote, push=Push(remote), log=log) == "moved"
    assert any(line.startswith("T4 ") and "#2748" in line and "PASS" in line and head[:8] in line for line in log)


@pytest.mark.parametrize("by", ["espatlas-jr", "github-actions"])
def test_every_machine_merger_needs_the_pass(h, switch, by):
    head = "c" * 40
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {x: green(x)}
    gh.merged(x, 7, by, head=head, comments=[verdict_comment(head, login="github-actions[bot]")])
    remote = Remote(h.tag)
    assert run(h, gh, switch(), remote=remote, push=Push(remote)) == "moved"
    gh.comments[7] = []
    assert run(h, gh, switch(), remote=Remote(h.tag), push=never) == "refuse"


@pytest.mark.parametrize("comments, why", [
    ([verdict_comment("d" * 40)], "a PASS for another head"),
    ([verdict_comment("b" * 40, login="someone")], "a PASS by an untrusted author"),
    ([verdict_comment("b" * 40, verdict="BLOCK")], "a BLOCK"),
    ([verdict_comment("b" * 40), verdict_comment("b" * 40, verdict="BLOCK")], "a newer BLOCK"),
])
def test_a_machine_merge_without_a_trusted_pass_at_its_head_refuses_the_whole_move(h, switch, comments, why):
    ok = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=40)
    x = h.commit({"jr/helper.py": "A = 3\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {x: green(x)}
    gh.merged(ok, 1, OWNER)
    gh.merged(x, 2, "github-actions[bot]", head="b" * 40, comments=comments)
    log = []
    assert run(h, gh, switch(), push=never, log=log) == "refuse", why
    assert any(line.startswith("T4 ") and x[:8] in line and "REFUSED" in line for line in log)
    assert any(line.startswith("T4 ") and ok[:8] in line and "accepted" in line for line in log)


def test_a_merge_by_anyone_else_refuses(h, switch):
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {x: green(x)}
    gh.merged(x, 3, "a-collaborator", comments=[verdict_comment("a" * 40)])
    log = []
    assert run(h, gh, switch(), push=never, log=log) == "refuse"
    assert any("a-collaborator" in line and "REFUSED" in line for line in log)


def test_a_commit_of_a_pr_that_is_not_its_merge_commit_refuses(h, switch):
    # a rebase merge puts the PR's commits on main's first-parent line; only the last one is merge_commit_sha
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {x: green(x)}
    gh.pulls[x] = [{"number": 4, "merge_commit_sha": "e" * 40, "merged_at": "2026-12-12T00:00:00Z", "head": {"sha": "e" * 40}}]
    assert run(h, gh, switch(), push=never) == "refuse"


def test_a_direct_push_is_accepted(h, switch):
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {x: green(x)}                                # no PR introduced it: only an admin pushes main
    remote = Remote(h.tag)
    log = []
    assert run(h, gh, switch(), remote=remote, push=Push(remote), log=log) == "moved"
    assert any(line.startswith("T4 ") and "direct push" in line and "accepted" in line for line in log)


@pytest.mark.parametrize("committer", [("GitHub", "noreply@github.com"), ("GitHub", "web-flow@example.com"),
                                       ("someone", "noreply@github.com")])
def test_no_pr_for_a_commit_github_made_is_a_missing_association_and_refuses(h, switch, committer):
    # GitHub commits every API and UI merge as `GitHub <noreply@github.com>`; commits/{sha}/pulls can lag or come back
    # empty for one, which must never read as an admin's direct push
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30, committer=committer)
    gh = GH()
    gh.runs = {x: green(x)}
    log = []
    assert run(h, gh, switch(), push=never, log=log) == "refuse"
    assert any(line.startswith("T4 ") and x[:8] in line and "REFUSED" in line and "association missing" in line
               for line in log)


def test_no_pr_for_a_commit_the_admin_pushed_is_accepted(h, switch):
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30, committer=(OWNER, "owner@example.com"))
    gh = GH()
    gh.runs = {x: green(x)}
    remote = Remote(h.tag)
    log = []
    assert run(h, gh, switch(), remote=remote, push=Push(remote), log=log) == "moved"
    assert any(line.startswith("T4 ") and "direct push" in line and "accepted" in line and OWNER in line for line in log)


def test_only_commits_that_touch_the_closure_need_provenance(h, switch):
    data = h.commit({"data/x.md": "machine data\n"}, hours_ago=40)     # merged by the bot, no review: not the gates'
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {x: green(x)}
    gh.merged(data, 5, "espatlas-jr")
    gh.merged(x, 6, OWNER)
    remote = Remote(h.tag)
    assert run(h, gh, switch(), remote=remote, push=Push(remote)) == "moved"
    assert not any(c[1].startswith(f"repos/{SLUG}/commits/{data}") for c in gh.calls)


def test_a_new_gate_at_the_candidate_is_in_the_closure_that_provenance_reads(h, switch):
    # the gate list is read at the candidate too: a gate the running code does not list yet still has its modules checked
    add = h.commit({"scripts/trusted_closure.py": 'GATES = ("scripts/new_gate.py",)\n',
                    "scripts/new_gate.py": "import newmod\n", "jr/newmod.py": "C = 1\n"}, hours_ago=40)
    x = h.commit({"jr/newmod.py": "C = 2\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {x: green(x)}
    gh.merged(add, 8, OWNER)
    gh.merged(x, 9, "espatlas-jr")                                     # no PASS
    log = []
    assert run(h, gh, switch(), push=never, log=log) == "refuse"
    assert any(line.startswith("T4 ") and x[:8] in line and "REFUSED" in line for line in log)


# --- T5 the move --------------------------------------------------------------------------------------------------
def _movable(h):
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=30)
    gh = GH()
    gh.runs = {x: green(x)}
    gh.merged(x, 11, OWNER)
    return x, gh


def test_dry_run_never_pushes(h, switch):
    x, gh = _movable(h)
    log = []
    assert run(h, gh, switch(), push=never, dry_run=True, log=log) == "dry_run"
    assert any(line.startswith("T5 ") and "dry run" in line and x in line for line in log)


def test_a_push_failure_is_reported_not_success(h, switch):
    x, gh = _movable(h)
    remote = Remote(h.tag)
    log = []
    assert run(h, gh, switch(), remote=remote, push=Push(remote, fail="GH013 rule violations"), log=log) == "push_failed"
    assert remote.sha == h.tag and any("GH013" in line for line in log)


def test_an_ls_remote_mismatch_after_the_push_is_reported_not_success(h, switch):
    x, gh = _movable(h)
    remote = Remote(h.tag)
    log = []
    assert run(h, gh, switch(), remote=remote, push=Push(remote, lands=False), log=log) == "verify_failed"
    assert any(line.startswith("T5 ") and "ls-remote" in line for line in log)


def test_the_real_push_moves_the_tag_under_a_lease_and_ls_remote_reads_it(h, tmp_path):
    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True, env=_env())
    h.git("push", "-q", str(bare), "main", "refs/tags/jr-trusted")
    x = h.commit({"jr/helper.py": "A = 2\n"}, hours_ago=1)
    h.git("push", "-q", str(bare), "main")
    read = tt.make_remote_tag(str(bare))
    assert read() == h.tag
    tt.make_push(h.path, str(bare), key_file=None)(x, h.tag)
    assert read() == x
    with pytest.raises(RuntimeError):                                  # the lease: someone moved it meanwhile
        tt.make_push(h.path, str(bare), key_file=None)(h.tag, h.tag)
    assert read() == x


def test_the_real_push_refuses_without_the_deploy_key(h, tmp_path):
    with pytest.raises(RuntimeError, match="deploy key"):
        tt.make_push(h.path, "git@github.com:o/r.git", key_file=tmp_path / "missing.key")(h.tag, h.tag)


# --- the command --------------------------------------------------------------------------------------------------
def test_main_exit_codes_and_the_job_summary(h, switch, tmp_path, monkeypatch):
    x, gh = _movable(h)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.delenv("JR_TAG_AUTOMOVE", raising=False)
    args = ["--repo", str(h.path), "--main-ref", "main", "--repo-slug", SLUG, "--autonomy", str(switch())]
    remote = Remote(h.tag)
    assert tt.main(args, gh=gh, remote_tag=remote, push=Push(remote), now=NOW) == 0
    text = summary.read_text()
    assert "moved" in text and h.tag in text and x in text and "jr/helper.py" in text and "#11" in text
    remote = Remote(h.tag)
    assert tt.main(args, gh=gh, remote_tag=remote, push=Push(remote, fail="denied"), now=NOW) == 1

    def broken(*_a):
        raise tt.Unreadable("gh api: HTTP 502")
    assert tt.main(args, gh=broken, remote_tag=Remote(h.tag), push=never, now=NOW) == 2
    assert tt.main(args + ["--dry-run"], gh=gh, remote_tag=Remote(h.tag), push=never, now=NOW) == 0


def test_the_mover_is_a_trusted_gate_and_human_only():
    assert "scripts/trusted_tag.py" in tc.GATES
    assert cc.is_human_only("scripts/trusted_tag.py")


def test_the_workflow_runs_the_tag_s_mover_from_main_with_the_key_in_its_environment():
    wf = yaml.safe_load((REPO / ".github" / "workflows" / "trusted-tag.yml").read_text())
    on = wf[True]
    assert on["workflow_run"]["workflows"] == ["validate", "agent-review"]
    assert on["workflow_run"]["types"] == ["completed"] and on["workflow_run"]["branches"] == ["main"]
    assert on["workflow_dispatch"]["inputs"]["dry_run"]["type"] == "boolean"
    assert wf["permissions"] == {"contents": "read", "actions": "read", "pull-requests": "read"}
    (name, job), = wf["jobs"].items()
    assert wf.get("concurrency", job.get("concurrency")) == {"group": "trusted-tag", "cancel-in-progress": False}
    assert job["environment"] == "jr-trusted-tag"
    assert "vars." not in str(job.get("if", ""))                       # the kill variable is read by the script
    steps = job["steps"]
    runs = [str(s.get("run", "")) for s in steps]
    mover = next(i for i, r in enumerate(runs) if "python3 -I trusted/scripts/trusted_tag.py --repo main" in r)
    main_checkout = next(s for s in steps if (s.get("with") or {}).get("path") == "main")
    assert main_checkout["with"]["fetch-depth"] == 0 and main_checkout["with"]["persist-credentials"] is False
    key = next(i for i, s in enumerate(steps) if "JR_TRUSTED_TAG_KEY" in str(s.get("env", "")))
    assert steps[key]["env"]["JR_TRUSTED_TAG_KEY"] == "${{ secrets.JR_TRUSTED_TAG_KEY }}" and "600" in runs[key]
    assert steps[mover]["env"]["JR_TAG_AUTOMOVE"] == "${{ vars.JR_TAG_AUTOMOVE }}"
    assert key < mover < len(steps) - 1
    assert steps[-1].get("if") == "always()" and "rm -f" in runs[-1]


def test_an_agent_review_run_started_by_a_comment_does_not_start_the_mover():
    # anyone can comment on a public repo; the runner's hourly agent-review dispatch and validate's push runs still do
    wf = yaml.safe_load((REPO / ".github" / "workflows" / "trusted-tag.yml").read_text())
    (_name, job), = wf["jobs"].items()
    cond = " ".join(str(job["if"]).split())
    assert "github.ref == 'refs/heads/main'" in cond
    assert "(github.event_name != 'workflow_run' || github.event.workflow_run.event != 'issue_comment')" in cond
