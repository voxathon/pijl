"""Crosscheck the transistor engine against the shipped Liberty behavior.

This is not an analog-oracle comparison.  Liberty is the independent logical
reference: its own expression parser, not the transistor graph, determines
expected output values.  All input combinations are exercised, in lexicographic
order, and every mismatch/unknown/nonconvergence remains in the report.
"""
from __future__ import annotations

from functools import lru_cache
from itertools import product
from typing import Any, Iterable, Mapping, Sequence

from ..cells.boolean import parse_expression
from ..cells.lef import read_macros
from ..cells.liberty import load as load_liberty
from ..cells.model import build_parts
from ..cells.sequential import SequentialBehavior
from ..pdk import load as load_pdk
from .engine import simulate_events
from .event_order import sequential_event_order
from .netlist import Netlist, flatten



@lru_cache(maxsize=12)
def _load_library(family: str, pdk_root: str | None):
    """Load one read-only generated library per PDK and root.

    CellPart values are immutable descriptions of Liberty/LEF input.  Reusing
    this parsed model avoids rebuilding every family once per checked cell;
    callers still construct independent event and sequential state.
    """
    pdk = load_pdk(family, root=pdk_root)
    library, cells = load_liberty(pdk.cell_lib_path)
    parts = build_parts(library.name, cells, read_macros(pdk.cell_lef_path))
    by_cell = {variant.cell: part for part in parts for variant in part.variants}
    return pdk, library, by_cell


def _load_part(family: str, cell: str, pdk_root: str | None):
    pdk, library, by_cell = _load_library(family, pdk_root)
    try:
        part = by_cell[cell]
    except KeyError:
        raise ValueError(f"{family}/{cell}: no generated Liberty part") from None
    return pdk, library, part


def _liberty_supplies(library, graph) -> dict[str, int]:
    """Drive only voltage_map rails that occur in the selected SPICE graph."""
    names = {name.upper(): name for name in graph.nets}
    supplies = {}
    for attribute in library.attributes:
        if attribute.name != "voltage_map":
            continue
        name, value = attribute.value.split(",", 1)
        pin = names.get(name.strip().strip('"').upper())
        if pin is not None:
            supplies[pin] = 1 if float(value.strip()) > 0.0 else 0
    return supplies



def _liberty_power_down(library, cell: str) -> dict[str, str]:
    """Return power-down expressions from the selected cell's own Liberty pins."""
    source = next(item for item in library.find("cell") if item.name == cell)
    return {pin.name: expression for pin in source.find("pin")
            if (expression := pin.get("power_down_function")) is not None}

