"""Placement data model and exact validity/metric calculations."""
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any


@dataclass(frozen=True, slots=True)
class Cell:
    name: str
    kind: str
    macro: str
    width: int
    height: int
    pin_map: dict[str, str]


@dataclass(frozen=True, slots=True)
class PlacedCell:
    cell: Cell
    x: int
    y: int
    orientation: str = "N"


@dataclass(frozen=True, slots=True)
class Row:
    name: str
    site: str
    x: int
    y: int
    count: int
    orientation: str = "N"


@dataclass(slots=True)
class Placement:
    design: str
    pdk: str
    seed: int
    units_per_micron: int
    site_width: int
    site_height: int
    die_area: tuple[int, int, int, int]
    rows: tuple[Row, ...]
    cells: tuple[PlacedCell, ...]
    pins: tuple[dict[str, Any], ...]
    nets: tuple[dict[str, Any], ...]
    metrics: dict[str, Any]
    history: tuple[dict[str, Any], ...]
    # The cell netlist this placement realises, when placement rewrote it
    # (fanout buffering); None means the netlist it was given.
    source_netlist: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": "pijl-silicon-placement",
            "version": 1,
            "design": self.design,
            "pdk": self.pdk,
            "seed": self.seed,
            "units_per_micron": self.units_per_micron,
            "site": {"width": self.site_width, "height": self.site_height},
            "die_area": list(self.die_area),
            "rows": [{"name": r.name, "site": r.site, "x": r.x, "y": r.y,
                      "count": r.count, "orientation": r.orientation} for r in self.rows],
            "cells": [{"name": p.cell.name, "kind": p.cell.kind, "macro": p.cell.macro,
                       "x": p.x, "y": p.y, "orientation": p.orientation,
                       "width": p.cell.width, "height": p.cell.height,
                       "pin_map": dict(sorted(p.cell.pin_map.items()))} for p in self.cells],
            "pins": [dict(p) for p in self.pins],
            "nets": [{"name": n["name"], "connections": [list(c) for c in n["connections"]]}
                     for n in self.nets],
            "validity": validity(self),
            "metrics": self.metrics,
            "history": list(self.history),
        }

    def dumps_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"

    def def_document(self):
        from .defout import document
        return document(self)

    def dumps_def(self) -> str:
        from .defout import dumps
        return dumps(self)

    def write_def(self, path) -> None:
        from .defout import write
        write(self, path)


def positions(placement: Placement) -> dict[str, tuple[float, float]]:
    """Cell-centre and fixed boundary-port positions in integer DBU."""
    result: dict[str, tuple[float, float]] = {}
    from .geometry import corner_for_origin
    for placed in placement.cells:
        box = corner_for_origin(placed.x, placed.y, placed.cell.width,
                                placed.cell.height, placed.orientation)
        result[placed.cell.name] = (box[0] + box[2], box[1] + box[3])
    for pin in placement.pins:
        result["PIN:" + pin["name"]] = (2 * pin["x"], 2 * pin["y"])
    return result


def hpwl(placement: Placement) -> int:
    """Twice the centre-based HPWL in DBU (kept integral for exact diffs)."""
    xy = positions(placement)
    total = 0
    for net in placement.nets:
        points = []
        for cell, pin in net["connections"]:
            key = "PIN:" + pin if cell == "PIN" else cell
            points.append(xy[key])
        if len(points) < 2:
            continue
        xs, ys = zip(*points)
        total += max(xs) - min(xs) + max(ys) - min(ys)
    return total


def congestion(placement: Placement, bins: int = 8) -> dict[str, Any]:
    """Deterministic pin-bbox RUDY in exact, dimensionless fixed point.

    A net's bbox perimeter is distributed uniformly over the bins its bbox
    intersects.  This is an estimated placement diagnostic, not routed track
    utilization.  Fixed-point accumulation makes the metric reproducible and
    cheap enough to use as an annealing objective on every move.
    """
    from fractions import Fraction
    if isinstance(bins, bool) or not isinstance(bins, int) or bins < 1:
        raise ValueError("congestion bins must be a positive integer")
    x0, y0, x1, y1 = placement.die_area
    if x1 <= x0 or y1 <= y0:
        raise ValueError("congestion requires a positive die area")
    scale = 1_000_000
    bin_area = Fraction((x1 - x0) * (y1 - y0), bins * bins)
    density = [[Fraction(0) for _ in range(bins)] for _ in range(bins)]
    xy = positions(placement)
    for net in placement.nets:
        points = [xy["PIN:" + p if c == "PIN" else c] for c, p in net["connections"]]
        if len(points) < 2:
            continue
        xs, ys = zip(*points)
        lo_x, hi_x = Fraction(min(xs), 2), Fraction(max(xs), 2)
        lo_y, hi_y = Fraction(min(ys), 2), Fraction(max(ys), 2)
        ix0 = max(0, min(bins - 1, int((lo_x - x0) * bins / (x1 - x0))))
        ix1 = max(0, min(bins - 1, int((hi_x - x0) * bins / (x1 - x0))))
        iy0 = max(0, min(bins - 1, int((lo_y - y0) * bins / (y1 - y0))))
        iy1 = max(0, min(bins - 1, int((hi_y - y0) * bins / (y1 - y0))))
        weight = Fraction((hi_x - lo_x + hi_y - lo_y),
                          (ix1 - ix0 + 1) * (iy1 - iy0 + 1)) / bin_area
        for iy in range(iy0, iy1 + 1):
            for ix in range(ix0, ix1 + 1):
                density[iy][ix] += weight
    maximum = max(max(row) for row in density)
    mean = sum((sum(row) for row in density), Fraction(0)) / (bins * bins)
    return {"method": f"pin_bbox_rudy_{bins}x{bins}",
            "estimated_max": int(maximum * scale),
            "estimated_mean": int(mean * scale),
            "fixed_point_scale": scale}


