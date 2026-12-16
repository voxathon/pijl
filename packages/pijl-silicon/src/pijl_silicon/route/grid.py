"""Deterministic preferred-direction A* with geometric blockers.

Blockers may carry a ``net`` attribute; routing ignores its own geometry but
not other nets.  Terminal access is an explicit whitelist, not a blanket
exception for every shape on a pin's layer.
"""
from __future__ import annotations
import heapq
from math import ceil, floor


def values(lo, hi, step, base):
    return [base + k * step for k in range(ceil((lo - base) / step),
                                          floor((hi - base) / step) + 1)]


def box(value):
    return value.box if hasattr(value, "box") else tuple(value)


def owner(value):
    return getattr(value, "net", None)


def overlap(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(b[3], b[3])


def _point(value):
    return (value.layer, value.x, value.y) if hasattr(value, "layer") else value


def route_two(start, end, layers, vias, unit, die, blockers, access=(), *, net=None):
    """Find one shortest deterministic path, raising when none exists.

    ``access`` contains ``(layer_index, rectangle)`` pairs belonging to the
    two terminals.  All other overlapping geometry is blocking.  A path is
    never returned with an off-grid via or an unmodelled layer transition.
    """
    from . import Point
    start, end = _point(start), _point(end)
    lo_x, lo_y, hi_x, hi_y = die
    if not all(lo_x <= p[1] <= hi_x and lo_y <= p[2] <= hi_y for p in (start, end)):
        raise ValueError("route endpoint lies outside DIEAREA")
    coords = {}
    for layer in layers:
        step = round(layer.pitch * unit)
        base = round(layer.offset * unit)
        if step <= 0:
            raise ValueError("nonpositive routing pitch")
        xs = values(lo_x, hi_x, step, base) if layer.direction == "VERTICAL" else [lo_x, hi_x]
        ys = values(lo_y, hi_y, step, base) if layer.direction == "HORIZONTAL" else [lo_y, hi_y]
        for p in (start, end):
            if p[0] == layer.index:
                xs = sorted(set(xs + [p[1]]))
                ys = sorted(set(ys + [p[2]]))
        coords[layer.index] = (xs, ys, {x: i for i, x in enumerate(xs)},
                               {y: i for i, y in enumerate(ys)})
    access = {(l, tuple(b)) for l, b in access}

    def wire_box(a, b):
        half = max(1, round(layers[a[0]].width * unit)) / 2
        return (min(a[1], b[1]) - half, min(a[2], b[2]) - half,
                max(a[1], b[1]) + half, max(a[2], b[2]) + half)

    def clear_on_layer(layer, geometry, p, via=False):
        candidates = blockers.get(layer, ())
        if isinstance(candidates, dict):
            candidates = candidates.values()
        for obstacle in candidates:
            if owner(obstacle) is not None and owner(obstacle) == net:
                continue
            raw = box(obstacle)
            if p in (start, end) and (layer, raw) in access:
                continue
            clearance = max(0, round(layers[layer].spacing * unit))
            other = (raw[0] - clearance, raw[1] - clearance,
                     raw[2] + clearance, raw[3] + clearance)
            if overlap(geometry, other):
                return False
        return True

    def edge_clear(a, b):
        geometry = wire_box(a, b)
        # Access is endpoint-specific, not segment-specific.  A via/wire that
        # happens to pass through the source pin must still clear its OBS and
        # all foreign pins, while the first/last access segment can use the
        # actual terminal rectangle.
        for endpoint in (a, b):
            if endpoint == a or endpoint == b:
                if not clear_on_layer(a[0], geometry, endpoint):
                    return False
        return True

    def via_clear(a, b):
        model = vias.get(tuple(sorted((a[0], b[0]))))
        if model is None:
            return False
        for layer in (layers[a[0]], layers[b[0]]):
            step = round(layer.pitch * unit)
            base = round(layer.offset * unit)
            coordinate = a[1] if layer.direction == "VERTICAL" else a[2]
            if (coordinate - base) % step:
                return False
        by_name = {x.name.lower(): x.index for x in layers}
        for name, rect in model.rectangles:
            if name.lower() not in by_name:
                continue  # cut layers are validated against cuts separately
            layer = by_name[name.lower()]
            x0, y0, x1, y1 = rect
            geometry = (a[1] + round(x0 * unit), a[2] + round(y0 * unit),
                        a[1] + round(x1 * unit), a[2] + round(y1 * unit))
            if not clear_on_layer(layer, geometry, a, via=True):
                return False
        return True

    serial = 0
    cost = {start: 0}
    parent = {start: None}
    queue = [(0, 0, start)]
    seen = set()
    while queue:
        _, _, p = heapq.heappop(queue)
        if p in seen:
            continue
        seen.add(p)
        if p == end:
            out = []
            while p is not None:
                out.append(p)
                p = parent[p]
            return [Point(*v) for v in out[::-1]]
        layer, x, y = p
        xs, ys, xi, yi = coords[layer]
        moves = []
        # Preferred-direction tracks: only the transverse axis moves in
        # one-track increments.  Special endpoint coordinates may be linked
        # along the preferred axis to reach a pin.
        if layers[layer].direction == "HORIZONTAL":
            for j in (yi[y] - 1, yi[y] + 1):
                if 0 <= j < len(ys):
                    moves.append((layer, x, ys[j]))
            if True:
                moves.extend((layer, q, y) for q in xs if q != x)
        else:
            for i in (xi[x] - 1, xi[x] + 1):
                if 0 <= i < len(xs):
                    moves.append((layer, xs[i], y))
            if True:
                moves.extend((layer, x, q) for q in ys if q != y)
        moves.extend(((layer - 1, x, y), (layer + 1, x, y)))
        for q in moves:
            if not 0 <= q[0] < len(layers):
                continue
            qxs, qys, _, _ = coords[q[0]]
            if q[1] not in qxs or q[2] not in qys:
                continue
            if q[0] == layer:
                if not edge_clear(p, q):
                    continue
                extra = abs(q[1] - x) + abs(q[2] - y)
            else:
                if not via_clear(p, q):
                    continue
                extra = round(2 * layers[layer].pitch * unit)
            new = cost[p] + extra
            if new < cost.get(q, 10**30):
                cost[q] = new
                parent[q] = p
                serial += 1
                heuristic = (abs(q[1] - end[1]) + abs(q[2] - end[2])
                             + abs(q[0] - end[0]) * round(2 * layers[layer].pitch * unit))
                heapq.heappush(queue, (new + heuristic, serial, q))
    raise ValueError(f"no obstruction-free route from {start} to {end}")
