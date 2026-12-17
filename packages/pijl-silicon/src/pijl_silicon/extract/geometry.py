"""Exact integer-Manhattan geometry used by the extraction engine.

Coordinates are integer nanometres.  Polygons are scanline rasterised on the
coordinate grid induced by their vertices (not on a physical fixed grid), so
no area or connectivity decision depends on floating point tolerance.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

import numpy as np

Rect = tuple[int, int, int, int]  # x0, y0, x1, y1; half-open geometry


class GeometryError(ValueError):
    """Geometry cannot be interpreted without losing physical information."""


def _polygons(values: Iterable) -> tuple[np.ndarray, ...]:
    result = []
    for value in values:
        if isinstance(value, np.ndarray) and value.ndim == 2 and value.shape == (4,):
            value = np.asarray(((value[0], value[1]), (value[2], value[1]),
                                (value[2], value[3]), (value[0], value[3]),
                                (value[0], value[1])), dtype=np.int64)
        points = np.asarray(value, dtype=np.int64)
        if points.ndim != 2 or points.shape[1] != 2 or len(points) < 4:
            raise GeometryError("a Manhattan boundary needs at least four XY points")
        if not np.array_equal(points[0], points[-1]):
            points = np.vstack((points, points[0]))
        delta = np.diff(points, axis=0)
        if np.any((delta[:, 0] != 0) & (delta[:, 1] != 0)):
            raise GeometryError("extraction requires Manhattan (axis-aligned) boundaries")
        if np.any(np.all(delta == 0, axis=1)):
            keep = np.ones(len(points), dtype=bool)
            keep[1:] = np.any(delta != 0, axis=1)
            points = points[keep]
        if len(points) < 4:
            raise GeometryError("degenerate empty boundary")
        result.append(points)
    return tuple(result)


def rectangle_polygon(rect: Sequence[int]) -> np.ndarray:
    x0, y0, x1, y1 = (int(v) for v in rect)
    return np.asarray(((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)),
                      dtype=np.int64)


@dataclass(frozen=True, slots=True)
class Region:
    """One four-connected Manhattan region, partitioned into slabs."""

    rects: tuple[Rect, ...]
    area_nm2: int
    perimeter_nm: int

    @property
    def bbox(self) -> Rect:
        return (min(r[0] for r in self.rects), min(r[1] for r in self.rects),
                max(r[2] for r in self.rects), max(r[3] for r in self.rects))

    @property
    def rectangular(self) -> bool:
        x0, y0, x1, y1 = self.bbox
        return self.area_nm2 == (x1 - x0) * (y1 - y0)

    def contains(self, x: int, y: int) -> bool:
        """Inclusive point test, matching GDS pin-label attachment semantics."""
        for x0, y0, x1, y1 in self.rects:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return True
        return False


class _Mask:
    def __init__(self, xs: np.ndarray, ys: np.ndarray, occupied: np.ndarray):
        self.xs, self.ys, self.occupied = xs, ys, occupied


def _mask(polygons: tuple[np.ndarray, ...], xs=None, ys=None) -> _Mask:
    polygons = _polygons(polygons)
    if not polygons:
        return _Mask(np.empty(0, dtype=np.int64), np.empty((0, 0), dtype=bool), np.empty((0, 0), dtype=bool)) if False else _Mask(np.empty(0, dtype=np.int64), np.empty(0, dtype=np.int64), np.empty((0, 0), dtype=bool))
    if xs is None:
        xs = np.unique(np.concatenate([p[:, 0] for p in polygons]))
    if ys is None:
        ys = np.unique(np.concatenate([p[:, 1] for p in polygons]))
    xx = ((xs[:-1] + xs[1:]).astype(object) / 2).astype(float)[None, :]
    yy = ((ys[:-1] + ys[1:]).astype(object) / 2).astype(float)[:, None]
    occupied = np.zeros((len(ys) - 1, len(xs) - 1), dtype=bool)
    for points in polygons:
        a, b = points[:-1], points[1:]
        ay, by = a[:, 1].astype(float), b[:, 1].astype(float)
        ax, bx = a[:, 0].astype(float), b[:, 0].astype(float)
        inside = np.zeros_like(occupied)
        for row, y_coord in enumerate(yy[:, 0]):
            crossing = (ay > y_coord) != (by > y_coord)
            with np.errstate(divide="ignore", invalid="ignore"):
                edge_x = ax + (y_coord - ay) * (bx - ax) / (by - ay)
            for edge in np.nonzero(crossing)[0]:
                inside[row] ^= xx[0] < edge_x[edge]
        occupied |= inside
    return _Mask(np.asarray(xs, dtype=np.int64), np.asarray(ys, dtype=np.int64), occupied)

def _regions(mask: _Mask) -> tuple[Region, ...]:
    xs, ys, occ = mask.xs, mask.ys, mask.occupied
    if occ.size == 0 or not np.any(occ):
        return ()
    parent = list(range(occ.size))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a, b):
        a, b = root(a), root(b)
        if a != b:
            parent[max(a, b)] = min(a, b)

    ny, nx = occ.shape
    horizontal = occ[:, 1:] & occ[:, :-1]
    vertical = occ[1:, :] & occ[:-1, :]
    for y, x in np.argwhere(horizontal):
        i = int(y) * nx + int(x)
        union(i, i + 1)
    for y, x in np.argwhere(vertical):
        i = int(y) * nx + int(x)
        union(i, i + nx)
    groups: dict[int, list[tuple[int, int]]] = {}
    for y, x in np.argwhere(occ):
        i = int(y) * nx + int(x)
        groups.setdefault(root(i), []).append((int(y), int(x)))
    result = []
    for cells in groups.values():
        selected = set(cells)
        rects = []
        area = 0
        perimeter = 0
        for y in sorted({cell[0] for cell in cells}):
            columns = sorted(x for yy, x in cells if yy == y)
            runs = np.split(columns, np.where(np.diff(columns) != 1)[0] + 1)
            for run in runs:
                x0, x1 = int(xs[run[0]]), int(xs[run[-1] + 1])
                y0, y1 = int(ys[y]), int(ys[y + 1])
                rects.append((x0, y0, x1, y1))
        for y, x in cells:
            dx, dy = int(xs[x + 1] - xs[x]), int(ys[y + 1] - ys[y])
            area += dx * dy
            if (y, x - 1) not in selected:
                perimeter += dy
            if (y, x + 1) not in selected:
                perimeter += dy
            if (y - 1, x) not in selected:
                perimeter += dx
            if (y + 1, x) not in selected:
                perimeter += dx
        result.append(Region(tuple(rects), area, perimeter))
    return tuple(sorted(result, key=lambda r: (r.bbox, r.rects)))


def union(polygons: Iterable) -> tuple[Region, ...]:
    values = tuple(polygons)
    return _regions(_mask(values)) if values else ()


def _binary(a: Iterable, b: Iterable, operation: str) -> tuple[Region, ...]:
    pa, pb = _polygons(tuple(a)), _polygons(tuple(b))
    if not pa or not pb:
        return union(pa) if operation == "subtract" else ()
    xs = np.unique(np.concatenate([p[:, 0] for p in pa + pb]))
    ys = np.unique(np.concatenate([p[:, 1] for p in pa + pb]))
    ma, mb = _mask(pa, xs, ys).occupied, _mask(pb, xs, ys).occupied
    occupied = ma & mb if operation == "intersect" else ma & ~mb
    return _regions(_Mask(xs, ys, occupied))


def intersect(a: Iterable, b: Iterable) -> tuple[Region, ...]:
    return _binary(a, b, "intersect")


def subtract(a: Iterable, b: Iterable) -> tuple[Region, ...]:
    return _binary(a, b, "subtract")


def region_polygons(regions: Iterable[Region]) -> tuple[np.ndarray, ...]:
    return tuple(rectangle_polygon(rect) for region in regions for rect in region.rects)


def touches_positive(a: Region, b: Region) -> bool:
    """Whether two regions overlap with nonzero area (not merely an edge)."""
    for x0, y0, x1, y1 in a.rects:
        for u0, v0, u1, v1 in b.rects:
            if min(x1, u1) > max(x0, u0) and min(y1, v1) > max(y0, v0):
                return True
    return False


def diffusion_terminal_geometry(region, channels):
    """Return one gate's junction area/perimeter in integer nanometre units.

    Magic apportions a source/drain region shared by multiple adjacent gates
    among those gates instead of charging its complete junction geometry to
    every transistor.  An unshared terminal therefore retains its full
    region.  Keep the calculation in nanometres until SPICE unit conversion
    so equal shares of integer-grid geometry remain deterministic.
    """
    x0, y0, x1, y1 = region.bbox
    adjacent = 0
    for channel in channels:
        cx0, cy0, cx1, cy1 = channel.bbox
        if (min(y1, cy1) > max(y0, cy0)
                and (cx1 == x0 or cx0 == x1)):
            adjacent += 1
    if adjacent == 0:
        raise ValueError(f"diffusion region at {region.bbox} has no adjacent channel")
    return region.area_nm2 / adjacent, region.perimeter_nm / adjacent
