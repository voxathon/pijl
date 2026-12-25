"""Wake1567 bounded a boundary-pose diagnostic, evidence only.

Run the unchanged default production flow.  The only diagnostic substitution
is a's internal boundary access pose; cell sinks, VPWR root, negotiation,
geometry accounting, and all final gates remain the production functions.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

import importlib
defio = importlib.import_module("pijl_silicon.io.def")
from pijl_silicon import pdk
from pijl_silicon import route

BASE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pose", choices=("baseline", "met0"), required=True)
    parser.add_argument("--iters", type=int, default=2)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    placed = defio.read(BASE / "_sky130_half_v1_placed.def")
    silicon_pdk = pdk.load("sky130")
    original = route._top_pin_geometry
    def posed(pin, layers, unit):
        point, rect = original(pin, layers, unit)
        if args.pose == "met0" and pin.name == "a":
            # Exact original boundary coordinate and DEF rectangle; only the
            # diagnostic access layer changes.  No port is moved or created.
            return route.Point(0, point.x, point.y), rect
        return point, rect
    route._top_pin_geometry = posed
    rows = []
    def reporter(row):
        rows.append(dict(row))
        print(json.dumps({"ledger": row}, sort_keys=True), flush=True)
    started = time.monotonic()
    try:
        result = route.route(placed, silicon_pdk, seed=0, negotiated=True,
                             negotiated_iterations=args.iters,
                             negotiation_reporter=reporter)
        routed = time.monotonic()
        status = "PASS"
        error = None
        boxes = [box for net in result.nets
                 for box in route._path_geometry(net, result.layers,
                     route._via_models(silicon_pdk, result.layers),
                     result.document.units_per_micron, result.document.die_area)]
    except Exception as exc:
        routed = time.monotonic()
        status = "FAIL"
        error = str(exc)
        result = None
    output = {"case": "half_v1", "pose": args.pose, "status": status,
              "iterations": len(rows), "ledger": rows,
              "route_s": routed-started, "elapsed_s": time.monotonic()-started,
              "error": error}
    Path(args.out).write_text(json.dumps(output, sort_keys=True) + "\n")
    print(json.dumps(output, sort_keys=True), flush=True)
    if result is not None:
        # Independent unchanged route-box DRC count, not a convergence claim.
        from pijl_silicon import drc
        try:
            violations = drc.check(result.document, silicon_pdk)
            print(json.dumps({"drc_count": len(violations),
                              "drc": [str(v) for v in violations]}, sort_keys=True), flush=True)
        except Exception as exc:
            print(json.dumps({"drc_error": str(exc)}), flush=True)
    return 0 if result is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
