"""One bounded sky130 half_v1 multilayer boundary-access experiment.

Evidence only: frozen DEF ports, unchanged production source/tests and unchanged
strict physical/resource/final validators.  The terminal-local controls run
before the single complete staggered-via candidate.  No Magic/netgen or emitted
accepted design.  Run from packages/pijl-silicon with PYTHONPATH=src.
"""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import pickle
import time
from pathlib import Path

from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import (
    Point, RouteBox, RoutedNet, Via, _layer_models, _macro_geometry,
    _path_geometry, _top_pin_geometry, _via_models, RouteError,
)
from pijl_silicon.route.geometry import macro_geometry, pin_access
from pijl_silicon.route.supplies import explicit_supply_nets
from pijl_silicon.route.grid import route_two
from pijl_silicon.route.negotiate import (
    _track_axes, overuse, path_resources, shapes_for, validate_candidates,
)

ROOT = Path(__file__).resolve().parents[2]
STATE = Path(__file__).with_name("_sky130_half_v1_iter12.pkl")
NET1 = "__port/half_adder/1/0"


def emit(row):
    print(json.dumps(row, sort_keys=True, default=str), flush=True)


def via_models(points, layers, vias):
    transitions = sorted({Point(max(a.layer, b.layer), a.x, a.y)
                          for a, b in zip(points, points[1:]) if a.layer != b.layer},
                         key=lambda p: (p.layer, p.x, p.y))
    result = []
    for point in transitions:
        model = vias[(point.layer - 1, point.layer)]
        result.append(Via(model.name, layers[point.layer - 1].name,
                          layers[point.layer].name, model.cut, point.x, point.y))
    return tuple(result)


def replace(points, start, end, replacement):
    assert points[start] == replacement[0]
    assert points[end] == replacement[-1]
    return tuple(points[:start] + list(replacement) + list(points[end + 1:]))


