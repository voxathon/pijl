"""Wake1323 f9ea sky130 half_adder/v1 bounded diagnostic runner.

Probe artifact only (evidence/route).  Uses the production default route()
with negotiated_iterations and PIJL_NEGOTIATION_STATE to dump exact
per-iteration checkpoints.  No product behavior is changed by this file.
"""
from __future__ import annotations
import json, os, pickle, sys, time
from pathlib import Path

from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import (
    RouteError, _layer_models, _path_geometry, _via_models, route,
)
from pijl_silicon.route.negotiate import conflict_pairs, shapes_for


def main() -> None:
    iterations = int(os.environ.get("PROBE_ITERS", "30"))
    out = Path(os.environ.get(
        "PROBE_OUT", "evidence/route/_wake1323_f9ea_sky130_half_v1.jsonl"))
    family = "sky130"
    started = time.perf_counter()
    design = json.loads(Path("designs/half_adder/v1/generic.json").read_text())
    placement = place(pdk.load(family), design, seed=0, iterations=0)
    placed = placement.def_document()
    layers = _layer_models(pdk.load(family))
    via_defs = _via_models(pdk.load(family), layers)
    unit = placed.units_per_micron
    history = []

    def reporter(entry):
        entry = dict(entry)
        entry["elapsed_s"] = round(time.perf_counter() - started, 3)
        history.append(entry)
        print(json.dumps({"ledger": entry}), flush=True)

    state_path = os.environ.get("PROBE_STATE")
    rec = {"pdk": family, "case": "half_v1", "iterations": iterations}
    try:
        result = route(placed, pdk.load(family), seed=0,
                       negotiated_iterations=iterations,
                       negotiation_reporter=reporter)
        rec.update(status="PASS", route_s=time.perf_counter() - started,
                   metrics=result.metrics)
    except RouteError as exc:
        rec.update(status="FAIL", error=str(exc)[:400],
                   route_s=time.perf_counter() - started)
    rec["ledger"] = history
    rec["elapsed_s"] = time.perf_counter() - started
    with out.open("a") as stream:
        stream.write(json.dumps(rec, sort_keys=True) + "\n")
    print(json.dumps({"final": {k: v for k, v in rec.items()
                                if k not in ("ledger", "metrics")}}), flush=True)
    if state_path and Path(state_path).exists():
        with open(state_path, "rb") as stream:
            payload = pickle.load(stream)
        previous = payload["previous"]
        physical = [shapes_for(box, layers, unit)
                    for shapes in previous.values() for box in shapes]
        pairs = list(conflict_pairs(physical))
        detail = {
            "next_iteration": payload["next_iteration"],
            "conflict_pairs": [
                {"a_net": a.net, "a_key": repr(a.key),
                 "b_net": b.net, "b_key": repr(b.key),
                 "a_spacing": a.spacing, "b_spacing": b.spacing}
                for a, b in pairs
            ],
            "congested": sorted(payload["congested"]),
            "present_factor": payload["present_factor"],
        }
        print(json.dumps({"conflicts": detail}), flush=True)


if __name__ == "__main__":
    sys.exit(main())
