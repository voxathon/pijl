"""GCell global routing and corridor-limited detailed routing (no PDK needed)."""
from __future__ import annotations

from importlib import import_module
from pathlib import Path
import sys

import numpy as np
import pytest

from pijl_silicon.route import Point, RouteBox, RoutingLayer, route
from pijl_silicon.route.globalroute import (Corridor, GCellGrid, build_grid,
                                            global_route, layer_free_tracks)
from pijl_silicon.route.grid import route_two

sys.path.insert(0, str(Path(__file__).parent))
from _synthetic_route import placed_def, write_pdk  # noqa: E402

defio = import_module("pijl_silicon.io.def")

H = RoutingLayer("m1", 0, "HORIZONTAL", 1, 0, 0.2, 0)
V = RoutingLayer("m2", 1, "VERTICAL", 1, 0, 0.2, 0)


def test_free_tracks_hand_count():
    # Tracks at y = 0, 1000, ..., 12000.  A 6 um long obstacle around y=5000
    # blocks exactly that one track for half of the 12 um GCell.
    tracks, free = layer_free_tracks(H, 1000, (0, 0, 12000, 12000), 12000,
                                     np.array([[2000, 4900, 8000, 5100]]))
    assert tracks.tolist() == list(range(0, 13000, 1000))
    assert free.shape == (13, 1)
    assert free[5, 0] == pytest.approx(0.5)
    assert np.all(np.delete(free[:, 0], 5) == 1.0)


def test_free_tracks_apply_spacing_and_width():
    layer = RoutingLayer("m1", 0, "HORIZONTAL", 1, 0, 0.2, 0.3)
    # Grown by spacing 300 + half width 100: (4500 - 400, 4700 + 400) holds
    # tracks 4000? no (4100 > 4000), 5000 yes.  Along X grown by spacing.
    tracks, free = layer_free_tracks(layer, 1000, (0, 0, 12000, 12000), 12000,
                                     np.array([[0, 4500, 5700, 4700]]))
    blocked = [int(t) for t, f in zip(tracks, free[:, 0]) if f < 1]
    assert blocked == [5000]
    assert free[5, 0] == pytest.approx(1 - 6000 / 12000)


def test_free_tracks_count_duplicate_and_overlapping_blockers_once():
    # One obstacle blocks track y=5000 over x in [2000, 6800): 40% of 12 um.
    box = [2000, 4900, 6800, 5100]
    _, once = layer_free_tracks(H, 1000, (0, 0, 12000, 12000), 12000, np.array([box]))
    _, twice = layer_free_tracks(H, 1000, (0, 0, 12000, 12000), 12000,
                                 np.array([box, box]))
    assert once[5, 0] == pytest.approx(0.6)
    assert twice[5, 0] == pytest.approx(0.6)
    # Overlap [2000, 6800) with [4000, 8000): union [2000, 8000) is 50%.
    _, overlap = layer_free_tracks(H, 1000, (0, 0, 12000, 12000), 12000,
                                   np.array([box, [4000, 4900, 8000, 5100]]))
    assert overlap[5, 0] == pytest.approx(0.5)
    # Disjoint pieces still add; a box inside another adds nothing.
    _, apart = layer_free_tracks(H, 1000, (0, 0, 12000, 12000), 12000,
                                 np.array([[0, 4900, 3000, 5100], [9000, 4900, 12000, 5100],
                                           [1000, 4900, 2000, 5100]]))
    assert apart[5, 0] == pytest.approx(0.5)
    # Two tracks, each 40% blocked by the same obstacle listed twice: the
    # boundary capacity is floor(0.6 + 0.6) = 1, not 0.
    tall = [2000, 4900, 6800, 6100]
    grid_once = build_grid((0, 0, 24000, 24000), (H, V), 1000,
                           {0: [RouteBox(*tall)]}, tracks_per_gcell=12)
    grid_twice = build_grid((0, 0, 24000, 24000), (H, V), 1000,
                            {0: [RouteBox(*tall), RouteBox(*tall)]}, tracks_per_gcell=12)
    assert grid_twice.cap_h.tolist() == grid_once.cap_h.tolist()


