"""Deterministic, pure-Python + numpy design-rule checking for pijl-silicon.

Geometry is represented on a nanometre integer grid.  A layer is an iterable of
integer axis-aligned rectangles ``(x0, y0, x1, y1)``.  Rectangle and Manhattan
polygon edges are checked directly in numpy: no shapely / KLayout dependency.
The public ``check`` API accepts ``{layer_name: rectangles}`` and returns JSON
serialisable diagnostics with stable ordering.

Rule decks use pijl-silicon's readable text format (also JSON-compatible)::

    rule M1.1 width metal1 230
    rule M1.2 spacing metal1 metal1 230 touching_ok
    rule M1.3 area metal1 144400 230
    rule V1.3 surround v1 metal1 60 40
    rule M1.2 spacing metal1 metal1 230 touching_illegal allm1

Distances are in nanometres in the deck.  Values are converted from Magic in
the deck generator; the checker itself does not read PDK files.
"""
from __future__ import annotations

from collections import UserDict
from dataclasses import dataclass, field
import json
import math
import shlex
from typing import Any, Iterable, Mapping, Sequence

import numpy as np


class DrcLayerMapping(UserDict[str, Any]):
    """Canonical layer mapping plus an auxiliary area-diagnostic tile view."""

    def __init__(self, *args: Any, area_tiles: Mapping[str, Any] | None = None,
                 paint_tiles: Mapping[str, Mapping[str, Any]] | None = None,
                 **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        auxiliary = dict(area_tiles or {})
        transported: dict[str, dict[str, Any]] = {}
        prefix = "__spacing_paint_tiles__:"
        for key in tuple(auxiliary):
            if not key.startswith(prefix):
                continue
            selector, name = json.loads(key[len(prefix):])
            transported.setdefault(selector, {})[name] = auxiliary.pop(key)
        self.area_tiles = auxiliary
        self.paint_tiles = {selector: {name: parse_rects(rects) for name, rects in tiles.items()}
                            for selector, tiles in {**transported, **(paint_tiles or {})}.items()}


@dataclass(frozen=True)
class Rule:
    """One DRC rule; fields are intentionally small and text-serialisable."""

    name: str
    kind: str
    layers: tuple[str, ...] = ()
    value: int = 0
    value2: int = 0
    qualifier: str = ""
    message: str = ""
    selectors: tuple[str, ...] = ()
    # Magic exception/exemption scope; the property is also a geometry
    # selector, retained explicitly in both text and JSON decks.
    scope: tuple[str, str] = ("", "")
    mask_hint_regions: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "layers": list(self.layers),
            "value": self.value,
            "value2": self.value2,
            "qualifier": self.qualifier,
            "message": self.message,
            "selectors": list(self.selectors),
            "scope": list(self.scope),
            "mask_hint_regions": list(self.mask_hint_regions),
        }


@dataclass
class Deck:
    """A validated collection of rules with a stable name."""

    name: str
    rules: list[Rule] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "rules": [r.as_dict() for r in self.rules]}

    @classmethod
    def from_dict(cls, obj: Mapping[str, Any]) -> "Deck":
        return cls(
            name=str(obj.get("name", "")),
            rules=[
                Rule(
                    name=str(r["name"]),
                    kind=str(r["kind"]),
                    layers=tuple(r.get("layers", ())),
                    value=int(r.get("value", 0)),
                    value2=int(r.get("value2", 0)),
                    qualifier=str(r.get("qualifier", "")),
                    message=str(r.get("message", "")),
                    selectors=tuple(r.get("selectors", ())),
                    scope=tuple(r.get("scope", ("", ""))),
                    mask_hint_regions=tuple(r.get("mask_hint_regions", ())),
                )
                for r in obj.get("rules", ())
            ],
        )


def parse_rects(value: Any) -> np.ndarray:
    """Return an ``(N, 4)`` int64 rectangle array, dropping empty shapes."""
    a = np.asarray(value, dtype=np.int64)
    if a.size == 0:
        return np.empty((0, 4), dtype=np.int64)
    if a.ndim == 1 and a.size == 4:
        a = a.reshape(1, 4)
    if a.ndim != 2 or a.shape[1] != 4:
        raise ValueError("rectangles must have shape (N, 4) in nm")
    # Normalise reversed corners, then discard zero-area shapes.
    x0 = np.minimum(a[:, 0], a[:, 2])
    x1 = np.maximum(a[:, 0], a[:, 2])
    y0 = np.minimum(a[:, 1], a[:, 3])
    y1 = np.maximum(a[:, 1], a[:, 3])
    out = np.column_stack((x0, y0, x1, y1)).astype(np.int64, copy=False)
    keep = (out[:, 2] > out[:, 0]) & (out[:, 3] > out[:, 1])
    return out[keep]


def rectangles_from_polygons(polygons: Any) -> np.ndarray:
    """Orthogonal polygon rectangles -> rectangles.

    The input is a sequence of ``(layer, polygon)`` or a mapping layer ->
    polygons.  A polygon is an Nx2 vertex array.  Manhattan polygons are
    decomposed by the horizontal scanline strip method; non-Manhattan edges
    are rejected rather than silently rasterised.  This keeps the checker
    useful before the stage-0 GDS reader exists and is exact for the cell /
    layout geometry used by the PDKs.
    """
    result: list[tuple[str, tuple[int, int, int, int]]] = []

    def consume(layer: str, poly: Any) -> None:
        p = np.asarray(poly, dtype=np.int64)
        if p.size == 0:
            return
        if p.ndim == 2 and p.shape[1] == 4 and p.shape[0] == 1:
            result.append((layer, tuple(int(x) for x in p[0])))
            return
        if p.ndim != 2 or p.shape[1] != 2:
            raise ValueError("polygon must have shape (N, 2)")
        # Remove repeated closing vertex and consecutive duplicate vertices.
        if len(p) > 1 and np.array_equal(p[0], p[-1]):
            p = p[:-1]
        if len(p) == 0:
            return
        nxt = np.roll(p, -1, axis=0)
        dx = nxt[:, 0] - p[:, 0]
        dy = nxt[:, 1] - p[:, 1]
        if np.any((dx != 0) & (dy != 0)):
            raise ValueError("non-Manhattan polygon edge (nm integer grid required)")
        ys = np.unique(p[:, 1])
        for ya, yb in zip(ys[:-1], ys[1:]):
            if yb <= ya:
                continue
            # Horizontal edges at strip boundaries define crossings.  Use the
            # midpoint y to make the crossing selection unambiguous.
            ym = yb  # half-open strips [ya, yb)
            xs: list[int] = []
            for i in range(len(p)):
                x1, y1 = int(p[i, 0]), int(p[i, 1])
                x2, y2 = int(nxt[i, 0]), int(nxt[i, 1])
                if x1 == x2 and min(y1, y2) <= ya and max(y1, y2) >= yb:
                    xs.append(x1)
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                if xs[i + 1] > xs[i]:
                    result.append((layer, (xs[i], int(ya), xs[i + 1], int(yb))))

    if isinstance(polygons, Mapping):
        for layer, polys in polygons.items():
            # A mapping value can be a single Nx2 polygon or a list of them.
            arr = np.asarray(polys) if not isinstance(polys, (list, tuple)) else polys
            if len(arr) and isinstance(arr[0], (list, tuple, np.ndarray)):
                first = np.asarray(arr[0])
                if first.ndim == 2 and first.shape[1] == 2:
                    for poly in arr:
                        consume(str(layer), poly)
                else:
                    consume(str(layer), arr)
            else:
                consume(str(layer), arr)
    else:
        for item in polygons:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                raise ValueError("expected iterable of (layer, polygon)")
            consume(str(item[0]), item[1])
    if not result:
        return np.empty((0, 4), dtype=np.int64)
    return parse_rects([r for _, r in result])


def _components(rects: np.ndarray) -> list[np.ndarray]:
    """Connected components under edge/point contact (exact 4-connectivity)."""
    r = parse_rects(rects)
    n = len(r)
    if n == 0:
        return []
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    # Rectangles that touch/overlap belong to the same drawn shape.  Sweep by
    # x to keep this cheap on standard-cell geometry while remaining exact.
    order = np.argsort(r[:, 0], kind="stable")
    for oi, i in enumerate(order):
        for j in order[oi + 1:]:
            if r[j, 0] > r[i, 2]:
                break
            if r[i, 1] <= r[j, 3] and r[j, 1] <= r[i, 3]:
                ri, rj = find(int(i)), find(int(j))
                if ri != rj:
                    parent[rj] = ri
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return [r[idx] for idx in groups.values()]



