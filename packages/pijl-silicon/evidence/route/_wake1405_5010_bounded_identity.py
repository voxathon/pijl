"""Wake1405 bounded path-dependent identity controls.

Run from packages/pijl-silicon with PYTHONPATH=src and numpy available.
No PDK, oracle, source file, or check is modified. --state12 replays only the
preserved production TrackCosts single-net probe and independent exact gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from pijl_silicon.route import Point, RoutingLayer, ViaGeometry
from pijl_silicon.route.grid import route_two


def control() -> list[dict]:
    layers = (
        RoutingLayer("m1", 0, "HORIZONTAL", 1.0, 0.0, 0.2, 0.2),
        RoutingLayer("m2", 1, "VERTICAL", 1.0, 0.0, 0.2, 0.2),
    )
    via = ViaGeometry("V", "m1", "m2", "cut", (
        ("m1", (-0.1, -0.1, 0.1, 0.1)),
        ("m2", (-0.1, -0.1, 0.1, 0.1))))
    arguments = dict(layers=layers, vias={(0, 1): via}, unit=1000,
                     die=(0, 0, 3000, 3000),
                     blockers={0: [(1500, 900, 2400, 1900)]})
    out = []
    for name, end in (("historical", Point(0, 2000, 2000)),
                      ("target_m2", Point(1, 2000, 2000))):
        start = time.perf_counter()
        try:
            path = route_two(Point(0, 0, 0), end, **arguments)
            out.append({"case": name, "result": "route",
                        "points": [[p.layer, p.x, p.y] for p in path],
                        "seconds": time.perf_counter() - start})
        except ValueError as exc:
            out.append({"case": name, "result": "error", "error": str(exc),
                        "seconds": time.perf_counter() - start})
    # Supplying the omitted terminal access makes the met1 target legal, but
    # old A* takes an entirely met1 route, not a predecessor-distinct path.
    arguments["access"] = ((0, (1850, 1850, 2150, 2150)),)
    start = time.perf_counter()
    path = route_two(Point(0, 0, 0), Point(0, 2000, 2000), **arguments)
    out.append({"case": "historical_with_terminal_access", "result": "route",
                "points": [[p.layer, p.x, p.y] for p in path],
                "seconds": time.perf_counter() - start})
    return out


def state12() -> list[dict]:
    import copy
    import pickle
    from pijl_silicon import pdk
    from pijl_silicon.place import place
    from pijl_silicon.route import (_layer_models, _macro_geometry,
                                    _path_geometry, _via_models, RouteBox)
    from pijl_silicon.route.geometry import macro_geometry, pin_access
    from pijl_silicon.route.negotiate import (
        PhysicalHistory, PhysicalPresent, TrackCosts, _track_axes,
        conflict_pairs, shapes_for, validate_candidates)
    from pijl_silicon.route.supplies import explicit_supply_nets
    from pijl_silicon.route import _top_pin_geometry
    from _wake1381_e7df_edge_ownership import temporary_hook

    root = Path.cwd()
    path = root / "evidence/route/_sky130_half_v1_iter12.pkl"
    raw = path.read_bytes()
    state = pickle.loads(raw)
    pk = pdk.load("sky130")
    design = json.loads((root / "designs/half_adder/v1/generic.json").read_text())
    doc = place(pk, design, seed=0, iterations=0).def_document()
    layers = _layer_models(pk)
    macros = _macro_geometry(pk)
    doc = explicit_supply_nets(doc, macros, layers)
    unit = doc.units_per_micron
    previous = state["previous_routes"]
    vias = _via_models(pk, layers)
    all_shapes = {name: [shapes_for(box, layers, unit)
                         for box in _path_geometry(net, layers, vias, unit, doc.die_area)]
                  for name, net in previous.items()}
    before = list(conflict_pairs([b for shapes in all_shapes.values() for b in shapes]))
    net1_name = "__port/half_adder/1/0"
    net1 = previous[net1_name]
    hooked_route_once = temporary_hook()
    soft = {name: [RouteBox(*s.key[2], name, s.key[0]) for s in shapes]
            for name, shapes in all_shapes.items() if name != net1_name}
    present = PhysicalPresent(layers, unit)
    present.update({name: [RouteBox(*s.key[2], name, s.key[0]) for s in shapes]
                    for name, shapes in all_shapes.items()})
    present.present_factor = state["present_factor"]
    occupancy = {}
    for name, resources in state["previous_resources"].items():
        for resource in resources:
            occupancy.setdefault(resource, set()).add(name)
    costs = TrackCosts(occupancy, state["history"], _track_axes(layers, unit, doc.die_area),
                       layers, unit, PhysicalHistory(state["physical_counts"]),
                       state["present_factor"], present)
    costs.net = net1_name
    start = time.perf_counter()
    result = hooked_route_once(copy.deepcopy(doc), pk, seed=0,
        negotiation_costs={net1_name: costs}, routing_cache={"blockers": (), "indices": None, "clear": {}},
        soft_routes=soft, conflict_obstacles={net1_name: []}, only_net=net1_name)
    elapsed = time.perf_counter() - start
    candidate = result.nets[0]
    # Reuse the exact saved complete candidate set and final gate. The
    # predecessor's source hook is evidence-only and only adds no obstacles.
    candidates = [candidate if name == net1_name else old for name, old in previous.items()]
    static = [RouteBox(*box) for boxes in macro_geometry(doc, macros, {x.name: x.index for x in layers}).blockers.values() for box in boxes]
    pin_points, pin_rects, access, top_rects = {}, {}, [], {}
    geo = macro_geometry(doc, macros, {x.name: x.index for x in layers})
    for key, rects in geo.pins.items():
        for item in pin_access(rects, layers, unit, Point):
            pin_points.setdefault(key, []).append(item.point)
            pin_rects.setdefault(key, []).append((item.point.layer, item.box))
            access.append((item.point.layer, item.box))
        for layer, box in rects:
            static.append(RouteBox(*box))
    for pin in doc.pins:
        point, rect = _top_pin_geometry(pin, layers, unit)
        key = ("PIN", pin.name)
        pin_points[key] = [point]
        top_rects[key] = [(point.layer, rect)]
        access.append((point.layer, rect))
        static.append(RouteBox(*rect))
    gate_ok = True
    gate_error = None
    try:
        validate_candidates(candidates, layers, vias, unit, doc.die_area,
                            static, access, pin_points)
    except Exception as exc:
        gate_ok = False
        gate_error = str(exc)
    return [
        {"event": "state", "sha256": hashlib.sha256(raw).hexdigest(),
         "next_iteration": state["next_iteration"]},
        {"event": "before", "overuse": 2 * len(before), "pairs": len(before),
         "resource_overuse": state["report"][-1]["resource_overuse"]},
        {"event": "production_track_replay", "segments": len(candidate.points) - 1,
         "vias": len(candidate.vias), "seconds": elapsed,
         "gate_ok": gate_ok, "gate_error": gate_error},
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--state12", action="store_true")
    args = parser.parse_args()
    entries = state12() if args.state12 else control()
    for entry in entries:
        print(json.dumps(entry, sort_keys=True), flush=True)
