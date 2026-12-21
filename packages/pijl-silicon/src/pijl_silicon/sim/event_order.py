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


def _holds_zero_when_clock_closes(part: CellPart, clock: str,
                                  inactive: str) -> bool:
    """Recognize a level-sensitive clock gate from its transition table.

    Enumerate the source table's concrete input assignments.  The active
    clock level must have both zero and one next-state rows; the inactive
    level must be an explicit N hold for every concrete state/input.  The
    zero row must be a true zero in the primary state, not the complementary
    IQN-only encoding used by GF180 icgtp.  This deliberately uses no family,
    cell, pin, or oracle-specific values.
    """
    from itertools import product
    table = part.state_table
    if table is None or clock not in table.inputs:
        return False
    others = [name for name in table.inputs if name != clock]
    active = "0" if inactive == "1" else "1"
    zero_capture = one_capture = False
    for values in product(("0", "1"), repeat=len(others)):
        controls = dict(zip(others, values))
        for state in product(("0", "1"), repeat=len(table.state)):
            next_active = table.transition({clock: active, **controls}, state)
            next_inactive = table.transition({clock: inactive, **controls}, state)
            if next_inactive != ("N",) * len(table.state):
                return False
            if next_active[0] == "0":
                zero_capture = True
            elif next_active[0] == "1":
                one_capture = True
    return zero_capture and one_capture


def input_ranks(part: CellPart) -> dict[str, int]:
    """Return asynchronous-control < data/enable < clock semantic ranks.

    For a statetable-proven clock gate, reverse the last two ranks: releasing
    its enables on the closing edge must leave the sampled latch closed before
    the clock falls.  Applying that order to an ordinary enabled edge-triggered
    flip-flop would instead lose the sampled data, so this is deliberately not
    a blanket "clock last" rule.
    """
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

    table = part.state_table
    if table is not None and table.inputs:
        clock = table.inputs[0]
        if clock not in ranks:
            return ranks
        # A row whose clock is a literal and whose non-clock conditions are
        # identical to an active-clock row identifies the inactive level.
        for inactive in ("0", "1"):
            if _holds_zero_when_clock_closes(part, clock, inactive):
                ranks[clock] = 0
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
