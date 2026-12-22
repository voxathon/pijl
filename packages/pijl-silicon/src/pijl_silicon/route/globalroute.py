"""Coarse GCell global routing: BRIEF.md Stage 3's first pass.

The die is cut into GCells of roughly ``tracks_per_gcell`` routing tracks a
side.  For every GCell boundary we count how many real preferred-direction
tracks can cross it after subtracting cell OBS, pins and power rails (with
each layer's own width and spacing).  Every net is then decomposed into a
rectilinear minimum spanning tree over its terminal GCells and each two-pin
edge is routed on this coarse graph: L/Z pattern routes first, then a
PathFinder negotiation that rips up nets on overflowing boundaries and
reroutes them with a bounded maze search.

The output is a *corridor* per net: the GCells its global route crosses,
dilated by a margin.  The detailed A* in :mod:`.grid` only searches inside
that corridor, so a short local net no longer pays for the whole die.  The
corridor is a search restriction, never a permission: every detailed wire
and via still passes the unchanged exact geometry predicates, and callers
widen or drop the corridor if the restricted search finds nothing.

Everything here is integer/float array work in numpy except the maze
fallback, which only runs on overflowing nets inside a bounded box.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
import heapq
from math import ceil
import time
from typing import Mapping, Sequence

import numpy as np


# ---------------------------------------------------------------------------
# GCell grid and capacities
# ---------------------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class GCellGrid:
    """Coarse tile grid with per-boundary track capacities.

    ``cap_h[i, j]`` is the number of horizontal tracks (summed over all
    horizontal layers) that cross the boundary between GCell ``(i, j)`` and
    ``(i + 1, j)``.  ``cap_v[i, j]`` is the same for vertical tracks between
    ``(i, j)`` and ``(i, j + 1)``.
    """
    x0: int
    y0: int
    x1: int
    y1: int
    gx: int
    gy: int
    nx: int
    ny: int
    cap_h: np.ndarray
    cap_v: np.ndarray
    layer_cap: Mapping[int, np.ndarray] = field(default_factory=dict)
    # Per routing layer: (track centres, free fraction per track per GCell
    # along the layer's preferred axis), for track assignment.
    layer_free: Mapping[int, tuple] = field(default_factory=dict)

    def cell(self, x: int, y: int) -> tuple[int, int]:
        ix = (x - self.x0) // self.gx
        iy = (y - self.y0) // self.gy
        return (min(self.nx - 1, max(0, int(ix))),
                min(self.ny - 1, max(0, int(iy))))

    def cell_box(self, ix: int, iy: int) -> tuple[int, int, int, int]:
        return (self.x0 + ix * self.gx, self.y0 + iy * self.gy,
                min(self.x1, self.x0 + (ix + 1) * self.gx),
                min(self.y1, self.y0 + (iy + 1) * self.gy))


def _track_values(lo: int, hi: int, step: int, base: int) -> np.ndarray:
    first = -((base - lo) // step)  # ceil((lo - base) / step)
    last = (hi - base) // step
    if last < first:
        return np.zeros(0, dtype=np.int64)
    return base + step * np.arange(first, last + 1, dtype=np.int64)


def _box_array(items) -> np.ndarray:
    boxes = [item.box if hasattr(item, "box") else tuple(item) for item in items]
    if not boxes:
        return np.zeros((0, 4), dtype=np.int64)
    return np.asarray(boxes, dtype=np.int64).reshape(-1, 4)


def _ranges(starts: np.ndarray, counts: np.ndarray):
    """Expand per-item ranges ``[start, start + count)`` into flat arrays."""
    counts = np.maximum(counts, 0)
    total = int(counts.sum())
    owner = np.repeat(np.arange(counts.size), counts)
    offset = np.arange(total) - np.repeat(np.cumsum(counts) - counts, counts)
    return owner, starts[owner] + offset


def _union_blocked(blocked, track, col, lo, hi, n_along, span) -> None:
    """Add the *union* length of intervals ``[lo, hi)`` to ``blocked[track, col]``.

    Several obstacles often shadow the same stretch of one track (a pin and
    the obstruction under it, or a duplicated blocker).  Summing their lengths
    counted that stretch twice and could zero a half-free track, so overlaps
    are merged per (track, GCell) first.
    """
    if not track.size:
        return
    key = track.astype(np.int64) * n_along + col.astype(np.int64)
    order = np.lexsort((lo, key))
    key, lo, hi = key[order], lo[order], hi[order]
    # Offset each (track, GCell) group so one running maximum never leaks
    # across groups: every value in a later group exceeds every earlier one.
    offset = key * (2 * span + 2)
    shifted_hi = hi - lo.min() + offset
    shifted_lo = lo - lo.min() + offset
    reach = np.maximum.accumulate(shifted_hi)
    previous = np.concatenate(([np.iinfo(np.int64).min], reach[:-1]))
    new = np.maximum(0, shifted_hi - np.maximum(shifted_lo, previous))
    np.add.at(blocked, (key // n_along, key % n_along), new.astype(np.float64))


def layer_free_tracks(layer, unit: int, grid_box, gcell: int, boxes: np.ndarray):
    """Free fraction of every track of one layer in every GCell along it.

    Returns ``(tracks, free)`` where ``tracks`` are the track centre
    coordinates on the cross axis and ``free[t, c]`` is the unblocked
    fraction of track ``t`` inside along-axis GCell ``c``.  A track is
    blocked wherever a minimum-width wire on it would come within the
    layer's spacing of an obstacle.  Overlapping obstacles count once (interval union per track and GCell).
    """
    x0, y0, x1, y1 = grid_box
    horizontal = layer.direction == "HORIZONTAL"
    step = round(layer.pitch * unit)
    base = round(layer.offset * unit)
    if step <= 0:
        raise ValueError("nonpositive routing pitch")
    cross_lo, cross_hi = (y0, y1) if horizontal else (x0, x1)
    along_lo, along_hi = (x0, x1) if horizontal else (y0, y1)
    tracks = _track_values(cross_lo, cross_hi, step, base)
    n_along = max(1, ceil((along_hi - along_lo) / gcell))
    edges = np.minimum(along_lo + gcell * np.arange(n_along + 1), along_hi)
    col_len = np.diff(edges).astype(np.float64)
    blocked = np.zeros((tracks.size, n_along), dtype=np.float64)
    if tracks.size and boxes.size:
        half = max(1, round(layer.width * unit)) / 2
        spacing = max(0, round(layer.spacing * unit))
        if horizontal:
            c0, c1, a0, a1 = boxes[:, 1], boxes[:, 3], boxes[:, 0], boxes[:, 2]
        else:
            c0, c1, a0, a1 = boxes[:, 0], boxes[:, 2], boxes[:, 1], boxes[:, 3]
        # Track centre t is blocked iff (t - half, t + half) comes closer
        # than ``spacing`` to [c0, c1]: strictly inside (c0 - s - h, c1 + s + h).
        t_lo = np.searchsorted(tracks, c0 - spacing - half, side="right")
        t_hi = np.searchsorted(tracks, c1 + spacing + half, side="left")
        a_lo = np.clip(a0 - spacing, along_lo, along_hi)
        a_hi = np.clip(a1 + spacing, along_lo, along_hi)
        keep = (t_hi > t_lo) & (a_hi > a_lo)
        if keep.any():
            t_lo, t_hi, a_lo, a_hi = t_lo[keep], t_hi[keep], a_lo[keep], a_hi[keep]
            g0 = (a_lo - along_lo) // gcell
            g1 = np.minimum((a_hi - 1 - along_lo) // gcell, n_along - 1)
            box_of, col = _ranges(g0, g1 - g0 + 1)
            lo = np.maximum(a_lo[box_of], edges[col]).astype(np.int64)
            hi = np.minimum(a_hi[box_of], edges[col + 1]).astype(np.int64)
            pair_of, track = _ranges(t_lo[box_of], (t_hi - t_lo)[box_of])
            _union_blocked(blocked, track, col[pair_of], lo[pair_of], hi[pair_of],
                           n_along, int(along_hi - along_lo) + 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        free = np.clip(1.0 - blocked / np.where(col_len > 0, col_len, 1.0), 0.0, 1.0)
    return tracks, free


def build_grid(die, layers: Sequence, unit: int, blockers, *,
               tracks_per_gcell: int = 12) -> GCellGrid:
    """Cut DIEAREA into GCells and count crossable tracks per boundary.

    ``blockers`` maps a routing-layer index to rectangles (tuples or objects
    with ``.box``), exactly the static blockers the detailed router sees.
    """
    if tracks_per_gcell < 1:
        raise ValueError("tracks_per_gcell must be positive")
    lo_x, lo_y, hi_x, hi_y = (int(v) for v in die)
    vertical = [round(l.pitch * unit) for l in layers if l.direction == "VERTICAL"]
    horizontal = [round(l.pitch * unit) for l in layers if l.direction == "HORIZONTAL"]
    if not vertical or not horizontal:
        raise ValueError("global routing needs both horizontal and vertical layers")
    gx = max(1, tracks_per_gcell * min(vertical))
    gy = max(1, tracks_per_gcell * min(horizontal))
    nx = max(1, ceil((hi_x - lo_x) / gx))
    ny = max(1, ceil((hi_y - lo_y) / gy))
    cap_h = np.zeros((max(0, nx - 1), ny), dtype=np.float64)
    cap_v = np.zeros((nx, max(0, ny - 1)), dtype=np.float64)
    layer_cap = {}
    layer_free = {}
    getter = blockers.get if hasattr(blockers, "get") else (lambda *_: ())
    for layer in layers:
        horizontal_layer = layer.direction == "HORIZONTAL"
        boxes = _box_array(getter(layer.index, ()))
        gcell = gx if horizontal_layer else gy
        tracks, free = layer_free_tracks(layer, unit, (lo_x, lo_y, hi_x, hi_y),
                                         gcell, boxes)
        layer_free[layer.index] = (tracks, free)
        n_cross = ny if horizontal_layer else nx
        g_cross = gy if horizontal_layer else gx
        cross_lo = lo_y if horizontal_layer else lo_x
        rows = np.clip((tracks - cross_lo) // g_cross, 0, n_cross - 1)
        n_along = free.shape[1]
        crossing = np.minimum(free[:, :-1], free[:, 1:]) if n_along > 1 else free[:, :0]
        cap = np.zeros((n_cross, max(0, n_along - 1)), dtype=np.float64)
        if crossing.size:
            np.add.at(cap, rows, crossing)
        cap = np.floor(cap + 1e-9)
        if horizontal_layer:
            cap = cap.T  # (nx - 1, ny)
            if cap.shape == cap_h.shape:
                cap_h += cap
        else:
            if cap.shape == cap_v.shape:
                cap_v += cap
        layer_cap[layer.index] = cap
    return GCellGrid(lo_x, lo_y, hi_x, hi_y, gx, gy, nx, ny, cap_h, cap_v, layer_cap,
                     layer_free)


# ---------------------------------------------------------------------------
# Corridors
# ---------------------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class Corridor:
    """GCells a net may use in detailed routing, plus their DBU bounding box."""
    grid: GCellGrid
    cells: frozenset

    @cached_property
    def bbox(self) -> tuple[int, int, int, int]:
        xs = [c[0] for c in self.cells]
        ys = [c[1] for c in self.cells]
        g = self.grid
        return (g.x0 + min(xs) * g.gx, g.y0 + min(ys) * g.gy,
                min(g.x1, g.x0 + (max(xs) + 1) * g.gx),
                min(g.y1, g.y0 + (max(ys) + 1) * g.gy))

    def contains(self, x: int, y: int) -> bool:
        return self.grid.cell(x, y) in self.cells

    def widened(self, margin: int) -> "Corridor":
        return Corridor(self.grid, frozenset(_dilate(self.cells, margin, self.grid)))

    def covers_die(self) -> bool:
        return len(self.cells) >= self.grid.nx * self.grid.ny


@dataclass(frozen=True, eq=False)
class Window:
    """A rectangle inside an optional corridor: a branch's local search area."""
    inner: object
    box: tuple

    @cached_property
    def bbox(self) -> tuple[int, int, int, int]:
        x0, y0, x1, y1 = self.box
        if self.inner is None:
            return self.box
        a = self.inner.bbox
        return (max(x0, a[0]), max(y0, a[1]), min(x1, a[2]), min(y1, a[3]))

    def contains(self, x: int, y: int) -> bool:
        x0, y0, x1, y1 = self.box
        return (x0 <= x <= x1 and y0 <= y <= y1
                and (self.inner is None or self.inner.contains(x, y)))


