"""Bounded terminal-access-aware joint-tree search from sky130 half_v1 state 12.

Evidence-only: no source mutation, no emitted design, no oracle claim.  Candidate
roots and exact conflict scopes are enumerated deterministically.  Every complete
candidate is scored on emitted rectangles; only zero-pair candidates reach the
unchanged strict final gate.  Run from packages/pijl-silicon with PYTHONPATH=src.
"""
from __future__ import annotations

import copy
from collections import defaultdict
import hashlib
import inspect
import itertools
import json
import pickle
import time
from pathlib import Path

from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import (
    Point, RouteBox, RoutedNet, _layer_models, _macro_geometry, _path_geometry,
    _top_pin_geometry, _via_models, RouteError,
)
import pijl_silicon.route as route_module
from pijl_silicon.route.geometry import macro_geometry, pin_access
from pijl_silicon.route.negotiate import (
    PhysicalHistory, PhysicalPresent, TrackCosts, _track_axes,
    conflict_pairs, overuse, path_resources, shapes_for, validate_candidates,
)
from pijl_silicon.route.supplies import explicit_supply_nets

ROOT = Path(__file__).resolve().parents[2]
STATE = Path(__file__).with_name("_sky130_half_v1_iter12.pkl")
NET1 = "__port/half_adder/1/0"


def emit(row):
    print(json.dumps(row, sort_keys=True, default=str), flush=True)


def points(values):
    return [[p.layer, p.x, p.y] for p in values]


def topology_hook():
    """Add bounded root/branch choices and hard conflict scopes in memory.

    Terminal access remains route_access/pin_access.  conflict_obstacles are
    additional foreign rectangles, never spacing exemptions or replacements.
    """
    source = inspect.getsource(route_module._route_once)
    source = source.replace(
        "                soft_routes: dict[str, list] | None = None,\n",
        "                soft_routes: dict[str, list] | None = None,\n"
        "                conflict_obstacles: dict[str, list] | None = None,\n"
        "                root_indices: tuple[int, ...] | None = None,\n", 1)
    source = source.replace(
        "    if soft_routes:\n",
        "    if conflict_obstacles:\n"
        "        for shapes in conflict_obstacles.values():\n"
        "            for shape in shapes:\n"
        "                if shape.layer is not None:\n"
        "                    blockers.setdefault(shape.layer, []).append(shape)\n"
        "    if soft_routes:\n", 1)
    source = source.replace(
        "        for root_index, remaining in roots:\n",
        "        if root_indices is not None:\n"
        "            roots = [(index, ordered[:index] + ordered[index + 1:])\n"
        "                     for index in root_indices]\n"
        "        for root_index, remaining in roots:\n", 1)
    assert source != inspect.getsource(route_module._route_once)
    namespace = dict(route_module.__dict__)
    exec(compile(source, "<wake1418-topology-hook>", "exec"), namespace)
    return namespace["_route_once"]