def test_free_tracks_union_matches_brute_force():
    rng = np.random.default_rng(7)
    boxes = []
    for _ in range(60):
        x0 = int(rng.integers(0, 22000)); y0 = int(rng.integers(0, 22000))
        boxes.append([x0, y0, x0 + int(rng.integers(100, 9000)), y0 + int(rng.integers(50, 2500))])
    boxes = np.array(boxes + boxes[:10])
    tracks, free = layer_free_tracks(H, 1000, (0, 0, 24000, 24000), 12000, boxes)
    for t_index, t in enumerate(tracks):
        for c, (c0, c1) in enumerate(((0, 12000), (12000, 24000))):
            covered = np.zeros(c1 - c0, dtype=bool)
            for bx0, by0, bx1, by1 in boxes:
                if by0 - 100 < t < by1 + 100:   # half width 100, spacing 0
                    covered[max(bx0, c0) - c0:max(min(bx1, c1), c0) - c0] = True
            assert free[t_index, c] == pytest.approx(1 - covered.mean()), (t, c)


def test_grid_capacities_hand_count():
    die = (0, 0, 24000, 24000)
    grid = build_grid(die, (H, V), 1000, {}, tracks_per_gcell=12)
    assert (grid.nx, grid.ny, grid.gx, grid.gy) == (2, 2, 12000, 12000)
    # Horizontal tracks y=0..24000: 12 in row 0, 13 in row 1 (the die edge).
    assert grid.cap_h.tolist() == [[12.0, 13.0]]
    assert grid.cap_v.tolist() == [[12.0], [13.0]]
    # A wall across the whole first column on m1 at y=3000 removes one
    # horizontal track from the row-0 boundary only.
    blocked = build_grid(die, (H, V), 1000, {0: [RouteBox(0, 2950, 24000, 3050)]},
                         tracks_per_gcell=12)
    assert blocked.cap_h.tolist() == [[11.0, 13.0]]
    assert blocked.cap_v.tolist() == grid.cap_v.tolist()


def _grid(nx, ny, cap):
    return GCellGrid(0, 0, nx * 10, ny * 10, 10, 10, nx, ny,
                     np.full((nx - 1, ny), float(cap)), np.full((nx, ny - 1), float(cap)))


def test_pattern_route_is_manhattan_and_deterministic():
    grid = _grid(8, 8, 5)
    nets = {"a": [(5, 5), (65, 45)], "b": [(5, 75), (75, 5), (35, 35)]}
    first = global_route(grid, nets)
    second = global_route(grid, nets)
    assert first.stats["overflow"] == 0
    assert first.h_edges["a"].size + first.v_edges["a"].size == 6 + 4
    for name in nets:
        assert first.h_edges[name].tolist() == second.h_edges[name].tolist()
        assert first.v_edges[name].tolist() == second.v_edges[name].tolist()
        assert first.cells[name] == second.cells[name]
    assert {(0, 0), (6, 4)} <= set(first.cells["a"])


def test_negotiation_removes_overflow_by_detouring():
    # Three parallel nets want the same row; each boundary takes one net.
    grid = _grid(6, 5, 1)
    nets = {f"n{i}": [(5, 25), (55, 25)] for i in range(3)}
    result = global_route(grid, nets)
    assert result.stats["overflow"] == 0
    assert result.stats["iterations"] >= 1
    assert np.all(result.usage_h <= grid.cap_h)
    rows = {name: {flat % grid.ny for flat in result.h_edges[name].tolist()}
            for name in nets}
    assert len({frozenset(r) for r in rows.values()}) == 3


def test_unavoidable_overflow_is_reported_not_hidden():
    grid = _grid(4, 1, 1)
    result = global_route(grid, {"a": [(5, 5), (35, 5)], "b": [(5, 5), (35, 5)]})
    assert result.stats["overflow"] == 3
    assert len(result.overflow_map()["h"]) == 3


def test_corridor_contains_widens_and_bbox():
    grid = _grid(10, 10, 4)
    corridor = Corridor(grid, frozenset({(2, 2), (3, 2)}))
    assert corridor.bbox == (20, 20, 40, 30)
    assert corridor.contains(25, 25) and corridor.contains(39, 29)
    assert not corridor.contains(45, 25)
    wide = corridor.widened(1)
    assert wide.bbox == (10, 10, 50, 40)
    assert wide.contains(45, 35)
    assert not corridor.covers_die()
    assert Corridor(grid, frozenset((x, y) for x in range(10) for y in range(10))).covers_die()


def _two_layer_grid():
    return GCellGrid(0, 0, 6000, 6000, 1000, 1000, 6, 6,
                     np.zeros((5, 6)), np.zeros((6, 5)))


