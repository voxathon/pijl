"""Power grid for standard-cell supplies: row rails plus vertical straps.

Without it every VDD/VSS terminal is a separate A* target, and on RV32E the
two supply nets have about 18,000 terminals each.  Cells in a row already
share their supply rails (the LEF rail shapes abut), so the physical answer
is a power grid:

* **rails**: one wire on the rail layer along each supply band (the y-range
  of the cells' rail pins), across the whole core.  It fills the gaps
  between cells and gives each terminal an on-path access vertex;
* **straps**: vertical wires on the first vertical layer above the rails,
  at a regular pitch, dropping a via onto every same-net rail they cross.
  A strap position is taken from nearby tracks only where its wire and vias
  clear every foreign shape by the layer spacing; partial straps are fine as
  long as every rail ends up connected;
* the net's boundary pin (from :mod:`.supplies`) is joined to its rail.

The result is an ordinary routed-net walk (points + via transitions), so
the router's commit, DEF writer and connectivity proof apply unchanged.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Sequence

import numpy as np


# PIJL_RAIL_BANDS=0 draws the rails one wire wide, as before.
RAIL_BANDS = __import__("os").environ.get("PIJL_RAIL_BANDS", "1") != "0"


class PowerGridError(ValueError):
    pass


@dataclass
class PowerGrid:
    path: list            # Points (walk)
    vias: list            # Points at the upper layer of each transition
    ordered: tuple        # terminal order, boundary pin first if present
    stats: dict = field(default_factory=dict)
    # Band-tall rail rectangles (layer, box) across the gaps; see RAIL_BANDS.
    rails: list = field(default_factory=list)


class _Boxes:
    """Rectangles bucketed on a coarse grid for fast overlap queries."""

    def __init__(self, array: np.ndarray, bucket: float = 20000.0):
        self.array = array
        self.bucket = bucket
        self.cells: dict[tuple[int, int], list[int]] = {}
        for i, (x0, y0, x1, y1) in enumerate(array):
            for bx in range(int(x0 // bucket), int(x1 // bucket) + 1):
                for by in range(int(y0 // bucket), int(y1 // bucket) + 1):
                    self.cells.setdefault((bx, by), []).append(i)

    def __len__(self):
        return len(self.array)

    def near(self, rect, margin):
        x0, y0, x1, y1 = rect
        b = self.bucket
        found = set()
        for bx in range(int((x0 - margin) // b), int((x1 + margin) // b) + 1):
            for by in range(int((y0 - margin) // b), int((y1 + margin) // b) + 1):
                found.update(self.cells.get((bx, by), ()))
        return self.array[sorted(found)] if found else self.array[:0]


def _boxes(blockers, layer, exclude_net):
    items = [b for b in blockers.get(layer, ()) if b.net != exclude_net]
    array = (np.array([(b.x0, b.y0, b.x1, b.y1) for b in items], dtype=float)
             if items else np.zeros((0, 4)))
    return _Boxes(array)


def _clear(boxes, rect, spacing: float) -> bool:
    if not len(boxes):
        return True
    if isinstance(boxes, _Boxes):
        boxes = boxes.near(rect, spacing)
        if not len(boxes):
            return True
    x0, y0, x1, y1 = rect
    return not np.any((boxes[:, 0] < x1 + spacing) & (boxes[:, 2] > x0 - spacing)
                      & (boxes[:, 1] < y1 + spacing) & (boxes[:, 3] > y0 - spacing))


def build_power_grid(net_name: str, terminals: Sequence[tuple[str, str]],
                     layers, unit: int, pin_rects: Mapping, pin_points: Mapping,
                     blockers: Mapping, via_defs: Mapping, *,
                     strap_pitch_um: float = 40.0, strap_phase: float = 0.0,
                     supply_nets: frozenset = frozenset(), terminal_nets: Mapping = None,
                     strict_access: bool = True, Point=None) -> PowerGrid:
    blockers_net = (terminal_nets or {}).get
    by_index = {layer.index: layer for layer in layers}
    cells = [t for t in terminals if t[0] != "PIN"]
    boundary = [t for t in terminals if t[0] == "PIN"]
    if not cells:
        raise PowerGridError(f"{net_name}: no cell supply terminals")
    rail_layer = min(layer for t in cells for layer, _ in pin_rects[t])
    rail_model = by_index[rail_layer]
    if rail_model.direction != "HORIZONTAL":
        raise PowerGridError(f"{net_name}: rail layer {rail_model.name} is not horizontal")
    # Straps go on the highest vertical layer reachable by a via stack: there
    # they cross cells without taking the signal pins' via access.
    ordered_layers = sorted(layers, key=lambda l: l.index)
    strap_model = None
    for layer in ordered_layers:
        if layer.index <= rail_layer or layer.direction != "VERTICAL":
            continue
        if all((i, i + 1) in via_defs for i in range(rail_layer, layer.index)):
            strap_model = layer
    if strap_model is None:
        raise PowerGridError(f"{net_name}: no vertical strap layer with a via onto {rail_model.name}")
    strap_layer = strap_model.index
    # Supply bands: the rail-layer pin rectangle of each terminal.
    band_of: dict = {}
    bands: dict[tuple[int, int], list] = {}
    # A rail only spans its own cells (filling the gaps between them).  Rails
    # stretched across empty row ends would wall off boundary-port escapes.
    extent: dict[tuple[int, int], tuple[int, int]] = {}
    x_lo = x_hi = None
    for t in cells:
        rects = [box for layer, box in pin_rects[t] if layer == rail_layer]
        if not rects:
            raise PowerGridError(f"{net_name}: terminal {t} has no {rail_model.name} rail")
        widest = max(rects, key=lambda b: (b[2] - b[0], b))
        key = (widest[1], widest[3])
        bands.setdefault(key, []).append(t)
        band_of[t] = key
        span = extent.get(key)
        extent[key] = ((widest[0], widest[2]) if span is None
                       else (min(span[0], widest[0]), max(span[1], widest[2])))
        x_lo = widest[0] if x_lo is None else min(x_lo, widest[0])
        x_hi = widest[2] if x_hi is None else max(x_hi, widest[2])
    # Abutting N/FS rows meet with touching (or overlapping) rail shapes: one
    # physical rail, so merge touching bands.
    runs: list[list] = []
    for key in sorted(bands):
        if runs and key[0] <= runs[-1][1]:
            runs[-1][1] = max(runs[-1][1], key[1])
            runs[-1][2].append(key)
        else:
            runs.append([key[0], key[1], [key]])
    merged_of = {key: (lo, hi) for lo, hi, keys in runs for key in keys}
    merged_bands: dict = {}
    merged_extent: dict = {}
    for key, members in bands.items():
        target = merged_of[key]
        merged_bands.setdefault(target, []).extend(members)
        lo, hi = extent[key]
        span = merged_extent.get(target)
        merged_extent[target] = (lo, hi) if span is None else (min(span[0], lo), max(span[1], hi))
    for t in band_of:
        band_of[t] = merged_of[band_of[t]]
    bands, extent = merged_bands, merged_extent
    centres = {key: (key[0] + key[1]) // 2 for key in bands}
    # Access vertex of each terminal: a rail-layer pin point inside its band.
    access = {}
    for t in cells:
        lo, hi = band_of[t]
        points = [p for p in pin_points.get(t, ()) if p.layer == rail_layer and lo <= p.y <= hi]
        if not points:
            raise PowerGridError(f"{net_name}: terminal {t} has no rail access point")
        access[t] = min(points, key=lambda p: (abs(p.y - centres[band_of[t]]), p.x, p.y))
    pin_band = {}
    for t in boundary:
        point = pin_points[t][0]
        if point.layer != rail_layer:
            raise PowerGridError(f"{net_name}: boundary pin {t} is not on {rail_model.name}")
        key = next((k for k in bands if k[0] <= point.y <= k[1]), None)
        if key is None:
            raise PowerGridError(f"{net_name}: boundary pin {t} touches no rail band")
        pin_band[t] = key
    # Straps.
    rail_boxes = _boxes(blockers, rail_layer, net_name)
    # Signal pins under a strap would lose their via access from above, so a
    # strap keeps a via's width plus spacing away from them.
    pin_boxes = np.array([(b.x0, b.y0, b.x1, b.y1) for b in blockers.get(rail_layer, ())
                          if b.net is not None and b.net != net_name
                          and b.net not in supply_nets], dtype=float).reshape(-1, 4)
    strap_boxes = _boxes(blockers, strap_layer, net_name)
    layer_boxes = {rail_layer: rail_boxes, strap_layer: strap_boxes}
    for index in range(rail_layer + 1, strap_layer):
        layer_boxes[index] = _boxes(blockers, index, net_name)
    # Rectangles of the whole via stack, per routing layer.
    via_rects: dict[int, list] = {}
    for lower in range(rail_layer, strap_layer):
        model = via_defs[(lower, lower + 1)]
        for name, rect in model.rectangles:
            for index in (lower, lower + 1):
                if name.lower() == by_index[index].name.lower():
                    via_rects.setdefault(index, []).append(
                        tuple(round(v * unit) for v in rect))
    half = max(1, round(strap_model.width * unit)) / 2
    strap_spacing = round(strap_model.spacing * unit)
    rail_spacing = round(rail_model.spacing * unit)
    pitch = round(strap_model.pitch * unit)
    offset = round(strap_model.offset * unit)
    ordered_bands = sorted(bands, key=lambda k: centres[k])
    ys = [centres[k] for k in ordered_bands]

    def via_clear(x, y):
        for layer, rects in via_rects.items():
            boxes = layer_boxes[layer]
            spacing = round(by_index[layer].spacing * unit)
            for r in rects:
                if not _clear(boxes, (x + r[0], y + r[1], x + r[2], y + r[3]), spacing):
                    return False
        return True

    spans = [extent[k] for k in ordered_bands]
    # Signal access points a strap or via pad would cover.  A strap may take
    # some of a pin's access points, never all of them.
    supply = set(supply_nets) | {net_name}
    signal_points = [(p.x, p.y, k) for k, (t, points) in enumerate(pin_points.items())
                     if t[0] != "PIN" and blockers_net(t) not in supply
                     for p in points if p.layer in (rail_layer, rail_layer + 1)]
    signal_points.sort()
    pts = np.array([(x, y) for x, y, _ in signal_points], dtype=float).reshape(-1, 2)
    pts_term = np.array([k for _, _, k in signal_points], dtype=np.int64)
    alive = np.ones(len(pts), dtype=bool)
    remaining = (np.bincount(pts_term, minlength=len(pin_points)) if len(pts_term)
                 else np.zeros(0, dtype=np.int64))

    def hits(rect, keepout):
        x0, y0, x1, y1 = rect
        a = int(np.searchsorted(pts[:, 0], x0 - keepout, side="right"))
        b = int(np.searchsorted(pts[:, 0], x1 + keepout, side="left"))
        window = np.arange(a, b)
        return window[alive[a:b] & (pts[a:b, 1] > y0 - keepout) & (pts[a:b, 1] < y1 + keepout)]

    def covered(rect, keepout):
        """Access points ``rect`` covers, or None if a pin would lose them all."""
        if not len(pts):
            return 0
        sel = hits(rect, keepout)
        if not len(sel):
            return 0
        if strict_access:
            return None
        terms, lost = np.unique(pts_term[sel], return_counts=True)
        if np.any(lost >= remaining[terms]):
            return None
        return int(len(sel))

    def takes(rect, keepout, commit=False):
        nonlocal remaining
        if covered(rect, keepout) is None:
            return False
        if commit and len(pts):
            sel = hits(rect, keepout)
            np.subtract.at(remaining, pts_term[sel], 1)
            alive[sel] = False
        return True

    def cost(x, segs):
        return sum(covered(r, pin_keepout) or 0 for i in segs for r in cover_rects(x, i))

    pin_boxes = np.zeros((0, 4))
    pin_keepout = strap_spacing + 2 * max(
        (max(abs(r[0]), abs(r[2])) for r in via_rects.get(strap_layer, ())), default=0)
    via_reach = max((max(abs(r[0]), abs(r[2])) for rects in via_rects.values() for r in rects),
                    default=0)

    def segments_at(x):
        good_via = [spans[i][0] + via_reach <= x <= spans[i][1] - via_reach
                    and via_clear(x, y) for i, y in enumerate(ys)]
        segs = []
        for i in range(len(ys) - 1):
            if not (good_via[i] and good_via[i + 1]):
                continue
            rect = (x - half, ys[i] - half, x + half, ys[i + 1] + half)
            if (_clear(strap_boxes, rect, strap_spacing)
                    and all(takes(r, pin_keepout) for r in cover_rects(x, i))):
                segs.append(i)
        return segs

    def cover_rects(x, i):
        pads = [(x - via_reach, y - via_reach, x + via_reach, y + via_reach)
                for y in (ys[i], ys[i + 1])]
        if strap_layer == rail_layer + 1:
            pads.append((x - half, ys[i] - half, x + half, ys[i + 1] + half))
        return pads

    def commit_segments(x, segs):
        kept = []
        for i in segs:
            rects = cover_rects(x, i)
            if all(takes(r, pin_keepout) for r in rects):
                for r in rects:
                    takes(r, pin_keepout, commit=True)
                kept.append(i)
        return kept

    parent = list(range(len(ys)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    width = x_hi - x_lo
    count = max(1, round(width / (strap_pitch_um * unit)))
    # Keep straps off the core edges, where boundary ports need room to escape.
    margin = min(10 * unit, width / 4)

    def spot(fraction):
        return min(max(x_lo + width * (fraction % 1.0), x_lo + margin), x_hi - margin)

    targets = [spot((i + 0.5 + strap_phase) / count) for i in range(count)]
    straps: list[tuple[int, list[int]]] = []
    used_x: set[int] = set()

    def add_strap(target, search=24):
        base = offset + round((target - offset) / pitch) * pitch
        best = None
        for step in range(search + 1):
            for x in ((base + step * pitch, base - step * pitch) if step else (base,)):
                if not (x_lo + margin <= x <= x_hi - margin) or x in used_x:
                    continue
                segs = segments_at(x)
                merges = sum(1 for i in segs if find(i) != find(i + 1))
                score = (merges, -cost(x, segs))
                if best is None or score > best[0]:
                    best = (score, x, segs)
            if best is not None and len(best[2]) == len(ys) - 1 and best[0][1] == 0:
                break
        if best is None or not best[2]:
            return False
        _, x, segs = best
        segs = commit_segments(x, segs)
        if not segs:
            return False
        used_x.add(x)
        straps.append((x, segs))
        for i in segs:
            a, b = find(i), find(i + 1)
            if a != b:
                parent[b] = a
        return True

    for target in targets:
        add_strap(target)
    # Join any band pair still apart with a short strap at the nearest clear
    # track (searching the whole shared span), then fail if anything is left.
    def segment_ok(x, i):
        return (spans[i][0] + via_reach <= x <= spans[i][1] - via_reach
                and spans[i + 1][0] + via_reach <= x <= spans[i + 1][1] - via_reach
                and via_clear(x, ys[i]) and via_clear(x, ys[i + 1])
                and _clear(strap_boxes, (x - half, ys[i] - half, x + half, ys[i + 1] + half),
                           strap_spacing)
                and all(takes(r, pin_keepout) for r in cover_rects(x, i)))

    patches = 0
    relaxed = 0
    pairs = [i for i in range(len(ys) - 1)]
    # First pass: cover no signal access point.  Second pass (only for pairs
    # still apart): cover the fewest, never a pin's last one.
    for attempt, i in [(0, i) for i in pairs] + [(1, i) for i in pairs]:
        if find(i) == find(i + 1):
            continue
        if attempt == 1 and strict_access:
            strict_access = False
            relaxed += 1
        elif attempt == 1:
            relaxed += 1
        lo = max(spans[i][0], spans[i + 1][0], x_lo + margin)
        hi = min(spans[i][1], spans[i + 1][1], x_hi - margin)
        centre = (lo + hi) / 2
        first = offset + int(np.ceil((lo - offset) / pitch)) * pitch
        candidates = sorted(range(first, int(hi) + 1, pitch), key=lambda x: (abs(x - centre), x))
        fallback = None
        chosen = None
        for x in candidates:
            if x in used_x or not segment_ok(x, i):
                continue
            c = cost(x, [i])
            if c == 0:
                chosen = x
                break
            if fallback is None or c < fallback[0]:
                fallback = (c, x)
        if chosen is None and fallback is not None:
            chosen = fallback[1]
        if chosen is not None and commit_segments(chosen, [i]):
            straps.append((chosen, [i]))
            used_x.add(chosen)
            parent[find(i + 1)] = find(i)
            patches += 1
    groups = len({find(i) for i in range(len(ys))})
    if groups > 1:
        raise PowerGridError(f"{net_name}: {groups} rail groups stay unconnected after strap search")
    # Edges.
    edges = []
    breaks: dict[int, set[int]] = {i: set(spans[i]) for i in range(len(ys))}
    index_of = {k: i for i, k in enumerate(ordered_bands)}
    for t in cells:
        i = index_of[band_of[t]]
        p = access[t]
        breaks[i].add(p.x)
        if p.y != ys[i]:
            edges.append((Point(rail_layer, p.x, ys[i]), p))
    for t in boundary:
        i = index_of[pin_band[t]]
        p = pin_points[t][0]
        breaks[i].add(p.x)
        if p.y != ys[i]:
            edges.append((Point(rail_layer, p.x, ys[i]), p))
    via_points = []
    for x, segs in straps:
        touched = sorted({j for i in segs for j in (i, i + 1)})
        for i in touched:
            breaks[i].add(x)
            for lower in range(rail_layer, strap_layer):
                edges.append((Point(lower, x, ys[i]), Point(lower + 1, x, ys[i])))
                via_points.append(Point(lower + 1, x, ys[i]))
        for i in segs:
            edges.append((Point(strap_layer, x, ys[i]), Point(strap_layer, x, ys[i + 1])))
    rails = []
    for i, xs in breaks.items():
        xs = sorted(xs)
        for a, b in zip(xs, xs[1:]):
            edges.append((Point(rail_layer, a, ys[i]), Point(rail_layer, b, ys[i])))
        if RAIL_BANDS and len(xs) > 1:
            # The rail wire is one track wide, the cells' own rails are a
            # whole band tall.  Across a gap between two cells, draw the
            # band: a filler cell put there later brings a band-tall rail,
            # and wires routed against a thin one would crowd it.
            lo, hi = ordered_bands[i]
            rails.append((rail_layer, (xs[0], lo, xs[-1], hi)))
    root = pin_points[boundary[0]][0] if boundary else access[cells[0]]
    from . import _walk_edges
    path = _walk_edges(edges, root)
    ordered = tuple(boundary) + tuple(cells)
    stats = {"bands": len(ys), "straps": len(straps),
             "strap_segments": sum(len(s) for _, s in straps),
             "strap_layer": strap_model.name, "rail_layer": rail_model.name,
             "patch_straps": patches, "relaxed_patches": relaxed,
             "vias": len(via_points), "path_points": len(path)}
    return PowerGrid(path, via_points, ordered, stats, rails)