def check_sequential_cell(
    family: str,
    cell: str,
    events: Sequence[Mapping[str, bool | int]],
    *,
    initial_state: Mapping[str, bool | int],
    previous_inputs: Mapping[str, bool | int] | None = None,
    initial_events: Sequence[Mapping[str, bool | int]] = (),
    pdk_root: str | None = None,
) -> dict[str, Any]:
    """Compare explicit transistor events with Liberty sequential behavior.

    ``initial_state`` is mandatory: this checker never guesses a reset state.
    Flip-flops also need ``previous_inputs`` so the first event has a defined
    clock edge.  ``initial_events`` are transistor-only preroll immediately
    before ``events``. Their observations are retained; the final preroll
    output is checked against the independent model.  Events contain binary
    signal inputs only; power supplies and transistor strengths are not
    Liberty state. No mismatch is converted to a skip, and the candidate is
    not initialized from the reference model.
    """
    pdk, library, part = _load_part(family, cell, pdk_root)
    if not part.sequential:
        raise ValueError(f"{family}/{cell}: not a sequential Liberty part")
    behavior = SequentialBehavior(part)
    state_names = set(behavior.state_names)
    if set(initial_state) != state_names or any(value not in (0, 1, False, True) for value in initial_state.values()):
        raise ValueError(f"{family}/{cell}: initial_state must be binary and exactly match {sorted(state_names)}")
    state = {name: bool(initial_state[name]) for name in behavior.state_names}
    graph = flatten(Netlist.load(family, root=pdk_root), cell)
    inputs = list(part.inputs)
    errors: list[Any] = []
    if set(inputs) != set(graph.inputs) or len(inputs) != len(graph.inputs):
        return {"ok": False, "pdk": family, "cell": cell, "library": library.name,
                "errors": [{"kind": "input-pins", "liberty": inputs,
                            "transistor": list(graph.inputs)}], "vectors": [],
                "initial_state": dict(initial_state)}
    def validate_events(sequence, section):
        normalized_sequence = []
        for index, event in enumerate(sequence):
            if set(event) != set(inputs) or any(value not in (0, 1, False, True) for value in event.values()):
                raise ValueError(f"{family}/{cell}: {section} event {index} must contain binary inputs exactly {inputs}")
            normalized_sequence.append(dict(event))
        return normalized_sequence

    normalized: list[dict[str, bool | int]] = []
    for index, event in enumerate(events):
        if set(event) != set(inputs) or any(value not in (0, 1, False, True) for value in event.values()):
            raise ValueError(f"{family}/{cell}: event {index} must contain binary inputs exactly {inputs}")
        normalized.append(dict(event))
    previous = None if previous_inputs is None else dict(previous_inputs)
    normalized_initial = validate_events(initial_events, "initialization")
    reference_preroll: list[dict[str, bool | int]] = []
    if part.memory is not None and part.memory.kind == "ff":
        if previous is None or set(previous) != set(inputs) or any(value not in (0, 1, False, True) for value in previous.values()):
            raise ValueError(f"{family}/{cell}: binary previous_inputs exactly matching {inputs} are required")
        # The explicit state belongs immediately before previous_inputs.  Apply
        # that prior history, then any event-0 clock edge, to the reference;
        # never initialize the transistor engine from this behavioral state.
        state = behavior.step(previous, state, previous)
        if normalized and not normalized_initial:
            state = behavior.step(normalized[0], state, previous)

    # Run preroll and functional stimulus as one transistor history.  Do not
    # include the artificial previous-input event in reported initialization.
    all_events = normalized_initial + normalized
    offset = 0
    if previous is not None:
        all_events = [previous] + all_events
        offset = 1
    result = simulate_events(
        graph, all_events, supplies=_liberty_supplies(library, graph),
        power_down=_liberty_power_down(library, cell),
        event_order=sequential_event_order(part))
    errors.extend(result.diagnostics["errors"])
    initialization_rows = []
    preroll = [previous] if previous is not None else []
    preroll.extend(normalized_initial)
    reference_previous = preroll[0] if preroll else previous
    for index, event in enumerate(preroll[1:] if previous is not None else preroll):
        try:
            next_state = behavior.step(event, state, reference_previous)
            expected = behavior.outputs(next_state)
        except (KeyError, ValueError) as error:
            next_state = dict(state)
            expected = {}
            errors.append({"kind": "liberty-state", "initialization_event": index,
                           "message": str(error)})
        snapshot = result.events[index + offset]
        if not snapshot.converged:
            errors.append({"kind": "nonconvergence", "initialization_event": index,
                           "message": snapshot.error})
        mismatches = []
        if index == len(normalized_initial) - 1:
            for name, value in expected.items():
                expected_text = "1" if value else "0"
                observed = snapshot.outputs.get(name)
                if observed != expected_text:
                    mismatches.append({"pin": name, "expected": expected_text, "observed": observed})
        errors.extend({"kind": "initialization-mismatch", "initialization_event": index,
                       "inputs": event, **entry} for entry in mismatches)
        initialization_rows.append({
            "event": index, "inputs": event, "state_before": state,
            "state_after": next_state,
            "expected": {name: "1" if value else "0" for name, value in expected.items()},
            "observed": dict(snapshot.outputs), "converged": snapshot.converged,
            "mismatches": mismatches,
            "errors": ([{"kind": "nonconvergence", "message": snapshot.error}]
                       if not snapshot.converged else []) + [
                {"kind": "initialization-mismatch", **entry} for entry in mismatches],
        })
        state = next_state
        reference_previous = event
    previous = reference_previous
    functional_events = result.events[offset + len(normalized_initial):]
    rows = []
    for index, (event, snapshot) in enumerate(zip(normalized, functional_events)):
        row_errors: list[Any] = []
        try:
            next_state = behavior.step(event, state, previous)
            expected = behavior.outputs(next_state)
        except (KeyError, ValueError) as error:
            next_state = dict(state)
            expected = {}
            row_errors.append({"kind": "liberty-state", "message": str(error)})
        mismatches = []
        for name, value in expected.items():
            expected_text = "1" if value else "0"
            observed = snapshot.outputs.get(name)
            if observed != expected_text:
                mismatches.append({"pin": name, "expected": expected_text, "observed": observed})
        if not snapshot.converged:
            row_errors.append({"kind": "nonconvergence", "message": snapshot.error})
        errors.extend({"event": index, **entry} for entry in row_errors)
        errors.extend({"kind": "output-mismatch", "event": index, "inputs": event, **entry}
                      for entry in mismatches)
        row = {"event": index, "inputs": event, "state_before": state,
               "state_after": next_state, "expected": {name: "1" if value else "0" for name, value in expected.items()},
               "observed": dict(snapshot.outputs), "converged": snapshot.converged,
               "mismatches": mismatches, "errors": row_errors}
        if snapshot.error:
            row["error"] = snapshot.error
        rows.append(row)
        state = next_state
        previous = event
    return {"ok": not errors, "pdk": family, "cell": cell, "library": library.name,
            "kind": part.kind, "inputs": inputs, "state_names": list(behavior.state_names),
            "initial_state": {name: bool(value) for name, value in initial_state.items()},
            "previous_inputs": previous_inputs, "initialization": initialization_rows,
            "vectors": rows, "errors": errors,
            "initialization_vector_count": len(initialization_rows),
            "vector_count": len(rows)}

