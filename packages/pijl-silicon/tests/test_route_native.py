"""The native (C++) A* must return exactly what the Python loop returns.

No PDK is needed: these compare the two loops on random searches and on
synthetic designs.  They skip when the native search can't be built here
(no C++ compiler); CI sets PIJL_NATIVE=1 so a failed build fails instead.
"""
from __future__ import annotations

from importlib import import_module
from pathlib import Path
import random
import sys

import numpy as np
import pytest

from pijl_silicon.route import Point, RouteBox, RoutingLayer, ViaGeometry, ViaModels, route
from pijl_silicon.route import _native, grid
from pijl_silicon.route.globalroute import Corridor, GCellGrid, Window

sys.path.insert(0, str(Path(__file__).parent))
from _synthetic_route import placed_def, write_pdk  # noqa: E402

defio = import_module("pijl_silicon.io.def")


@pytest.fixture(autouse=True)
def _native_built(monkeypatch):
    monkeypatch.delenv("PIJL_NATIVE", raising=False)
    if not _native.available():
        pytest.skip(f"native search not built: {_native._ERROR}")


LAYERS = (RoutingLayer("m1", 0, "HORIZONTAL", 1.0, 0.0, 0.2, 0.2),
          RoutingLayer("m2", 1, "VERTICAL", 1.0, 0.0, 0.2, 0.2),
          RoutingLayer("m3", 2, "HORIZONTAL", 1.0, 0.5, 0.25, 0.25))


def _vias():
    wide = ViaGeometry("V1", "m1", "m2", "v1", (
        ("m1", (-0.15, -0.1, 0.15, 0.1)), ("v1", (-0.05, -0.05, 0.05, 0.05)),
        ("m2", (-0.1, -0.15, 0.1, 0.15))))
    tall = ViaGeometry("V1T", "m1", "m2", "v1", (
        ("m1", (-0.1, -0.2, 0.1, 0.2)), ("v1", (-0.05, -0.05, 0.05, 0.05)),
        ("m2", (-0.1, -0.2, 0.1, 0.2))))
    upper = ViaGeometry("V2", "m2", "m3", "v2", (
        ("m2", (-0.1, -0.15, 0.1, 0.15)), ("v2", (-0.05, -0.05, 0.05, 0.05)),
        ("m3", (-0.15, -0.15, 0.15, 0.15))))
    models = ViaModels()
    models[(0, 1)] = wide
    models[(1, 2)] = upper
    models.variants[(0, 1)] = (wide, tall)
    models.variants[(1, 2)] = (upper,)
    return models


def _outcome(*args, **kwargs):
    """The search's answer plus, for every A* run inside it, the number of
    settled vertices and the popped target's cost: a cost that differs
    anywhere shows even when the path happens to come out the same."""
    stats = grid.SEARCH_STATS = []
    try:
        path, start, goal = grid.route_access(*args, **kwargs)
    except ValueError as error:
        return ("error", str(error), stats)
    finally:
        grid.SEARCH_STATS = None
    return ("path", [(p.layer, p.x, p.y) for p in path],
            sorted((key, model.name) for key, model in path.via_picks.items()),
            (start.layer, start.x, start.y), (goal.layer, goal.x, goal.y), stats)


