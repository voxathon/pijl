"""Liberty-derived zero-time ordering for changed primary inputs.

The transistor engine remains responsible for all values and state. Ordering
only prevents a simultaneous user event from exposing an artificial mixture of
an old control and a new data/clock value during its internal event deltas.
"""
from __future__ import annotations

from typing import Callable, Iterable, Mapping

from ..cells.boolean import parse_expression
from ..cells.model import CellPart

EventOrder = Callable[[Mapping[str, str], Mapping[str, str]], list[str]]


def input_ranks(part: CellPart) -> dict[str, int]:
    """Return asynchronous-control < data/enable < clock semantic ranks."""
    ranks = {name: 1 for name in part.inputs}
    memory = part.memory
    if memory is not None:
        for expression in (memory.clear, memory.preset):
            if expression:
                for name in parse_expression(expression).names():
                    if name in ranks:
                        ranks[name] = 0
        data = memory.next_state if memory.kind == "ff" else memory.data_in
        if data:
            for name in parse_expression(data).names():
                if name in ranks:
                    ranks[name] = 1
        if memory.enable:
            for name in parse_expression(memory.enable).names():
                if name in ranks:
                    ranks[name] = 1
        if memory.clocked_on:
            for name in parse_expression(memory.clocked_on).names():
                if name in ranks:
                    ranks[name] = 2
    return ranks


def _order(ranks: Mapping[str, int], declaration: Iterable[str],
           previous: Mapping[str, str], requested: Mapping[str, str]) -> list[str]:
    changed = [name for name in declaration if name in requested and requested[name] != previous.get(name)]
    # Old code used reversed declaration order. Keep that deterministic tie
    # breaker, but apply the low-to-high semantic ranks: asynchronous controls,
    # then enable/data, then clock.  In particular, an enable released on a
    # clock edge must close the input path before that edge is evaluated.
    return sorted(changed, key=lambda name: (ranks.get(name, 1),
                                             -tuple(declaration).index(name)))


def sequential_event_order(part: CellPart) -> EventOrder:
    ranks = input_ranks(part)
    declaration = tuple(part.inputs)
    return lambda previous, requested: _order(ranks, declaration, previous, requested)


def identity_event_order(declaration: Iterable[str]) -> EventOrder:
    names = tuple(declaration)
    return lambda previous, requested: _order({}, names, previous, requested)