def check_cell(family: str, cell: str, *, pdk_root: str | None = None) -> dict[str, Any]:
    _pdk, library, part = _load_part(family, cell, pdk_root)
    if part.sequential or part.state_table is not None:
        raise ValueError(f"{family}/{cell}: sequential cells require an explicit event reference")
    graph = flatten(Netlist.load(family, root=pdk_root), cell)
    # Liberty input/inout declarations define exhaustive stimulus.  A Liberty
    # output can also feed internal MOS gates (sky130 dlymetal6s2s); that does
    # not turn its driven port into an independent primary input.
    inputs = list(part.inputs) + list(part.inouts)
    missing = set(inputs) - set(graph.pins)
    internal = set(graph.inputs) - set(inputs) - {
        pin.name for pin in part.pins if pin.direction == "output"}
    if missing or internal:
        return {"ok": False, "pdk": family, "cell": cell,
                "errors": [{"kind": "input-pins", "liberty": inputs,
                            "transistor": list(graph.inputs),
                            "missing": sorted(missing),
                            "unaccounted": sorted(internal)}], "vectors": []}
    events = [dict(zip(inputs, values)) for values in product((0, 1), repeat=len(inputs))]
    # Every combinational vector is an independent truth-table query.  Charge
    # retained from a preceding vector is sequential stimulus, not a different
    # Liberty function (notably for tri-state outputs released after driving).
    result = simulate_events(
        graph, events, supplies=_liberty_supplies(library, graph),
        power_down=_liberty_power_down(library, cell), reset=True)
    errors = list(result.diagnostics["errors"])
    rows = []
    for event, snapshot in zip(events, result.events):
        expected = {}
        for pin in part.pins:
            if pin.direction not in ("output", "inout") or pin.function is None:
                continue
            try:
                # Liberty three_state is the disable condition for a normal
                # output.  A bidirectional bus_hold port also participates in
                # driving external vectors, so this applies to output only.
                if (pin.direction == "output" and pin.three_state is not None
                        and parse_expression(pin.three_state).evaluate(event)):
                    expected[pin.name] = "Z"
                else:
                    expected[pin.name] = "1" if parse_expression(pin.function).evaluate(event) else "0"
            except (KeyError, ValueError) as error:
                errors.append({"kind": "liberty-expression", "pin": pin.name,
                               "message": str(error)})
        row = {"inputs": event, "expected": expected, "observed": dict(snapshot.outputs),
               "converged": snapshot.converged}
        if not snapshot.converged:
            errors.append({"kind": "nonconvergence", "inputs": event,
                           "message": snapshot.error})
        for name, value in expected.items():
            if snapshot.outputs.get(name) != value:
                errors.append({"kind": "output-mismatch", "inputs": event,
                               "pin": name, "expected": value,
                               "observed": snapshot.outputs.get(name)})
        if snapshot.error:
            row["error"] = snapshot.error
        rows.append(row)
    return {"ok": not errors, "pdk": family, "cell": cell, "library": library.name,
            "inputs": inputs, "vectors": rows, "errors": errors,
            "vector_count": len(rows)}


