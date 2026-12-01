"""The launcher and the heal supervisor start the coding delegate through jr/model_lanes.py (OpenAI first, the Claude
delegate on a provider failure, with the caller's exact arguments). SPEC-model-providers.md, amendment 2026-11-30."""
from __future__ import annotations

from pathlib import Path

import heal_supervisor as sup
import launcher

LANES = str(Path(launcher.__file__).resolve().parent / "model_lanes.py")


def test_the_launcher_runs_model_lanes_delegate_with_the_claude_delegate_as_fallback():
    argv = launcher.delegate_argv({"JR_DELEGATE": "/d/delegate.py", "JR_DELEGATE_PYTHON": "/d/py",
                                   "JR_LANES_PYTHON": "/l/py"}, Path("/c"), "jr/research-k", "2026-11-30", "k", "TASK")
    assert argv[:6] == ["/l/py", LANES, "delegate", "--fallback-python", "/d/py", "--fallback-delegate"]
    tail = argv[argv.index("--") + 1:]
    assert tail == ["--repo", "/c", "--branch", "jr/research-k", "--background", "--message",
                    "jr-daily executor 2026-11-30 k", "--task", "TASK"]


def test_the_launcher_uses_the_delegate_python_when_no_lanes_python_is_set():
    argv = launcher.delegate_argv({"JR_DELEGATE": "d", "JR_DELEGATE_PYTHON": "/d/py"}, Path("/c"), "b", "t", "k", "T")
    assert argv[0] == "/d/py"


def test_the_heal_supervisor_runs_model_lanes_delegate_with_its_old_arguments_after_the_separator():
    m = {"delegate": "/d/delegate.py", "delegate_python": "/d/py", "lanes_python": "/l/py", "clone": "/c"}
    argv = sup.delegate_cmd(m, "abc123", "TASK")
    assert argv[:3] == ["/l/py", str(Path(sup.__file__).resolve().parent / "model_lanes.py"), "delegate"]
    assert argv[argv.index("--fallback-delegate") + 1] == "/d/delegate.py"
    assert argv[argv.index("--") + 1:] == ["--repo", "/c", "--no-merge", "--background", "--message",
                                           "jr-heal incident abc123", "--task", "TASK"]
