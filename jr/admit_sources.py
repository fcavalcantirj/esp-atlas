"""EspAtlas Jr — the admit lane's candidate sources beyond the Launcher catalog (SPEC-espatlas-jr.md §3b).
RED stub: the contract is jr/test_admit_sources.py."""
from __future__ import annotations


def load(path=None) -> dict:
    raise NotImplementedError


def slot(now, src: dict) -> tuple[str, int]:
    raise NotImplementedError
