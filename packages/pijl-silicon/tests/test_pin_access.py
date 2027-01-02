"""Per-cell-type pin access (route/pinaccess.py) on the real GF180 cells."""
from __future__ import annotations

from importlib import import_module
import json
from pathlib import Path

import pytest

from pijl_silicon import route as R
from pijl_silicon.pdk import load
from pijl_silicon.place import place
from pijl_silicon.route.geometry import macro_geometry
from pijl_silicon.route.pinaccess import _gap, candidates, plan_pin_access

defio = import_module("pijl_silicon.io.def")

DESIGNS = Path(__file__).resolve().parents[1] / "designs"


@pytest.fixture(scope="module")
def gf180():
    return load("gf180mcu", variant="gf180mcuD")


def _setup(pdk, doc):
    unit = doc.units_per_micron
    layers = R._layer_models(pdk)
    macros = R._macro_geometry(pdk)
    geometry = macro_geometry(doc, macros, {layer.name: layer.index for layer in layers})
    nets = {terminal: net.name for net in doc.nets for terminal in net.connections}
    blockers = {i: [R.RouteBox(*box) for box in boxes] for i, boxes in geometry.blockers.items()}
    for key, rects in geometry.pins.items():
        for layer, box in rects:
            blockers.setdefault(layer, []).append(R.RouteBox(*box, nets.get(key), layer))
    return unit, layers, geometry, nets, blockers, R._via_models(pdk, layers)


def test_a_narrow_gf180_input_pin_is_reached_by_a_jog_to_a_track(gf180):
    """and2_1's A1 is a 0.36 um Metal1 strip: no Via1 pad fits on it, on or off
    a track, so every spot is a short Metal1 jog to a Metal2 track beside it."""
    unit = 2000
    layers = R._layer_models(gf180)
    vias = R._via_models(gf180, layers)
    a1 = [(0, (1320, 3080, 2040, 5620))]   # RECT 0.660 1.540 1.020 2.810
    spots = candidates(a1, layers, unit, vias)
    assert spots and all(spot.cost > 0 for spot in spots)
    step = round(layers[1].pitch * unit)
    for spot in spots:
        assert spot.x % step == 0 and spot.y % round(layers[0].pitch * unit) == 0
        lower = [box for layer, box in spot.shapes if layer == 0]
        upper = [box for layer, box in spot.shapes if layer == 1]
        assert len(upper) == 1
        # The jog and pad on Metal1 touch the pin: the net is joined.
        assert any(_gap(box, a1[0][1]) == 0 and
                   min(box[2], a1[0][1][2]) > max(box[0], a1[0][1][0]) - 1 for box in lower)
    # The nearest track on each side comes first.
    assert {spot.x for spot in spots[:2]} <= {1120, 2240}


def test_a_pin_wide_enough_for_the_pad_gets_a_spot_on_itself(gf180):
    unit = 2000
    layers = R._layer_models(gf180)
    vias = R._via_models(gf180, layers)
    wide = [(0, (700, 3000, 2700, 5600))]
    spots = candidates(wide, layers, unit, vias)
    assert spots[0].cost == 0
    assert [layer for layer, _ in spots[0].shapes] == [0, 1]


def _placed(pdk, name):
    netlist = json.loads((DESIGNS / name / "v2" / "gf180mcu.json").read_text(encoding="utf-8"))
    return defio.parse(place(pdk, netlist, seed=1, well_taps=True).dumps_def())


def test_ripple4_spots_are_clear_of_other_nets_and_of_each_other(gf180):
    doc = _placed(gf180, "ripple_adder_4")
    unit, layers, geometry, nets, blockers, vias = _setup(gf180, doc)
    supply = R._supply_net_names(doc, gf180)
    guards, stats = plan_pin_access(doc, layers, unit, vias, geometry.pins, nets, blockers, supply)
    assert stats["pins"] == sum(1 for key in geometry.pins
                                if nets.get(key) and nets[key] not in supply)
    assert stats["guarded"] >= 0.9 * stats["pins"]
    assert stats["guarded"] == len(guards)
    spacing = {layer.index: round(layer.spacing * unit) for layer in layers}
    shapes = [(layer, box, nets[terminal]) for terminal, spot in guards.items() for layer, box in spot]
    for layer, box, net in shapes:
        for other in blockers.get(layer, ()):
            if other.net != net:
                assert _gap(box, (other.x0, other.y0, other.x1, other.y1)) >= spacing[layer] ** 2
    for i, (layer, box, net) in enumerate(shapes):
        for other_layer, other, other_net in shapes[i + 1:]:
            if other_layer == layer and other_net != net:
                assert _gap(box, other) >= spacing[layer] ** 2


def test_ripple4_routes_with_planned_pin_access(gf180, monkeypatch):
    monkeypatch.setattr(R, "PIN_ACCESS", True)
    doc = _placed(gf180, "ripple_adder_4")
    result = R.route(doc, gf180, global_route=True, power_grid=True)
    assert not result.metrics.get("unrouted_nets")
    access = result.metrics["global_route"]["pin_access"]
    assert access["guarded"] >= 0.9 * access["pins"]


def test_flop_scan_pins_one_track_apart_both_get_a_spot(gf180):
    """sdffrnq_1's SE and SI are 0.33 um strips 1.12 um apart: the default
    Via1 pads on neighbouring tracks come 0.18 um apart.  The narrower
    Via1 masters let both pins keep a spot on the same Metal1 track."""
    from pijl_silicon.route.pinaccess import _spots_clear
    unit = 2000
    layers = R._layer_models(gf180)
    vias = R._via_models(gf180, layers)
    spacing = {layer.index: round(layer.spacing * unit) for layer in layers}
    se = candidates([(0, (1410, 1190, 2060, 4300))], layers, unit, vias)
    si = candidates([(0, (3650, 1190, 4300, 4300))], layers, unit, vias)
    default = vias[(0, 1)].name
    pairs = [(a, b) for a in se for b in si
             if a.y == b.y and (a.x, b.x) == (2240, 3360) and _spots_clear(a, b, 0, 0, 0, 0, spacing)]
    assert pairs
    assert all(a.via != default or b.via != default for a, b in pairs)
