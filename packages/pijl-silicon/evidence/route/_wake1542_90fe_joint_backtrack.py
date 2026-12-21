"""Wake1542 joint multi-net terminal-escape/backtracking experiment.

Evidence only.  Jointly rips up every sky130 half_adder/v1 net, enumerates
terminal roots/orders, and uses exact legal production A* residual attachments.
Every candidate is scored by unchanged physical/resource functions and complete
states are accepted only by the unchanged strict validator.  No product module,
pin, obstacle, or acceptance rule is changed.
"""
from __future__ import annotations

import itertools
import json
import os
import time
import pickle
from collections import defaultdict
from pathlib import Path

from pijl_silicon.route import RoutedNet, Via, _path_geometry, layer_by_index
from pijl_silicon.route.negotiate import (
    conflict_pairs, overuse, shapes_for, validate_candidates,
)
from pijl_silicon.route.negotiate import path_resources
from pijl_silicon.route.supplies import explicit_supply_nets

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "evidence/route/wake1542_90fe/joint_backtrack_raw.jsonl"


def emit(record):
    with OUT.open("a") as stream:
        stream.write(json.dumps(record, sort_keys=True, default=str) + "\n")
    print(json.dumps(record, sort_keys=True, default=str), flush=True)


def build_context():
    from pijl_silicon import pdk
    from pijl_silicon.place import place
    from pijl_silicon.route import (
        Point, RouteBox, _layer_models, _macro_geometry,
        _top_pin_geometry, _via_models,
    )
    from pijl_silicon.route.geometry import macro_geometry, pin_access
    from pijl_silicon.route.supplies import explicit_supply_nets

    pk = pdk.load("sky130")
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
    pins, pin_rects, top_rects = {}, {}, {}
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
    by_net = {net.name: [(layer, box) for key in net.connections
                         for layer, box in pin_rects.get(key, top_rects.get(key, ()))]
              for net in doc.nets}
    return dict(doc=doc, layers=layers, via_defs=via_defs, unit=unit, die=die,
                static=static, pins=pins, access=access, by_net=by_net,
                baseline=dict(pickle.loads((ROOT / "evidence/route/_sky130_half_v1_iter12.pkl").read_bytes())["previous_routes"]))


def route_tree(ctx, name, root_key, root_point, attachment_order, foreign):
    """Exact multi-source/multi-target A* residual attachments, no shortcuts."""
    from pijl_silicon.route.grid import route_access
    net = next(net for net in ctx["doc"].nets if net.name == name)
    blockers = {layer.index: [] for layer in ctx["layers"]}
    for box in ctx["static"]:
        if box.layer is not None:
            blockers.setdefault(box.layer, []).append(box)
    for box in foreign:
        if box.layer is not None:
            blockers.setdefault(box.layer, []).append(box)
    # Same-net own routes are intentionally absent, but all foreign nets and
    # terminal obstructions remain hard, exactly as production A*.
    tree = {root_point}
    edges = []
    for target_key in attachment_order:
        path, _, _ = route_access(
            sorted(tree), sorted(ctx["pins"][target_key]), ctx["layers"],
            ctx["via_defs"], ctx["unit"], ctx["die"], blockers,
            ctx["by_net"][name], net=name, negotiated=False)
        path = tuple(path)
        edges.extend(zip(path, path[1:]))
        tree.update(path)
    points = serialize_tree(edges, root_point)
    vias = tuple(Via(ctx["via_defs"][tuple(sorted((a.layer, b.layer)))].name,
                     layer_by_index(ctx["layers"], min(a.layer, b.layer)).name,
                     layer_by_index(ctx["layers"], max(a.layer, b.layer)).name,
                     ctx["via_defs"][tuple(sorted((a.layer, b.layer)))].cut,
                     a.x, a.y)
                 for a, b in zip(points, points[1:]) if a.layer != b.layer)
    return RoutedNet(name, tuple(net.connections), tuple(points), vias)


def serialize_tree(edges, root):
    """Deterministic depth-first tree walk, equivalent to production helper."""
    adjacency = defaultdict(list)
    for a, b in edges:
        adjacency[a].append(b)
        adjacency[b].append(a)
    for values in adjacency.values():
        values.sort(key=lambda p: (p.layer, p.y, p.x))
    points, seen, stack = [], set(), [(root, None)]
    while stack:
        point, parent = stack.pop()
        if parent is not None:
            points.append(point)
        if point in seen:
            continue
        seen.add(point)
        children = [p for p in adjacency[point] if p != parent]
        for child in reversed(children):
            stack.append((child, point))
        if children:
            stack.append((point, point))
    # Production's exact serializer is authoritative; avoid local ambiguity.
    from pijl_silicon.route import _serialize_tree
    return _serialize_tree(edges, root)


