"""Wake1339 e792 instrumented control for localized physical conflict costs.

Diagnostic evidence only: never imported by package source.  The runner calls
production ``route()`` and records the actual per-iteration overuse ledger.
Optionally resume the durable checkpoint and compare production
``TrackCosts.box_cost`` at the two measured sky130 half_adder/v1 rectangles.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import pickle
import sys
import time

from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import RouteError, _layer_models, _via_models, route
from pijl_silicon.route.negotiate import (
    PhysicalHistory, PhysicalPresent, TrackCosts, conflict_pairs, shapes_for,
)


def main() -> int:
    family = os.environ.get("E792_FAMILY", "sky130")
    design_name = os.environ.get("E792_DESIGN", "half_adder/v1/generic.json")
    iterations = int(os.environ.get("E792_ITERS", "4"))
    output = Path(os.environ.get(
        "E792_OUT", "evidence/route/_e792_localized_control.jsonl"))
    resume = os.environ.get("E792_RESUME")
    state_path = os.environ.get("E792_STATE")
    if resume:
        os.environ["PIJL_NEGOTIATION_RESUME"] = resume
    if state_path:
        os.environ["PIJL_NEGOTIATION_STATE"] = state_path
    started = time.perf_counter()
    process = pdk.load(family)
    design = json.loads(Path("designs", design_name).read_text())
    placed = place(process, design, seed=0, iterations=0).def_document()
    ledger = []

    def reporter(entry):
        item = dict(entry)
        item["elapsed_s"] = round(time.perf_counter() - started, 6)
        ledger.append(item)
        print(json.dumps({"ledger": item}, sort_keys=True), flush=True)

    record = {
        "family": family, "design": design_name, "iterations": iterations,
        "control_sha": os.environ.get("E792_SHA"),
    }
    try:
        result = route(placed, process, seed=0,
                       negotiated_iterations=iterations,
                       negotiation_reporter=reporter)
        record.update(status="PASS", metrics=result.metrics)
    except RouteError as error:
        record.update(status="FAIL", error=str(error)[:1000])
    record["route_s"] = time.perf_counter() - started
    record["ledger"] = ledger
    if state_path and Path(state_path).exists():
        payload = pickle.loads(Path(state_path).read_bytes())
        layers = _layer_models(process)
        unit = placed.units_per_micron
        physical = [shapes_for(box, layers, unit)
                    for shapes in payload["previous"].values() for box in shapes]
        pairs = list(conflict_pairs(physical))
        record["checkpoint"] = {
            "next_iteration": payload["next_iteration"],
            "present_factor_after_iteration": payload["present_factor"],
            "physical_history_resources": len(payload["physical_counts"]),
            "conflict_pairs": [
                {"a_net": a.net, "a_key": repr(a.key),
                 "b_net": b.net, "b_key": repr(b.key)}
                for a, b in pairs
            ],
            "congested": sorted(payload["congested"]),
        }
        # Reconstruct the same post-iteration factor used by f9ea's probe.
        # The checkpoint stores the factor for the following iteration.
        factor = payload["present_factor"] / 1.4
        present = PhysicalPresent(layers, unit)
        present.present_factor = factor
        present.update(payload["previous"])
        history = PhysicalHistory(payload["physical_counts"])
        costs = TrackCosts({}, {}, (), layers, unit, history,
                           present_factor=factor, physical_present=present)
        costs.net = "__port/half_adder/1/0"
        boxes = [
            (0, 6320, 140, 10720),
            (390, 10510, 530, 10650),
        ]
        record["cost_probe"] = [
            {"layer": 1, "box": box,
             "history": history.cost(1, box, 280, 340),
             "present": present.cost(1, box, 280, 340, costs.net),
             "box_cost": costs.box_cost(1, box)}
            for box in boxes
        ]
    with output.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(record, sort_keys=True) + "\n")
    print(json.dumps({"final": {key: value for key, value in record.items()
                               if key not in ("ledger", "metrics")}},
                     sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
