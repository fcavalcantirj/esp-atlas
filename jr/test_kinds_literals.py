"""No stray kind literal (Jr full-autonomy plan, slice 1): the modules that select, merge or close Jr PRs read every
branch prefix, owner label and timeout marker from jr/kinds.py, never from a copy of their own. Scans executable
string constants only (an AST walk); docstrings and comments may still name them. Does not import jr/kinds.py, so
a missing registry and a stray literal fail separately."""
import ast
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
COVERED = (
    "scripts/data_merge.py",
    "jr/chores.py",
    "jr/build_targets.py",
    "jr/build_targets_runner.py",
    "jr/agent_review.py",
    "jr/ci_watch.py",
    "jr/heal_supervisor.py",
    "jr/review_loop.py",
)
STRAY = re.compile(r"^(jr/(tick|research|demand|heal|quarantine)-|-b[ft]$|jr-(data|quarantine|timeout|review|heal)$)"
                   r"|<!-- jr-data-merge timeout -->")


def _docstrings(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                ids.add(id(first.value))
    return ids


def stray_literals(path: str, root: Path = REPO) -> list[str]:
    tree = ast.parse((root / path).read_text(encoding="utf-8"))
    docs = _docstrings(tree)
    return [f"{path}:{n.lineno} {n.value!r}" for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and STRAY.search(n.value)]


@pytest.mark.parametrize("path", COVERED)
def test_no_kind_literal_outside_the_registry(path):
    assert stray_literals(path) == []


def test_the_scan_sees_a_literal_and_ignores_a_docstring(tmp_path):
    src = 'def f():\n    """jr/tick- in a docstring"""\n    return "jr/tick-"\nX = "-bf"\nY = "jr/proposed_ledger.json"\n'
    (tmp_path / "m.py").write_text(src)
    assert sorted(s.split(" ", 1)[1] for s in stray_literals("m.py", tmp_path)) == ["'-bf'", "'jr/tick-'"]


def test_the_scan_detects_stray_heal_label(tmp_path):
    (tmp_path / "h.py").write_text('L = "jr-heal"\n', encoding="utf-8")
    assert [s.split(" ", 1)[1] for s in stray_literals("h.py", tmp_path)] == ["'jr-heal'"]
