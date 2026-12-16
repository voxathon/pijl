"""Deterministic, headless SVG rendering for GDS layouts.

No GUI toolkit is used.  Coordinates remain GDS database units until one final
view-box transform; structure references are expanded with their full rotation,
reflection and magnification transforms.  Unknown layers get stable palette
colors rather than being dropped.
"""
from __future__ import annotations

from dataclasses import dataclass
import html
import math
import os
from typing import Iterable

import numpy as np

from .io import gds


@dataclass(frozen=True, slots=True)
class RenderStyle:
    fill: str
    stroke: str = "none"
    opacity: float = 0.8


def default_layer_style(layer: int, datatype: int = 0) -> RenderStyle:
    """Stable color derived from the complete layer/datatype identity."""
    # A small integer mixer avoids Python's process-randomized hash().
    value = (int(layer) * 0x9E3779B1 + int(datatype) * 0x85EBCA6B) & 0xFFFFFFFF
    value ^= value >> 16
    value = (value * 0x7FEB352D) & 0xFFFFFFFF
    value ^= value >> 15
    hue = value % 360
    return RenderStyle(f"hsl({hue}, 65%, 45%)", f"hsl({hue}, 70%, 20%)")


def _record(element: gds.GDSElement, kind: int):
    return element.first(kind)


def _angle(element: gds.GDSElement) -> float:
    rec = _record(element, gds.ANGLE)
    return math.radians(float(rec.values()[0])) if rec else 0.0


def _mag(element: gds.GDSElement) -> float:
    rec = _record(element, gds.MAG)
    return float(rec.values()[0]) if rec else 1.0


def _strans(element: gds.GDSElement) -> int:
    rec = _record(element, gds.STRANS)
    return int(rec.values()[0]) if rec else 0


def _reference_transform(element: gds.GDSElement) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    xy = element.xy
    if len(xy) == 0:
        raise ValueError(f"{element.kind_name} without XY")
    origin = xy[0].astype(float)
    angle = _angle(element)
    scale = _mag(element)
    c, s = math.cos(angle) * scale, math.sin(angle) * scale
    matrix = np.array([[c, -s], [s, c]], dtype=float)
    if _strans(element) & 0x8000:
        # GDS reflection is about the X axis before rotation.
        matrix = matrix @ np.array([[1.0, 0.0], [0.0, -1.0]])
    offset = origin
    return matrix, offset, xy


def _number(value: float) -> str:
    if abs(value) < 1e-12:
        value = 0.0
    return f"{value:.9f}".rstrip("0").rstrip(".")


def _points(points: np.ndarray) -> str:
    return " ".join(f"{_number(x)},{_number(y)}" for x, y in points)


def _walk(library: gds.GDSLibrary, structure: gds.GDSStructure,
          transform: np.ndarray, offset: np.ndarray,
          shapes: list[tuple[tuple[int, int], str, np.ndarray]],
          stack: tuple[str, ...]) -> None:
    if structure.name in stack:
        raise ValueError("recursive GDS structure reference: " + " -> ".join(stack + (structure.name,)))
    for element in structure.elements:
        if element.kind in {gds.SREF, gds.AREF}:
            child_name = element.sname
            if child_name is None:
                continue
            child = library.structure(child_name)
            matrix, origin, xy = _reference_transform(element)
            combined = transform @ matrix
            if element.kind == gds.SREF:
                placements = [offset + transform @ origin]
            else:
                colrow = element.first(gds.COLROW)
                if colrow is None or len(xy) != 3:
                    raise ValueError(f"AREF {child_name} lacks COLROW or three XY points")
                columns, rows = (int(v) for v in colrow.values())
                placements = []
                for row in range(rows):
                    for col in range(columns):
                        point = origin + col * (xy[1] - origin) / columns + row * (xy[2] - origin) / rows
                        placements.append(offset + transform @ point)
            for placement in placements:
                _walk(library, child, combined, placement, shapes, stack + (structure.name,))
            continue
        if element.kind not in {gds.BOUNDARY, gds.PATH, gds.BOX, gds.TEXT}:
            continue
        points = element.xy.astype(float)
        if len(points) == 0:
            continue
        points = points @ transform.T + offset
        datatype = element.datatype or 0
        layer = element.layer or 0
        if element.kind == gds.PATH:
            # Preserve centerlines explicitly; a later stage can replace these
            # with width-capped outlines without changing the SVG document API.
            shapes.append(((layer, datatype), "path", points))
        elif element.kind == gds.TEXT:
            rec = element.first(gds.STRING)
            if rec is not None:
                shapes.append(((layer, datatype), "text:" + rec.text(), points[:1]))
        else:
            shapes.append(((layer, datatype), "polygon", points))


