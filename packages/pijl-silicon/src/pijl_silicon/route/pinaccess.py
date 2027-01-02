"""Per-cell-type pin access, worked out before routing.

Each signal pin of a standard cell needs at least one spot where its net
can put a via up to the next layer.  Many real pins are too narrow for the
via's lower pad on any routing track (GF180's 0.36 um Metal1 input strips
hold no 0.38 um Via1 pad), so the way in is a short jog along a lower-layer
track to a spot beside the pin.  This module:

1. lists, once per cell type, orientation and track phase, every via spot
   of every pin: the pad on the pin, or a pad reached by a straight jog
   along a lower-layer track (``candidates``);
2. for each placed cell, drops the spots that come closer than spacing to
   metal of another net or of no net (its own other pins and obstructions,
   neighbouring cells, the power grid), and picks one spot per pin so that
   no two picked spots of different nets come closer than spacing, also
   across neighbouring cells (``plan_pin_access``).

The picked spots become pin guards: blockers owned by the pin's net, so an
early net cannot take a later net's last way in (see ``_add_pin_guards``).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from math import ceil, floor, lcm
from typing import Iterable, Mapping, Sequence


@dataclass(frozen=True, slots=True)
class Spot:
    """One way in to a pin, relative to its cell's placement point."""

    cost: int
    x: int
    y: int
    # (layer index, (x0, y0, x1, y1)) shapes the net needs there: the
    # lower-layer jog and pad, and the upper-layer pad.
    shapes: tuple[tuple[int, tuple[int, int, int, int]], ...]
    via: str | None = None  # the via master whose pads these are


def _tracks(layer, unit: int, lo: int, hi: int) -> list[int]:
    step = round(layer.pitch * unit)
    base = round(layer.offset * unit)
    return [base + k * step for k in range(ceil((lo - base) / step), floor((hi - base) / step) + 1)]


def _gap(a, b) -> int:
    """Squared Euclidean gap between two boxes (0 if they touch or overlap)."""
    dx = max(b[0] - a[2], a[0] - b[2], 0)
    dy = max(b[1] - a[3], a[1] - b[3], 0)
    return dx * dx + dy * dy


def _inside(inner, outer) -> bool:
    return (outer[0] <= inner[0] and outer[1] <= inner[1]
            and inner[2] <= outer[2] and inner[3] <= outer[3])


