"""Two-state behavior for generated Liberty sequential parts.

The evaluator consumes only the retained ``ff``/``latch``/``statetable``
model.  It is intentionally an event-step evaluator, not a timing simulator:
call :meth:`SequentialBehavior.step` once for each clock edge and once after
an input change.  Asynchronous clear/preset values are applied before the
edge/transparent-latch rule, exactly as Liberty specifies.
"""
from __future__ import annotations

from itertools import product
from typing import Mapping

from .boolean import parse_expression
from .model import CellPart
from .statetable import StateTable


def _values(names: tuple[str, ...], state: Mapping[str, bool | int]) -> tuple[bool, ...]:
    return tuple(bool(state[name]) for name in names)


class SequentialBehavior:
    """Executable behavior for one generated sequential cell family."""

    def __init__(self, part: CellPart):
        if not part.sequential:
            raise ValueError(f"{part.family}: not a sequential part")
        self.part = part
        self._next = None
        self._clock = None
        self._enable = None
        self._data = None
        self._clear = None
        self._preset = None
        if part.memory is not None:
            memory = part.memory
            self._next = parse_expression(memory.next_state) if memory.next_state else None
            self._clock = parse_expression(memory.clocked_on) if memory.clocked_on else None
            self._enable = parse_expression(memory.enable) if memory.enable else None
            self._data = parse_expression(memory.data_in) if memory.data_in else None
            self._clear = parse_expression(memory.clear) if memory.clear else None
            self._preset = parse_expression(memory.preset) if memory.preset else None

    @property
    def state_names(self) -> tuple[str, ...]:
        if self.part.memory is not None:
            return self.part.memory.state
        assert self.part.state_table is not None
        return self.part.state_table.state

    def initial_state(self) -> dict[str, bool]:
        """A defined, repeatable starting point for table/behavior tests."""
        return dict.fromkeys(self.state_names, False)

    def outputs(self, state: Mapping[str, bool | int]) -> dict[str, bool]:
        """Evaluate output pin functions, including internal-state references."""
        values = {name: bool(state[name]) for name in state}
        result: dict[str, bool] = {}
        for pin in self.part.pins:
            if pin.direction != "output" or pin.function is None:
                continue
            result[pin.name] = parse_expression(pin.function).evaluate(values)
        return result

    def _async_state(self, values: dict[str, bool]) -> tuple[str, ...] | None:
        memory = self.part.memory
        if memory is None:
            return None
        clear = self._clear is not None and self._clear.evaluate(values)
        preset = self._preset is not None and self._preset.evaluate(values)
        if not clear and not preset:
            return None
        if clear and preset:
            var1 = memory.clear_preset_var1
            var2 = memory.clear_preset_var2
            if var1 is None or var2 is None:
                raise ValueError(f"{self.part.family}: simultaneous clear and preset has no defined result")
            if len(memory.state) != 2:
                raise ValueError(f"{self.part.family}: clear/preset result needs two state variables")
            def bit(text: str) -> bool:
                if text.upper() in ("L", "0"):
                    return False
                if text.upper() in ("H", "1"):
                    return True
                raise ValueError(f"{self.part.family}: unsupported clear/preset result {text!r}")
            return ("1" if bit(var1) else "0", "1" if bit(var2) else "0")
        if len(memory.state) != 2:
            raise ValueError(f"{self.part.family}: clear/preset needs IQ/IQN state variables")
        # Liberty clear resets IQ and preset sets IQ; the complementary state
        # follows rather than duplicating the output polarity of the cell.
        return ("0", "1") if clear else ("1", "0")

    def step(
        self,
        inputs: Mapping[str, bool | int],
        state: Mapping[str, bool | int],
        previous_inputs: Mapping[str, bool | int] | None = None,
    ) -> dict[str, bool]:
        """Advance one logical event and return the new internal state.

        ``previous_inputs`` is required for edge-triggered parts.  A rising
        edge of ``clocked_on`` captures ``next_state``.  Latches track
        ``data_in`` while ``enable`` is true.  Statetable parts use their
        explicit transition rows; ``N`` means retain the corresponding state.
        """
        if set(inputs) != {p.name for p in self.part.pins if p.direction == "input"}:
            raise ValueError(f"{self.part.family}: inputs must exactly match input pins")
        if set(state) != set(self.state_names):
            raise ValueError(f"{self.part.family}: state must exactly match state variables")
        values = {name: bool(value) for name, value in inputs.items()}
        values.update({name: bool(value) for name, value in state.items()})
        async_state = self._async_state(values)
        if async_state is not None:
            return dict(zip(self.state_names, (v == "1" for v in async_state)))
        if self.part.state_table is not None:
            table = self.part.state_table
            current = tuple("1" if state[name] else "0" for name in table.state)
            result = table.transition(
                {name: "1" if values[name] else "0" for name in table.inputs}, current
            )
            if any(value not in ("0", "1", "N") for value in result):
                raise ValueError(f"{self.part.family}: non-binary state-table result {result}")
            return dict(zip(table.state, (
                state[name] if value == "N" else value == "1"
                for name, value in zip(table.state, result)
            )))
        memory = self.part.memory
        assert memory is not None
        if self._clock is not None:
            if previous_inputs is None or set(previous_inputs) != set(inputs):
                raise ValueError(f"{self.part.family}: previous inputs are required at a clock edge")
            old_values = {name: bool(value) for name, value in previous_inputs.items()}
            old_values.update(state)
            edge = self._clock.evaluate(old_values) is False and self._clock.evaluate(values) is True
            if not edge:
                return dict.fromkeys(self.state_names, False) | {
                    name: bool(state[name]) for name in self.state_names
                }
            assert self._next is not None
            first = self._next.evaluate(values)
        else:
            assert self._enable is not None and self._data is not None
            if not self._enable.evaluate(values):
                return {name: bool(state[name]) for name in self.state_names}
            first = self._data.evaluate(values)
        if len(self.state_names) != 2:
            raise ValueError(f"{self.part.family}: expected complementary IQ/IQN state")
        return {self.state_names[0]: first, self.state_names[1]: not first}


def validate_statetable(table: StateTable) -> int:
    """Exercise every binary input/current-state combination of a table.

    At least one applicable row is required for every combination.  This is a
    strict coverage check: omitted rows are not silently interpreted as hold.
    The return value is the number of distinct binary combinations exercised.
    """
    cases = 0
    for inputs in product((False, True), repeat=len(table.inputs)):
        input_values = dict(zip(table.inputs, ("1" if value else "0" for value in inputs)))
        for state in product((False, True), repeat=len(table.state)):
            current = tuple("1" if value else "0" for value in state)
            result = table.transition(input_values, current)
            if any(value not in ("0", "1", "N") for value in result):
                raise ValueError(f"non-binary state-table result {result}")
            cases += 1
    return cases