def test_corridor_route_matches_unrestricted_when_path_fits():
    layers = (H, V)
    start, end = Point(0, 0, 3000), Point(0, 5000, 3000)
    obstacle = {0: [(2000, 2900, 3000, 3100)]}
    free = route_two(start, end, layers, {}, 1000, (0, 0, 6000, 6000), obstacle)
    grid = _two_layer_grid()
    corridor = Corridor(grid, frozenset((x, y) for x in range(6) for y in (2, 3, 4)))
    narrowed = route_two(start, end, layers, {}, 1000, (0, 0, 6000, 6000), obstacle,
                         region=corridor)
    assert narrowed == free
    assert all(corridor.contains(p.x, p.y) for p in narrowed)


def test_corridor_route_never_leaves_corridor_and_fails_closed():
    layer = H
    start, end = Point(0, 0, 0), Point(0, 3000, 0)
    die = (0, 0, 3000, 3000)
    # The only detour around this wall uses row y=1000..; the corridor is
    # just the first GCell row, so the restricted search must fail, never
    # step outside, and the unrestricted search still succeeds.
    wall = {0: [(1200, -100, 1800, 100)]}
    grid = GCellGrid(0, 0, 3000, 3000, 1000, 1000, 3, 3, np.zeros((2, 3)), np.zeros((3, 2)))
    row = Corridor(grid, frozenset({(0, 0), (1, 0), (2, 0)}))
    with pytest.raises(ValueError, match="no obstruction-free route"):
        route_two(start, end, (layer,), {}, 1000, die, wall, region=row)
    path = route_two(start, end, (layer,), {}, 1000, die, wall,
                     region=row.widened(1))
    assert path[0] == start and path[-1] == end
    assert all(row.widened(1).contains(p.x, p.y) for p in path)


def test_search_budget_and_window_limit_the_search():
    from pijl_silicon.route.globalroute import Window
    from pijl_silicon.route.grid import route_access
    start, end = Point(0, 0, 0), Point(0, 3000, 0)
    die = (0, 0, 3000, 3000)
    wall = {0: [(1200, -100, 1800, 100)]}
    with pytest.raises(ValueError, match="search budget"):
        route_access((start,), (end,), (H,), {}, 1000, die, wall, max_expansions=2)
    path, _, _ = route_access((start,), (end,), (H,), {}, 1000, die, wall)
    assert path[-1] == end
    # A window around the straight line excludes the only detour.
    narrow = Window(None, (0, -100, 3000, 100))
    with pytest.raises(ValueError):
        route_access((start,), (end,), (H,), {}, 1000, die, wall, region=narrow)
    assert narrow.contains(1500, 0) and not narrow.contains(1500, 1000)


@pytest.fixture(scope="module")
def synthetic_pdk(tmp_path_factory):
    return write_pdk(tmp_path_factory.mktemp("synthetic-pdk"))


def test_synthetic_design_routes_with_and_without_global_pass(synthetic_pdk):
    doc = defio.parse(placed_def(4, 4, seed=1, max_fanout=2, reach=2))
    plain = route(doc, synthetic_pdk)
    corridor = route(doc, synthetic_pdk, global_route=True)
    assert corridor.metrics["routed_nets"] == plain.metrics["routed_nets"] == len(doc.nets)
    assert corridor.metrics["routing_algorithm"].endswith("+gcell-global-v1")
    assert set(corridor.metrics["phase_seconds"]) == {"setup", "global", "detailed"}
    assert corridor.metrics["global_route"]["overflow"] == 0
    assert sum(corridor.metrics["corridor_searches"].values()) > 0
    # The default stays the legacy router, byte for byte.
    assert "global_route" not in plain.metrics
    assert route(doc, synthetic_pdk).json() == plain.json()


def test_global_route_env_switch(synthetic_pdk, monkeypatch):
    doc = defio.parse(placed_def(3, 3, seed=2, max_fanout=2, reach=2))
    monkeypatch.setenv("PIJL_GLOBAL_ROUTE", "1")
    assert "global_route" in route(doc, synthetic_pdk).metrics
    assert "global_route" not in route(doc, synthetic_pdk, global_route=False).metrics


def test_multi_pin_branch_off_tree_interior_no_longer_emits_diagonal(synthetic_pdk):
    # On the untouched router this design failed with "net n63 has a
    # diagonal route edge": a later branch left the tree away from the last
    # path point (or from an unused alternate root access).
    doc = defio.parse(placed_def(10, 10, seed=1, max_fanout=2, reach=2))
    result = route(doc, synthetic_pdk, global_route=True)
    assert result.metrics["routed_nets"] == len(doc.nets)
    for net in result.nets:
        for a, b in zip(net.points, net.points[1:]):
            assert a.layer != b.layer or a.x == b.x or a.y == b.y


