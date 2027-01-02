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

The same pass grows every piece of a net's metal that is smaller than the
layer's minimum area (LEF ``AREA``; GF180 ``Mn.3``).  That is usually a via
pad where two vias stack through a layer with no wire on it.  The piece's
bounding box is stretched along the layer's routing direction, centred or
shifted to either side, or across it, until it reaches the minimum area,
again only where the stretch keeps the full spacing from foreign metal.

A wire run along DIEAREA's edge (only routed when nothing else fits, into a
pin on that edge) is cut to half its width at the edge, below the layer's
minimum width (GF180 ``M1.1``/``M2.1``).  The pass widens such a piece
inward to the full width, under the same spacing condition.
"""
from __future__ import annotations

import os
from collections import defaultdict
from dataclasses import replace

import numpy as np

ENABLED = os.environ.get("PIJL_NOTCH_FILL", "1") != "0"
MIN_AREA = os.environ.get("PIJL_MIN_AREA", "1") != "0"
GRID = 10  # manufacturing grid in DBU at 2000/um (5 nm)


def min_areas(tech_lef_path) -> dict[str, float]:
    """Layer name -> minimum metal area in um^2, from the technology LEF."""
    from pathlib import Path
    areas = {}
    layer = None
    for raw in Path(tech_lef_path).read_text(encoding="utf-8").splitlines():
        fields = raw.split()
        if len(fields) == 2 and fields[0] == "LAYER":
            layer = fields[1]
        elif layer and fields[:2] == ["END", layer]:
            layer = None
        elif layer and len(fields) >= 2 and fields[0] == "AREA":
            areas[layer] = float(fields[1].rstrip(";"))
    return areas


def _pieces(own: np.ndarray) -> list[list[int]]:
    """Indices of ``own`` grouped into touching pieces of metal."""
    parent = list(range(len(own)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    # Each rectangle is compared only with those in the bins it covers; a
    # root is always its piece's lowest index, so the pieces (and their
    # order) don't depend on the order of the merges.
    bins = _Bins(own)
    for i, a in enumerate(own):
        cand = bins.near(a)
        c = own[cand]
        hit = cand[(c[:, 0] <= a[2]) & (c[:, 2] >= a[0])
                   & (c[:, 1] <= a[3]) & (c[:, 3] >= a[1])]
        for j in hit:
            ri, rj = find(i), find(int(j))
            if ri != rj:
                parent[max(ri, rj)] = min(ri, rj)
    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(own)):
        groups[find(i)].append(i)
    return [groups[k] for k in sorted(groups)]


def _area_at_least(rects: np.ndarray, need: int) -> bool:
    """Is the union of ``rects`` at least ``need``?  One rectangle that big
    settles it without the exact union (a supply net is one piece of
    thousands of rectangles)."""
    areas = (rects[:, 2] - rects[:, 0]) * (rects[:, 3] - rects[:, 1])
    if len(areas) and int(areas.max()) >= need:
        return True
    return _union_area(rects) >= need


def _union_area(rects: np.ndarray) -> int:
    """Exact area of a few rectangles' union (coordinate compression)."""
    xs = np.unique(rects[:, [0, 2]])
    ys = np.unique(rects[:, [1, 3]])
    area = 0
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            cx, cy = xs[i], ys[j]
            if np.any((rects[:, 0] <= cx) & (rects[:, 2] > cx)
                      & (rects[:, 1] <= cy) & (rects[:, 3] > cy)):
                area += int(xs[i + 1] - cx) * int(ys[j + 1] - cy)
    return area


def _edge_widenings(own: np.ndarray, die, width: int):
    """Full-width versions of the pieces cut to under ``width`` by DIEAREA:
    each runs along an edge, so it is widened inward from that edge."""
    out = []
    for r in own:
        x0, y0, x1, y1 = (int(v) for v in r)
        if y0 == die[1] and y1 - y0 < width <= x1 - x0:
            out.append((x0, y0, x1, y0 + width))
        elif y1 == die[3] and y1 - y0 < width <= x1 - x0:
            out.append((x0, y1 - width, x1, y1))
        elif x0 == die[0] and x1 - x0 < width <= y1 - y0:
            out.append((x0, y0, x0 + width, y1))
        elif x1 == die[2] and x1 - x0 < width <= y1 - y0:
            out.append((x1 - width, y0, x1, y1))
    return out


