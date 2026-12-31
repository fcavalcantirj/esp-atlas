"""EspAtlas Jr — the part of a `socs` widening the receipt guard would accept (jr/widening_proof.py).

The trusted gate (scripts/receipt_guard.py, rule E3) lets a tick PR edit an existing firmware record only as an
append-only chip widening whose every added chip a cited line of the firmware's own repository proves, read live and
resolved by the pinned PlatformIO (receipt_guard.chip_widening). A widening cited by a release page, a manifest JSON
or a workflow file can never merge by itself (#3250 #3251 #3264 #3312 #3316), so stage_boardmap writes only what the
gate accepts (plan 2026-12-31-jr-e3-widening):

  each candidate (chip, page) is the record writers.merge_socs would write, judged by the gate's own chip_widening on a
  throwaway git repo holding (the record now, the candidate), every chip's best page before any chip's second; the
  first page the gate accepts proves its chip, and the proven chips are judged once more together. A chip no page
  proves is not written: its signal stays in signals.json.

Anything the gate cannot read (Unreadable: a fetch failure, no PlatformIO; a transport error or garbled answer; the
tick budget) widens nothing this tick, fail closed: the next tick tries again. A tree the guard refuses to read
whole (a symlink, a truncated tree) is the guard's verdict, not a read failure: nothing widened, the signal kept,
and the firmware waits for its next FRESH_DAYS turn rather than being re-picked every tick. Every read goes through
the caller's `api` / `raw_bytes`, so the tick charges each call.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

import writers
from budget import BudgetExceeded

MAX_CHECKS = 8        # gate runs per firmware per tick: each may fetch the build config and run PlatformIO

_SCRIPTS = str(Path(__file__).resolve().parent.parent / "scripts")


def _guard():
    if _SCRIPTS not in sys.path:
        sys.path.insert(0, _SCRIPTS)
    import receipt_guard  # noqa: E402  (scripts/, imported late: it imports jr/ itself)
    return receipt_guard


def default_raw_bytes(url: str) -> bytes | None:
    """The guard's own byte reader: the cited files exactly as PlatformIO will read them in CI."""
    return _guard().default_raw_bytes(url)


class RecordRefused(ValueError):
    """merge_socs refuses the record itself (not a list, ...): any other ValueError is a garbled upstream answer."""


class _Scratch:
    """A throwaway git repo: the record as it is now at `base`, each candidate one commit on top of it."""

    def __init__(self, tmp: Path, fmd: Path):
        self.repo, self.fmd = tmp, fmd
        self.rel = f"data/firmware/{fmd.parent.name}/firmware.md"
        (tmp / self.rel).parent.mkdir(parents=True)
        self._git("init", "-q")
        shutil.copyfile(fmd, tmp / self.rel)
        self.base = self._commit()

    def _git(self, *args: str) -> str:
        p = subprocess.run(["git", "-c", "user.name=jr", "-c", "user.email=jr@localhost", "-c", "commit.gpgsign=false",
                            "-c", "core.hooksPath=/dev/null", *args], cwd=self.repo, capture_output=True, text=True,
                           timeout=60)
        if p.returncode != 0:
            raise RuntimeError(f"scratch git {args[0]}: {p.stderr.strip()[:200]}")
        return p.stdout

    def _commit(self) -> str:
        self._git("add", "-A")
        self._git("commit", "-q", "--allow-empty", "-m", "candidate")
        return self._git("rev-parse", "HEAD").strip()

    def candidate(self, chips: list[str], urls: list[str], today: str) -> str:
        """The commit holding what merge_socs writes for (chips, urls) on the record as it is now."""
        shutil.copyfile(self.fmd, self.repo / self.rel)
        try:
            writers.merge_socs(self.repo / self.rel, chips, urls, today)
        except ValueError as e:
            raise RecordRefused(str(e)) from e
        return self._commit()


class Proof(NamedTuple):
    chips: list[str]          # the chips to add, in order
    urls: list[str]           # the page proving each
    notes: list[str]          # every chip left out, and why
    unreadable: bool          # the gate could not read upstream (or the budget ran out): retry next tick


def _first_accepted(candidates: dict[str, list[str]], refusal) -> tuple[dict, dict]:
    """({chip: the first page the gate accepts}, {chip: why none did}), at most MAX_CHECKS gate runs, every chip's
    best page before any chip's second: a chip with many unprovable pages never starves the others."""
    proven: dict[str, str] = {}
    unproven = {chip: "no citable signal" for chip, pages in candidates.items() if not pages}
    checks = 0
    for rank in range(max(map(len, candidates.values()), default=0)):
        for chip in sorted(c for c, pages in candidates.items() if c not in proven and rank < len(pages)):
            if checks >= MAX_CHECKS:
                unproven.setdefault(chip, f"{MAX_CHECKS} pages checked this tick")
                continue
            checks += 1
            why = refusal([chip], [candidates[chip][rank]])
            if why is None:
                proven[chip] = candidates[chip][rank]
            else:
                unproven.setdefault(chip, why)
    return proven, unproven


def provable(fmd: Path, candidates: dict[str, list[str]], today: str, *, catalog: dict, api,
             raw_bytes) -> Proof:
    """The widening of `fmd` the receipt guard accepts, from `candidates` ({added chip: the pages that may prove it,
    best first}); at most MAX_CHECKS gate runs. A record merge_socs refuses raises RecordRefused (a ValueError)."""
    files: dict = {}      # the guard's per-run cache: one metadata read and one commit per run
    chips, urls, unproven = [], [], {}
    every = ",".join(sorted(candidates))
    try:
        rg = _guard()
        with tempfile.TemporaryDirectory(prefix="jr-widening-") as tmp:
            scratch = _Scratch(Path(tmp), fmd)

            def refusal(cs: list[str], us: list[str]) -> str | None:
                ok, why = rg.chip_widening(scratch.repo, scratch.base, scratch.candidate(cs, us, today), scratch.rel,
                                           catalog=catalog, files=files, api=api, raw_bytes=raw_bytes)
                return None if ok is not None else why

            proven, unproven = _first_accepted(candidates, refusal)
            chips, urls = sorted(proven), [proven[c] for c in sorted(proven)]
            why = refusal(chips, urls) if chips else None
    except RecordRefused:
        raise
    except BudgetExceeded as e:
        return Proof([], [], [f"socs not widened (+{every}): tick budget ran out, retried next tick ({e})"], True)
    except Exception as e:  # noqa: BLE001 — Unreadable, an import or transport error: no verdict, no widening
        return Proof([], [], [f"socs not widened (+{every}): upstream unreadable, retried next tick "
                              f"({type(e).__name__}: {str(e)[:120]})"], True)
    if why is not None:
        return Proof([], [], [f"socs not widened (+{every}): the receipt guard refuses them together ({why[:160]})"],
                     False)
    return Proof(chips, urls, [f"socs not widened (+{chip}): no cited page the receipt guard accepts ({why[:160]})"
                               for chip, why in sorted(unproven.items()) if chip not in chips], False)
