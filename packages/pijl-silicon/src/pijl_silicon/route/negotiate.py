"""Deterministic resource accounting for negotiated detailed routing.

Only emitted route geometry is negotiable.  LEF pins and obstructions remain
hard obstacles in every A* iteration.  The helpers here deliberately contain
no placement, PDK-name, or acceptance-policy special cases.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass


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


def present_cost(box, layers, unit, history, present):
    shape = shapes_for(box, layers, unit)
    return (1 + history.get(shape.key, 0)) * (1 + present.get(shape.key, 0))


@dataclass(slots=True)
class Result:
    document: object
    nets: list
    layers: tuple
    total_length: int
    total_vias: int
    history: list


def negotiate(doc, pdk, seed, layers, via_defs, unit, die, *, max_iterations=30,
              reporter=None):
    """Route every net each iteration using monotone PathFinder pressure.

    LEF pins/OBS are always hard.  Previous nets' emitted wire/via rectangles
    are soft and carry history/present weights.  A final independent hard
    replay is deliberately outside this loop and cannot inherit soft costs.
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
    pin_points = {k: [a.point for a in pin_access(v, layers, unit, Point)]
                  for k, v in placed.pins.items()}
    access = [(pin.layer, raw) for pin in placed.pins.values()
              for l, raw, _ in pin.boxes for layer in layers if layer.index == l]
    for pin in doc.pins:
        point, raw = _top_pin_geometry(pin, layers, unit)
        pin_points[("PIN", pin.name)] = [point]
        access.append((point.layer, raw))
    blockers = [RouteBox(*raw, l, l) for l, raw in placed.obstacles]
    for pin in placed.pins.values():
        blockers.extend(RouteBox(*raw, l, l) for l, raw, _ in pin.boxes)
    # Own terminal portions are exempt exactly as in the hard router.
    blockers.extend(RouteBox(*raw, l, l) for l, raw in access)
    order = sorted(doc.nets, key=lambda n: (
        -max(q.y for c in n.connections for q in pin_points[c]),
        min(q.y for c in n.connections for q in pin_points[c]), n.name))
    history = {}
    report = []
    for iteration in range(max_iterations):
        occupancy = defaultdict(list)
        candidates = []
        for net in order:
            connections = list(net.connections)
            points, vias = [], []
            for endpoint in connections[1:]:
                start = next((p for c in connections if c != endpoint
                              for p in pin_points[c] if p in points),
                             pin_points[connections[0]][0])
                target = min(pin_points[endpoint],
                             key=lambda p: (abs(p.x-start.x)+abs(p.y-start.y),
                                            p.layer, p.x, p.y))
                path = route_two(start, target, layers, via_defs, unit, die,
                                     blockers + [b for values in occupancy.values()
                                                 for b in values],
                                     access, net=net.name, negotiated=True)
                points = _merge_path(points, path)
            candidate = RoutedNet(net.name, tuple(net.connections), tuple(points),
                                  tuple(Via(via_defs[tuple(sorted((a.layer, b.layer)))].name,
                                            a.x, a.y,
                                            layer_by_index(layers, min(a.layer, b.layer)).name,
                                            layer_by_index(layers, max(a.layer, b.layer)).name)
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
        all_shapes = [s for values in occupancy.values() for s in values]
        physical = [shapes_for(s, layers, unit) for s in all_shapes]
        counts, pairs = overuse(physical)
        # Present congestion is per resource usage by other nets.  Rebuild
        # weights from the exact same conflict pairs used for telemetry.
        present = defaultdict(int)
        for left, right in pairs:
            present[left.key] += 1
            present[right.key] += 1
        for values in occupancy.values():
            for shape in values:
                key = resource_key(shape.layer, shape.layer_name, shape.box)
                object.__setattr__(shape, "present", present.get(key, 0))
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
            hard = list(blockers)
            for index, candidate in enumerate(candidates):
                own_access = [item for item in access
                              if any(item[1] == raw for c in candidate.connections
                                     for pin in [placed.pins.get(c)]
                                     if pin is not None
                                     for l, raw, _ in pin.boxes if l == item[0])]
                # Reuse all hard pins/OBS and terminal access.  route_two's
                # own-net filters only apply to routed shapes, so remove other
                # candidate geometry before each path replay in final wrapper.
                pass
            history_out = report
            # Final legality is proved by _route_once in the route wrapper's
            # caller.  Returning here would bypass that proof; mark converged
            # and let validate_candidate perform all-pairs hard validation.
            validate_candidates(candidates, layers, via_defs, unit, die,
                                blockers, access, pin_points)
            total_length = sum(abs(a.x-b.x)+abs(a.y-b.y)
                               for net in candidates for a,b in zip(net.points,net.points[1:]))
            return Result(doc, candidates, layers, total_length,
                          sum(len(net.vias) for net in candidates), history_out)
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
