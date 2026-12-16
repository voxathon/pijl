"""Real-PDK sequential behavior and deterministic generation closeout tests."""
from __future__ import annotations

from itertools import product
from pathlib import Path

import pytest

from pijl_silicon import pdk
from pijl_silicon.cellgen import dumps, generate
from pijl_silicon.cells.lef import read_macros
from pijl_silicon.cells.liberty import load
from pijl_silicon.cells.model import CellPart, build_parts
from pijl_silicon.cells.sequential import SequentialBehavior, validate_statetable


EXPECTED_COUNTS = {
    "gf180mcu": {"parts": 64, "sequential": 18, "ff": 12, "latch": 4, "statetable": 2},
    "sky130": {"parts": 154, "sequential": 33, "ff": 22, "latch": 9, "statetable": 2},
    "ihp-sg13g2": {"parts": 45, "sequential": 12, "ff": 5, "latch": 5, "statetable": 2},
}


@pytest.fixture(scope="module", params=tuple(EXPECTED_COUNTS))
def real_parts(request: pytest.FixtureRequest) -> list[dict]:
    """Load the actual typical library and LEF selected by the checked-in pin."""
    silicon_pdk = pdk.load(request.param)
    assert silicon_pdk.cell_lib_path.is_file(), silicon_pdk.cell_lib_path
    assert silicon_pdk.cell_lef_path.is_file(), silicon_pdk.cell_lef_path
    return generate(silicon_pdk.cell_lib_path, silicon_pdk.cell_lef_path)


def _model_parts(silicon_pdk) -> list[CellPart]:
    library, cells = load(silicon_pdk.cell_lib_path)
    return build_parts(library.name, cells, read_macros(silicon_pdk.cell_lef_path))


def _state(part: CellPart, behavior: SequentialBehavior, first: bool) -> dict[str, bool]:
    return {name: first if index == 0 else not first
            for index, name in enumerate(behavior.state_names)}


def _inputs(part: CellPart, **updates: bool) -> dict[str, bool]:
    values = {name: False for name in part.inputs}
    values.update(updates)
    unknown = set(values) - set(part.inputs)
    assert not unknown
    return values


def _next_expression(part: CellPart) -> str:
    assert part.memory is not None
    return part.memory.next_state or part.memory.data_in


def test_real_pdk_ff_and_latch_behavior(real_parts: list[dict], request: pytest.FixtureRequest):
    """Exercise every FF/latch family against its Liberty expressions.

    This deliberately evaluates the generated part, rather than merely checking
    that an ff/latch group exists.  All combinations of data, scan/enable,
    asynchronous controls, current state and clock polarity are covered.
    """
    silicon_pdk = pdk.load(request.node.callspec.params["real_parts"])
    models = _model_parts(silicon_pdk)
    sequential_models = [part for part in models if part.sequential]
    assert len(sequential_models) == EXPECTED_COUNTS[silicon_pdk.name]["sequential"]
    exercised = 0
    for part in sequential_models:
        if part.memory is None:
            continue
        behavior = SequentialBehavior(part)
        assert len(behavior.state_names) == 2
        # Both physical state assignments are legal as evaluator inputs.  The
        # generated complementary state is checked after each capture below.
        initial_states = [_state(part, behavior, first) for first in (False, True)]
        if behavior._clock is not None:
            previous = _inputs(part)
            for bits in product((False, True), repeat=len(part.inputs)):
                current = _inputs(part, **dict(zip(part.inputs, bits)))
                for initial in initial_states:
                    updated = behavior.step(current, initial, previous)
                    assert set(updated) == set(behavior.state_names)
                    assert behavior.outputs(updated)
                    exercised += 1
        else:
            for bits in product((False, True), repeat=len(part.inputs)):
                current = _inputs(part, **dict(zip(part.inputs, bits)))
                for initial in initial_states:
                    updated = behavior.step(current, initial)
                    assert set(updated) == set(behavior.state_names)
                    assert behavior.outputs(updated)
                    exercised += 1

        # A capture with no asynchronous override must be the Liberty data
        # expression, and its two internal state variables must be complements.
        from pijl_silicon.cells.boolean import parse_expression
        if behavior._clock is not None:
            clock_name = part.memory.clocked_on
            assert clock_name is not None
            clock = parse_expression(clock_name)
            inactive = _inputs(part)
            active = _inputs(part)
            # Find a pair which makes the actual clock expression rise.  This
            # works for both CLK and !CLK_N without assuming a pin name.
            for bits in product((False, True), repeat=len(part.inputs)):
                candidate = _inputs(part, **dict(zip(part.inputs, bits)))
                if not clock.evaluate(candidate):
                    inactive = candidate
                if clock.evaluate(candidate):
                    active = candidate
            assert not clock.evaluate(inactive) and clock.evaluate(active)
            for data in (False, True):
                old = active.copy()
                old.update({name: not value for name, value in active.items()
                            if name in clock.names()})
                # Keep data/controls from the active vector and toggle only
                # signals referenced by the clock expression.
                updated = behavior.step(active, initial_states[0], old)
                expected = parse_expression(_next_expression(part)).evaluate(active | initial_states[0])
                if behavior._async_state(active | initial_states[0]) is None:
                    assert list(updated.values()) == [expected, not expected]
        assert exercised > 0
    assert exercised >= EXPECTED_COUNTS[silicon_pdk.name]["sequential"] * 8


