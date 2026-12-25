"""Analytic global placement, row legalization and detailed placement.

The flow is the usual quadratic one (SimPL-style):

1. **Global placement.**  Bound-to-bound (B2B) quadratic wirelength in x and
   y, solved with Jacobi-preconditioned conjugate gradients.  Boundary ports
   are fixed anchors.  Each iteration alternates a *lower bound* (the
   quadratic optimum, pulled toward the last spread solution by pseudo-nets
   whose weight grows) with an *upper bound* (that solution spread to the
   target density by recursive area bisection, which keeps relative order).
2. **Legalization.**  Abacus: cells in x order, each tried in nearby rows,
   rows kept as clusters collapsed at their least-squares position, then
   snapped to whole sites.
3. **Detailed placement.**  Windowed reordering in each row and adjacent
   swaps, accepted only when exact HPWL of the affected nets drops.

Everything is numpy; there is no scipy dependency.  Results are
deterministic for a given seed.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from itertools import permutations

import numpy as np

from .geometry import origin_for_corner
from .model import PlacedCell, Placement


@dataclass
class _Problem:
    names: list[str]
    widths: np.ndarray          # DBU
    height: int
    # Pin incidence, CSR over nets: node >= 0 movable cell, node < 0 fixed.
    net_ptr: np.ndarray
    pin_node: np.ndarray
    fixed_x: np.ndarray         # indexed by -node-1
    fixed_y: np.ndarray
    rows_y: np.ndarray          # lower-left y of each row
    rows_x0: np.ndarray
    rows_x1: np.ndarray
    rows: tuple
    site: int
    core: tuple[float, float, float, float]


def _problem(placement: Placement, max_degree: int, edge_sites: int = 0) -> _Problem:
    names = [p.cell.name for p in placement.cells]
    index = {name: i for i, name in enumerate(names)}
    widths = np.array([p.cell.width for p in placement.cells], dtype=float)
    pins = {pin["name"]: (pin["x"], pin["y"]) for pin in placement.pins}
    fixed_x, fixed_y, fixed_index = [], [], {}
    ptr, nodes = [0], []
    for net in placement.nets:
        terms = []
        for cell, pin in net["connections"]:
            if cell == "PIN":
                if pin not in pins:
                    continue
                if pin not in fixed_index:
                    fixed_index[pin] = -len(fixed_x) - 1
                    fixed_x.append(pins[pin][0])
                    fixed_y.append(pins[pin][1])
                terms.append(fixed_index[pin])
            else:
                terms.append(index[cell])
        # A cell with several pins on one net is one node for wirelength.
        terms = list(dict.fromkeys(terms))
        if len(terms) < 2 or len(terms) > max_degree:
            continue
        nodes.extend(terms)
        ptr.append(len(nodes))
    rows = tuple(sorted(placement.rows, key=lambda r: r.y))
    sw = placement.site_width
    # Leave ``edge_sites`` empty sites at both row ends when the row has room:
    # boundary ports on the left/right die edges need space to via up and
    # escape, and a cell flush against the halo walls them off.
    rows_x0 = np.array([r.x for r in rows], dtype=float)
    rows_x1 = np.array([r.x + r.count * sw for r in rows], dtype=float)
    if edge_sites:
        area = float(np.sum(widths))
        room = float(np.sum(rows_x1 - rows_x0))
        keep = min(edge_sites, int(max(0.0, room - area / 0.9) / (2 * sw * max(1, len(rows)))))
        # Never shrink a row below the widest cell (a 12-site xor2 in a
        # 19-site half_adder row would fit nowhere).
        widest = float(np.max(widths)) if len(widths) else 0.0
        narrowest = float(np.min(rows_x1 - rows_x0)) if len(rows) else 0.0
        keep = max(0, min(keep, int((narrowest - widest) // (2 * sw))))
        rows_x0 = rows_x0 + keep * sw
        rows_x1 = rows_x1 - keep * sw
    rows_y = np.array([r.y for r in rows], dtype=float)
    core = (float(rows_x0.min()), float(rows_y.min()),
            float(rows_x1.max()), float(rows_y.max() + placement.site_height))
    return _Problem(names, widths, placement.site_height, np.array(ptr, dtype=np.int64),
                    np.array(nodes, dtype=np.int64), np.array(fixed_x, dtype=float),
                    np.array(fixed_y, dtype=float), rows_y, rows_x0, rows_x1, rows,
                    sw, core)


def _hpwl(problem: _Problem, x: np.ndarray, y: np.ndarray) -> float:
    """Centre HPWL in DBU over the nets the model keeps."""
    px, py = _pin_coords(problem, x, y)
    starts = problem.net_ptr[:-1]
    if not len(starts):
        return 0.0
    return float((np.maximum.reduceat(px, starts) - np.minimum.reduceat(px, starts)).sum()
                 + (np.maximum.reduceat(py, starts) - np.minimum.reduceat(py, starts)).sum())


def _pin_coords(problem, x, y):
    node = problem.pin_node
    movable = node >= 0
    px = np.where(movable, x[np.where(movable, node, 0)], problem.fixed_x[np.where(movable, 0, -node - 1)])
    py = np.where(movable, y[np.where(movable, node, 0)], problem.fixed_y[np.where(movable, 0, -node - 1)])
    return px, py


def _b2b_system(problem, coord, fixed_coord, n):
    """Bound-to-bound model linearized at ``coord``: (diag, rows, cols, vals, rhs)."""
    node = problem.pin_node
    ptr = problem.net_ptr
    degree = np.diff(ptr)
    net_of_pin = np.repeat(np.arange(len(degree)), degree)
    movable = node >= 0
    pos = np.where(movable, coord[np.where(movable, node, 0)],
                   fixed_coord[np.where(movable, 0, -node - 1)])
    order = np.lexsort((pos, net_of_pin))
    lo = order[ptr[:-1]]           # pin index of each net's lower bound
    hi = order[ptr[1:] - 1]
    pin_lo = lo[net_of_pin]
    pin_hi = hi[net_of_pin]
    k = np.arange(len(node))
    # Edges: every pin to lo and to hi (skipping self), plus lo-hi once.
    a = np.concatenate([k[k != pin_lo], k[(k != pin_hi) & (k != pin_lo)]])
    b = np.concatenate([pin_lo[k != pin_lo], pin_hi[(k != pin_hi) & (k != pin_lo)]])
    p = degree[net_of_pin[a]].astype(float)
    dist = np.maximum(np.abs(pos[a] - pos[b]), problem.site)
    w = 2.0 / ((p - 1.0) * dist)
    na, nb = node[a], node[b]
    diag = np.zeros(n)
    rhs = np.zeros(n)
    both = (na >= 0) & (nb >= 0)
    np.add.at(diag, na[na >= 0], w[na >= 0])
    np.add.at(diag, nb[nb >= 0], w[nb >= 0])
    only_a = (na >= 0) & (nb < 0)
    only_b = (nb >= 0) & (na < 0)
    np.add.at(rhs, na[only_a], w[only_a] * fixed_coord[-nb[only_a] - 1])
    np.add.at(rhs, nb[only_b], w[only_b] * fixed_coord[-na[only_b] - 1])
    rows = np.concatenate([na[both], nb[both]])
    cols = np.concatenate([nb[both], na[both]])
    vals = np.concatenate([-w[both], -w[both]])
    return diag, rows, cols, vals, rhs


def _pcg(diag, rows, cols, vals, rhs, x0, *, tol=1e-6, max_iter=200):
    n = len(diag)

    def matvec(v):
        return diag * v + np.bincount(rows, weights=vals * v[cols], minlength=n)

    inv = 1.0 / np.maximum(diag, 1e-30)
    x = x0.copy()
    r = rhs - matvec(x)
    z = inv * r
    p = z.copy()
    rz = r @ z
    norm = math.sqrt(rhs @ rhs) or 1.0
    for _ in range(max_iter):
        if math.sqrt(r @ r) <= tol * norm:
            break
        ap = matvec(p)
        alpha = rz / max(p @ ap, 1e-300)
        x += alpha * p
        r -= alpha * ap
        z = inv * r
        rz_new = r @ z
        p = z + (rz_new / max(rz, 1e-300)) * p
        rz = rz_new
    return x


def _solve(problem, x, y, anchor_x, anchor_y, anchor_weight):
    n = len(x)
    out = []
    for coord, fixed, anchor in ((x, problem.fixed_x, anchor_x), (y, problem.fixed_y, anchor_y)):
        diag, rows, cols, vals, rhs = _b2b_system(problem, coord, fixed, n)
        if anchor is not None:
            diag = diag + anchor_weight
            rhs = rhs + anchor_weight * anchor
        # A cell on no modelled net has no equation; keep it where it is.
        lonely = diag <= 0
        diag = np.where(lonely, 1.0, diag)
        rhs = np.where(lonely, coord, rhs)
        out.append(_pcg(diag, rows, cols, vals, rhs, coord))
    return out


def _spread(problem, x, y, density, leaf=6):
    """Spread cells to ``density`` by recursive area bisection (keeps order)."""
    area = problem.widths * problem.height
    sx, sy = x.copy(), y.copy()
    x0, y0, x1, y1 = problem.core
    stack = [(np.arange(len(x)), x0, y0, x1, y1)]
    while stack:
        cells, rx0, ry0, rx1, ry1 = stack.pop()
        if not len(cells):
            continue
        w, h = rx1 - rx0, ry1 - ry0
        if len(cells) <= leaf or (w <= problem.site * 4 and h <= problem.height * 2):
            # Leaf: scale the cells' relative positions into the region.
            for coord, lo, hi in ((sx, rx0, rx1), (sy, ry0, ry1)):
                vals = coord[cells]
                order = np.argsort(vals, kind="stable")
                ranks = np.empty(len(cells))
                ranks[order] = (np.arange(len(cells)) + 0.5) / len(cells)
                coord[cells] = lo + ranks * (hi - lo)
            continue
        coord = sx if w >= h else sy
        order = cells[np.argsort(coord[cells], kind="stable")]
        cumulative = np.cumsum(area[order])
        half = np.searchsorted(cumulative, cumulative[-1] / 2.0)
        half = int(min(max(half, 1), len(order) - 1))
        left, right = order[:half], order[half:]
        fraction = cumulative[half - 1] / cumulative[-1]
        if w >= h:
            cut = rx0 + w * fraction
            stack.append((left, rx0, ry0, cut, ry1))
            stack.append((right, cut, ry0, rx1, ry1))
        else:
            cut = ry0 + h * fraction
            stack.append((left, rx0, ry0, rx1, cut))
            stack.append((right, rx0, cut, rx1, ry1))
    return sx, sy


def global_place(problem: _Problem, *, seed: int = 0, iterations: int = 40,
                 density: float = 1.0, reporter=None) -> tuple[np.ndarray, np.ndarray]:
    """Return cell-centre coordinates (DBU) from B2B + bisection spreading."""
    n = len(problem.names)
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = problem.core
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    x = cx + rng.uniform(-1, 1, n) * (x1 - x0) * 0.01
    y = cy + rng.uniform(-1, 1, n) * (y1 - y0) * 0.01
    for _ in range(5):
        x, y = _solve(problem, x, y, None, None, 0.0)
    best = None
    ux, uy = _spread(problem, x, y, density)
    for iteration in range(iterations):
        # Pseudo-net weight grows so the lower bound converges to the spread one.
        weight = 0.01 * (1.0 + iteration) / max(problem.site, 1) * 2.0
        x, y = _solve(problem, x, y, ux, uy, weight)
        ux, uy = _spread(problem, x, y, density)
        lower, upper = _hpwl(problem, x, y), _hpwl(problem, ux, uy)
        if reporter is not None:
            reporter({"iteration": iteration, "lower_hpwl_um": lower / 2000,
                      "upper_hpwl_um": upper / 2000})
        if best is None or upper < best[0]:
            best = (upper, ux.copy(), uy.copy())
        if upper - lower <= 0.05 * upper and iteration >= 5:
            break
    return best[1], best[2]


def legalize(problem: _Problem, x: np.ndarray, y: np.ndarray, *, window: int = 3):
    """Abacus legalization; returns (row index, left x) per cell."""
    n = len(x)
    sw = problem.site
    widths = problem.widths
    left_target = x - widths / 2
    row_of = np.full(n, -1)
    nrows = len(problem.rows)
    # Each row: list of clusters [x, e, q, w, cells]
    clusters: list[list[list]] = [[] for _ in range(nrows)]
    used = np.zeros(nrows)
    capacity = problem.rows_x1 - problem.rows_x0
    order = np.argsort(left_target, kind="stable")
    row_centres = problem.rows_y + problem.height / 2

    def trial(r, cell):
        """Final left x of ``cell`` if appended to row ``r`` (no mutation)."""
        lo, hi = problem.rows_x0[r], problem.rows_x1[r]
        width = widths[cell]
        if used[r] + width > capacity[r]:
            return None
        e, q, w = 1.0, min(max(left_target[cell], lo), hi - width), width
        position = q
        row = clusters[r]
        idx = len(row) - 1
        while idx >= 0 and row[idx][0] + row[idx][3] > position:
            cx, ce, cq, cw, _ = row[idx]
            q = cq + q - e * cw
            e = ce + e
            w = cw + w
            position = min(max(q / e, lo), hi - w)
            idx -= 1
        return position + (w - width)

    def commit(r, cell):
        lo, hi = problem.rows_x0[r], problem.rows_x1[r]
        width = widths[cell]
        target = min(max(left_target[cell], lo), hi - width)
        row = clusters[r]
        row.append([target, 1.0, target, width, [cell]])
        while True:
            last = row[-1]
            last[0] = min(max(last[2] / last[1], lo), hi - last[3])
            if len(row) >= 2 and row[-2][0] + row[-2][3] > last[0]:
                prev = row[-2]
                prev[2] = prev[2] + last[2] - last[1] * prev[3]
                prev[1] += last[1]
                prev[3] += last[3]
                prev[4].extend(last[4])
                row.pop()
                continue
            break
        used[r] += width
        row_of[cell] = r

    for cell in order:
        r0 = int(np.argmin(np.abs(row_centres - y[cell])))
        best = None
        span = window
        while best is None:
            for r in range(max(0, r0 - span), min(nrows, r0 + span + 1)):
                position = trial(r, cell)
                if position is None:
                    continue
                cost = abs(position - left_target[cell]) + abs(row_centres[r] - y[cell])
                if best is None or cost < best[0]:
                    best = (cost, r)
            if best is None and span > nrows:
                raise ValueError("legalization: no row has room for a cell")
            span *= 2
        commit(best[1], cell)
    # Snap clusters to whole sites inside each row.
    lefts = np.zeros(n)
    for r, row in enumerate(clusters):
        lo, hi = problem.rows_x0[r], problem.rows_x1[r]
        cursor = lo
        for cx, _, _, cw, cells in row:
            start = lo + round((cx - lo) / sw) * sw
            start = max(start, cursor)
            start = min(start, hi - cw)
            offset = start
            for cell in cells:
                lefts[cell] = offset
                offset += widths[cell]
            cursor = offset
        if cursor > hi + 1e-6:
            raise ValueError("legalization overflowed a row")
    # Clusters are left-packed in order; a later clamp may overlap an earlier
    # one only if the row is over capacity, which ``used`` already excludes.
    return row_of, lefts


def _incident(problem):
    degree = np.diff(problem.net_ptr)
    net_of_pin = np.repeat(np.arange(len(degree)), degree)
    incident = [[] for _ in problem.names]
    for pin, node in enumerate(problem.pin_node):
        if node >= 0:
            incident[node].append(int(net_of_pin[pin]))
    return [sorted(set(v)) for v in incident]


def detailed(problem, row_of, lefts, *, passes=2, window=3, deadline=None):
    """In-row window reordering; accepts only exact HPWL improvements."""
    widths = problem.widths
    x = lefts + widths / 2
    y = problem.rows_y[row_of] + problem.height / 2
    incident = _incident(problem)
    ptr, node = problem.net_ptr, problem.pin_node
    net_cells = [node[ptr[i]:ptr[i + 1]] for i in range(len(ptr) - 1)]

    def net_cost(nets):
        total = 0.0
        for ni in nets:
            terms = net_cells[ni]
            xs = [x[t] if t >= 0 else problem.fixed_x[-t - 1] for t in terms]
            ys = [y[t] if t >= 0 else problem.fixed_y[-t - 1] for t in terms]
            total += max(xs) - min(xs) + max(ys) - min(ys)
        return total

    by_row = [[] for _ in problem.rows]
    for cell in np.argsort(lefts, kind="stable"):
        by_row[row_of[cell]].append(int(cell))
    improved = 0
    for _ in range(passes):
        for r, cells in enumerate(by_row):
            for start in range(0, max(0, len(cells) - window + 1)):
                if deadline is not None and time.monotonic() > deadline:
                    return lefts, improved
                group = cells[start:start + window]
                base = lefts[group[0]]
                nets = sorted({ni for c in group for ni in incident[c]})
                if not nets:
                    continue
                old_x = x[group].copy()
                before = net_cost(nets)
                best = (before, None)
                for perm in permutations(group):
                    if perm == tuple(group):
                        continue
                    offset = base
                    for c in perm:
                        x[c] = offset + widths[c] / 2
                        offset += widths[c]
                    cost = net_cost(nets)
                    if cost < best[0] - 1e-6:
                        best = (cost, perm)
                if best[1] is None:
                    x[group] = old_x
                    continue
                offset = base
                for c in best[1]:
                    x[c] = offset + widths[c] / 2
                    lefts[c] = offset
                    offset += widths[c]
                cells[start:start + window] = list(best[1])
                improved += 1
    return lefts, improved


def analytic_cells(placement: Placement, *, seed: int = 0, density: float = 1.0,
                   iterations: int = 40, detail_passes: int = 2,
                   max_degree: int = 64, detail_seconds: float | None = 300.0,
                   edge_sites: int = 4,
                   reporter=None) -> tuple[tuple[PlacedCell, ...], dict]:
    """Place ``placement``'s cells analytically on its own rows and die."""
    started = time.monotonic()
    problem = _problem(placement, max_degree, edge_sites)
    x, y = global_place(problem, seed=seed, iterations=iterations,
                        density=density, reporter=reporter)
    global_seconds = time.monotonic() - started
    # The empty halo at each row end is a preference.  When whole cells no
    # longer pack into the narrowed rows (mux_tree: 8-site cells in 18-site
    # rows), give the halo back a site at a time, down to none.
    while True:
        try:
            row_of, lefts = legalize(problem, x, y)
            break
        except ValueError as error:
            halo = int(round((problem.rows_x0[0] - problem.rows[0].x) / problem.site)) \
                if problem.rows else 0
            if "no row has room" not in str(error) or halo <= 0:
                raise
            problem = _problem(placement, max_degree, halo - 1)
    legal_seconds = time.monotonic() - started - global_seconds
    centre_x = lefts + problem.widths / 2
    centre_y = problem.rows_y[row_of] + problem.height / 2
    legal_hpwl = _hpwl(problem, centre_x, centre_y)
    deadline = None if detail_seconds is None else time.monotonic() + detail_seconds
    lefts, swaps = detailed(problem, row_of, lefts, passes=detail_passes, deadline=deadline)
    final_hpwl = _hpwl(problem, lefts + problem.widths / 2, centre_y)
    by_name = {p.cell.name: p for p in placement.cells}
    placed = []
    sw = problem.site
    for i, name in enumerate(problem.names):
        cell = by_name[name].cell
        row = problem.rows[row_of[i]]
        left = int(round(lefts[i]))
        left = row.x + ((left - row.x) // sw) * sw
        origin = origin_for_corner(left, row.y, cell.width, cell.height, row.orientation)
        placed.append(PlacedCell(cell, *origin, row.orientation))
    stats = {
        "algorithm": "b2b-quadratic+bisection-spread+abacus+window-reorder",
        "modelled_nets": len(problem.net_ptr) - 1,
        "max_degree": max_degree,
        "edge_sites": int(round((problem.rows_x0[0] - problem.rows[0].x) / sw)) if problem.rows else 0,
        "global_hpwl_um": _hpwl(problem, x, y) / 2000,
        "legal_hpwl_um": legal_hpwl / 2000,
        "detailed_hpwl_um": final_hpwl / 2000,
        "detail_moves": swaps,
        "seconds": {"global": round(global_seconds, 3), "legalize": round(legal_seconds, 3),
                    "total": round(time.monotonic() - started, 3)},
    }
    return tuple(sorted(placed, key=lambda p: p.cell.name)), stats