def score(ctx, routes):
    boxes = [box for route in routes
             for box in _path_geometry(route, ctx["layers"], ctx["via_defs"],
                                       ctx["unit"], ctx["die"])]
    physical = [shapes_for(box, ctx["layers"], ctx["unit"]) for box in boxes]
    pairs = list(conflict_pairs(physical))
    counts, _ = overuse(physical)
    occupied = defaultdict(set)
    axes = {layer.name: layer.preferred for layer in ctx["layers"]}
    for route in routes:
        for resource in path_resources(route.points, axes):
            occupied[resource].add(route.name)
    resource = sum(max(0, len(users) - 1) for users in occupied.values())
    return (len(pairs), sum(counts.values()), resource), pairs


def validate(ctx, routes):
    validate_candidates(routes, ctx["layers"], ctx["via_defs"], ctx["unit"],
                        ctx["die"], ctx["static"], ctx["access"], ctx["pins"])


def main():
    started = time.perf_counter()
    if OUT.exists():
        OUT.unlink()
    ctx = build_context()
    doc = ctx["doc"]
    names = tuple(sorted(net.name for net in doc.nets))
    max_attempts = int(os.environ.get("JOINT_MAX_ATTEMPTS", "96"))
    max_seconds = float(os.environ.get("JOINT_MAX_SECONDS", "480"))
    attempts = complete = strict_attempts = clean = 0
    best_score = None
    best_state = None
    no_attachment = 0

    affected = ("VPWR", "__port/half_adder/1/0")
    roots = {name: [(key, point) for key in next(net for net in doc.nets if net.name == name).connections
                    for point in ctx["pins"][key]] for name in affected}
    def orders(name, root_key):
        net = next(net for net in doc.nets if net.name == name)
        remaining = [key for key in net.connections if key != root_key]
        return [tuple(remaining), tuple(reversed(remaining))]

    # This is the joint terminal-escape/backtracking search: each affected net
    # is ripped up together, each has independent root/access and residual
    # attachment order, and both route orders are tried.  The four unaffected
    # baseline nets remain exact hard geometry, not a relaxed resource model.
    def candidate_plans():
        for route_order in (affected, tuple(reversed(affected))):
            for first_root in roots[route_order[0]]:
                for first_order in orders(route_order[0], first_root[0]):
                    for second_root in roots[route_order[1]]:
                        for second_order in orders(route_order[1], second_root[0]):
                            yield route_order, (first_root, first_order), (second_root, second_order)
    plans = itertools.islice(candidate_plans(), max_attempts)
    emit({"event":"design", "nets":affected, "max_attempts":max_attempts,
          "max_seconds":max_seconds, "baseline":"_sky130_half_v1_iter12.pkl"})
    stop = False
    for plan_id, (route_order, first, second) in enumerate(plans):
        if time.perf_counter() - started >= max_seconds:
            break
        attempts += 1
        one = time.perf_counter()
        log = {"event":"attempt", "id":plan_id, "order":route_order,
               "roots":[repr(first[0]),repr(second[0])], "attachment_orders":[first[1],second[1]]}
        solved = dict(ctx["baseline"])
        try:
            foreign = [box for other, route in solved.items() if other not in affected
                       for box in _path_geometry(route, ctx["layers"], ctx["via_defs"],
                                                ctx["unit"], ctx["die"])]
            first_route = route_tree(ctx, route_order[0], first[0][0], first[0][1], first[1], foreign)
            foreign_first = foreign + list(_path_geometry(first_route, ctx["layers"],
                                                          ctx["via_defs"], ctx["unit"], ctx["die"]))
            second_route = route_tree(ctx, route_order[1], second[0][0], second[0][1], second[1], foreign_first)
            solved[route_order[0]] = first_route
            solved[route_order[1]] = second_route
            routes = [solved[net.name] for net in doc.nets]
            complete += 1
            score, pairs = score(ctx, routes)
            log.update(score=score, seconds=time.perf_counter()-one,
                       conflicts=[[a.net,b.net] for a,b in pairs[:12]])
            if best_score is None or score < best_score:
                best_score, best_state = score, solved
                log["new_best"] = True
            if score[0] == 0 and score[2] == 0:
                strict_attempts += 1
                try:
                    validate(ctx, routes)
                    clean += 1
                    log["strict"] = "PASS"
                    stop = True
                except Exception as exc:
                    log["strict"] = "FAIL: " + str(exc)
        except Exception as exc:
            no_attachment += 1
            log.update(score=None, error=type(exc).__name__+": "+str(exc),
                       seconds=time.perf_counter()-one)
        emit(log)
        if stop:
            break
    emit({"event": "summary", "attempts": attempts, "complete": complete,
          "no_attachment": no_attachment, "best": best_score,
          "strict_attempts": strict_attempts, "clean": clean,
          "seconds": time.perf_counter()-started})


if __name__ == "__main__":
    main()