def _random_case(rng):
    die = (0, 0, 9000, 9000)
    nets = ("a", "b", None)

    def point():
        layer = rng.randrange(3)
        x = rng.randrange(10) * 1000
        y = rng.randrange(10) * 1000 if layer != 2 else rng.randrange(9) * 1000 + 500
        return Point(layer, x, y)

    starts = [point() for _ in range(rng.randint(1, 3))]
    targets = [point() for _ in range(rng.randint(1, 3))]
    blockers = {}
    soft_costs = {} if rng.random() < 0.5 else None
    for layer in range(3):
        shapes = []
        for _ in range(rng.randint(0, 25)):
            x, y = rng.randrange(-500, 9500), rng.randrange(-500, 9500)
            w, h = rng.choice((150, 300, 900, 2500)), rng.choice((150, 300, 900, 2500))
            soft = rng.random() < 0.3
            box = RouteBox(x, y, x + w, y + h, rng.choice(nets), layer, soft=soft)
            shapes.append(box)
            if soft and soft_costs is not None and rng.random() < 0.8:
                soft_costs[(layer, box.box)] = rng.choice((1, 50, 2.5, 1000))
        if rng.random() < 0.3:
            shapes.append((rng.randrange(9000), rng.randrange(9000),
                           rng.randrange(9000, 9600), rng.randrange(9000, 9600)))
        blockers[layer] = shapes
    access = []
    for p in (*starts, *targets):
        r = rng.choice((150, 400, 1200))
        access.append((p.layer, (p.x - r, p.y - r, p.x + r, p.y + r)))
    region = None
    choice = rng.random()
    if choice < 0.5:
        cells = rng.randint(3, 10)
        gcell = GCellGrid(0, 0, 9000, 9000, 1000, 1000, 9, 9,
                          np.zeros((8, 9)), np.zeros((9, 8)))
        region = Corridor(gcell, frozenset((rng.randrange(9), rng.randrange(9))
                                           for _ in range(cells * 6)))
        if rng.random() < 0.4:
            region = Window(region, (rng.randrange(0, 4000), rng.randrange(0, 4000),
                                     rng.randrange(5000, 9000), rng.randrange(5000, 9000)))
    elif choice < 0.7:
        region = Window(None, (rng.randrange(0, 4000), rng.randrange(0, 4000),
                               rng.randrange(5000, 9000), rng.randrange(5000, 9000)))
    kwargs = dict(net=rng.choice(nets), soft_costs=soft_costs, region=region,
                  edge_runs=rng.choice((True, "ban", "price")),
                  max_expansions=rng.choice((None, None, 50, 400, 3000)),
                  anchors=rng.choice((None, (), starts[:1])),
                  target_jumps=rng.random() < 0.7)
    return (starts, targets, LAYERS, _vias(), 1000, die, blockers, access), kwargs


@pytest.mark.parametrize("wrong_way", (0.0, 2.0))
def test_random_searches_match_the_python_loop(monkeypatch, wrong_way):
    monkeypatch.setattr(grid, "WRONG_WAY_COST", wrong_way)
    used = []
    real_search = _native.search

    def counting(**kwargs):
        found = real_search(**kwargs)
        used.append(found is not None)
        return found
    monkeypatch.setattr(_native, "search", counting)
    rng = random.Random(1234 + int(wrong_way))
    kinds = {"path": 0, "error": 0}
    for _ in range(300):
        args, kwargs = _random_case(rng)
        monkeypatch.setenv("PIJL_NATIVE", "0")
        python = _outcome(*args, **kwargs)
        monkeypatch.setenv("PIJL_NATIVE", "1")
        native = _outcome(*args, **kwargs)
        assert native == python, (args, kwargs)
        kinds[python[0]] += 1
    assert any(used)
    assert kinds["path"] > 50 and kinds["error"] > 20


def test_unsupported_calls_fall_back_to_python(monkeypatch):
    """A track guide (or negotiation) keeps the Python loop."""
    calls = []
    monkeypatch.setattr(_native, "search", lambda **kwargs: calls.append(1))
    start, end = Point(0, 0, 0), Point(0, 3000, 0)

    class Guide:
        def edge_cost(self, *args):
            return 0
    path = grid.route_two(start, end, LAYERS[:1], {}, 1000, (0, 0, 3000, 3000), {})
    assert path[-1] == end and calls
    calls.clear()
    path, _, _ = grid.route_access((start,), (end,), LAYERS[:1], {}, 1000,
                                   (0, 0, 3000, 3000), {}, guide=Guide())
    assert path[-1] == end and not calls


@pytest.fixture(scope="module")
def synthetic_pdk(tmp_path_factory):
    return write_pdk(tmp_path_factory.mktemp("synthetic-pdk-native"))


def _without_timings(result):
    data = result.as_dict()
    metrics = data.pop("metrics")
    metrics.pop("phase_seconds", None)
    if "global_route" in metrics:
        metrics["global_route"].pop("seconds", None)
    return data, metrics, defio.dumps(result.document)


@pytest.mark.parametrize("seed,global_route", ((1, False), (2, True), (3, True)))
def test_synthetic_designs_route_identically(synthetic_pdk, monkeypatch, seed, global_route):
    doc = defio.parse(placed_def(4, 4, seed=seed, max_fanout=3, reach=2))
    monkeypatch.setenv("PIJL_NATIVE", "0")
    python = _without_timings(route(doc, synthetic_pdk, global_route=global_route))
    monkeypatch.setenv("PIJL_NATIVE", "1")
    native = _without_timings(route(doc, synthetic_pdk, global_route=global_route))
    assert native == python