def main():
    started = time.perf_counter()
    pk = pdk.load("sky130")
    layers = _layer_models(pk)
    vias = _via_models(pk, layers)
    design = json.loads((ROOT / "designs/half_adder/v1/generic.json").read_text())
    doc = place(pk, design, seed=0, iterations=0).def_document()
    macros = _macro_geometry(pk)
    doc = explicit_supply_nets(doc, macros, layers)
    unit = doc.units_per_micron
    die = tuple(doc.die_area)
    geo = macro_geometry(doc, macros, {layer.name: layer.index for layer in layers})
    terminal_nets = {terminal: net.name for net in doc.nets
                     for terminal in net.connections}
    static = [RouteBox(*box) for boxes in geo.blockers.values() for box in boxes]
    pin_points, pin_rects, top_rects = {}, {}, {}
    for key, rects in geo.pins.items():
        pin_rects[key] = list(rects)
        pin_points[key] = [item.point for item in pin_access(rects, layers, unit, Point)]
        for layer, box in rects:
            static.append(RouteBox(*box, terminal_nets.get(key)))
    for pin in doc.pins:
        point, rect = _top_pin_geometry(pin, layers, unit)
        key = ("PIN", pin.name)
        pin_points[key] = [point]
        top_rects[key] = [(point.layer, rect)]
        static.append(RouteBox(*rect, terminal_nets.get(key)))
    access = [(layer, rect) for net in doc.nets for key in net.connections
              for layer, rect in pin_rects.get(key, top_rects.get(key, ()))]
    state = pickle.loads(STATE.read_bytes())
    assert set(state["previous_routes"]) == {net.name for net in doc.nets}
    baseline = dict(state["previous_routes"])
    axes = _track_axes(layers, unit, die)
    emit({"event": "state", "sha256": hashlib.sha256(STATE.read_bytes()).hexdigest(),
          "ports": {"a": [1, 0, 10580], "VPWR": [1, 0, 10880]},
          "center_pitch_dbu": 300})

    # Exact terminal-local controls, before constructing the full candidate.
    # A direct higher-layer escape needs a fixed via at the frozen port.  The
    # enclosure is not clipped.  The positive control below exercises the same
    # fixed-via model at an in-die track intersection.
    direct_started = time.perf_counter()
    direct_model = vias[(1, 2)]
    direct_pads = []
    for name, rect in direct_model.rectangles:
        if name not in {"met1", "met2"}:
            continue
        box = tuple(round(value * unit) + (0 if i % 2 == 0 else 10580)
                    for i, value in enumerate(rect))
        contained = (die[0] <= box[0] < box[2] <= die[2]
                     and die[1] <= box[1] < box[3] <= die[3])
        direct_pads.append({"layer": name, "box": box, "contained": contained})
    assert direct_pads and not all(item["contained"] for item in direct_pads)
    direct = "REJECT_OUTSIDE_DIE"
    model = vias[(1, 2)]
    pads = {name: tuple(round(value * unit) for value in rect)
            for name, rect in model.rectangles}
    emit({"event": "control_direct_via_at_frozen_port", "result": direct,
          "via": model.name, "relative_pads_dbu": pads,
          "absolute_pads_dbu": direct_pads,
          "seconds": time.perf_counter() - direct_started})

    # Moving both vias in-die still requires real met1 wires at both frozen
    # ports.  Measure those two wires with the production conflict predicate;
    # no approximate 560-DBU hand calculation is used as a gate.
    local = [
        RoutedNet(NET1, (), (Point(1, 0, 10580), Point(1, 0, 10030)), ()),
        RoutedNet("VPWR", (), (Point(1, 0, 10880), Point(1, 0, 11050)), ()),
    ]
    local_shapes = [shapes_for(box, layers, unit)
                    for net in local
                    for box in _path_geometry(net, layers, vias, unit, die)]
    local_counts, local_pairs = overuse(local_shapes)
    emit({"event": "control_shifted_vias_terminal_wires",
          "pairs": len(local_pairs), "overuse": sum(local_counts.values()),
          "rectangles": [list(box.box) for net in local
                         for box in _path_geometry(net, layers, vias, unit, die)],
          "conflicts": [{"left": a.net, "left_box": a.key[2],
                         "right": b.net, "right_box": b.key[2],
                         "spacing": max(a.spacing, b.spacing)}
                        for a, b in local_pairs]})
    # Positive control: the same M1M2 fixed via is legal at the selected
    # in-die track intersection with no obstacles.
    route_two(Point(1, 690, 10030), Point(2, 690, 10030), layers, vias,
              unit, die, {}, (), net=NET1)
    emit({"event": "control_in_die_track_via", "result": "PASS",
          "point": [2, 690, 10030]})

    def score(routes, label):
        t0 = time.perf_counter()
        shapes = {name: [shapes_for(box, layers, unit)
                         for box in _path_geometry(net, layers, vias, unit, die)]
                  for name, net in routes.items()}
        counts, pairs = overuse([box for values in shapes.values() for box in values])
        pairs = list(pairs)
        occupancy = defaultdict(set)
        for name, net in routes.items():
            for resource in path_resources(net.points, axes):
                occupancy[resource].add(name)
        resource_overuse = sum(max(0, len(users) - 1) for users in occupancy.values())
        row = {"event": "complete_candidate", "label": label,
               "pairs": len(pairs), "overuse": sum(counts.values()),
               "resource_overuse": resource_overuse,
               "conflicts": [{"left": a.net, "left_box": a.key[2],
                              "right": b.net, "right_box": b.key[2]}
                             for a, b in pairs],
               "seconds": time.perf_counter() - t0}
        emit(row)
        return row

    score(baseline, "preserved-state12")
    candidate = dict(baseline)

    # net1: replace only the repeated boundary branch between its existing
    # met1 joint and return to that joint.  M2 x=690 avoids VGND's x=1380 M2.
    old = candidate[NET1]
    p = list(old.points)
    joint = Point(1, 1380, 7140)
    branch = [joint, Point(1, 690, 7140), Point(2, 690, 7140),
              Point(2, 690, 10030), Point(1, 690, 10030),
              Point(1, 0, 10030), Point(1, 0, 10580),
              Point(1, 0, 10030), Point(1, 690, 10030),
              Point(2, 690, 10030), Point(2, 690, 7140),
              Point(1, 690, 7140), joint]
    new_points = replace(p, 5, 13, branch)
    candidate[NET1] = RoutedNet(old.name, old.connections, new_points,
                                via_models(new_points, layers, vias))

    # VPWR: retain its existing M2 joint, use a disjoint x=2530 M2 escape,
    # then a short in-die M1 access at y=11050 and the frozen boundary port.
    old = candidate["VPWR"]
    p = list(old.points)
    joint = Point(1, 1380, 13260)
    branch = [joint, Point(2, 1380, 13260), Point(2, 2530, 13260),
              Point(2, 2530, 11050), Point(1, 2530, 11050),
              Point(1, 2530, 11050), Point(1, 0, 11050),
              Point(1, 0, 10880), Point(1, 0, 11050),
              Point(1, 2530, 11050), Point(1, 2530, 11050),
              Point(2, 2530, 11050), Point(2, 2530, 13260),
              Point(2, 1380, 13260), joint]
    new_points = replace(p, 10, 14, branch)
    candidate["VPWR"] = RoutedNet(old.name, old.connections, new_points,
                                  via_models(new_points, layers, vias))
    row = score(candidate, "one-staggered-multilayer-access")

    # No weakened gate: every actual LEF/DEF blocker, terminal access and emitted
    # net is supplied to the unchanged validator.  The known physical conflict
    # must already reject this candidate.
    gate_started = time.perf_counter()
    try:
        validate_candidates(list(candidate.values()), layers, vias, unit, die,
                            static, access, pin_points)
        gate = "UNEXPECTED_PASS"
    except (RouteError, ValueError) as exc:
        gate = str(exc)
    emit({"event": "strict_final_gate", "result": gate,
          "attempted": 1, "clean": int(gate == "UNEXPECTED_PASS"),
          "seconds": time.perf_counter() - gate_started})
    emit({"event": "complete", "seconds": time.perf_counter() - started,
          "disposition": "EVIDENCE-ONLY NOT READY"})


if __name__ == "__main__":
    main()
