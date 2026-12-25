"""Wake1542 bounded joint terminal-escape/backtracking diagnostic.

Evidence only: all affected nets are ripped up together, each explicit plan
chooses a root access and nearest-first residual attachment order, and exact
production A* plus the unchanged complete validator decide every candidate.
No pin coordinate, access rectangle, obstacle or acceptance rule is changed.
"""
from __future__ import annotations

import heapq
import itertools
import json
import pickle
import time
from pathlib import Path

from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import (
    Point, RouteBox, RoutedNet, Via, _layer_models, _macro_geometry,
    _path_geometry, _top_pin_geometry, _via_models, layer_by_index,
)
from pijl_silicon.route.geometry import macro_geometry, pin_access
from pijl_silicon.route.grid import route_access
from pijl_silicon.route.negotiate import conflict_pairs, shapes_for, validate_candidates
from pijl_silicon.route.supplies import explicit_supply_nets

ROOT = Path(__file__).resolve().parents[2]
OUT = Path("/tmp/wake1542-90fe-joint-escape.jsonl")


def emit(record):
    with OUT.open("a") as stream:
        stream.write(json.dumps(record, sort_keys=True, default=str) + "\n")
    print(json.dumps(record, sort_keys=True, default=str), flush=True)


def geometry_for(candidates, layers, via_defs, unit, die):
    return {net.name: list(_path_geometry(net, layers, via_defs, unit, die))
            for net in candidates}


def score_for(candidates, layers, via_defs, unit, die):
    shapes = [shapes_for(box, layers, unit)
              for boxes in geometry_for(candidates, layers, via_defs, unit, die).values()
              for box in boxes]
    pairs = list(conflict_pairs(shapes))
    return (len(pairs), 2 * len(pairs), 0)


