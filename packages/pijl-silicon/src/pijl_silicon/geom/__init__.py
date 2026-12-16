"""Geometry primitives for pijl-silicon.

All geometry is stored as :class:`numpy.ndarray` data (shape ``(N, 2)`` for
point arrays, shape ``(N, 4)`` for ``xlo, ylo, xhi, yhi`` boxes).  Database
units are integers; conversions to/from microns happen at the I/O boundary.
There is no per-point Python loop on hot paths.
"""

from .shapes import (
    bbox_of,
    bounds,
    boxes,
    polygon_area,
    polygon_bbox,
    polygon_centroid,
    polygons_bbox,
    polygons_area,
    rect_polygon,
    rect_to_polygon,
    translate,
    validate_polygon,
)
from .spatial import SpatialIndex

__all__ = [
    "SpatialIndex",
    "bbox_of",
    "bounds",
    "boxes",
    "polygon_area",
    "polygon_bbox",
    "polygon_centroid",
    "polygon_centroid",
    "polygons_area",
    "polygons_bbox",
    "rect_polygon",
    "rect_to_polygon",
    "translate",
    "validate_polygon",
]