def test_negotiated_searches_run_natively_and_converge(synthetic_pdk, monkeypatch):
    """PIJL_NATIVE_NEGOTIATE sends negotiated searches to C++; the result
    still passes the exact final gate."""
    from pijl_silicon import route as route_pkg
    doc = defio.parse(placed_def(6, 6, seed=2, max_fanout=3, reach=2))
    monkeypatch.setenv("PIJL_NATIVE", "1")
    monkeypatch.setattr(grid, "NATIVE_NEGOTIATE", True)
    real = _native.search
    priced = []

    def counting(**kwargs):
        found = real(**kwargs)
        if hasattr(kwargs.get("soft_costs"), "native_obstacle_cost"):
            priced.append(found is not None)
        return found

    monkeypatch.setattr(_native, "search", counting)
    result = route(doc, synthetic_pdk, negotiated=True, negotiated_force=True,
                   negotiated_iterations=8, global_route=True)
    assert priced and all(priced)
    assert result.metrics["unrouted_nets"] == 0
    assert result.metrics["routing_algorithm"] == "pathfinder-negotiated-v1"
    assert result.metrics["negotiation_history"][-1]["conflict_pairs"] == 0


def test_native_obstacle_cost_adds_weights_present_and_history():
    from pijl_silicon.route.negotiate import (PRESENT_CONFLICT_PITCHES, PhysicalHistory,
                                              TrackCosts)
    layer = RoutingLayer("Metal1", 0, "HORIZONTAL", 0.28, 0, 0.14, 0.23)
    history = PhysicalHistory({(0, "", (0, 0, 100, 100)): 2})
    costs = TrackCosts({}, {}, ((0,), (0,)), (layer,), 1000, history, 1.5)
    costs.net = "me"
    plain = RouteBox(1000, 1000, 1100, 1100, "other", 0, soft=True)
    weighted = RouteBox(1000, 1000, 1100, 1100, "other", 0, history=1, present=2, soft=True)
    near_history = RouteBox(50, 50, 150, 150, "other", 0, soft=True)
    present = 280 * PRESENT_CONFLICT_PITCHES * 1.5
    assert costs.native_obstacle_cost(0, (1000, 1000, 1100, 1100), plain) == 280 + present
    costs.cache.clear()
    assert costs.native_obstacle_cost(0, (1000, 1000, 1100, 1100), weighted) == 280 * 2 * 3 + present
    assert costs.native_obstacle_cost(0, (50, 50, 150, 150), near_history) == 280 + present + 280 * 2


def test_conflict_sweep_finds_exactly_the_pairs_of_the_all_pairs_check():
    """The sorted sweep in conflict_pairs must give the same pairs in the same
    order as comparing every two shapes on a layer."""
    import random
    from pijl_silicon.route.negotiate import Shape, conflict_pairs

    rng = random.Random(7)
    shapes = []
    for _ in range(600):
        layer = rng.choice((0, 1, None))
        x, y = rng.randrange(0, 4000, 5), rng.randrange(0, 4000, 5)
        box = (x, y, x + rng.randrange(1, 400), y + rng.randrange(1, 400))
        name = "" if layer is not None else rng.choice(("V1", "V2"))
        shapes.append(Shape((layer if layer is not None else -1, name, box),
                            "n%d" % rng.randrange(40), rng.choice((0, 30, 56))))

    def every_pair(items):
        groups = {}
        for shape in items:
            groups.setdefault(shape.key[:2], []).append(shape)
        for layer in sorted(groups):
            group = sorted(groups[layer], key=lambda s: (s.key, s.net))
            for i, left in enumerate(group):
                for right in group[i + 1:]:
                    a, b = left.key[2], right.key[2]
                    spacing = max(left.spacing, right.spacing)
                    if (left.net != right.net
                            and a[0] < b[2] + spacing and b[0] < a[2] + spacing
                            and a[1] < b[3] + spacing and b[1] < a[3] + spacing):
                        yield left, right

    expected = list(every_pair(shapes))
    assert expected
    assert list(conflict_pairs(shapes)) == expected


