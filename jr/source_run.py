"""EspAtlas Jr — the daily dead-source report (RED skeleton: SPEC-demand-work-consumer.md "Dead-source work")."""
from __future__ import annotations

from dataclasses import dataclass, field

STATE_PATH = "docs/demand/source-report.json"


@dataclass
class RefreshResult:
    status: str
    changed_paths: tuple = ()
    error: str = ""
    counts: dict = field(default_factory=dict)
    complete: bool = False


def refresh_worktree(wt_path, *, now, **kw):
    raise NotImplementedError("RED: the dead-source report is not built yet")
