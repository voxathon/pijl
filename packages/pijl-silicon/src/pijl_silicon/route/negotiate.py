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



def _track_axes(layers, unit, die):
    """Canonical cross-layer track coordinates shared by every two-pin A*."""
    from .grid import values
    xs, ys = set(), set()
    for layer in layers:
        step = round(layer.pitch * unit)
        base = round(layer.offset * unit)
        target = xs if layer.direction == "VERTICAL" else ys
        target.update(values(die[0], die[2], step, base) if target is xs
                      else values(die[1], die[3], step, base))
    return tuple(sorted(xs)), tuple(sorted(ys))


def _split_axis(lo, hi, coordinates):
    cuts = sorted({lo, hi, *(x for x in coordinates if lo < x < hi)})
    return tuple(zip(cuts, cuts[1:]))


def path_resources(points, axes):
    """One canonical edge/via resource set, independent of A* segmentation."""
    xs, ys = axes
    out = set()
    for a, b in zip(points, points[1:]):
        al, ax, ay = a.layer, a.x, a.y
        bl, bx, by = b.layer, b.x, b.y
        if al != bl:
            out.add(("via", min(al, bl), ax, ay))
        elif ax != bx:
            for x0, x1 in _split_axis(min(ax, bx), max(ax, bx), xs):
                out.add(("wire", al, x0, ay, x1, ay))
        elif ay != by:
            for y0, y1 in _split_axis(min(ay, by), max(ay, by), ys):
                out.add(("wire", al, ax, y0, ax, y1))
    return out


class TrackCosts:
    """PathFinder present/history cost on canonical track resources.

    ``occupancy`` maps resource -> set of net names.  A set is essential: a
    branching net or a segment split into many rectangles is still one user.
    The unchanged exact rectangle ledger decides convergence separately.
    """
    def __init__(self, occupancy, history, axes, layers, unit):
        self.occupancy = occupancy
        self.history = history
        self.axes = axes
        self.layers = layers
        self.unit = unit
        self.net = None

    def _cost(self, resources):
        value = 0
        for resource in resources:
            users = self.occupancy.get(resource, ())
            present = sum(name != self.net for name in users)
            if present:
                layer = next(x for x in self.layers if x.index == resource[1])
                base = max(1, round(layer.pitch * self.unit))
                value += base * (1 + self.history.get(resource, 0)) * present
        return value

    def path_cost(self, a, b):
        from . import Point
        # Unit-scaled integer costs preserve deterministic A* comparisons.
        pitch = 1
        return pitch * self._cost(path_resources((Point(*a), Point(*b)), self.axes))

    def via_cost(self, a, b):
        from . import Point
        return self._cost(path_resources((Point(*a), Point(*b)), self.axes))


def _candidate(net, points, via_defs, layers):
    from . import RoutedNet, Via, layer_by_index
    return RoutedNet(net.name, tuple(net.connections), tuple(points),
        tuple(Via(via_defs[tuple(sorted((a.layer, b.layer)))].name,
                  layer_by_index(layers, min(a.layer, b.layer)).name,
                  layer_by_index(layers, max(a.layer, b.layer)).name,
                  via_defs[tuple(sorted((a.layer, b.layer)))].cut, a.x, a.y)
              for a, b in zip(points, points[1:]) if a.layer != b.layer))


def negotiate(doc, pdk, seed, layers, via_defs, unit, die, *, max_iterations=30,
              reporter=None):
    """All-net rip-up/reroute with PathFinder track-resource negotiation."""
    from . import (_macro_geometry, _top_pin_geometry, RouteBox, Point,
                   RouteError, _connectivity, _path_geometry, _merge_path)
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
    axes = _track_axes(layers, unit, die)
    history = {}
    report = []
    candidates = {}
    previous_resources = {}
    for iteration in range(max_iterations):
        for net in order:
            # Remove the whole old net before rebuilding it.  Every other net
            # remains present, including nets later in this iteration.
            resources = dict(previous_resources)
            resources.pop(net.name, None)
            occupancy = defaultdict(set)
            for name, values in resources.items():
                for resource in values:
                    occupancy[resource].add(name)
            costs = TrackCosts(occupancy, history, axes, layers, unit)
            costs.net = net.name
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
            candidates[net.name] = _candidate(net, points, via_defs, layers)
            previous_resources[net.name] = path_resources(points, axes)
        ordered_candidates = [candidates[net.name] for net in order]
        all_shapes = [s for net in ordered_candidates
                      for s in _path_geometry(net, layers, via_defs, unit, die)]
        physical = [shapes_for(s, layers, unit) for s in all_shapes]
        counts, pairs = overuse(physical)
        resource_overuse = sum(max(0, len(users) - 1)
                               for users in (set(names) for names in occupancy.values()))
        # Recount all resources from all candidates (not just the last net's
        # all-other view) for a deterministic graph ledger and history update.
        graph_occupancy = defaultdict(set)
        for values in previous_resources.values():
            for resource in values:
                graph_occupancy[resource].add("net")
        graph_occupancy = defaultdict(set)
        for name, values in previous_resources.items():
            for resource in values:
                graph_occupancy[resource].add(name)
        resource_overuse = sum(max(0, len(users) - 1)
                               for users in graph_occupancy.values())
        entry = {"iteration": iteration + 1,
                 "overuse": sum(counts.values()),
                 "conflict_pairs": len(pairs),
                 "resource_overuse": resource_overuse,
                 "history_resources": len(history)}
        report.append(entry)
        if reporter is not None:
            reporter(dict(entry))
        if not pairs:
            validate_candidates(ordered_candidates, layers, via_defs, unit, die,
                                blockers, access, pin_points)
            total_length = sum(abs(a.x-b.x)+abs(a.y-b.y)
                               for net in ordered_candidates
                               for a,b in zip(net.points,net.points[1:]))
            return Result(doc, ordered_candidates, layers, total_length,
                          sum(len(net.vias) for net in ordered_candidates), report)
        # h(n) is monotone and proportional to excess demand, as PathFinder
        # requires.  Exact rectangles are deliberately not resource keys.
        for resource, users in sorted(graph_occupancy.items(), key=repr):
            excess = max(0, len(users) - 1)
            if excess:
                history[resource] = history.get(resource, 0) + excess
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