def check_combinational_cells(
    family: str,
    cells: Iterable[str],
    *,
    pdk_root: str | None = None,
) -> dict[str, Any]:
    """Check an explicit ordered set of real combinational cells.

    The caller, rather than this helper, chooses library coverage.  Every
    requested cell gets an independent exhaustive Liberty comparison through
    :func:`check_cell`; a failing cell never suppresses later results and no
    result is converted to a skip.  The stable report shape is suitable for
    CLI/JSON acceptance evidence without storing a generated truth oracle.
    """
    names = tuple(cells)
    if not names:
        raise ValueError("at least one combinational cell is required")
    if len(set(names)) != len(names):
        raise ValueError("combinational cell names must be unique")
    reports = [check_cell(family, name, pdk_root=pdk_root) for name in names]
    failures = [name for name, report in zip(names, reports) if not report["ok"]]
    return {
        "schema": "pijl-silicon-liberty-combinational-check/1",
        "pdk": family,
        "cell_count": len(names),
        "vector_count": sum(report["vector_count"] for report in reports),
        "cells": reports,
        "failed_cells": failures,
        "ok": not failures,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Run an explicit combinational Liberty slice as deterministic JSON.

    This is the simulator-owned CLI boundary; it never invokes ngspice/IRSIM.
    Exit zero means every requested cell matched.  Any mismatch, convergence
    failure, input error or output error is reported and returns one.
    """
    import argparse
    import json
    import os
    import sys
    from pathlib import Path

    parser = argparse.ArgumentParser(
        description="Exhaustively compare real combinational cells with Liberty.")
    parser.add_argument("cells", nargs="+", metavar="CELL")
    parser.add_argument("--pdk", required=True, choices=("gf180mcu", "sky130", "ihp-sg13g2"))
    parser.add_argument("--pdk-root", default=os.environ.get("PDK_ROOT", "/opt/pdks"))
    parser.add_argument("--output", help="write the same JSON bytes here instead of stdout")
    args = parser.parse_args(argv)
    try:
        report = check_combinational_cells(args.pdk, args.cells, pdk_root=args.pdk_root)
        text = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8", newline="\n")
        else:
            sys.stdout.write(text)
        return 0 if report["ok"] else 1
    except (OSError, ValueError) as error:
        report = {
            "schema": "pijl-silicon-liberty-combinational-check/1",
            "pdk": args.pdk,
            "ok": False,
            "errors": [{"kind": "input-error", "message": str(error)}],
        }
        sys.stdout.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
