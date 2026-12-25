"""Bounded segment-split conflict localization from sky130 half_v1 state 12.

Evidence-only.  No product/test mutation, no emitted design, no Magic/netgen.
The baseline and exactly one local correction are measured with the production
path geometry and unchanged ``validate_candidates`` gate.  Run from
packages/pijl-silicon with PYTHONPATH=src and PDK_ROOT=/opt/pdks.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
import pickle
import time
from pathlib import Path

from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import (
    Point, RouteBox, _layer_models, _macro_geometry, _path_geometry,
    _top_pin_geometry, _via_models,
)
from pijl_silicon.route.geometry import macro_geometry, pin_access
from pijl_silicon.route.negotiate import (
    _candidate, _track_axes, overuse, path_resources, shapes_for,
    validate_candidates,
)
from pijl_silicon.route.supplies import explicit_supply_nets

ROOT = Path(__file__).resolve().parents[2]
STATE = Path(__file__).with_name("_sky130_half_v1_iter12.pkl")
NET1 = "__port/half_adder/1/0"


def emit(row):
    print(json.dumps(row, sort_keys=True, default=str), flush=True)


def key(point):
    return (point.layer, point.x, point.y)


def main():
    started = time.perf_counter()
    emit({"event": "state", "sha256": hashlib.sha256(STATE.read_bytes()).hexdigest()})
    state = pickle.loads(STATE.read_bytes())
    baseline = dict(state["previous_routes"])
    process = pdk.load("sky130")
    design = json.loads((ROOT / "designs/half_adder/v1/generic.json").read_text())
    doc = place(process, design, seed=0, iterations=0).def_document()
    layers = _layer_models(process)
    macros = _macro_geometry(process)
    doc = explicit_supply_nets(doc, macros, layers)
    unit = doc.units_per_micron
    vias = _via_models(process, layers)
    axes = _track_axes(layers, unit, tuple(doc.die_area))

    geo = macro_geometry(doc, macros, {x.name: x.index for x in layers})
    static = [RouteBox(*box) for boxes in geo.blockers.values() for box in boxes]
    pin_points, access = {}, []
    for terminal, rects in geo.pins.items():
        for item in pin_access(rects, layers, unit, Point):
            pin_points.setdefault(terminal, []).append(item.point)
            access.append((item.point.layer, item.box))
            static.append(RouteBox(*item.box))
    for pin in doc.pins:
        point, rect = _top_pin_geometry(pin, layers, unit)
        terminal = ("PIN", pin.name)
        pin_points[terminal] = [point]
        access.append((point.layer, rect))
        static.append(RouteBox(*rect))
        if pin.name in ("a", "VPWR"):
            # No point->RECT: explicit DEF RECTS have different origins from
            # their access point (a=(0,10580), RECTS y=10480/10560;
            # VPWR=(0,10880), RECT y=10840..10920).
            emit({"event": "port", "name": pin.name, "point": key(point),
                  "rect": rect, "centered_at_point": point.y == (rect[1] + rect[3]) // 2,
                  "spacing_to_next_port": 300 if pin.name == "a" else None})

    def measure(routes, label, gate):
        t0 = time.perf_counter()
        shapes = {
            name: [shapes_for(box, layers, unit)
                   for box in _path_geometry(net, layers, vias, unit, doc.die_area)]
            for name, net in routes.items()
        }
        counts, pairs = overuse([box for values in shapes.values() for box in values])
        pairs = list(pairs)
        occupancy = defaultdict(set)
        for name, net in routes.items():
            for resource in path_resources(net.points, axes):
                occupancy[resource].add(name)
        resource_overuse = sum(max(0, len(users) - 1) for users in occupancy.values())
        unique = sorted(set((a.net, a.key, b.net, b.key) for a, b in pairs))
        row = {
            "event": "candidate", "label": label, "pairs": len(pairs),
            "physical_overuse": sum(counts.values()),
            "resource_overuse": resource_overuse,
            "points": sum(len(net.points) for net in routes.values()),
            "vias": sum(len(net.vias) for net in routes.values()),
            "unique_pairs": unique,
            "pair_owners": [{"nets": list(owner), "pairs": count}
                              for owner, count in sorted(Counter(
                                  tuple(sorted((a.net, b.net))) for a, b in pairs).items())],
            "seconds": time.perf_counter() - t0,
        }
        emit(row)
        if gate:
            t1 = time.perf_counter()
            try:
                validate_candidates([routes[net.name] for net in doc.nets],
                                    layers, vias, unit, doc.die_area,
                                    static, access, pin_points)
                emit({"event": "strict_gate", "ok": True,
                      "seconds": time.perf_counter() - t1})
            except Exception as exc:
                emit({"event": "strict_gate", "ok": False,
                      "type": type(exc).__name__, "error": str(exc),
                      "seconds": time.perf_counter() - t1})
        return shapes

    old = list(baseline[NET1].points)
    for index, (a, b) in enumerate(zip(old, old[1:])):
        ka, kb = key(a), key(b)
        if {ka, kb} == {(1, 0, 6460), (1, 0, 10580)}:
            emit({"event": "conflicting_edge", "edge_index": index,
                  "from": ka, "to": kb, "owner": NET1,
                  "emitted_rect": (0, 6320, 140, 10720),
                  "foreign_owner": "VPWR",
                  "foreign_rect": (0, 10740, 1520, 11020)})
    measure(baseline, "preserved-state12", gate=False)

    # One bounded local split/rip-up correction: replace both serialized
    # traversals of the same undirected edge.  Split at y=10540, detour to
    # met2 x=230, and return to the exact original met1 terminal.  No terminal,
    # other-net geometry, spacing rule, or connectivity check is changed.
    detour = [(1, 0, 6460), (1, 0, 10540), (1, 230, 10540),
              (2, 230, 10540), (2, 0, 10540), (1, 0, 10540),
              (1, 0, 10580)]
    candidate_points = []
    index = 0
    replacements = 0
    while index < len(old):
        if (index + 2 < len(old)
                and key(old[index]) == (1, 0, 6460)
                and key(old[index + 1]) == (1, 0, 10580)
                and key(old[index + 2]) == (1, 0, 6460)):
            # Serialized tree contains A->B->A.  Replace both traversals as
            # one excursion, avoiding the old middle-point consumption bug.
            sequence = detour + detour[-2::-1]
            candidate_points.extend(Point(*point) for point in sequence)
            replacements += 2
            index += 3
        else:
            candidate_points.append(old[index])
            index += 1
    assert replacements == 2
    candidate = dict(baseline)
    source_net = next(net for net in doc.nets if net.name == NET1)
    candidate[NET1] = _candidate(source_net, candidate_points, vias, layers)
    emit({"event": "split", "edge_replacements": replacements,
          "detour": detour, "net1_points": len(candidate_points),
          "net1_vias": len(candidate[NET1].vias)})
    measure(candidate, "split-y10540-met2-x230", gate=True)
    emit({"event": "done", "status": "NONCONVERGED",
          "elapsed_s": time.perf_counter() - started})


if __name__ == "__main__":
    main()
