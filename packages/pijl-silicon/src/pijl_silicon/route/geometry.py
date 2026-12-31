"""LEF placement geometry and exact DBU routing access helpers.

This module deliberately has no PDK-name special cases.  LEF coordinates are
micrometres; all returned coordinates are integer DEF database units.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil, floor
from fractions import Fraction

import numpy as np
from typing import Iterable, Mapping, Sequence


@dataclass(frozen=True, slots=True)
class PinAccess:
    """One track inside one real LEF pin rectangle."""

    point: object
    box: tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class Geometry:
    """Placed routing-layer terminal and obstruction rectangles."""

    pins: dict[tuple[str, str], tuple[tuple[int, tuple[int, int, int, int]], ...]]
    blockers: dict[int, tuple[tuple[int, int, int, int], ...]]


@dataclass(frozen=True, slots=True)
class PhysicalPin:
    """One source LEF physical supply/well rectangle in placed coordinates.

    ``net`` is the instance-local physical terminal name.  This record is not
    a DEF net or a claim that separate instances are electrically connected.
    ``layer`` is a source LEF name because wells have no routing-track index.
    ``point`` is normally the source-box centre.  A source-backed composite
    pin may instead provide its exact met1 path/text witness; its LEF box is
    retained unchanged as the access/obstruction extent.
    """

    vertex: str
    instance: str
    pin: str
    net: str
    layer: str
    point: tuple[int, int]
    box: tuple[int, int, int, int]


def transform(x: float, y: float, orientation: str) -> tuple[float, float]:
    """Apply the same DEF origin transform used by placement and GDS.

    DEF component coordinates name the untransformed macro origin.  In
    particular, FN reflects x and FS reflects y; row placement relies on that
    distinction.  Keep this table identical to ``place.geometry.transform``.
    """
    return {
        "N": (x, y), "S": (-x, -y), "E": (y, -x), "W": (-y, x),
        "FN": (-x, y), "FS": (x, -y), "FE": (y, x), "FW": (-y, -x),
    }[orientation]


def placed_box(numbers: Sequence[float], placement, orientation: str,
               unit: int) -> tuple[int, int, int, int]:
    """Transform both corners, preserving the exact integer DBU convention."""
    corners = [transform(numbers[i], numbers[i + 1], orientation)
               for i in (0, 2)]
    values = (min(p[0] for p in corners) + placement.x / unit,
              min(p[1] for p in corners) + placement.y / unit,
              max(p[0] for p in corners) + placement.x / unit,
              max(p[1] for p in corners) + placement.y / unit)
    return tuple(int(round(v * unit)) for v in values)  # type: ignore[return-value]


def _routing_rectangles(blocks: Iterable, layer_names: Mapping[str, int],
                        placement, orientation: str, unit: int):
    for block in blocks:
        for layer in block.layers:
            if layer.name not in layer_names:
                continue
            for shape in layer.shapes:
                if shape.kind != "RECT":
                    continue
                numbers = shape.numbers()
                if len(numbers) < 4:
                    continue
                box = placed_box(numbers, placement, orientation, unit)
                if box[2] > box[0] and box[3] > box[1]:
                    yield layer_names[layer.name], box


def macro_geometry(doc, macros: Mapping[str, object], layer_names: Mapping[str, int]) -> Geometry:
    """Read pin *and* OBS rectangles for every placed standard cell."""
    unit = doc.units_per_micron
    if not unit or unit <= 0:
        raise ValueError("placed DEF requires a positive UNITS DISTANCE MICRONS value")
    pins: dict[tuple[str, str], tuple[tuple[int, tuple[int, int, int, int]], ...]] = {}
    blockers: dict[int, list[tuple[int, int, int, int]]] = {}
    for comp in doc.components:
        place = comp.placement
        if place is None or place.status == "UNPLACED":
            raise ValueError(f"component {comp.name} is not placed")
        try:
            macro = macros[comp.macro]
        except KeyError as exc:
            raise ValueError(f"component {comp.name} references absent LEF macro {comp.macro}") from exc
        orientation = place.orientation or "N"
        if orientation not in {"N", "S", "E", "W", "FN", "FS", "FE", "FW"}:
            raise ValueError(f"unsupported orientation {orientation} for {comp.name}")
        for pin in macro.pins:  # type: ignore[attr-defined]
            rects = tuple(_routing_rectangles(pin.ports, layer_names, place, orientation, unit))
            if rects:
                pins[(comp.name, pin.name)] = rects
            for index, box in _routing_rectangles(pin.obstructions, layer_names, place, orientation, unit):
                blockers.setdefault(index, []).append(box)
        for index, box in _routing_rectangles(macro.obstructions, layer_names, place, orientation, unit):  # type: ignore[attr-defined]
            blockers.setdefault(index, []).append(box)
    return Geometry(pins, {i: tuple(sorted(set(v))) for i, v in blockers.items()})


# PIJL_OFFGRID_PIN_VIAS=1: a pin with no track of its own layer also gets
# via sites (see pin_access), and the search may put a via there.  Opt-in:
# the default keeps such pins wire-only, as sky130's li1 tests expect.
OFFGRID_PIN_VIAS = __import__("os").environ.get("PIJL_OFFGRID_PIN_VIAS") == "1"


def pin_access(rects: Sequence[tuple[int, tuple[int, int, int, int]]],
               layers, unit: int, point_type, *, source_tracks=False) -> tuple[PinAccess, ...]:
    """Return every usable track/rectangle pair, never a collapsed pin centre.

    Keeping the rectangle with the point is important: a candidate can then
    connect to its own terminal without crossing a different terminal or OBS.
    """
    out: list[PinAccess] = []
    for layer_index, box in rects:
        layer = layers[layer_index]
        step = layer.pitch * unit
        base = layer.offset * unit
        if step <= 0:
            raise ValueError("routing pitch must be positive")
        axis = 0 if layer.direction == "VERTICAL" else 1
        lo, hi = box[axis], box[axis + 2]
        first, last = ceil((lo - base) / step), floor((hi - base) / step)
        for track in range(first, last + 1):
            value = int(round(base + track * step))
            if axis == 0:
                point = point_type(layer_index, value, (box[1] + box[3]) // 2)
            else:
                point = point_type(layer_index, (box[0] + box[2]) // 2, value)
            out.append(PinAccess(point, box))
        if source_tracks and first <= last:
            # A multi-track pin is a continuous source access rectangle, not
            # only its centre track.  Every preferred track remains an entry
            # point.  For a via-capable entry, use the exact Cartesian product
            # of the vertical and horizontal *source* routing tracks contained
            # in this rectangle, including the source layer's orthogonal
            # tracks.  Each projected point stays on the same source rectangle;
            # via_clear independently checks both layers' grids and enclosures.
            preferred = {point_type(layer_index, value, (box[1] + box[3]) // 2)
                         if axis == 1 else
                         point_type(layer_index, (box[0] + box[2]) // 2, value)
                         for value in (int(round(base + track * step))
                                       for track in range(first, last + 1))}
            tracks = {}
            for other in layers:
                other_axis = 0 if other.direction == "VERTICAL" else 1
                other_step = other.pitch * unit
                other_base = other.offset * unit
                lo, hi = box[other_axis], box[other_axis + 2]
                values = [int(round(other_base + track * other_step))
                          for track in range(ceil((lo - other_base) / other_step),
                                             floor((hi - other_base) / other_step) + 1)]
                tracks.setdefault(other_axis, []).extend(values)
            for x in sorted(set(tracks.get(0, []))):
                for y in sorted(set(tracks.get(1, []))):
                    point = point_type(layer_index, x, y)
                    if point not in preferred:
                        out.append(PinAccess(point, box))
        if first > last:
            # Some real sky130 li1 signal-pin rectangles deliberately lie
            # between preferred-direction tracks.  Retain their exact centre
            # as an electrical entry point, not as a via site.  The A* graph
            # includes this coordinate and can escape along the pin to an
            # actual track; via_clear independently requires both layers to
            # be on-grid, so the off-grid centre can never acquire a via.
            if axis == 0:
                point = point_type(layer_index, (box[0] + box[2]) // 2,
                                   (box[1] + box[3]) // 2)
            else:
                point = point_type(layer_index, (box[0] + box[2]) // 2,
                                   (box[1] + box[3]) // 2)
            out.append(PinAccess(point, box))
            if not OFFGRID_PIN_VIAS:
                continue
            # A pin between two tracks of its own layer (GF180's flip-flop
            # CLK, a 0.39 um metal 1 strip between 0.56 um tracks) can still
            # take a via whose pad lands wholly on the pin, at the pin's
            # centre line and on a track of a neighbouring layer that runs
            # the other way.  Those via sites are entry points too; the
            # search allows the off-grid via only there (see grid.py).
            other_axis = 1 - axis
            for other in layers:
                if abs(other.index - layer.index) != 1:
                    continue
                if (0 if other.direction == "VERTICAL" else 1) != other_axis:
                    continue
                other_step = other.pitch * unit
                other_base = other.offset * unit
                lo, hi = box[other_axis], box[other_axis + 2]
                for track in range(ceil((lo - other_base) / other_step),
                                   floor((hi - other_base) / other_step) + 1):
                    value = int(round(other_base + track * other_step))
                    if axis == 1:
                        site = point_type(layer_index, value, (box[1] + box[3]) // 2)
                    else:
                        site = point_type(layer_index, (box[0] + box[2]) // 2, value)
                    if site != point:
                        out.append(PinAccess(site, box))
    return tuple(sorted(out, key=lambda a: a.point))



def source_access_geometry(pdk, doc, macros, layers):
    """Return exact composite-pin access witnesses in placed DEF DBU.

    sky130 supply LEF rectangles abstract met1 paths over LI/MCON.  Their
    centres are not necessarily on the actual met1 path.  For each candidate,
    require the unmodified child GDS's unique met1 texttype-5 label, actual
    met1 path coverage, and actual LI and MCON boundaries at that same point.
    The point must also be inside its exact placed LEF access rectangle.

    Only ``(instance, pin, LEF-layer) -> (point, box)`` witnesses are returned.
    Missing, duplicate, malformed, or incomplete source geometry yields no
    witness.  In particular this never creates a met1 boundary or an
    electrical connection, and non-sky130 PDKs are left entirely unchanged.
    """
    if pdk.name != "sky130":
        return {}
    from ..io import gds
    identities = {item.name: item.key for item in pdk.gds_layers()}
    try:
        m1 = identities["m1"]
        li1 = identities["li1"]
        mcon = identities["mcon"]
    except KeyError:
        return {}
    unit = doc.units_per_micron
    layouts = {}
    result = {}

    def place(point, placement, orientation, scale=Fraction(1)):
        # Apply the integer DEF transform after exact source-unit scaling.
        x, y = (Fraction(int(value)) * scale for value in point)
        x, y = transform(x, y, orientation)
        return x + placement.x, y + placement.y

    def polygon_contains(points, point):
        """Closed Manhattan polygon containment, including collinear edges."""
        x, y = point
        vertices = [tuple(map(int, value)) for value in points]
        for a, b in zip(vertices, vertices[1:] + vertices[:1]):
            x0, y0 = a
            x1, y1 = b
            if (x0 == x1 == x and min(y0, y1) <= y <= max(y0, y1)) or (
                    y0 == y1 == y and min(x0, x1) <= x <= max(x0, x1)):
                return True
        # For an orthogonal polygon, count only upward crossings strictly to
        # the right.  Collinear edges were handled above, and half-open
        # vertical extents prevent a shared vertex from counting twice.
        return sum(1 for (x0, y0), (x1, y1) in
                   zip(vertices, vertices[1:] + vertices[:1])
                   if x0 == x1 and x0 > x and min(y0, y1) <= y < max(y0, y1)
                   and y1 > y0) % 2 == 1

    def path_contains(shape, point):
        points = [tuple(map(int, value)) for value in shape.points]
        width = shape.width
        if width is None or width < 0 or len(points) < 2:
            return False
        # Installed sky130 met1 supply paths are square-ended and horizontal.
        # Require the exact text witness to be on a segment, not merely near it.
        return any(y0 == y1 == point[1]
                   and min(x0, x1) - width // 2 <= point[0] <= max(x0, x1) + width // 2
                   for (x0, y0), (x1, y1) in zip(points, points[1:]))

    for component in doc.components:
        placement = component.placement
        if placement is None or placement.status not in {"PLACED", "FIXED"}:
            continue
        orientation = placement.orientation or "N"
        macro = macros.get(component.macro)
        if macro is None:
            continue
        if component.macro not in layouts:
            try:
                layout = gds.flatten_gds(gds.read(pdk.cell_gds_path),
                                         component.macro, include_text=True)
                # Convert only relevant shapes below.  Whole-cell conversion
                # may reject unrelated fractional-DEF source geometry.
                layouts[component.macro] = layout
            except (KeyError, ValueError):
                layouts[component.macro] = None
        layout = layouts[component.macro]
        if layout is None:
            continue
        scale = Fraction(unit, layout.dbu_per_um)
        shapes = list(layout.shapes)
        for pin in macro.pins:
            if pin.use not in {"POWER", "GROUND"}:
                continue
            for port in pin.ports:
                for layer in port.layers:
                    if layer.name.lower() != "met1":
                        continue
                    boxes = []
                    for shape in layer.shapes:
                        if shape.kind != "RECT" or len(shape.numbers()) < 4:
                            continue
                        box = placed_box(shape.numbers(), placement, orientation, unit)
                        if box[2] > box[0] and box[3] > box[1]:
                            boxes.append(box)
                    if len(boxes) != 1:
                        continue
                    box = boxes[0]
                    labels = [shape for shape in shapes
                              if shape.kind == "text" and shape.text == pin.name
                              and shape.identity == (m1[0], 5)
                              and shape.path == (component.macro,)
                              and len(shape.points) == 1]
                    if len(labels) != 1:
                        continue
                    point = place(labels[0].points[0], placement, orientation, scale)
                    if any(value.denominator != 1 for value in point):
                        continue
                    point = tuple(int(value) for value in point)
                    if not (box[0] <= point[0] <= box[2]
                            and box[1] <= point[1] <= box[3]):
                        continue
                    def covering(identity):
                        found = []
                        for shape in shapes:
                            if shape.kind != "boundary" or shape.identity != identity:
                                continue
                            points = [place(value, placement, orientation, scale)
                                      for value in shape.points]
                            if any(value.denominator != 1 for vertex in points for value in vertex):
                                continue
                            points = [tuple(map(int, vertex)) for vertex in points]
                            if polygon_contains(points, point):
                                found.append(shape)
                        return found
                    paths = [shape for shape in shapes
                             if shape.kind == "path" and shape.identity == m1]
                    scaled_paths = []
                    for shape in paths:
                        points = [place(value, placement, orientation, scale)
                                  for value in shape.points]
                        width = Fraction(shape.width) * scale
                        if (any(value.denominator != 1 for vertex in points for value in vertex)
                                or width.denominator != 1):
                            continue
                        scaled = type(shape)(shape.layer, shape.datatype,
                            np.asarray([[int(value) for value in vertex]
                                                        for vertex in points]),
                            shape.path, shape.properties, shape.kind, int(width), shape.text)
                        if path_contains(scaled, point):
                            scaled_paths.append(scaled)
                    if len(scaled_paths) != 1 or not covering(li1) or not covering(mcon):
                        continue
                    result[(component.name, pin.name, layer.name)] = (point, box)
    return result

def physical_pin_geometry(doc, macros: Mapping[str, object], layers,
                          source_witnesses=None) -> tuple[PhysicalPin, ...]:
    """Expose placed LEF POWER/GROUND PORTs without inventing connectivity.

    Routing-metal and explicit Nwell/Pwell rectangles are retained.  The
    vertex is the centre of its own source rectangle, never a Magic point,
    GDS label, neighbouring pin, or extractor-generated attachment.  Wells
    are physical instance geometry only; this function does not route them.
    """
    unit = doc.units_per_micron
    if not unit or unit <= 0:
        raise ValueError("placed DEF requires a positive UNITS DISTANCE MICRONS value")
    supported = {layer.name.lower(): layer.name for layer in layers}
    supported.update({"nwell": "Nwell", "pwell": "Pwell"})
    out: list[PhysicalPin] = []
    for comp in doc.components:
        place = comp.placement
        if place is None or place.status == "UNPLACED":
            raise ValueError(f"component {comp.name} is not placed")
        try:
            macro = macros[comp.macro]
        except KeyError as exc:
            raise ValueError(f"component {comp.name} references absent LEF macro {comp.macro}") from exc
        orientation = place.orientation or "N"
        if orientation not in {"N", "S", "E", "W", "FN", "FS", "FE", "FW"}:
            raise ValueError(f"unsupported orientation {orientation} for {comp.name}")
        for pin in macro.pins:  # type: ignore[attr-defined]
            if pin.use not in {"POWER", "GROUND"}:
                continue
            index = 0
            for port in pin.ports:
                for layer in port.layers:
                    source_layer = supported.get(layer.name.lower())
                    if source_layer is None:
                        continue
                    for shape in layer.shapes:
                        if shape.kind != "RECT":
                            continue
                        numbers = shape.numbers()
                        if len(numbers) < 4:
                            continue
                        box = placed_box(numbers, place, orientation, unit)
                        if box[2] <= box[0] or box[3] <= box[1]:
                            continue
                        point = ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
                        if source_witnesses is not None:
                            witness = source_witnesses.get((comp.name, pin.name, layer.name))
                            if witness is not None and witness[1] == box:
                                point = witness[0]
                        vertex = f"{comp.name}/{pin.name}:{source_layer}:{index}"
                        out.append(PhysicalPin(vertex, comp.name, pin.name,
                                               pin.name, source_layer, point, box))
                        index += 1
    return tuple(out)