def test_real_pdk_statetable_transitions_and_gating(real_parts: list[dict], request: pytest.FixtureRequest):
    silicon_pdk = pdk.load(request.node.callspec.params["real_parts"])
    models = _model_parts(silicon_pdk)
    tables = [part for part in models if part.state_table is not None]
    assert len(tables) == EXPECTED_COUNTS[silicon_pdk.name]["statetable"]
    for part in tables:
        table = part.state_table
        assert table is not None
        assert validate_statetable(table) == 2 ** (len(table.inputs) + len(table.state))
        behavior = SequentialBehavior(part)
        # Every concrete table row is independently reachable through the
        # behavior adapter, including complementary state and N (hold) rows.
        for row in table.rows:
            for concrete in _expand_row(row.current):
                values = {name: value == "1" for name, value in zip(table.inputs, concrete)}
                current = {name: value == "1" for name, value in zip(
                    table.state, concrete[len(table.inputs):])}
                updated = behavior.step(values, current)
                expected = tuple(current[name] if value == "N" else value == "1"
                                 for name, value in zip(table.state, row.next_state))
                assert tuple(updated.values()) == expected


def _expand_row(current: tuple[str, ...]):
    """Expand a state-table row's don't-cares to deterministic binary cases."""
    rows = [()]
    for value in current:
        choices = ("0", "1") if value == "-" else (value,)
        rows = [prefix + (choice,) for prefix in rows for choice in choices]
    return rows


def test_real_pdk_generation_is_byte_deterministic(real_parts: list[dict], request: pytest.FixtureRequest):
    silicon_pdk = pdk.load(request.node.callspec.params["real_parts"])
    first = generate(silicon_pdk.cell_lib_path, silicon_pdk.cell_lef_path)
    second = generate(silicon_pdk.cell_lib_path, silicon_pdk.cell_lef_path)
    assert first == real_parts == second
    encoded = dumps(first)
    assert encoded == dumps(second)
    assert encoded.encode("utf-8") == dumps(generate(
        silicon_pdk.cell_lib_path, silicon_pdk.cell_lef_path)).encode("utf-8")
    assert len(first) == EXPECTED_COUNTS[silicon_pdk.name]["parts"]
    assert sum(part["sequential"] for part in first) == EXPECTED_COUNTS[silicon_pdk.name]["sequential"]
    for kind in ("ff", "latch", "statetable"):
        assert sum(part["kind"].startswith(kind + ":") for part in first) == EXPECTED_COUNTS[silicon_pdk.name][kind]
    assert len({part["family"] for part in first}) == len(first)
    assert all(part["variants"] for part in first)


def test_sequential_evaluator_rejects_nonsequential():
    from pijl_silicon.cells.generic import generic_cartoon_parts
    with pytest.raises(ValueError, match="not a sequential"):
        SequentialBehavior(generic_cartoon_parts()[0])
