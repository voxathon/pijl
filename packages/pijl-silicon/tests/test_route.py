"""Focused real-PDK routing vertical slice and deterministic failure tests."""
from importlib import import_module

import pytest

from pijl_silicon import pdk
from pijl_silicon.route import RouteError, route, route_file


defio = import_module("pijl_silicon.io.def")

GF180_PLACED = """VERSION 5.8 ;
DESIGN route_slice ;
UNITS DISTANCE MICRONS 1000 ;
DIEAREA ( 0 0 ) ( 40000 20000 ) ;
COMPONENTS 2 ;
- u1 gf180mcu_fd_sc_mcu7t5v0__nand2_1 + PLACED ( 0 0 ) N ;
- u2 gf180mcu_fd_sc_mcu7t5v0__inv_1 + PLACED ( 15000 0 ) N ;
END COMPONENTS
NETS 1 ;
- n1 ( u1 ZN ) ( u2 I ) + USE SIGNAL ;
END NETS
END DESIGN
"""


def test_gf180_real_lef_two_pin_route_and_outputs(tmp_path):
    silicon_pdk = pdk.load("gf180mcu")
    placed = defio.parse(GF180_PLACED)
    result = route(placed, silicon_pdk)

    assert result.metrics["routed_nets"] == 1
    assert result.metrics["unrouted_nets"] == 0
    assert result.metrics["wirelength_dbu"] > 0
    assert result.metrics["drc"] == {"ours": None, "oracle": None, "agree": None}
    assert result.metrics["lvs"] == {"pass": None}
    net = result.nets[0]
    assert net.connections == (("u1", "ZN"), ("u2", "I"))
    assert {p.layer for p in net.points} == {0}
    assert net.vias == ()
    for a, b in zip(net.points, net.points[1:]):
        assert a.x == b.x or a.y == b.y
        if a.layer != b.layer:
            assert (a.x, a.y) == (b.x, b.y)

    routed_def = tmp_path / "routed.def"
    report = tmp_path / "routed.json"
    written = route_file(placed, silicon_pdk, def_output=routed_def,
                         json_output=report)
    assert written.json() == result.json()
    assert report.read_text() == result.json()
    reread = defio.read(routed_def)
    assert reread.nets[0].connections == list(net.connections)
    assert reread.nets[0].routed_layers == ["Metal1"]
    assert "+ ROUTED Metal1" in routed_def.read_text()
    assert defio.dumps(defio.parse(defio.dumps(reread))) == defio.dumps(reread)

    # Placement and input source text are never mutated; output is repeatable.
    assert placed.nets[0].routed_layers == []
    assert route(placed, silicon_pdk).json() == result.json()
    assert route(defio.parse(GF180_PLACED), silicon_pdk, seed=1).json() != result.json()


def test_unplaced_component_is_not_silently_routed():
    text = GF180_PLACED.replace("+ PLACED ( 15000 0 ) N", "+ UNPLACED")
    with pytest.raises(RouteError, match="u2 is not placed"):
        route(defio.parse(text), pdk.load("gf180mcu"))