def _outside_cross_layer_paint(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Remove A tiles whose interiors overlap B for ``touching_ok``.

    Magic's predicate is area-overlap based.  This matters for an active
    contact residue enclosed by LI: the LI has no hole boundary at the cut,
    so comparing only boundary segments can invent a positive distance to
    the far-away outside edge.  Disjoint edge/corner contact remains in the
    normal zero-distance handling in :func:`check_spacing`.
    """
    a, b = parse_rects(a), parse_rects(b)
    if not len(a) or not len(b):
        return a
    keep: list[int] = []
    for i, ar in enumerate(a):
        overlap = ((b[:, 0] < ar[2]) & (b[:, 2] > ar[0])
                   & (b[:, 1] < ar[3]) & (b[:, 3] > ar[1]))
        if not np.any(overlap):
            keep.append(i)
    return a[keep]


def _shape_geometry(rects: np.ndarray) -> dict[str, Any]:
    """Return exact rectangles, bbox, area and union boundary edges.

    Boundary construction uses occupancy on the finite coordinate grid, not
    cancellation of paired stripe edges.  This is stable for all merger
    orientations and retains concave/L-shaped boundaries exactly.
    """
    r = parse_rects(rects)
    if len(r) == 0:
        return {"rects": r, "bbox": None, "area": 0, "edges": np.empty((0, 5), dtype=np.int64)}
    merged = _merge_layer(r)
    area = int(np.sum((merged[:, 2] - merged[:, 0]) * (merged[:, 3] - merged[:, 1])))
    bbox = tuple(int(v) for v in (merged[:, 0].min(), merged[:, 1].min(),
                                  merged[:, 2].max(), merged[:, 3].max()))
    xs = sorted(set(int(v) for v in np.concatenate((merged[:, 0], merged[:, 2]))))
    ys = sorted(set(int(v) for v in np.concatenate((merged[:, 1], merged[:, 3]))))
    occupied: set[tuple[int, int]] = set()
    for i, (xa, xb) in enumerate(zip(xs[:-1], xs[1:])):
        for j, (ya, yb) in enumerate(zip(ys[:-1], ys[1:])):
            if _point_covered(merged, (xa + xb) / 2, (ya + yb) / 2):
                occupied.add((i, j))
    edges = []
    for i, j in occupied:
        x0, x1, y0, y1 = xs[i], xs[i + 1], ys[j], ys[j + 1]
        if (i, j - 1) not in occupied:
            edges.append((x0, y0, x1, y0, 0))
        if (i, j + 1) not in occupied:
            edges.append((x1, y1, x0, y1, 0))
        if (i - 1, j) not in occupied:
            edges.append((x0, y1, x0, y0, 1))
        if (i + 1, j) not in occupied:
            edges.append((x1, y0, x1, y1, 1))
    edges_array = np.asarray(edges, dtype=np.int64) if edges else np.empty((0, 5), dtype=np.int64)
    return {"rects": merged, "bbox": bbox, "area": area, "edges": edges_array}
    edges = []
    for i, j in occupied:
        x0, x1, y0, y1 = xs[i], xs[i + 1], ys[j], ys[j + 1]
        if (i, j - 1) not in occupied:
            edges.append((x0, y0, x1, y0, 0))
        if (i, j + 1) not in occupied:
            edges.append((x1, y1, x0, y1, 0))
        if (i - 1, j) not in occupied:
            edges.append((x0, y1, x0, y0, 1))
        if (i + 1, j) not in occupied:
            edges.append((x1, y0, x1, y1, 1))
    edges_array = np.asarray(edges, dtype=np.int64) if edges else np.empty((0, 5), dtype=np.int64)
    return {"rects": merged, "bbox": bbox, "area": area, "edges": edges_array}

def _merge_layer(rects: np.ndarray) -> np.ndarray:
    """Exact disjoint stripe decomposition of a rectangle collection."""
    if len(rects) == 0:
        return np.empty((0, 4), dtype=np.int64)
    r = parse_rects(rects)
    xs = np.unique(np.concatenate((r[:, 0], r[:, 2])))
    ys = np.unique(np.concatenate((r[:, 1], r[:, 3])))
    if len(xs) < 2 or len(ys) < 2:
        return r
    pieces: list[tuple[int, int, int, int]] = []
    for yi in range(len(ys) - 1):
        y0, y1 = int(ys[yi]), int(ys[yi + 1])
        active = r[(r[:, 1] <= y0) & (r[:, 3] >= y1)]
        if len(active) == 0:
            continue
        xs_for_y = np.unique(np.concatenate((active[:, 0], active[:, 2])))
        intervals = []
        for xi in range(len(xs_for_y) - 1):
            xa, xb = int(xs_for_y[xi]), int(xs_for_y[xi + 1])
            if np.any((active[:, 0] <= xa) & (active[:, 2] >= xb)):
                if intervals and intervals[-1][1] == xa:
                    intervals[-1] = (intervals[-1][0], xb)
                else:
                    intervals.append((xa, xb))
        for xa, xb in intervals:
            pieces.append((xa, y0, xb, y1))
    out = np.asarray(pieces, dtype=np.int64)
    if len(out) < 2:
        return out
    out = out[np.lexsort((out[:, 1], out[:, 2], out[:, 0]))]
    merged: list[list[int]] = []
    for x0, y0, x1, y1 in out:
        if merged:
            p = merged[-1]
            if p[0] == x0 and p[2] == x1 and p[3] == y0:
                p[3] = int(y1)
                continue
        merged.append([int(x0), int(y0), int(x1), int(y1)])
    return np.asarray(merged, dtype=np.int64)

def _bbox(box: Sequence[int]) -> list[int]:
    return [int(v) for v in box]


def _diag(rule: Rule, box: Sequence[int], value: int | None = None,
          message: str | None = None) -> dict[str, Any]:
    v = int(rule.value if value is None else value)
    return {
        "rule": rule.name,
        "kind": rule.kind,
        "layers": list(rule.layers),
        "message": message or rule.message or f"{rule.kind} violation",
        "box": _bbox(box),
        "value": v,
        "limit": int(rule.value),
    }


def _pairs(a: np.ndarray, b: np.ndarray, same: bool) -> Iterable[tuple[int, int]]:
    """Candidate overlapping/touching-ish pairs from bounding boxes."""
    if len(a) == 0 or len(b) == 0:
        return
    for i in range(len(a)):
        if same:
            js = range(i + 1, len(b))
        else:
            js = range(len(b))
        extra = 100000000
        for j in js:
            # broad phase: cheap and exact box intersection expanded by max
            # possible spacing (26-bit nm makes this effectively unlimited but
            # still avoids all-pairs work on sparse layers).
            if a[i, 2] + extra <= b[j, 0] or b[j, 2] + extra <= a[i, 0]:
                continue
            if a[i, 3] + extra <= b[j, 1] or b[j, 3] + extra <= a[i, 1]:
                continue
            yield i, j


def _overlap_pair(a: np.ndarray, b: np.ndarray) -> tuple[int, int, int, int]:
    x0 = max(int(a[0]), int(b[0]))
    y0 = max(int(a[1]), int(b[1]))
    x1 = min(int(a[2]), int(b[2]))
    y1 = min(int(a[3]), int(b[3]))
    if x1 > x0 and y1 > y0:
        return (x0, y0, x1, y1)
    # For spacing diagonal corner, report the bridge box between nearest points.
    if x1 <= x0 and y1 <= y0:
        return (min(int(a[2]), int(b[2])), min(int(a[3]), int(b[3])),
                max(int(a[0]), int(b[0])), max(int(a[1]), int(b[1])))
    if x1 <= x0:
        return (min(int(a[2]), int(b[2])), y0,
                max(int(a[0]), int(b[0])), y1)
    return (x0, min(int(a[3]), int(b[3])), x1, max(int(a[1]), int(b[1])))


def _dist_rects(a: np.ndarray, b: np.ndarray) -> tuple[int, bool, bool]:
    """Exact Euclidean distance between rectangles and corner/contact flags."""
    dx = max(int(a[0]) - int(b[2]), int(b[0]) - int(a[2]), 0)
    dy = max(int(a[1]) - int(b[3]), int(b[1]) - int(a[3]), 0)
    touch = dx == 0 and dy == 0
    corner = dx != 0 and dy != 0
    return math.hypot(dx, dy), touch, corner


def _edge_distance(a: np.ndarray, b: np.ndarray) -> float:
    """Exact minimum Euclidean distance between Manhattan boundary segments."""
    if len(a) == 0 or len(b) == 0:
        return math.inf
    best = math.inf
    for s in a:
        for t in b:
            # perpendicular interval overlap, and axis-aligned separation
            if s[4] == 0 and t[4] == 0:
                lo, hi = max(min(s[0], s[2]), min(t[0], t[2])), min(max(s[0], s[2]), max(t[0], t[2]))
                dx = max(lo - hi, 0)
                dy = abs(int(s[1]) - int(t[1]))
            elif s[4] == 1 and t[4] == 1:
                lo, hi = max(min(s[1], s[3]), min(t[1], t[3])), min(max(s[1], s[3]), max(t[1], t[3]))
                dy = max(lo - hi, 0)
                dx = abs(int(s[0]) - int(t[0]))
            else:
                if s[4] == 1:
                    h, v = t, s
                else:
                    h, v = s, t
                # If h.x range intersects v.x and h.y lies between v.y range,
                # zero; otherwise nearest endpoint distance.
                hx0, hx1 = sorted((int(h[0]), int(h[2])))
                vy0, vy1 = sorted((int(v[1]), int(v[3])))
                if hx0 <= int(v[0]) <= hx1 and vy0 <= int(h[1]) <= vy1:
                    return 0.0
                dx = max(hx0 - int(v[0]), int(v[0]) - hx1, 0)
                dy = max(vy0 - int(h[1]), int(h[1]) - vy1, 0)
            best = min(best, math.hypot(dx, dy))
    return best

def _layer_rects(layers: Mapping[str, Any], selector: str) -> np.ndarray:
    """Resolve a deck selector against named layers or ``name:datatype`` keys.

    A bare name matches the exact name, ``name:<any>`` and an alias ending in
    ``__name`` or ``_name`` (except overly broad suffix matches).  ``*`` and
    ``suffix*``/``*prefix`` wildcards are supported.  Aliased layer groups are
    resolved by the deck translator; the checker does not hard-code a PDK.
    """
    # A GDS adapter binding is the already-resolved result of parsing the
    # complete Magic selector.  Treat it as atomic: splitting a composite key
    # and expanding its tokens again can select a different residue set (for
    # example ``*pdiff,pfet`` versus ``*pdiff``).  This check must precede the
    # comma parser below; per-token exact bindings remain the fallback for
    # callers that provide individual source layers instead.
    if selector in layers:
        return _merge_layer(parse_rects(layers[selector]))
    names = [s.strip() for s in selector.split(",") if s.strip()]
    chunks = []
    for name in names:
        # GDS geometry producers return already-resolved, complete source
        # selectors as keys.  An exact binding is authoritative: a composite
        # key such as ``*pdiff,*hvpdiff`` is not itself an hvpdiff residue and
        # must never re-enter Magic's DBTechName wildcard matching here.
        if name in layers:
            chunks.append(parse_rects(layers[name]))
            continue
        matched = False
        for key, val in layers.items():
            key_name = key.rsplit(":", 1)[0] if ":" in key else key
            base = key_name.rsplit("__", 1)[-1]
            hit = False
            if name == "*":
                hit = True
            elif name.endswith("*"):
                hit = key_name.startswith(name[:-1]) or base.startswith(name[:-1])
            elif name.startswith("*"):
                hit = key_name.endswith(name[1:]) or base.endswith(name[1:])
            elif key == name or key_name == name or base == name:
                hit = True
            elif ":" not in name and key_name == name:
                hit = True
            if hit:
                chunks.append(parse_rects(val))
                matched = True
        if not matched:
            # Strip a trailing slash suffix in deck expressions like v1/m1:
            # apply selector only to keys carrying that suffix is handled by
            # the deck translator; keep no false positive here.
            pass
    if not chunks:
        return np.empty((0, 4), dtype=np.int64)
    return _merge_layer(np.concatenate(chunks, axis=0))

def _width_deficit_tiles(rule: Rule, layer: np.ndarray) -> list[dict[str, Any]]:
    """Locate Magic width deficits on the established maximal-run scan.

    The scan decides *whether* opposing boundaries are too close, including
    the perpendicular material at an L/T join.  Its old return value was the
    source run itself; here that location is grown to the rule limit and the
    existing material is removed, leaving Magic's positive-edge error tile.
    """
    out: list[dict[str, Any]] = []
    lim = rule.value
    seen: set[tuple[tuple[int, ...], int]] = set()
    for comp in _components(layer):
        r = parse_rects(comp)
        if not len(r):
            continue
        xs = np.unique(np.concatenate((r[:, 0], r[:, 2])))
        ys = np.unique(np.concatenate((r[:, 1], r[:, 3])))
        occupied = np.zeros((len(ys) - 1, len(xs) - 1), dtype=bool)
        for j in range(len(ys) - 1):
            for i in range(len(xs) - 1):
                x = (int(xs[i]) + int(xs[i + 1])) / 2
                y = (int(ys[j]) + int(ys[j + 1])) / 2
                occupied[j, i] = bool(np.any(
                    (r[:, 0] <= x) & (r[:, 2] >= x)
                    & (r[:, 1] <= y) & (r[:, 3] >= y)))
        horizontal: dict[tuple[int, int], tuple[int, int]] = {}
        for j in range(occupied.shape[0]):
            i = 0
            while i < occupied.shape[1]:
                if not occupied[j, i]:
                    i += 1
                    continue
                start = i
                while i + 1 < occupied.shape[1] and occupied[j, i + 1]:
                    i += 1
                stop = i
                i += 1
                if int(xs[stop + 1] - xs[start]) < lim:
                    horizontal[(j, start)] = (stop, int(xs[stop + 1] - xs[start]))
        vertical: dict[tuple[int, int], tuple[int, int]] = {}
        for i in range(occupied.shape[1]):
            j = 0
            while j < occupied.shape[0]:
                if not occupied[j, i]:
                    j += 1
                    continue
                start = j
                while j + 1 < occupied.shape[0] and occupied[j + 1, i]:
                    j += 1
                stop = j
                j += 1
                if int(ys[stop + 1] - ys[start]) < lim:
                    vertical[(i, start)] = (stop, int(ys[stop + 1] - ys[start]))

        runs: list[tuple[tuple[int, int, int, int], int, str]] = []
        # Run merging consumes later entries to avoid duplicate diagnostics.
        # Iterate over the original inventory and skip entries it consumed.
        for (j, start), (stop, value) in list(horizontal.items()):
            if (j, start) not in horizontal:
                continue
            end = stop
            j2 = j + 1
            while (j2, start) in horizontal and horizontal[(j2, start)][0] == stop:
                end = horizontal.pop((j2, start))[0]
                j2 += 1
            runs.append(((int(xs[start]), int(ys[j]),
                          int(xs[end + 1]), int(ys[j2])), value, "horizontal"))
        for (i, start), (stop, value) in list(vertical.items()):
            if (i, start) not in vertical:
                continue
            end = stop
            i2 = i + 1
            while (i2, start) in vertical and vertical[(i2, start)][0] == stop:
                end = vertical.pop((i2, start))[0]
                i2 += 1
            run = (int(xs[i]), int(ys[start]), int(xs[i2]), int(ys[end + 1]))
            if not any(box == run and value == val for box, val, _ in runs):
                runs.append((run, value, "vertical"))

        for (x0, y0, x1, y1), value, axis in runs:
            if axis == "horizontal" and x1 - x0 >= y1 - y0:
                candidate = (x0, y1, x1, y1 + lim - value)
            else:
                # A tall narrow run has a right-edge deficit even when the
                # horizontal scan happened to reach it first.  Square ties
                # retain Magic's horizontal-edge error tile.
                candidate = (x1, y0, x1 + lim - value, y1)
            pieces = _subtract_layers(np.asarray([candidate], dtype=np.int64), r)
            for piece in pieces:
                key = (tuple(map(int, piece)), value)
                if key not in seen:
                    seen.add(key)
                    out.append(_diag(rule, piece, value))
    out.sort(key=lambda d: (d["box"], d["value"], d["message"]))
    return out


def check_width(rule: Rule, layer: np.ndarray) -> list[dict[str, Any]]:
    return _width_deficit_tiles(rule, layer)


def check_area(rule: Rule, layer: np.ndarray, *,
               measurement: np.ndarray | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    lim = rule.value
    auxiliary_tiles = measurement is not None
    diagnostic_rects = parse_rects(layer) if auxiliary_tiles else None
    layer = parse_rects(measurement) if auxiliary_tiles else layer
    for comp in _components(layer):
        geo = _shape_geometry(comp)
        if geo["area"] < lim:
            # Measure the connected canonical footprint.  When source paint
            # history is available, Magic paints each residue tile instead of
            # replacing those tiles with one bounding box.
            if auxiliary_tiles:
                tiles = []
                for tile in diagnostic_rects:
                    # A diagnostic belongs only to the deficient canonical
                    # component it overlaps; other passing components must
                    # not inherit this component's area value.
                    for member in comp:
                        if (int(tile[0]) < int(member[2]) and int(tile[2]) > int(member[0])
                                and int(tile[1]) < int(member[3]) and int(tile[3]) > int(member[1])):
                            tiles.append(tile)
                            break
            else:
                tiles = geo["rects"]
            out.extend(_diag(rule, tile, geo["area"]) for tile in tiles)
    return out


def _typed_strips(material: list, contacts: list) -> list[tuple[int, int, int, int]]:
    """Maximal horizontal strips of ``material`` with contact paint split out.

    Magic's corner-stitched plane keeps every tile type in maximal
    horizontal strips; a contact (for example mcon on metal1) is its own
    type, so the metal around it is cut at the contact's edges.  This is the
    canonical decomposition: per horizontal band, maximal same-type
    intervals, merged vertically where the identical interval continues.
    """
    rects = [tuple(map(int, r)) for r in material]
    if not rects:
        return []
    xs = sorted({v for r in rects for v in (r[0], r[2])}
                | {v for r in contacts for v in (int(r[0]), int(r[2]))})
    ys = sorted({v for r in rects for v in (r[1], r[3])}
                | {v for r in contacts for v in (int(r[1]), int(r[3]))})

    def covered(cx0, cy0, cx1, cy1, boxes):
        return any(b[0] <= cx0 and cx1 <= b[2] and b[1] <= cy0 and cy1 <= b[3] for b in boxes)

    open_strips: dict[tuple[int, int, int], int] = {}
    out = []
    for y0, y1 in zip(ys, ys[1:]):
        row = []
        current = None
        for x0, x1 in zip(xs, xs[1:]):
            if not covered(x0, y0, x1, y1, rects):
                kind = None
            elif covered(x0, y0, x1, y1, contacts):
                kind = "contact"
            else:
                kind = "paint"
            if current is not None and current[0] == kind and current[2] == x0:
                current = (kind, current[1], x1)
            else:
                if current is not None and current[0] is not None:
                    row.append(current)
                current = (kind, x0, x1)
        if current is not None and current[0] is not None:
            row.append(current)
        keys = {(k, a, b) for k, a, b in row}
        for key in list(open_strips):
            if key not in keys:
                out.append((key[1], open_strips.pop(key), key[2], y0))
        for key in keys:
            open_strips.setdefault(key, y0)
    for key, start in open_strips.items():
        out.append((key[1], start, key[2], ys[-1]))
    return sorted(out)


def _outline_edges(rects: list) -> list[tuple[str, int, int, int, bool, bool]]:
    """Maximal boundary edges of a rectilinear region with end convexity.

    Each edge is ``(side, fixed, lo, hi, convex_lo, convex_hi)``: ``side`` is
    the outward direction (``"L"``, ``"R"``, ``"B"``, ``"T"``), ``fixed`` the
    edge's coordinate and ``lo..hi`` its extent.  An end is convex when the
    outline turns back toward the material there (an outside corner).
    """
    xs = sorted({v for r in rects for v in (int(r[0]), int(r[2]))})
    ys = sorted({v for r in rects for v in (int(r[1]), int(r[3]))})
    xi = {v: i for i, v in enumerate(xs)}
    yi = {v: i for i, v in enumerate(ys)}
    occ = np.zeros((len(xs) + 1, len(ys) + 1), dtype=bool)  # padded by one
    for r in rects:
        occ[xi[int(r[0])] + 1:xi[int(r[2])] + 1, yi[int(r[1])] + 1:yi[int(r[3])] + 1] = True

    def cell(i, j):
        return 0 <= i < occ.shape[0] and 0 <= j < occ.shape[1] and bool(occ[i, j])

    edges = []
    # Horizontal edges: between cell rows j and j+1 (padded indices).
    for j in range(occ.shape[1] - 1):
        y = ys[j]  # boundary between padded rows j and j+1 is ys[j]
        for side, inner, outer in (("B", j + 1, j), ("T", j, j + 1)):
            i = 1
            while i < occ.shape[0]:
                if cell(i, inner) and not cell(i, outer):
                    start = i
                    while i < occ.shape[0] and cell(i, inner) and not cell(i, outer):
                        i += 1
                    lo, hi = xs[start - 1], xs[i - 1]
                    convex_lo = not cell(start - 1, inner) and not cell(start - 1, outer)
                    convex_hi = not cell(i, inner) and not cell(i, outer)
                    edges.append((side, y, lo, hi, convex_lo, convex_hi))
                else:
                    i += 1
    for i in range(occ.shape[0] - 1):
        x = xs[i]
        for side, inner, outer in (("L", i + 1, i), ("R", i, i + 1)):
            j = 1
            while j < occ.shape[1]:
                if cell(inner, j) and not cell(outer, j):
                    start = j
                    while j < occ.shape[1] and cell(inner, j) and not cell(outer, j):
                        j += 1
                    lo, hi = ys[start - 1], ys[j - 1]
                    convex_lo = not cell(inner, start - 1) and not cell(outer, start - 1)
                    convex_hi = not cell(inner, j) and not cell(outer, j)
                    edges.append((side, x, lo, hi, convex_lo, convex_hi))
                else:
                    j += 1
    return edges


def _same_shape_spacing(rule: Rule, a: np.ndarray, b: np.ndarray,
                        contacts: list) -> list[dict[str, Any]]:
    """Spacing violations inside one drawn shape (notches and slots).

    Component-pair checks never compare a shape with itself, so a narrow
    slot between two parts of the same connected metal was invisible.  Each
    maximal outline edge searches ``rule.value`` outward, extended by the
    same distance past convex ends (Magic's BOTHCORNERS search), and every
    piece of the same shape found there is reported clipped to the search
    area, split at contact paint as Magic's tiles are.
    """
    d = int(rule.value)
    out = []
    targets_all = [tuple(map(int, r)) for r in parse_rects(b)]
    for comp in _components(np.vstack([parse_rects(a), parse_rects(b)])
                            if len(parse_rects(b)) else parse_rects(a)):
        comp_rects = [tuple(map(int, r)) for r in comp]
        cx0 = min(r[0] for r in comp_rects); cy0 = min(r[1] for r in comp_rects)
        cx1 = max(r[2] for r in comp_rects); cy1 = max(r[3] for r in comp_rects)
        a_rects = [tuple(map(int, r)) for r in parse_rects(a)
                   if any(_touches(tuple(map(int, r)), c) for c in comp_rects)]
        b_rects = [r for r in targets_all if any(_touches(r, c) for c in comp_rects)]
        if not a_rects or not b_rects:
            continue
        local_contacts = [tuple(map(int, c)) for c in contacts
                          if c[0] < cx1 and c[2] > cx0 and c[1] < cy1 and c[3] > cy0]
        tiles = _typed_strips(b_rects, local_contacts)
        for side, fixed, lo, hi, convex_lo, convex_hi in _outline_edges(a_rects):
            lo2 = lo - d if convex_lo else lo
            hi2 = hi + d if convex_hi else hi
            if side == "B":
                area = (lo2, fixed - d, hi2, fixed)
            elif side == "T":
                area = (lo2, fixed, hi2, fixed + d)
            elif side == "L":
                area = (fixed - d, lo2, fixed, hi2)
            else:
                area = (fixed, lo2, fixed + d, hi2)
            for t in tiles:
                box = (max(area[0], t[0]), max(area[1], t[1]),
                       min(area[2], t[2]), min(area[3], t[3]))
                if box[2] <= box[0] or box[3] <= box[1]:
                    continue
                if side == "B":
                    gap = fixed - box[3]
                elif side == "T":
                    gap = box[1] - fixed
                elif side == "L":
                    gap = fixed - box[2]
                else:
                    gap = box[0] - fixed
                out.append(_diag(rule, box, max(0, gap)))
    return out


def _contact_paint(paint: Mapping[str, Any]) -> list:
    """Contact-type paint tiles among a selector's per-type tile groups.

    Type names that alias one tile type carry identical tile lists; the
    group covering the most area is the plane's wiring paint and every other
    group is contact paint (for example sky130 mcon on metal1).
    """
    groups: dict[tuple, list] = {}
    for name, rects in paint.items():
        key = tuple(sorted(tuple(map(int, r)) for r in parse_rects(rects)))
        groups.setdefault(key, []).append(name)
    if len(groups) < 2:
        return []
    def area(key):
        return sum((r[2] - r[0]) * (r[3] - r[1]) for r in key)
    base = max(groups, key=lambda key: (area(key), sorted(groups[key])))
    return [r for key in groups if key != base for r in key]


def _touches(r, c) -> bool:
    return r[0] <= c[2] and c[0] <= r[2] and r[1] <= c[3] and c[1] <= r[3]


def _positive_gap_deficits(a: np.ndarray, b: np.ndarray, limit: int,
                           distance: float) -> list[tuple[int, int, int, int]]:
    """Return target-side spacing deficits for the nearest rectangle pair.

    The first box is on A and the second on B.  For a same-selector rule the
    caller retains only B, matching Magic's one-way same-plane scan; a
    two-selector rule retains both directional paint operations.
    """
    best: tuple[tuple[int, ...], tuple[int, ...]] | None = None
    for ar in parse_rects(a):
        for br in parse_rects(b):
            dx = max(int(ar[0]) - int(br[2]), int(br[0]) - int(ar[2]), 0)
            dy = max(int(ar[1]) - int(br[3]), int(br[1]) - int(ar[3]), 0)
            if (dx == 0) != (dy == 0) and abs(math.hypot(dx, dy) - distance) < 1e-9:
                best = (tuple(map(int, ar)), tuple(map(int, br)))
                break
        if best is not None:
            break
    if best is None:
        # Diagonal Euclidean corner checks retain their established bridge
        # location; orthogonal edge deficits must not be replaced by a bbox.
        ga = _shape_geometry(a)["bbox"]
        gb = _shape_geometry(b)["bbox"]
        bridge = (min(ga[0], gb[0]), min(ga[1], gb[1]),
                  max(ga[2], gb[2]), max(ga[3], gb[3]))
        return [bridge, bridge]
    ar, br = best
    deficit = limit - int(math.ceil(distance - 1e-12))
    if ar[2] <= br[0]:  # horizontal gap, A left of B
        y0, y1 = max(ar[1], br[1]), min(ar[3], br[3])
        return [(max(ar[0], ar[2] - deficit), y0, ar[2], y1),
                (br[0], y0, min(br[2], br[0] + deficit), y1)]
    if br[2] <= ar[0]:  # horizontal gap, B left of A
        y0, y1 = max(ar[1], br[1]), min(ar[3], br[3])
        return [(ar[0], y0, min(ar[2], ar[0] + deficit), y1),
                (max(br[0], br[2] - deficit), y0, br[2], y1)]
    if ar[3] <= br[1]:  # vertical gap, A below B
        x0, x1 = max(ar[0], br[0]), min(ar[2], br[2])
        return [(x0, max(ar[1], ar[3] - deficit), x1, ar[3]),
                (x0, br[1], x1, min(br[3], br[1] + deficit))]
    # vertical gap, B below A
    x0, x1 = max(ar[0], br[0]), min(ar[2], br[2])
    return [(x0, ar[1], x1, min(ar[3], ar[1] + deficit)),
            (x0, max(br[1], br[3] - deficit), x1, br[3])]


def _positive_area_overlap(a: np.ndarray, b: np.ndarray) -> bool:
    """Whether any source tiles have a positive-area intersection."""
    a, b = parse_rects(a), parse_rects(b)
    return bool(len(a) and len(b) and np.any(
        (a[:, 0, None] < b[:, 2]) & (a[:, 2, None] > b[:, 0])
        & (a[:, 1, None] < b[:, 3]) & (a[:, 3, None] > b[:, 1])))


def _selector_overlap(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Positive-area source overlap, merged into maximal tile strips."""
    return _merge_layer(_intersect_layers(a, b))


# WIP EVIDENCE-ONLY (0ea3): the per-paint touching_ok metadata below is not
# a source-faithful production fix.  Main ca96eb3849 reproduces pijl met1.2=0
# against immutable Magic's five boxes [1680,4335,1895,4440],
# [1755,4335,1895,4440], [1680,4505,1695,4580], [1695,4505,1755,4580],
# [1680,4475,1755,4505], while met1.6=5 is preserved.  Source audit disproves
# the inherited construction: allm1 expands to mcon, metal1/m1/met1 are one
# tile type, and ordinary unequal-set spacing cookies are FORWARD/REVERSE with
# BOTHCORNERS (OUTSIDE belongs to exact-presence rules).  Do not emit pairwise
# contact/rectangle findings merely to match these coordinates.
def check_spacing(rule: Rule, a: np.ndarray, b: np.ndarray,
                  same: bool, *, paint_tiles: Mapping[str, Mapping[str, Any]] | None = None,
                  ) -> list[dict[str, Any]]:
    if (rule.qualifier == "touching_ok" and paint_tiles
            and all(selector in paint_tiles for selector in rule.layers[:2])):
        return _touching_ok_paint_diagnostics(
            rule, paint_tiles[rule.layers[0]], paint_tiles[rule.layers[1]])
    shared = _selector_overlap(a, b) if not same else parse_rects([])
    directional = not same and bool(len(shared))
    out: list[dict[str, Any]] = []
    lim = rule.value
    ca = _components(a)
    cb = ca if same else _components(b)
    for i in range(len(ca)):
        for j in range(len(cb)):
            if same and j <= i:
                continue
            ga, gb = _shape_geometry(ca[i]), _shape_geometry(cb[j])
            distance = _edge_distance(ga["edges"], gb["edges"])
            if distance == 0.0:
                if rule.qualifier == "touching_ok":
                    continue
                out.append(_diag(rule, _overlap_pair(ca[i][0], cb[j][0]), 0))
                continue
            if distance < lim:
                boxes = _positive_gap_deficits(ca[i], cb[j], lim, distance)
                selected = boxes if directional else boxes[1:2]
                for box in selected:
                    if box[2] > box[0] and box[3] > box[1]:
                        out.append(_diag(rule, box, int(math.ceil(distance - 1e-12))))
    unique = {(tuple(d["box"]), d["value"]): d for d in out}
    return sorted(unique.values(), key=lambda d: (d["box"], d["value"], d["message"]))


def check_surround(rule: Rule, a: np.ndarray, b: np.ndarray,
                   same: bool) -> list[dict[str, Any]]:
    """Check containment and per-side enclosure margins (in/out extension)."""
    out: list[dict[str, Any]] = []
    lim = rule.value
    lim2 = rule.value2
    comps = _components(a)
    enclosing = _components(b)
    for comp in comps:
        geo = _shape_geometry(comp)
        r = geo["bbox"]
        best: tuple[int, ...] = ()
        for enc in enclosing:
            eb = _shape_geometry(enc)["bbox"]
            if not (eb[0] <= r[0] and eb[1] <= r[1] and eb[2] >= r[2] and eb[3] >= r[3]):
                continue
            margins = (r[0] - eb[0], r[1] - eb[1], eb[2] - r[2], eb[3] - r[3])
            need = (lim, lim2 if lim2 else lim, lim, lim2 if lim2 else lim)
            if all(m >= n for m, n in zip(margins, need)):
                best = margins
                break
            if not best or sum(max(0, n - m) for m, n in zip(margins, need)) < sum(max(0, n - m) for m, n in zip(best, need)):
                best = margins
        if best and all(m >= (lim if k % 2 == 0 or not lim2 else lim2) for k, m in enumerate(best)):
            continue
        out.append(_diag(rule, r, min(best) if best else 0,
                         "shape is not enclosed with required margins"))
    return out

_KIND_ALIASES = {
    "width": "width",
    "spacing": "spacing",
    "area": "area",
    "surround": "surround",
    "enclosure": "surround",
    "maxwidth": "maxwidth",
    "widespacing": "widespacing",
    "overhang": "overhang",
    "extend": "extend",
    "rect_only": "rect_only",
}


def _parse_rule_line(line: str) -> Rule | None:
    """Parse one deck line: ``rule <name> <kind> [layers...] <value> ...``."""
    line = line.strip()
    if not line or line.startswith("#") or line.lower().startswith("format "):
        return None
    import shlex
    try:
        tok = shlex.split(line)
    except ValueError as exc:
        raise ValueError(f"bad deck line: {line}") from exc
    if tok[0].lower() == "rule":
        tok = tok[1:]
    if tok[0].lower() == "mask_hints":
        if tok[1:] == ["exception", "none"]:
            return Rule(name="mask_hints.none", kind="mask_hints")
        if (len(tok) != 3 or tok[1] not in ("exception", "exemption")
                or not tok[2].startswith("MASKHINTS_")):
            raise ValueError(f"bad mask-hint scope line: {line}")
        return Rule(name=f"mask_hints.{tok[2]}", kind="mask_hints",
                    layers=(tok[2],), scope=(tok[1], tok[2]),
                    mask_hint_regions=(tok[2],))
    if len(tok) < 4:
        raise ValueError(f"unrecognised rule line: {line}")
    name, kind = tok[0], _KIND_ALIASES.get(tok[1].lower(), tok[1].lower())
    rest = tok[2:]
    nlayers = 2 if kind in ("spacing", "surround", "widespacing", "overhang", "extend") else 1
    layers: list[str] = []
    nums: list[int] = []
    qualifier = ""
    selectors: list[str] = []
    message = ""
    for t in rest:
        if t in ("touching_ok", "touching_illegal", "corner_ok", "surround_ok",
                 "absence_ok", "absence_okay", "absence_illegal", "directional",
                 "exact_width", "exact_spacing", "exclusive", "bend_ok", "bend_illegal", "both"):
            qualifier = t
        elif len(layers) < nlayers:
            layers.append(t)
        elif t.isdigit() or (t.startswith("-") and t[1:].isdigit()):
            nums.append(int(t))
        elif nums:
            if t.startswith('"') or " " in t:
                message = t
            else:
                selectors.append(t)
        else:
            message = (message + " " + t).strip() if message else t
    value = nums[0] if nums else 0
    value2 = nums[1] if len(nums) > 1 else 0
    return Rule(name=name, kind=kind, layers=tuple(layers), value=value,
                value2=value2, qualifier=qualifier, message=message,
                selectors=tuple(selectors))

def parse_deck(text: str, name: str = "") -> Deck:
    """Parse pijl-silicon's readable text deck format."""
    stripped = text.lstrip()
    if stripped.startswith("{"):
        return Deck.from_dict(json.loads(stripped))
    rules: list[Rule] = []
    scope: tuple[str, str] = ("", "")
    for raw in text.splitlines():
        r = _parse_rule_line(raw)
        if r is None:
            continue
        if r.kind == "mask_hints":
            scope = r.scope
            continue
        if scope[0]:
            r = Rule(name=r.name, kind=r.kind, layers=r.layers, value=r.value,
                     value2=r.value2, qualifier=r.qualifier, message=r.message,
                     selectors=r.selectors, scope=scope,
                     mask_hint_regions=(scope[1],))
        rules.append(r)
    return Deck(name=name, rules=rules)


def dump_deck(deck: Deck) -> str:
    lines = [f"# pijl-silicon DRC deck: {deck.name}", "format pijl-drc 1"]
    previous_scope = ("", "")
    for r in deck.rules:
        if r.kind == "mask_hints":
            continue
        if r.scope != previous_scope:
            lines.append(f"mask_hints {r.scope[0]} {r.scope[1]}" if r.scope[0]
                         else "mask_hints exception none")
        previous_scope = r.scope
        bits = ["rule", r.name, r.kind, *r.layers, str(r.value)]
        if r.value2:
            bits.append(str(r.value2))
        if r.qualifier:
            bits.append(r.qualifier)
        if r.selectors:
            bits.extend(r.selectors)
        if r.message:
            bits.append(json.dumps(r.message))
        lines.append(" ".join(bits))
    return "\n".join(lines) + "\n"


def _local_thicknesses(rects: np.ndarray) -> Iterable[tuple[tuple[int, int, int, int], int]]:
    """Yield every maximal horizontal/vertical material run and its width."""
    r = _merge_layer(rects)
    if not len(r):
        return
    xs = np.unique(np.concatenate((r[:, 0], r[:, 2])))
    ys = np.unique(np.concatenate((r[:, 1], r[:, 3])))
    for fixed, cross, horizontal in ((ys, xs, True), (xs, ys, False)):
        for i in range(len(fixed) - 1):
            lo, hi = int(fixed[i]), int(fixed[i + 1])
            mid = (lo + hi) / 2
            if horizontal:
                active = r[(r[:, 1] <= lo) & (r[:, 3] >= hi)]
                endpoints = sorted((int(q[0]), int(q[2])) for q in active)
            else:
                active = r[(r[:, 0] <= lo) & (r[:, 2] >= hi)]
                endpoints = sorted((int(q[1]), int(q[3])) for q in active)
            runs: list[tuple[int, int]] = []
            for start, end in endpoints:
                if runs and runs[-1][1] >= start:
                    runs[-1] = (runs[-1][0], max(runs[-1][1], end))
                else:
                    runs.append((start, end))
            # A local run is split at every transverse coordinate.  This
            # yields exact local thickness without accepting an L/T bend as a
            # single long straight run.
            cuts = cross[(cross >= (endpoints[0][0] if endpoints else 0)) &
                         (cross <= (endpoints[-1][1] if endpoints else 0))] if endpoints else []
            for start, end in runs:
                local = np.unique(np.concatenate((np.array([start, end]), cuts[(cuts >= start) & (cuts <= end)])))
                for a, b in zip(local[:-1], local[1:]):
                    if b <= a:
                        continue
                    box = (int(a), lo, int(b), hi) if horizontal else (lo, int(a), hi, int(b))
                    yield box, hi - lo


def _cif_presence_tiles(rects: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Return Magic's horizontal CIF tiles, vertically merged in scan order.

    CIFMAXWIDTH zero is a presence test.  Magic visits the generated plane's
    tiles and reports each visited tile; it does not replace connected tiles
    with the component bounding box.  CIF generation uses maximal horizontal
    strips.  Its scan order then joins vertically adjacent strips with equal
    x coordinates.  Keeping those tiles is essential for source-location
    agreement on non-rectangular latch-up error layers.
    """
    out: list[tuple[int, int, int, int]] = []
    for component in _components(rects):
        if not len(component):
            continue
        horizontal: list[tuple[int, int, int, int]] = []
        ys = np.unique(np.concatenate((component[:, 1], component[:, 3])))
        for y0, y1 in zip(ys[:-1], ys[1:]):
            active = component[(component[:, 1] <= y0) &
                               (component[:, 3] >= y1)]
            if not len(active):
                continue
            xs = np.unique(np.concatenate((active[:, 0], active[:, 2])))
            runs: list[tuple[int, int]] = []
            for x0, x1 in zip(xs[:-1], xs[1:]):
                if np.any((active[:, 0] <= x0) & (active[:, 2] >= x1)):
                    if runs and runs[-1][1] == x0:
                        runs[-1] = (runs[-1][0], int(x1))
                    else:
                        runs.append((int(x0), int(x1)))
            horizontal.extend((x0, int(y0), x1, int(y1))
                              for x0, x1 in runs)
        vertical: list[tuple[int, int, int, int]] = []
        for box in sorted(horizontal):
            if (vertical and vertical[-1][0] == box[0] and
                    vertical[-1][2] == box[2] and
                    vertical[-1][3] == box[1]):
                previous = vertical[-1]
                vertical[-1] = (box[0], previous[1], box[2], box[3])
            else:
                vertical.append(box)
        out.extend(vertical)
    return out


def check_maxwidth(rects: np.ndarray, max_width: int, *, qualifier: str = "bend_ok") -> list[dict[str, Any]]:
    """Return shapes wider than ``max_width`` in both dimensions.

    Magic's maxwidth is a minimum feature-size check (an isolated wide/shape
    fills): ``bend_ok`` measures local rectangles, ``bend_illegal`` rejects
    non-rectangular components, ``both`` performs both.
    """
    if max_width <= 0:
        raise ValueError("max_width must be positive")
    if qualifier not in {"", "bend_ok", "bend_illegal", "both"}:
        raise ValueError(f"unsupported maxwidth qualifier: {qualifier}")
    out: list[dict[str, Any]] = []
    for comp in _components(rects):
        geo = _shape_geometry(comp)
        if qualifier in {"bend_illegal", "both"} and len(geo["rects"]) != 1:
            out.append({"bbox": geo["bbox"]})
            continue
        if qualifier in {"", "bend_ok", "both"}:
            for x0, y0, x1, y1 in geo["rects"]:
                w, h = int(x1 - x0), int(y1 - y0)
                if qualifier in {"bend_illegal", "both"} and len(geo["rects"]) != 1:
                    # bend_illegal's separate component diagnostic is enough;
                    # do not double-count every elementary bend rectangle.
                    pass
                elif min(w, h) > max_width:
                    out.append({"bbox": (int(x0), int(y0), int(x1), int(y1)), "value": min(w, h)})
    return out


def check_rect_only(rects: np.ndarray) -> list[dict[str, Any]]:
    out = []
    for comp in _components(rects):
        geo = _shape_geometry(comp)
        if len(geo["rects"]) != 1:
            out.append({"bbox": geo["bbox"]})
    return out


def check_widespacing(a: np.ndarray, b: np.ndarray, wide: int, distance: int, *, qualifier: str = "touching_ok") -> list[dict[str, Any]]:
    """Spacing from shape pieces with both dimensions >= ``wide``."""
    if wide <= 0 or distance < 0:
        raise ValueError("wide must be positive and distance non-negative")
    wide_rects = []
    for comp in _components(a):
        for x0, y0, x1, y1 in _shape_geometry(comp)["rects"]:
            if int(x1 - x0) >= wide and int(y1 - y0) >= wide:
                wide_rects.append((int(x0), int(y0), int(x1), int(y1)))
    return check_spacing(Rule("widespacing", "spacing", ("a", "b"), distance, qualifier=qualifier),
                         parse_rects(wide_rects), b, False)


def _point_covered(rects: np.ndarray, x: float, y: float) -> bool:
    return bool(len(rects) and np.any((rects[:, 0] <= x) & (x < rects[:, 2]) &
                                      (rects[:, 1] <= y) & (y < rects[:, 3])))


def _missing_rays(inner: np.ndarray, outer: np.ndarray, distance: int) -> list[tuple[int, int, int, int]]:
    """Boundary points of ``inner`` lacking an ``outer`` band of given depth."""
    if distance <= 0:
        return []
    found: list[tuple[int, int, int, int]] = []
    for comp in _components(inner):
        geo = _shape_geometry(comp)
        for x0, y0, x1, y1, direction in geo["edges"]:
            if direction == 0:
                lo, hi = sorted((int(x0), int(x1)))
                y = int(y0)
                inside = 1 if _point_covered(comp, (lo + hi) / 2, y + 0.5) else -1
                outward = -inside
                cuts = np.unique(np.concatenate((np.array([lo, hi]), outer[:, 0], outer[:, 2])))
                cuts = cuts[(cuts >= lo) & (cuts <= hi)]
                for a, b in zip(cuts[:-1], cuts[1:]):
                    if b <= a:
                        continue
                    mid = (int(a) + int(b)) / 2
                    # Split the ray band at outer horizontal boundaries.
                    ys = [y]
                    for r in outer:
                        for yy in (int(r[1]), int(r[3])):
                            if (yy - y) * outward > 0 and abs(yy - y) <= distance:
                                ys.append(yy)
                    ys.append(y + outward * distance)
                    ys = sorted(set(ys))
                    missing = False
                    for p, q in zip(ys[:-1], ys[1:]):
                        if q <= p:
                            continue
                        if not _point_covered(outer, mid, (p + q) / 2):
                            missing = True
                            break
                    if missing:
                        found.append((int(a), y, int(b), y))
            else:
                lo, hi = sorted((int(y0), int(y1)))
                x = int(x0)
                inside = 1 if _point_covered(comp, x + 0.5, (lo + hi) / 2) else -1
                outward = -inside
                cuts = np.unique(np.concatenate((np.array([lo, hi]), outer[:, 1], outer[:, 3])))
                cuts = cuts[(cuts >= lo) & (cuts <= hi)]
                for a, b in zip(cuts[:-1], cuts[1:]):
                    if b <= a:
                        continue
                    mid = (int(a) + int(b)) / 2
                    xs = [x]
                    for r in outer:
                        for xx in (int(r[0]), int(r[2])):
                            if (xx - x) * outward > 0 and abs(xx - x) <= distance:
                                xs.append(xx)
                    xs.append(x + outward * distance)
                    xs = sorted(set(xs))
                    missing = False
                    for p, q in zip(xs[:-1], xs[1:]):
                        if q <= p:
                            continue
                        if not _point_covered(outer, (p + q) / 2, mid):
                            missing = True
                            break
                    if missing:
                        found.append((x, int(a), x, int(b)))
    return found


def _merge_spans(spans: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _coalesce_missing_rays(raw: Iterable[tuple[int, int, int, int]]) -> list[dict[str, Any]]:
    horizontal: dict[int, list[tuple[int, int]]] = {}
    vertical: dict[int, list[tuple[int, int]]] = {}
    for x0, y0, x1, y1 in raw:
        if y0 == y1:
            horizontal.setdefault(y0, []).append((x0, x1))
        else:
            vertical.setdefault(x0, []).append((y0, y1))
    merged = []
    for fixed, spans in horizontal.items():
        for a, b in _merge_spans(spans):
            merged.append({"bbox": (a, fixed, b, fixed)})
    for fixed, spans in vertical.items():
        for a, b in _merge_spans(spans):
            merged.append({"bbox": (fixed, a, fixed, b)})
    return merged


def _intersect_layers(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    pieces = []
    for ar in parse_rects(a):
        for br in parse_rects(b):
            box = (max(int(ar[0]), int(br[0])), max(int(ar[1]), int(br[1])),
                   min(int(ar[2]), int(br[2])), min(int(ar[3]), int(br[3])))
            if box[0] < box[2] and box[1] < box[3]:
                pieces.append(box)
    return _merge_layer(np.asarray(pieces, dtype=np.int64)) if pieces else parse_rects([])


def _subtract_layers(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    pieces = [tuple(map(int, r)) for r in parse_rects(a)]
    for br in parse_rects(b):
        bx0, by0, bx1, by1 = map(int, br)
        next_pieces = []
        for ax0, ay0, ax1, ay1 in pieces:
            ix0, iy0, ix1, iy1 = max(ax0,bx0), max(ay0,by0), min(ax1,bx1), min(ay1,by1)
            if ix0 >= ix1 or iy0 >= iy1:
                next_pieces.append((ax0,ay0,ax1,ay1)); continue
            if ay0 < iy0: next_pieces.append((ax0,ay0,ax1,iy0))
            if iy1 < ay1: next_pieces.append((ax0,iy1,ax1,ay1))
            if ax0 < ix0: next_pieces.append((ax0,iy0,ix0,iy1))
            if ix1 < ax1: next_pieces.append((ix1,iy0,ax1,iy1))
        pieces = next_pieces
    return _merge_layer(np.asarray(pieces,dtype=np.int64)) if pieces else parse_rects([])


def _triggered_overhang_violations(a: np.ndarray, b: np.ndarray, distance: int,
                                   trigger: np.ndarray) -> list[dict[str, Any]]:
    """Multi-plane overhang triggered at fet/non-fet-active boundaries.

    Magic installs the forward check at a boundary whose two sides contain
    fet and non-fet active respectively.  Generate that exact boundary from
    the two resolved active-plane layers; poly alone is not the trigger.
    """
    nonfet = _subtract_layers(trigger, b)
    selected = []
    for ray in _missing_rays(b, a, distance):
        x0, y0, x1, y1 = ray
        if y0 == y1:
            y = y0
            inward = 1 if _point_covered(b, (x0 + x1) / 2, y + 0.5) else -1
            # Top/bottom boundary: fet inside the gate and non-fet active
            # outside.  The poly edge must also exist in this neighborhood.
            fet = _point_covered(b, (x0 + x1) / 2, y + inward * 0.5)
            active = _point_covered(trigger, (x0 + x1) / 2, y - inward * 0.5)
            poly = _point_covered(a, (x0 + x1) / 2, y - inward * 0.5)
            if fet and active and poly:
                selected.append(ray)
        else:
            x = x0
            inward = 1 if _point_covered(b, x + 0.5, (y0 + y1) / 2) else -1
            fet = _point_covered(b, x + inward * 0.5, (y0 + y1) / 2)
            active = _point_covered(trigger, x - inward * 0.5, (y0 + y1) / 2)
            poly = _point_covered(a, x - inward * 0.5, (y0 + y1) / 2)
            if fet and active and poly:
                selected.append(ray)
    return _coalesce_missing_rays(selected)



def _outward_violations(inner: np.ndarray, outer: np.ndarray, distance: int,
                        *, option: str = "") -> list[dict[str, Any]]:
    if option:
        raise ValueError(f"unsupported surround/overhang option: {option}")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    raw = _missing_rays(inner, outer, distance)
    return _coalesce_missing_rays(raw)


def check_overhang(a: np.ndarray, b: np.ndarray, distance: int, *, option: str = "") -> list[dict[str, Any]]:
    """Magic overhang: material ``a`` extends around touching ``b``.

    DRCtech.c installs this check on b/a tile edges.  A boundary of ``b``
    which does not touch ``a`` has no trigger: in particular, the channel
    sides of a FET face poly and are not source/drain overhang violations.
    """
    # drcOverhang uses layers1|layers2 for both drcc_mask and drcc_corner.
    # The search is therefore over the union, not independently over a and b:
    # another FET tile may supply the same continuous material as active.
    overhang = _merge_layer(np.concatenate((parse_rects(a), parse_rects(b))))
    raw = _outward_violations(b, overhang, distance, option=option)
    selected = []
    for diagnostic in raw:
        x0, y0, x1, y1 = diagnostic["bbox"]
        if y0 == y1:
            x = (x0 + x1) / 2
            inside = 1 if _point_covered(b, x, y0 + 0.5) else -1
            if _point_covered(a, x, y0 - inside * 0.5):
                selected.append(diagnostic)
        else:
            y = (y0 + y1) / 2
            inside = 1 if _point_covered(b, x0 + 0.5, y) else -1
            if _point_covered(a, x0 - inside * 0.5, y):
                selected.append(diagnostic)
    # The reverse-installed rule has the same union mask and trigger; its
    # diagnostics already describe the same a-to-b boundary in the opposite
    # direction, so they must not be emitted as independent violations.
    remaining = []
    for d in _outward_violations(a, overhang, distance, option=option):
        x0, y0, x1, y1 = d["bbox"]
        if y0 == y1:
            x = (x0 + x1) / 2
            inside = 1 if _point_covered(a, x, y0 + 0.5) else -1
            if _point_covered(b, x, y0 - inside * 0.5):
                remaining.append(d)
        else:
            y = (y0 + y1) / 2
            inside = 1 if _point_covered(a, x0 + 0.5, y) else -1
            if _point_covered(b, x0 - inside * 0.5, y):
                remaining.append(d)
    by_span = {(d["bbox"], d.get("value")): d for d in remaining}
    return [d for d in selected
            if (d["bbox"], d.get("value")) not in by_span]


def check_extend(a: np.ndarray, b: np.ndarray, distance: int, *, option: str = "") -> list[dict[str, Any]]:
    """Magic ``extend``/``edge4way`` extension at operand boundaries.

    ``DRCtech.c:drcExtend`` installs the forward rule only for a tile in the
    second operand set butting a tile in the first set.  It does not install a
    trigger around an isolated first-operand shape.  In particular, a contact
    or tap residue represented in ``a`` must actually touch ``b``; merely
    having ``b`` elsewhere in the layout is not a butting-tap extension rule.
    """
    raw = _outward_violations(a, b, distance, option=option)
    selected = []
    for diagnostic in raw:
        x0, y0, x1, y1 = diagnostic["bbox"]
        if y0 == y1:
            x = (x0 + x1) / 2
            inside = 1 if _point_covered(a, x, y0 + 0.5) else -1
            if _point_covered(b, x, y0 - inside * 0.5):
                selected.append(diagnostic)
        else:
            y = (y0 + y1) / 2
            inside = 1 if _point_covered(a, x0 + 0.5, y) else -1
            if _point_covered(b, x0 - inside * 0.5, y):
                selected.append(diagnostic)
    return selected


def check_directional_surround(inner: np.ndarray, outer: np.ndarray, distance: int,
                               distance2: int = 0) -> list[dict[str, Any]]:
    """Magic directional surround: complete one opposite-side pair.

    The primary distance applies to left/right and the secondary to
    bottom/top (DRCtech.c:drcSurround).  A pair is satisfied only when both
    opposite sides meet its threshold; either pair may satisfy the rule.
    """
    if distance < 0 or distance2 < 0:
        raise ValueError("distance must be non-negative")
    second = distance if not distance2 else distance2
    out: list[dict[str, Any]] = []
    for comp in _components(inner):
        box = _shape_geometry(comp)["bbox"]
        x0, y0, x1, y1 = map(int, box)
        # Magic's directional surround is evaluated on tile edges, not on a
        # whole component's complete perimeter.  A qualifying side segment is
        # sufficient for that side; touching rectangles may provide separate
        # qualifying segments.  Requiring the entire long side would invent
        # violations for segmented metal straps.
        def side_covered(side: str, amount: int) -> bool:
            for ox0, oy0, ox1, oy1 in parse_rects(outer):
                ox0, oy0, ox1, oy1 = map(int, (ox0, oy0, ox1, oy1))
                if side == "left" and ox0 <= x0 - amount and ox1 >= x0 and oy1 > y0 and oy0 < y1:
                    return True
                if side == "right" and ox1 >= x1 + amount and ox0 <= x1 and oy1 > y0 and oy0 < y1:
                    return True
                if side == "bottom" and oy0 <= y0 - amount and oy1 >= y0 and ox1 > x0 and ox0 < x1:
                    return True
                if side == "top" and oy1 >= y1 + amount and oy0 <= y1 and ox1 > x0 and ox0 < x1:
                    return True
            return False
        horizontal = side_covered("left", distance) and side_covered("right", distance)
        vertical = side_covered("bottom", second) and side_covered("top", second)
        if not (horizontal or vertical):
            out.append({"bbox": box})
    return out


class UnresolvedSelectorError(ValueError):
    """A deck layer has no explicit geometry binding."""


def resolve_selectors(
    layers: Mapping[str, np.ndarray],
    aliases: Mapping[str, Any] | None = None,
    *,
    strict: bool = True,
) -> dict[str, np.ndarray]:
    """Resolve source-declared aliases without silently inventing geometry.

    Alias values may be a layer name, an iterable of layer names, or a nested
    iterable of alternative aliases.  They are unions of *existing* named
    geometry only; an empty alias is therefore an explicit empty selection,
    never an instruction to ignore its rules.  Cycles are rejected.
    """
    aliases = aliases or {}
    resolved: dict[str, np.ndarray] = {str(k): parse_rects(v) for k, v in layers.items()}
    resolving: set[str] = set()

    def resolve(name: str) -> np.ndarray:
        if name in resolved:
            return resolved[name]
        if name not in aliases:
            raise UnresolvedSelectorError(f"unresolved DRC layer selector: {name}")
        if name in resolving:
            raise ValueError(f"cyclic DRC selector alias: {name}")
        resolving.add(name)
        target = aliases[name]
        names = (target,) if isinstance(target, str) else target
        try:
            pieces = [resolve(str(n)) for n in names]
        except UnresolvedSelectorError:
            if strict:
                resolving.remove(name)
                raise
            pieces = []
        resolving.remove(name)
        nonempty = [p for p in pieces if len(p)]
        resolved[name] = _merge_layer(np.concatenate(nonempty)) if nonempty else parse_rects([])
        return resolved[name]

    for name in aliases:
        resolve(name)
    return resolved


def _directional_contact_outer(
    outer: np.ndarray,
    selector: str,
    inner_selector: str,
    contact_images: Mapping[str, Any] | None,
    *,
    aliases: Iterable[str] = (),
) -> np.ndarray:
    """Add declared contact images to directional-surround outer material.

    Expanded Magic edge masks are not literal ``contact/plane`` keys.  Use
    only source-declared aliases for the same contact; never another plane.
    """
    if not contact_images:
        return outer
    inner_parts = {part.strip() for part in inner_selector.split(",")}
    outer_parts = {part.strip() for part in selector.split(",")}
    outer_parts.update(part.lstrip("*") for part in tuple(outer_parts))
    selected = []
    for name, boxes in contact_images.items():
        if "/" not in name:
            continue
        contact, plane = name.rsplit("/", 1)
        if name not in inner_parts and contact not in inner_parts:
            continue
        plane_aliases = {plane}
        if plane == "li":
            plane_aliases.update({"locali", "rli", "coreli"})
        matches = any(
            candidate in plane_aliases
            or (candidate == "*" + plane)
            or (plane == "li" and candidate in {"*li", "li", "coreli", "rli"})
            for candidate in outer_parts
        )
        if matches or name in inner_parts:
            selected.append(parse_rects(boxes))
    if not selected:
        return outer
    return np.concatenate([parse_rects(outer), *selected]).astype(np.int64, copy=False)

def check(deck: Deck | str, layers: Mapping[str, Any] | Iterable[tuple[str, Any]],
          *, allow_unresolved: bool = False,
          aliases: Mapping[str, Any] | None = None,
          contact_images: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Run a deck and return deterministic JSON diagnostics.

    ``layers`` may map names to rectangles/polygons, or be an iterable of
    ``(layer_name, polygon_or_rect)``.  Absolute coordinates are nanometres.
    """
    if isinstance(deck, str):
        deck = parse_deck(deck)
    aliases = aliases or {}
    if not isinstance(layers, Mapping):
        by_layer: dict[str, list[Any]] = {}
        for lname, shape in layers:
            by_layer.setdefault(str(lname), []).append(shape)
        norm: dict[str, Any] = {}
        for lname, shapes in by_layer.items():
            ra = []
            for s in shapes:
                p = np.asarray(s)
                if p.ndim == 2 and p.shape[1] == 4 and p.shape[0] == 1:
                    ra.append(tuple(int(v) for v in p[0]))
                elif isinstance(s, (list, tuple)) and len(s) == 4 and all(
                        isinstance(v, (int, np.integer)) for v in s):
                    ra.append(tuple(int(v) for v in s))
                else:
                    ra.append(rectangles_from_polygons([(lname, s)]))
            chunks = []
            for x in ra:
                if isinstance(x, np.ndarray):
                    chunks.append(x)
                elif x:
                    chunks.append(parse_rects([x]))
            norm[lname] = np.concatenate(chunks, axis=0) if chunks else np.empty((0, 4), dtype=np.int64)
        layers = norm
    assert isinstance(layers, Mapping)
    prepared: dict[str, np.ndarray] = {}
    for key in layers:
        val = layers[key]
        if isinstance(val, np.ndarray) and val.ndim == 2 and val.shape[1] == 2:
            val = rectangles_from_polygons({str(key): val})
        prepared[str(key)] = _merge_layer(parse_rects(val))

    prepared = resolve_selectors(prepared, aliases)
    diagnostics: list[dict[str, Any]] = []
    metrics: list[dict[str, Any]] = []
    for rule in deck.rules:
        if rule.kind == "mask_hints":
            continue
        if rule.kind not in ("width", "spacing", "area", "surround", "maxwidth", "widespacing", "overhang", "extend", "rect_only", "presence"):
            if not allow_unresolved:
                raise ValueError(f"unsupported rule kind in deck: {rule.kind}")
            metrics.append({"rule": rule.name, "unsupported": rule.kind})
            continue
        la = _layer_rects(prepared, rule.layers[0]) if rule.layers else np.empty((0, 4), dtype=np.int64)
        lb = (np.empty((0, 4), dtype=np.int64) if len(rule.layers) < 2
              else _layer_rects(prepared, rule.layers[1]))
        if rule.scope[0]:
            # DRCbasic.c tests scope at the triggering tile edge.  No
            # MASKHINTS property means an empty region plane: exceptions
            # have no triggering edges; exemptions retain all edges.
            # Restrict both operands so nearby out-of-scope shapes cannot
            # trigger a cross-layer spacing or enclosure diagnostic.
            region_selector = rule.mask_hint_regions[0]
            if region_selector not in prepared:
                # A missing GDS property is an empty paint plane, not an
                # unresolved layer declaration and not a reason to skip DRC.
                prepared[region_selector] = np.empty((0, 4), dtype=np.int64)
            regions = _layer_rects(prepared, region_selector)
            if rule.scope[0] == "exception":
                la = _intersect_layers(la, regions)
                lb = _intersect_layers(lb, regions)
            elif rule.scope[0] == "exemption":
                la = _subtract_layers(la, regions)
                lb = _subtract_layers(lb, regions)
            else:
                raise ValueError(f"unknown mask-hint scope: {rule.scope[0]}")
        found: list[dict[str, Any]] = []
        if rule.kind == "presence":
            # CIFMAXWIDTH 0 bend_illegal is a presence check on the already
            # derived error layer.  Magic paints that layer precisely when
            # the named well/tap condition is unsatisfied; do not infer the
            # condition again or approximate it with a drawn-layer width.
            found = [_diag(rule, box) for box in _cif_presence_tiles(la)]
        elif rule.kind == "width":
            # A contact-plane selector names the declared wiring image on that
            # plane, not a second independent check of the bare imported cut.
            # IHP, for example, imports a 190 nm VIA1 cut while its wiring
            # declaration gives v1/m1 a 5 nm metal1 surround: the checked
            # metal1-plane image is therefore at least 200 nm in both axes
            # (the declared extension may enlarge one axis further).  Raw-only
            # callers keep the established raw-selector behavior.
            width_layer = la
            if contact_images and rule.layers and rule.layers[0] in contact_images:
                width_layer = parse_rects(contact_images[rule.layers[0]])
            found = check_width(rule, width_layer)
        elif rule.kind == "area":
            # Derived area selectors may carry Magic's contact-created tile
            # history.  Measure the canonical connected footprint, but paint
            # each source residue tile.  Plain mappings retain canonical area
            # behavior because no separate measurement is supplied.
            if (isinstance(layers, DrcLayerMapping)
                    and rule.layers[0] in layers.area_tiles):
                tiles = parse_rects(layers.area_tiles[rule.layers[0]])
                found = check_area(rule, tiles, measurement=la)
            else:
                found = check_area(rule, la)
        elif rule.kind == "spacing":
            if len(rule.layers) < 2:
                lb = la
            same = len(rule.layers) < 2 or rule.layers[0].split(",")[0] == rule.layers[1].split(",")[0]
            # same only when exactly one selector on each side is identical
            same = (len(rule.layers) > 1 and rule.layers[0] == rule.layers[1]) or len(rule.layers) < 2
            overlap = _selector_overlap(la, lb) if not same else parse_rects([])
            contact_hierarchy = (not same and rule.qualifier == "touching_ok"
                                 and bool(len(overlap))
                                 and len(_selector_overlap(la, _subtract_layers(lb, la))) == 0
                                 and len(_subtract_layers(_merge_layer(lb), _merge_layer(la))) > 0)
            if contact_hierarchy:
                la = _outside_cross_layer_paint(la, lb)
            found = check_spacing(rule, la, lb, same)
            if (rule.qualifier == "touching_ok" and isinstance(layers, DrcLayerMapping)
                    and len(rule.layers) > 1 and rule.layers[1] in layers.paint_tiles):
                # Same-shape slots and notches: only available where the
                # derived view supplies Magic's per-type paint tiles.
                contacts = _contact_paint(layers.paint_tiles[rule.layers[1]])
                extra = _same_shape_spacing(rule, la, lb, contacts)
                if extra:
                    found = sorted({(tuple(f["box"]), f["value"]): f
                                    for f in [*found, *extra]}.values(),
                                   key=lambda f: (f["box"], f["value"], f["message"]))
        elif rule.kind == "surround":
            if rule.qualifier == "directional":
                directional_outer = (_directional_contact_outer(
                    lb, rule.layers[1], rule.layers[0], contact_images)
                    if len(rule.layers) >= 2 else lb)
                if contact_images and rule.layers and any(
                        part.strip() in contact_images for part in rule.layers[0].split(",")):
                    raw = []
                    for rect in parse_rects(la):
                        raw.extend(check_directional_surround(
                            rect.reshape(1, 4), directional_outer, rule.value, rule.value2))
                else:
                    raw = check_directional_surround(la, directional_outer, rule.value, rule.value2)
            else:
                raw = _outward_violations(la, lb, rule.value)
                if rule.value2:
                    raw.extend(_outward_violations(la, lb, rule.value2))
            found = [_diag(rule, d["bbox"], d.get("value")) for d in raw]
        elif rule.kind == "maxwidth":
            raw = check_maxwidth(la, rule.value, qualifier=rule.qualifier)
            found = [_diag(rule, d["bbox"], d.get("value")) for d in raw]
        elif rule.kind == "rect_only":
            raw = check_rect_only(la)
            found = [_diag(rule, d["bbox"]) for d in raw]
        elif rule.kind == "widespacing":
            raw = check_widespacing(la, lb, rule.value, rule.value2, qualifier=rule.qualifier)
            found = [_diag(rule, d["box"], d["value"]) for d in raw]
        elif rule.kind in {"overhang", "extend"}:
            fn = check_overhang if rule.kind == "overhang" else check_extend
            if rule.kind == "overhang" and len(rule.layers) > 2:
                trigger = _layer_rects(prepared, rule.layers[2])
                raw = _triggered_overhang_violations(la, lb, rule.value, trigger)
            else:
                raw = fn(la, lb, rule.value, option=(rule.selectors[0] if rule.selectors else rule.qualifier))
            found = [_diag(rule, d["bbox"], d.get("value")) for d in raw]
        diagnostics.extend(found)
        metrics.append({"rule": rule.name, "kind": rule.kind, "violations": len(found)})

    # Stable order: rule, then box, then value/message.
    diagnostics.sort(key=lambda d: (d["rule"], d["box"], d["value"], d["message"]))
    return {
        "format": "pijl-silicon-drc",
        "version": 1,
        "deck": deck.name,
        "ok": not diagnostics,
        "violation_count": len(diagnostics),
        "violations": diagnostics,
        "metrics": metrics,
    }


__all__ = [
    "Rule", "Deck", "parse_rects", "rectangles_from_polygons", "parse_deck",
    "dump_deck", "check", "check_width", "check_spacing", "check_surround",
    "check_area", "DrcLayerMapping",
]



def check_layers(deck: Deck | str, shapes: Mapping[Any, Any] | Iterable[Any],
                 *, allow_unresolved: bool = False) -> dict[str, Any]:
    """Stage-1 CLI/PDK handoff: check layer/datatype-keyed geometry.

    ``shapes`` accepts the core contract's mapping (keys are layer names,
    ``(layer, datatype)`` pairs or layer objects) and also a list of shape
    records.  Records may be ``(layer, polygon_or_rect)``, dictionaries with
    ``layer``/``datatype``/``points`` (or ``rect``/``bbox``), or ``(layer,
    datatype, polygon_or_rect)``.  Coordinates are integer database units;
    ``dbu_um`` and ``deck_unit_um`` (default 0.001) scale the rule values to
    that grid explicitly.  No global PDK or I/O import is required.
    """
    if not isinstance(shapes, Mapping):
        by_layer: dict[str, list[Any]] = {}
        for item in shapes:
            if isinstance(item, Mapping):
                name = item.get("layer", item.get("name", ""))
                dt = item.get("datatype")
                geom = item.get("rect", item.get("bbox", item.get("points", item.get("polygon"))))
                if isinstance(name, (tuple, list)):
                    name = name[0]
                key = f"{name}:{dt}" if dt is not None else str(name)
                by_layer.setdefault(key, []).append(geom)
            elif isinstance(item, (tuple, list)) and len(item) == 3:
                by_layer.setdefault(f"{item[0]}:{item[1]}", []).append(item[2])
            else:
                name, geom = item
                by_layer.setdefault(str(name), []).append(geom)
    else:
        by_layer = {}
        for key, geom in shapes.items():
            if isinstance(key, (tuple, list)):
                key = f"{key[0]}:{key[1]}"
            elif hasattr(key, "name"):
                key = str(key.name)
            by_layer[str(key)] = list(geom) if isinstance(geom, (list, tuple)) and not isinstance(geom, np.ndarray) else geom
    # Resolve a selector against named layer/datatype keys.  ``layer:dt`` is
    # exact; a bare layer matches all its datatypes and common ``layer__dt``.
    normalized = {}
    for key, value in by_layer.items():
        if isinstance(value, np.ndarray) and value.ndim == 2 and value.shape[1] == 2:
            value = rectangles_from_polygons({key: value})
        elif isinstance(value, (list, tuple)) and value and isinstance(value[0], (list, tuple, np.ndarray)):
            # list of polygon vertices vs list of shapes
            try:
                arr = np.asarray(value)
                if arr.ndim == 2 and arr.shape[1] == 2:
                    value = rectangles_from_polygons({key: value})
                else:
                    chunks = [rectangles_from_polygons({key: [v]}) if np.asarray(v).ndim == 2 and np.asarray(v).shape[1] == 2 else parse_rects(v) for v in value]
                    value = np.concatenate(chunks, axis=0) if chunks else np.empty((0, 4), dtype=np.int64)
            except (ValueError, IndexError):
                pass
        normalized[key] = value
    return check(deck, normalized, allow_unresolved=allow_unresolved)
