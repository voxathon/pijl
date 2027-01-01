"""Deterministic resource accounting for negotiated detailed routing.

Only emitted route geometry is negotiable.  LEF pins and obstructions remain
hard obstacles in every A* iteration.  The helpers here deliberately contain
no placement, PDK-name, or acceptance-policy special cases.
"""
from __future__ import annotations

import dataclasses
import os
import time
from collections import defaultdict
from dataclasses import dataclass
import numpy as np


class _BoxIndex:
    """Exact rectangle-overlap candidates for a fixed set of boxes.

    A plain scan compares every box on the layer with each query, which on a
    whole chip is about a hundred thousand boxes per searched edge.  Here the
    boxes are filed in levels of square buckets, each level four times wider
    than the one before: a box goes to the first level whose bucket is at
    least its size, under the bucket of its lower-left corner.  A query reads
    only the buckets it can reach on each level (or all of a level's boxes
    when that would be more buckets than ``_MAX_BUCKETS``).  Callers still
    apply the exact comparisons to the candidates, so results equal the full
    scan.
    """

    _MAX_BUCKETS = 64

    def __init__(self, x0, y0, x1, y1):
        self.count = len(x0)
        self.levels = []
        if not self.count:
            return
        size = np.maximum(x1 - x0, y1 - y0)
        step = int(max(1, 2 * np.percentile(size, 50)))
        left = np.arange(self.count)
        while len(left):
            fits = size[left] <= step
            here = left[fits]
            left = left[~fits]
            if len(here):
                self.levels.append((step, here, self._buckets(here, x0, y0, step)))
            step *= 4

    @staticmethod
    def _buckets(members, x0, y0, step):
        bx = x0[members] // step
        by = y0[members] // step
        order = np.lexsort((by, bx))
        members, bx, by = members[order], bx[order], by[order]
        change = np.nonzero((bx[1:] != bx[:-1]) | (by[1:] != by[:-1]))[0] + 1
        starts = [0, *change.tolist()]
        ends = [*change.tolist(), len(members)]
        return {(int(bx[a]), int(by[a])): members[a:b] for a, b in zip(starts, ends)}

    def candidates(self, qx0, qy0, qx1, qy1):
        """Indices of every box with x1 > qx0, x0 < qx1, y1 > qy0, y0 < qy1."""
        parts = []
        for step, members, buckets in self.levels:
            bx0, bx1 = int((qx0 - step) // step), int(qx1 // step)
            by0, by1 = int((qy0 - step) // step), int(qy1 // step)
            if (bx1 - bx0 + 1) * (by1 - by0 + 1) > min(self._MAX_BUCKETS, len(buckets)):
                parts.append(members)
                continue
            get = buckets.get
            for bx in range(bx0, bx1 + 1):
                for by in range(by0, by1 + 1):
                    found = get((bx, by))
                    if found is not None:
                        parts.append(found)
        if not parts:
            return np.zeros(0, dtype=np.int64)
        return parts[0] if len(parts) == 1 else np.concatenate(parts)


@dataclass(frozen=True, slots=True)
class _HistoryEntry:
    key: tuple

    @property
    def box(self):
        return self.key[2]


class PhysicalHistory:
    """Immutable, spatially indexed physical history for one iteration."""

    def __init__(self, counts):
        self.counts = dict(counts)
        self._indices = None

    def __len__(self):
        return len(self.counts)

    def cost(self, layer, raw, spacing, pitch):
        if not self.counts:
            return 0
        if self._indices is None:
            # A long supply wire makes a rectangle-bucket index visit almost
            # every bucket, while a short query visits almost every long
            # rectangle.  Both cases are the same four comparisons over a
            # few thousand immutable boxes.  Numpy evaluates those exact
            # comparisons as contiguous integer arrays instead of executing
            # millions of Python index/candidate calls per negotiated net.
            # Keep integer arithmetic so the accumulated PathFinder cost is
            # identical to the reference loop, including its determinism.
            grouped = {}
            for index in {key[0] for key in self.counts}:
                entries = sorted(key for key in self.counts if key[0] == index)
                boxes = np.asarray([key[2] for key in entries], dtype=np.int64)
                columns = (boxes[:, 0].copy(), boxes[:, 1].copy(),
                           boxes[:, 2].copy(), boxes[:, 3].copy())
                grouped[index] = columns + (
                    np.asarray([self.counts[key] for key in entries],
                               dtype=np.int64),
                    _BoxIndex(*columns),
                )
            self._indices = grouped
        arrays = self._indices.get(layer)
        if arrays is None:
            return 0
        x0, y0, x1, y1, counts, index = arrays
        near = index.candidates(raw[0] - spacing, raw[1] - spacing,
                                raw[2] + spacing, raw[3] + spacing)
        x0, y0, x1, y1, counts = x0[near], y0[near], x1[near], y1[near], counts[near]
        relevant = ((x1 > raw[0] - spacing) & (x0 < raw[2] + spacing)
                    & (y1 > raw[1] - spacing) & (y0 < raw[3] + spacing))
        # int(....) keeps the public scalar type independent of numpy.
        return int(pitch * counts[relevant].sum(dtype=np.int64))


# Pitches charged for each foreign shape an edge would touch, before the
# per-iteration present factor (PIJL_PRESENT_PITCHES, default 1).
PRESENT_CONFLICT_PITCHES = float(__import__("os").environ.get("PIJL_PRESENT_PITCHES", "1"))


class PhysicalPresent:
    """Mutable current-route physical congestion with exact net exclusion.

    Canonical track resources cannot represent via enclosures or off-grid
    terminal-anchor geometry.  This spatial ledger prices the same foreign
    emitted rectangles which ``overuse`` checks, and follows each sequential
    reroute.  A version invalidates per-net A* caches after every update.
    """
    def __init__(self, layers, unit):
        self.layers = layers
        self.unit = unit
        self.present_factor = 1.0
        self.version = 0
        self._indices = {}

    def update(self, shapes_by_net):
        # The index is built on first use: the C++ negotiated search prices
        # soft shapes itself and never asks, and rebuilding a whole chip's
        # index after every net was a seventh of an RV32E round.
        self._pending = dict(shapes_by_net)
        self.version += 1

    def _ensure(self):
        pending = getattr(self, "_pending", None)
        if pending is None:
            return
        self._pending = None
        self._build(pending)

    def _build(self, shapes_by_net):
        grouped = {}
        for name, shapes in shapes_by_net.items():
            for shape in shapes:
                if shape.layer is not None:
                    grouped.setdefault(shape.layer, []).append((name, shape.box))
        indices = {}
        for layer, entries in grouped.items():
            boxes = np.asarray([box for _, box in entries], dtype=np.int64)
            columns = (boxes[:, 0].copy(), boxes[:, 1].copy(),
                       boxes[:, 2].copy(), boxes[:, 3].copy())
            indices[layer] = columns + (
                np.asarray([name for name, _ in entries], dtype=object),
                _BoxIndex(*columns),
            )
        self._indices = indices

    def cost(self, layer, raw, spacing, pitch, net):
        self._ensure()
        arrays = self._indices.get(layer)
        if arrays is None:
            return 0
        x0, y0, x1, y1, names, index = arrays
        near = index.candidates(raw[0] - spacing, raw[1] - spacing,
                                raw[2] + spacing, raw[3] + spacing)
        x0, y0, x1, y1, names = x0[near], y0[near], x1[near], y1[near], names[near]
        relevant = ((x1 > raw[0] - spacing) & (x0 < raw[2] + spacing)
                    & (y1 > raw[1] - spacing) & (y0 < raw[3] + spacing)
                    & (names != net))
        present = int(relevant.sum())
        return int(pitch * PRESENT_CONFLICT_PITCHES * self.present_factor * present)


def resource_key(layer, layer_name, box):
    """Identify the actual physical layer shared by wires and via pads.

    Routed wires have only a routing index while ``_path_geometry`` also
    records the LEF name on each via rectangle.  Retaining that optional name
    for routed metal split one physical layer into disjoint conflict groups,
    allowing an overlapping wire and via pad to report zero overuse.  Only
    true cut rectangles (which have no routing index) need a name key.
    """
    return (layer if layer is not None else -1,
            "" if layer is not None else layer_name or "", tuple(box))


@dataclass(frozen=True, slots=True)
class Shape:
    key: tuple
    net: str
    spacing: int


def shapes_for(box, layers, unit):
    spacing = 0
    if box.layer is not None:
        layer = next(x for x in layers if x.index == box.layer)
        spacing = round(layer.spacing * unit)
    return Shape(resource_key(box.layer, box.layer_name, box.box), box.net, spacing)


def conflict_pairs(shapes):
    groups = defaultdict(list)
    for shape in shapes:
        groups[shape.key[:2]].append(shape)
    for physical_layer in sorted(groups):
        group = sorted(groups[physical_layer], key=lambda s: (s.key, s.net))
        # The group is sorted by box, so west edges only grow: once a right
        # shape starts at or beyond this one's east edge plus the widest
        # spacing, no later shape can conflict.  Same pairs, same order, but
        # a sweep instead of every pair (RV32E: 600,000 shapes).
        reach = max((s.spacing for s in group), default=0)
        for i, left in enumerate(group):
            a = left.key[2]
            limit = a[2] + reach
            for j in range(i + 1, len(group)):
                right = group[j]
                b = right.key[2]
                if b[0] >= limit:
                    break
                if left.net == right.net:
                    continue
                spacing = max(left.spacing, right.spacing)
                if (a[0] < b[2] + spacing and b[0] < a[2] + spacing
                        and a[1] < b[3] + spacing and b[1] < a[3] + spacing):
                    yield left, right


def overuse(shapes):
    pairs = list(conflict_pairs(shapes))
    counts = defaultdict(int)
    for left, right in pairs:
        counts[left.key] += 1
        counts[right.key] += 1
    return dict(counts), pairs


def conflicted_nets(physical, counts, names):
    """Nets in ``names`` with a shape in at least one conflict pair.

    ``counts`` is overuse()'s: how many conflict pairs each shape key is in.
    A shape in a single pair counts.  (This read ``> 1`` as if ``counts``
    still counted a shape's users, itself included, so a via pad 0.23 um
    from one wire on the next track, the commonest RV32E conflict, was never
    rerouted, nor was that wire: each was in one pair only.)
    """
    return {shape.net for shape in physical
            if shape.net in names and counts.get(shape.key, 0) > 0}


def history_update(history, counts):
    """Monotone integer history, independent of dictionary/set ordering."""
    out = dict(history)
    for key, count in sorted(counts.items()):
        out[key] = out.get(key, 0) + count
    return out


def inherited_history(box, layers, unit, history):
    """Transfer history to rerouted geometry which overlaps old resources.

    Detailed A* may split a long wire at different bends on every iteration.
    Keying history only by the complete rectangle would therefore erase the
    pressure at precisely the congested part which needs to persist.  The
    resource remains the exact physical rectangle and spacing rule; only its
    representation may be re-fragmented by a subsequent route.
    """
    shape = shapes_for(box, layers, unit)
    total = 0
    for key, count in history.items():
        if key[:2] != shape.key[:2]:
            continue
        a, b = shape.key[2], key[2]
        spacing = shape.spacing
        if (a[0] < b[2] + spacing and b[0] < a[2] + spacing
                and a[1] < b[3] + spacing and b[1] < a[3] + spacing):
            total += count
    return total


def present_cost(box, layers, unit, history, present):
    shape = shapes_for(box, layers, unit)
    return (1 + history.get(shape.key, 0)) * (1 + present.get(shape.key, 0))


def _refresh_present(occupancy, layers, unit):
    """Price every already-routed net against every *other* routed net.

    A* must see the current iteration's present cost, not the zero-initialized
    field from the preceding iteration.  Recomputing from the same conflict
    predicate as the overuse ledger also avoids stale incremental counters when
    a whole net is ripped up and replaced.
    """
    values = [shape for shapes in occupancy.values() for shape in shapes]
    present, _ = overuse(shapes_for(shape, layers, unit) for shape in values)
    for shape in values:
        key = resource_key(shape.layer, shape.layer_name, shape.box)
        object.__setattr__(shape, "present", present.get(key, 0))


@dataclass(slots=True)
class Result:
    document: object
    nets: list
    layers: tuple
    total_length: int
    total_vias: int
    history: list



def _track_axes(layers, unit, die):
    """Canonical cross-layer track coordinates shared by every two-pin A*."""
    from .grid import values
    xs, ys = set(), set()
    for layer in layers:
        step = round(layer.pitch * unit)
        base = round(layer.offset * unit)
        target = xs if layer.direction == "VERTICAL" else ys
        target.update(values(die[0], die[2], step, base) if target is xs
                      else values(die[1], die[3], step, base))
    return tuple(sorted(xs)), tuple(sorted(ys))


def _split_axis(lo, hi, coordinates):
    """Split an edge at canonical tracks without re-sorting the whole axis.

    A* edges are overwhelmingly one-track moves.  The former set/generator/
    sort decomposition rebuilt and allocated the same pair millions of times
    on the PhysicalPresent hot path.  Preserve the exact half-open coordinate
    semantics and ascending intervals, but use a binary search for long
    terminal edges and an immediate pair when no interior track exists.
    """
    from bisect import bisect_left, bisect_right
    if hi == lo:
        return ()
    first = bisect_right(coordinates, lo)
    last = bisect_left(coordinates, hi)
    if first == last:
        return ((lo, hi),)
    cuts = (lo, *coordinates[first:last], hi)
    return tuple(zip(cuts, cuts[1:]))


def path_resources(points, axes):
    """One canonical edge/via resource set, independent of A* segmentation."""
    xs, ys = axes
    out = set()
    for a, b in zip(points, points[1:]):
        al, ax, ay = a.layer, a.x, a.y
        bl, bx, by = b.layer, b.x, b.y
        if al != bl:
            out.add(("via", min(al, bl), ax, ay))
        elif ax != bx:
            for x0, x1 in _split_axis(min(ax, bx), max(ax, bx), xs):
                out.add(("wire", al, x0, ay, x1, ay))
        elif ay != by:
            for y0, y1 in _split_axis(min(ay, by), max(ay, by), ys):
                out.add(("wire", al, ax, y0, ax, y1))
    return out


class TrackCosts:
    """PathFinder present/history cost on canonical track resources.

    ``occupancy`` maps resource -> set of net names.  A set is essential: a
    branching net or a segment split into many rectangles is still one user.
    The unchanged exact rectangle ledger decides convergence separately.
    """
    def __init__(self, occupancy, history, axes, layers, unit, physical_history=None,
                 present_factor=1.0, physical_present=None):
        self.occupancy = occupancy
        self.history = history
        self.axes = axes
        self.layers = layers
        self.unit = unit
        self.physical_history = (physical_history if physical_history is not None
                                 else PhysicalHistory({}))
        self.present_factor = present_factor
        self.physical_present = physical_present
        self.cache = {}
        self.net = None
        self.models = {model.index: model for model in layers}
        self.pitches = {index: max(1, round(model.pitch * unit))
                        for index, model in self.models.items()}
        self.reaches = {index: max(1, (round(model.spacing * unit) + self.pitches[index] - 1)
                                      // self.pitches[index])
                        for index, model in self.models.items()}

    def native_obstacle_cost(self, layer, raw, obstacle):
        """Price of crossing one soft (routed) shape, for the C++ search.

        The C++ search (``PIJL_NATIVE_NEGOTIATE=1``) prices a candidate wire
        or via by the soft shapes it comes within spacing of, one price per
        shape, rather than by track resources and the edge's own box.  A
        shape costs what the Python search charges for it (one pitch, times
        its PathFinder weights), plus one shape's physical present cost, plus
        the physical history over the shape.  Track-resource history is
        left out; the physical history carries the same rounds of conflict.
        """
        key = ("native", layer, raw)
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        pitch = self.pitches[layer]
        model = self.models[layer]
        value = (pitch * (1 + getattr(obstacle, "history", 0))
                 * (1 + getattr(obstacle, "present", 0)))
        value += pitch * PRESENT_CONFLICT_PITCHES * self.present_factor
        value += self.physical_history.cost(layer, raw, round(model.spacing * self.unit), pitch)
        self.cache[key] = value
        return value

    def _edge_resources(self, a, b):
        """One A* graph step, independent of DEF path segmentation."""
        if a[0] != b[0]:
            return (("via", min(a[0], b[0]), a[1], a[2]),)
        if a[1] != b[1]:
            # Terminal-anchor edges may span many canonical track intervals.
            # Price precisely the resources which path_resources() will later
            # account for; one monolithic interval cannot match occupancy on
            # an occupied subinterval and therefore makes that portion free.
            x0, x1 = min(a[1], b[1]), max(a[1], b[1])
            intervals = (_split_axis(x0, x1, self.axes[0]) if len(self.axes) > 1
                         else ((x0, x1),))
            return tuple(("wire", a[0], lo, a[2], hi, a[2])
                         for lo, hi in intervals)
        if a[2] != b[2]:
            y0, y1 = min(a[2], b[2]), max(a[2], b[2])
            intervals = (_split_axis(y0, y1, self.axes[1]) if len(self.axes) > 1
                         else ((y0, y1),))
            return tuple(("wire", a[0], a[1], lo, a[1], hi)
                         for lo, hi in intervals)
        return ()

    def _edge_cost(self, a, b):
        key = (self.net, a, b)
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        value = 0
        for resource in self._edge_resources(a, b):
            if resource[0] == "via":
                expanded = (resource, ("via", resource[1] + 1, resource[2], resource[3]))
            else:
                _, layer, x0, y0, x1, y1 = resource
                step = self.pitches[layer]
                reach = self.reaches[layer]
                if x0 == x1:
                    expanded = tuple((resource[0], layer, x0 + dx, y0, x1 + dx, y1)
                        for dx in range(-reach * step, reach * step + 1, step))
                else:
                    expanded = tuple((resource[0], layer, x0, y0 + dy, x1, y1 + dy)
                        for dy in range(-reach * step, reach * step + 1, step))
            for expanded_resource in expanded:
                users = self.occupancy.get(expanded_resource, ())
                present = 0
                for name in users:
                    if name != self.net:
                        present += 1
                if present:
                    base = self.pitches[expanded_resource[1]]
                    value += base * (1 + self.history.get(expanded_resource, 0)) * self.present_factor * present
        self.cache[key] = value
        return value

    def _cost(self, resources):
        value = 0
        expanded = set(resources)
        for resource in resources:
            if resource[0] == "via":
                _, layer, x, y = resource
                expanded.add(("via", layer + 1, x, y))
            else:
                # Parallel same-layer tracks within minimum spacing are one
                # negotiation neighborhood.  Exact emitted spacing remains
                # the independent hard convergence predicate.
                expanded.add(resource)
                kind, layer, x0, y0, x1, y1 = resource
                model = next(x for x in self.layers if x.index == layer)
                step = max(1, round(model.pitch * self.unit))
                reach = max(1, (round(model.spacing * self.unit) + step - 1) // step)
                if x0 == x1:
                    for dx in range(-reach * step, reach * step + 1, step):
                        expanded.add((kind, layer, x0 + dx, y0, x1 + dx, y1))
                else:
                    for dy in range(-reach * step, reach * step + 1, step):
                        expanded.add((kind, layer, x0, y0 + dy, x1, y1 + dy))
        for resource in expanded:
            users = self.occupancy.get(resource, ())
            present = sum(name != self.net for name in users)
            if present:
                layer = next(x for x in self.layers if x.index == resource[1])
                base = max(1, round(layer.pitch * self.unit))
                value += base * (1 + self.history.get(resource, 0)) * self.present_factor * present
        return value

    def get(self, key, default=0):
        version = self.physical_present.version if self.physical_present else 0
        cached = self.cache.get(key)
        if cached is not None and cached[0] == version:
            return cached[1]
        layer, raw = key
        model = next(x for x in self.layers if x.index == layer)
        pitch = max(1, round(model.pitch * self.unit))
        value = 0
        spacing = round(model.spacing * self.unit)
        value = self.physical_history.cost(layer, raw, spacing, pitch)
        if self.physical_present is not None:
            value += self.physical_present.cost(
                layer, raw, spacing, pitch, self.net)
        self.cache[key] = (version, value)
        return value

    def box_cost(self, layer, raw):
        key = (layer, raw)
        version = self.physical_present.version if self.physical_present else 0
        cached = self.cache.get(key)
        if cached is None or cached[0] != version:
            model = self.models[layer]
            value = self.physical_history.cost(
                layer, raw, round(model.spacing * self.unit), self.pitches[layer])
            if self.physical_present is not None:
                value += self.physical_present.cost(
                    layer, raw, round(model.spacing * self.unit),
                    self.pitches[layer], self.net)
            cached = (version, value)
            self.cache[key] = cached
        return cached[1]

    def path_cost(self, a, b):
        return self._edge_cost(a, b)

    def via_cost(self, a, b):
        return self._edge_cost(a, b)


def _candidate(net, points, via_defs, layers):
    from . import RoutedNet, Via, layer_by_index
    return RoutedNet(net.name, tuple(net.connections), tuple(points),
        tuple(Via(via_defs[tuple(sorted((a.layer, b.layer)))].name,
                  layer_by_index(layers, min(a.layer, b.layer)).name,
                  layer_by_index(layers, max(a.layer, b.layer)).name,
                  via_defs[tuple(sorted((a.layer, b.layer)))].cut, a.x, a.y)
              for a, b in zip(points, points[1:]) if a.layer != b.layer))


# Entries kept in negotiate()'s shared static-clearance memo before it is
# dropped at the next net boundary (about 1.3 KB per entry).
STATIC_CLEAR_CACHE_LIMIT = 200_000


def warm_state(doc, pdk, hard, seed, layers, via_defs, unit, die, *, power_grid=False):
    """A ``negotiate`` resume state that starts from a hard route.

    Round 1 keeps every net the hard route placed and rebuilds only the ones
    it left unrouted (``hard.metrics["unrouted"]``), with the placed nets
    priced as soft geometry.  Later rounds rebuild the nets in conflict, as
    after any other round.
    """
    from . import _path_geometry, _supply_net_names
    axes = _track_axes(layers, unit, die)
    fixed = _supply_net_names(doc, pdk) if power_grid else frozenset()
    routes = {net.name: net for net in hard.nets if net.name not in fixed}
    previous = {name: list(_path_geometry(net, layers, via_defs, unit, die))
                for name, net in routes.items()}
    resources = {name: path_resources(net.points, axes) for name, net in routes.items()}
    return {
        "format": 1,
        "identity": (doc.design, seed, unit, tuple(die), tuple(axes)),
        "next_iteration": 1,
        "history": {},
        "report": [],
        "physical_counts": {},
        "present_factor": 1.0,
        "previous": previous,
        "previous_resources": dict(resources),
        "retained_resources": dict(resources),
        "previous_routes": routes,
        "congested": set(hard.metrics.get("unrouted", ())),
    }


def negotiate(doc, pdk, seed, layers, via_defs, unit, die, *, max_iterations=30,
              reporter=None, history_factor=3.0, present_growth=1.4,
              physical_history_limit=None, resume_state=None,
              state_reporter=None, source_track_access=False, global_route=False,
              power_grid=False):
    """All-net rip-up/reroute using the complete production terminal model.

    With ``power_grid`` the supplies are the fixed power grid of
    :mod:`.pdn`, laid down by every production call as hard geometry; only
    the signal nets negotiate, against it and against each other.
    """
    from . import _route_once, _path_geometry, RouteError, _supply_net_names
    if max_iterations < 1 or max_iterations > 1000:
        raise RouteError("negotiated iterations must be between 1 and 1000")
    import copy
    import pickle
    axes = _track_axes(layers, unit, die)
    history = {}
    report = []
    physical_history = PhysicalHistory({})
    physical_present = PhysicalPresent(layers, unit)
    physical_counts = {}
    present_factor = 1.0
    previous = {}
    previous_resources = {}
    retained_resources = {}
    previous_routes = {}
    congested = set()
    start_iteration = 0
    if resume_state is not None:
        # Resume the algorithm, not merely its reported overuse.  Every input
        # to the next deterministic rip-up decision and A* cost is restored;
        # static geometry caches are deliberately rebuilt from this PDK/doc.
        state = copy.deepcopy(resume_state)
        if isinstance(state, dict) and "format" not in state:
            raise RouteError("negotiated resume state does not match this route")
        identity = (doc.design, seed, unit, tuple(die), tuple(axes))
        if state.get("format") != 1 or state.get("identity") != identity:
            raise RouteError("negotiated resume state does not match this route")
        start_iteration = state["next_iteration"]
        if not 0 <= start_iteration <= max_iterations:
            raise RouteError("negotiated resume iteration is outside the requested bound")
        history = state["history"]
        report = state["report"]
        physical_counts = state["physical_counts"]
        physical_history = PhysicalHistory(physical_counts)
        present_factor = state["present_factor"]
        previous = state["previous"]
        previous_resources = state["previous_resources"]
        retained_resources = state["retained_resources"]
        previous_routes = state["previous_routes"]
        congested = state["congested"]
        # A save made partway through a round (PIJL_NEGOTIATION_STATE_SECONDS)
        # also holds that round's progress: the round resumes after its last
        # finished net.
        mid_round = state.get("mid_round")
    else:
        mid_round = None
    # A separate immutable static blocker cache is built by the production
    # path.  The supplied cache is local to this negotiation and deterministic.
    cache = {"blockers": (), "indices": None, "clear": {}}
    fixed = _supply_net_names(doc, pdk) if power_grid else frozenset()
    neutral_retries = 0
    routed_nets = [net for net in doc.nets if net.name not in fixed]
    skip_failed = __import__("os").environ.get("PIJL_NEGOTIATION_SKIP_FAILED") == "1"
    checkpoint_path = __import__("os").environ.get("PIJL_NEGOTIATION_STATE")
    # With a state file, also save partway through a round, every this many
    # seconds (0 turns it off): an RV32E round runs for hours.
    mid_seconds = float(__import__("os").environ.get("PIJL_NEGOTIATION_STATE_SECONDS", "300") or 0)
    identity = (doc.design, seed, unit, tuple(die), tuple(axes))
    last_save = __import__("time").monotonic()

    def save(payload):
        from pathlib import Path
        destination = Path(checkpoint_path)
        temporary = destination.with_name(destination.name + ".tmp")
        with temporary.open("wb") as stream:
            pickle.dump(payload, stream, protocol=5)
            stream.flush()
            __import__("os").fsync(stream.fileno())
        __import__("os").replace(temporary, destination)

    supply_index = {}

    def supply_geometry():
        """The fixed shapes every net in this call is routed against,
        bucketed once."""
        if "index" in supply_index:
            return supply_index["index"]
        if cache.get("setup") is None and candidates_for_setup:
            # No net has been routed in this call yet (a resume whose last
            # round ended clean): route one with neutral prices to build the
            # shared setup, and discard the route.
            name = candidates_for_setup[0]
            neutral = TrackCosts(defaultdict(set), {}, axes, layers, unit, None, 1.0,
                                 PhysicalPresent(layers, unit))
            neutral.net = name
            try:
                _route_once(doc, pdk, seed=seed, negotiation_costs={name: neutral},
                            routing_cache=cache, soft_routes={}, only_net=name,
                            source_track_access=source_track_access,
                            global_route=global_route, power_grid=power_grid)
            except RouteError:
                pass
        stored = cache.get("setup")
        ordered = []
        if stored is not None:
            # Every fixed shape of the setup (the power grid, cell pins and
            # obstructions), each with its layer from its key, except the
            # pin guards: those reserve room for a pin's own via and are not
            # metal.  The final gate compares candidates with the same set.
            setup_blockers, guard_shapes = stored[1][6], stored[1][21]
            guards = {id(shape) for shapes in guard_shapes.values() for shape in shapes}
            for layer, values in setup_blockers.items():
                if not isinstance(layer, int):
                    continue
                for shape in values:
                    if id(shape) in guards:
                        continue
                    if shape.layer is None:
                        shape = dataclasses.replace(shape, layer=layer)
                    ordered.append((shape.net, shape))
        supply_index["index"] = (ordered, _ShapeBuckets(ordered))
        return supply_index["index"]

    def supply_conflicts(nets):
        """Signal nets with a shape closer than spacing to fixed metal of
        another net or of no net (the power grid, cell pins, obstructions).

        The search treats fixed metal as hard, so a route it builds never
        does this; a route kept from an earlier pass (a resume, a warm
        start) can, when the grid or the via shapes have changed since.
        Such a net is rerouted."""
        ordered, index = supply_geometry()
        if not ordered:
            return set()
        owner_of = [owner for owner, _ in ordered]
        spacing_of = {layer.index: max(0, round(layer.spacing * unit)) for layer in layers}
        bad = set()
        for net in nets:
            for shape in _path_geometry(net, layers, via_defs, unit, die):
                if shape.layer is None:
                    continue
                gap = spacing_of[shape.layer]
                a = shape.box
                if any(owner_of[i] != net.name
                       and a[0] < o[2] + gap and o[0] < a[2] + gap
                       and a[1] < o[3] + gap and o[1] < a[3] + gap
                       for i, o in ((i, ordered[i][1].box) for i in index.near(
                           shape.layer, (a[0] - gap, a[1] - gap, a[2] + gap, a[3] + gap)))):
                    bad.add(net.name)
                    break
        return bad

    candidates_for_setup = [net.name for net in routed_nets]

    for iteration in range(start_iteration, max_iterations):
        resumed = mid_round if iteration == start_iteration else None
        mid_round = None
        neutral_retries = 0 if resumed is None else resumed["neutral_retries"]
        unplaced_now = set() if resumed is None else set(resumed["unplaced_now"])
        # Soft copies of the last round's shapes (see _route_once).
        cache.pop("soft_copies", None)
        cache.pop("soft_index", None)
        physical_present.present_factor = present_factor
        physical_present.update(previous)
        costs = {}
        # Start from the previous complete route.  After each deterministic
        # rip-up/reroute below, update this shared map to the current route:
        # later nets must negotiate against the new geometry, not against a
        # stale iteration-start snapshot.  Cost methods exclude the current
        # net, so this is also exact before the first reroute.
        if resumed is not None:
            # Mid-round: the occupancy as the round left it (nets not yet
            # reached still hold their round-start resources).
            occupancy = resumed["occupancy"]
        else:
            occupancy = defaultdict(set)
            for name, values in previous_resources.items():
                for resource in values:
                    occupancy[resource].add(name)
        for net in doc.nets:
            item = TrackCosts(occupancy, history, axes, layers, unit, physical_history,
                              present_factor, physical_present)
            item.net = net.name
            costs[net.name] = item
        # PathFinder rip-up: every net participating in a resource or physical
        # conflict is rebuilt, while clean nets retain their exact geometry.
        # The first iteration necessarily builds every net.  No net ordering
        # or selective conflict suppression is involved.
        candidates = [] if resumed is None else resumed["candidates"]
        resources = {} if resumed is None else resumed["resources"]
        shapes_by_net = {} if resumed is None else resumed["shapes_by_net"]
        done = 0 if resumed is None else resumed["done"]
        net_start = __import__("time").monotonic()
        for net_index, net in enumerate(routed_nets, 1):
            if net_index <= done:
                continue
            if (checkpoint_path and mid_seconds > 0
                    and __import__("time").monotonic() - last_save >= mid_seconds):
                # Everything below is as it stands after nets 1..net_index-1;
                # a resume continues with this net.
                save({"format": 1, "identity": identity,
                      "next_iteration": iteration, "history": history,
                      "report": report, "physical_counts": physical_counts,
                      "present_factor": present_factor, "previous": previous,
                      "previous_resources": previous_resources,
                      "retained_resources": retained_resources,
                      "previous_routes": previous_routes, "congested": congested,
                      "mid_round": {"done": net_index - 1, "candidates": candidates,
                                    "resources": resources,
                                    "shapes_by_net": shapes_by_net,
                                    "occupancy": occupancy,
                                    "unplaced_now": sorted(unplaced_now),
                                    "neutral_retries": neutral_retries}})
                last_save = __import__("time").monotonic()
                if __import__("os").environ.get("PIJL_NEGOTIATION_NET_LEDGER"):
                    print(f"NEGOTIATION_SAVED iteration={iteration + 1} done={net_index - 1}",
                          flush=True)
            if iteration and net.name not in congested:
                chosen = previous_routes[net.name]
                candidates = [x for x in candidates if x.name != net.name] + [chosen]
                resources[net.name] = retained_resources[net.name]
                shapes_by_net[net.name] = previous[net.name]
                continue
            # All target-access searches for this net see the same soft shapes
            # and access exemptions.  Never carry combined predicates across
            # a net/iteration boundary.
            # Dynamic predicates are valid only for this net against this
            # exact occupancy snapshot.  Shared static indices/clears survive;
            # the bounded dynamic cache does not cross a net boundary.
            cache["work"] = {}
            # The shared static-clearance memo is pure (LEF geometry only),
            # so dropping it changes no result.  Unbounded it grew to millions
            # of entries (~1.3 KB each) on ripple32 and the route was killed
            # for memory; few of them are ever reused.
            if len(cache["clear"]) > STATIC_CLEAR_CACHE_LIMIT:
                cache["clear"].clear()
            cache["dynamic_complete"] = {}
            cache["dynamic_complete_limit"] = 200000
            other_shapes = {name: shapes for name, shapes in previous.items()
                            if name != net.name}
            route_kwargs = dict(routing_cache=cache, soft_routes=other_shapes,
                                only_net=net.name, source_track_access=source_track_access,
                                global_route=global_route, power_grid=power_grid)
            try:
                result = _route_once(doc, pdk, seed=seed,
                                     negotiation_costs={net.name: costs[net.name]},
                                     **route_kwargs)
            except RouteError:
                # Steep congestion prices can lead a net's tree to wall off its
                # own last terminal although a legal route exists.  Rebuild
                # this net with neutral prices (other nets' wires still
                # priced as soft); the next iteration negotiates its conflicts.
                neutral = TrackCosts(defaultdict(set), {}, axes, layers, unit, None, 1.0,
                                     PhysicalPresent(layers, unit))
                neutral.net = net.name
                cache["work"] = {}
                cache["dynamic_complete"] = {}
                try:
                    result = _route_once(doc, pdk, seed=seed,
                                         negotiation_costs={net.name: neutral}, **route_kwargs)
                except RouteError:
                    if not skip_failed:
                        raise
                    # PIJL_NEGOTIATION_SKIP_FAILED=1: a net with no route this
                    # round keeps its last route, or none, and is rebuilt
                    # next round (it stays congested), instead of ending the
                    # whole negotiation.
                    costs.pop(net.name).cache.clear()
                    unplaced_now.add(net.name)
                    if net.name in previous_routes:
                        candidates = ([x for x in candidates if x.name != net.name]
                                      + [previous_routes[net.name]])
                        resources[net.name] = retained_resources.get(
                            net.name, path_resources(previous_routes[net.name].points, axes))
                        shapes_by_net[net.name] = previous[net.name]
                    continue
                neutral_retries += 1
            # Each net's TrackCosts memo serves only its own search above.
            # Kept until the iteration ended, every rerouted net's memo stayed
            # alive at once (ripple32: GBs by the second iteration).
            costs.pop(net.name).cache.clear()
            if len([x for x in result.nets if x.name not in fixed]) != 1:
                raise RouteError("negotiated production route returned partial nets")
            if __import__("os").environ.get("PIJL_NEGOTIATION_NET_LEDGER"):
                import json
                import time
                print(json.dumps({"iteration": iteration + 1,
                                  "net_index": net_index,
                                  "net_count": len(doc.nets),
                                  "net": net.name,
                                  "net_seconds": time.monotonic() - net_start}), flush=True)
                net_start = time.monotonic()
            # _route_once currently routes the complete document.  Select this
            # net, but its all-other soft geometry remains exactly the prior
            # complete iteration.  Subsequent nets see the updated candidate.
            chosen = next(x for x in result.nets if x.name == net.name)
            candidates = [x for x in candidates if x.name != net.name] + [chosen]
            old_resources = resources.get(net.name, ())
            resources[net.name] = path_resources(chosen.points, axes)
            if iteration:
                for resource in old_resources:
                    occupancy[resource].discard(net.name)
            for aa,bb in zip(chosen.points,chosen.points[1:]):
                if aa.layer == bb.layer and aa.x != bb.x and aa.y != bb.y:
                    print('BADPOINTS', net.name, aa, bb, 'N',len(chosen.points), flush=True)
                    print('ALLPOINTS', chosen.points, flush=True)
                    raise RuntimeError('bad points')
            shapes_by_net[net.name] = list(_path_geometry(
                chosen, layers, via_defs, unit, die))
            previous = {name: shapes for name, shapes in previous.items()
                        if name != net.name}
            previous[net.name] = shapes_by_net[net.name]
            physical_present.update(previous)
            previous_resources = dict(resources)
            previous_routes[net.name] = chosen
            # Present occupancy follows each accepted reroute immediately.
            # Rebuild only this net's two resource sets; all other users stay
            # shared and every TrackCosts instance observes the same update.
            if iteration:
                for resource in resources[net.name]:
                    occupancy[resource].add(net.name)
        order = {x.name: i for i, x in enumerate(doc.nets)}
        candidates.sort(key=lambda n: order[n.name])
        # Retained nets do not rebuild previous_resources above; snapshot the
        # complete candidate resource set for the next rip-up decision.
        retained_resources = dict(resources)
        all_shapes = [s for net in candidates
                      for s in _path_geometry(net, layers, via_defs, unit, die)]
        physical = [shapes_for(s, layers, unit) for s in all_shapes]
        counts, pairs = overuse(physical)
        physical_by_net = {name: [shapes_for(s, layers, unit)
                                  for s in shapes]
                           for name, shapes in previous.items()}
        congested = conflicted_nets(physical, counts, physical_by_net)
        graph_occupancy = defaultdict(set)
        for name, values in previous_resources.items():
            for resource in values:
                graph_occupancy[resource].add(name)
        resource_overuse = sum(max(0, len(users) - 1)
                               for users in graph_occupancy.values())
        # ``resources`` is the complete current-candidate snapshot, including
        # nets retained without an A* call.  ``previous_resources`` contains
        # only nets rebuilt in this iteration and therefore cannot be used to
        # classify retained supply (or signal) nets.
        congested.update(name for name in previous_routes
                         if any(len(graph_occupancy[resource]) > 1
                                for resource in resources[name]))
        entry = {"iteration": iteration + 1,
                 "overuse": sum(counts.values()),
                 "conflict_pairs": len(pairs),
                 "resource_overuse": resource_overuse,
                 "history_resources": len(history),
                 "physical_history_resources": len(physical_history),
                 "history_factor": history_factor,
                 "present_factor": present_factor}
        if neutral_retries:
            entry["neutral_retries"] = neutral_retries
        placed_names = {x.name for x in candidates}
        unplaced = {net.name for net in routed_nets if net.name not in placed_names}
        if unplaced or unplaced_now:
            entry["unplaced"] = len(unplaced)
            entry["failed_this_round"] = len(unplaced_now)
            congested.update(unplaced | unplaced_now)
        supply_bad = supply_conflicts(candidates) if power_grid else set()
        if supply_bad:
            entry["fixed_metal_conflicts"] = len(supply_bad)
            congested.update(supply_bad)
        report.append(entry)
        if reporter is not None:
            reporter(dict(entry))
        if not pairs and not unplaced and not supply_bad:
            # Re-run the production hard route as an independent final gate;
            # no soft candidate is emitted merely because graph demand is 1.
            hard = _route_once(doc, pdk, seed=seed,
                               final_candidates=candidates,
                               source_track_access=source_track_access,
                               power_grid=power_grid)
            return Result(doc, list(hard.nets), layers,
                          hard.metrics["wirelength_dbu"],
                          hard.metrics["via_count"], report)
        # Physical spacing conflicts are first-class monotone history.  This
        # prevents a canonical-resource two-cycle from freezing history while
        # the emitted DEF remains overused.
        retained = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        if physical_history_limit is not None:
            retained = retained[:physical_history_limit]
        for key, count in retained:
            physical_counts[key] = physical_counts.get(key, 0) + history_factor * count
        physical_history = PhysicalHistory(physical_counts)
        for resource, users in sorted(graph_occupancy.items(), key=repr):
            excess = max(0, len(users) - 1)
            if excess:
                history[resource] = history.get(resource, 0) + history_factor * excess
        present_factor *= present_growth
        checkpoint = __import__("os").environ.get("PIJL_NEGOTIATION_STATE")
        if state_reporter is not None or checkpoint:
            resume_payload = copy.deepcopy({
                "format": 1,
                "identity": (doc.design, seed, unit, tuple(die), tuple(axes)),
                "next_iteration": iteration + 1,
                "history": history,
                "report": report,
                "physical_counts": physical_counts,
                "present_factor": present_factor,
                "previous": previous,
                "previous_resources": previous_resources,
                "retained_resources": retained_resources,
                "previous_routes": previous_routes,
                "congested": congested,
            })
            if state_reporter is not None:
                state_reporter(resume_payload)
            # Optional machine-owned durable continuation, used by the real
            # convergence runner.  Atomic replacement prevents a shell timeout
            # from leaving a partially serialized resume point.
            if checkpoint:
                save(resume_payload)
                last_save = __import__("time").monotonic()
    raise RouteError("negotiated congestion did not converge; iterations="
                     + repr(report))

class _Window:
    """A rectangular search region for :func:`~.grid.route_access`."""

    def __init__(self, bbox):
        self.bbox = bbox

    def contains(self, x, y):
        x0, y0, x1, y1 = self.bbox
        return x0 <= x <= x1 and y0 <= y <= y1


class _ShapeBuckets:
    """Indices of ``(owner, shape)`` entries by layer and coarse bin.

    ``near`` returns, in ascending order, every entry on a layer whose box
    overlaps the query box (possibly a few more); ``near_any`` does the same
    over all layers.  Only shapes that cannot overlap are left out.
    """

    SIZE = 20000

    def __init__(self, ordered):
        self.bins = {}
        self.layered = {}
        for i, (_owner, shape) in enumerate(ordered):
            if shape.layer is None:
                continue
            for key in self._keys(shape.box):
                self.bins.setdefault((shape.layer,) + key, []).append(i)
            self.layered.setdefault(shape.layer, None)

    def _keys(self, box):
        n = self.SIZE
        for bx in range(box[0] // n, box[2] // n + 1):
            for by in range(box[1] // n, box[3] // n + 1):
                yield bx, by

    def near(self, layer, box):
        found = set()
        for key in self._keys(box):
            found.update(self.bins.get((layer,) + key, ()))
        return sorted(found)

    def near_any(self, box):
        found = set()
        for layer in self.layered:
            for key in self._keys(box):
                found.update(self.bins.get((layer,) + key, ()))
        return sorted(found)


def validate_candidates(candidates, layers, via_defs, unit, die, blockers,
                        access_by_net, pin_points):
    """Validate the exact complete candidate set with every foreign net hard.

    Calling ``route_two(a, b)`` alone is not a gate: it could find a detour
    while the stored straight segment is illegal.  Here every candidate shape
    is itself checked against all static and other-net rectangles using the
    same spacing predicate as detailed routing.  Only terminal access is
    net-specific: ``access_by_net`` supplies each candidate's own rectangles,
    never an exemption for an unrelated net's terminals.  Passing a subset of
    candidates would remove foreign routed geometry and is not a valid gate.
    """
    from . import _path_geometry, RouteError, _connectivity, _clearance_margin
    from .grid import route_two
    all_geometry = {net.name: _path_geometry(net, layers, via_defs, unit, die)
                    for net in candidates}
    # Every shape in the order the checks below read them: static blockers,
    # then each net's shapes in candidate order.  A net's view of "foreign"
    # is this list without its own entries, so the first conflict found by
    # index is the same one a plain scan of that list would find.  The
    # buckets only skip shapes too far away to conflict (RV32E: 600,000
    # shapes, 19,000 nets; the plain scan was ~10^10 comparisons).
    ordered = [(None, shape) for shape in blockers]
    for name, shapes in all_geometry.items():
        ordered.extend((name, shape) for shape in shapes)
    index = _ShapeBuckets(ordered)
    reach = _clearance_margin(layers, via_defs, unit)
    window = max(reach, round(max(l.pitch for l in layers) * unit) * 10)
    spacing_of = {layer.index: max(0, round(layer.spacing * unit)) for layer in layers}
    progress_every = int(os.environ.get("PIJL_ROUTE_PROGRESS", "0") or 0)
    started = time.monotonic()
    for done, net in enumerate(candidates):
        if progress_every and done and done % progress_every == 0:
            print(f"FINAL_GATE {done}/{len(candidates)} nets "
                  f"{time.monotonic() - started:.0f}s", flush=True)
        for shape in all_geometry[net.name]:
            if shape.layer is None:
                continue
            model = next(layer for layer in layers if layer.index == shape.layer)
            spacing = spacing_of[shape.layer]
            raw = shape.box
            for i in index.near(shape.layer, (raw[0] - spacing, raw[1] - spacing,
                                              raw[2] + spacing, raw[3] + spacing)):
                owner, other = ordered[i]
                # Both routed and static LEF pin shapes carry ownership.
                # Same-net static access is legal; the subsequent hard replay
                # retains the exact terminal-contained access exemption.
                if owner == net.name or other.net == net.name:
                    continue
                box = other.box
                # Exact wire/via geometry, not a substitute A* path.
                if (raw[0] < box[2] + spacing and box[0] < raw[2] + spacing
                        and raw[1] < box[3] + spacing and box[1] < raw[3] + spacing):
                    raise RouteError(
                        f"negotiated final emitted-geometry check failed on {net.name}: "
                        f"{raw} conflicts with {other.net or 'static'} {box}; "
                        f"layers={shape.layer}/{other.layer} spacing={spacing} unit={unit} "
                        f"model={model}")
        # Retain the original hard endpoint/access/via replay as an additional
        # check.  A successful path never substitutes for the shape checks.
        # Each replay searches a window around its segment (``window`` on
        # every side), with every shape that can reach into that window as a
        # blocker.  A region only removes vertices, so a window can make the
        # replay fail where the whole die would detour, never pass where the
        # whole die would fail: it is no weaker a gate.
        for a, b in zip(net.points, net.points[1:]):
            if a == b:
                continue
            box = (min(a.x, b.x) - window, min(a.y, b.y) - window,
                   max(a.x, b.x) + window, max(a.y, b.y) + window)
            grown = (box[0] - reach, box[1] - reach, box[2] + reach, box[3] + reach)
            local = [ordered[i][1] for i in index.near_any(grown)
                     if ordered[i][0] != net.name]
            try:
                route_two(a, b, layers, via_defs, unit, die,
                          local, access_by_net[net.name], net=net.name,
                          region=_Window(box))
            except ValueError as exc:
                raise RouteError(
                    f"negotiated final hard replay failed on {net.name}: {a} -> {b}: {exc}"
                ) from exc
    _connectivity(candidates, pin_points)