def _area_growths(box, need: int, horizontal: bool):
    """Rectangles containing ``box`` with at least ``need`` area: stretched
    along the routing direction (centred, then to each side), then across."""
    x0, y0, x1, y1 = (int(v) for v in box)
    out = []
    for along in (horizontal, not horizontal):
        width = (y1 - y0) if along else (x1 - x0)
        if width <= 0:
            continue
        length = -(-need // width)
        length = -(-length // (2 * GRID)) * (2 * GRID)
        lo, hi = (x0, x1) if along else (y0, y1)
        extra = max(0, length - (hi - lo))
        if not extra:
            continue
        half = extra // 2
        for a, b in ((lo - half, hi + extra - half), (lo, hi + extra), (lo - extra, hi)):
            out.append((a, y0, b, y1) if along else (x0, a, x1, b))
    return out


def _span(lo: int, hi: int, a0: int, a1: int, b0: int, b1: int, width: int) -> tuple[int, int]:
    """``lo``..``hi`` grown to ``width`` about its middle, inside the two
    rectangles' joint extent ``min(a0, b0)``..``max(a1, b1)``.

    Two rectangles that face each other across a gap over only a sliver of
    their sides (a via pad beside the corner of another) would otherwise be
    joined by a fill thinner than the layer's minimum width (GF180 M2.1).
    """
    if hi - lo >= width:
        return lo, hi
    floor_, ceil_ = min(a0, b0), max(a1, b1)
    if ceil_ - floor_ <= width:
        return floor_, ceil_
    start = (lo + hi - width) // 2
    start -= start % GRID
    start = max(floor_, min(start, ceil_ - width))
    return start, start + width


def _gap_fills(own: np.ndarray, spacing: int, width: int = 0) -> list[tuple[int, int, int, int]]:
    """Rectangles that close every gap narrower than ``spacing`` between two
    of ``own``'s rectangles that face each other across it, each at least
    ``width`` across (see _gap_fill_options); the first option of each."""
    return sorted({options[0] for _plain, options in _gap_fill_options(own, spacing, width)})


def _gap_fill_options(own: np.ndarray, spacing: int, width: int = 0):
    """``(plain, options)`` for each gap narrower than ``spacing`` between
    two of ``own``'s rectangles that face each other across it.

    ``plain`` is the gap itself (a gap already covered by the net's metal
    needs no fill).  ``options`` are the fills to try in order.  Usually
    that is the gap alone.  Two rectangles that face each other over less
    than ``width`` of their sides (a via pad beside the corner of another)
    joined by that gap would leave a fill, and a corner, thinner than the
    layer's minimum width (GF180 M2.1, which Magic also reports in the
    corner beside such a join), so for them the options are, first, the
    two rectangles' joint bounding box, when both are small (pads), then
    the gap grown to ``width`` inside their joint extent (see _span).
    """
    fills = {}
    if len(own) < 2:
        return []
    bins = _Bins(own)
    small = 4 * width

    def add(plain, a, b, grown):
        options = [plain]
        if width and (plain[2] - plain[0] < width or plain[3] - plain[1] < width) and grown != plain:
            options = []
            if max(a[2] - a[0], a[3] - a[1], b[2] - b[0], b[3] - b[1]) <= small:
                options.append((min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])))
            options.append(grown)
        fills.setdefault(plain, tuple(options))

    for i in range(len(own)):
        a = own[i]
        # Only rectangles within ``spacing`` north or east of a can face it.
        cand = bins.near((a[0], a[1], a[2] + spacing, a[3] + spacing))
        c = own[cand]
        x0, y0, x1, y1 = c[:, 0], c[:, 1], c[:, 2], c[:, 3]
        # b above a, overlapping in x
        ox0 = np.maximum(a[0], x0)
        ox1 = np.minimum(a[2], x1)
        gap = y0 - a[3]
        sel = np.nonzero((ox1 > ox0) & (gap > 0) & (gap < spacing))[0]
        for j in sel:
            b = tuple(int(v) for v in c[j])
            lo, hi = _span(int(ox0[j]), int(ox1[j]), int(a[0]), int(a[2]), b[0], b[2], width)
            add((int(ox0[j]), int(a[3]), int(ox1[j]), b[1]), tuple(int(v) for v in a), b,
                (lo, int(a[3]), hi, b[1]))
        # b to the right of a, overlapping in y
        oy0 = np.maximum(a[1], y0)
        oy1 = np.minimum(a[3], y1)
        gap = x0 - a[2]
        sel = np.nonzero((oy1 > oy0) & (gap > 0) & (gap < spacing))[0]
        for j in sel:
            b = tuple(int(v) for v in c[j])
            lo, hi = _span(int(oy0[j]), int(oy1[j]), int(a[1]), int(a[3]), b[1], b[3], width)
            add((int(a[2]), int(oy0[j]), b[0], int(oy1[j])), tuple(int(v) for v in a), b,
                (int(a[2]), lo, b[0], hi))
    return sorted(fills.items())


