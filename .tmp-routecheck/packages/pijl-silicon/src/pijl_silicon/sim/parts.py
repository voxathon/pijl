"""Transistor primitives for pijl's parts inventory.

The transistor view is deliberately a consumer of :mod:`sim.netlist`, rather
than a second, independently maintained graph.  These serializable parts use
the same terminal order and switch polarity as the simulator.
"""
from __future__ import annotations

from typing import Any


def transistor_parts() -> tuple[dict[str, Any], dict[str, Any]]:
    pins = (
        {"name": "d", "direction": "inout", "terminal": "drain"},
        {"name": "g", "direction": "input", "terminal": "gate"},
        {"name": "s", "direction": "inout", "terminal": "source"},
        {"name": "b", "direction": "input", "terminal": "bulk"},
    )
    common = {
        "library": "pijl-transistor",
        "sequential": False,
        "memory": None,
        "state_table": None,
        "pins": list(pins),
        "variants": [],
        "terminals": ["d", "g", "s", "b"],
        "parameters": {
            "w": {"unit": "m", "required": True, "minimum_exclusive": 0.0},
            "l": {"unit": "m", "required": True, "minimum_exclusive": 0.0},
            "m": {"unit": "1", "required": False, "default": 1, "minimum": 1},
        },
        "real_delay": False,
    }
    return (
        {**common, "family": "NMOS", "kind": "transistor:nmos",
         "primitive": "NMOS", "conducts_when_gate": "1", "on_logic": "gate == 1"},
        {**common, "family": "PMOS", "kind": "transistor:pmos",
         "primitive": "PMOS", "conducts_when_gate": "0", "on_logic": "gate == 0"},
    )


__all__ = ["transistor_parts"]
