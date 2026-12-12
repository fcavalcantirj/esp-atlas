"""RED stub: the board-universe lead builder (SPEC-demand-work-consumer.md "Universe work")."""
from __future__ import annotations


class UniverseError(ValueError):
    pass


def generic_definition(entry) -> bool:
    raise NotImplementedError


def build(universe, *, boards, aliases, socs, brands):
    raise NotImplementedError


def provenance(state, lead, listed_on):
    raise NotImplementedError


def read(root):
    raise NotImplementedError
