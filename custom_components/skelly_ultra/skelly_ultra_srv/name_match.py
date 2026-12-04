"""Finding devices by name, the same way for every endpoint."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TypeVar

_T = TypeVar("_T")


def match_name(wanted: str, candidates: Iterable[tuple[str | None, _T]]) -> list[_T]:
    """Return the candidates named wanted, ignoring case.

    Without such a candidate, falls back to a name that contains wanted, but
    only if exactly one does. More than one result means the name is
    ambiguous.
    """
    wanted = wanted.casefold()
    if not wanted:
        return []
    named = [(name.casefold(), item) for name, item in candidates if name]
    exact = [item for name, item in named if name == wanted]
    if exact:
        return exact
    partial = [item for name, item in named if wanted in name]
    return partial if len(partial) == 1 else []