def validity(placement: Placement, *, pdk=None) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    pdk_cells = pdk
    x0, y0, x1, y1 = placement.die_area

    def report(code: str, cell: str, message: str) -> None:
        errors.append({"code": code, "cell": cell, "message": message})
    seen: set[str] = set()
    rows_at_y: dict[int, list[Row]] = {}
    for row in placement.rows:
        rows_at_y.setdefault(row.y, []).append(row)
    rectangles = []
    from .geometry import corner_for_origin
    for p in placement.cells:
        c = p.cell
        outline = corner_for_origin(p.x, p.y, c.width, c.height, p.orientation)
        if c.name in seen:
            report("duplicate_component", c.name, f"duplicate component {c.name}")
        seen.add(c.name)
        if outline[0] < x0 or outline[1] < y0 or outline[2] > x1 or outline[3] > y1:
            report("outside_die", c.name, f"outside die: {c.name}")
        candidate_rows = rows_at_y.get(outline[1], ())
        if (not candidate_rows or
                not any(outline[0] >= row.x and outline[2] <= row.x + row.count * placement.site_width
                        and (outline[0] - row.x) % placement.site_width == 0
                        and row.orientation in {"N", "FS"} and p.orientation == row.orientation
                        for row in candidate_rows)):
            report("off_site", c.name, f"off site: {c.name}")
        if c.width % placement.site_width or c.height != placement.site_height:
            report("illegal_macro_size", c.name, f"illegal macro size: {c.name}")
        if p.orientation not in {"N", "FS"}:
            report("unsupported_orientation", c.name, f"unsupported orientation: {c.name}")
        rectangles.append((*outline, c.name))
    rectangles.sort(key=lambda r: (r[0], r[1], r[4]))
    for i, a in enumerate(rectangles):
        for b in rectangles[i + 1:]:
            if b[0] >= a[2]:
                break
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                report("overlap", a[4], f"overlap: {a[4]} {b[4]}")
    pin_names: set[str] = set()
    # IHP edge-centred terminals cannot contain a complete M1/M2 via.  Their
    # access points are one full site inside the left/right core boundary.
    access_x0 = x0 + placement.site_width if placement.pdk == "ihp-sg13g2" else x0
    access_x1 = x1 - placement.site_width if placement.pdk == "ihp-sg13g2" else x1
    pin_points: dict[tuple[int, int], str] = {}
    for pin in placement.pins:
        name = pin["name"]
        point = (pin["x"], pin["y"])
        if name in pin_names:
            report("duplicate_pin", name, f"duplicate top-level pin {name}")
        pin_names.add(name)
        if not (isinstance(pin["x"], int) and isinstance(pin["y"], int)):
            report("off_grid_pin", name, f"non-integer top-level pin: {name}")
        elif not (x0 <= pin["x"] <= x1 and y0 <= pin["y"] <= y1):
            report("outside_die", name, f"top-level pin outside die: {name}")
        elif not (pin["x"] in {access_x0, access_x1} or pin["y"] in {y0, y1}):
            report("non_boundary_pin", name, f"top-level pin not on die boundary: {name}")
        if point in pin_points:
            report("pin_overlap", name,
                   f"top-level pins share a terminal: {pin_points[point]} {name}")
        else:
            pin_points[point] = name
        matches = [net["name"] for net in placement.nets
                   if any(cell == "PIN" and terminal == name
                          for cell, terminal in net["connections"])]
        if len(matches) != 1:
            report("pin_net_membership", name,
                   f"top-level pin {name} belongs to {len(matches)} nets, expected one")

    occupied = sum(p.cell.width * p.cell.height for p in placement.cells)
    core = sum(r.count * placement.site_width * placement.site_height for r in placement.rows)
    counts = {code: sum(e["code"] == code for e in errors)
              for code in ("overlap", "off_site", "outside_die", "illegal_macro_size",
                           "duplicate_component", "unsupported_orientation",
                           "duplicate_pin", "off_grid_pin", "non_boundary_pin",
                           "pin_overlap", "pin_net_membership", "outside_die_pin")}
    if pdk_cells:
        from .geometry import all_macro_pin_boxes, macro_pin_rectangles
        for instance, pin, box in all_macro_pin_boxes(
                placement, macro_pin_rectangles(pdk_cells)):
            if box[0] < x0 or box[1] < y0 or box[2] > x1 or box[3] > y1:
                report("outside_die_pin", f"{instance}.{pin}",
                       f"placed LEF pin outside die: {instance}.{pin}")
    return {"valid": not errors, "errors": errors, **counts,
            "overlaps": counts["overlap"], "utilization": occupied / core if core else 0.0}
