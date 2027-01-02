"""Track assignment between global and detailed routing (design note step 3).

Every straight run of a net's global route (a stretch of one GCell row on
horizontal layers, or one column on vertical layers) is given one real
preferred-direction track before any geometry exists.  Runs in the same
row/column are packed left-edge first so that two nets never share a track
over overlapping GCells, and a track is used only where its free fraction
(after cell OBS, pins and rails) is at least ``min_free`` in every GCell of
the run.  Runs that find no track stay unassigned.

The result is a soft guide for the detailed A*: a preferred-direction edge
off the net's assigned tracks costs a little more, so nets spread over
distinct tracks instead of the first net taking whatever is shortest.  The
guide only adds cost; legality is decided by the unchanged predicates.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np


@dataclass(eq=False)
class TrackGuide:
    """Assigned track intervals for one net, keyed by (layer, coordinate)."""
    penalty: float = 0.5
    spans: dict = field(default_factory=lambda: defaultdict(list))

    def add(self, layer: int, coordinate: int, lo: int, hi: int) -> None:
        self.spans[(layer, coordinate)].append((lo, hi))

    def edge_cost(self, layer: int, horizontal: bool, a, b) -> int:
        """Extra cost of a same-layer edge ``a -> b`` (points as tuples)."""
        if horizontal:
            if a[2] != b[2]:
                return 0
            coordinate, lo, hi = a[2], min(a[1], b[1]), max(a[1], b[1])
        else:
            if a[1] != b[1]:
                return 0
            coordinate, lo, hi = a[1], min(a[2], b[2]), max(a[2], b[2])
        for start, end in self.spans.get((layer, coordinate), ()):
            if start <= lo and hi <= end:
                return 0
        return int(self.penalty * (hi - lo))

    def __len__(self) -> int:
        return sum(len(v) for v in self.spans.values())


def _runs(flat_edges, stride, horizontal):
    """Group flat boundary indices into maximal straight runs.

    Returns ``(line, first_cell, last_cell)`` triples: ``line`` is the row
    (horizontal) or column (vertical) and the run spans GCells
    ``first_cell..last_cell`` along it.
    """
    by_line = defaultdict(list)
    for flat in flat_edges:
        # H flat = column * ny + row; V flat = column * (ny - 1) + row.
        column, row = divmod(int(flat), stride)
        line, along = (row, column) if horizontal else (column, row)
        by_line[line].append(along)
    runs = []
    for line, values in by_line.items():
        values.sort()
        start = prev = values[0]
        for value in values[1:]:
            if value != prev + 1:
                runs.append((line, start, prev + 1))
                start = value
            prev = value
        runs.append((line, start, prev + 1))
    return runs


def assign_tracks(global_route, layers, *, min_free: float = 0.5,
                  penalty: float = 0.5) -> tuple[dict[str, TrackGuide], dict]:
    """Left-edge track assignment of every global-route run."""
    grid = global_route.grid
    guides = {name: TrackGuide(penalty) for name in global_route.cells}
    stats = {"runs": 0, "assigned": 0}
    for horizontal in (True, False):
        layer_ids = [l.index for l in layers
                     if (l.direction == "HORIZONTAL") == horizontal
                     and l.index in grid.layer_free]
        if not layer_ids:
            continue
        edges = global_route.h_edges if horizontal else global_route.v_edges
        # H flat index = i * ny + j (column i, row j); V = i * (ny - 1) + j.
        stride = grid.ny if horizontal else grid.ny - 1
        lines = defaultdict(list)
        for name in sorted(edges):
            for line, first, last in _runs(edges[name].tolist(), stride, horizontal):
                lines[line].append((first, last, name))
        for line, runs in lines.items():
            # For a horizontal run the line is the GCell row j and the run
            # covers columns first..last; vertical runs swap the roles.
            candidates = []
            for layer in layer_ids:
                tracks, free = grid.layer_free[layer]
                g_cross = grid.gy if horizontal else grid.gx
                cross0 = grid.y0 if horizontal else grid.x0
                lo = cross0 + line * g_cross
                hi = lo + g_cross
                for t in np.flatnonzero((tracks >= lo) & (tracks < hi)).tolist():
                    candidates.append((layer, t))
            busy = {key: -1 for key in candidates}
            for first, last, name in sorted(runs, key=lambda r: (r[0], -(r[1] - r[0]), r[2])):
                stats["runs"] += 1
                for key in candidates:
                    if busy[key] >= first:
                        continue
                    layer, t = key
                    tracks, free = grid.layer_free[layer]
                    if free[t, first:last + 1].min(initial=1.0) < min_free:
                        continue
                    busy[key] = last
                    g_along = grid.gx if horizontal else grid.gy
                    along0 = grid.x0 if horizontal else grid.y0
                    along1 = grid.x1 if horizontal else grid.y1
                    start = along0 + first * g_along
                    end = min(along1, along0 + (last + 1) * g_along)
                    guides[name].add(layer, int(tracks[t]), start, end)
                    stats["assigned"] += 1
                    break
    return guides, stats
