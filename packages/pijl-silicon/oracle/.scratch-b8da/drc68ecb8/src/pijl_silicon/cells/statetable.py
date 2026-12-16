"""Strict parser for Liberty ``statetable`` input/output transition tables.

This deliberately describes a state machine without pretending it is an
``ff``/``latch`` group.  ``N`` is the current state, ``-`` is don't-care, and
``L``/``H`` mean low/high (also accepted as ``0``/``1``).
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class StateRow:
    """One table row: current inputs/current state -> next state."""
    current: tuple[str, ...]
    next_state: tuple[str, ...]

    def matches(self, values: Sequence[str]) -> bool:
        if len(values) != len(self.current):
            raise ValueError(f"expected {len(self.current)} values, got {len(values)}")
        return all(want in ("-", "N") or want == got for want, got in zip(self.current, values))

    def to_dict(self) -> dict[str, Any]:
        return {"current": list(self.current), "next_state": list(self.next_state)}


@dataclass(frozen=True)
class StateTable:
    inputs: tuple[str, ...]
    state: tuple[str, ...]
    rows: tuple[StateRow, ...]
    source: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "inputs": list(self.inputs), "state": list(self.state),
            "rows": [r.to_dict() for r in self.rows], "source": self.source,
        }

    def transition(self, inputs: Mapping[str, str], state: Sequence[str]) -> tuple[str, ...]:
        values = _values(inputs, self.inputs, state, self.state)
        rows = [r for r in self.rows if r.matches(values)]
        if not rows:
            raise ValueError(f"no state-table row for {values}")
        results = {r.next_state for r in rows}
        if len(results) != 1:
            raise ValueError(f"ambiguous state-table rows for {values}: {sorted(results)}")
        return rows[0].next_state


def _names(text: str) -> tuple[str, ...]:
    # Group.name is already unquoted by the focused Liberty adapter.  Accommodate
    # comma-separated names, whitespace-separated names, and quoted names.
    text = text.strip()
    if "," in text:
        pieces = [p.strip().strip('"').strip("'") for p in text.split(",")]
    else:
        pieces = [p.strip().strip('"').strip("'") for p in text.split()]
    result = tuple(p for p in pieces if p)
    if not result or any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", p) for p in result):
        raise ValueError(f"invalid state-table name list: {text!r}")
    if len(set(result)) != len(result):
        raise ValueError(f"duplicate state-table name: {text!r}")
    return result


def _tokens(text: str) -> list[str]:
    return [t.upper() for t in re.findall(r"[A-Za-z0-9-]+", text)]


def _check_values(tokens: Sequence[str], count: int, *, current: bool) -> tuple[str, ...]:
    if len(tokens) != count:
        raise ValueError(f"expected {count} values, got {tokens!r}")
    allowed = {"L", "H", "0", "1", "-"}
    if current:
        allowed.update({"N", "X", "Z"})
    else:
        allowed.update({"N", "X", "Z"})
    if any(t not in allowed for t in tokens):
        raise ValueError(f"invalid state-table values: {tokens!r}")
    return tuple("0" if t == "L" else "1" if t == "H" else t for t in tokens)


def parse_statetable(header: str, table: str) -> StateTable:
    """Parse and validate every row, including malformed row delimiters.

    ``Group.name`` from the focused Liberty adapter has removed the outer
    quotes from a group argument, so ``("CLK GATE", "IQ IQN")`` arrives as
    ``CLK GATE", "IQ IQN``.  Handle that representation as well as a raw
    Liberty header with intact quotes.
    """
    quoted = re.findall(r'"([^"]*)"|\'([^\']*)\'', header)
    if len(quoted) == 2:
        inputs = _names(quoted[0][0] or quoted[0][1])
        state = _names(quoted[1][0] or quoted[1][1])
    elif "," in header:
        left, right = header.split(",", 1)
        inputs, state = _names(left), _names(right)
    else:
        pieces = _names(header)
        if len(pieces) % 2:
            raise ValueError("unquoted statetable header needs a comma between inputs and state")
        inputs, state = pieces[:len(pieces)//2], pieces[len(pieces)//2:]
    rows: list[StateRow] = []
    for raw in re.split(r",|\n", table):
        if not raw.strip():
            continue
        fields = [f.strip() for f in raw.split(":")]
        if len(fields) != 3:
            raise ValueError(f"state-table row must have two colons: {raw!r}")
        current = _check_values(_tokens(fields[0]), len(inputs), current=True) + _check_values(
            _tokens(fields[1]), len(state), current=True)
        next_state = _check_values(_tokens(fields[2]), len(state), current=False)
        rows.append(StateRow(current, next_state))
    if not rows:
        raise ValueError("empty state table")
    return StateTable(inputs, state, tuple(rows), table)


def _values(inputs: Mapping[str, str], input_names: Sequence[str], state: Sequence[str], state_names: Sequence[str]) -> tuple[str, ...]:
    if set(inputs) != set(input_names):
        raise ValueError(f"state-table inputs must be exactly {tuple(input_names)}")
    if len(state) != len(state_names):
        raise ValueError(f"state must have {len(state_names)} values")
    values = tuple(str(inputs[n]).upper() for n in input_names) + tuple(str(v).upper() for v in state)
    return _check_values(values, len(values), current=True)
