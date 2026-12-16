"""Vectorised polygon and bounding-box helpers (pure Python + numpy)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np

Points = np.ndarray
Boxes = np.ndarray


def boxes(values: Iterable[Sequence[float]] | np.ndarray) -> Boxes:
    """Return an ``(N, 4)`` float array of ``xlo, ylo, xhi, yhi`` boxes.

    ``(0, 4)`` is returned for empty input rather than an unshaped array.
    """

    arr = np.asarray(list(values) if not isinstance(values, np.ndarray) else values)
    if arr.size == 0:
        return np.empty((0, 4), dtype=float)
    arr = arr.reshape((-1, 4))
    lo = np.minimum(arr[:, :2], arr[:, 2:])
    hi = np.maximum(arr[:, :2], arr[:, 2:])
    return np.concatenate((lo, hi), axis=1)


def rect_to_polygon(box: Sequence[float]) -> Points:
    """Return a closed, counter-clockwise 5-point rectangle polygon."""

    xlo, ylo, xhi, yhi = (float(v) for v in box)
    return np.array(
        [[xlo, ylo], [xhi, ylo], [xhi, yhi], [xlo, yhi], [xlo, ylo]],
        dtype=float,
    )


def rect_polygon(box: Sequence[float]) -> Points:
    """Alias for :func:`rect_to_polygon`."""

    return rect_to_polygon(box)


def polygon_bbox(points: Points) -> Boxes:
    """Bounding box of an ``(N, 2)`` polygon, as a one-row box array."""

    arr = np.asarray(points, dtype=float).reshape((-1, 2))
    if arr.shape[0] == 0:
        return np.empty((0, 4), dtype=float)
    return np.array(
        [[arr[:, 0].min(), arr[:, 1].min(), arr[:, 0].max(), arr[:, 1].max()]],
        dtype=float,
    )


def polygons_bbox(polygons: Sequence[Points]) -> Boxes:
    """One bounding box per polygon, without a Python per-point loop."""

    if not polygons:
        return np.empty((0, 4), dtype=float)
    out = np.empty((len(polygons), 4), dtype=float)
    for i, poly in enumerate(polygons):
        box = polygon_bbox(poly)
        if box.shape[0] == 0:
            out[i] = np.nan
        else:
            out[i] = box[0]
    return out


def bounds(polygons: Sequence[Points]) -> Boxes:
    """Overall bounding box of a sequence of polygons."""

    nonempty = [np.asarray(p).reshape((-1, 2)) for p in polygons if len(p)]
    if not nonempty:
        return np.empty((0, 4), dtype=float)
    return polygon_bbox(np.concatenate(nonempty, axis=0))


def bbox_of(boxes_array: Boxes) -> Boxes:
    """Overall bounding box of an ``(N, 4)`` box array."""

    arr = boxes(boxes_array)
    if arr.shape[0] == 0:
        return arr
    return np.array(
        [[arr[:, 0].min(), arr[:, 1].min(), arr[:, 2].max(), arr[:, 3].max()]],
        dtype=float,
    )


def polygon_area(points: Points, *, signed: bool = False) -> float:
    """Area via the shoelace formula.  Closed and open rings both work."""

    arr = np.asarray(points, dtype=float).reshape((-1, 2))
    if arr.shape[0] < 3:
        return 0.0
    x, y = arr[:, 0], arr[:, 1]
    twice = float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    return 0.5 * twice if signed else abs(0.5 * twice)


def polygons_area(polygons: Sequence[Points]) -> float:
    return float(sum(polygon_area(p) for p in polygons))


def polygon_centroid(points: Points) -> Points:
    """Area centroid of a simple polygon (falls back to the mean for zero area)."""

    arr = np.asarray(points, dtype=float).reshape((-1, 2))
    if arr.shape[0] == 0:
        return np.array([np.nan, np.nan])
    x, y = arr[:, 0], arr[:, 1]
    cross = x * np.roll(y, -1) - np.roll(x, -1) * y
    area6 = 3.0 * float(cross.sum())
    if abs(area6) < 1e-20:
        return arr.mean(axis=0)
    return np.array(
        [
            float(np.dot(x + np.roll(x, -1), cross) / area6),
            float(np.dot(y + np.roll(y, -1), cross) / area6),
        ]
    )


def translate(points: Points, dx: float, dy: float) -> Points:
    arr = np.array(points, copy=True)
    arr[..., 0] += dx
    arr[..., 1] += dy
    return arr


def validate_polygon(points: Points, *, closed: bool = True) -> None:
    """Raise ``ValueError`` when a polygon cannot be represented in GDS."""

    arr = np.asarray(points)
    if arr.ndim != 2 or arr.shape[1] != 2:
        raise ValueError(f"polygon must have shape (N, 2), got {arr.shape}")
    if arr.shape[0] < (4 if closed else 3):
        raise ValueError("polygon needs at least 3 vertices (4 points when closed)")
    if closed and not np.array_equal(arr[0], arr[-1]):
        raise ValueError("GDS boundary must repeat its first point at the end")
    if not np.all(np.isfinite(arr)):
        raise ValueError("polygon coordinates must be finite")