def main():
    started = time.perf_counter()
    family = "sky130"
    pk = pdk.load(family)
    layers = _layer_models(pk)
    via_defs = _via_models(pk, layers)
    design = json.loads((ROOT / "designs/half_adder/v1/generic.json").read_text())
    doc = place(pk, design, seed=0, iterations=0).def_document()
    macros = _macro_geometry(pk)
    doc = explicit_supply_nets(doc, macros, layers)
    unit = doc.units_per_micron
    die = tuple(doc.die_area)
    geo = macro_geometry(doc, macros, {layer.name: layer.index for layer in layers})
    terminal = {key: net.name for net in doc.nets for key in net.connections}
    static = [RouteBox(*box) for boxes in geo.blockers.values() for box in boxes]
    pins = {}
    pin_rects = {}
    top_rects = {}
    for key, rects in geo.pins.items():
        pin_rects[key] = list(rects)
        pins[key] = [item.point for item in pin_access(rects, layers, unit, Point)]
        for layer, box in rects:
            static.append(RouteBox(*box, terminal.get(key)))
    for pin in doc.pins:
        point, rect = _top_pin_geometry(pin, layers, unit)
        key = ("PIN", pin.name)
        pins[key] = [point]
        top_rects[key] = [(point.layer, rect)]
        static.append(RouteBox(*rect, terminal.get(key)))
    access = [(layer, box) for net in doc.nets for key in net.connections
              for layer, box in pin_rects.get(key, top_rects.get(key, ()))]
    state = pickle.loads((ROOT / "evidence/route/_sky130_half_v1_iter12.pkl").read_bytes())
    baseline = dict(state["previous_routes"])
    candidates = [baseline[net.name] for net in doc.nets]
    baseline_score = score_for(candidates, layers, via_defs, unit, die)
    affected = sorted({box.net for boxes in geometry_for(candidates, layers, via_defs, unit, die).values()
                       for box in boxes})
    physical = [shapes_for(box, layers, unit)
                for boxes in geometry_for(candidates, layers, via_defs, unit, die).values()
                for box in boxes]
    affected = sorted({shape.net for pair in conflict_pairs(physical) for shape in pair})
    emit({"event": "control", "seconds": time.perf_counter() - started,
          "score": baseline_score, "affected": affected,
          "points": {net.name: len(net.points) for net in baseline.values()}})
    nets = {net.name: net for net in doc.nets}
    affected_keys = {name: sorted(key for key in nets[name].connections) for name in affected}
    emit({"event": "access", "access": {name: {str(key): pins[key] for key in keys}
                                        for name, keys in affected_keys.items()}})

    def candidate(name, points):
        net = nets[name]
        return RoutedNet(name, tuple(net.connections), tuple(points),
            tuple(Via(via_defs[tuple(sorted((a.layer, b.layer)))].name,
                      layer_by_index(layers, min(a.layer, b.layer)).name,
                      layer_by_index(layers, max(a.layer, b.layer)).name,
                      via_defs[tuple(sorted((a.layer, b.layer)))].cut, a.x, a.y)
                  for a, b in zip(points, points[1:]) if a.layer != b.layer))

    attempts = 0
    states = {}
    best = (baseline_score, tuple(sorted(baseline)), 0)
    best_routes = baseline
    max_plans = 32
    max_seconds = 240.0

    def solve_plan(order, roots, orders, plan_id):
        nonlocal attempts, best, best_routes
        attempts += 1
        plan_started = time.perf_counter()
        solved = dict(baseline)
        log = {"event": "plan", "id": plan_id, "order": order,
               "roots": roots, "attachment_orders": orders, "steps": []}
        try:
            for name in order:
                # All other nets, including not-yet-routed affected nets, are hard.
                foreign = {other: geometry for other, geometry in
                           geometry_for([solved[n] for n in solved if n != name],
                                        layers, via_defs, unit, die).items()}
                blockers = {layer.index: [] for layer in layers}
                for box in static:
                    if box.layer is not None:
                        blockers.setdefault(box.layer, []).append(box)
                for other, boxes in foreign.items():
                    for box in boxes:
                        if box.layer is not None:
                            blockers.setdefault(box.layer, []).append(box)
                keys = affected_keys[name]
                root_key, root_point = roots[name]
                tree = [root_point]
                points = [root_point]
                pending = list(keys)
                pending.remove(root_key)
                for target_key in orders[name]:
                    pending.remove(target_key)
                    targets = pins[target_key]
                    path, _, _ = route_access(tree, targets, layers, via_defs, unit, die,
                                              blockers, access, net=name, negotiated=False)
                    # Preserve the exact A* path and tree vertices.  Route the next
                    # residual from every tree vertex, not only the newest target.
                    for point in path:
                        if point not in points:
                            points.append(point)
                    tree = sorted(set(tree) | set(path))
                    log["steps"].append({"net": name, "target": str(target_key),
                                         "path": path})
                solved[name] = candidate(name, points)
            values = [solved[net.name] for net in doc.nets]
            score = score_for(values, layers, via_defs, unit, die)
            serial = sum(len(net.points) for net in values)
            rank = (score, tuple(order), plan_id)
            if (score, serial) < (best[0], sum(len(best_routes[n].points) for n in best_routes)):
                best = rank
                best_routes = solved
            log.update(score=score, serialized_points=serial,
                       seconds=time.perf_counter() - plan_started)
            states[plan_id] = solved
            if score[0] == 0:
                try:
                    validate_candidates(values, layers, via_defs, unit, die,
                                        static, access, pins)
                    log["strict"] = "PASS"
                except Exception as exc:
                    log["strict"] = "FAIL: " + str(exc)
            emit(log)
        except Exception as exc:
            log.update(score=None, error=type(exc).__name__ + ": " + str(exc),
                       seconds=time.perf_counter() - plan_started)
            emit(log)

    # Deterministic bounded multi-net route orders, independent root access and
    # nearest-first residual orders.  This deliberately enumerates the whole
    # affected set jointly rather than freezing either net as in f073.
    route_orders = [tuple(affected), tuple(reversed(affected))]
    if len(affected) > 2:
        route_orders = list(itertools.permutations(affected))[:6]
    root_options = {}
    attachment_options = {}
    for name in affected:
        keys = affected_keys[name]
        choices = []
        for root_key in keys:
            for root_point in pins[root_key]:
                remaining = [key for key in keys if key != root_key]
                # Nearest residual key at each step, using exact access points.
                order = []
                tree = [root_point]
                while remaining:
                    chosen = min(remaining, key=lambda key: (
                        min(abs(a.x-b.x)+abs(a.y-b.y) for a in tree for b in pins[key]), key))
                    order.append(chosen)
                    remaining.remove(chosen)
                    tree.extend(pins[chosen])
                choices.append(((root_key, root_point), tuple(order)))
        root_options[name] = choices
        attachment_options[name] = {root: order for root, order in choices}

    plan_id = 0
    # Interleave cartesian choices by a bounded mixed-radix counter so every
    # net's root alternatives are visited before any route-order extension.
    per_order = 1
    for name in affected:
        per_order *= len(root_options[name])
    for order in route_orders:
        for index in range(per_order):
            if plan_id >= max_plans or time.perf_counter() - started > max_seconds:
                break
            roots = {}
            orders = {}
            value = index
            for name in affected:
                count = len(root_options[name])
                root, attachment = root_options[name][value % count]
                value //= count
                roots[name] = root
                orders[name] = attachment
            solve_plan(order, roots, orders, plan_id)
            plan_id += 1
    emit({"event": "summary", "attempts": attempts, "complete": len(states),
          "best": best[:1], "seconds": time.perf_counter() - started,
          "strict_attempts": sum(1 for value in states.values()
                                 if score_for([value[n.name] for n in doc.nets], layers,
                                              via_defs, unit, die)[0] == 0)})


if __name__ == "__main__":
    main()