def _dilate(cells, margin: int, grid: GCellGrid):
    if margin <= 0:
        return set(cells)
    out = set()
    for ix, iy in cells:
        for dx in range(-margin, margin + 1):
            x = ix + dx
            if not 0 <= x < grid.nx:
                continue
            for dy in range(-margin, margin + 1):
                y = iy + dy
                if 0 <= y < grid.ny:
                    out.add((x, y))
    return out


# ---------------------------------------------------------------------------
# Global router
# ---------------------------------------------------------------------------

@dataclass(eq=False)
class GlobalRoute:
    grid: GCellGrid
    # Per net: sorted unique flat H/V boundary indices it crosses, and the
    # GCells it touches (terminals included).
    h_edges: dict[str, np.ndarray]
    v_edges: dict[str, np.ndarray]
    cells: dict[str, frozenset]
    usage_h: np.ndarray
    usage_v: np.ndarray
    stats: dict[str, object]

    def corridor(self, net: str, margin: int = 1) -> Corridor:
        return Corridor(self.grid, frozenset(_dilate(self.cells[net], margin, self.grid)))

    def corridors(self, margin: int = 1) -> dict[str, Corridor]:
        return {name: self.corridor(name, margin) for name in self.cells}

    def overflow_map(self) -> dict[str, list]:
        over_h = np.maximum(0, self.usage_h - self.grid.cap_h)
        over_v = np.maximum(0, self.usage_v - self.grid.cap_v)
        return {"h": [[int(i), int(j), int(over_h[i, j])]
                      for i, j in zip(*np.nonzero(over_h))],
                "v": [[int(i), int(j), int(over_v[i, j])]
                      for i, j in zip(*np.nonzero(over_v))]}


