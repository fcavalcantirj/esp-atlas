"""The daily runner asks GitHub once per run for each deterministic branch listing (SPEC-demand-work-consumer.md,
"One remote read per run", 2026-12-23): every class pass judges the same answers, an answer GitHub did not give is
asked again by the next pass, and every other call still reaches GitHub each time.

Same discipline as test_demand_run_closure.py: git/gh are recorders and the miner is a fake writing the REAL
2026-11-06 snapshot and the frozen real queue into the worktree.

Run: cd jr && python3 -m pytest test_demand_run_remote_once.py -v
"""
from __future__ import annotations

import demand_run
from test_demand_run import Proc, norm_calls, recorder
from test_demand_run_closure import gh_all, pam_unchanged, run, tree


def listings(calls):
    return [c for c in calls
            if c[:3] == ("pr", "list", "--head") or (c[:1] == ("api",) and "/git/matching-refs/heads/" in c[1])]


def test_a_run_asks_for_each_branch_listing_once_whatever_its_passes_ask(tmp_path):
    root, gh = tree(tmp_path), gh_all()
    res = run(root, gh=gh, pam_refresh=pam_unchanged)
    assert res.aborted == "" and res.published is True
    asked = listings(norm_calls(gh))
    assert asked and len(asked) == len(set(asked)), sorted(asked)
    assert " · then " in res.work                      # more than one class pass judged those answers


def test_a_listing_github_did_not_answer_is_asked_again_by_the_next_pass(tmp_path):
    root, ok = tree(tmp_path), gh_all()
    refused = []

    def gh(*args):
        if args[:1] == ("api",) and "/git/matching-refs/heads/" in args[1] and not refused:
            refused.append(args)
            ok.calls.append(args)
            return Proc(returncode=1, stdout="")
        return ok(*args)

    res = run(root, gh=gh, pam_refresh=pam_unchanged)
    branch_listings = [c for c in listings(norm_calls(ok)) if c[:1] == ("api",)]
    assert len(branch_listings) == 2                    # refused once, asked again by the next pass, then kept
    assert "deterministic branch listing failed or unreadable" in res.work.split(" · then ")[0]


def test_only_the_branch_listings_are_kept_every_other_call_reaches_github():
    gh = recorder({("pr", "list"): (0, "[]"), ("pr", "view"): (0, "{}"), ("api",): (0, "[]")})
    reads = demand_run._reads_once(gh)
    head = ("pr", "list", "--head", "jr/research-x", "--state", "all", "--limit", "100", "--json", "number,url")
    refs = ("api", "repos/o/r/git/matching-refs/heads/jr/research-", "--paginate")
    others = [("pr", "view", "7", "--json", "state"), ("pr", "list", "--state", "open", "--limit", "500"),
              ("api", "repos/o/r/pulls/7/files", "--paginate"), ("pr", "create", "--title", "t")]
    for _ in range(3):
        for args in (head, refs, *others):
            assert reads(*args).returncode == 0
    assert gh.calls.count(head) == 1 and gh.calls.count(refs) == 1
    assert all(gh.calls.count(args) == 3 for args in others)


def test_a_listing_answer_that_does_not_read_as_json_is_asked_again():
    head = ("pr", "list", "--head", "jr/research-x", "--state", "all", "--limit", "100", "--json", "number,url")
    gh = recorder({head: (0, '[{"url": "https://github.com/o/r/pull/1"')})       # cut short, exit 0
    reads = demand_run._reads_once(gh)
    for _ in range(3):
        reads(*head)
    assert gh.calls.count(head) == 3
