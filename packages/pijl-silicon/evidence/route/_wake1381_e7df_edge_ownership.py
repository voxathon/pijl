"""Wake1381 exact state-12 edge/blocker ownership control.

This is an evidence probe, not production integration.  It temporarily adds
only the predecessor's explicit conflict-obstacle keyword to _route_once so
the exact stopped transition can be replayed.  It does not import or enable
either rejected legalizer and never changes a spacing or acceptance check.
"""
from __future__ import annotations

import copy
import hashlib
import inspect
import json
import pickle
import time
from pathlib import Path

from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import (
    Point, RouteBox, _layer_models, _macro_geometry, _path_geometry,
    _top_pin_geometry, _via_models, _route_once, RouteError,
)
import pijl_silicon.route as route_module
from pijl_silicon.route.geometry import macro_geometry, pin_access
from pijl_silicon.route.negotiate import (
    PhysicalPresent, PhysicalHistory, TrackCosts, _track_axes, conflict_pairs, shapes_for, validate_candidates,
)
from pijl_silicon.route.supplies import explicit_supply_nets

ROOT = Path(__file__).resolve().parents[2]
STATE = Path(__file__).with_name("_sky130_half_v1_iter12.pkl")
NET1 = "__port/half_adder/1/0"


def emit(row):
    print(json.dumps(row, sort_keys=True, default=str), flush=True)


def points(values):
    return [[p.layer, p.x, p.y] for p in values]


def temporary_hook():
    """Add only the exact predecessor hook in memory; no source mutation."""
    source = inspect.getsource(route_module._route_once)
    source = source.replace(
        "                soft_routes: dict[str, list] | None = None,\n",
        "                soft_routes: dict[str, list] | None = None,\n"
        "                conflict_obstacles: dict[str, list] | None = None,\n", 1)
    source = source.replace(
        "    if soft_routes:\n",
        "    if conflict_obstacles:\n"
        "        for shapes in conflict_obstacles.values():\n"
        "            for shape in shapes:\n"
        "                if shape.layer is not None:\n"
        "                    blockers.setdefault(shape.layer, []).append(shape)\n"
        "    if soft_routes:\n", 1)
    namespace = dict(route_module.__dict__)
    exec(compile(source, "<wake1381-route-once-hook>", "exec"), namespace)
    return namespace["_route_once"]