def _mst(cells: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Deterministic Prim rectilinear MST; returns index pairs."""
    n = len(cells)
    if n < 2:
        return []
    pts = np.asarray(cells, dtype=np.int64)
    in_tree = np.zeros(n, dtype=bool)
    in_tree[0] = True
    best = np.abs(pts[:, 0] - pts[0, 0]) + np.abs(pts[:, 1] - pts[0, 1])
    parent = np.zeros(n, dtype=np.int64)
    best[0] = np.iinfo(np.int64).max
    edges = []
    for _ in range(n - 1):
        k = int(np.argmin(best))
        edges.append((int(parent[k]), k))
        in_tree[k] = True
        best[k] = np.iinfo(np.int64).max
        d = np.abs(pts[:, 0] - pts[k, 0]) + np.abs(pts[:, 1] - pts[k, 1])
        closer = (~in_tree) & (d < best)
        best[closer] = d[closer]
        parent[closer] = k
    return edges


class _Router:
    def __init__(self, grid: GCellGrid, *, present_factor=0.5, history_factor=1.0,
                 bend_cost=0.01):
        self.g = grid
        # C-contiguous on purpose: ``add`` updates through a flat view.
        self.usage_h = np.zeros(grid.cap_h.shape)
        self.usage_v = np.zeros(grid.cap_v.shape)
        self.hist_h = np.zeros(grid.cap_h.shape)
        self.hist_v = np.zeros(grid.cap_v.shape)
        self.pf = present_factor
        self.hf = history_factor
        self.bend = bend_cost

    # Cost of adding one more net to each boundary in a block.
    def _cost(self, usage, cap, hist):
        over = np.maximum(0.0, usage + 1.0 - cap)
        return (1.0 + hist) * (1.0 + self.pf * over)

    def _h_flat(self, i, j):
        return i * self.g.ny + j

    def _v_flat(self, i, j):
        return i * (self.g.ny - 1) + j

    def pattern(self, a, b):
        """Best L/Z pattern between GCells ``a`` and ``b``; returns flat edges."""
        (ax, ay), (bx, by) = a, b
        if a == b:
            return (), ()
        xmin, xmax = min(ax, bx), max(ax, bx)
        ymin, ymax = min(ay, by), max(ay, by)
        w, h = xmax - xmin, ymax - ymin
        hc = self._cost(self.usage_h[xmin:xmax, ymin:ymax + 1],
                        self.g.cap_h[xmin:xmax, ymin:ymax + 1],
                        self.hist_h[xmin:xmax, ymin:ymax + 1])  # (w, h+1)
        vc = self._cost(self.usage_v[xmin:xmax + 1, ymin:ymax],
                        self.g.cap_v[xmin:xmax + 1, ymin:ymax],
                        self.hist_v[xmin:xmax + 1, ymin:ymax])  # (w+1, h)
        ph = np.zeros((w + 1, h + 1))
        ph[1:, :] = np.cumsum(hc, axis=0)
        pv = np.zeros((w + 1, h + 1))
        pv[:, 1:] = np.cumsum(vc, axis=1)
        lax, lay, lbx, lby = ax - xmin, ay - ymin, bx - xmin, by - ymin
        m = np.arange(w + 1)
        hvh = (np.abs(ph[m, lay] - ph[lax, lay]) + np.abs(pv[m, lby] - pv[m, lay])
               + np.abs(ph[lbx, lby] - ph[m, lby]))
        hvh = hvh + self.bend * ((m != lax).astype(float) + (m != lbx).astype(float))
        n = np.arange(h + 1)
        vhv = (np.abs(pv[lax, n] - pv[lax, lay]) + np.abs(ph[lbx, n] - ph[lax, n])
               + np.abs(pv[lbx, lby] - pv[lbx, n]))
        vhv = vhv + self.bend * ((n != lay).astype(float) + (n != lby).astype(float))
        k1, k2 = int(np.argmin(hvh)), int(np.argmin(vhv))
        if hvh[k1] <= vhv[k2]:
            xm = xmin + k1
            return self._compose([("h", ay, ax, xm), ("v", xm, ay, by), ("h", by, xm, bx)])
        ym = ymin + k2
        return self._compose([("v", ax, ay, ym), ("h", ym, ax, bx), ("v", bx, ym, by)])

    def _compose(self, runs):
        hs, vs = [], []
        for kind, fixed, s, t in runs:
            lo, hi = min(s, t), max(s, t)
            if lo == hi:
                continue
            if kind == "h":
                hs.extend(self._h_flat(i, fixed) for i in range(lo, hi))
            else:
                vs.extend(self._v_flat(fixed, j) for j in range(lo, hi))
        return hs, vs

    def maze(self, a, b, margin):
        """Dijkstra on the GCell graph inside the a/b box grown by ``margin``."""
        g = self.g
        x0 = max(0, min(a[0], b[0]) - margin)
        x1 = min(g.nx - 1, max(a[0], b[0]) + margin)
        y0 = max(0, min(a[1], b[1]) - margin)
        y1 = min(g.ny - 1, max(a[1], b[1]) + margin)
        hc = self._cost(self.usage_h[x0:x1, y0:y1 + 1], g.cap_h[x0:x1, y0:y1 + 1],
                        self.hist_h[x0:x1, y0:y1 + 1]).tolist()
        vc = self._cost(self.usage_v[x0:x1 + 1, y0:y1], g.cap_v[x0:x1 + 1, y0:y1],
                        self.hist_v[x0:x1 + 1, y0:y1]).tolist()
        start = (a[0] - x0, a[1] - y0)
        goal = (b[0] - x0, b[1] - y0)
        w, h = x1 - x0 + 1, y1 - y0 + 1
        dist = {start: 0.0}
        prev = {}
        queue = [(abs(goal[0] - start[0]) + abs(goal[1] - start[1]), 0.0, start)]
        done = set()
        while queue:
            _, d, p = heapq.heappop(queue)
            if p in done:
                continue
            done.add(p)
            if p == goal:
                break
            x, y = p
            for q, c in (((x + 1, y), hc[x][y] if x + 1 < w else None),
                         ((x - 1, y), hc[x - 1][y] if x > 0 else None),
                         ((x, y + 1), vc[x][y] if y + 1 < h else None),
                         ((x, y - 1), vc[x][y - 1] if y > 0 else None)):
                if c is None:
                    continue
                nd = d + c
                if nd < dist.get(q, float("inf")):
                    dist[q] = nd
                    prev[q] = p
                    heapq.heappush(queue, (nd + abs(goal[0] - q[0]) + abs(goal[1] - q[1]),
                                           nd, q))
        hs, vs = [], []
        p = goal
        while p != start:
            q = prev[p]
            if q[1] == p[1]:
                hs.append(self._h_flat(min(p[0], q[0]) + x0, p[1] + y0))
            else:
                vs.append(self._v_flat(p[0] + x0, min(p[1], q[1]) + y0))
            p = q
        return hs, vs

    def add(self, hs, vs, sign):
        if len(hs):
            self.usage_h.reshape(-1)[hs] += sign
        if len(vs):
            self.usage_v.reshape(-1)[vs] += sign


def global_route(grid: GCellGrid, nets: Mapping[str, Sequence[tuple[int, int]]], *,
                 max_iterations: int = 20, present_factor: float = 0.5,
                 present_growth: float = 1.5, history_factor: float = 1.0,
                 maze_margin: int = 3, stall_iterations: int = 3,
                 max_seconds: float | None = None, reporter=None) -> GlobalRoute:
    """Route every net on the GCell graph with PathFinder negotiation.

    ``nets`` maps a net name to its terminal points in DBU.  Nets are routed
    shortest bounding box first, in name order on ties, so the result is
    deterministic for identical inputs.

    Negotiation reroutes only the two-pin segments that cross an overflowing
    boundary (a supply tree keeps every other branch), stops after
    ``stall_iterations`` rounds without a new best overflow, and stops early
    once ``max_seconds`` is spent.  ``reporter`` receives one dict per round.
    """
    started = time.monotonic()
    router = _Router(grid, present_factor=present_factor, history_factor=history_factor)
    terminals: dict[str, list[tuple[int, int]]] = {}
    for name in sorted(nets):
        seen = []
        for x, y in nets[name]:
            cell = grid.cell(int(x), int(y))
            if cell not in seen:
                seen.append(cell)
        terminals[name] = sorted(seen)

    def hpwl(name):
        xs = [c[0] for c in terminals[name]]
        ys = [c[1] for c in terminals[name]]
        return (max(xs) - min(xs) + max(ys) - min(ys)) if xs else 0

    order = sorted(terminals, key=lambda name: (hpwl(name), name))
    segments = {name: [(terminals[name][i], terminals[name][j])
                       for i, j in _mst(terminals[name])] for name in order}
    h_edges: dict[str, np.ndarray] = {}
    v_edges: dict[str, np.ndarray] = {}
    seg_routes: dict[str, list] = {}
    empty = np.zeros(0, dtype=np.int64)

    def commit(name):
        hs = [e for sh, _ in seg_routes[name] for e in sh]
        vs = [e for _, sv in seg_routes[name] for e in sv]
        h = np.unique(np.asarray(hs, dtype=np.int64)) if hs else empty
        v = np.unique(np.asarray(vs, dtype=np.int64)) if vs else empty
        h_edges[name], v_edges[name] = h, v
        router.add(h, v, 1)

    for name in order:
        seg_routes[name] = [tuple(map(list, router.pattern(a, b)))
                            for a, b in segments[name]]
        commit(name)
    pattern_done = time.monotonic()

    history = []
    iterations = 0
    best = None
    stalled = 0
    stop_reason = "max_iterations"
    for iteration in range(max_iterations):
        over_h = np.maximum(0.0, router.usage_h - grid.cap_h)
        over_v = np.maximum(0.0, router.usage_v - grid.cap_v)
        total = float(over_h.sum() + over_v.sum())
        entry = {"iteration": iteration, "overflow": total,
                 "max_overflow": float(max(over_h.max(initial=0), over_v.max(initial=0))),
                 "elapsed": time.monotonic() - started}
        history.append(entry)
        if total == 0:
            stop_reason = "converged"
            break
        if best is None or total < best:
            best, stalled = total, 0
        else:
            stalled += 1
            if stalled >= stall_iterations:
                stop_reason = "stalled"
                break
        if max_seconds is not None and time.monotonic() - started > max_seconds:
            stop_reason = "time"
            break
        iterations += 1
        router.hist_h += history_factor * over_h
        router.hist_v += history_factor * over_v
        hot_h = set(np.flatnonzero(over_h.reshape(-1) > 0).tolist())
        hot_v = set(np.flatnonzero(over_v.reshape(-1) > 0).tolist())
        margin = maze_margin + iteration
        rerouted = 0
        for name in order:
            if not (any(e in hot_h for e in h_edges[name].tolist())
                    or any(e in hot_v for e in v_edges[name].tolist())):
                continue
            router.add(h_edges[name], v_edges[name], -1)
            routes = seg_routes[name]
            for k, (a, b) in enumerate(segments[name]):
                sh, sv = routes[k]
                if any(e in hot_h for e in sh) or any(e in hot_v for e in sv):
                    routes[k] = tuple(map(list, router.maze(a, b, margin)))
                    rerouted += 1
            commit(name)
        entry["rerouted_segments"] = rerouted
        if reporter is not None:
            reporter(dict(entry))
        router.pf *= present_growth

    over_h = np.maximum(0.0, router.usage_h - grid.cap_h)
    over_v = np.maximum(0.0, router.usage_v - grid.cap_v)
    cells: dict[str, frozenset] = {}
    ny = grid.ny
    for name in order:
        touched = set(terminals[name])
        for flat in h_edges[name].tolist():
            i, j = divmod(flat, ny)
            touched.update(((i, j), (i + 1, j)))
        for flat in v_edges[name].tolist():
            i, j = divmod(flat, ny - 1)
            touched.update(((i, j), (i, j + 1)))
        cells[name] = frozenset(touched)
    finished = time.monotonic()
    stats = {
        "gcell_dbu": [grid.gx, grid.gy],
        "gcells": [grid.nx, grid.ny],
        "nets": len(order),
        "segments": sum(len(s) for s in segments.values()),
        "iterations": iterations,
        "stop": stop_reason,
        "overflow": float(over_h.sum() + over_v.sum()),
        "overflowed_edges": int((over_h > 0).sum() + (over_v > 0).sum()),
        "max_overflow": float(max(over_h.max(initial=0), over_v.max(initial=0))),
        "wirelength_gcells": int(sum(h_edges[n].size + v_edges[n].size for n in order)),
        "history": history,
        "seconds": {"pattern": pattern_done - started,
                    "negotiate": finished - pattern_done,
                    "total": finished - started},
    }
    return GlobalRoute(grid, h_edges, v_edges, cells, router.usage_h,
                       router.usage_v, stats)


__all__ = ["GCellGrid", "Corridor", "GlobalRoute", "build_grid", "global_route",
           "layer_free_tracks"]
