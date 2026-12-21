"""Deterministic physical-net construction from logical net aliases.

The source netlist format can name the same electrical component more than
once (for example ``__port/*`` and ``__split/*``).  A physical DEF terminal,
however, has exactly one net owner.  This module unions complete components;
it never resolves an alias by discarding one of its connections.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable


Terminal = tuple[str, str]


def normalize_components(
    nets: Iterable[tuple[str, Iterable[Terminal], Iterable[Terminal]]],
) -> tuple[dict[str, object], ...]:
    """Return one deterministically named net per electrical component.

    Each input item is ``(name, connections, drivers)`` with physical
    ``(cell, pin)`` terminals.  Top-level terminals use ``("PIN", name)``.
    Connections and driver identities are stable sets.  Distinct drivers on
    one component are an electrical error, not an alias-resolution choice.
    """
    items = [(name, tuple(connections), tuple(drivers))
             for name, connections, drivers in nets]
    parent = list(range(len(items)))

    def root(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        left, right = root(left), root(right)
        if left == right:
            return
        # Index order is input-independent because _nets supplies sorted
        # names.  Keeping the lower root also makes intermediate state stable.
        if left > right:
            left, right = right, left
        parent[right] = left

    owners: dict[Terminal, list[int]] = defaultdict(list)
    for index, (_, connections, _) in enumerate(items):
        for terminal in set(connections):
            owners[terminal].append(index)
    for indices in owners.values():
        first = indices[0]
        for other in indices[1:]:
            union(first, other)

    groups: dict[int, list[int]] = defaultdict(list)
    for index in range(len(items)):
        groups[root(index)].append(index)

    result = []
    for indices in groups.values():
        name = min(items[index][0] for index in indices)
        connections = sorted({terminal for index in indices
                              for terminal in items[index][1]})
        drivers = {terminal for index in indices for terminal in items[index][2]}
        if len(drivers) > 1:
            detail = ", ".join(f"{cell}/{pin}" for cell, pin in sorted(drivers))
            raise ValueError(
                f"electrical component {name!r} has multiple drivers: {detail}")
        result.append({"name": name, "connections": connections})
    return tuple(sorted(result, key=lambda net: net["name"]))
