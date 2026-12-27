"""Exhaustive small-case placement geometry bounds, not an acceptance gate.

The annealer legalizes by grouping cells on existing rows, sorting same-row
cells by their old horizontal order, and left-packing them.  For one or two
cells, enumerating row assignments and both same-row orders therefore covers
every legal cell tuple the optimizer can produce.  Regenerating the exact LEF
escape-checked boundary pins for each tuple makes this a superset of the
optimizer's fixed-pin search space.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import json
from pathlib import Path

from ...pdk import load
from .. import congestion, hpwl, place, validity
from ..engine import _pins, _repack
from ..model import PlacedCell

SEED = 23
ITERATIONS = 200
FORMAT = "pijl-silicon-placement-small-geometry-bounds"
VERSION = 1
CASES = (
    ("inverter", "gf180mcu", "v2"),
    ("inverter", "sky130", "v3"),
    ("inverter", "ihp-sg13g2", "v3"),
    ("nand2", "gf180mcu", "v2"),
    ("nand2", "sky130", "v3"),
    ("nand2", "ihp-sg13g2", "v3"),
    ("half_adder", "gf180mcu", "v2"),
    ("half_adder", "ihp-sg13g2", "v3"),
)


def _root() -> Path:
    return Path(__file__).resolve().parents[4]


def _values(placement) -> dict[str, int]:
    estimated = congestion(placement)
    return {"hpwl_2x_dbu": hpwl(placement),
            "estimated_max": estimated["estimated_max"],
            "estimated_mean": estimated["estimated_mean"]}


def _strict(candidate: dict[str, int], initial: dict[str, int]) -> bool:
    return all(candidate[key] < initial[key]
               for key in ("hpwl_2x_dbu", "estimated_max", "estimated_mean"))


def analyze_case(design: str, pdk_name: str, version: str, root: Path | None = None) -> dict:
    root = _root() if root is None else root
    source = root / "designs" / design / version / f"{pdk_name}.json"
    netlist = json.loads(source.read_text(encoding="utf-8"))
    pdk = load(pdk_name)
    # The recorded bounds are for the annealing placer.
    initial = place(pdk, netlist, seed=SEED, iterations=0, placer="anneal")
    final = place(pdk, netlist, seed=SEED, iterations=ITERATIONS, placer="anneal")
    if not 1 <= len(initial.cells) <= 2:
        raise ValueError("this exhaustive proof is intentionally bounded to one/two cells")
    initial_values = _values(initial)
    final_values = _values(final)
    candidates = []
    geometries = set()
    for row_indices in itertools.product(range(len(initial.rows)), repeat=len(initial.cells)):
        # A shared row has two possible pre-legalization horizontal orders.
        orders = (False, True) if len(set(row_indices)) == 1 and len(row_indices) == 2 else (False,)
        for reversed_order in orders:
            cells = []
            for placed, row_index in zip(initial.cells, row_indices):
                row = initial.rows[row_index]
                cells.append(PlacedCell(placed.cell, row.x, row.y, row.orientation))
            if reversed_order:
                cells.reverse()
            try:
                candidate = copy.copy(initial)
                candidate.cells = _repack(initial.rows, cells, initial.site_width)
                candidate.pins = _pins(pdk, netlist, candidate.die_area, candidate.rows,
                                       candidate.site_width, candidate.site_height,
                                       candidate.cells)
            except ValueError:
                # A row overflow or a real LEF pin/escape obstruction makes
                # this assignment physically infeasible, not a metric failure.
                continue
            if not validity(candidate)["valid"]:
                raise AssertionError("enumerated legalization produced invalid geometry")
            geometry = (tuple((p.cell.name, p.x, p.y, p.orientation)
                              for p in candidate.cells),
                        tuple((p["name"], p["x"], p["y"]) for p in candidate.pins))
            # Stable packing makes both requested input orders converge to
            # the same left/name order. Keep one exact geometry per result.
            if geometry in geometries:
                continue
            geometries.add(geometry)
            values = _values(candidate)
            candidates.append({
                "cells": [{"name": p.cell.name, "x": p.x, "y": p.y,
                           "orientation": p.orientation} for p in candidate.cells],
                "pins": [{"name": p["name"], "x": p["x"], "y": p["y"]}
                         for p in candidate.pins],
                "metrics": values,
                "matches_initial": values == initial_values,
                "strictly_improves_all_three": _strict(values, initial_values),
                "within_initial_peak_envelope":
                    values["estimated_max"] <= initial_values["estimated_max"],
                "optimizer_cost":
                    values["hpwl_2x_dbu"] + values["estimated_max"],
            })
    candidates.sort(key=lambda c: (tuple((p["name"], p["x"], p["y"], p["orientation"])
                                          for p in c["cells"]),
                                   tuple((p["name"], p["x"], p["y"]) for p in c["pins"])))
    improving = [c for c in candidates if c["strictly_improves_all_three"]]
    return {
        "design": design, "pdk": pdk_name,
        "source": source.relative_to(root).as_posix(),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "seed": SEED, "iterations": ITERATIONS, "cells": len(initial.cells),
        "die_area": list(initial.die_area),
        "site": {"width": initial.site_width, "height": initial.site_height},
        "rows": [{"name": r.name, "x": r.x, "y": r.y, "count": r.count,
                  "orientation": r.orientation} for r in initial.rows],
        "initial_metrics": initial_values,
        "final_metrics": final_values,
        "final_equals_initial": final_values == initial_values,
        "feasible_geometries": len(candidates),
        "strictly_improving_geometries": len(improving),
        "candidates": candidates,
    }


def report(base: str, root: Path | None = None) -> dict:
    root = _root() if root is None else root
    engine = root / "src/pijl_silicon/place/engine.py"
    model = root / "src/pijl_silicon/place/model.py"
    cases = [analyze_case(*case, root=root) for case in CASES]
    return {
        "format": FORMAT, "version": VERSION, "base_commit": base,
        "seed": SEED, "iterations": ITERATIONS,
        "scope": "Only the eight unchanged seed-23 cases; no other ladder result is restated.",
        "state_space": (
            "Existing die/rows/sites and exact centre-based HPWL plus 8x8 fixed-point "
            "pin-bbox RUDY. All cell row assignments and both same-row orders are "
            "left-packed by the production _repack. Boundary pins are regenerated by "
            "the production _pins with real LEF pin/via escape obstructions. This "
            "contains every optimizer cell candidate and also explores pin locations "
            "that the fixed-pin optimizer cannot reach."),
        "source_sha256": {
            "place/engine.py": hashlib.sha256(engine.read_bytes()).hexdigest(),
            "place/model.py": hashlib.sha256(model.read_bytes()).hexdigest(),
        },
        "summary": {
            "cases": len(cases),
            "one_cell_cases": sum(c["cells"] == 1 for c in cases),
            "two_cell_cases": sum(c["cells"] == 2 for c in cases),
            "feasible_geometries": sum(c["feasible_geometries"] for c in cases),
            "final_equals_initial": sum(c["final_equals_initial"] for c in cases),
            "strictly_improving_geometries":
                sum(c["strictly_improving_geometries"] for c in cases),
        },
        "cases": cases,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base", required=True)
    args = parser.parse_args(argv)
    result = report(args.base)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(json.dumps(result["summary"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