def test_narrow_obstacle_view_gives_the_same_negotiated_routes(synthetic_pdk, monkeypatch):
    """Negotiated searches inside a corridor see only the obstacles near it
    (PIJL_NEGOTIATION_NARROW, on by default); the routes must not change."""
    from pijl_silicon import route as route_pkg
    doc = defio.parse(placed_def(6, 6, seed=2, max_fanout=3, reach=2))
    monkeypatch.setenv("PIJL_NATIVE", "1")
    monkeypatch.setattr(grid, "NATIVE_NEGOTIATE", True)
    narrow_sizes = []
    real_query = route_pkg._BlockerBuckets.query_cells

    def counting(self, cells):
        found = real_query(self, cells)
        narrow_sizes.append(sum(len(v) for v in found.values()))
        return found

    monkeypatch.setattr(route_pkg._BlockerBuckets, "query_cells", counting)
    results = {}
    for narrow in (True, False):
        monkeypatch.setattr(route_pkg, "_NARROW_NEGOTIATED", narrow)
        result = route(doc, synthetic_pdk, negotiated=True, negotiated_force=True,
                       negotiated_iterations=8, global_route=True)
        results[narrow] = sorted((net.name, repr(net)) for net in result.nets)
    assert narrow_sizes
    assert results[True] == results[False]


def test_soft_index_and_lazy_present_give_the_same_negotiated_routes(synthetic_pdk, monkeypatch):
    """The negotiation's per-net bookkeeping keeps other nets' shapes indexed
    across a round (PIJL_NEGOTIATION_SOFT_INDEX, on by default) instead of
    re-indexing them for every net; the routes must not change."""
    from pijl_silicon import route as route_pkg
    doc = defio.parse(placed_def(6, 6, seed=2, max_fanout=3, reach=2))
    monkeypatch.setenv("PIJL_NATIVE", "1")
    monkeypatch.setattr(grid, "NATIVE_NEGOTIATE", True)
    added = []
    real_add = route_pkg._SoftIndex._add

    def counting(self, name, shapes, soft_copies):
        added.append(name)
        return real_add(self, name, shapes, soft_copies)

    monkeypatch.setattr(route_pkg._SoftIndex, "_add", counting)
    results = {}
    for indexed in (True, False):
        monkeypatch.setattr(route_pkg, "_SOFT_INDEX", indexed)
        result = route(doc, synthetic_pdk, negotiated=True, negotiated_force=True,
                       negotiated_iterations=8, global_route=True)
        results[indexed] = sorted((net.name, repr(net)) for net in result.nets)
    assert added
    assert results[True] == results[False]


def test_a_negotiation_stopped_mid_round_resumes_from_its_save_to_the_same_routes(
        synthetic_pdk, monkeypatch, tmp_path):
    """PIJL_NEGOTIATION_STATE saves partway through a round too; a run stopped
    there and resumed from the file gives the routes of an unbroken run."""
    import pickle
    from pijl_silicon import route as route_pkg
    # Seed 4: a design that takes two negotiation rounds (seed 2's routes in
    # one once stacked vias share their pads).
    doc = defio.parse(placed_def(6, 6, seed=4, max_fanout=3, reach=2))
    monkeypatch.setenv("PIJL_NATIVE", "1")
    monkeypatch.setattr(grid, "NATIVE_NEGOTIATE", True)

    def run():
        result = route(doc, synthetic_pdk, negotiated=True, negotiated_force=True,
                       negotiated_iterations=8, global_route=True)
        assert result.metrics["negotiation_history"][-1]["conflict_pairs"] == 0
        return (sorted((net.name, repr(net)) for net in result.nets),
                [entry["conflict_pairs"] for entry in result.metrics["negotiation_history"]])

    real = route_pkg._route_once
    calls = []
    stop_at = [None]

    class Stop(Exception):
        pass

    def stopping(*args, **kwargs):
        if kwargs.get("only_net") is not None:
            calls.append(kwargs["only_net"])
            if len(calls) == stop_at[0]:
                raise Stop
        return real(*args, **kwargs)

    monkeypatch.setattr(route_pkg, "_route_once", stopping)
    unbroken = run()
    assert len(unbroken[1]) >= 2 and len(calls) > 4
    # Stop halfway through the second round, where the occupancy, history
    # and kept routes all carry over from the first.
    second = next(i for i, name in enumerate(calls) if name in calls[:i])
    stop_at[0] = second + (len(calls) - second) // 2 + 1
    total = len(calls)
    calls.clear()

    state = tmp_path / "negotiation.pkl"
    monkeypatch.setenv("PIJL_NEGOTIATION_STATE", str(state))
    monkeypatch.setenv("PIJL_NEGOTIATION_STATE_SECONDS", "1e-9")

    monkeypatch.setattr(route_pkg, "_route_once", stopping)
    with pytest.raises(Stop):
        route(doc, synthetic_pdk, negotiated=True, negotiated_force=True,
              negotiated_iterations=8, global_route=True)
    with state.open("rb") as stream:
        saved = pickle.load(stream)
    assert saved["next_iteration"] >= 1 and saved["mid_round"]["done"] > 0
    monkeypatch.setenv("PIJL_NEGOTIATION_RESUME", str(state))
    finished = stop_at[0] - 1
    stop_at[0] = None
    calls.clear()
    resumed = run()
    assert resumed[0] == unbroken[0]
    assert resumed[1] == unbroken[1]
    # It picked up after the last finished net, without redoing the round.
    assert len(calls) == total - finished