def test_global_only_report_has_timings_and_overflow_map(synthetic_pdk, tmp_path):
    from pijl_silicon.route import global_route_report
    doc = defio.parse(placed_def(6, 6, seed=3, max_fanout=2, reach=2))
    out = tmp_path / "global.json"
    report = global_route_report(doc, synthetic_pdk, json_output=out)
    assert out.is_file()
    assert report["stats"]["nets"] == len(doc.nets)
    assert set(report["stats"]["seconds"]) == {"pattern", "negotiate", "total"}
    assert "setup_seconds" in report["stats"]
    assert set(report["overflow_map"]) == {"h", "v"}


def test_track_assignment_gives_overlapping_runs_distinct_tracks():
    from pijl_silicon.route.tracks import assign_tracks
    die = (0, 0, 24000, 24000)
    grid = build_grid(die, (H, V), 1000, {}, tracks_per_gcell=12)
    result = global_route(grid, {"a": [(500, 500), (23500, 500)],
                                 "b": [(500, 600), (23500, 600)]})
    guides, stats = assign_tracks(result, (H, V))
    assert stats["runs"] == stats["assigned"] == 2
    (ka, spans_a), = guides["a"].spans.items()
    (kb, spans_b), = guides["b"].spans.items()
    assert ka[0] == kb[0] == H.index and ka != kb
    # On its own track the guide is free; one track over costs extra.
    a = (0, 1000, ka[1])
    b = (0, 9000, ka[1])
    assert guides["a"].edge_cost(0, True, a, b) == 0
    assert guides["a"].edge_cost(0, True, (0, 1000, ka[1] + 1000), (0, 9000, ka[1] + 1000)) > 0


def test_rip_candidates_pick_most_crowding_nets_under_limit():
    from pijl_silicon.route import _rip_candidates
    box = RouteBox(10, 10, 20, 20, "x")
    committed = {"busy": (None, [(0, box)] * 3, 0, 0),
                 "light": (None, [(0, box)], 0, 0),
                 "far": (None, [(0, RouteBox(500, 500, 510, 510, "far"))], 0, 0),
                 "tired": (None, [(0, box)] * 9, 0, 0)}
    assert _rip_candidates((0, 0, 100, 100), committed, {"tired": 3}, "self") == ["busy", "light"]


def test_local_rip_up_rescues_a_net_the_plain_corridor_router_cannot_reach(synthetic_pdk, monkeypatch):
    from pijl_silicon import route as route_pkg
    # This case needs rip-up under the legacy net order (small-nets-first
    # routes it directly, and so do pin guards), so pin that order and turn
    # the guards off.
    monkeypatch.setenv("PIJL_CORRIDOR_ORDER", "legacy")
    monkeypatch.setenv("PIJL_PIN_GUARDS", "0")
    doc = defio.parse(placed_def(14, 14, seed=1, max_fanout=2, reach=2))
    result = route_pkg._route_hard(doc, synthetic_pdk, global_route=True)
    assert result.metrics["routed_nets"] == len(doc.nets)
    assert result.metrics["rip_up"]["events"] >= 1
    monkeypatch.setattr(route_pkg, "_rip_candidates", lambda *a, **k: [])
    monkeypatch.setattr(route_pkg, "_NEGOTIATE", False)
    with pytest.raises(route_pkg.RouteError, match="cannot reach"):
        route_pkg._route_hard(doc, synthetic_pdk, global_route=True)


def test_negotiated_repair_rescues_the_net_without_heuristic_rip_up(synthetic_pdk, monkeypatch):
    from pijl_silicon import route as route_pkg
    # Same case as above with the heuristic victims switched off: the priced
    # search finds the route and rips exactly the nets it crosses.
    monkeypatch.setenv("PIJL_CORRIDOR_ORDER", "legacy")
    monkeypatch.setenv("PIJL_PIN_GUARDS", "0")
    monkeypatch.setattr(route_pkg, "_rip_candidates", lambda *a, **k: [])
    doc = defio.parse(placed_def(14, 14, seed=1, max_fanout=2, reach=2))
    result = route_pkg._route_hard(doc, synthetic_pdk, global_route=True)
    assert result.metrics["routed_nets"] == len(doc.nets)
    repair = result.metrics["negotiated_repair"]
    assert repair["repaired"] >= 1 and repair["victims"] >= 1
    # The raster pre-check stays exact with priced blockers.
    monkeypatch.setenv("PIJL_NO_RASTER", "1")
    exact = route_pkg._route_hard(doc, synthetic_pdk, global_route=True)
    assert [(n.name, n.points, n.vias) for n in exact.nets] == \
        [(n.name, n.points, n.vias) for n in result.nets]



