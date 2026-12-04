"""scripts/trusted_closure.py and the HUMAN_ONLY / TAG_PINNED split (Jr autonomy slice 4, 2026-11-30).

The drift test: every module a trusted gate can import is either HUMAN_ONLY (only a person merges it) or TAG_PINNED
(agents edit it on main; the gates run it from the `jr-trusted` tag), and nothing listed has fallen out of the
closure. A new import in a gate, or a stale list entry, fails here."""
from __future__ import annotations

import subprocess
from pathlib import Path

import code_canary as cc
import trusted_closure as tc

REPO = Path(__file__).resolve().parent.parent


def test_every_gate_module_is_human_only_or_tag_pinned_and_nothing_listed_is_stale():
    closure = set(tc.gate_closure(REPO))
    listed_py = {p for p in cc.HUMAN_ONLY + cc.TAG_PINNED if p.endswith(".py")} - set(cc.HUMAN_ONLY_NOT_IMPORTED)
    under_dir = {p for p in closure if any(h.endswith("/") and p.startswith(h) for h in cc.HUMAN_ONLY + cc.TAG_PINNED)}
    assert not closure & set(cc.HUMAN_ONLY_NOT_IMPORTED)       # one that a gate imports belongs in the check above
    assert set(cc.HUMAN_ONLY_NOT_IMPORTED) <= set(cc.HUMAN_ONLY)
    assert sorted(closure - listed_py - under_dir) == []      # uncovered: a gate imports something no list names
    assert sorted(listed_py - closure) == []                  # stale: listed, but no gate imports it any more
    assert not set(cc.HUMAN_ONLY) & set(cc.TAG_PINNED)


def test_the_gate_list_is_every_python_entry_point_the_workflows_run_for_a_verdict():
    import re
    workflows = "\n".join(p.read_text(encoding="utf-8") for p in (REPO / ".github" / "workflows").glob("*.yml"))
    run = set(re.findall(r"python3? (?:-I )?(?:trusted/)?((?:scripts|jr)/[A-Za-z0-9_]+\.py)", workflows))
    not_gates = {"scripts/validate.py", "scripts/firmware_floor_audit.py", "scripts/build_index.py",
                 "scripts/firmware_boards_audit.py", "scripts/new_link_check.py", "scripts/check_sources_live.py"}
    assert sorted(run - not_gates) == sorted(tc.GATES)


def test_no_gate_hides_an_import_behind_a_dynamic_name():
    assert sorted({d for g in tc.GATES for d in tc.closure(REPO, g)[1]}) == []


def _tree(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return tmp_path


def test_the_walk_follows_local_relative_and_literal_dynamic_imports(tmp_path):
    root = _tree(tmp_path, {
        "scripts/gate.py": "import os\ndef f():\n    import helper\nimportlib.import_module('dyn')\nimportlib.import_module(x)\n",
        "jr/helper.py": "from pkg.sub import thing\n",
        "jr/dyn.py": "",
        "apps/core/src/pkg/__init__.py": "",
        "apps/core/src/pkg/sub.py": "from . import other\n",
        "apps/core/src/pkg/other.py": "",
        "jr/unused.py": "",
    })
    mods, dynamic = tc.closure(root, "scripts/gate.py")
    assert mods == ["apps/core/src/pkg/__init__.py", "apps/core/src/pkg/other.py", "apps/core/src/pkg/sub.py",
                    "jr/dyn.py", "jr/helper.py", "scripts/gate.py"]
    assert dynamic == ["scripts/gate.py:5"]


def test_skew_names_the_files_that_differ_and_the_hash_moves_with_them(tmp_path):
    tag = _tree(tmp_path / "tag", {"scripts/gate.py": "import helper\n", "jr/helper.py": "A = 1\n"})
    main = _tree(tmp_path / "main", {"scripts/gate.py": "import helper\n", "jr/helper.py": "A = 1\n"})
    same = tc.verdict_skew("scripts/gate.py", tag, tc.read_dir(main))
    assert same["differ"] == [] and same["own"] == same["main"]
    (main / "jr" / "helper.py").write_text("A = 2\n")                 # a resolver fix lands on main, not at the tag
    moved = tc.verdict_skew("scripts/gate.py", tag, tc.read_dir(main))
    assert moved["differ"] == ["jr/helper.py"] and moved["own"] != moved["main"] and moved["own"] == same["own"]
    (main / "jr" / "helper.py").unlink()
    assert tc.verdict_skew("scripts/gate.py", tag, tc.read_dir(main))["differ"] == ["jr/helper.py"]


def test_the_diff_command_lists_closure_modules_that_differ_between_refs(tmp_path):
    repo = _tree(tmp_path, {"scripts/check_claims.py": "import helper\n", "jr/helper.py": "A = 1\n", "jr/other.py": "B=1\n"})
    for g in tc.GATES:
        if not (repo / g).exists():
            (repo / g).parent.mkdir(parents=True, exist_ok=True)
            (repo / g).write_text("")
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True).stdout  # noqa: E731
    git("init", "-q", "-b", "main")
    git("-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
    git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "a")
    git("tag", "jr-trusted")
    (repo / "jr" / "helper.py").write_text("A = 2\n")
    (repo / "jr" / "other.py").write_text("B = 2\n")                   # outside the closure: never listed
    git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "b")
    files = sorted(set(tc._closure_at(repo, "jr-trusted")) | set(tc._closure_at(repo, "main")))
    assert "jr/helper.py" in files and "jr/other.py" not in files
    assert tc.skew(files, tc.read_ref(repo, "jr-trusted"), tc.read_ref(repo, "main")) == ["jr/helper.py"]