def test_a_pin_between_tracks_takes_a_via_landing_wholly_on_it(monkeypatch):
    """GF180's flip-flop CLK is a metal 1 strip between two metal 1 tracks.
    A via may sit on its centre line, on a metal 2
    track, when its metal 1 pad lies wholly on the pin; Python and C++ agree.
    With PIJL_OFFGRID_PIN_VIAS=0 the pin has no way out."""
    from pijl_silicon.route import geometry
    from pijl_silicon.route.geometry import pin_access
    from pijl_silicon.route.grid import route_access
    m1 = RoutingLayer("Metal1", 0, "HORIZONTAL", .56, 0, .23, .23)
    m2 = RoutingLayer("Metal2", 1, "VERTICAL", .56, 0, .28, .28)
    via = ViaGeometry("Via1", "Metal1", "Metal2", "Via1", (
        ("Metal1", (-.19, -.19, .19, .19)),
        ("Metal2", (-.14, -.19, .14, .19)),
        ("Via1", (-.13, -.13, .13, .13)),
    ))
    pin = (10260, 3530, 13260, 4310)       # 5.13..6.63 x 1.765..2.155 um
    others = [RouteBox(9690, 4840, 12630, 5310, "obs", 0),   # metal 1 OBS above
              RouteBox(10180, 2520, 13210, 2980, "obs", 0),  # and below
              RouteBox(8900, 2520, 9800, 5310, "obs", 0),    # west
              RouteBox(13720, 2520, 14600, 5310, "obs", 0)]  # east
    target = Point(1, 12320, 20000)

    def run(native):
        monkeypatch.setenv("PIJL_NATIVE", "1" if native else "0")
        access = pin_access(((0, pin),), (m1, m2), 2000, Point)
        path, _, _ = route_access([a.point for a in access], [target], (m1, m2),
                                  {(0, 1): via}, 2000, (0, 0, 40000, 40000),
                                  {0: others}, [(0, pin)])
        return list(path)

    monkeypatch.setattr(geometry, "OFFGRID_PIN_VIAS", False)
    assert len(pin_access(((0, pin),), (m1, m2), 2000, Point)) == 1
    with pytest.raises(Exception):
        run(False)
    monkeypatch.setattr(geometry, "OFFGRID_PIN_VIAS", True)
    sites = [a.point for a in pin_access(((0, pin),), (m1, m2), 2000, Point)]
    assert Point(0, 11200, 3920) in sites and Point(0, 12320, 3920) in sites
    python, native = run(False), run(True)
    assert python == native
    assert python[0].layer == 0 and python[0].y == 3920 and python[0].x in (11200, 12320)
    assert python[1] == Point(1, python[0].x, 3920) and python[-1] == target


def test_a_via_takes_the_master_whose_pad_misses_a_priced_neighbour(monkeypatch):
    """GF180's default Via1_HH has a metal 2 pad 0.38 um wide across metal 2's
    vertical tracks: 0.23 um from a wire on the next track, inside the 0.28 um
    spacing.  Via1_HV's pad runs along the track and clears it.  When that
    wire is another net's routed (priced) shape, the search takes Via1_HV
    rather than paying more for the conflict than the variant surcharge;
    with no neighbour it keeps the default.  Python and C++ agree."""
    from pijl_silicon.route.grid import route_access
    m1 = RoutingLayer("Metal1", 0, "HORIZONTAL", .56, 0, .23, .23)
    m2 = RoutingLayer("Metal2", 1, "VERTICAL", .56, 0, .28, .28)
    cut = ("Via1", (-.13, -.13, .13, .13))
    hh = ViaGeometry("Via1_HH", "Metal1", "Metal2", "Via1", (
        cut, ("Metal1", (-.19, -.13, .19, .13)), ("Metal2", (-.19, -.14, .19, .14))))
    hv = ViaGeometry("Via1_HV", "Metal1", "Metal2", "Via1", (
        cut, ("Metal1", (-.19, -.13, .19, .13)), ("Metal2", (-.14, -.19, .14, .19))))
    vias = ViaModels()
    vias[(0, 1)] = hh
    vias.variants[(0, 1)] = (hh, hv)
    start, target = Point(0, 2240, 2240), Point(1, 2240, 8960)
    neighbour = RouteBox(3080, 0, 3640, 12000, "other", 1, soft=True)  # next track

    def pick(native, soft_costs, blockers):
        monkeypatch.setenv("PIJL_NATIVE", "1" if native else "0")
        path, _, _ = route_access([start], [target], (m1, m2), vias, 2000,
                                  (0, 0, 12000, 12000), blockers,
                                  [(0, (2000, 2000, 2480, 2480))],
                                  net="net", soft_costs=soft_costs)
        picks = {key: model.name for key, model in path.via_picks.items()
                 if key in {(0, p.x, p.y) for p in path}}
        assert len(picks) == 1 and next(iter(picks))[1] == 2240
        return next(iter(picks.values()))

    # A price under the variant surcharge (2 pitches) keeps the default.
    for native in (False, True):
        assert pick(native, {(1, neighbour.box): 1000}, {1: [neighbour]}) == "Via1_HH"
        assert pick(native, {(1, neighbour.box): 100000}, {1: [neighbour]}) == "Via1_HV"
        assert pick(native, {}, {}) == "Via1_HH"