def test_loose_grid_obstacle_index_matches_brute_force():
    """Large blocker sets use the loose grid; output must equal a full scan."""
    from pijl_silicon.route.grid import _ObstacleIndex, box
    rng = np.random.default_rng(5)
    obstacles = []
    for i in range(6000):
        x, y = (int(v) for v in rng.integers(-50000, 50000, 2))
        roll = rng.random()
        w = (int(rng.integers(1, 300)) if roll < .8 else int(rng.integers(300, 20000))
             if roll < .97 else int(rng.integers(20000, 200000)))
        h = int(rng.integers(1, 300)) if rng.random() < .9 else int(rng.integers(300, 30000))
        obstacles.append((x, y, x + w, y + h, i))
    index = _ObstacleIndex(obstacles)
    for _ in range(150):
        lo, ylo = (int(v) for v in rng.integers(-60000, 60000, 2))
        hi = lo + int(rng.choice([10, 500, 5000, 80000]))
        yhi = ylo + int(rng.choice([10, 500, 5000, 80000]))
        expected = [item for _, item in index._items
                    if box(item)[0] < hi and box(item)[2] > lo
                    and box(item)[1] < yhi and box(item)[3] > ylo]
        assert index.candidates_2d(lo, hi, ylo, yhi) == expected


def test_raster_edge_marks_match_brute_force():
    from pijl_silicon.route.grid import _mark
    rng = np.random.default_rng(11)
    along = np.sort(rng.choice(np.arange(0, 5000, 7), 60, replace=False)).astype(float)
    across = np.sort(rng.choice(np.arange(0, 5000, 11), 40, replace=False)).astype(float)
    a0 = rng.uniform(-200, 5000, 80); a1 = a0 + rng.uniform(1, 900, 80)
    c0 = rng.uniform(-200, 5000, 80); c1 = c0 + rng.uniform(1, 900, 80)
    got = _mark(along, across, a0, a1, c0, c1)
    for t, y in enumerate(across):
        for i in range(len(along) - 1):
            hit = np.any((along[i] < a1) & (along[i + 1] > a0) & (c0 < y) & (y < c1))
            assert got[t, i] == hit, (t, i)


def test_small_nets_first_routes_the_rip_up_case_directly(synthetic_pdk, monkeypatch):
    from pijl_silicon import route as route_pkg
    monkeypatch.delenv("PIJL_CORRIDOR_ORDER", raising=False)
    doc = defio.parse(placed_def(14, 14, seed=1, max_fanout=2, reach=2))
    result = route_pkg._route_hard(doc, synthetic_pdk, global_route=True)
    assert result.metrics["routed_nets"] == len(doc.nets)


def test_pin_guards_reserve_a_via_per_pin(synthetic_pdk, monkeypatch):
    from pijl_silicon import route as route_pkg
    monkeypatch.delenv("PIJL_PIN_GUARDS", raising=False)  # on by default
    doc = defio.parse(placed_def(8, 8, seed=1, max_fanout=2, reach=2))
    result = route_pkg.route(doc, synthetic_pdk, global_route=True)
    assert result.metrics["routed_nets"] == len(doc.nets)
    assert result.metrics["global_route"]["pin_guards"] > 0
    # each routed net hands its own guards back
    assert result.metrics["pin_guard_use"]["spent"] > 0
    monkeypatch.setenv("PIJL_PIN_GUARDS", "0")
    doc = defio.parse(placed_def(8, 8, seed=1, max_fanout=2, reach=2))
    off = route_pkg.route(doc, synthetic_pdk, global_route=True)
    assert off.metrics["routed_nets"] == len(doc.nets)
    assert "pin_guards" not in off.metrics["global_route"]


