"""EspAtlas Jr — the part of a `socs` widening the receipt guard would accept (jr/widening_proof.py).

The trusted gate (scripts/receipt_guard.py, rule E3) lets a tick PR edit an existing firmware record only as an
append-only chip widening whose every added chip a cited line of the firmware's own repository proves, read live and
resolved by the pinned PlatformIO (receipt_guard.chip_widening). A widening cited by a release page, a manifest JSON
or a workflow file can never merge by itself (#3250 #3251 #3264 #3312 #3316), so stage_boardmap writes only what the
gate accepts (plan 2026-12-31-jr-e3-widening):

  each candidate (chip, page) is the record writers.merge_socs would write, judged by the gate's own chip_widening on a
  throwaway git repo holding (the record now, the candidate), best page first; the first page the gate accepts
  proves its chip, and two or more proven chips are judged once more together. Every page is examined (no cap that
  would file an unexamined page as refused): a page that is not a line of the own repo is refused before any read,
  and the guard's reads are kept for the firmware's check (`_once`), so each further page costs one PlatformIO run,
  no upstream call. A chip no page proves is not written: its signal stays in signals.json.

Anything the gate cannot read (Unreadable: a fetch failure, no PlatformIO; a transport error or garbled answer; the
tick budget) widens nothing this tick, fail closed: the next tick tries again. A tree the guard refuses to read
whole (a symlink, a truncated tree) is the guard's verdict, not a read failure: nothing widened, the signal kept,
and the firmware waits for its next FRESH_DAYS turn rather than being re-picked every tick. Every read goes through
the caller's `api` / `raw_bytes`, so the tick charges each call it makes, and the firmware's own call cap holds it
(CallCapSpent: fail closed, nothing widened, retried at the next FRESH_DAYS turn like a refused tree). A guard
evaluation after the first reads only kept answers, which no budget wrapper sees, so the caller's `check_time` (the
tick's clock) is asked before each one: a spent tick stops the check like a spent call budget.
"""
from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

import writers
from budget import BudgetExceeded

_SCRIPTS = str(Path(__file__).resolve().parent.parent / "scripts")


def _guard():
    if _SCRIPTS not in sys.path:
        sys.path.insert(0, _SCRIPTS)
    import receipt_guard  # noqa: E402  (scripts/, imported late: it imports jr/ itself)
    return receipt_guard


def default_raw_bytes(url: str) -> bytes | None:
    """The guard's own byte reader: the cited files exactly as PlatformIO will read them in CI."""
    return _guard().default_raw_bytes(url)


class CallCapSpent(BudgetExceeded):
    """The firmware's own call cap (stage_boardmap.map_one's max_calls) is spent: the read is not made, the check
    stops and nothing is widened. Not a transient failure: the same repo spends the same cap next tick, so the
    firmware waits for its next FRESH_DAYS turn rather than being re-picked every tick."""


class RecordRefused(ValueError):
    """merge_socs refuses the record itself (not a list, ...): any other ValueError is a garbled upstream answer."""


def _scratch_env() -> dict[str, str]:
    """The environment for a git call on the throwaway repo: no GIT_* variable of the caller (GIT_DIR, GIT_WORK_TREE,
    GIT_INDEX_FILE, GIT_CONFIG_*, ... would point `add -A` / `commit` at the caller's checkout), no global or system
    config (a template dir, a hook path)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return {**env, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}


REPO_SELECTION = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                  "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE", "GIT_CEILING_DIRECTORIES",
                  "GIT_DISCOVERY_ACROSS_FILESYSTEM", "GIT_PREFIX")


@contextlib.contextmanager
def _scratch_process_env():
    """The process environment without the caller's git repo-selection variables (REPO_SELECTION) while the receipt
    guard runs its own git on the throwaway repo (it inherits os.environ); PATH, tokens and the rest are kept.
    Restored afterwards, whatever happens."""
    saved = dict(os.environ)
    for name in REPO_SELECTION:
        os.environ.pop(name, None)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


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
                            "-c", "core.hooksPath=/dev/null", *args], cwd=self.repo, env=_scratch_env(),
                           capture_output=True, text=True, timeout=60)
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
    judged: tuple = ()        # the chips the gate gave a verdict (proved or refused), a page of theirs read


def _once(read):
    """`read`, each answer kept for one firmware's check: the guard reads the same tree and files at one pinned commit
    for every page it judges. A failed read is not kept: it raises, and the check stops."""
    seen: dict = {}

    def kept(key):
        if key not in seen:
            seen[key] = read(key)
        return seen[key]
    return kept


def _first_accepted(candidates: dict[str, list[str]], refusal) -> tuple[dict, dict]:
    """({chip: the first page the gate accepts}, {chip: why its best page was refused}), every page examined."""
    proven: dict[str, str] = {}
    unproven = {chip: "no citable signal" for chip, pages in candidates.items() if not pages}
    for chip in sorted(candidates):
        for page in candidates[chip]:
            why = refusal([chip], [page])
            if why is None:
                proven[chip] = page
                break
            unproven.setdefault(chip, why)
    return proven, unproven


def provable(fmd: Path, candidates: dict[str, list[str]], today: str, *, catalog: dict, api,
             raw_bytes, check_time=lambda: None) -> Proof:
    """The widening of `fmd` the receipt guard accepts, from `candidates` ({added chip: the pages that may prove it,
    best first}), every page examined. `check_time` is called before each guard evaluation and raises BudgetExceeded
    once the tick's time is spent. A record merge_socs refuses raises RecordRefused (a ValueError)."""
    files: dict = {}      # the guard's per-run cache: one metadata read and one commit per run
    api, raw_bytes = _once(api), _once(raw_bytes)
    chips, urls, unproven = [], [], {}
    every = ",".join(sorted(candidates))
    try:
        rg = _guard()
        with tempfile.TemporaryDirectory(prefix="jr-widening-") as tmp:
            scratch = _Scratch(Path(tmp), fmd)

            def refusal(cs: list[str], us: list[str]) -> str | None:
                check_time()
                head = scratch.candidate(cs, us, today)
                with _scratch_process_env():
                    ok, why = rg.chip_widening(scratch.repo, scratch.base, head, scratch.rel, catalog=catalog,
                                               files=files, api=api, raw_bytes=raw_bytes)
                return None if ok is not None else why

            proven, unproven = _first_accepted(candidates, refusal)
            chips, urls = sorted(proven), [proven[c] for c in sorted(proven)]
            why = refusal(chips, urls) if len(chips) > 1 else None   # one chip: its own check was the verdict
            judged = tuple(sorted(chip for chip, pages in candidates.items() if pages))
    except RecordRefused:
        raise
    except CallCapSpent as e:
        return Proof([], [], [f"socs not widened (+{every}): the firmware's call cap is spent, retried at its next "
                              f"FRESH_DAYS turn ({e})"], False)
    except BudgetExceeded as e:
        return Proof([], [], [f"socs not widened (+{every}): tick budget ran out, retried next tick ({e})"], True)
    except Exception as e:  # noqa: BLE001 — Unreadable, an import or transport error: no verdict, no widening
        return Proof([], [], [f"socs not widened (+{every}): upstream unreadable, retried next tick "
                              f"({type(e).__name__}: {str(e)[:120]})"], True)
    if why is not None:
        return Proof([], [], [f"socs not widened (+{every}): the receipt guard refuses them together ({why[:160]})"],
                     False, judged)
    return Proof(chips, urls, [f"socs not widened (+{chip}): no cited page the receipt guard accepts ({why[:160]})"
                               for chip, why in sorted(unproven.items()) if chip not in chips], False, judged)
