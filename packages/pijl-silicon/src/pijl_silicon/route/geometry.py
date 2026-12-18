"""LEF placement geometry and exact DBU routing access helpers.

This module deliberately has no PDK-name special cases.  LEF coordinates are
micrometres; all returned coordinates are integer DEF database units.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil, floor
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


def pin_access(rects: Sequence[tuple[int, tuple[int, int, int, int]]],
               layers, unit: int, point_type) -> tuple[PinAccess, ...]:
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
    return tuple(sorted(out, key=lambda a: a.point))


def routed_pin_access(rects, physical_pins, connection, layers, unit, point_type):
    """Return terminal tracks without aliasing a source-backed pin vertex.

    A route vertex and a placed physical-pin vertex have different identities.
    If a preferred track lands exactly on the physical pin's source-box centre,
    retain the other real tracks in that same rectangle instead of creating an
    ambiguous coincident graph vertex.  A terminal with no distinct access is
    unroutable; never move the source pin or silently collapse the identities.
    """
    access = list(pin_access(rects, layers, unit, point_type))
    reserved = {(pin.layer.lower(), pin.point) for pin in physical_pins
                if (pin.instance, pin.pin) == connection}
    if not reserved:
        return tuple(access)
    distinct = [item for item in access
                if (layers[item.point.layer].name.lower(),
                    (item.point.x, item.point.y)) not in reserved]
    if access and not distinct:
        raise ValueError(
            f"terminal {connection[0]}/{connection[1]} has no route access "
            "distinct from its physical source-pin vertex")
    return tuple(distinct)



def physical_pin_geometry(doc, macros: Mapping[str, object], layers) -> tuple[PhysicalPin, ...]:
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
                        vertex = f"{comp.name}/{pin.name}:{source_layer}:{index}"
                        out.append(PhysicalPin(vertex, comp.name, pin.name,
                                               pin.name, source_layer, point, box))
                        index += 1
    return tuple(out)