def test_sealed_probe_tells_a_closed_pocket_from_an_open_one():
    from pijl_silicon.route import _sealed
    die = (0, 0, 10000, 1000)
    inside, far = Point(0, 2000, 0), Point(0, 8000, 0)
    walls = {0: [(1500, -100, 1600, 1100), (3400, -100, 3500, 1100)]}
    # the pocket between the two walls fills before the budget runs out
    assert _sealed([inside], [far], (H,), {}, 1000, die, walls, (), "n", None)
    assert _sealed([far], [inside], (H,), {}, 1000, die, walls, (), "n", None)
    assert not _sealed([inside], [far], (H,), {}, 1000, die, {0: []}, (), "n", None)
    # running out of budget proves nothing
    from pijl_silicon import route as route_pkg
    wide = (0, 0, 10_000_000, 1000)
    assert not _sealed([Point(0, 0, 0)], [Point(0, 9_000_000, 0)], (H,), {}, 1000, wide,
                       {0: []}, (), "n", None)
    assert route_pkg._SEAL_PROBE < 9_000


def test_rip_candidates_put_nets_over_the_failing_pins_first():
    from pijl_silicon.route import _rip_candidates
    busy = RouteBox(60, 60, 90, 90, "busy")
    over_pin = RouteBox(10, 10, 12, 12, "over_pin")
    committed = {"busy": (None, [(0, busy)] * 5, 0, 0),
                 "over_pin": (None, [(0, over_pin)], 0, 0)}
    area = (0, 0, 100, 100)
    assert _rip_candidates(area, committed, {}, "self")[0] == "busy"
    assert _rip_candidates(area, committed, {}, "self", [(8, 8, 14, 14)])[0] == "over_pin"