def test_a_shape_in_one_conflict_makes_its_net_congested():
    """The commonest RV32E conflict is one via pad too close to one wire on
    the next track: each shape is in exactly one conflict pair, and both
    nets must be rerouted."""
    from pijl_silicon.route.negotiate import Shape, conflicted_nets, overuse
    pad = Shape((1, "", (5220, 324520, 5980, 325080)), "a", 560)
    wire = Shape((1, "", (6440, 307720, 7000, 340760)), "b", 560)
    far = Shape((1, "", (20000, 307720, 20560, 340760)), "c", 560)
    counts, pairs = overuse([pad, wire, far])
    assert len(pairs) == 1 and counts[pad.key] == counts[wire.key] == 1
    assert conflicted_nets([pad, wire, far], counts, {"a", "b", "c"}) == {"a", "b"}
    assert conflicted_nets([pad, wire, far], counts, {"a"}) == {"a"}


def test_a_stacked_via_shares_its_pad_with_the_via_below(monkeypatch):
    """Metal walls close in a point on every layer, so a route from metal 3
    down to metal 1 there must stack two vias.  Their metal 2 pads are the
    same box: one shape, not two pads too close to each other.  Python and
    C++ agree."""
    from pijl_silicon.route.grid import route_access
    layers = (RoutingLayer("m1", 0, "HORIZONTAL", 1.0, 0.0, 0.2, 0.2),
              RoutingLayer("m2", 1, "VERTICAL", 1.0, 0.0, 0.2, 0.2),
              RoutingLayer("m3", 2, "HORIZONTAL", 1.0, 0.0, 0.2, 0.2))
    pad = (-0.15, -0.15, 0.15, 0.15)
    vias = ViaModels()
    vias[(0, 1)] = ViaGeometry("V1", "m1", "m2", "v1", (
        ("m1", pad), ("v1", (-0.05, -0.05, 0.05, 0.05)), ("m2", pad)))
    vias[(1, 2)] = ViaGeometry("V2", "m2", "m3", "v2", (
        ("m2", pad), ("v2", (-0.05, -0.05, 0.05, 0.05)), ("m3", pad)))
    vias.variants[(0, 1)] = (vias[(0, 1)],)
    vias.variants[(1, 2)] = (vias[(1, 2)],)
    ring = [RouteBox(4000, 5450, 6000, 6000, None, 0), RouteBox(4000, 4000, 6000, 4550, None, 0),
            RouteBox(4000, 4550, 4550, 5450, None, 0), RouteBox(5450, 4550, 6000, 5450, None, 0)]
    blockers = {layer: [RouteBox(b.x0, b.y0, b.x1, b.y1, None, layer) for b in ring]
                for layer in range(3)}
    start, target = Point(2, 5000, 5000), Point(0, 5000, 5000)
    for native in ("0", "1"):
        monkeypatch.setenv("PIJL_NATIVE", native)
        path, _, _ = route_access([start], [target], layers, vias, 1000,
                                  (0, 0, 10000, 10000), blockers,
                                  [(2, (4900, 4900, 5100, 5100)), (0, (4900, 4900, 5100, 5100))])
        assert [(p.layer, p.x, p.y) for p in path] == [
            (2, 5000, 5000), (1, 5000, 5000), (0, 5000, 5000)]
