#!/usr/bin/env python3
"""EspAtlas Jr — shared runner gates (jr/runner_gates.py, Jr full-autonomy plan, slice 3b).

One stdlib-only source of truth for the operational gates every runner entry point shares:
  - SoC thermal threshold (`DEFAULT_MAX_TEMP_MC`, `DEFAULT_THERMAL_FILE`, `EXIT_TOO_HOT`);
  - tick / build-target overlap lock (`DEFAULT_TICK_LOCK`, `EXIT_LOCKED`);
  - the UTC `jr-daily` reservation window (`DAILY_WINDOW_START`..`DAILY_WINDOW_END`, inclusive);
  - non-blocking `flock` helpers (`try_lock`, `release_lock`, `hold_lock`, `is_locked`);
  - structured JSON verdict extraction (`last_json_object`) and optional room notifications (`post_room`).

No host names, shell users, cron IDs or credential paths belong here; callers inject box-local paths
and optional room targets through environment variables.

CLI (isolated-mode safe, for shell callers such as `scripts/jr-tick.sh`):
    python3 -I jr/runner_gates.py check-thermal [--prefix jr-tick]
    python3 -I jr/runner_gates.py tick-lock-path
    python3 -I jr/runner_gates.py in-daily-window [--now 2026-11-29T16:20:00Z]
"""
from __future__ import annotations

import argparse
import errno
import fcntl
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

DEFAULT_TICK_LOCK = "/tmp/jr-tick.lock"
DEFAULT_MAX_TEMP_MC = 78000
DEFAULT_THERMAL_FILE = "/sys/class/thermal/thermal_zone0/temp"
DAILY_WINDOW_START = (15, 40)
DAILY_WINDOW_END = (17, 0)
EXIT_LOCKED = 75
EXIT_TOO_HOT = 76


def tick_lock_path(env: Mapping[str, str] | None = None) -> Path:
    """Path to the shared tick/build-targets lock file (`JR_LOCK` or `DEFAULT_TICK_LOCK`)."""
    source = os.environ if env is None else env
    raw = str(source.get("JR_LOCK") or "").strip()
    return Path(raw or DEFAULT_TICK_LOCK)


def _max_temp_limit(env: Mapping[str, str], max_temp_mc: int | None) -> int:
    if max_temp_mc is not None:
        return int(max_temp_mc)
    raw = str(env.get("JR_MAX_TEMP_MC") or "").strip()
    if raw:
        try:
            return int(raw)
        except ValueError:
            pass
    return DEFAULT_MAX_TEMP_MC


def check_thermal(
    env: Mapping[str, str] | None = None,
    thermal_file: str | Path | None = None,
    max_temp_mc: int | None = None,
) -> tuple[bool, int | None, int]:
    """Check SoC temperature against `max_temp_mc` (strict `>` blocks; fail-open when unreadable).

    Returns `(ok, temp_mc_or_none, limit_mc)`.
    """
    source = os.environ if env is None else env
    limit_mc = _max_temp_limit(source, max_temp_mc)
    if thermal_file is not None:
        path = Path(thermal_file)
    else:
        raw_path = str(source.get("JR_THERMAL_FILE") or "").strip()
        path = Path(raw_path or DEFAULT_THERMAL_FILE)
    try:
        temp_mc = int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return True, None, limit_mc
    return temp_mc <= limit_mc, temp_mc, limit_mc


def in_daily_window(now: datetime | None = None) -> bool:
    """True when `now` (in UTC) falls in the inclusive `jr-daily` window `15:40..17:00Z`."""
    moment = datetime.now(timezone.utc) if now is None else now
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    utc = moment.astimezone(timezone.utc)
    return DAILY_WINDOW_START <= (utc.hour, utc.minute) <= DAILY_WINDOW_END


def try_lock(path: Path | str) -> int | None:
    """Attempt a non-blocking exclusive `flock` on `path`.

    Returns the open file descriptor on success (caller owns closing it, or passing it via
    `pass_fds=(fd,)` to a detached child), or `None` when another holder already owns the lock.
    """
    lock_path = Path(path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o666)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    except OSError as exc:
        os.close(fd)
        if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
            return None
        raise
    return fd


def release_lock(fd: int | None) -> None:
    """Close a file descriptor returned by `try_lock` (releasing its lock if no child inherited it)."""
    if fd is None:
        return
    try:
        os.close(fd)
    except OSError:
        pass


@contextmanager
def hold_lock(path: Path | str):
    """Context manager around `try_lock`: yields `fd` (int) if acquired, or `None` if busy."""
    fd = try_lock(path)
    try:
        yield fd
    finally:
        release_lock(fd)


def is_locked(path: Path | str) -> bool:
    """Non-holding probe: True when another process holds an exclusive `flock` on `path`."""
    try:
        fd = try_lock(path)
    except OSError:
        return True
    if fd is None:
        return True
    release_lock(fd)
    return False


def last_json_object(text: str | None) -> dict | None:
    """Return the last complete JSON object in `text` (single-line or pretty-printed), or `None`."""
    if not text:
        return None
    decoder, found, idx = json.JSONDecoder(), None, 0
    while True:
        idx = text.find("{", idx)
        if idx < 0:
            return found
        try:
            obj, end = decoder.raw_decode(text, idx)
        except json.JSONDecodeError:
            idx += 1
            continue
        if isinstance(obj, dict):
            found = obj
        idx = end


def post_room(
    message: str,
    env: Mapping[str, str] | None = None,
    runner=None,
    err=None,
) -> bool:
    """Best-effort room notification via `JR_SOLVR` + `JR_ROOM`. Silent no-op when unconfigured."""
    source = os.environ if env is None else env
    solvr = str(source.get("JR_SOLVR") or "").strip()
    room = str(source.get("JR_ROOM") or "").strip()
    if not solvr or not room:
        return False
    cmd = ["bash", solvr, "room-message", room, message]
    run = runner or (lambda c: subprocess.run(c, capture_output=True, text=True, timeout=60))
    err_stream = sys.stderr if err is None else err
    try:
        res = run(cmd)
    except Exception as exc:  # noqa: BLE001 — room posting is always best-effort
        print(f"runner_gates: room post failed ({exc})", file=err_stream)
        return False
    if getattr(res, "returncode", 1) != 0:
        print(f"runner_gates: room post failed (rc={getattr(res, 'returncode', 1)})", file=err_stream)
        return False
    return True


def _parse_iso(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="runner_gates", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    ct = sub.add_parser("check-thermal", help="exit 76 if SoC temperature exceeds limit, else 0")
    ct.add_argument("--prefix", default="jr-tick", help="log prefix on stderr when skipping")

    sub.add_parser("tick-lock-path", help="print the resolved tick lock path")

    dw = sub.add_parser("in-daily-window", help="exit 0 if inside the UTC jr-daily window, else 1")
    dw.add_argument("--now", default=None, help="ISO-8601 timestamp override (default: now UTC)")

    args = ap.parse_args(argv)
    if args.cmd == "check-thermal":
        ok, temp_mc, limit_mc = check_thermal(os.environ)
        if not ok and temp_mc is not None:
            print(f"{args.prefix}: skipped, SoC at {temp_mc // 1000} °C > {limit_mc // 1000} °C", file=sys.stderr)
            return EXIT_TOO_HOT
        return 0
    if args.cmd == "tick-lock-path":
        print(str(tick_lock_path(os.environ)))
        return 0
    moment = _parse_iso(args.now) if args.now else None
    return 0 if in_daily_window(moment) else 1


if __name__ == "__main__":
    sys.exit(main())