def test_blocker_buckets_drop_matches_a_rebuild():
    import random
    from pijl_silicon.route import _BlockerBuckets
    from pijl_silicon.route.globalroute import GCellGrid
    rng = random.Random(3)
    import numpy as np
    grid = GCellGrid(0, 0, 10000, 10000, 1000, 1000, 10, 10, np.zeros((9, 10)), np.zeros((10, 9)))
    shapes = {0: [], 1: []}
    for k in range(400):
        x, y = rng.randrange(0, 9000), rng.randrange(0, 9000)
        shapes[k % 2].append(RouteBox(x, y, x + rng.randrange(1, 2500), y + rng.randrange(1, 300), f"n{k % 7}"))
    live = {layer: list(v[:300 // 2]) for layer, v in shapes.items()}
    kept = _BlockerBuckets(grid)
    kept.sync(live)
    removed = {layer: [o for o in v if o.net == "n3"] for layer, v in live.items()}
    for layer in live:
        live[layer] = [o for o in live[layer] if o.net != "n3"]
    kept.drop(removed, live)
    for layer, v in shapes.items():
        live[layer].extend(v[300 // 2:])
    kept.sync(live)
    fresh = _BlockerBuckets(grid)
    fresh.sync(live)
    for _ in range(200):
        x, y = rng.randrange(-500, 9500), rng.randrange(-500, 9500)
        box = (x, y, x + rng.randrange(1, 3000), y + rng.randrange(1, 3000))
        assert kept.query(box) == fresh.query(box)


def test_blocker_buckets_over_a_shared_base_match_a_rebuild():
    """Negotiation reads one shared index of the setup's fixed geometry on
    every net; a per-net view over it answers exactly as a fresh index."""
    import random
    from pijl_silicon.route import _BlockerBuckets
    from pijl_silicon.route.globalroute import GCellGrid
    import numpy as np
    rng = random.Random(5)
    grid = GCellGrid(0, 0, 10000, 10000, 1000, 1000, 10, 10, np.zeros((9, 10)), np.zeros((10, 9)))
    shapes = {0: [], 1: []}
    for k in range(400):
        x, y = rng.randrange(0, 9000), rng.randrange(0, 9000)
        shapes[k % 2].append(RouteBox(x, y, x + rng.randrange(1, 2500), y + rng.randrange(1, 300), f"n{k % 7}"))
    setup = {layer: list(v[:200 // 2]) for layer, v in shapes.items()}
    base = _BlockerBuckets(grid)
    base.sync(setup)
    snapshot = {key: list(entries) for key, entries in base.cells.items()}
    for dropped_net in ("n3", "n5"):
        live = {layer: list(v) for layer, v in setup.items()}
        view = _BlockerBuckets(grid, base=base)
        for layer, v in shapes.items():
            live[layer].extend(v[200 // 2:300 // 2])
        view.sync(live)
        removed = {layer: [o for o in v if o.net == dropped_net] for layer, v in live.items()}
        for layer in live:
            live[layer] = [o for o in live[layer] if o.net != dropped_net]
        view.drop(removed, live)
        for layer, v in shapes.items():
            live[layer].extend(v[300 // 2:])
        view.sync(live)
        view.retired.add(id(live[0][0]))
        fresh = _BlockerBuckets(grid)
        fresh.sync(live)
        fresh.retired.add(id(live[0][0]))
        for _ in range(200):
            x, y = rng.randrange(-500, 9500), rng.randrange(-500, 9500)
            box = (x, y, x + rng.randrange(1, 3000), y + rng.randrange(1, 3000))
            assert view.query(box) == fresh.query(box)
        # The shared base is read, never written.
        assert base.cells == snapshot
def test_route_access_retries_a_failed_search_from_the_targets(monkeypatch):
    """A route the A* finds only from one end is not reported missing: the
    failed search is rerun from the targets and returned in caller order."""
    from pijl_silicon.route import grid
    calls = []

    def one_way(starts, targets, *args, **kwargs):
        calls.append((tuple(starts), tuple(targets), kwargs.get("max_expansions")))
        if tuple(starts) == ((0, 0, 0),):
            raise ValueError("no obstruction-free route from a to b")
        path = grid.PickedPath([Point(0, 900, 0), Point(1, 900, 0), Point(1, 0, 0), Point(0, 0, 0)],
                               {(0, 900, 0): "via"})
        return path, Point(0, 900, 0), Point(0, 0, 0)

    monkeypatch.setattr(grid, "_route_access_search", one_way)
    path, source, target = grid.route_access([(0, 0, 0)], [(0, 900, 0)], [], {}, 2000,
                                             (0, 0, 1000, 1000), {})
    assert list(path) == [Point(0, 0, 0), Point(1, 0, 0), Point(1, 900, 0), Point(0, 900, 0)]
    assert path.via_picks == {(0, 900, 0): "via"}
    assert (source, target) == (Point(0, 0, 0), Point(0, 900, 0))
    assert [c[:2] for c in calls] == [(((0, 0, 0),), ((0, 900, 0),)), (((0, 900, 0),), ((0, 0, 0),))]
    # A budgeted search that ran out of states retries with the same budget.
    calls.clear()
    path, source, target = grid.route_access([(0, 0, 0)], [(0, 900, 0)], [], {}, 2000,
                                             (0, 0, 1000, 1000), {}, max_expansions=10)
    assert list(path)[0] == Point(0, 0, 0) and list(path)[-1] == Point(0, 900, 0)
    assert [c[2] for c in calls] == [10, 10]

    # A search that ran out of budget is a deliberate give-up: no retry.
    def out_of_budget(starts, targets, *args, **kwargs):
        calls.append((tuple(starts), tuple(targets), kwargs.get("max_expansions")))
        raise ValueError("search budget of 10 expansions exhausted")

    monkeypatch.setattr(grid, "_route_access_search", out_of_budget)
    calls.clear()
    import pytest
    with pytest.raises(ValueError, match="budget"):
        grid.route_access([(0, 0, 0)], [(0, 900, 0)], [], {}, 2000, (0, 0, 1000, 1000), {},
                          max_expansions=10)
    assert len(calls) == 1


def test_route_access_without_target_jumps_finds_an_equally_short_path():
    from pijl_silicon.route.grid import route_access
    start, end = Point(0, 0, 0), Point(0, 3000, 0)
    die = (0, 0, 3000, 3000)
    wall = {0: [(1200, -100, 1800, 100)]}

    def length(path):
        return sum(abs(b.x - a.x) + abs(b.y - a.y) for a, b in zip(path, path[1:]))
    jumps, _, _ = route_access((start,), (end,), (H,), {}, 1000, die, wall)
    walk, _, _ = route_access((start,), (end,), (H,), {}, 1000, die, wall, target_jumps=False)
    assert walk[0] == start and walk[-1] == end
    assert length(walk) == length(jumps)


def test_mark_points_matches_brute_force():
    import random
    import numpy as np
    from pijl_silicon.route.grid import _mark_points
    rng = random.Random(5)
    xs = np.array(sorted(rng.sample(range(0, 2000, 7), 40)), dtype=float)
    ys = np.array(sorted(rng.sample(range(0, 2000, 11), 30)), dtype=float)
    rects = []
    for _ in range(25):
        x, y = rng.randrange(-100, 2000), rng.randrange(-100, 2000)
        rects.append((x, x + rng.randrange(0, 300), y, y + rng.randrange(0, 300)))
    a = np.array(rects, dtype=float)
    got = _mark_points(xs, ys, a[:, 0], a[:, 1], a[:, 2], a[:, 3])
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            want = any(x0 < x < x1 and y0 < y < y1 for x0, x1, y0, y1 in rects)
            assert got[j, i] == want


def test_via_raster_keeps_the_exact_geometry(synthetic_pdk, monkeypatch):
    from pijl_silicon import route as route_pkg
    doc = defio.parse(placed_def(8, 8, seed=2, max_fanout=3, reach=2))
    monkeypatch.setenv("PIJL_NO_VIA_RASTER", "1")
    exact = route_pkg.route(doc, synthetic_pdk, global_route=True)
    monkeypatch.delenv("PIJL_NO_VIA_RASTER")
    fast = route_pkg.route(doc, synthetic_pdk, global_route=True)
    assert [(n.name, n.points, n.vias) for n in fast.nets] == \
        [(n.name, n.points, n.vias) for n in exact.nets]


def _foreign_centreline_touches(result):
    """Pairs of same-layer path segments of different nets that touch: each
    one is a short in the emitted DEF."""
    import numpy as np
    segments = {}
    for k, net in enumerate(result.nets):
        for a, b in zip(net.points, net.points[1:]):
            if a.layer == b.layer and a != b:
                segments.setdefault(a.layer, []).append(
                    (min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y), k))
    count = 0
    for items in segments.values():
        s = np.asarray(items, dtype=np.int64)
        touch = ((np.maximum(s[:, None, 0], s[None, :, 0]) <= np.minimum(s[:, None, 2], s[None, :, 2]))
                 & (np.maximum(s[:, None, 1], s[None, :, 1]) <= np.minimum(s[:, None, 3], s[None, :, 3]))
                 & (s[:, None, 4] != s[None, :, 4]))
        count += int(touch.sum()) // 2
    return count


def test_corridor_tree_joins_never_add_unchecked_wires(synthetic_pdk):
    from pijl_silicon import route as route_pkg
    # Joining a branch at an axis-aligned tree point used to concatenate a
    # straight wire on the joint's layer that no search had checked; on this
    # case three of them crossed other nets.
    doc = defio.parse(placed_def(10, 10, seed=1, max_fanout=3, reach=2))
    result = route_pkg.route(doc, synthetic_pdk, global_route=True)
    assert result.metrics["routed_nets"] == len(doc.nets)
    assert _foreign_centreline_touches(result) == 0


def test_a_route_stopped_midway_resumes_from_its_checkpoint_to_the_same_result(
        synthetic_pdk, monkeypatch, tmp_path):
    from pijl_silicon import route as route_pkg
    # The rip-up case above, so the checkpoint carries repair state too.
    monkeypatch.setenv("PIJL_CORRIDOR_ORDER", "legacy")
    monkeypatch.setenv("PIJL_PIN_GUARDS", "0")
    doc = defio.parse(placed_def(14, 14, seed=1, max_fanout=2, reach=2))
    whole = route_pkg._route_hard(doc, synthetic_pdk, global_route=True)
    assert whole.metrics["rip_up"]["events"] >= 1

    checkpoint = tmp_path / "route.pkl"
    monkeypatch.setenv("PIJL_ROUTE_CHECKPOINT", str(checkpoint))
    monkeypatch.setenv("PIJL_ROUTE_CHECKPOINT_SECONDS", "0")
    real = route_pkg._replace_net
    calls = []

    class Stop(Exception):
        pass

    def stop_after_some_nets(*args, **kwargs):
        calls.append(1)
        if len(calls) > len(doc.nets) // 2:
            raise Stop()
        return real(*args, **kwargs)

    monkeypatch.setattr(route_pkg, "_replace_net", stop_after_some_nets)
    with pytest.raises(Stop):
        route_pkg._route_hard(doc, synthetic_pdk, global_route=True)
    assert checkpoint.exists()
    monkeypatch.setattr(route_pkg, "_replace_net", real)
    resumed = route_pkg._route_hard(doc, synthetic_pdk, global_route=True)
    assert [(n.name, n.points, n.vias) for n in resumed.nets] == \
        [(n.name, n.points, n.vias) for n in whole.nets]
    assert resumed.metrics["rip_up"] == whole.metrics["rip_up"]

    # A checkpoint of another net set is refused, not silently mixed in.
    other = defio.parse(placed_def(4, 4, seed=1, max_fanout=2, reach=2))
    with pytest.raises(route_pkg.RouteError, match="another design"):
        route_pkg._route_hard(other, synthetic_pdk, global_route=True)
