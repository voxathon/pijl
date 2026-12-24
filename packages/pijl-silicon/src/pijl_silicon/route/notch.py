"""Same-net notch fill for routed geometry.

A via pad or a one-track jog often ends a few nanometres short of the cell
pin or wire it connects to, joined only by a narrower strip.  The metal is
one polygon, but two of its facing edges are closer than the layer's
minimum spacing, and Magic reports that notch as a spacing violation
(GF180 ``M1.2a``: 117 of a routed ripple4's 134 Magic DRC errors).

After routing, every gap narrower than the layer spacing between two shapes
of one net on one layer -- route wires, via landings and the net's own pin
rectangles -- is filled with the rectangle between them, provided that fill
keeps the full spacing from every other net's metal, pins and LEF OBS.  The
fills are carried on each :class:`RoutedNet` as ``patches`` and emitted with
the route geometry (GDS, route blockers, RC extraction); they never move a
centreline, a via or a pin.
"""
from __future__ import annotations

import os
from collections import defaultdict
from dataclasses import replace

import numpy as np

ENABLED = os.environ.get("PIJL_NOTCH_FILL", "1") != "0"


def _gap_fills(own: np.ndarray, spacing: int) -> list[tuple[int, int, int, int]]:
    """Rectangles that close every gap narrower than ``spacing`` between two
    of ``own``'s rectangles that face each other across it."""
    fills = set()
    if len(own) < 2:
        return []
    x0, y0, x1, y1 = own[:, 0], own[:, 1], own[:, 2], own[:, 3]
    for i in range(len(own)):
        a = own[i]
        # b above a, overlapping in x
        ox0 = np.maximum(a[0], x0)
        ox1 = np.minimum(a[2], x1)
        gap = y0 - a[3]
        sel = np.nonzero((ox1 > ox0) & (gap > 0) & (gap < spacing))[0]
        for j in sel:
            fills.add((int(ox0[j]), int(a[3]), int(ox1[j]), int(y0[j])))
        # b to the right of a, overlapping in y
        oy0 = np.maximum(a[1], y0)
        oy1 = np.minimum(a[3], y1)
        gap = x0 - a[2]
        sel = np.nonzero((oy1 > oy0) & (gap > 0) & (gap < spacing))[0]
        for j in sel:
            fills.add((int(a[2]), int(oy0[j]), int(x0[j]), int(oy1[j])))
    return sorted(fills)


def _touching(boxes: np.ndarray, own: np.ndarray) -> np.ndarray:
    """Which ``boxes`` touch or overlap any rectangle of ``own``."""
    hit = np.zeros(len(boxes), dtype=bool)
    for a in own:
        hit |= ((boxes[:, 0] <= a[2]) & (boxes[:, 2] >= a[0])
                & (boxes[:, 1] <= a[3]) & (boxes[:, 3] >= a[1]))
    return hit


def _clear(fill, foreign: np.ndarray, spacing: int) -> bool:
    if not len(foreign):
        return True
    near = ((foreign[:, 0] < fill[2] + spacing) & (foreign[:, 2] > fill[0] - spacing)
            & (foreign[:, 1] < fill[3] + spacing) & (foreign[:, 3] > fill[1] - spacing))
    return not bool(np.any(near))


def _covered(fill, own: np.ndarray) -> bool:
    """Is the fill already inside one of the net's rectangles?"""
    return bool(np.any((own[:, 0] <= fill[0]) & (own[:, 1] <= fill[1])
                       & (own[:, 2] >= fill[2]) & (own[:, 3] >= fill[3])))


def fill_notches(result, pdk, *, passes: int = 3):
    """Return ``result`` with each net's same-net notch fills attached."""
    from . import (_layer_models, _macro_geometry, _path_geometry, _top_pin_geometry,
                   _via_models)
    from .geometry import macro_geometry

    if not ENABLED or not result.nets:
        return result
    doc = result.document
    unit = doc.units_per_micron
    layers = result.layers
    via_defs = _via_models(pdk, layers)
    geometry = macro_geometry(doc, _macro_geometry(pdk), {x.name: x.index for x in layers})
    top = {}
    for pin in doc.pins:
        try:
            point, rect = _top_pin_geometry(pin, layers, unit)
        except Exception:  # an unplaced top pin carries no metal to fill against
            continue
        top[pin.name] = (point.layer, rect)

    # (layer -> list of (net or None, box)) for every piece of metal.
    shapes: dict[int, list[tuple[str | None, tuple[int, int, int, int]]]] = defaultdict(list)
    owner = {}
    for net in result.nets:
        for connection in net.connections:
            owner[connection] = net.name
        for box in _path_geometry(net, layers, via_defs, unit, doc.die_area):
            if box.layer is not None:
                shapes[box.layer].append((net.name, box.box))
    for key, rects in geometry.pins.items():
        for layer, box in rects:
            shapes[layer].append((owner.get(key), box))
    for layer, boxes in geometry.blockers.items():
        for box in boxes:
            shapes[layer].append((None, box))
    for name, (layer, box) in top.items():
        shapes[layer].append((owner.get(("PIN", name)), box))

    patches: dict[str, list[tuple[int, tuple[int, int, int, int]]]] = defaultdict(list)
    routed = {net.name for net in result.nets}
    for layer, items in shapes.items():
        spacing = round(layers[layer].spacing * unit)
        if spacing <= 0:
            continue
        nets = np.array([n if n is not None else "" for n, _ in items], dtype=object)
        boxes = np.array([b for _, b in items], dtype=np.int64).reshape(-1, 4)
        unowned = nets == ""
        for name in sorted(routed):
            mine = nets == name
            if not np.any(mine):
                continue
            # Unowned metal that touches this net's metal is the same
            # polygon (GF180 cells draw VPW/VNW body pins over the VSS/VDD
            # rails), not a neighbour to keep spacing from.
            mine = mine | (unowned & _touching(boxes, boxes[mine]))
            own = boxes[mine]
            foreign = boxes[~mine]
            for _ in range(passes):
                added = [fill for fill in _gap_fills(own, spacing)
                         if not _covered(fill, own) and _clear(fill, foreign, spacing)]
                if not added:
                    break
                patches[name].extend((layer, fill) for fill in added)
                own = np.vstack([own, np.array(added, dtype=np.int64)])
    if not patches:
        return result
    nets = tuple(replace(net, patches=tuple(patches.get(net.name, ()))) for net in result.nets)
    metrics = dict(result.metrics)
    metrics["notch_fills"] = sum(len(v) for v in patches.values())
    return replace(result, nets=nets, metrics=metrics)
