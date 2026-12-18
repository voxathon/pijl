"""Deterministic preferred-direction A* with geometric blockers.

Blockers may carry a ``net`` attribute; routing ignores its own geometry but
not other nets.  Terminal access is an explicit whitelist, not a blanket
exception for every shape on a pin's layer.
"""
from __future__ import annotations
import heapq
import bisect
from math import ceil, floor


def values(lo, hi, step, base):
    return [base + k * step for k in range(ceil((lo - base) / step),
                                          floor((hi - base) / step) + 1)]


def box(value):
    return value.box if hasattr(value, "box") else tuple(value)


def owner(value):
    return getattr(value, "net", None)


def overlap(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def _point(value):
    return (value.layer, value.x, value.y) if hasattr(value, "layer") else value


def route_two(start, end, layers, vias, unit, die, blockers, access=(), *, net=None,
              soft_costs=None, negotiated=False):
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
    # Detailed-route vertices are intersections of the real preferred tracks.
    # Horizontal routing may change X at any vertical-layer track, and vertical
    # routing may change Y at any horizontal-layer track.  Keeping only die
    # edges on the non-preferred axis makes ordinary two-bend detours
    # impossible.  Terminal coordinates are additionally retained as access
    # alignments; via_clear below still rejects off-grid via coordinates.
    grid_x = {start[1], end[1]}
    grid_y = {start[2], end[2]}
    for layer in layers:
        step = round(layer.pitch * unit)
        base = round(layer.offset * unit)
        if step <= 0:
            raise ValueError("nonpositive routing pitch")
        if layer.direction == "VERTICAL":
            grid_x.update(values(lo_x, hi_x, step, base))
        elif layer.direction == "HORIZONTAL":
            grid_y.update(values(lo_y, hi_y, step, base))
        else:
            raise ValueError(f"unsupported routing direction {layer.direction}")
    coords = {}
    for layer in layers:
        xs = sorted(grid_x)
        ys = sorted(grid_y)
        coords[layer.index] = (xs, ys, {x: i for i, x in enumerate(xs)},
                               {y: i for i, y in enumerate(ys)})
    if not hasattr(blockers, "get"):
        grouped = {}
        for obstacle in blockers:
            layer = getattr(obstacle, "layer", None)
            if layer is not None:
                grouped.setdefault(layer, []).append(obstacle)
        blockers = grouped
    access = {(l, tuple(b)) for l, b in access}
    by_name = {x.name.lower(): x.index for x in layers}

    def via_geometry(a):
        model = vias.get(tuple(sorted((a[0], a[0] + 1))))
        if model is None:
            return ()
        shapes = []
        for name, rect in model.rectangles:
            layer = by_name.get(name.lower())
            if layer is None:
                continue  # cut layers have no wire-spacing geometry
            x0, y0, x1, y1 = rect
            shapes.append((layer, (a[1] + round(x0 * unit), a[2] + round(y0 * unit),
                                   a[1] + round(x1 * unit), a[2] + round(y1 * unit))))
        return tuple(shapes)

    def wire_box(a, b):
        half = max(1, round(layers[a[0]].width * unit)) / 2
        # A terminal centred on DIEAREA has only its in-die half available.
        # Clip the wire, never a via pad: the latter must move to a legal
        # track so its enclosure remains complete and connected to this wire.
        # Interior segments retain their exact historical rectangles.
        x0, y0 = min(a[1], b[1]) - half, min(a[2], b[2]) - half
        x1, y1 = max(a[1], b[1]) + half, max(a[2], b[2]) + half
        for terminal in (a, b):
            if terminal[0] != a[0]:
                continue
            if terminal[1] == lo_x: x0 = max(x0, lo_x)
            if terminal[1] == hi_x: x1 = min(x1, hi_x)
            if terminal[2] == lo_y: y0 = max(y0, lo_y)
            if terminal[2] == hi_y: y1 = min(y1, hi_y)
        return (x0, y0, x1, y1)

    def clear_on_layer(layer, geometry, a, b=None, via=False, prior_vias=()):
        # Only the part of a wire/via actually inside its terminal is exempt.
        # Exempting the whole candidate whenever one endpoint is on a pin lets
        # a long access wire cross unrelated OBS/pins without a spacing check.
        own = [raw for l, raw in prior_vias if l == layer]
        # Only actual terminal rectangles containing an endpoint are exempt.
        # Never stretch that exemption to the remote endpoint: doing so would
        # hide foreign pins/OBS crossed by the middle of a long access wire.
        for terminal in ((a,) if b is None else (a, b)):
            if terminal[0] != layer:
                continue
            for l, raw in access:
                if l != layer:
                    continue
                if not (raw[0] <= terminal[1] <= raw[2]
                        and raw[1] <= terminal[2] <= raw[3]):
                    continue
                if overlap(geometry, raw):
                    own.append(raw)
        # A small deterministic intersection partition avoids subtracting the
        # entire terminal (which could exempt geometry elsewhere on a large
        # power shape).  Each part keeps its actual bounds for spacing tests.
        xcuts = {geometry[0], geometry[2]}
        ycuts = {geometry[1], geometry[3]}
        for raw in own:
            xcuts.update(x for x in (raw[0], raw[2]) if geometry[0] < x < geometry[2])
            ycuts.update(y for y in (raw[1], raw[3]) if geometry[1] < y < geometry[3])
        xs, ys = sorted(xcuts), sorted(ycuts)
        parts = []
        for x0, x1 in zip(xs, xs[1:]):
            for y0, y1 in zip(ys, ys[1:]):
                mx, my = (x0 + x1) / 2, (y0 + y1) / 2
                if not any(r[0] < mx < r[2] and r[1] < my < r[3] for r in own):
                    parts.append((x0, y0, x1, y1))
        # Degenerate wires have zero width in one axis.  Their centre line
        # still needs checking; the interval partition above intentionally
        # handles positive-width candidates separately.
        if not parts and not own:
            parts = [geometry]
        candidates = list(blockers.get(layer, ()))
        candidates.extend(raw for l, raw in prior_vias if l == layer)
        if isinstance(candidates, dict):
            candidates = candidates.values()
        clearance = max(0, round(layers[layer].spacing * unit))
        penalty = 0
        for part in parts:
            for obstacle in candidates:
                # Ignore only geometry owned by this net, after the own
                # terminal intersection partition.  Pre-filtering candidates
                # changes the partition and can split an otherwise valid
                # access wire into spurious spacing fragments.  Foreign
                # geometry is never filtered or exempted.
                if owner(obstacle) is not None and owner(obstacle) == net:
                    continue
                raw = box(obstacle)
                if any(raw == own_box for own_box in own):
                    # A via pad overlapping its incident wire is connected;
                    # its already-subtracted intersection needs no recheck.
                    if overlap(raw, geometry):
                        continue
                other = (raw[0] - clearance, raw[1] - clearance,
                         raw[2] + clearance, raw[3] + clearance)
                if overlap(part, other):
                    # Only explicitly marked routed-net geometry may be priced
                    # during negotiated search.  Pins and OBS remain hard.
                    if getattr(obstacle, "soft", False):
                        if negotiated:
                            # PathFinder: (base + history) * (1 + present).
                            # Present is the current number of other-net uses;
                            # add history independently for each occupied shape.
                            penalty += (round(layers[layer].pitch * unit) *
                                        (1 + obstacle.history) *
                                        (1 + obstacle.present))
                            continue
                        if soft_costs is not None:
                            penalty += soft_costs.get((layer, raw), 0)
                            continue
                    return None
        return penalty

    def edge_clear(a, b):
        geometry = wire_box(a, b)
        return clear_on_layer(a[0], geometry, a, b)

    def via_clear(a, b, prior_vias=()):
        penalty = 0
        model = vias.get(tuple(sorted((a[0], b[0]))))
        if model is None:
            return None
        for layer in (layers[a[0]], layers[b[0]]):
            step = round(layer.pitch * unit)
            base = round(layer.offset * unit)
            coordinate = a[1] if layer.direction == "VERTICAL" else a[2]
            if (coordinate - base) % step:
                return None
        for name, rect in model.rectangles:
            if name.lower() not in by_name:
                continue  # cut layers are validated against cuts separately
            layer = by_name[name.lower()]
            x0, y0, x1, y1 = rect
            geometry = (a[1] + round(x0 * unit), a[2] + round(y0 * unit),
                        a[1] + round(x1 * unit), a[2] + round(y1 * unit))
            if not (lo_x <= geometry[0] < geometry[2] <= hi_x
                    and lo_y <= geometry[1] < geometry[3] <= hi_y):
                return None
            shape_penalty = clear_on_layer(layer, geometry, a, b, via=True, prior_vias=prior_vias)
            if shape_penalty is None:
                return None
            penalty += shape_penalty
        return penalty

    serial = 0
    cost = {start: 0}
    parent = {start: None}
    path_vias = {start: ()}
    queue = [(0, 0, 0, start)]
    seen = set()
    while queue:
        _, _, _, p = heapq.heappop(queue)
        if p in seen:
            continue
        seen.add(p)
        if p == end:
            out = []
            while p is not None:
                out.append(p)
                p = parent[p]
            result = out[::-1]
            # A terminal on a higher layer may have been reached through a
            # lower-layer access, which is not an A* parent vertex.  If the
            # first higher-layer segment is followed immediately by a via,
            # its via pad and the terminal's implicit access can form a
            # concave same-metal notch.  Exchange only these two Manhattan
            # legs; the other bend is terminal-aligned and has identical
            # length/vias.  Keep A*'s actual foreign-obstacle and via checks:
            # this is geometry repair, not a permission to cross blockers.
            # A* may retain a redundant one-track vertex before a via.  It
            # hides the terminal/bend/via pattern from the repair below, so
            # first remove only strictly collinear same-layer points.  This
            # changes no centreline, via, terminal, or obstacle decision.
            compact = []
            for point in result:
                compact.append(point)
                while len(compact) >= 3:
                    a, b, c = compact[-3:]
                    if (a[0] == b[0] == c[0]
                            and ((a[1] == b[1] == c[1])
                                 or (a[2] == b[2] == c[2]))):
                        compact.pop(-2)
                    else:
                        break
            result = compact
            for i, q in enumerate(result):
                if i + 3 >= len(result):
                    continue
                bend, via = result[i + 1], result[i + 2]
                if ((i != 0 and q != start)
                        or bend[0] != q[0]
                        or result[i + 3][0] == q[0]):
                    continue
                if q[2] != bend[2] and q[1] == bend[1]:
                    alternative = (q[0], via[1], q[2])
                elif q[1] != bend[1] and q[2] == bend[2]:
                    alternative = (q[0], q[1], via[2])
                else:
                    continue
                first = (q, alternative)
                second = (alternative, via)
                if (alternative != q and alternative != via
                        and edge_clear(*first) is not None and edge_clear(*second) is not None
                        and via_clear(via, result[i + 3], path_vias[bend]) is not None
                        and all(edge_clear(a, b) is not None for a, b in zip(result[i + 3:], result[i + 4:]) if a[0] == b[0])):
                    result[i + 1] = alternative
                break
            return [Point(*v) for v in result]
        layer, x, y = p
        xs, ys, xi, yi = coords[layer]
        moves = []
        # Preferred-direction tracks: only the transverse axis moves in
        # one-track increments.  Special endpoint coordinates may be linked
        # along the preferred axis to reach a pin.
        def adjacent(values, value):
            i = bisect.bisect_left(values, value)
            return [values[j] for j in (i - 1, i + 1) if 0 <= j < len(values)]
        if layers[layer].direction == "HORIZONTAL":
            moves.extend((layer, x, q) for q in adjacent(ys, y))
            moves.extend((layer, q, y) for q in xs if q != x)
            # A pin may be aligned on the non-preferred axis but many tracks
            # away; retain a direct terminal approach candidate.
            moves.extend((layer, x, q) for q in (start[2], end[2]) if q != y)
        else:
            moves.extend((layer, q, y) for q in adjacent(xs, x))
            moves.extend((layer, x, q) for q in ys if q != y)
            moves.extend((layer, q, y) for q in (start[1], end[1]) if q != x)
        moves.extend(((layer - 1, x, y), (layer + 1, x, y)))
        for q in moves:
            if not 0 <= q[0] < len(layers):
                continue
            qxs, qys, _, _ = coords[q[0]]
            if q[1] not in qxs or q[2] not in qys:
                continue
            if q[0] == layer:
                edge_penalty = edge_clear(p, q)
                if edge_penalty is None:
                    continue
                extra = abs(q[1] - x) + abs(q[2] - y) + edge_penalty
            else:
                via_penalty = via_clear(p, q, path_vias[p])
                if via_penalty is None:
                    continue
                extra = round(2 * layers[layer].pitch * unit) + via_penalty
            new = cost[p] + extra
            if new < cost.get(q, 10**30):
                cost[q] = new
                parent[q] = p
                path_vias[q] = path_vias[p] + (via_geometry(p) if q[0] != layer else ())
                serial += 1
                heuristic = (abs(q[1] - end[1]) + abs(q[2] - end[2])
                             + abs(q[0] - end[0]) * round(2 * layers[layer].pitch * unit))
                heapq.heappush(queue, (new + heuristic, heuristic, serial, q))
    raise ValueError(f"no obstruction-free route from {start} to {end}")
