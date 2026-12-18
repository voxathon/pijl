"""Deterministic resource accounting for negotiated detailed routing.

Only emitted route geometry is negotiable.  LEF pins and obstructions remain
hard obstacles in every A* iteration.  The helpers here deliberately contain
no placement, PDK-name, or acceptance-policy special cases.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass


def resource_key(layer, layer_name, box):
    return (layer if layer is not None else -1, layer_name or "", tuple(box))


@dataclass(frozen=True, slots=True)
class Shape:
    key: tuple
    net: str
    spacing: int


def shapes_for(box, layers, unit):
    spacing = 0
    if box.layer is not None:
        layer = next(x for x in layers if x.index == box.layer)
        spacing = round(layer.spacing * unit)
    return Shape(resource_key(box.layer, box.layer_name, box.box), box.net, spacing)


def conflict_pairs(shapes):
    groups = defaultdict(list)
    for shape in shapes:
        groups[shape.key[:2]].append(shape)
    for physical_layer in sorted(groups):
        group = sorted(groups[physical_layer], key=lambda s: (s.key, s.net))
        for i, left in enumerate(group):
            a = left.key[2]
            for right in group[i + 1:]:
                if left.net == right.net:
                    continue
                b = right.key[2]
                spacing = max(left.spacing, right.spacing)
                if (a[0] < b[2] + spacing and b[0] < a[2] + spacing
                        and a[1] < b[3] + spacing and b[1] < a[3] + spacing):
                    yield left, right


def overuse(shapes):
    pairs = list(conflict_pairs(shapes))
    counts = defaultdict(int)
    for left, right in pairs:
        counts[left.key] += 1
        counts[right.key] += 1
    return dict(counts), pairs


def history_update(history, counts):
    """Monotone integer history, independent of dictionary/set ordering."""
    out = dict(history)
    for key, count in sorted(counts.items()):
        out[key] = out.get(key, 0) + count
    return out


def inherited_history(box, layers, unit, history):
    """Transfer history to rerouted geometry which overlaps old resources.

    Detailed A* may split a long wire at different bends on every iteration.
    Keying history only by the complete rectangle would therefore erase the
    pressure at precisely the congested part which needs to persist.  The
    resource remains the exact physical rectangle and spacing rule; only its
    representation may be re-fragmented by a subsequent route.
    """
    shape = shapes_for(box, layers, unit)
    total = 0
    for key, count in history.items():
        if key[:2] != shape.key[:2]:
            continue
        a, b = shape.key[2], key[2]
        spacing = shape.spacing
        if (a[0] < b[2] + spacing and b[0] < a[2] + spacing
                and a[1] < b[3] + spacing and b[1] < a[3] + spacing):
            total += count
    return total


def present_cost(box, layers, unit, history, present):
    shape = shapes_for(box, layers, unit)
    return (1 + history.get(shape.key, 0)) * (1 + present.get(shape.key, 0))


def _refresh_present(occupancy, layers, unit):
    """Price every already-routed net against every *other* routed net.

    A* must see the current iteration's present cost, not the zero-initialized
    field from the preceding iteration.  Recomputing from the same conflict
    predicate as the overuse ledger also avoids stale incremental counters when
    a whole net is ripped up and replaced.
    """
    values = [shape for shapes in occupancy.values() for shape in shapes]
    present, _ = overuse(shapes_for(shape, layers, unit) for shape in values)
    for shape in values:
        key = resource_key(shape.layer, shape.layer_name, shape.box)
        object.__setattr__(shape, "present", present.get(key, 0))


@dataclass(slots=True)
class Result:
    document: object
    nets: list
    layers: tuple
    total_length: int
    total_vias: int
    history: list



class ResourceCosts:
    """Indexed PathFinder cost for exact candidate wire/via rectangles."""
    def __init__(self, resources, layers, unit, history):
        from .grid import _ObstacleIndex
        self.layers = layers
        self.unit = unit
        self.history = history
        self.resources = tuple(resources)
        self.indices = {
            layer: _ObstacleIndex([r for r in resources if r.layer == layer])
            for layer in {r.layer for r in resources}
        }
        self.cache = {}

    def get(self, key, default=0):
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        layer, raw = key
        model = next(x for x in self.layers if x.index == layer)
        spacing = max(0, round(model.spacing * self.unit))
        index = self.indices.get(layer)
        candidates = () if index is None else index.candidates_2d(
            raw[0] - spacing, raw[2] + spacing,
            raw[1] - spacing, raw[3] + spacing)
        pitch = round(model.pitch * self.unit)
        value = 0
        for other in candidates:
            box = other.box
            if not (raw[0] < box[2] + spacing and box[0] < raw[2] + spacing
                    and raw[1] < box[3] + spacing and box[1] < raw[3] + spacing):
                continue
            value += pitch * (1 + other.history) * (1 + other.present)
        self.cache[key] = value
        return value

def negotiate(doc, pdk, seed, layers, via_defs, unit, die, *, max_iterations=30,
              reporter=None):
    """Route every net each iteration using monotone PathFinder pressure.

    LEF pins/OBS are always hard.  All previous-iteration nets are ripped up
    before an iteration.  Nets already routed in the current iteration are soft
    and carry exact history/present weights.  A final independent hard replay
    is deliberately outside this loop and cannot inherit soft costs.
    """
    from . import (_macro_geometry, _top_pin_geometry, RoutedNet, Via, RouteBox,
                   Point, RouteError, _connectivity, _path_geometry, _merge_path,
                   layer_by_index)
    from .geometry import macro_geometry, pin_access
    from .grid import route_two
    if max_iterations < 1 or max_iterations > 1000:
        raise RouteError("negotiated iterations must be between 1 and 1000")
    macros = _macro_geometry(pdk)
    placed = macro_geometry(doc, macros, {x.name: x.index for x in layers})
    accesses = {key: pin_access(rects, layers, unit, Point)
                for key, rects in placed.pins.items()}
    pin_points = {key: [a.point for a in value]
                  for key, value in accesses.items() if value}
    blockers = [RouteBox(*raw, layer)
                for layer, values in placed.blockers.items() for raw in values]
    access = []
    for key, rects in placed.pins.items():
        blockers.extend(RouteBox(*raw, layer) for layer, raw in rects)
        for item in accesses.get(key, ()):
            access.append((item.point.layer, item.box))
    for pin in doc.pins:
        point, raw = _top_pin_geometry(pin, layers, unit)
        pin_points[("PIN", pin.name)] = [point]
        access.append((point.layer, raw))
        blockers.append(RouteBox(*raw, point.layer))
    routing_cache = {"blockers": tuple(blockers), "indices": None, "clear": {}}
    order = sorted(doc.nets, key=lambda n: (
        -max(q.y for c in n.connections for q in pin_points[c]),
        min(q.y for c in n.connections for q in pin_points[c]), n.name))
    history = {}
    report = []
    for iteration in range(max_iterations):
        # ``occupancy`` contains only current-iteration candidates: assigning a
        # replacement below is the whole-net rip-up for every net in ``order``.
        occupancy = {}
        candidates = []
        for net in order:
            other = [b for name, values in occupancy.items() if name != net.name
                     for b in values]
            costs = ResourceCosts(other, layers, unit, history)
            connections = list(net.connections)
            points = []
            for endpoint in connections[1:]:
                start = next((p for c in connections if c != endpoint
                              for p in pin_points[c] if p in points),
                             pin_points[connections[0]][0])
                target = min(pin_points[endpoint],
                             key=lambda p: (abs(p.x-start.x)+abs(p.y-start.y),
                                            p.layer, p.x, p.y))
                path = route_two(start, target, layers, via_defs, unit, die,
                                 blockers, access, net=net.name, negotiated=True,
                                 soft_costs=costs, _cache=routing_cache)
                points = _merge_path(points, path)
            candidate = RoutedNet(net.name, tuple(net.connections), tuple(points),
                                  tuple(Via(via_defs[tuple(sorted((a.layer, b.layer)))].name,
                                            layer_by_index(layers, min(a.layer, b.layer)).name,
                                            layer_by_index(layers, max(a.layer, b.layer)).name,
                                            via_defs[tuple(sorted((a.layer, b.layer)))].cut,
                                            a.x, a.y)
                                        for a, b in zip(points, points[1:])
                                        if a.layer != b.layer))
            shapes = _path_geometry(candidate, layers, via_defs, unit, die)
            weighted = []
            for shape in shapes:
                key = resource_key(shape.layer, shape.layer_name, shape.box)
                weighted.append(RouteBox(*shape.box, net.name, shape.layer,
                                         shape.layer_name, history.get(key, 0), 0, True))
            occupancy[net.name] = weighted
            candidates.append(candidate)
            _refresh_present(occupancy, layers, unit)
        all_shapes = [s for values in occupancy.values() for s in values]
        physical = [shapes_for(s, layers, unit) for s in all_shapes]
        counts, pairs = overuse(physical)
        entry = {"iteration": iteration + 1,
                 "overuse": sum(counts.values()),
                 "conflict_pairs": len(pairs),
                 "history_resources": len(history)}
        report.append(entry)
        if reporter is not None:
            reporter(dict(entry))
        if not pairs:
            # Validate each candidate against all hard geometry and every
            # other candidate.  This is the same predicate as sequential A*.
            validate_candidates(candidates, layers, via_defs, unit, die,
                                blockers, access, pin_points)
            total_length = sum(abs(a.x-b.x)+abs(a.y-b.y)
                               for net in candidates for a,b in zip(net.points,net.points[1:]))
            return Result(doc, candidates, layers, total_length,
                          sum(len(net.vias) for net in candidates), report)
        history = history_update(history, counts)
    raise RouteError("negotiated congestion did not converge; iterations="
                     + repr(report))


def validate_candidates(candidates, layers, via_defs, unit, die, blockers,
                        access, pin_points):
    """Replay every exact candidate edge with every other net hard."""
    from . import _path_geometry, RouteError, _connectivity
    from .grid import route_two
    all_geometry = {net.name: _path_geometry(net, layers, via_defs, unit, die)
                    for net in candidates}
    for net in candidates:
        other = [shape for name, shapes in all_geometry.items()
                 if name != net.name for shape in shapes]
        for a, b in zip(net.points, net.points[1:]):
            if a == b:
                continue
            try:
                route_two(a, b, layers, via_defs, unit, die,
                          blockers + other, access, net=net.name)
            except ValueError as exc:
                raise RouteError(
                    f"negotiated final hard replay failed on {net.name}: {a} -> {b}: {exc}"
                ) from exc
    _connectivity(candidates, pin_points)