def main():
    started = time.perf_counter()
    emit({"event": "state", "sha256": hashlib.sha256(STATE.read_bytes()).hexdigest()})
    hooked = topology_hook()
    pk = pdk.load("sky130")
    design = json.loads((ROOT / "designs/half_adder/v1/generic.json").read_text())
    doc = place(pk, design, seed=0, iterations=0).def_document()
    layers = _layer_models(pk)
    macros = _macro_geometry(pk)
    doc = explicit_supply_nets(doc, macros, layers)
    unit = doc.units_per_micron
    vias = _via_models(pk, layers)
    axes = _track_axes(layers, unit, tuple(doc.die_area))
    state = pickle.loads(STATE.read_bytes())
    initial = dict(state["previous_routes"])

    geo = macro_geometry(doc, macros, {x.name: x.index for x in layers})
    static = [RouteBox(*box) for boxes in geo.blockers.values() for box in boxes]
    pin_points, pin_rects, access = {}, {}, []
    for key, rects in geo.pins.items():
        for item in pin_access(rects, layers, unit, Point):
            pin_points.setdefault(key, []).append(item.point)
            pin_rects.setdefault(key, []).append((item.point.layer, item.box))
            access.append((item.point.layer, item.box))
            static.append(RouteBox(*item.box))
    for pin in doc.pins:
        point, rect = _top_pin_geometry(pin, layers, unit)
        key = ("PIN", pin.name)
        pin_points[key] = [point]
        access.append((point.layer, rect))
        static.append(RouteBox(*rect))

    def geometry(routes):
        return {name: [shapes_for(box, layers, unit)
                       for box in _path_geometry(net, layers, vias, unit, doc.die_area)]
                for name, net in routes.items()}

    def score(routes, label, elapsed_start):
        shapes = geometry(routes)
        counts, pairs = overuse([box for values in shapes.values() for box in values])
        pairs = list(pairs)
        resources = {name: path_resources(net.points, axes) for name, net in routes.items()}
        occupancy = defaultdict(set)
        for name, values in resources.items():
            for resource in values:
                occupancy[resource].add(name)
        resource_overuse = sum(max(0, len(users) - 1) for users in occupancy.values())
        row = {"event": "candidate", "label": label,
               "pairs": len(pairs), "overuse": sum(counts.values()),
               "resource_overuse": resource_overuse,
               "unique_pairs": sorted(set((a.net, a.key, b.net, b.key) for a, b in pairs)),
               "seconds": time.perf_counter() - elapsed_start}
        emit(row)
        return (len(pairs), row["overuse"], resource_overuse,
                sum(len(net.points) for net in routes.values())), shapes

    def costs_for(name, routes, shapes):
        present = PhysicalPresent(layers, unit)
        present.present_factor = state["present_factor"]
        present.update({other: [RouteBox(*s.key[2], other, s.key[0]) for s in values]
                        for other, values in shapes.items()})
        occupancy = defaultdict(set)
        for other, net in routes.items():
            for resource in path_resources(net.points, axes):
                occupancy[resource].add(other)
        costs = TrackCosts(occupancy, state["history"], axes, layers, unit,
                           PhysicalHistory(state["physical_counts"]),
                           state["present_factor"], present)
        costs.net = name
        return costs

    def reroute(name, routes, shapes, roots, scope):
        t0 = time.perf_counter()
        others = {other: [RouteBox(*s.key[2], other, s.key[0]) for s in values]
                  for other, values in shapes.items() if other != name}
        pairs = list(conflict_pairs([box for values in shapes.values() for box in values]))
        hard = []
        if scope != "none":
            seen = set()
            for a, b in pairs:
                if name not in (a.net, b.net):
                    continue
                other = b if a.net == name else a
                # scope=pair and scope=net currently both derive from exact
                # emitted foreign conflict rectangles; no expanded bounding box.
                key = (other.net, other.key)
                if key not in seen:
                    seen.add(key)
                    hard.append(RouteBox(*other.key[2], other.net, other.key[0]))
        cache = {"blockers": (), "indices": None, "clear": {},
                 "work": {}, "dynamic_complete": {}, "dynamic_complete_limit": 200000}
        try:
            result = hooked(copy.deepcopy(doc), pk, seed=0, only_net=name,
                            negotiation_costs={name: costs_for(name, routes, shapes)},
                            routing_cache=cache, soft_routes=others,
                            conflict_obstacles={name: hard}, root_indices=roots)
            candidate = next(net for net in result.nets if net.name == name)
            trial = dict(routes)
            trial[name] = candidate
            value, trial_shapes = score(trial, f"{name}/roots={list(roots)}/scope={scope}", t0)
            return value, trial, trial_shapes
        except (RouteError, ValueError) as exc:
            emit({"event": "reroute_fail", "net": name, "roots": list(roots),
                  "scope": scope, "error": str(exc), "seconds": time.perf_counter() - t0})
            return None

    t0 = time.perf_counter()
    best_score, initial_shapes = score(initial, "preserved-state12", t0)
    best = initial
    best_shapes = initial_shapes
    emit({"event": "baseline_complete", "seconds": time.perf_counter() - started})

    # Joint depth-first beam: alternatives at one net remain available while
    # the other net is rerouted.  No candidate is accepted solely for local A*.
    beam = [(best_score, best, best_shapes, "state12")]
    seen = {tuple((name, tuple(tuple(point) for point in points(best[name].points))) for name in sorted(best))}
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=("VPWR", NET1))
    args = parser.parse_args()
    orders = (("VPWR", NET1), (NET1, "VPWR"))
    if args.only == "VPWR":
        orders = (("VPWR",),)
    elif args.only == NET1:
        orders = ((NET1,),)
    for depth, order in enumerate(orders, 1):
        next_beam = []
        for _, routes, shapes, parent in beam:
            for net_index, name in enumerate(order):
                connection_count = len(next(n for n in doc.nets if n.name == name).connections)
                # All roots for these small nets; VPWR's two duplicate macro
                # terminals intentionally remain distinct explicit endpoints.
                root_choices = list(itertools.permutations(range(connection_count)))
                for roots in root_choices:
                    for scope in ("none", "pair"):
                        if time.perf_counter() - started > 150:
                            emit({"event": "time_bound", "seconds": time.perf_counter() - started})
                            break
                        result = reroute(name, routes, shapes, roots, scope)
                        if result is None:
                            continue
                        value, trial, trial_shapes = result
                        key = tuple((n, tuple(tuple(point) for point in points(trial[n].points))) for n in sorted(trial))
                        if key in seen:
                            continue
                        seen.add(key)
                        if value < best_score:
                            best_score, best, best_shapes = value, trial, trial_shapes
                            emit({"event": "new_best", "score": list(value),
                                  "elapsed_s": time.perf_counter() - started})
                        if value[0] == 0:
                            candidates = [trial[n.name] for n in doc.nets]
                            try:
                                validate_candidates(candidates, layers, vias, unit, doc.die_area,
                                                    static, access, pin_points)
                                emit({"event": "strict_gate", "ok": True,
                                      "elapsed_s": time.perf_counter() - started})
                                return
                            except RouteError as exc:
                                emit({"event": "strict_gate", "ok": False, "error": str(exc)})
                        if net_index == 0:
                            next_beam.append((value, trial, trial_shapes, parent))
                    if time.perf_counter() - started > 150:
                        break
                # Keep the best partial branches for the second conflicting net.
                if net_index == 0:
                    next_beam.sort(key=lambda item: item[0])
                    next_beam = next_beam[:4]
                    beam = next_beam
                    emit({"event": "beam", "depth": depth, "width": len(beam),
                          "best": list(best_score), "elapsed_s": time.perf_counter() - started})
                    if not beam or time.perf_counter() - started > 150:
                        break
            if time.perf_counter() - started > 150:
                break
        if time.perf_counter() - started > 150:
            break
    emit({"event": "done", "status": "NONCONVERGED", "best": list(best_score),
          "elapsed_s": time.perf_counter() - started, "states": len(seen)})


if __name__ == "__main__":
    main()
