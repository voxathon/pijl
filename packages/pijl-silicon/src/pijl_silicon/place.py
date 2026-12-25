"""Public Stage-2 placement entry point.

Input is the scalar ``pijl-silicon-cell-netlist`` document (already loaded or
as JSON text).  Generic gates are explicitly mapped to drive-1 real cells;
this function never treats cartoon names as physical macros.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .place.engine import PlacementError, place as _place
from .place.model import Cell, Placement, PlacedCell, Row, congestion, hpwl, validity


def load_netlist(source: str | os.PathLike[str] | dict[str, Any]) -> dict[str, Any]:
    if isinstance(source, dict):
        return source
    if isinstance(source, os.PathLike):
        with source.open(encoding="utf-8-sig") as stream:
            return json.load(stream)
    text = source.lstrip()
    if text.startswith("{"):
        return json.loads(source)
    with open(source, encoding="utf-8-sig") as stream:
        return json.load(stream)


def place(pdk, netlist: str | os.PathLike[str] | dict[str, Any], *, seed: int = 0,
          utilization: float = 0.7, iterations: int | None = None,
          **optimizer_options) -> Placement:
    """Return a legal, optimized placement using only ``pdk``'s pinned LEF."""
    return _place(pdk, load_netlist(netlist), seed=seed,
                  utilization=utilization, iterations=iterations, **optimizer_options)


__all__ = ["Cell", "Placement", "PlacementError", "PlacedCell", "Row",
           "congestion", "hpwl", "load_netlist", "place", "validity"]
