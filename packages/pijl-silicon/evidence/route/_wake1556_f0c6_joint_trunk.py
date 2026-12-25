"""Wake1556 bounded joint supply-first-trunk / signal-boundary experiment.

Evidence runner only.  It uses production A*, terminal access, emitted
geometry and exact conflict/resource accounting.  The candidate's production
hooks select an external supply root, its first real cell access, and the
signal boundary as the first attachment.  Complete emitted supply geometry is
built before the signal boundary escape is scored.
"""
from __future__ import annotations
from collections import defaultdict
import importlib
from importlib import import_module
import json
import os
from pathlib import Path
import pickle
import time

from pijl_silicon import pdk
from pijl_silicon.route import (
    Point, RouteError, _layer_models, _macro_geometry, _path_geometry,
    _route_once, _via_models,
)
from pijl_silicon.route.geometry import macro_geometry
from pijl_silicon.route.negotiate import (
    PhysicalHistory, PhysicalPresent, TrackCosts, _track_axes,
    conflict_pairs, overuse, path_resources, shapes_for,
)
from pijl_silicon.route.supplies import explicit_supply_nets

def_io = import_module("pijl_silicon.io.def")
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("JOINT_OUT", ROOT / "evidence/route/wake1556_f0c6/joint_trunk_raw.jsonl"))
SUPPLY = "VPWR"
SIGNAL = "__port/half_adder/1/0"


def emit(record):
    line = json.dumps(record, default=str, sort_keys=True)
    with OUT.open("a") as stream:
        stream.write(line + "\n")
    print(line, flush=True)


def main():
    started = time.perf_counter()
    if OUT.exists():
        OUT.unlink()
    pk = pdk.load("sky130")
    placed = def_io.read(ROOT / "evidence/route/_sky130_half_v1_placed.def")
    layers = _layer_models(pk)
    macros = _macro_geometry(pk)
    via_defs = _via_models(pk, layers)
    doc = explicit_supply_nets(placed, macros, layers)
    unit = doc.units_per_micron
    die = tuple(doc.die_area)
    axes = _track_axes(layers, unit, die)
    state = pickle.loads((ROOT / "evidence/route/wake1556_f0c6/baseline_state.pkl").read_bytes())
    baseline = dict(state["previous_routes"])

    # Recreate the exact production access list for the one selected first
    # supply terminal.  This enumeration never manufactures a coordinate.
    geometry = macro_geometry(doc, macros, {x.name: x.index for x in layers})
    first = ("half_adder/5", "VPWR")
    # The production router caches access points and filters them against the
    # current obstacle set.  Reuse its real VPWR-only route on the default
    # ordering once to expose that exact filtered cache rather than using the
    # unfiltered all-access superset above.
    probe_costs = {SUPPLY: TrackCosts(defaultdict(set), {}, axes, layers, unit,
                                     PhysicalHistory({}), 1.0,
                                     PhysicalPresent(layers, unit))}
    probe_cache = {"blockers": (), "indices": None, "clear": {}, "work": {}}
    probe = _route_once(doc, pk, seed=0, negotiation_costs=probe_costs,
                        routing_cache=probe_cache, soft_routes={}, only_net=SUPPLY,
                        source_track_access=True)
    filtered = probe_cache["pin_points"][first]
    accesses = {first: filtered}

    def evaluate(routes):
        shapes = [shapes_for(box, layers, unit)
                  for route in routes.values()
                  for box in _path_geometry(route, layers, via_defs, unit, die)]
        counts, pairs = overuse(shapes)
        occupied = defaultdict(set)
        for name, route in routes.items():
            for resource in path_resources(route.points, axes):
                occupied[resource].add(name)
        resource = sum(max(0, len(users) - 1) for users in occupied.values())
        return {"physical": sum(counts.values()), "pairs": len(pairs),
                "resource": resource}, [
            {"a_net": a.net, "a_key": repr(a.key),
             "b_net": b.net, "b_key": repr(b.key)} for a, b in pairs]

    base_score, base_pairs = evaluate(baseline)
    emit({"event": "control", "score": base_score, "pairs": base_pairs})
    best_key = (base_score["physical"], base_score["pairs"], base_score["resource"])
    complete = 0
    root = ("PIN", SUPPLY)
    signal_root = ("PIN", "a")
    signal_first = ("half_adder/8", "A")
    for target in accesses[first]:
        t0 = time.perf_counter()
        routes = {}
        shapes = {}
        occupancy = defaultdict(set)
        present = PhysicalPresent(layers, unit)
        present.present_factor = 1.0
        present.update(shapes)
        costs = {}
        for name in baseline:
            item = TrackCosts(occupancy, {}, axes, layers, unit,
                              PhysicalHistory({}), 1.0, present)
            item.net = name
            costs[name] = item
        record = {"event": "attempt", "target": [target.layer, target.x, target.y]}
        try:
            # Supply is a complete tree, including its second cell terminal,
            # before the signal boundary escape is evaluated.
            result = _route_once(
                doc, pk, seed=0, negotiation_costs={SUPPLY: costs[SUPPLY]},
                routing_cache={"blockers": (), "indices": None, "clear": {}, "work": {}},
                soft_routes=shapes, only_net=SUPPLY, source_track_access=True,
                joint_root=root, joint_first=first, joint_target=target)
            supply = next(n for n in result.nets if n.name == SUPPLY)
            routes[SUPPLY] = supply
            shapes[SUPPLY] = list(_path_geometry(supply, layers, via_defs, unit, die))
            for resource in path_resources(supply.points, axes):
                occupancy[resource].add(SUPPLY)
            present.update(shapes)
            result = _route_once(
                doc, pk, seed=0, negotiation_costs={SIGNAL: costs[SIGNAL]},
                routing_cache={"blockers": (), "indices": None, "clear": {}, "work": {}},
                soft_routes=shapes, only_net=SIGNAL, source_track_access=True,
                joint_root=signal_root, joint_first=signal_first)
            signal = next(n for n in result.nets if n.name == SIGNAL)
            routes[SIGNAL] = signal
            for name, route in baseline.items():
                if name not in routes:
                    routes[name] = route
            complete += 1
            score, pairs = evaluate(routes)
            key = (score["physical"], score["pairs"], score["resource"])
            record.update(event="complete", score=score, pairs=pairs,
                          strict_better=key < best_key,
                          supply_points=[[p.layer, p.x, p.y] for p in supply.points],
                          signal_points=[[p.layer, p.x, p.y] for p in signal.points])
            best_key = min(best_key, key)
        except Exception as exc:
            record.update(error=type(exc).__name__ + ": " + str(exc))
        record["seconds"] = time.perf_counter() - t0
        emit(record)
    emit({"event": "summary", "attempts": len(accesses[first]), "complete": complete,
          "best_key": best_key, "baseline_key": [base_score["physical"],
          base_score["pairs"], base_score["resource"]],
          "seconds": time.perf_counter() - started})


if __name__ == "__main__":
    main()
