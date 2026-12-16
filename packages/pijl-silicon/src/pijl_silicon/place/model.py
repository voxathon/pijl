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
    for placed in placement.cells:
        result[placed.cell.name] = (2 * placed.x + placed.cell.width,
                                    2 * placed.y + placed.cell.height)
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
    """A deterministic pin-bbox RUDY estimate, explicitly not routed demand.

    Each multi-pin net distributes its bbox perimeter over the grid bins it
    intersects.  This is a placement diagnostic, not a track-utilisation claim.
    """
    import numpy as np
    x0, y0, x1, y1 = placement.die_area
    density = np.zeros((bins, bins), dtype=np.float64)
    xy = positions(placement)
    for net in placement.nets:
        points = [xy["PIN:" + p if c == "PIN" else c] for c, p in net["connections"]]
        if len(points) < 2:
            continue
        xs, ys = zip(*points)
        lo_x, hi_x = min(xs) / 2, max(xs) / 2
        lo_y, hi_y = min(ys) / 2, max(ys) / 2
        ix0 = max(0, min(bins - 1, int((lo_x - x0) * bins / (x1 - x0))))
        ix1 = max(0, min(bins - 1, int((hi_x - x0) * bins / (x1 - x0))))
        iy0 = max(0, min(bins - 1, int((lo_y - y0) * bins / (y1 - y0))))
        iy1 = max(0, min(bins - 1, int((hi_y - y0) * bins / (y1 - y0))))
        weight = ((hi_x - lo_x) + (hi_y - lo_y)) / max(1, (ix1 - ix0 + 1) * (iy1 - iy0 + 1))
        density[iy0:iy1 + 1, ix0:ix1 + 1] += weight
    area = ((x1 - x0) / bins) * ((y1 - y0) / bins)
    normalized = density / area
    return {"method": "pin_bbox_rudy_8x8", "estimated_max": float(normalized.max()),
            "estimated_mean": float(normalized.mean())}


def validity(placement: Placement) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    x0, y0, x1, y1 = placement.die_area

    def report(code: str, cell: str, message: str) -> None:
        errors.append({"code": code, "cell": cell, "message": message})
    seen: set[str] = set()
    rows_at_y: dict[int, list[Row]] = {}
    for row in placement.rows:
        rows_at_y.setdefault(row.y, []).append(row)
    rectangles = []
    for p in placement.cells:
        c = p.cell
        if c.name in seen:
            report("duplicate_component", c.name, f"duplicate component {c.name}")
        seen.add(c.name)
        if p.x < x0 or p.y < y0 or p.x + c.width > x1 or p.y + c.height > y1:
            report("outside_die", c.name, f"outside die: {c.name}")
        candidate_rows = rows_at_y.get(p.y, ())
        if ((p.y - y0) % placement.site_height or not candidate_rows or
                not any(p.x >= row.x and p.x + c.width <= row.x + row.count * placement.site_width
                        and (p.x - row.x) % placement.site_width == 0
                        and row.orientation in {"N", "FS"} and p.orientation == row.orientation
                        for row in candidate_rows)):
            report("off_site", c.name, f"off site: {c.name}")
        if c.width % placement.site_width or c.height != placement.site_height:
            report("illegal_macro_size", c.name, f"illegal macro size: {c.name}")
        if p.orientation not in {"N", "FS"}:
            report("unsupported_orientation", c.name, f"unsupported orientation: {c.name}")
        rectangles.append((p.x, p.y, p.x + c.width, p.y + c.height, c.name))
    rectangles.sort(key=lambda r: (r[0], r[1], r[4]))
    for i, a in enumerate(rectangles):
        for b in rectangles[i + 1:]:
            if b[0] >= a[2]:
                break
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                report("overlap", a[4], f"overlap: {a[4]} {b[4]}")
    occupied = sum(p.cell.width * p.cell.height for p in placement.cells)
    core = sum(r.count * placement.site_width * placement.site_height for r in placement.rows)
    counts = {code: sum(e["code"] == code for e in errors)
              for code in ("overlap", "off_site", "outside_die", "illegal_macro_size",
                           "duplicate_component", "unsupported_orientation")}
    return {"valid": not errors, "errors": errors, **counts,
            "overlaps": counts["overlap"], "utilization": occupied / core if core else 0.0}
