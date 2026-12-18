"""Exact source-cell terminal witnesses for LEF access rectangles.

LEF PORT rectangles are access abstractions.  In particular, sky130's cell
VGND/VPWR rectangles are not drawing polygons: their real terminal is a Magic
met1 path carrying source text, accessed through LI/MCON.  This module records
that source identity without manufacturing a routed layer, via or connection.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

import numpy as np

from ..io import gds as io
from .gds import ORIENT, TEXT_LAYERS


@dataclass(frozen=True, slots=True)
class SourceTerminalWitness:
    """One source-cell declaration supporting a placed LEF access point."""

    kind: str
    source_cell: str
    source_text: str
    source_text_identity: tuple[int, int]
    source_text_point_nm: tuple[int, int]
    source_path_identity: tuple[int, int]
    source_path_points_nm: tuple[tuple[int, int], ...]
    source_path_width_nm: int
    source_li_box_nm: tuple[int, int, int, int] | None = None
    source_contact_box_nm: tuple[int, int, int, int] | None = None

    def as_dict(self) -> dict:
        result = {
            "kind": self.kind,
            "source_cell": self.source_cell,
            "source_text": self.source_text,
            "source_text_identity": list(self.source_text_identity),
            "source_text_point_nm": list(self.source_text_point_nm),
            "source_path_identity": list(self.source_path_identity),
            "source_path_points_nm": [list(point) for point in self.source_path_points_nm],
            "source_path_width_nm": self.source_path_width_nm,
        }
        if self.source_li_box_nm is not None:
            result["source_li_box_nm"] = list(self.source_li_box_nm)
        if self.source_contact_box_nm is not None:
            result["source_contact_box_nm"] = list(self.source_contact_box_nm)
        return result


def _point_xy(point, orient: str) -> tuple[int, int]:
    """Apply the installed GDS orientation to one integer source point."""
    x, y = point
    angle, reflect = ORIENT[orient or "N"]
    if reflect:
        y = -y
    if angle == 90:
        x, y = -y, x
    elif angle == 180:
        x, y = -x, -y
    elif angle == 270:
        x, y = y, -x
    return x, y


def _integer_point(values) -> tuple[int, int] | None:
    result = []
    for value in values:
        number = Fraction(int(value))
        if number.denominator != 1:
            return None
        result.append(int(number))
    return tuple(result)


def _path_box(points: tuple[tuple[int, int], ...], width: int) -> tuple[int, int, int, int] | None:
    if len(points) != 2 or width <= 0 or width % 2:
        return None
    (x0, y0), (x1, y1) = points
    half = width // 2
    if y0 == y1:
        return min(x0, x1), y0 - half, max(x0, x1), y0 + half
    if x0 == x1:
        return x0 - half, min(y0, y1), x0 + half, max(y0, y1)
    return None


def _boundary_box(points) -> tuple[int, int, int, int] | None:
    pairs = tuple(_integer_point(point) for point in points)
    if any(point is None for point in pairs):
        return None
    xs = [point[0] for point in pairs]
    ys = [point[1] for point in pairs]
    box = min(xs), min(ys), max(xs), max(ys)
    return box if box[2] > box[0] and box[3] > box[1] else None


def _covers(box, point) -> bool:
    return box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]


def sky130_met1_terminal_witness(
    pdk, macro_name: str, pin_name: str, placement,
    unit: int, centre: tuple[int, int],
) -> SourceTerminalWitness | None:
    """Return a unique exact sky130 met1 source-terminal declaration.

    ``centre`` and the returned coordinates are integer DEF DBU.  The source
    cell is read read-only and flattened without adding or altering geometry.
    A terminal is accepted only when one exact source text, its met1 path,
    one covering LI path and one covering MCON boundary agree.  Ambiguous or
    damaged source data fails closed by returning ``None``.
    """
    source = io.read(pdk.cell_gds_path)
    cells = [item for item in source.structures if item.name == macro_name]
    if len(cells) != 1:
        return None
    layout = io.flatten_gds(source, macro_name, include_text=True)
    source_to_nm = Fraction(str(source.units[1])) * 1_000_000_000
    text_identity = (TEXT_LAYERS[pdk.name]["m1"][0], 5)
    drawing_identity = (TEXT_LAYERS[pdk.name]["m1"][0], 20)
    identities = {item.name: item.key for item in pdk.gds_layers()}
    li_identity = identities.get("li1")
    contact_identity = identities.get("mcon")
    if li_identity is None or contact_identity is None:
        return None

    texts = []
    paths = []
    li_paths = []
    contacts = []
    for shape in layout.shapes:
        identity = (shape.layer, shape.datatype)
        points = tuple(_integer_point(point) for point in shape.points)
        if any(point is None for point in points):
            return None
        if shape.kind == "text" and identity == text_identity and shape.text == pin_name:
            if len(points) != 1:
                return None
            texts.append(points[0])
        elif shape.kind == "path" and shape.width is not None:
            width = Fraction(int(shape.width)) * source_to_nm
            if width.denominator != 1:
                return None
            converted = []
            for point in points:
                pair = tuple(Fraction(value) * source_to_nm for value in point)
                if any(value.denominator != 1 for value in pair):
                    return None
                converted.append(tuple(int(value) for value in pair))
            item = (tuple(converted), int(width))
            if identity == drawing_identity:
                paths.append(item)
            elif identity == li_identity:
                li_paths.append(item)
        elif shape.kind == "boundary" and identity == contact_identity:
            box = _boundary_box([
                tuple(int(Fraction(value) * source_to_nm) for value in point)
                for point in points
            ])
            if box is not None:
                contacts.append(box)

    if len(set(texts)) != 1:
        return None
    source_centre = texts[0]
    source_paths = []
    source_lis = []
    source_contacts = []
    for points, width in paths:
        box = _path_box(points, width)
        if box is not None and _covers(box, source_centre):
            source_paths.append((points, width, box))
    for points, width in li_paths:
        box = _path_box(points, width)
        if box is not None and _covers(box, source_centre):
            source_lis.append(box)
    source_contacts = [box for box in contacts if _covers(box, source_centre)]
    if len(source_paths) != 1 or len(source_lis) != 1 or len(source_contacts) != 1:
        return None
    points_nm, width_nm, source_box = source_paths[0]
    # Check the declared LEF centre against the transformed source text.  A
    # zero GDS path width retains Magic's centreline identity; its source box
    # is intentionally not used as a fabricated metal polygon.
    transformed = _point_xy(source_centre, placement.orientation)
    expected = (placement.x + round(Fraction(transformed[0] * unit, 1000)),
                placement.y + round(Fraction(transformed[1] * unit, 1000)))
    if expected != centre:
        return None
    if not all(_covers(source_box, point) for point in (source_centre,)):
        return None

    def placed_box(box):
        corners = [_point_xy(point, placement.orientation)
                   for point in ((box[0], box[1]), (box[2], box[1]),
                                 (box[2], box[3]), (box[0], box[3]))]
        converted = [(placement.x + round(Fraction(x * unit, 1000)),
                      placement.y + round(Fraction(y * unit, 1000)))
                     for x, y in corners]
        return (min(x for x, _ in converted), min(y for _, y in converted),
                max(x for x, _ in converted), max(y for _, y in converted))

    def placed_points(points):
        return tuple((placement.x + round(Fraction(x * unit, 1000)),
                      placement.y + round(Fraction(y * unit, 1000)))
                     for x, y in (_point_xy(point, placement.orientation)
                                  for point in points))

    return SourceTerminalWitness(
        kind="sky130-met1-source-terminal",
        source_cell=macro_name,
        source_text=pin_name,
        source_text_identity=text_identity,
        source_text_point_nm=source_centre,
        source_path_identity=drawing_identity,
        source_path_points_nm=points_nm,
        source_path_width_nm=width_nm,
        source_li_box_nm=placed_box(source_lis[0]),
        source_contact_box_nm=placed_box(source_contacts[0]),
    )


__all__ = ["SourceTerminalWitness", "sky130_met1_terminal_witness"]


def physical_access(document, physical_pins, pdk) -> tuple[SourceTerminalWitness, ...]:
    """Return exact placed source-terminal witnesses for real supply ports.

    No witness means that extraction must retain its original strict source
    composite check.  Only a complete, unique, matching source declaration is
    exposed; this is evidence, not a request to weaken connectivity checks.
    """
    if pdk.name != "sky130":
        return ()
    components = {component.name: component for component in document.components}
    result = []
    seen = set()
    for pin in physical_pins:
        if pin.vertex[0] not in {"inverter", "register"}:
            continue
        instance, source_pin = pin.vertex[1], pin.vertex[2]
        component = components.get(instance)
        if component is None or source_pin not in {"VGND", "VPWR"}:
            continue
        # A degenerate abstract PORT rectangle identifies the source text
        # centre.  Non-degenerate rectangles already have ordinary geometry.
        if pin.x0 != pin.x1 or pin.y0 != pin.y1:
            continue
        witness = sky130_met1_terminal_witness(
            pdk, component.macro, source_pin, component.placement,
            document.units.distance_microns, (pin.x0, pin.y0))
        if witness is None:
            continue
        key = (instance, source_pin, witness.source_text_point_nm)
        if key not in seen:
            seen.add(key)
            result.append(witness)
    return tuple(result)