def _overlaps(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def candidates(rects: Sequence[tuple[int, tuple[int, int, int, int]]], layers, unit: int,
               via_defs, *, reach: int = 2) -> list[Spot]:
    """Every via spot of one pin, in the pin's own coordinates.

    ``rects`` are the pin's rectangles (layer index, box).  A spot puts the
    default via from the pin's layer to the one above on a track of both
    layers.  Its lower pad either lies wholly on one pin rectangle (cost
    0) or sits up to ``reach`` tracks beside one, joined to it by a wire
    of the lower layer's width along the lower layer's preferred
    direction; the cost is that jog's length.  A pin whose rectangle holds
    no track of its own layer across it also gets spots on its centre
    line, with the pad wholly on it (the router allows an off-grid via
    only there; see ``geometry.pin_access``).
    """
    by_index = {layer.index: layer for layer in layers}
    out: dict[tuple, Spot] = {}
    for layer_index, box in rects:
        lower, upper = by_index.get(layer_index), by_index.get(layer_index + 1)
        default = via_defs.get((layer_index, layer_index + 1))
        if lower is None or upper is None or default is None:
            continue
        # The pair's default via, then its other single-cut masters (GF180's
        # Via1_HV/VH/VV), whose narrower pads let two pins' spots sit one
        # track apart; the router tries those where the default won't fit.
        masters = getattr(via_defs, "variants", {}).get((layer_index, layer_index + 1)) or (default,)
        if default not in masters:
            masters = (default,) + tuple(masters)
        else:
            masters = (default,) + tuple(m for m in masters if m is not default)
        for rank, model in enumerate(masters):
            _master_spots(out, rank, model, layer_index, box, lower, upper, unit, reach)
    return sorted(out.values(), key=lambda s: (s.cost, s.y, s.x, s.via or ""))


def _master_spots(out, rank, model, layer_index, box, lower, upper, unit, reach):
    """Spots of one via master on one pin rectangle (see candidates)."""
    if True:
        pads = {name.lower(): tuple(round(v * unit) for v in rect) for name, rect in model.rectangles}
        low, high = pads.get(lower.name.lower()), pads.get(upper.name.lower())
        if low is None or high is None:
            return
        verticals = [l for l in (lower, upper) if l.direction == "VERTICAL"]
        horizontals = [l for l in (lower, upper) if l.direction == "HORIZONTAL"]
        if not verticals or not horizontals:
            return
        vertical, horizontal = verticals[0], horizontals[0]
        half = round(lower.width * unit) // 2
        step_x = round(vertical.pitch * unit)
        step_y = round(horizontal.pitch * unit)
        along_x = lower.direction == "HORIZONTAL"   # jog direction on the lower layer
        x0, y0, x1, y1 = box
        if along_x:
            # Lower-layer tracks across the pin carry the jog; the via sits
            # on an upper-layer track up to ``reach`` pitches beyond the pin.
            ys = _tracks(horizontal, unit, y0 - low[1], y1 - low[3])
            xs = _tracks(vertical, unit, x0 - reach * step_x, x1 + reach * step_x)
            centre_only = not _tracks(lower, unit, y0, y1)
            if centre_only:
                ys = [(y0 + y1) // 2]
        else:
            xs = _tracks(vertical, unit, x0 - low[0], x1 - low[2])
            ys = _tracks(horizontal, unit, y0 - reach * step_y, y1 + reach * step_y)
            centre_only = not _tracks(lower, unit, x0, x1)
            if centre_only:
                xs = [(x0 + x1) // 2]
        for y in ys:
            for x in xs:
                pad = (x + low[0], y + low[1], x + low[2], y + low[3])
                top = (x + high[0], y + high[1], x + high[2], y + high[3])
                shapes = [(layer_index, pad), (upper.index, top)]
                if _inside(pad, box):
                    cost = 0
                elif centre_only:
                    continue
                elif along_x:
                    if not (y0 <= y - half and y + half <= y1):
                        continue
                    if pad[2] <= x0:
                        jog = (pad[2], y - half, x0 + half, y + half)
                        cost = x0 - pad[2]
                    elif pad[0] >= x1:
                        jog = (x1 - half, y - half, pad[0], y + half)
                        cost = pad[0] - x1
                    else:
                        # The pad hangs over the pin's edge: join them along
                        # the track (the pad's own width covers the gap).
                        jog = None
                        cost = max(x0 - pad[0], pad[2] - x1, 0)
                    if jog is not None:
                        shapes.insert(0, (layer_index, jog))
                    cost += step_x // 4  # a jog beats no spot, loses to a pad on the pin
                else:
                    if not (x0 <= x - half and x + half <= x1):
                        continue
                    if pad[3] <= y0:
                        jog = (x - half, pad[3], x + half, y0 + half)
                        cost = y0 - pad[3]
                    elif pad[1] >= y1:
                        jog = (x - half, y1 - half, x + half, pad[1])
                        cost = pad[1] - y1
                    else:
                        jog = None
                        cost = max(y0 - pad[1], pad[3] - y1, 0)
                    if jog is not None:
                        shapes.insert(0, (layer_index, jog))
                    cost += step_y // 4
                cost += rank  # the default master wins a tie
                key = (upper.index, x, y, model.name)
                spot = Spot(cost, x, y, tuple(shapes), model.name)
                if key not in out or spot.cost < out[key].cost:
                    out[key] = spot


class _Index:
    """Boxes by layer in coarse bins, with the net that owns each."""

    def __init__(self, size: int):
        self.size = size
        self.bins: dict[tuple[int, int, int], list] = defaultdict(list)

    def add(self, layer: int, box, net) -> None:
        s = self.size
        for bx in range(box[0] // s, box[2] // s + 1):
            for by in range(box[1] // s, box[3] // s + 1):
                self.bins[(layer, bx, by)].append((box, net))

    def clear(self, layer: int, box, net, spacing: int) -> bool:
        """No box of another net (or of none) closer than ``spacing``."""
        s = self.size
        limit = spacing * spacing
        for bx in range((box[0] - spacing) // s, (box[2] + spacing) // s + 1):
            for by in range((box[1] - spacing) // s, (box[3] + spacing) // s + 1):
                for other, owner in self.bins.get((layer, bx, by), ()):
                    if owner == net and net is not None:
                        continue
                    if _gap(box, other) < limit:
                        return False
        return True


def _spots_clear(a: Spot, b: Spot, ax: int, ay: int, bx: int, by: int, spacing) -> bool:
    for la, sa in a.shapes:
        sa = (sa[0] + ax, sa[1] + ay, sa[2] + ax, sa[3] + ay)
        for lb, sb in b.shapes:
            if la != lb:
                continue
            sb = (sb[0] + bx, sb[1] + by, sb[2] + bx, sb[3] + by)
            if _gap(sa, sb) < spacing[la] ** 2:
                return False
    return True


def plan_pin_access(doc, layers, unit: int, via_defs, pin_rects, terminal_nets: Mapping,
                    blockers: Mapping[int, Iterable], skip_nets, *, node_budget: int = 2000):
    """Pick one clear via spot per signal pin; return guards and stats.

    ``blockers`` is every fixed shape so far (cell pins and obstructions
    with their nets, the power grid).  Returns ``(guards, stats)`` where
    ``guards`` maps each terminal to its picked spot's shapes as
    ``(layer, box)`` in placed coordinates.
    """
    spacing = {layer.index: round(layer.spacing * unit) for layer in layers}
    pitch = max(round(layer.pitch * unit) for layer in layers)
    fixed = _Index(4 * pitch)
    guard_layers = set()
    for key in via_defs:
        guard_layers.update(key)
    for layer, boxes in blockers.items():
        if not isinstance(layer, int) or layer not in guard_layers:
            continue
        for shape in boxes:
            box = (shape.x0, shape.y0, shape.x1, shape.y1)
            fixed.add(shape.layer if shape.layer is not None else layer, box, shape.net)
    placement = {}
    for comp in doc.components:
        place = comp.placement
        if place is not None:
            placement[comp.name] = (comp.macro, place.orientation or "N", int(place.x), int(place.y))
    by_instance: dict[str, list] = defaultdict(list)
    for terminal, rects in pin_rects.items():
        net = terminal_nets.get(terminal)
        if net is None or net in skip_nets or terminal[0] not in placement:
            continue
        by_instance[terminal[0]].append(terminal)
    # Spots repeat wherever a cell's origin falls at the same place between
    # the tracks of the layers a spot uses.
    px = py = 1
    for layer in layers:
        if layer.index in guard_layers:
            step = round(layer.pitch * unit)
            if layer.direction == "VERTICAL":
                px = lcm(px, step)
            else:
                py = lcm(py, step)
    cache: dict[tuple, list[Spot]] = {}
    chosen = _Index(4 * pitch)
    guards: dict[tuple[str, str], tuple] = {}
    stats = {"pins": 0, "guarded": 0, "on_pin": 0, "jogged": 0, "no_clear_spot": 0,
             "no_joint_pick": 0, "cell_types": 0}

    def order(name):
        macro, orient, x, y = placement[name]
        return (y, x, name)

    for name in sorted(by_instance, key=order):
        macro, orient, ox, oy = placement[name]
        # Candidate spots depend only on the cell type, its orientation and
        # where its origin falls between tracks: work each out once.
        dx, dy = ox % px, oy % py
        base_x, base_y = ox - dx, oy - dy
        terminals = sorted(by_instance[name])
        options = []
        for terminal in terminals:
            stats["pins"] += 1
            key = (macro, orient, dx, dy, terminal[1])
            spots = cache.get(key)
            if spots is None:
                local = [(layer, (b[0] - base_x, b[1] - base_y, b[2] - base_x, b[3] - base_y))
                         for layer, b in pin_rects[terminal]]
                spots = candidates(local, layers, unit, via_defs)
                cache[key] = spots
            net = terminal_nets[terminal]
            clear = []
            for spot in spots:
                if all(fixed.clear(layer, (b[0] + base_x, b[1] + base_y, b[2] + base_x, b[3] + base_y),
                                   net, spacing[layer])
                       and chosen.clear(layer, (b[0] + base_x, b[1] + base_y, b[2] + base_x, b[3] + base_y),
                                        net, spacing[layer])
                       for layer, b in spot.shapes):
                    clear.append(spot)
            if not clear:
                stats["no_clear_spot"] += 1
                continue
            options.append((terminal, net, clear))
        # One spot per pin, pairwise clear between different nets: a small
        # depth-first search, cheapest spots first, fewest options first.
        options.sort(key=lambda item: (len(item[2]), item[0]))
        picked: list = [None] * len(options)
        nodes = [0]

        def search(i):
            if i == len(options):
                return True
            terminal, net, clear = options[i]
            for spot in clear:
                nodes[0] += 1
                if nodes[0] > node_budget:
                    return False
                if all(options[j][1] == net or _spots_clear(spot, picked[j], 0, 0, 0, 0, spacing)
                       for j in range(i)):
                    picked[i] = spot
                    if search(i + 1):
                        return True
            picked[i] = None
            return False

        if not search(0):
            # Keep what a greedy pass can place; the rest stay unguarded.
            picked = [None] * len(options)
            for i, (terminal, net, clear) in enumerate(options):
                for spot in clear:
                    if all(picked[j] is None or options[j][1] == net
                           or _spots_clear(spot, picked[j], 0, 0, 0, 0, spacing) for j in range(i)):
                        picked[i] = spot
                        break
        for (terminal, net, _clear), spot in zip(options, picked):
            if spot is None:
                stats["no_joint_pick"] += 1
                continue
            shapes = tuple((layer, (b[0] + base_x, b[1] + base_y, b[2] + base_x, b[3] + base_y))
                           for layer, b in spot.shapes)
            for layer, box in shapes:
                chosen.add(layer, box, net)
            guards[terminal] = shapes
            stats["guarded"] += 1
            stats["on_pin" if spot.cost == 0 else "jogged"] += 1
    stats["cell_types"] = len({key[:4] for key in cache})
    return guards, stats
