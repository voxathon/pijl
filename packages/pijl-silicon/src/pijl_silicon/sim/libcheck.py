"""Crosscheck the transistor engine against the shipped Liberty behavior.

This is not an analog-oracle comparison.  Liberty is the independent logical
reference: its own expression parser, not the transistor graph, determines
expected output values.  All input combinations are exercised, in lexicographic
order, and every mismatch/unknown/nonconvergence remains in the report.
"""
from __future__ import annotations

from itertools import product
from typing import Any

from ..cells.boolean import parse_expression
from ..cells.lef import read_macros
from ..cells.liberty import load as load_liberty
from ..cells.model import build_parts
from ..pdk import load as load_pdk
from .engine import simulate_events
from .netlist import Netlist, flatten


def check_cell(family: str, cell: str, *, pdk_root: str | None = None) -> dict[str, Any]:
    pdk = load_pdk(family, root=pdk_root)
    library, cells = load_liberty(pdk.cell_lib_path)
    part = next((p for p in build_parts(library.name, cells, read_macros(pdk.cell_lef_path))
                 if any(v.cell == cell for v in p.variants)), None)
    if part is None:
        raise ValueError(f"{family}/{cell}: no generated Liberty part")
    if part.sequential or part.state_table is not None:
        raise ValueError(f"{family}/{cell}: sequential cells require an explicit event reference")
    graph = flatten(Netlist.load(family, root=pdk_root), cell)
    inputs = list(part.inputs)
    if tuple(inputs) != tuple(graph.inputs):
        return {"ok": False, "pdk": family, "cell": cell,
                "errors": [{"kind": "input-order", "liberty": inputs,
                            "transistor": list(graph.inputs)}], "vectors": []}
    events = [dict(zip(inputs, values)) for values in product((0, 1), repeat=len(inputs))]
    result = simulate_events(graph, events)
    errors = list(result.diagnostics["errors"])
    rows = []
    for event, snapshot in zip(events, result.events):
        expected = {}
        for pin in part.pins:
            if pin.direction != "output" or pin.function is None:
                continue
            try:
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