def collect_shapes(library: gds.GDSLibrary, structure: str | None = None):
    """Flatten a structure into ``((layer, datatype), kind, points)`` tuples."""
    if structure is None:
        roots = {e.sname for s in library.structures for e in s.elements if e.sname}
        candidates = [s for s in library.structures if s.name not in roots]
        if not candidates:
            raise ValueError("GDS library has no top structure")
        structure = candidates[-1].name
    shapes: list[tuple[tuple[int, int], str, np.ndarray]] = []
    _walk(library, library.structure(structure), np.eye(2), np.zeros(2), shapes, ())
    return shapes


def svg(library: gds.GDSLibrary, structure: str | None = None, *,
        width: int = 1200, height: int = 900,
        layer_styles: dict[tuple[int, int], RenderStyle] | None = None,
        title: str | None = None) -> str:
    """Return a complete deterministic SVG document for one GDS structure."""
    shapes = collect_shapes(library, structure)
    geometry = [points for _, kind, points in shapes if not kind.startswith("text:")]
    if geometry:
        all_points = np.concatenate(geometry, axis=0)
        xlo, ylo = all_points.min(axis=0)
        xhi, yhi = all_points.max(axis=0)
    else:
        xlo = ylo = 0.0
        xhi = yhi = 1.0
    if xhi <= xlo:
        xhi = xlo + 1.0
    if yhi <= ylo:
        yhi = ylo + 1.0
    pad_x, pad_y = (xhi - xlo) * 0.02, (yhi - ylo) * 0.02
    xlo, xhi = xlo - pad_x, xhi + pad_x
    # SVG's Y axis points down, hence the reversed view-box Y endpoints.
    view = f"{_number(xlo)} {_number(-yhi - pad_y)} {_number(xhi-xlo)} {_number(yhi-ylo+2*pad_y)}"
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="{view}">',
           f'<title>{html.escape(title or structure or "GDS layout")}</title>',
           '<g stroke-linejoin="round" stroke-linecap="round">']
    styles = {} if layer_styles is None else layer_styles
    for identity, kind, points in shapes:
        style = styles.get(identity, default_layer_style(*identity))
        layer, datatype = identity
        data = f' data-layer="{layer}" data-datatype="{datatype}"'
        if kind.startswith("text:"):
            x, y = points[0]
            text = html.escape(kind[5:])
            out.append(f'<text x="{_number(x)}" y="{_number(-y)}"{data} font-size="10" fill="{style.fill}">{text}</text>')
        elif kind == "path":
            out.append(f'<polyline points="{_points(points * np.array([1.0, -1.0]))}"{data} fill="none" stroke="{style.fill}"/>')
        else:
            out.append(f'<polygon points="{_points(points * np.array([1.0, -1.0]))}"{data} fill="{style.fill}" fill-opacity="{style.opacity}" stroke="{style.stroke}" stroke-width="0.2"/>')
    out.extend(("</g>", "</svg>"))
    return "\n".join(out) + "\n"


def render_gds(input_path: os.PathLike[str] | str, output_path: os.PathLike[str] | str,
               structure: str | None = None, **kwargs) -> None:
    """Read a GDS file and write UTF-8 SVG using platform-safe paths."""
    document = svg(gds.read(input_path), structure, **kwargs)
    with open(os.fspath(output_path), "w", encoding="utf-8", newline="\n") as stream:
        stream.write(document)


__all__ = ["RenderStyle", "default_layer_style", "collect_shapes", "svg", "render_gds"]
