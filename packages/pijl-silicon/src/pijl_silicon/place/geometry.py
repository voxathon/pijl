"""Exact DEF/LEF placement geometry.

DEF component coordinates are the macro origin *before* its orientation
transform, not the lower-left corner of the transformed outline.  Rows are
kept in the more convenient lower-left coordinate system by the legalizer;
these helpers are the single conversion between the two representations.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from importlib import import_module
from typing import Iterable


ORIENTATIONS = ("N", "S", "E", "W", "FN", "FS", "FE", "FW")


@dataclass(frozen=True, slots=True)
class Origin:
    x: int
    y: int


def transform(x: float, y: float, orientation: str) -> tuple[float, float]:
    """The DEF placement transform (also used by route.geometry)."""
    return {
        "N": (x, y), "S": (-x, -y), "E": (y, -x), "W": (-y, x),
        "FN": (-x, y), "FS": (x, -y), "FE": (y, x), "FW": (-y, -x),
    }[orientation]


def origin_for_corner(x: int, y: int, width: int, height: int,
                      orientation: str) -> tuple[int, int]:
    """Convert a transformed-outline lower-left corner to a DEF origin."""
    corners = (transform(0, 0, orientation),
               transform(width, 0, orientation),
               transform(0, height, orientation),
               transform(width, height, orientation))
    dx = -min(point[0] for point in corners)
    dy = -min(point[1] for point in corners)
    return x + int(dx), y + int(dy)


def corner_for_origin(x: int, y: int, width: int, height: int,
                      orientation: str) -> tuple[int, int, int, int]:
    """Return the exact transformed macro outline in integer DBU."""
    points = (transform(0, 0, orientation),
              transform(width, 0, orientation),
              transform(0, height, orientation),
              transform(width, height, orientation))
    return (x + int(min(point[0] for point in points)),
            y + int(min(point[1] for point in points)),
            x + int(max(point[0] for point in points)),
            y + int(max(point[1] for point in points)))


def placed_rect(numbers: Iterable[float], origin, orientation: str,
                units: int) -> tuple[int, int, int, int]:
    """Transform one LEF rectangle to absolute DEF DBU without float drift."""
    values = list(numbers)
    if len(values) < 4:
        raise ValueError("a LEF rectangle requires four coordinates")
    corners = []
    for index in (0, 2):
        point = transform(Fraction(str(values[index])),
                          Fraction(str(values[index + 1])), orientation)
        corners.append(point)
    result = (
        min(point[0] for point in corners) + Fraction(origin.x, units),
        min(point[1] for point in corners) + Fraction(origin.y, units),
        max(point[0] for point in corners) + Fraction(origin.x, units),
        max(point[1] for point in corners) + Fraction(origin.y, units),
    )
    # Match the established DEF/LEF consumer's integer-DBU conversion,
    # including macros whose half-DBU LEF dimensions need nearest rounding.
    return tuple(int(round(value * units)) for value in result)  # type: ignore[return-value]


@lru_cache(maxsize=None)
def _macro_pin_rectangles_key(path) -> dict[str, tuple[tuple[str, tuple[float, float, float, float]], ...]]:
    """Read every local LEF pin rectangle, including abutment power shapes.

    Power shapes can deliberately extend beyond a standard-cell outline at
    the ends of a row.  They are still real placed geometry and therefore
    participate in die containment, even though the macro outline remains
    the row/legalization footprint.
    """
    lef = import_module("pijl_silicon.io.lef")
    result = {}
    for macro in lef.read(path).macros:
        rectangles = []
        for pin in macro.pins:
            for port in pin.ports:
                for layer in port.layers:
                    for shape in layer.shapes:
                        if shape.kind == "RECT":
                            numbers = shape.numbers()
                            if len(numbers) >= 4:
                                rectangles.append((pin.name, tuple(numbers[:4])))
        result[macro.name] = tuple(rectangles)
    return result


def macro_pin_rectangles(pdk):
    return _macro_pin_rectangles_key(str(pdk.cell_lef_path))


def all_macro_pin_boxes(placement, rectangles) -> list[tuple[str, str, tuple[int, int, int, int]]]:
    """Return ``(instance, pin, absolute_box)`` for all real LEF pin RECTs."""
    boxes = []
    for placed in placement.cells:
        origin = Origin(placed.x, placed.y)
        for pin, local in rectangles.get(placed.cell.macro, ()):
            box = placed_rect(local, origin, placed.orientation,
                              placement.units_per_micron)
            if box[2] > box[0] and box[3] > box[1]:
                boxes.append((placed.cell.name, pin, box))
    return boxes


def placed_pin_overlaps(placement, rectangles) -> list[tuple[str, str, str, str, tuple[int, int, int, int]]]:
    """Return positive-area cross-instance LEF routing-pin intersections.

    Internal macro rectangles are intentional and are excluded. Same-net
    pairs are retained so connectivity union cannot hide over-abutted rows.
    """
    boxes = all_macro_pin_boxes(placement, rectangles)
    result = []
    for i, (a_cell, a_pin, a) in enumerate(boxes):
        for b_cell, b_pin, b in boxes[i + 1:]:
            if a_cell == b_cell:
                continue
            x0, y0 = max(a[0], b[0]), max(a[1], b[1])
            x1, y1 = min(a[2], b[2]), min(a[3], b[3])
            if x0 < x1 and y0 < y1:
                result.append((a_cell, a_pin, b_cell, b_pin, (x0, y0, x1, y1)))
    return result