def main():
    started = time.perf_counter()
    emit({"event": "state", "sha256": hashlib.sha256(STATE.read_bytes()).hexdigest()})
    hooked_route_once = temporary_hook()
    pk = pdk.load("sky130")
    design = json.loads((ROOT / "designs/half_adder/v1/generic.json").read_text())
    doc = place(pk, design, seed=0, iterations=0).def_document()
    layers = _layer_models(pk)
    macros = _macro_geometry(pk)
    doc = explicit_supply_nets(doc, macros, layers)
    unit = doc.units_per_micron
    vias = _via_models(pk, layers)
    state = pickle.loads(STATE.read_bytes())
    previous = state["previous_routes"]
    all_shapes = {
        name: [shapes_for(box, layers, unit)
               for box in _path_geometry(net, layers, vias, unit, doc.die_area)]
        for name, net in previous.items()
    }
    pairs = list(conflict_pairs([box for shapes in all_shapes.values() for box in shapes]))
    emit({"event": "before", "pairs": len(pairs), "overuse": 2 * len(pairs),
          "resource_overuse": state.get("ledger", state.get("report", [{}]))[-1].get("resource_overuse")})
    hard = {}
    for a, b in pairs:
        other = b.net if a.net == NET1 else a.net
        obstacle = b if a.net == NET1 else a
        hard.setdefault(other, []).append(RouteBox(
            *obstacle.key[2], NET1, obstacle.key[0]))
    soft = {name: [RouteBox(*s.key[2], name, s.key[0]) for s in shapes]
            for name, shapes in all_shapes.items() if name != NET1}
    vpwr = hooked_route_once(
        copy.deepcopy(doc), pk, seed=0, only_net="VPWR",
        negotiation_costs={"VPWR": None},
        routing_cache={"blockers": (), "indices": None, "clear": {}},
        conflict_obstacles={"VPWR": hard.get("VPWR", [])},
        soft_routes={name: shapes for name, shapes in soft.items()
                     if name != "VPWR"}).nets[0]
    vpwr_shapes = [shapes_for(box, layers, unit)
                   for box in _path_geometry(vpwr, layers, vias, unit, doc.die_area)]
    trial_shapes = dict(all_shapes)
    trial_shapes["VPWR"] = vpwr_shapes
    after_vpwr = list(conflict_pairs([b for shapes in trial_shapes.values() for b in shapes]))
    emit({"event": "vpwr_detour", "points": points(vpwr.points),
          "pairs": len(after_vpwr), "overuse": 2 * len(after_vpwr)})

    other_soft = {name: [RouteBox(*s.key[2], name, s.key[0]) for s in shapes]
                  for name, shapes in trial_shapes.items() if name != NET1}
    base_kwargs = dict(
        seed=0, only_net=NET1,
        routing_cache={"blockers": (), "indices": None, "clear": {}},
        soft_routes=other_soft, conflict_obstacles={NET1: []})
    for mode in ("production_track",):
        costs = None
        if mode in ("physical_present", "strong_present", "production_track"):
            present = PhysicalPresent(layers, unit)
            present.update({name: [RouteBox(*shape.key[2], name, shape.key[0]) for shape in shapes] for name, shapes in trial_shapes.items()})
            if mode == "strong_present":
                present.present_factor = 10000
            if mode == "production_track":
                from collections import defaultdict
                occupancy = defaultdict(set)
                for resource, names in state["previous_resources"].items():
                    if isinstance(names, str):
                        continue
                    for name in names:
                        occupancy[resource].add(name)
                for name, resources in state["previous_resources"].items():
                    if not isinstance(resources, str):
                        continue
                # Resume state stores net -> resources; production rebuilds the inverse.
                occupancy = defaultdict(set)
                for name, resources in state["previous_resources"].items():
                    for resource in resources:
                        occupancy[resource].add(name)
                present.present_factor = state["present_factor"]
                costs = TrackCosts(occupancy, state["history"], _track_axes(layers, unit, doc.die_area), layers, unit,
                    PhysicalHistory(state["physical_counts"]), state["present_factor"], present)
                costs.net = NET1
            else:
                costs = PhysicalCosts(layers, unit, present, NET1)
        if costs is not None:
            emit({"event":"direct_cost","mode":mode,"box":costs.box_cost(1,(320,7680,600,10720))})
        from pijl_silicon.route.grid import route_access
        from pijl_silicon.route import _pin_geometry, _top_pin_geometry
        # Reproduce the first net1 terminal connection with production inputs.
        pin_points = {}
        pin_rects = {}
        top_rects = {}
        geo = macro_geometry(doc, macros, {x.name: x.index for x in layers})
        for key, pts in geo.pins.items():
            conn = (key[0], key[1])
            pin_points[conn] = [Point(*pt) for pt in pts]
            pin_rects[conn] = [(layer, raw) for layer, raw in geo.pin_rects.get(key, ())]
        for pin in doc.pins:
            pt, raw = _top_pin_geometry(pin, layers, unit)
            pin_points[("PIN", pin.name)] = [pt]
            top_rects[("PIN", pin.name)] = [(pt.layer, raw)]
        access = [(layer, raw) for conn in (("half_adder/1", "A"), ("half_adder/1", "B"), ("half_adder/1", "CIN"), ("half_adder/1", "S"), ("half_adder/1", "COUT")) for layer, raw in pin_rects.get(conn, top_rects.get(conn, ()))]
        emit({"event":"net1_terminals","mode":mode,"keys":sorted([list(k) for k in pin_points if k[1] in ("A","B","CIN","S","COUT")])})
        # Hook each route_access call and retain its source/target and result.
        original_access = route_access
        import pijl_silicon.route as route_module
        def traced_access(starts, targets, *args, **kwargs):
            out = original_access(starts, targets, *args, **kwargs)
            emit({"event":"access","mode":mode,"starts":[[p.layer,p.x,p.y] for p in starts],"targets":[[p.layer,p.x,p.y] for p in targets],"path":points(out[0])})
            return out
        route_module.route_access = traced_access
        try:
            candidate = hooked_route_once(
                copy.deepcopy(doc), pk, negotiation_costs={NET1: costs}, **base_kwargs).nets[0]
        except Exception as exc:
            emit({"event": "net1", "mode": mode, "ok": False, "error": str(exc)})
            continue
        emitted = _path_geometry(candidate, layers, vias, unit, doc.die_area)
        emit({"event": "net1", "mode": mode, "ok": True,
              "points": points(candidate.points), "vias": len(candidate.vias),
              "segments": len(candidate.points) - 1})
        emitted_shapes=[shapes_for(box,layers,unit) for box in emitted]
        emit({"event":"net1_own_pairs","mode":mode,"pairs":len(list(conflict_pairs(emitted_shapes))),
              "foreign_pairs":len(list(conflict_pairs(emitted_shapes+[shapes_for(box,layers,unit) for name,ss in trial_shapes.items() if name != NET1 for box in _path_geometry(previous[name],layers,vias,unit,doc.die_area)]))) })
        # Dump the exact complete emitted rectangles before any gate call.
        for index, (a, b) in enumerate(zip(candidate.points, candidate.points[1:])):
            if a.layer != b.layer or a == b:
                continue
            half = max(1, round(layers[a.layer].width * unit)) / 2
            raw = (round(min(a.x, b.x) - half), round(min(a.y, b.y) - half),
                   round(max(a.x, b.x) + half), round(max(a.y, b.y) + half))
            clearance = round(layers[a.layer].spacing * unit)
            expanded = (raw[0] - clearance, raw[1] - clearance,
                        raw[2] + clearance, raw[3] + clearance)
            owners = sorted({s.net for s in other_soft.get("VPWR", ())
                             if s.layer == a.layer and
                             max(expanded[0], s.x0) < min(expanded[2], s.x1) and
                             max(expanded[1], s.y0) < min(expanded[3], s.y1)})
            emit({"event": "segment_ownership", "mode": mode, "index": index,
                  "a": [a.layer, a.x, a.y], "b": [b.layer, b.x, b.y],
                  "emitted": raw, "expanded": expanded, "soft_owners": owners})
        candidates = [candidate if n == NET1 else vpwr if n == "VPWR" else old
                      for n, old in previous.items()]
        final_pairs = list(conflict_pairs([
            shapes_for(box, layers, unit) for net in candidates
            for box in _path_geometry(net, layers, vias, unit, doc.die_area)]))
        emit({"event": "pre_gate", "mode": mode, "pairs": len(final_pairs),
              "overuse": 2 * len(final_pairs),
              "unique": sorted(set((a.net, a.key, b.net, b.key)
                                   for a, b in final_pairs))})
        geo = macro_geometry(doc, macros, {x.name: x.index for x in layers})
        static = [RouteBox(*box) for boxes in geo.blockers.values() for box in boxes]
        pin_points, pin_rects, access, top_rects = {}, {}, [], {}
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
        try:
            validate_candidates(candidates, layers, vias, unit, doc.die_area,
                                static, access, pin_points)
            emit({"event": "gate", "mode": mode, "ok": True})
        except RouteError as exc:
            emit({"event": "gate", "mode": mode, "ok": False, "error": str(exc)})
    emit({"event": "done", "elapsed_s": time.perf_counter() - started})


class PhysicalCosts:
    """Minimal source-faithful adapter for the production physical cost API."""
    def __init__(self, layers, unit, present, net):
        self.layers, self.unit, self.present, self.net = layers, unit, present, net

    def get(self, key, default=0):
        layer, raw = key
        model = next(x for x in self.layers if x.index == layer)
        return self.present.cost(layer, raw, round(model.spacing * self.unit),
                                 max(1, round(model.pitch * self.unit)), self.net)

    def box_cost(self, layer, raw):
        return self.get((layer, raw), 0)


if __name__ == "__main__":
    main()
