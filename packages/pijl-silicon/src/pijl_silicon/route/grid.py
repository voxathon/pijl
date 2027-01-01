"""Deterministic preferred-direction A* with geometric blockers.

Blockers may carry a ``net`` attribute; routing ignores its own geometry but
not other nets.  Terminal access is an explicit whitelist, not a blanket
exception for every shape on a pin's layer.
"""
from __future__ import annotations
import heapq
import os
import bisect
from math import ceil, floor
import numpy as np


class _ObstacleIndex:
    """Exact static 2D bucket index for rectangular blockers.

    A* asks the same blockers about many short candidate edges.  Rectangles
    are bucketed on a coarse uniform grid so a query visits only obstacles
    near the candidate instead of scanning every pin, obstruction and routed
    wire.  Bucketing is purely an acceleration: every returned obstacle is
    still subjected to the identical spacing/soft-cost predicates, and the
    result ordering matches the previous stable X ordering so determinism is
    preserved.
    """

    def __init__(self, obstacles):
        obstacles = list(obstacles)
        n = len(obstacles)
        raw = (np.asarray([tuple(box(o))[:4] for o in obstacles], dtype=np.int64).reshape(-1, 4)
               if n else np.zeros((0, 4), dtype=np.int64))
        # Stable (x0, original position) order, as the sorted() it replaces.
        order = np.lexsort((np.arange(n), raw[:, 0])) if n else np.zeros(0, dtype=np.int64)
        self._items = [(int(i), obstacles[i]) for i in order]
        boxes = raw[order]
        self._arrays = tuple(boxes[:, i].copy() for i in range(4))
        self._tree = None
        self._owner_names = None
        if n:
            widths = np.sort(boxes[:, 2] - boxes[:, 0])
            heights = np.sort(boxes[:, 3] - boxes[:, 1])
            self._cell = max(1, int(max(widths[n // 2], heights[n // 2])))
        else:
            self._cell = 1
        self._loose = None

    def _positions(self, lo, hi, ylo, yhi):
        """Positions of boxes strictly overlapping the window (sorted)."""
        x0, y0, x1, y1 = self._arrays
        if len(x0) > 4096:
            return self._loose_query(lo, hi, ylo, yhi)
        return np.flatnonzero((x0 < hi) & (x1 > lo) & (y0 < yhi) & (y1 > ylo))

    def _owners_not(self, net):
        """Boolean mask of boxes whose owner is not ``net`` (None counts)."""
        if self._owner_names is None:
            self._owner_names = np.array([str(owner(o)) if owner(o) is not None else ""
                                          for _, o in self._items], dtype=object)
        if net is None:
            return np.ones(len(self._owner_names), dtype=bool)
        return self._owner_names != str(net)

    def _build_loose(self):
        """Loose grid: each box stored once, in the cell of its lower-left
        corner on the finest level (1x..1024x the median size, in 4x steps)
        whose cell is at least the box's size."""
        x0, y0, x1, y1 = self._arrays
        size = np.maximum(x1 - x0, y1 - y0)
        levels = []
        assigned = np.zeros(len(x0), dtype=bool)
        for factor in (1, 4, 16, 64, 256, 1024):
            cell = self._cell * factor
            members = np.flatnonzero(~assigned & (size <= cell))
            assigned[members] = True
            keys = (x0[members] // cell) * (1 << 31) + (y0[members] // cell)
            order = np.argsort(keys, kind="stable")
            levels.append((cell, keys[order], members[order]))
        self._loose = (levels, np.flatnonzero(~assigned))

    def _loose_query(self, lo, hi, ylo, yhi):
        if self._loose is None:
            self._build_loose()
        levels, huge = self._loose
        x0, y0, x1, y1 = self._arrays
        parts = [huge]
        for cell, keys, members in levels:
            if not len(members):
                continue
            # A box starts at most one cell left of / below the window.
            gx0, gx1 = (lo - cell) // cell, hi // cell
            gy0, gy1 = (ylo - cell) // cell, yhi // cell
            ncells = (gx1 - gx0 + 1) * (gy1 - gy0 + 1)
            if ncells > 4096:
                parts.append(members)
                continue
            gx = np.arange(gx0, gx1 + 1, dtype=np.int64)
            gy = np.arange(gy0, gy1 + 1, dtype=np.int64)
            wanted = (gx[:, None] * (1 << 31) + gy[None, :]).ravel()
            left = np.searchsorted(keys, wanted, side="left")
            right = np.searchsorted(keys, wanted, side="right")
            hit = right > left
            if hit.any():
                parts.extend(members[a:b] for a, b in zip(left[hit], right[hit]))
        pos = np.concatenate(parts) if len(parts) > 1 else parts[0]
        if not len(pos):
            return pos
        keep = pos[(x0[pos] < hi) & (x1[pos] > lo) & (y0[pos] < yhi) & (y1[pos] > ylo)]
        keep.sort()
        return keep

    def candidates(self, lo, hi):
        """Return every obstacle with ``x0 < hi`` and ``x1 > lo``."""
        if not self._items:
            return ()
        if self._tree is None:
            self._starts = [int(v) for v in self._arrays[0]]
            self._size = 1
            while self._size < len(self._items):
                self._size *= 2
            self._max_end = [-(10 ** 30)] * (2 * self._size)
            for i, end in enumerate(self._arrays[2]):
                self._max_end[self._size + i] = int(end)
            for i in range(self._size - 1, 0, -1):
                self._max_end[i] = max(self._max_end[2 * i], self._max_end[2 * i + 1])
            self._tree = True
        limit = bisect.bisect_left(self._starts, hi)
        if limit == 0:
            return ()
        out = []
        stack = [(1, 0, self._size)]
        while stack:
            node, left, right = stack.pop()
            if left >= limit or self._max_end[node] <= lo:
                continue
            if right - left == 1:
                out.append(self._items[left][1])
                continue
            middle = (left + right) // 2
            stack.append((2 * node + 1, middle, right))
            stack.append((2 * node, left, middle))
        return out

    def candidates_2d(self, lo, hi, ylo, yhi):
        """Return every strict X/Y-overlapping obstacle in stable X order.

        The previous bucket/segment-tree hybrid still scanned long X prefixes
        for supply searches.  Four contiguous integer comparisons implement
        precisely the same relevance window without changing which objects
        are returned or their order.
        """
        if not self._items:
            return ()
        x0, y0, x1, y1 = self._arrays
        if len(x0) > 4096:
            items = self._items
            return [items[int(i)][1] for i in self._loose_query(lo, hi, ylo, yhi)]
        relevant = ((x0 < hi) & (x1 > lo) & (y0 < yhi) & (y1 > ylo))
        return [self._items[int(i)][1] for i in np.flatnonzero(relevant)]



class _LazyIndices(dict):
    """``{layer: _ObstacleIndex}`` for ``layers``, each built on first lookup."""

    def __init__(self, make, layers):
        super().__init__()
        self._make = make
        self._layers = set(layers)

    def __missing__(self, layer):
        if layer not in self._layers:
            raise KeyError(layer)
        index = self[layer] = self._make(layer)
        return index


def _mark(along, across, a0, a1, c0, c1):
    """Blocked flags for one-track edges: ``out[t, i]`` is True when some
    rectangle (open intervals ``(a0, a1)`` along, ``(c0, c1)`` across) meets
    the edge from ``along[i]`` to ``along[i + 1]`` on track ``across[t]``."""
    n_along, n_across = len(along), len(across)
    if n_along < 2 or not n_across or not len(a0):
        return np.zeros((n_across, max(0, n_along - 1)), dtype=bool)
    # edge i blocked iff along[i] < a1 and along[i + 1] > a0
    i_hi = np.searchsorted(along, a1, side="left") - 1          # along[i] < a1
    i_lo = np.searchsorted(along, a0, side="right") - 1         # along[i+1] > a0
    i_lo = np.maximum(i_lo, 0)
    i_hi = np.minimum(i_hi, n_along - 2)
    t_lo = np.searchsorted(across, c0, side="right")            # across[t] > c0
    t_hi = np.searchsorted(across, c1, side="left") - 1         # across[t] < c1
    keep = (i_hi >= i_lo) & (t_hi >= t_lo)
    i_lo, i_hi, t_lo, t_hi = i_lo[keep], i_hi[keep], t_lo[keep], t_hi[keep]
    diff = np.zeros((n_across + 1, n_along), dtype=np.int32)
    np.add.at(diff, (t_lo, i_lo), 1)
    np.add.at(diff, (t_lo, i_hi + 1), -1)
    np.add.at(diff, (t_hi + 1, i_lo), -1)
    np.add.at(diff, (t_hi + 1, i_hi + 1), 1)
    return (np.cumsum(np.cumsum(diff, axis=0), axis=1) > 0)[:n_across, :n_along - 1]


def _mark_points(xs, ys, x0, x1, y0, y1):
    """``out[j, i]`` is True when some rectangle (open intervals ``(x0, x1)``
    and ``(y0, y1)``) contains the point ``(xs[i], ys[j])``."""
    nx, ny = len(xs), len(ys)
    if not nx or not ny or not len(x0):
        return np.zeros((ny, nx), dtype=bool)
    i_lo = np.searchsorted(xs, x0, side="right")          # xs[i] > x0
    i_hi = np.searchsorted(xs, x1, side="left") - 1       # xs[i] < x1
    j_lo = np.searchsorted(ys, y0, side="right")
    j_hi = np.searchsorted(ys, y1, side="left") - 1
    keep = (i_hi >= i_lo) & (j_hi >= j_lo)
    i_lo, i_hi, j_lo, j_hi = i_lo[keep], i_hi[keep], j_lo[keep], j_hi[keep]
    diff = np.zeros((ny + 1, nx + 1), dtype=np.int32)
    np.add.at(diff, (j_lo, i_lo), 1)
    np.add.at(diff, (j_lo, i_hi + 1), -1)
    np.add.at(diff, (j_hi + 1, i_lo), -1)
    np.add.at(diff, (j_hi + 1, i_hi + 1), 1)
    return (np.cumsum(np.cumsum(diff, axis=0), axis=1) > 0)[:ny, :nx]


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


# Extra search cost of an alternative via master, in pitches.
_VARIANT_COST = float(os.environ.get("PIJL_VIA_VARIANT_COST", "2"))
# PIJL_VIA_ALIGNED=1: negotiated searches put first, as the default, the via
# master whose pads reach least across their layers' tracks (see
# route._aligned_vias); the hard pass keeps the PDK's smallest master.
VIA_ALIGNED = os.environ.get("PIJL_VIA_ALIGNED") == "1"
_ALIGNED = {}


def _aligned_for(vias, layers):
    key = (id(vias), tuple(layers))
    found = _ALIGNED.get(key)
    if found is None or found[0] is not vias:
        from . import _aligned_vias
        found = _ALIGNED[key] = (vias, _aligned_vias(vias, layers))
    return found[1]


class PickedPath(list):
    """A routed path plus the via master chosen at each of its vias.

    ``via_picks`` maps ``(lower layer, x, y)`` to the master.  It is a plain
    list otherwise, so callers that only read the points are unchanged.
    """

    def __init__(self, points=(), via_picks=None):
        super().__init__(points)
        self.via_picks = dict(via_picks or {})


# Wires along a DIEAREA edge: "ban" refuses them, "price" adds these pitches
# (NEGOTIATED_... in negotiated searches, where a conflict starts at about one
# pitch).  route() sets the mode per pass; see route_access.
EDGE_RUNS = __import__("contextvars").ContextVar("pijl_edge_runs", default="ban")
EDGE_RUN_COST_PITCHES = 100
NEGOTIATED_EDGE_RUN_COST_PITCHES = 1
NATIVE_NEGOTIATE = __import__("os").environ.get("PIJL_NATIVE_NEGOTIATE") == "1"


# Extra cost per unit length of wire run against its layer's preferred
# direction (an east-west run on a north-south layer, or the reverse), as a
# multiple of the run's length.  Without it a jog on the wrong layer costs the
# same as a run on the right one, so a dense design crowds the lower layers
# with wrong-way wires and leaves the upper ones unused.  Opt-in:
# PIJL_WRONG_WAY=2 is what ripple32 on gf180mcuD needed.
WRONG_WAY_COST = float(os.environ.get("PIJL_WRONG_WAY", "0"))


def route_two(start, end, layers, vias, unit, die, blockers, access=(), *, net=None,
              soft_costs=None, negotiated=False, _cache=None, region=None,
              edge_runs=True):
    """Find one shortest deterministic path, raising when none exists."""
    path, _, _ = route_access((start,), (end,), layers, vias, unit, die,
                                   blockers, access, net=net,
                                   soft_costs=soft_costs, negotiated=negotiated,
                                   _cache=_cache, region=region, edge_runs=edge_runs)
    return path


# A search that fails one way is retried from the targets back to the sources
# (PIJL_REVERSE_SEARCH=0 turns this off).  The A* keeps one state per vertex,
# and a via master picked before the next wire is known can refuse the only
# legal continuation onto a pin.  Searching from the other end picks that via
# with the wire already known, so a route that exists one way is not
# reported missing.
REVERSE_SEARCH = __import__("os").environ.get("PIJL_REVERSE_SEARCH", "1") != "0"

# Tests set this to a list: every search then appends (settled vertices,
# popped target's cost or None), from the Python loop or the native one.
SEARCH_STATS = None


def route_access(starts, targets, *args, max_expansions=None, anchors=None, **kwargs):
    """One shared deterministic A* from every source to every target access.

    See :func:`_route_access_search`.  If the search runs out of states
    without reaching a target (not out of budget), the same search is run
    from the targets back to the sources, with the same budget; its path is
    returned reversed, with the chosen source and target in the caller's
    order.  A search that succeeds the first time is returned unchanged.

    The budgeted case matters on RV32E: a flip-flop's D pin has one access
    point that the forward search can't enter with any via master it picks
    on the way, while the search out of it succeeds at once.  Every register
    hold loop (Q back to D) used to exhaust its corridor first, 2 to 4 s per
    branch.
    """
    try:
        return _route_access_search(starts, targets, *args, max_expansions=max_expansions,
                                    anchors=anchors, **kwargs)
    except ValueError as error:
        if (not REVERSE_SEARCH
                or not str(error).startswith("no obstruction-free route")):
            raise
        try:
            path, start, goal = _route_access_search(targets, starts, *args,
                                                     max_expansions=max_expansions, **kwargs)
        except ValueError:
            raise error from None
        points = list(reversed(path))
        if hasattr(path, "via_picks"):
            points = type(path)(points, path.via_picks)
        return points, goal, start


def _route_access_search(starts, targets, layers, vias, unit, die, blockers, access=(), *,
                         net=None, soft_costs=None, negotiated=False, _cache=None,
                         region=None, guide=None, max_expansions=None, anchors=None,
                         target_jumps=True, edge_runs=True):
    """One shared deterministic A* from every source to every target access.

    A wire running along a DIEAREA edge is clipped to half its width by
    wire_box, which fails minimum width.  ``edge_runs="ban"`` refuses it;
    ``edge_runs="price"`` keeps it as a last resort.  A wire leaving the edge
    or lying on the net's own pin metal is never affected.  The default
    ``True`` keeps the bare grid's historical costs.

    ``max_expansions`` (optional) gives up after that many settled vertices,
    raising ``ValueError`` like an unreachable target.  ``anchors`` (optional)
    limits the long direct source edges to those sources.  ``target_jumps``
    False drops the long direct edges toward the targets as well: adjacent
    track edges reach every target coordinate at the same Manhattan cost,
    and on a dense die each long edge is a long clearance check made from
    every visited vertex.

    All sources begin with exact zero cost, and the first popped target gives
    the global deterministic optimum over source/target combinations.  The
    two-pin helper above is the one-to-one compatibility wrapper.

    ``region`` (a :class:`~.globalroute.Corridor` or anything with ``bbox``
    and ``contains(x, y)``) restricts the search to a global-route corridor.
    It only removes vertices from the graph: every edge and via that remains
    is checked by exactly the same predicates, so a corridor can make a
    route longer or impossible but never illegal.  Sources and targets are
    always kept.  ``None`` searches the whole die as before.

    ``guide`` (a :class:`~.tracks.TrackGuide`) adds cost to same-layer edges
    off the net's assigned tracks.  It only ever adds cost.
    """
    from . import Point
    if negotiated and VIA_ALIGNED and hasattr(vias, "variants"):
        vias = _aligned_for(vias, layers)
    starts = tuple(sorted(set(map(_point, starts))))
    targets = tuple(sorted(set(map(_point, targets))))
    targets_set = set(targets)
    if not starts or not targets:
        raise ValueError("route access set is empty")
    start, end = starts[0], targets[0]
    # Internal Steiner/tree vertices are legal zero-cost sources but are not
    # terminal access coordinates.  Long direct edges are only required for
    # actual pin rectangles; adjacent preferred-track edges already connect
    # every internal vertex with identical Manhattan cost.
    anchor_points = starts if not negotiated else ()
    if anchors is not None and not negotiated:
        # Caller names the sources that are real pin access points; interior
        # tree vertices sit on tracks and need no long direct edges (each one
        # adds a long clearance check to every expansion).
        anchor_points = tuple(sorted(set(map(_point, anchors)) & set(starts)))
    terminal_points = targets if target_jumps else ()
    lo_x, lo_y, hi_x, hi_y = die
    if not all(lo_x <= p[1] <= hi_x and lo_y <= p[2] <= hi_y
               for p in (*starts, *targets)):
        raise ValueError("route endpoint lies outside DIEAREA")
    # Detailed-route vertices are intersections of the real preferred tracks.
    # Horizontal routing may change X at any vertical-layer track, and vertical
    # routing may change Y at any horizontal-layer track.  Keeping only die
    # edges on the non-preferred axis makes ordinary two-bend detours
    # impossible.  Terminal coordinates are additionally retained as access
    # alignments; via_clear below still rejects off-grid via coordinates.
    grid_x = {p[1] for p in (*starts, *targets)}
    grid_y = {p[2] for p in (*starts, *targets)}
    # A corridor bounds the track coordinates themselves, so the per-call
    # coordinate lists (and every bisect on them) scale with the corridor
    # rather than with the die.
    tx0, ty0, tx1, ty1 = lo_x, lo_y, hi_x, hi_y
    if region is not None:
        rx0, ry0, rx1, ry1 = region.bbox
        tx0, ty0 = max(lo_x, rx0), max(lo_y, ry0)
        tx1, ty1 = min(hi_x, rx1), min(hi_y, ry1)
    for layer in layers:
        step = round(layer.pitch * unit)
        base = round(layer.offset * unit)
        if step <= 0:
            raise ValueError("nonpositive routing pitch")
        if layer.direction == "VERTICAL":
            grid_x.update(values(tx0, tx1, step, base))
        elif layer.direction == "HORIZONTAL":
            grid_y.update(values(ty0, ty1, step, base))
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
    # Negotiation supplies a private cache whose blockers are exactly the
    # immutable LEF pin/OBS geometry.  Routed shapes remain in the ordinary
    # per-call index: history/present weights and soft conflicts can therefore
    # never leak through the static cache.  ``net`` is part of the key even
    # though negotiation's static geometry currently has no owner.
    if _cache is None:
        # Built on first use: the native search (see _native.py) never needs
        # them, and the Python loop builds exactly the same indices as before.
        obstacle_indices = _LazyIndices(
            lambda layer: _ObstacleIndex(list(blockers.get(layer, ()))), coords)
        dynamic_indices = None
    else:
        obstacle_indices = _cache.get("indices")
        if obstacle_indices is None:
            static = {}
            for obstacle in _cache["blockers"]:
                layer = getattr(obstacle, "layer", None)
                if layer is not None:
                    static.setdefault(layer, []).append(obstacle)
            obstacle_indices = {
                layer: _ObstacleIndex(list(static.get(layer, ())))
                for layer in coords
            }
            _cache["indices"] = obstacle_indices
        # The production negotiation passes the fixed geometry (LEF pins and
        # OBS, the power grid, pin guards, this net's own tree) as ordinary
        # non-soft blockers, not through ``_cache["blockers"]``.  Index those
        # too: without them every negotiated search ignored fixed geometry and
        # only the final emitted-geometry gate caught the shorts.
        # Built per layer on first use (lazily, as in the uncached case): a
        # search that runs in C++ (PIJL_NATIVE_NEGOTIATE) never needs them,
        # and on a whole chip each one indexes hundreds of thousands of
        # shapes.  The Python loop builds exactly the same indices as before.
        static_indices = obstacle_indices

        def hard_of(layer):
            return [obstacle for obstacle in blockers.get(layer, ())
                    if not getattr(obstacle, "soft", False)]

        work_indices = _cache.setdefault("work", {}).setdefault("hard_indices", {})
        entry = work_indices.get(id(blockers))
        if entry is None or entry[0] is not blockers:
            entry = (blockers, _LazyIndices(
                lambda layer: _ObstacleIndex(
                    [o for _, o in static_indices[layer]._items] + hard_of(layer)),
                coords))
            work_indices[id(blockers)] = entry
        obstacle_indices = entry[1]
        dynamic_indices = _LazyIndices(
            lambda layer: _ObstacleIndex([
                obstacle for obstacle in blockers.get(layer, ())
                if getattr(obstacle, "soft", False)]),
            coords)
    # Cache only static geometry queries, including terminal exemptions.
    # Path-dependent prior via pads are deliberately checked separately.
    static_clear_cache = {} if _cache is None else _cache.setdefault("clear", {})
    # Within one route_two call the complete blocker list is immutable.  Keep
    # the combined static+dynamic result locally; only the static half is
    # eligible for the negotiation-scoped cache above.
    # All targets of one net see the same static and soft blockers and access
    # exemptions.  Reuse exact combined predicates across route_access calls;
    # negotiate resets this work dictionary per net so results cannot leak to
    # a subsequent rip-up iteration.  Without a cache these stay call-local.
    work = {} if _cache is None else _cache.setdefault("work", {})
    local_clear_cache = work.setdefault("clear", {})
    local_geometry_cache = work.setdefault("geometry", {})
    local_dynamic_cache = work.setdefault("dynamic", {})
    local_complete_cache = _cache.get("dynamic_complete") if _cache is not None else None
    complete_limit = _cache.get("dynamic_complete_limit", 0) if _cache is not None else 0
    terminal_access_cache = work.setdefault("terminals", {})

    def via_geometry(a, model=None):
        if model is None:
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
        geometry = tuple(geometry)
        full_key = (layer, geometry, a, b, tuple(sorted(prior_vias)))
        cached = local_geometry_cache.get(full_key, False)
        if cached is not False:
            return cached
        result = clear_on_layer_uncached(layer, geometry, a, b, via, prior_vias)
        local_geometry_cache[full_key] = result
        return result

    def clear_on_layer_uncached(layer, geometry, a, b=None, via=False, prior_vias=()):
        terminals = (a,) if b is None else (a, b)
        terminal_rects = []
        for terminal in terminals:
            if terminal[0] != layer:
                continue
            cached_terminals = terminal_access_cache.get(terminal)
            if cached_terminals is None:
                cached_terminals = tuple(raw for l, raw in access
                    if (l == layer and raw[0] <= terminal[1] <= raw[2]
                        and raw[1] <= terminal[2] <= raw[3]))
                terminal_access_cache[terminal] = cached_terminals
            terminal_rects.extend(cached_terminals)
        key = (layer, tuple(geometry), tuple(sorted(set(terminal_rects))),
               net if _cache is not None else None)
        local_key = key[:-1] if _cache is not None else key
        if local_key in local_clear_cache:
            cached = local_clear_cache[local_key]
            if cached is None:
                return None
            own_static, penalty = cached
            if not prior_vias:
                return penalty
            parts = _unexempt_parts(geometry, own_static)
            clearance = max(0, round(layers[layer].spacing * unit))
            for prior_layer, raw in prior_vias:
                if prior_layer != layer:
                    continue
                other = (raw[0] - clearance, raw[1] - clearance,
                         raw[2] + clearance, raw[3] + clearance)
                if any(raw == own_box and overlap(raw, geometry)
                       for own_box in own_static):
                    continue
                if any(overlap(part, other) for part in parts):
                    return None
            return penalty
        if _cache is not None:
            if local_complete_cache is not None:
                complete_key = (layer, geometry, tuple(terminal_rects), via)
                cached = local_complete_cache.get(complete_key, False)
                if cached is not False:
                    return cached
            cached = clear_shared(layer, geometry, terminal_rects, key)
            if (local_complete_cache is not None and not prior_vias
                    and len(local_complete_cache) < complete_limit):
                local_complete_cache[complete_key] = cached
        else:
            cached = static_clear_cache.get(key, False)
            if cached is False:
                cached = _clear_static(layer, geometry, terminal_rects)
                if (cached is not None and negotiated
                        and soft_costs is not None and hasattr(soft_costs, "get")):
                    own, penalty = cached
                    penalty += (soft_costs.box_cost(layer, tuple(geometry))
                                if hasattr(soft_costs, "box_cost")
                                else soft_costs.get((layer, tuple(geometry)), 0))
                    cached = own, penalty
                static_clear_cache[key] = cached
        local_clear_cache[local_key] = cached
        if cached is None:
            return None
        own_static, penalty = cached
        # Prior vias are path-dependent and therefore intentionally outside
        # the memoized static result.  Apply the original spacing predicate
        # to their pads against the same non-terminal partition.
        # With no prior via there is no path-dependent geometry left to
        # compare.  The static predicate above already checked every part;
        # rebuilding the same terminal split on every edge is pure overhead.
        if not prior_vias:
            return penalty
        parts = _unexempt_parts(geometry, own_static)
        clearance = max(0, round(layers[layer].spacing * unit))
        for prior_layer, raw in prior_vias:
            if prior_layer != layer:
                continue
            other = (raw[0] - clearance, raw[1] - clearance,
                     raw[2] + clearance, raw[3] + clearance)
            if any(raw == own_box and overlap(raw, geometry)
                   for own_box in own_static):
                continue
            if any(overlap(part, other) for part in parts):
                return None
        return penalty

    def _unexempt_parts(geometry, own):
        """Split a candidate exactly at its exempt terminal boundaries."""
        if not own:
            return [geometry]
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
        return parts

    def _clear_static(layer, geometry, terminal_rects, *, indices=None, own=None):
        # Only the part of a wire/via actually inside its terminal is exempt.
        owners = _clear_static.owners = set()
        if own is None:
            own = [raw for raw in terminal_rects if overlap(geometry, raw)]
        parts = _unexempt_parts(geometry, own)
        clearance = max(0, round(layers[layer].spacing * unit))
        penalty = 0
        if indices is None:
            indices = obstacle_indices
        for part in parts:
            candidates = indices[layer].candidates_2d(
                part[0] - clearance, part[2] + clearance,
                part[1] - clearance, part[3] + clearance)
            for obstacle in candidates:
                raw = box(obstacle)
                # The X-index already established the X comparisons.  Apply
                # the exact same strict Y-spacing predicate before allocating
                # an expanded rectangle; most long-edge candidates are remote
                # in Y and therefore cannot affect this query at all.
                if (part[1] >= raw[3] + clearance
                        or raw[1] - clearance >= part[3]):
                    continue
                if owner(obstacle) is not None:
                    # The answer differs for the net owning this shape.
                    owners.add(owner(obstacle))
                    if owner(obstacle) == net:
                        continue
                if any(raw == own_box for own_box in own):
                    if overlap(raw, geometry):
                        continue
                other = (raw[0] - clearance, raw[1] - clearance,
                         raw[2] + clearance, raw[3] + clearance)
                if overlap(part, other):
                    if getattr(obstacle, "soft", False):
                        if negotiated:
                            penalty += (round(layers[layer].pitch * unit) *
                                        (1 + obstacle.history) *
                                        (1 + obstacle.present))
                            continue
                        if soft_costs is not None:
                            penalty += soft_costs.get((layer, raw), 0)
                            continue
                    return None
        return tuple(own), penalty

    def clear_shared(layer, geometry, terminal_rects, key):
        return _clear_with_shared_static(layer, geometry, terminal_rects, key,
                                         _cache, layers[layer].width, _clear_static,
                                         local_dynamic_cache, dynamic_indices,
                                         negotiated, soft_costs)

    # Raster pre-check (hard mode only): for every one-track edge, a numpy
    # grid says whether *any* foreign blocker comes within spacing of the
    # full wire box.  Exact checks skip only part of a wire (terminal
    # exemptions) and only some blockers, so "raster clear" implies "exact
    # clear" with zero penalty; every raster-blocked edge still takes the
    # exact path.  Built lazily per layer on first use.
    # Priced (soft) blockers are in the raster too, so "raster clear" still
    # means no blocker of any kind and zero penalty; a raster-blocked edge
    # may only be priced, so with soft costs it always takes the exact path.
    raster_ok = (not negotiated and _cache is None
                 and (soft_costs is None or isinstance(soft_costs, dict))
                 and os.environ.get("PIJL_NO_RASTER") != "1")
    priced = soft_costs is not None
    rasters = {}
    tile = 128
    raster_vias = raster_ok and os.environ.get("PIJL_NO_VIA_RASTER") != "1"

    def raster_layer(layer):
        found = rasters.get(layer)
        if found is None:
            xs, ys, _, _ = coords[layer]
            index = obstacle_indices[layer]
            found = rasters[layer] = {
                "ax": np.asarray(xs, dtype=np.float64),
                "ay": np.asarray(ys, dtype=np.float64),
                "index": index,
                "owners": index._owners_not(net) if len(index._items) else None,
                "half": max(1, round(layers[layer].width * unit)) / 2,
                "c": max(0, round(layers[layer].spacing * unit)),
                "tiles": {},
            }
        return found

    def raster_blocked(layer, horizontal, across_i, along_i):
        """Raster flag of the one-track edge along[along_i]..along[along_i+1]
        on track across[across_i]; tiles are built on first use."""
        info = raster_layer(layer)
        along = info["ax"] if horizontal else info["ay"]
        across = info["ay"] if horizontal else info["ax"]
        key = (horizontal, across_i // tile, along_i // tile)
        grid = info["tiles"].get(key)
        if grid is None:
            t0 = key[1] * tile
            t1 = min(t0 + tile, len(across))
            i0 = key[2] * tile
            i1 = min(i0 + tile, len(along) - 1)          # edge indices [i0, i1)
            sub_along = along[i0:i1 + 1]
            sub_across = across[t0:t1]
            pad = info["c"] + info["half"]
            lo_a, hi_a = sub_along[0] - pad, sub_along[-1] + pad
            lo_c, hi_c = sub_across[0] - pad, sub_across[-1] + pad
            index = info["index"]
            if len(index._items) == 0:
                grid = np.zeros((t1 - t0, i1 - i0), dtype=bool)
            else:
                if horizontal:
                    pos = index._positions(lo_a, hi_a, lo_c, hi_c)
                else:
                    pos = index._positions(lo_c, hi_c, lo_a, hi_a)
                pos = pos[info["owners"][pos]]
                x0, y0, x1, y1 = index._arrays
                ox0 = x0[pos] - pad; ox1 = x1[pos] + pad
                oy0 = y0[pos] - pad; oy1 = y1[pos] + pad
                if horizontal:
                    grid = _mark(sub_along, sub_across, ox0, ox1, oy0, oy1)
                else:
                    grid = _mark(sub_along, sub_across, oy0, oy1, ox0, ox1)
            info["tiles"][key] = grid
        return grid[across_i - key[1] * tile, along_i - key[2] * tile]

    def via_pad_blocked(layer, pad, ix, iy):
        """Raster flag: does any foreign blocker come within spacing of the
        via pad ``pad`` (offsets) centred on vertex ``(xs[ix], ys[iy])``?"""
        info = raster_layer(layer)
        key = ("via", pad, iy // tile, ix // tile)
        grid = info["tiles"].get(key)
        if grid is None:
            ax, ay = info["ax"], info["ay"]
            j0 = key[2] * tile; j1 = min(j0 + tile, len(ay))
            i0 = key[3] * tile; i1 = min(i0 + tile, len(ax))
            sub_x, sub_y = ax[i0:i1], ay[j0:j1]
            c = info["c"]
            px0, py0, px1, py1 = pad
            index = info["index"]
            if len(index._items) == 0:
                grid = np.zeros((j1 - j0, i1 - i0), dtype=bool)
            else:
                pos = index._positions(sub_x[0] + px0 - c, sub_x[-1] + px1 + c,
                                       sub_y[0] + py0 - c, sub_y[-1] + py1 + c)
                pos = pos[info["owners"][pos]]
                x0, y0, x1, y1 = index._arrays
                # pad at x overlaps a blocker grown by c: x0-c < x+px1 and x1+c > x+px0
                grid = _mark_points(sub_x, sub_y,
                                    x0[pos] - c - px1, x1[pos] + c - px0,
                                    y0[pos] - c - py1, y1[pos] + c - py0)
            info["tiles"][key] = grid
        return grid[iy - key[2] * tile, ix - key[3] * tile]

    def prior_via_clear(layer, geometry, a, b, prior_vias):
        """The path-dependent part of clear_on_layer alone, for a pad whose
        static check the raster already passed."""
        if not any(prior_layer == layer for prior_layer, _raw in prior_vias):
            return 0
        own = [raw for terminal in (a, b) if terminal[0] == layer
               for raw in terminal_rects_at(terminal) if overlap(geometry, raw)]
        parts = _unexempt_parts(geometry, own)
        clearance = max(0, round(layers[layer].spacing * unit))
        for prior_layer, raw in prior_vias:
            if prior_layer != layer:
                continue
            other = (raw[0] - clearance, raw[1] - clearance,
                     raw[2] + clearance, raw[3] + clearance)
            if any(raw == own_box and overlap(raw, geometry) for own_box in own):
                continue
            if any(overlap(part, other) for part in parts):
                return None
        return 0

    def terminal_rects_at(terminal):
        cached_terminals = terminal_access_cache.get(terminal)
        if cached_terminals is None:
            layer = terminal[0]
            cached_terminals = tuple(raw for l, raw in access
                if (l == layer and raw[0] <= terminal[1] <= raw[2]
                    and raw[1] <= terminal[2] <= raw[3]))
            terminal_access_cache[terminal] = cached_terminals
        return cached_terminals

    def base_edge_clear(a, b):
        if raster_ok and a[0] == b[0]:
            if True:
                _, _, xi, yi = coords[a[0]]
                blocked = None
                if a[2] == b[2]:
                    i, k = sorted((xi[a[1]], xi[b[1]]))
                    if k == i + 1:
                        blocked = raster_blocked(a[0], True, yi[a[2]], i)
                elif a[1] == b[1]:
                    i, k = sorted((yi[a[2]], yi[b[2]]))
                    if k == i + 1:
                        blocked = raster_blocked(a[0], False, xi[a[1]], i)
                if blocked is not None:
                    if not blocked:
                        return 0
                    # With no terminal rectangle at either end there is no
                    # exemption, so the exact check sees the same full wire
                    # against the same foreign blockers: also blocked.
                    # A wire touching DIEAREA is clipped there, so it too
                    # takes the exact path.
                    if not (priced or terminal_rects_at(a) or terminal_rects_at(b)
                            or a[1] in (lo_x, hi_x) or b[1] in (lo_x, hi_x)
                            or a[2] in (lo_y, hi_y) or b[2] in (lo_y, hi_y)):
                        return None
        geometry = wire_box(a, b)
        return clear_on_layer(a[0], geometry, a, b)

    def edge_clear(a, b):
        penalty = base_edge_clear(a, b)
        if (penalty is not None and edge_runs is not True and a[0] == b[0]
                and ((a[1] == b[1] and a[1] in (lo_x, hi_x) and a[2] != b[2])
                     or (a[2] == b[2] and a[2] in (lo_y, hi_y) and a[1] != b[1]))):
            half = max(1, round(layers[a[0]].width * unit)) / 2
            full = (min(a[1], b[1]) - half, min(a[2], b[2]) - half,
                    max(a[1], b[1]) + half, max(a[2], b[2]) + half)
            if not any(l == a[0] and raw[0] <= full[0] and raw[1] <= full[1]
                       and full[2] <= raw[2] and full[3] <= raw[3] for l, raw in access):
                if edge_runs == "ban":
                    return None
                pitches = NEGOTIATED_EDGE_RUN_COST_PITCHES if negotiated else EDGE_RUN_COST_PITCHES
                penalty += pitches * round(layers[a[0]].pitch * unit)
        return penalty

    variants = getattr(vias, "variants", {})
    static_via = {}  # (master, site, other layer) -> penalty against blockers alone
    # Tall-pad masters other than each pair's smallest (classic) master:
    # the ones whose overhang a same-net wire can split (see splits).
    classic = getattr(vias, "classic", {})
    tall_masters = {model.name for pair, masters in variants.items() for model in masters
                    if model is not classic.get(pair, vias.get(pair))
                    and any(name.lower() in by_name and r[3] - r[1] > r[2] - r[0]
                            for name, r in model.rectangles)}

    def via_clear(a, b, prior_vias=()):
        """Penalty of the via master chosen here (see via_choice), else None."""
        chosen = via_choice(a, b, prior_vias)
        return None if chosen is None else chosen[0]

    def via_choice(a, b, prior_vias=(), wires=None):
        pair = tuple(sorted((a[0], b[0])))
        default = vias.get(pair)
        if default is None:
            return None
        masters = variants.get(pair, (default,))
        if len(masters) == 1:
            penalty = via_model_clear(default, a, b, prior_vias)
            return None if penalty is None else (penalty, default)
        # The cheapest master that fits, the pair's default winning ties.
        # Without routed (soft) shapes to pay for, every master's price is
        # zero, the default's stays zero and each other one costs the
        # variant surcharge: that is the default wherever it fits, else the
        # first other master that fits.  With them, a master whose pads miss
        # a neighbour's wire (GF180's Via1_HV, whose metal 2 pad runs along
        # the track, beside a wire on the next track) can beat a default
        # that fits only by paying for the conflict: otherwise negotiation
        # can never move a via off a spacing conflict its own pad makes.
        best = None
        for model in masters:
            if wires and model.name in tall_masters \
                    and splits(model, a, wires):
                continue
            # Prior pads only add constraints, so a master that fails
            # against the fixed blockers alone fails on every path.
            key = (model.name, a, b[0])
            static = static_via.get(key, False)
            if static is False:
                static = static_via[key] = via_model_clear(model, a, b, ())
            if static is None:
                continue
            penalty = (static if not prior_vias
                       else via_model_clear(model, a, b, prior_vias))
            if penalty is not None:
                if model is not default:
                    # An alternative pad reaches further across a track
                    # than the default does; make the search prefer a
                    # default site a little further on when there is one.
                    penalty += _VARIANT_COST * round(max(
                        layers[a[0]].pitch, layers[b[0]].pitch) * unit)
                if best is None or penalty < best[0]:
                    best = (penalty, model)
                if penalty == 0:
                    break
        return best

    def splits(candidate, at, wires):
        """Would these same-net wire boxes split ``candidate``'s pad at via
        site ``at`` so that no single metal strip spans its overhang?

        DRC reads metal as maximal horizontal strips (Magic's tiles).  A pad
        taller than it is wide keeps its overhang above and below the cut
        only while no touching shape of another width starts or ends inside
        those bands.  Vertical wires of the pad's own width never split it,
        and a wide pad's left/right overhang is never split, which is why the
        default (wide) masters are never affected.  ``wires`` maps a routing
        layer to boxes on it.
        """
        cut = next((r for name, r in candidate.rectangles if name == candidate.cut), None)
        if cut is None:
            return False
        cy0, cy1 = at[2] + round(cut[1] * unit), at[2] + round(cut[3] * unit)
        for name, rect in candidate.rectangles:
            layer = by_name.get(name.lower())
            if layer is None or not wires.get(layer):
                continue
            if rect[3] - rect[1] <= rect[2] - rect[0]:
                continue  # wide pad: its left/right overhang survives strips
            px0, py0 = at[1] + round(rect[0] * unit), at[2] + round(rect[1] * unit)
            px1, py1 = at[1] + round(rect[2] * unit), at[2] + round(rect[3] * unit)
            for wx0, wy0, wx1, wy1 in wires[layer]:
                if wx0 > px1 or wx1 < px0 or wy0 >= py1 or wy1 <= py0:
                    continue
                if wx0 >= px0 and wx1 <= px1:
                    continue  # no wider than the pad: the strip keeps its width
                if any(py0 < edge < cy0 or cy1 < edge < py1 for edge in (wy0, wy1)):
                    return True
        return False

    def tall_pads(model, at):
        cut = next((r for name, r in model.rectangles if name == model.cut), None)
        if cut is None:
            return ()
        cy0, cy1 = at[2] + round(cut[1] * unit), at[2] + round(cut[3] * unit)
        out = []
        for name, rect in model.rectangles:
            layer = by_name.get(name.lower())
            if layer is None or rect[3] - rect[1] <= rect[2] - rect[0]:
                continue
            out.append((layer, (at[1] + round(rect[0] * unit), at[2] + round(rect[1] * unit),
                                at[1] + round(rect[2] * unit), at[2] + round(rect[3] * unit)),
                        cy0, cy1))
        return tuple(out)

    def fragile_split(pads, layer, wire):
        wx0, wy0, wx1, wy1 = wire
        for pad_layer, (px0, py0, px1, py1), cy0, cy1 in pads:
            if pad_layer != layer:
                continue
            if wx0 > px1 or wx1 < px0 or wy0 >= py1 or wy1 <= py0:
                continue
            if wx0 >= px0 and wx1 <= px1:
                continue
            if any(py0 < edge < cy0 or cy1 < edge < py1 for edge in (wy0, wy1)):
                return True
        return False

    def path_wires(path):
        out = {}
        for u, v in zip(path, path[1:]):
            if u[0] == v[0] and u != v:
                out.setdefault(u[0], []).append(wire_box(u, v))
        return out

    def settled_variant(a, b, prior, model, wires):
        """Among the alternative masters that fit at via ``a``-``b``, keep
        one whose pads the path's own wires do not split (see ``splits``)."""
        if not splits(model, a, wires):
            return model
        pair = tuple(sorted((a[0], b[0])))
        for candidate in variants.get(pair, ()):
            if candidate is model or candidate is vias.get(pair) or splits(candidate, a, wires):
                continue
            if via_model_clear(candidate, a, b, prior) is not None:
                return candidate
        return model

    endpoints = {tuple(p) for p in (*starts, *targets)}

    def pin_landing(model, layer, a):
        """A via off ``layer``'s tracks is legal at one of this search's own
        pin access points when every pad it puts on ``layer`` lies wholly on
        one of the net's access rectangles there (see geometry.pin_access)."""
        from . import geometry
        if not geometry.OFFGRID_PIN_VIAS or (layer, a[1], a[2]) not in endpoints:
            return False
        pads = [rect for name, rect in model.rectangles if by_name.get(name.lower()) == layer]
        if not pads:
            return False
        for x0, y0, x1, y1 in pads:
            g = (a[1] + round(x0 * unit), a[2] + round(y0 * unit),
                 a[1] + round(x1 * unit), a[2] + round(y1 * unit))
            if not any(l == layer and box[0] <= g[0] and box[1] <= g[1]
                       and g[2] <= box[2] and g[3] <= box[3] for l, box in access):
                return False
        return True

    def via_model_clear(model, a, b, prior_vias):
        penalty = 0
        for layer in (layers[a[0]], layers[b[0]]):
            step = round(layer.pitch * unit)
            base = round(layer.offset * unit)
            coordinate = a[1] if layer.direction == "VERTICAL" else a[2]
            if (coordinate - base) % step and not pin_landing(model, layer.index, a):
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
            if raster_vias:
                _, _, pxi, pyi = coords[layer]
                ix, iy = pxi.get(a[1]), pyi.get(a[2])
                if ix is not None and iy is not None:
                    pad = (round(x0 * unit), round(y0 * unit),
                           round(x1 * unit), round(y1 * unit))
                    if not via_pad_blocked(layer, pad, ix, iy):
                        if prior_via_clear(layer, geometry, a, b, prior_vias) is None:
                            return None
                        continue
            shape_penalty = clear_on_layer(layer, geometry, a, b, via=True, prior_vias=prior_vias)
            if shape_penalty is None:
                return None
            penalty += shape_penalty
        return penalty

    def lower_bound(p):
        return min(abs(p[1] - q[1]) + abs(p[2] - q[2]) for q in targets) * min(
            model.width for model in layers)
    def _finish(p):
        end = p
        goal = p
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
                    # At a source terminal, check both vias introduced
                    # by this bend exchange.  Pure wire bends retain
                    # the original construction and its legal controls.
                    and (not any(getattr(ob, "net", None) == net
                                 for shapes in blockers.values() for ob in shapes)
                         or via_clear(alternative, via, path_vias[bend]) is not None)
                    and all(edge_clear(a, b) is not None for a, b in zip(result[i + 3:], result[i + 4:]) if a[0] == b[0])):
                result[i + 1] = alternative
            break
        if negotiated and __import__("os").environ.get("PIJL_ASTAR_LEDGER"):
            print("ASTAR_SUCCESS", {"net": net, "starts": len(starts),
                  "targets": len(targets), "expansions": expansions,
                  "elapsed": __import__("time").monotonic()}, flush=True)
        # The bend repair above can move a via's neighbours, so choose
        # each master again along the final path, in path order, with
        # that path's own earlier via pads.
        picks = {}
        prior = ()
        own_wires = path_wires(result)
        for k, (a, b) in enumerate(zip(result, result[1:])):
            if a[0] == b[0]:
                continue
            chosen_via = via_choice(a, b, prior)
            model = chosen_via[1] if chosen_via is not None else vias.get(
                tuple(sorted((a[0], b[0]))))
            default = vias.get(tuple(sorted((a[0], b[0]))))
            if model is not None and model.name in tall_masters:
                model = settled_variant(a, b, prior, model, own_wires)
            picks[(min(a[0], b[0]), a[1], a[2])] = model
            prior = prior + via_geometry((min(a[0], b[0]), a[1], a[2]), model)
        return (PickedPath([Point(*v) for v in result], picks),
                Point(*start), Point(*goal))


    # PIJL_NATIVE_NEGOTIATE=1 runs negotiated searches in C++ too, pricing
    # each routed shape they come near (TrackCosts.native_obstacle_cost).
    native_negotiated = (negotiated and NATIVE_NEGOTIATE
                         and hasattr(soft_costs, "native_obstacle_cost")
                         and not (_cache or {}).get("blockers"))
    if (native_negotiated or (_cache is None and not negotiated)) and guide is None:
        from . import _native
        found = _native.search(
            starts=starts, targets=targets, anchor_points=anchor_points,
            terminal_points=terminal_points, xs=coords[layers[0].index][0],
            ys=coords[layers[0].index][1], layers=layers, vias=vias, unit=unit, die=die,
            blockers=blockers, access=access, net=net, soft_costs=soft_costs,
            region=region, max_expansions=max_expansions, edge_runs=edge_runs,
            wrong_way=WRONG_WAY_COST,
            edge_price_pitches=(NEGOTIATED_EDGE_RUN_COST_PITCHES if negotiated
                                else EDGE_RUN_COST_PITCHES),
            variant_cost=_VARIANT_COST, by_name=by_name)
        if found is not None:
            status, chain, snapshot, native = found
            if SEARCH_STATS is not None:
                SEARCH_STATS.append((native.expansions,
                                     native.cost if status == _native.FOUND else None))
            if status == _native.FOUND:
                parent = dict(zip(chain, chain[1:]))
                parent[chain[-1]] = None
                path_vias = snapshot
                expansions = None
                # The repair and via choice in _finish ask the finished
                # native search, which answers exactly as these closures.
                python_edge_clear, python_via_choice = edge_clear, via_choice
                python_via_model_clear = via_model_clear

                def edge_clear(a, b):
                    answer = native.edge(a, b)
                    return python_edge_clear(a, b) if answer is NotImplemented else answer

                def via_choice(a, b, prior_vias=(), wires=None):
                    answer = NotImplemented if wires else native.via_choice(a, b, prior_vias)
                    if answer is NotImplemented:
                        return python_via_choice(a, b, prior_vias, wires)
                    return answer

                def via_model_clear(model, a, b, prior_vias):
                    answer = native.via_model(model, a, b, prior_vias)
                    if answer is NotImplemented:
                        return python_via_model_clear(model, a, b, prior_vias)
                    return answer
                try:
                    return _finish(chain[0])
                finally:
                    native.close()
            if status == _native.BUDGET:
                raise ValueError(f"search budget of {max_expansions} expansions exhausted")
            raise ValueError(f"no obstruction-free route from {start} to {end}")
    serial = 0
    cost = {source: 0 for source in starts}
    parent = {source: None for source in starts}
    path_vias = {source: () for source in starts}
    # vertex -> tall pads of alternative via masters on its path so far,
    # which a later wire of the same path must not split (see ``splits``)
    fragile = {}
    queue = [(0, 0, 0, source) for source in starts]
    heapq.heapify(queue)
    seen = set()
    expansions = 0
    while queue:
        _, _, _, p = heapq.heappop(queue)
        if p in seen:
            continue
        seen.add(p)
        expansions += 1
        if max_expansions is not None and expansions > max_expansions:
            if SEARCH_STATS is not None:
                SEARCH_STATS.append((expansions, None))
            raise ValueError(f"search budget of {max_expansions} expansions exhausted")
        if negotiated and expansions % 25000 == 0 and __import__("os").environ.get("PIJL_ASTAR_LEDGER"):
            print("ASTAR_PROGRESS", {"net": net, "starts": len(starts),
                  "targets": len(targets), "expansions": expansions,
                  "queue": len(queue), "elapsed": __import__("time").monotonic()}, flush=True)
        if p in targets_set:
            if SEARCH_STATS is not None:
                SEARCH_STATS.append((expansions, cost[p]))
            return _finish(p)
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
            # Keep the preferred-axis graph connected with local track edges,
            # plus direct terminal projections for the common long approach.
            # The former all-to-all fanout rechecked every long rectangle at
            # every visited vertex.  Adjacent edges represent exactly the same
            # centreline domain: any long move can be replayed as local moves,
            # with identical Manhattan cost and the same obstacle predicates.
            moves.extend((layer, q, y) for q in (*adjacent(xs, x), *(p[1] for p in anchor_points), *(p[1] for p in terminal_points)) if q != x)
            # A pin may be aligned on the non-preferred axis but many tracks
            # away; retain a direct terminal approach candidate.
            moves.extend((layer, x, q) for q in (*(p[2] for p in anchor_points), *(p[2] for p in terminal_points)) if q != y)
        else:
            moves.extend((layer, q, y) for q in adjacent(xs, x))
            moves.extend((layer, x, q) for q in (*adjacent(ys, y), *(p[2] for p in anchor_points), *(p[2] for p in terminal_points)) if q != y)
            moves.extend((layer, q, y) for q in (*(p[1] for p in anchor_points), *(p[1] for p in terminal_points)) if q != x)
        moves.extend(((layer - 1, x, y), (layer + 1, x, y)))
        for q in moves:
            if not 0 <= q[0] < len(layers):
                continue
            # Membership through the coordinate index dicts: identical sets to
            # the sorted lists, but O(1) instead of a scan of every die track.
            _, _, qxi, qyi = coords[q[0]]
            if q[1] not in qxi or q[2] not in qyi:
                continue
            if (region is not None and q not in targets_set
                    and not region.contains(q[1], q[2])):
                continue
            if q[0] == layer:
                if fragile.get(p) and fragile_split(fragile[p], layer, wire_box(p, q)):
                    continue
                edge_penalty = edge_clear(p, q)
                if edge_penalty is None:
                    continue
                extra = abs(q[1] - x) + abs(q[2] - y) + edge_penalty
                if WRONG_WAY_COST and (q[2] == y) != (layers[layer].direction == "HORIZONTAL"):
                    extra += round(WRONG_WAY_COST * (abs(q[1] - x) + abs(q[2] - y)))
                if guide is not None:
                    extra += guide.edge_cost(layer, layers[layer].direction == "HORIZONTAL", p, q)
                if negotiated and hasattr(soft_costs, "path_cost"):
                    extra += soft_costs.path_cost(p, q)
            else:
                before = parent.get(p)
                arriving = ({layer: [wire_box(before, p)]}
                            if before is not None and before[0] == layer and before != p
                            else None)
                chosen_via = via_choice(p, q, path_vias[p], arriving)
                if chosen_via is None:
                    continue
                via_penalty, via_model = chosen_via
                extra = round(2 * layers[layer].pitch * unit) + via_penalty
                if negotiated and hasattr(soft_costs, "via_cost"):
                    extra += soft_costs.via_cost(p, q)
            new = cost[p] + extra
            if new < cost.get(q, 10**30):
                cost[q] = new
                parent[q] = p
                path_vias[q] = path_vias[p] + (via_geometry(p, via_model) if q[0] != layer else ())
                fragile[q] = fragile.get(p, ()) + (
                    tall_pads(via_model, p) if q[0] != layer
                    and via_model.name in tall_masters else ())
                serial += 1
                # Preserve the layer-transition lower bound when access
                # searches have more than one target.  Omitting it makes
                # equal-cost queue ties prefer premature bends/vias and can
                # hide the only legal path around same-path via pads.
                heuristic = min(
                    abs(q[1] - t[1]) + abs(q[2] - t[2])
                    + abs(q[0] - t[0]) * round(2 * layers[layer].pitch * unit)
                    for t in targets)
                heapq.heappush(queue, (new + heuristic, heuristic, serial, q))
    if SEARCH_STATS is not None:
        SEARCH_STATS.append((expansions, None))
    if negotiated and __import__("os").environ.get("PIJL_ASTAR_LEDGER"):
        print("ASTAR_FAIL", {"net": net, "starts": len(starts),
              "targets": len(targets), "expansions": expansions,
                      "elapsed": __import__("time").monotonic()}, flush=True)
    raise ValueError(f"no obstruction-free route from {start} to {end}")


def _clear_with_shared_static(layer, geometry, terminal_rects, key, cache, layer_width,
                              clear_static, local_dynamic_cache, dynamic_indices,
                              negotiated, soft_costs):
    static_key = key[:-1]  # shared LEF geometry is ownerless; net is irrelevant
    # The memo is shared by every net.  An answer holds for any net that owns
    # none of the shapes near the query (owned shapes are passable only for
    # their owner), so each entry keeps those owners and serves only others.
    net = key[-1]
    memo = cache.setdefault("clear", {})
    entry = memo.get(static_key)
    if entry is not None and net not in entry[1]:
        cached = entry[0]
    else:
        cached = clear_static(layer, geometry, terminal_rects)
        owners = frozenset(getattr(clear_static, "owners", ()))
        if net not in owners:
            memo[static_key] = (cached, owners)
    if cached is None:
        return None
    own, penalty = cached
    dynamic_key = (layer, geometry, own)
    dynamic = local_dynamic_cache.get(dynamic_key, False)
    if dynamic is False:
        dynamic = clear_static(layer, geometry, terminal_rects,
                                indices=dynamic_indices, own=own)
        local_dynamic_cache[dynamic_key] = dynamic
    if dynamic is None:
        return None
    if negotiated and soft_costs is not None and hasattr(soft_costs, "get"):
        # Physical history is a property of this complete emitted
        # rectangle.  Replace the old soft rectangle fallback instead
        # of adding a second, differently-keyed charge.
        penalty += (soft_costs.box_cost(layer, tuple(geometry))
                    if hasattr(soft_costs, "box_cost")
                    else soft_costs.get((layer, tuple(geometry)), 0))
    return own, penalty + dynamic[1]

