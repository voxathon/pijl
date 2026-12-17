"""JSON simulation vectors and the command-line adapter for ``pijl silicon``.

This module only runs the candidate engine.  Independent ngspice/IRSIM
comparison belongs to the oracle and must not be implemented by calling an
external simulator here.  Candidate values are deliberately *not* converted
from, or normalized to, an analog voltage or an expected truth table.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from math import isfinite
from pathlib import Path
from typing import Any, Iterable

from .engine import simulate_events
from .netlist import Netlist, NetlistError, flatten

VECTOR_SCHEMA = "pijl-silicon-sim-vectors/1"


def read_events(source: str | os.PathLike[str] | Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Read ``{"events": [...]}`` or a bare list, preserving vector order.

    ``time`` is optional metadata in seconds.  Pin names and 0/1/X/Z values
    remain as supplied.  Malformed vectors are an error, never skipped.
    """
    if isinstance(source, (str, os.PathLike)):
        path = Path(source)
        data = json.loads(Path("/dev/stdin").read_text() if str(path) == "-" else path.read_text())
    else:
        data = source
    if isinstance(data, dict):
        data = data.get("events")
    if not isinstance(data, list):
        raise NetlistError("events must be a list or an object containing an events list")
    result = []
    for index, event in enumerate(data):
        if not isinstance(event, dict):
            raise NetlistError(f"event {index} is not an object")
        if "inputs" in event:
            if set(event) - {"inputs", "time"} or not isinstance(event["inputs"], dict):
                raise NetlistError(f"event {index} with inputs may only contain time")
            inputs = dict(event["inputs"])
        else:
            inputs = {key: value for key, value in event.items() if key != "time"}
        if not inputs:
            raise NetlistError(f"event {index} has no input values")
        if "time" in event:
            if isinstance(event["time"], bool) or not isinstance(event["time"], (int, float)):
                raise NetlistError(f"event {index} time must be a finite number")
            if not isfinite(event["time"]):
                raise NetlistError(f"event {index} time must be a finite number")
            inputs["time"] = event["time"]
        result.append(inputs)
    return result


def candidate_vectors(family: str, cell: str, events: Iterable[dict[str, Any]],
                      *, pdk_root: str | os.PathLike[str] | None = None,
                      max_iterations: int = 200) -> dict[str, Any]:
    """Run candidate events and return a JSON-serializable comparison contract."""
    graph = flatten(Netlist.load(family, root=pdk_root), cell)
    vectors = list(events)
    result = simulate_events(graph, [{k: v for k, v in event.items() if k not in ("time", "inputs")}
                                    | event.get("inputs", {}) for event in vectors],
                             max_iterations=max_iterations)
    supply = {"gf180mcu": 1.8, "sky130": 1.8, "ihp-sg13g2": 1.2}.get(family)
    rows = []
    for index, (event, snapshot) in enumerate(zip(vectors, result.events)):
        row = {
            "index": index,
            "inputs": {key: value for key, value in event.items() if key != "time"},
            "outputs": dict(snapshot.outputs),
            "converged": snapshot.converged,
            "iterations": snapshot.iterations,
        }
        if "time" in event:
            row["time"] = event["time"]
        if snapshot.error:
            row["error"] = snapshot.error
        rows.append(row)
    source = Path(Netlist.load(family, root=pdk_root).source or "")
    source_report = {"path": str(source)}
    if source.is_file():
        source_report["sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    topology = []
    for device in graph.devices:
        topology.append({"name": device.name, "kind": device.kind,
                         "source": device.source, "drain": device.drain,
                         "gate": device.gate, "bulk": device.bulk,
                         "model": device.model,
                         "width_m": device.width_m, "length_m": device.length_m,
                         "parameters": dict(sorted(device.parameters.items()))})
    return {
        "schema": VECTOR_SCHEMA,
        "pdk": family,
        "cell": cell,
        "source": source_report,
        "pins": list(graph.pin_order),
        "transistors": topology,
        "supply_volts": supply,
        "inputs": list(graph.inputs),
        "outputs": list(graph.outputs),
        "events": rows,
        "diagnostics": result.diagnostics,
        "ok": result.ok,
    }


def simulate_command(args: argparse.Namespace) -> int:
    """Backend for root CLI: ``simulate CELL --pdk FAMILY --events FILE``."""
    try:
        events = read_events(args.events)
        report = candidate_vectors(args.pdk, args.cell, events,
                                   pdk_root=getattr(args, "pdk_root", None),
                                   max_iterations=getattr(args, "max_iterations", 200))
    except (OSError, ValueError, NetlistError, json.JSONDecodeError) as exc:
        report = {"schema": VECTOR_SCHEMA, "ok": False,
                  "diagnostics": {"code": "input-error", "errors": [str(exc)]}}
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if getattr(args, "json_out", None):
        Path(args.json_out).write_text(text)
    else:
        print(text, end="")
    return 0 if report["ok"] else 1