def _touching(boxes: np.ndarray, own: np.ndarray) -> np.ndarray:
    """Which ``boxes`` touch or overlap any rectangle of ``own``."""
    hit = np.zeros(len(boxes), dtype=bool)
    if not len(boxes) or not len(own):
        return hit
    bins = _Bins(own)
    for k, b in enumerate(boxes):
        cand = bins.near(b)
        if not len(cand):
            continue
        a = own[cand]
        hit[k] = bool(np.any((b[0] <= a[:, 2]) & (b[2] >= a[:, 0])
                             & (b[1] <= a[:, 3]) & (b[3] >= a[:, 1])))
    return hit

class _Bins:
    """Indices of a layer's boxes by coarse bin, for nearby-box queries."""

    SIZE = 20000

    def __init__(self, boxes: np.ndarray):
        self.bins: dict[tuple[int, int], list[int]] = defaultdict(list)
        n = self.SIZE
        for i, (x0, y0, x1, y1) in enumerate(boxes.tolist()):
            for bx in range(x0 // n, x1 // n + 1):
                for by in range(y0 // n, y1 // n + 1):
                    self.bins[bx, by].append(i)

    def near(self, box) -> np.ndarray:
        """Sorted indices of every box that may touch ``box`` (a superset)."""
        n = self.SIZE
        found: set[int] = set()
        for bx in range(int(box[0]) // n, int(box[2]) // n + 1):
            for by in range(int(box[1]) // n, int(box[3]) // n + 1):
                found.update(self.bins.get((bx, by), ()))
        return np.array(sorted(found), dtype=np.int64)

    def near_all(self, boxes: np.ndarray) -> np.ndarray:
        n = self.SIZE
        keys = set()
        for x0, y0, x1, y1 in boxes.tolist():
            for bx in range(x0 // n, x1 // n + 1):
                for by in range(y0 // n, y1 // n + 1):
                    keys.add((bx, by))
        found: set[int] = set()
        for key in keys:
            found.update(self.bins.get(key, ()))
        return np.array(sorted(found), dtype=np.int64)


class _Foreign:
    """Every box of a layer that is not the net's own, read near a fill."""

    def __init__(self, bins: _Bins, boxes: np.ndarray, mine: np.ndarray):
        self.bins, self.boxes, self.mine = bins, boxes, mine

    def near(self, fill, spacing: int) -> np.ndarray:
        idx = self.bins.near((fill[0] - spacing, fill[1] - spacing,
                              fill[2] + spacing, fill[3] + spacing))
        if len(idx):
            idx = idx[~self.mine[idx]]
        return self.boxes[idx]


def _clear(fill, foreign, spacing: int) -> bool:
    if isinstance(foreign, _Foreign):
        foreign = foreign.near(fill, spacing)
    if not len(foreign):
        return True
    near = ((foreign[:, 0] < fill[2] + spacing) & (foreign[:, 2] > fill[0] - spacing)
            & (foreign[:, 1] < fill[3] + spacing) & (foreign[:, 3] > fill[1] - spacing))
    return not bool(np.any(near))


def _covered(fill, own: np.ndarray, bins=None) -> bool:
    """Is the fill already inside one of the net's rectangles?"""
    if bins is not None:
        cand = bins.near(fill)
        if not len(cand):
            return False
        own = own[cand]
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
    # Layer index -> minimum area in DBU^2 (0: no rule or switched off).
    min_area = {}
    if MIN_AREA:
        by_name = min_areas(pdk.tech_lef_path)
        min_area = {layer.index: round(by_name[layer.name] * unit * unit)
                    for layer in layers if layer.name in by_name}
    area_fills = [0]
    edge_fills = [0]
    narrow: dict[str, int] = {}
    die = tuple(doc.die_area)
    unfixed: dict[str, int] = {}
    for layer, items in shapes.items():
        spacing = round(layers[layer].spacing * unit)
        if spacing <= 0:
            continue
        boxes = np.array([b for _, b in items], dtype=np.int64).reshape(-1, 4)
        by_name: dict[str, list[int]] = defaultdict(list)
        unowned = np.zeros(len(items), dtype=bool)
        for i, (n, _) in enumerate(items):
            if n is None:
                unowned[i] = True
            else:
                by_name[n].append(i)
        bins = _Bins(boxes)
        for name in sorted(routed):
            if name not in by_name:
                continue
            mine = np.zeros(len(items), dtype=bool)
            mine[by_name[name]] = True
            # Unowned metal that touches this net's metal is the same
            # polygon (GF180 cells draw VPW/VNW body pins over the VSS/VDD
            # rails), not a neighbour to keep spacing from.
            near = bins.near_all(boxes[mine])
            near = near[unowned[near]]
            if len(near):
                mine[near[_touching(boxes[near], boxes[mine])]] = True
            own = boxes[mine]
            # Only metal near a fill can refuse it (see _clear), so each
            # check reads the bins around that fill, not the whole layer.
            foreign = _Foreign(bins, boxes, mine)
            need = min_area.get(layer, 0)
            if need:
                grown = []
                for piece in _pieces(own):
                    rects = own[piece]
                    if _area_at_least(rects, need):
                        continue
                    box = (rects[:, 0].min(), rects[:, 1].min(),
                           rects[:, 2].max(), rects[:, 3].max())
                    for fill in _area_growths(box, need, layers[layer].direction == "HORIZONTAL"):
                        inside = (die[0] <= fill[0] and die[1] <= fill[1]
                                  and fill[2] <= die[2] and fill[3] <= die[3])
                        if inside and _clear(fill, foreign, spacing):
                            grown.append(fill)
                            break
                    else:
                        unfixed[name] = unfixed.get(name, 0) + 1
                if grown:
                    patches[name].extend((layer, fill) for fill in grown)
                    area_fills[0] += len(grown)
                    own = np.vstack([own, np.array(grown, dtype=np.int64)])
            width = max(1, round(layers[layer].width * unit))
            widened = []
            own_bins = _Bins(own)
            for fill in _edge_widenings(own, die, width):
                if _covered(fill, own, own_bins):
                    continue
                if _clear(fill, foreign, spacing):
                    widened.append(fill)
                else:
                    narrow[name] = narrow.get(name, 0) + 1
            if widened:
                patches[name].extend((layer, fill) for fill in widened)
                edge_fills[0] += len(widened)
                own = np.vstack([own, np.array(widened, dtype=np.int64)])
            for _ in range(passes):
                own_bins = _Bins(own)
                added = set()
                for plain, options in _gap_fill_options(own, spacing, width):
                    if _covered(plain, own, own_bins):
                        continue
                    for fill in options:
                        if _covered(fill, own, own_bins):
                            break
                        if _clear(fill, foreign, spacing):
                            added.add(fill)
                            break
                added = sorted(added)
                if not added:
                    break
                patches[name].extend((layer, fill) for fill in added)
                own = np.vstack([own, np.array(added, dtype=np.int64)])
    if not patches and not unfixed and not narrow:
        return result
    nets = tuple(replace(net, patches=tuple(patches.get(net.name, ()))) for net in result.nets)
    metrics = dict(result.metrics)
    metrics["notch_fills"] = (sum(len(v) for v in patches.values())
                              - area_fills[0] - edge_fills[0])
    if edge_fills[0] or narrow:
        metrics["edge_width_fills"] = edge_fills[0]
        if narrow:
            metrics["edge_width_unfixed"] = sum(narrow.values())
    if min_area:
        metrics["min_area_fills"] = area_fills[0]
        if unfixed:
            metrics["min_area_unfixed"] = sum(unfixed.values())
    return replace(result, nets=nets, metrics=metrics)
