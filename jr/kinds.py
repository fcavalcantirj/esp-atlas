"""Jr's kind registry: what each kind of Jr pull request is, who owns it, which switch allows it, and what a
timeout means for it (Jr full-autonomy plan, slice 1, 2026-11-28).

One definition, read by everything that selects, merges or closes Jr PRs, instead of a branch prefix, a label and a
switch name copied into each module. A human-only file (scripts/code_canary.py HUMAN_ONLY): changing a kind's
pattern, owner or switch is a policy act, merged by a person at an exact-head review.

Slice 1 records TODAY's behaviour; it decides nothing new. Stdlib only: the trusted merger imports it.

  kind        branch                       owner label     switch (jr/autonomy.json, kill variable)   timeout
  tick        jr/tick-<YYYYMMDD>-<HHMM>     (routed)        tick_automerge, JR_TICK_AUTOMERGE            72 h
  bf          jr/tick-<stamp>-bf            jr-data         backfill_automerge, JR_TICK_AUTOMERGE        6 h
  bt          jr/tick-<stamp>-bt            jr-data         build_target_automerge, JR_TICK_AUTOMERGE    6 h
  resolver    jr/research-resolver-<24 hex> (code)          code_automerge, JR_CODE_AUTOMERGE            none
  research    jr/research-<key>             (routed)        demand_automerge, JR_DEMAND_AUTOMERGE        none
  demand      jr/demand-<date>              (routed)        demand_automerge, JR_DEMAND_AUTOMERGE        none
  heal        jr/heal-<id>                  (routed)        code_automerge, JR_CODE_AUTOMERGE            48 h
  quarantine  jr/quarantine-<stamp>         jr-quarantine   build_target_automerge, JR_TICK_AUTOMERGE    6 h
  lab         jr/lab-<stamp>                jr-data         lab_automerge, JR_LAB                        6 h

Quarantine has NO machine path (slice 2, 2026-11-29): nothing opens those PRs yet, so jr-data-merge, the agent
reviewer and the code canary all refuse one (machine_path=False); a person merges it.

A timeout is never a veto: a machine close carries TIMEOUT_LABEL and a comment starting with TIMEOUT_MARKER
(jr/pending_prs.py coordinator_timeout). Only a person's close vetoes ("person-only" for every kind).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

TIMEOUT_LABEL = "jr-timeout"
TIMEOUT_MARKER = "<!-- jr-data-merge timeout -->"
REVIEW_LABEL = "jr-review"
DATA_LABEL = "jr-data"
QUARANTINE_LABEL = "jr-quarantine"
HEAL_LABEL = "jr-heal"

TICK_PREFIX = "jr/tick-"
RESEARCH_PREFIX = "jr/research-"
DEMAND_PREFIX = "jr/demand-"
HEAL_PREFIX = "jr/heal-"
QUARANTINE_PREFIX = "jr/quarantine-"
LAB_PREFIX = "jr/lab-"

_STAMP = r"\d{8}-\d{4}"


@dataclass(frozen=True)
class Kind:
    name: str
    pattern: re.Pattern
    prefix: str
    owner_label: str | None          # the one label that names the PR's owner, when it has one
    switch_flag: str                 # jr/autonomy.json key; on only when it is exactly true
    kill_variable: str               # repository variable; "0" is the instant kill
    timeout_hours: int | None        # a machine close after this long is a timeout (re-queue), never a veto
    veto: str = "person-only"        # who may veto: only a person's close
    machine_path: bool = True        # False: no mechanism may merge it; a person does (slice 2, 2026-11-29)

    def matches(self, branch: str) -> bool:
        return bool(self.pattern.fullmatch(branch or ""))


KINDS: dict[str, Kind] = {k.name: k for k in (
    Kind("tick", re.compile(rf"jr/tick-{_STAMP}"), TICK_PREFIX, None, "tick_automerge", "JR_TICK_AUTOMERGE", 72),
    Kind("bf", re.compile(rf"jr/tick-{_STAMP}-bf"), TICK_PREFIX, DATA_LABEL, "backfill_automerge", "JR_TICK_AUTOMERGE", 6),
    Kind("bt", re.compile(rf"jr/tick-{_STAMP}-bt"), TICK_PREFIX, DATA_LABEL, "build_target_automerge", "JR_TICK_AUTOMERGE", 6),
    # resolver work is CODE (a vendor × field extractor with its fixture and tests, SPEC-jr-review-routing §7b): the code
    # reviewer judges it and the code canary merges it; as a "research" kind nothing ever reviewed it (#2204, #2253 sat
    # as drafts from 2026-11-28). Most specific first: this pattern is also a jr/research-… branch.
    Kind("resolver", re.compile(r"jr/research-resolver-[0-9a-f]{24}"), RESEARCH_PREFIX, None, "code_automerge",
         "JR_CODE_AUTOMERGE", None),
    Kind("research", re.compile(r"jr/research-[A-Za-z0-9._-]+"), RESEARCH_PREFIX, None, "demand_automerge",
         "JR_DEMAND_AUTOMERGE", None),
    Kind("demand", re.compile(r"jr/demand-[A-Za-z0-9._-]+"), DEMAND_PREFIX, None, "demand_automerge",
         "JR_DEMAND_AUTOMERGE", None),
    # a heal PR the agent review has not passed at its head is closed as a timeout after 48 h (jr/chores.py
    # expire_heal_prs, 2026-12-13: #2767 and #2773 sat BLOCKed with nothing ever closing them)
    Kind("heal", re.compile(r"jr/heal-[A-Za-z0-9._-]+"), HEAL_PREFIX, None, "code_automerge", "JR_CODE_AUTOMERGE", 48),
    # the hardware lab's results (docs/handovers/2026-11-30-jr-hardware-lab): tested + its rail on existing recipes and
    # the logs under docs/lab/, each re-checked by scripts/check_lab.py from main's code before a merge
    Kind("lab", re.compile(rf"jr/lab-{_STAMP}"), LAB_PREFIX, DATA_LABEL, "lab_automerge", "JR_LAB", 6),
    Kind("quarantine", re.compile(r"jr/quarantine-[A-Za-z0-9._-]+"), QUARANTINE_PREFIX, QUARANTINE_LABEL,
         "build_target_automerge", "JR_TICK_AUTOMERGE", 6, machine_path=False),
)}

# The most specific pattern first: a backfill or build-target branch is also a "jr/tick-…" branch.
_ORDER = ("bf", "bt", "tick", "resolver", "research", "demand", "heal", "quarantine", "lab")


def kind_of(branch: str) -> str | None:
    """The kind of a Jr branch, by its exact shape; None for anything else (never a guess)."""
    for name in _ORDER:
        if KINDS[name].matches(branch):
            return name
    return None


def switch_on(kind: str, autonomy: dict, env) -> tuple[bool, str]:
    """(on, why) for a kind's two switches: its jr/autonomy.json flag must be exactly `true`, and its kill variable
    must not be "0". The caller passes the switch file it trusts (main's copy, never a PR's own tree)."""
    k = KINDS[kind]
    value = (autonomy or {}).get(k.switch_flag) if isinstance(autonomy, dict) else None
    if value is not True:
        return False, f"switch off: jr/autonomy.json {k.switch_flag} is {value!r}, not true"
    if str((env or {}).get(k.kill_variable, "")).strip() == "0":
        return False, f"switch off: {k.kill_variable}=0"
    return True, "both switches on"
