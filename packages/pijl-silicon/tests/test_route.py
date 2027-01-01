"""Focused real-PDK routing vertical slice and deterministic failure tests."""

import json
from importlib import import_module
from pathlib import Path

import pytest

slow = pytest.mark.slow

from pijl_silicon import pdk
from pijl_silicon.route import RouteBox, RouteError, RoutingLayer, Point, route, route_file
from pijl_silicon.route.grid import route_two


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


@slow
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


@pytest.mark.parametrize("family,macro,output,metal2", [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__nand2_1", "ZN", "Metal2"),
    ("sky130", "sky130_fd_sc_hd__nand2_1", "Y", "met2"),
    ("ihp-sg13g2", "sg13g2_nand2_1", "Y", "Metal2"),
])
@slow
def test_real_default_via_connectivity_all_pdks(family, macro, output, metal2):
    """A real LEF macro pin reaches a layer-2 top pin through a DEFAULT via."""
    silicon_pdk = pdk.load(family)
    placed = defio.parse(f"""VERSION 5.8 ;
DESIGN via_slice ;
UNITS DISTANCE MICRONS 1000 ;
DIEAREA ( 0 0 ) ( 40000 20000 ) ;
COMPONENTS 1 ;
- u1 {macro} + PLACED ( 0 0 ) N ;
END COMPONENTS
PINS 1 ;
- out + NET n1 + DIRECTION OUTPUT + LAYER {metal2} + PLACED ( 15120 7840 ) N ;
END PINS
NETS 1 ;
- n1 ( u1 {output} ) ( PIN out ) + USE SIGNAL ;
END NETS
END DESIGN
""")
    result = route(placed, silicon_pdk)
    assert result.metrics["routed_nets"] == 1
    expected_vias = 2 if family == "sky130" else 1
    assert result.metrics["via_count"] == expected_vias
    assert len(result.nets[0].vias) == expected_vias
    via = result.nets[0].vias[0]
    lower_index = next(i for i, layer in enumerate(result.layers) if layer.name == via.lower)
    upper_index = next(i for i, layer in enumerate(result.layers) if layer.name == via.upper)
    assert upper_index == lower_index + 1
    assert any(p.x == via.x and p.y == via.y for p in result.nets[0].points)
    assert result.layers[result.nets[0].points[-1].layer].name == result.nets[0].vias[-1].upper
    assert result.nets[0].points[-1].x == 15120
    assert result.nets[0].points[-1].y == 7840
    reread = defio.parse(defio.dumps(result.document))
    assert reread.nets[0].connections == [("u1", output), ("PIN", "out")]
    assert route(placed, silicon_pdk).json() == result.json()


def test_disconnected_point_list_is_rejected():
    """Regression for connectivity, independent of the path constructor."""
    from pijl_silicon.route import Point, RoutedNet, _connectivity
    net = RoutedNet("n", (("a", "A"), ("b", "B")),
                    (Point(0, 0, 0), Point(1, 0, 0)))
    pins = {("a", "A"): [Point(0, 0, 0)],
            ("b", "B"): [Point(1, 0, 0)]}
    with pytest.raises(RouteError, match="disconnected terminals"):
        _connectivity([net], pins)


@slow
def test_routed_gds_has_real_cells_tracks_vias_and_json(tmp_path):

    silicon_pdk = pdk.load("gf180mcu")
    placed = defio.parse(GF180_PLACED)
    placed_path = tmp_path / "placed.def"
    placed_path.write_text(GF180_PLACED)
    # The real PDK GDS is supplied by its normal cell_gds_path; synthetic
    # local routes are written independently and contain actual cell refs.
    out = route_file(placed_path, silicon_pdk, def_output=tmp_path / "routed.def",
                     json_output=tmp_path / "routed.json", gds_output=tmp_path / "routed.gds")
    from pijl_silicon.io import gds
    library = gds.read(tmp_path / "routed.gds")
    top = library.structure(out.document.design)
    assert any(el.sname for el in top.elements if el.kind == gds.SREF)
    import json
    data = json.loads((tmp_path / "routed.json").read_text())
    assert data["metrics"]["gds_output"] == "routed.gds"
    assert data["metrics"]["drc"] == {"ours": None, "oracle": None, "agree": None}


def test_unmapped_gds_route_layer_fails():
    from pijl_silicon.route.gds import mappings
    with pytest.raises(KeyError, match="no exact GDS mapping"):
        mappings(pdk.load("gf180mcu"))("UnmappedLayer")


def test_grid_astar_detours_around_obstacle_and_fails_closed():
    from pijl_silicon.route.grid import route_two
    layer = RoutingLayer("m1", 0, "HORIZONTAL", 1, 0, 0.2, 0)
    start, end = Point(0, 0, 0), Point(0, 3000, 0)
    path = route_two(start, end, (layer,), {}, 1000,
                     (0, 0, 3000, 3000), {0: [(1200, -100, 1800, 100)]})
    assert path[0] == start and path[-1] == end
    assert any(p.y != 0 for p in path)
    with pytest.raises(ValueError, match="no obstruction-free route"):
        route_two(start, end, (layer,), {}, 1000, (0, 0, 3000, 3000),
                  {0: [(1200, -5000, 1800, 5000)]})


@pytest.mark.parametrize("direction", ["HORIZONTAL", "VERTICAL"])
def test_grid_sparse_preferred_axis_graph_retains_connected_detours(direction):
    """Local preferred-axis edges preserve reachability without all-pairs fanout."""
    layer = RoutingLayer("m1", 0, direction, 1, 0, 0.2, 0)
    start, end = Point(0, 0, 0), Point(0, 3000, 0)
    obstacle = (1200, -100, 1800, 100)
    if direction == "VERTICAL":
        start, end = Point(0, 0, 0), Point(0, 0, 3000)
        obstacle = (-100, 1200, 100, 1800)
    path = route_two(start, end, (layer,), {}, 1000,
                     (0, 0, 3000, 3000), {0: [obstacle]})
    assert path[0] == start and path[-1] == end
    assert any(p.x != 0 and p.y != 0 for p in path)
    # Both cases use local moves to leave the obstructed direct terminal
    # alignment; a direct endpoint projection may finish the clear detour.
    transverse = [abs(a.y - b.y) for a, b in zip(path, path[1:])]
    if direction == "VERTICAL":
        transverse = [abs(a.x - b.x) for a, b in zip(path, path[1:])]
    assert [step for step in transverse if step] == [1000, 1000]


def test_grid_overlap_does_not_collapse_x_interval():
    from pijl_silicon.route.grid import overlap
    assert overlap((1200, -100, 1800, 100), (-100, -100, 100, 1100)) is False
    assert overlap((0, 0, 100, 100), (50, 50, 60, 60)) is True


def test_top_pin_uses_normalized_def_placement_fields():
    """Place-style PINS with normalized placement are accepted by route I/O."""
    from importlib import import_module
    from pijl_silicon.route import _top_pin_geometry
    from pijl_silicon.route import RoutingLayer
    d = defio.parse("""VERSION 5.8 ;
DESIGN p ;
UNITS DISTANCE MICRONS 1000 ;
DIEAREA ( 0 0 ) ( 10000 10000 ) ;
PINS 1 ;
- a + NET n + DIRECTION INPUT + USE SIGNAL
  + LAYER Metal1 ( 0 0 ) ( 100 200 )
  + PLACED ( 3000 4000 ) N ;
END PINS
END DESIGN
""")
    pin = d.pins[0]
    point, rect = _top_pin_geometry(pin, (RoutingLayer("Metal1", 0, "HORIZONTAL", 1, 0, .2, .2),), 1000)
    assert point == Point(0, 3000, 4000)
    assert rect == (3000, 4000, 3100, 4200)


def test_same_net_pin_ownership_does_not_turn_foreign_pin_into_access():
    """A pin's own net may cross its pin; a different net may not."""
    from pijl_silicon.route import RoutingLayer, RouteBox
    from pijl_silicon.route.grid import route_two
    layers = (RoutingLayer("m1", 0, "HORIZONTAL", 1, 0, .2, 0),)
    own = RouteBox(0, 0, 1000, 1000, "n1")
    foreign = RouteBox(0, 0, 1000, 1000, "n2")
    try:
        route_two(Point(0, 500, 500), Point(0, 1500, 500), layers, {}, 1000,
                  (0, 0, 2000, 2000), {0: [own]}, net="n1")
    except ValueError:
        raise AssertionError("same-net pin must be traversable")
    with pytest.raises(ValueError):
        route_two(Point(0, 500, 500), Point(0, 1500, 500), layers, {}, 1000,
                  (0, 0, 2000, 2000), {0: [foreign]}, net="n1")


def test_terminal_access_does_not_exempt_remote_part_of_wire():
    """A source endpoint must not whitelist its whole outgoing segment."""
    from pijl_silicon.route.grid import route_two
    layer = RoutingLayer("M1", 0, "HORIZONTAL", 1.0, 0.0, 0.2, 0.2)
    start = Point(0, 500, 1000)
    end = Point(0, 500, 2500)
    terminal = (450, 950, 550, 1050)
    remote_blockers = [(1500, 950, 1600, 1050)]
    with pytest.raises(ValueError):
        route_two(start, end, (layer,), {}, 1000, (0, 950, 3500, 1050),
                  {0: remote_blockers}, [(0, terminal)])


def test_terminal_access_never_exempts_foreign_midwire_crossing():
    """A source pin shadow must stop at the real LEF pin boundary."""
    from pijl_silicon.route.grid import route_two
    layer = RoutingLayer("Metal1", 0, "HORIZONTAL", 1.0, 0.0, 0.2, 0.2)
    start = Point(0, 0, 500)
    end = Point(0, 2000, 500)
    terminal = (0, 400, 100, 600)
    foreign_a2 = (1000, 400, 1100, 600)
    with pytest.raises(ValueError, match="no obstruction-free route"):
        route_two(start, end, (layer,), {}, 1000, (0, 400, 2000, 600),
                  {0: [foreign_a2]}, [(0, terminal)])



@pytest.mark.parametrize("family,layer,spacing", [
    ("gf180mcu", "Metal1", 0.23),
    ("sky130", "met1", 0.14),
    ("ihp-sg13g2", "Metal1", 0.18),
])
def test_real_routing_layer_spacing_is_not_zero(family, layer, spacing):
    from pijl_silicon.route import _layer_models
    model = next(x for x in _layer_models(pdk.load(family)) if x.name == layer)
    assert model.spacing == spacing


def test_rectangle_overlap_uses_both_y_intervals():
    from pijl_silicon.route.grid import overlap
    assert not overlap((-230, 3690, 1420, 4150), (-460, 6780, 4940, 8900))
    assert overlap((10, 20, 30, 40), (0, 0, 100, 100))
    assert not overlap((0, 0, 10, 10), (10, 0, 20, 10))


@slow
def test_real_place_to_route_def_json_gds_cli_model(tmp_path):
    """Regression for actual place units and multi-statement Metal1 PINS."""
    import json
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    source = Path(__file__).parents[1] / "designs/inverter/v1/generic.json"
    silicon_pdk = pdk.load("gf180mcu")
    placed = defio.parse(text(place(silicon_pdk, json.loads(source.read_text()))))
    assert placed.units_per_micron == 2000
    result = route_file(placed, silicon_pdk, def_output=tmp_path / "routed.def",
                        json_output=tmp_path / "routed.json", gds_output=tmp_path / "routed.gds")
    assert result.metrics["routed_nets"] == 2
    assert result.metrics["unrouted_nets"] == 0
    assert result.metrics["drc"]["agree"] is None
    assert result.metrics["lvs"]["pass"] is None
    assert (tmp_path / "routed.gds").stat().st_size > 0
    assert {n.name for n in result.nets} == {"__port/inverter/1/0", "__port/inverter/2/0"}
    assert all(n.points[0].layer == n.points[-1].layer == 0 for n in result.nets)
    assert defio.read(tmp_path / "routed.def").pins[0].value("LAYER") == "Metal1"


@slow
def test_gf180_physical_pin_graph_preserves_real_supply_and_well_geometry():
    """Physical LEF pins are explicit without fabricating routed DEF nets."""
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    source = Path(__file__).parents[1] / "designs/inverter/v1/generic.json"
    process = pdk.load("gf180mcu")
    placed = defio.parse(text(place(process, json.loads(source.read_text()),
                                   seed=0, iterations=0)))
    result = route(placed, process, seed=0)

    # These controls are the exact source-rectangle centres; extraction/e11b
    # independently confirmed their scaled locations as Magic points.  The
    # route graph derives them from source LEF rectangles, never from labels.
    magic_points = {
        ("VDD", "Metal1"): (3360, 15680),
        ("VSS", "Metal1"): (1840, 9300),
        ("VNW", "Nwell"): (3360, 13950),
        ("VPW", "Pwell"): (3360, 9170),
    }
    assert {(pin.net, pin.layer) for pin in result.physical_pins} == set(magic_points)
    assert len(result.physical_pins) == 6  # VDD/VSS each have a second stem.
    for key, expected in magic_points.items():
        candidates = [pin for pin in result.physical_pins
                      if (pin.net, pin.layer) == key
                      and pin.box[0] <= expected[0] <= pin.box[2]
                      and pin.box[1] <= expected[1] <= pin.box[3]]
        assert len(candidates) == 1
        pin = candidates[0]
        assert pin.point == expected
        assert pin.instance == "inverter/3" and pin.pin == pin.net
        assert pin.vertex.startswith(f"inverter/3/{pin.net}:{pin.layer}:")
        x0, y0, x1, y1 = pin.box
        assert x0 < expected[0] < x1 and y0 < expected[1] < y1
    assert all(pin.pin not in {"I", "ZN", "a", "y"}
               for pin in result.physical_pins)
    assert {net.name for net in result.nets} == {
        "__port/inverter/1/0", "__port/inverter/2/0"}
    assert len(result.document.nets) == 2

    emitted = result.as_dict()["physical_pins"]
    assert [row["vertex"] for row in emitted] == [
        pin.vertex for pin in result.physical_pins]
    assert all(row["source"] == "placed_lef_port_rect" for row in emitted)
    assert all(row["scope"] == "instance" for row in emitted)
    assert all("points" not in row and "connections" not in row for row in emitted)


def test_pin_without_track_gets_a_via_only_where_its_pad_lands_on_the_pin(monkeypatch):
    """sky130 li1 pins between tracks keep their wire-only entry at the centre,
    and also get via sites on the centre line at met1 tracks.  A via there is
    off li1's tracks, so its li1 pad must lie wholly on the pin; every other
    via stays on both layers' tracks.  PIJL_OFFGRID_PIN_VIAS=0 restores the
    wire-only rule (this test pinned that rule before vias onto such pins were
    allowed by default, for GF180's flip-flop CLK)."""
    from pijl_silicon.route import ViaGeometry, geometry
    from pijl_silicon.route.geometry import pin_access
    from pijl_silicon.route.grid import route_access
    li1 = RoutingLayer("li1", 0, "VERTICAL", .46, .23, .17, .17)
    met1 = RoutingLayer("met1", 1, "HORIZONTAL", .34, .17, .14, .14)
    pin = (640, 2150, 1300, 2630)
    via = ViaGeometry("mcon", "li1", "met1", "mcon_cut", (
        ("li1", (-.085, -.085, .085, .085)),
        ("met1", (-.085, -.085, .085, .085)),
        ("mcon_cut", (-.06, -.06, .06, .06)),
    ))
    target = Point(1, 1380, 1190)

    def run():
        access = pin_access(((0, pin),), (li1, met1), 2000, Point)
        path, _, _ = route_access([a.point for a in access], [target], (li1, met1),
                                  {(0, 1): via}, 2000, (0, 0, 4600, 5440), {},
                                  [(0, access[0].box)])
        return access, list(path)

    monkeypatch.setattr(geometry, "OFFGRID_PIN_VIAS", False)
    access, path = run()
    assert [a.point for a in access] == [Point(0, 970, 2390)]
    assert path[0] == access[0].point and path[-1] == target
    for a, b in zip(path, path[1:]):
        if a.layer != b.layer:
            assert (a.x - 460) % 920 == 0
            assert (a.y - 340) % 680 == 0

    monkeypatch.setattr(geometry, "OFFGRID_PIN_VIAS", True)
    access, path = run()
    assert Point(0, 970, 2390) in [a.point for a in access]
    assert Point(0, 970, 2380) in [a.point for a in access]
    assert path[0] in [a.point for a in access] and path[-1] == target
    for a, b in zip(path, path[1:]):
        if a.layer != b.layer:
            assert (a.y - 340) % 680 == 0
            if (a.x - 460) % 920:
                lo, hi = a.x - 170, a.x + 170
                assert pin[0] <= lo and hi <= pin[2]
                assert pin[1] <= a.y - 170 and a.y + 170 <= pin[3]


@slow
@pytest.mark.parametrize("seed", [0, 23])
def test_real_sky130_between_track_li1_pins_route(seed):
    """The actual place writer's li1-only inv_1 pins remain routable."""
    import json
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    source = Path(__file__).parents[1] / "designs/inverter/v1/generic.json"
    silicon_pdk = pdk.load("sky130")
    placed = defio.parse(text(place(silicon_pdk, json.loads(source.read_text()), seed=seed)))
    result = route(placed, silicon_pdk, seed=seed)
    assert result.metrics["routed_nets"] == 2
    assert result.metrics["unrouted_nets"] == 0
    assert result.metrics["drc"]["agree"] is None
    assert result.metrics["lvs"]["pass"] is None
    assert {n.name for n in result.nets} == {"__port/inverter/1/0", "__port/inverter/2/0"}
    for net in result.nets:
        for via in net.vias:
            for name in (via.lower, via.upper):
                layer = next(x for x in result.layers if x.name == name)
                coordinate = via.x if layer.direction == "VERTICAL" else via.y
                step = round(layer.pitch * placed.units_per_micron)
                base = round(layer.offset * placed.units_per_micron)
                assert (coordinate - base) % step == 0

@slow
def test_real_gf180_gds_has_six_source_backed_labels(tmp_path):
    """Exercise the real DEFPin placement and GDS label/geometry path."""
    import json
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    from pijl_silicon.route.gds import write_routed_gds
    from pijl_silicon.io.gds import read
    source = Path(__file__).parents[1] / "designs/inverter/v1/generic.json"
    silicon_pdk = pdk.load("gf180mcu")
    placed = defio.parse(text(place(silicon_pdk, json.loads(source.read_text()))))
    result = route(placed, silicon_pdk)
    output = tmp_path / "inverter.gds"
    write_routed_gds(result, output, silicon_pdk)
    top = read(output).structures[-1]
    labels = [(e.first(25).values()[0].rstrip("\0"), e.layer,
               e.first(22).values()[0]) for e in top.elements if e.kind == 12]
    # GDS text order is the hierarchical SPICE top-pin declaration order in
    # Magic. The checked-in hierarchical reference is a,y,VDD,VSS,VNW,VPW;
    # body labels must not separate VSS from the other power rail.
    assert [name for name, _layer, _texttype in labels] == [
        "a", "y", "VDD", "VSS", "VNW", "VPW"]
    assert set(labels) == {("a",34,10),("y",34,10),("VDD",34,10),
                           ("VSS",34,10),("VNW",21,10),("VPW",204,10)}

def test_route_geometry_is_canonical_for_blockers_gds_and_extraction():
    """Route boxes retain layer identity and exact LEF-width centrelines."""
    from pijl_silicon.route import RoutedNet, _path_geometry
    layers = (RoutingLayer("Metal1",0,"HORIZONTAL",.56,0,.23,.23),
              RoutingLayer("Metal2",1,"VERTICAL",.56,0,.23,.23))
    net = RoutedNet("n", (("i","I"),("i","ZN")),
                    (Point(0,0,3360),Point(0,6720,3360),Point(0,6720,4480)), ())
    boxes = _path_geometry(net,layers,{},2000)
    assert [(b.box,b.layer,b.net) for b in boxes] == [
        ((-230,3130,6950,3590),0,"n"), ((6490,3130,6950,4710),0,"n")]

@slow
def test_net_gds_boxes_match_actual_emitted_route_rectangles():
    import json
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    from pijl_silicon.route.gds import net_gds_boxes, write_routed_gds
    from pijl_silicon.io.gds import read
    source = Path(__file__).parents[1] / "designs/inverter/v1/generic.json"
    silicon_pdk = pdk.load("gf180mcu")
    placed = defio.parse(text(place(silicon_pdk,json.loads(source.read_text()))))
    result = route(placed,silicon_pdk)
    output = Path("/tmp") / "pijl-route-net-gds-boxes.gds"
    write_routed_gds(result,output,silicon_pdk)
    actual=[(e.layer,e.datatype,tuple(e.xy[0])+tuple(e.xy[2]))
            for e in read(output).structures[-1].elements if e.kind==8]
    expected=[(ids[0],ids[1],box) for _net,ids,box in net_gds_boxes(result,silicon_pdk)]
    assert actual == expected
    # Exact expected rectangles prevent an endpoint-only assertion from
    # hiding spurious necks or other unrequested detours.  The left terminal
    # is on DIEAREA: its full via enclosure moves in-die, while its access
    # wire is clipped only at x=0 and remains connected to that terminal.
    assert [(net,box) for net,ids,box in net_gds_boxes(result,silicon_pdk)] == [
        ("__port/inverter/1/0",(0,5485,1548,5715)),
        ("__port/inverter/2/0",(1875,6045,5040,6275)),
    ]
    # Known physical dimensions catch a shared helper/writer scale error.
    # y=5600 DEF DBU at 1000 DBU/um is 5600 GDS units at 1 nm.
    assert [box for _net, _ids, box in net_gds_boxes(result,silicon_pdk)][0] == (0,5485,1548,5715)
    # Old 38f4 emitted the polygons 1000x smaller than the labels: top labels
    # sat in space and neither child I nor ZN overlapped its routed metal.
    from pijl_silicon.route import _path_geometry, _via_models
    from pijl_silicon.route.geometry import macro_geometry
    from pijl_silicon.io import lef
    library = lef.read(silicon_pdk.cell_lef_path)
    macros = {m.name: m for m in library.macros}
    geometry = macro_geometry(result.document, macros,
                              {layer.name: layer.index for layer in result.layers})
    layer_ids = {layer.name: layer for layer in silicon_pdk.gds_layers()}
    m1_id = layer_ids["m1"].key
    boxes = [(net, ids, box) for net, ids, box in net_gds_boxes(result, silicon_pdk)
             if ids == m1_id]
    def overlaps(a, b):
        return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
    from pijl_silicon.route.gds import def_dbu_to_gds
    for net in result.nets:
        net_boxes = [box for name, ids, box in boxes if name == net.name]
        for instance, pin in net.connections:
            if (instance, pin) not in geometry.pins:
                continue
            pin_boxes = [
                (def_dbu_to_gds(box[0], result.document.units_per_micron, 1e-9),
                 def_dbu_to_gds(box[1], result.document.units_per_micron, 1e-9),
                 def_dbu_to_gds(box[2], result.document.units_per_micron, 1e-9),
                 def_dbu_to_gds(box[3], result.document.units_per_micron, 1e-9))
                for layer_index, box in geometry.pins[(instance, pin)]
                if result.layers[layer_index].name == "Metal1"]
            assert any(overlaps(route_box, pin_box)
                       for route_box in net_boxes for pin_box in pin_boxes), (net.name, instance, pin)
    top = read(output).structures[-1]
    text_points = {e.first(25).values()[0].rstrip("\0"): tuple(e.xy.ravel()[:2])
                   for e in top.elements if e.kind == 12}
    for pin, net_name in (("a", "__port/inverter/1/0"), ("y", "__port/inverter/2/0")):
        x, y = text_points[pin]
        assert any(name == net_name and box[0] <= x <= box[2] and box[1] <= y <= box[3]
                   for name, ids, box in boxes), (pin, x, y)


def test_def_to_gds_uses_source_database_unit_without_float_drift():
    from pijl_silicon.route.gds import def_dbu_to_gds
    assert def_dbu_to_gds(3360, 2000, 1e-9) == 1680
    assert def_dbu_to_gds(1745, 2000, 1e-9) == 873
    assert def_dbu_to_gds(-115, 2000, 1e-9) == -58
    assert def_dbu_to_gds(115, 2000, 1e-9) == 58
    assert def_dbu_to_gds(1, 1000, 1e-9) == 1
    assert def_dbu_to_gds(1, 1000, 5e-10) == 2
    with pytest.raises(ValueError, match="positive"):
        def_dbu_to_gds(1, 0, 1e-9)


@pytest.mark.parametrize("family,cut,cut_id,text_id", [
    ("sky130", "mcon", (67, 44), (68, 16)),
    ("ihp-sg13g2", None, None, (8, 2)),
])
@slow
def test_mapped_inverter_gds_resolves_via_and_text_layers(
        tmp_path, family, cut, cut_id, text_id):
    """Real placement/route geometry reaches exact source-backed GDS layers.

    sky130's L1M1_PR via has li1, mcon and met1 shapes; mcon is not a routing
    layer and must not be indexed into RouteResult.layers.  IHP's TopVia1 is
    Magic VIA5/GDS 125:0, even though the small inverter needs no via.
    """
    import json
    from pijl_silicon.place import defout
    from pijl_silicon.place.engine import place
    from pijl_silicon.route.gds import net_gds_boxes, write_routed_gds
    from pijl_silicon.io.gds import read

    silicon_pdk = pdk.load(family)
    source = Path(__file__).parents[1] / f"designs/inverter/v2/{family}.json"
    netlist = json.loads(source.read_text(encoding="utf-8"))
    placed = defout.parse(defout.text(place(silicon_pdk, netlist)))
    result = route(placed, silicon_pdk)
    assert result.metrics["unrouted_nets"] == 0
    assert result.metrics["via_count"] == (2 if family == "sky130" else 0)

    output = tmp_path / f"{family}-mapped-inverter.gds"
    write_routed_gds(result, output, silicon_pdk)
    library = read(output)
    top = library.structures[-1]
    actual = [(element.layer, element.datatype,
               tuple(element.xy[0]) + tuple(element.xy[2]))
              for element in top.elements if element.kind == 8]
    expected = [(ids[0], ids[1], box)
                for _net, ids, box in net_gds_boxes(result, silicon_pdk)]
    assert actual == expected
    assert len(result.nets) == 2
    labels = {element.first(25).values()[0].rstrip("\0"):
              (element.layer, element.datatype)
              for element in top.elements if element.kind == 12}
    for pin in result.document.pins:
        assert labels[pin.name] == text_id
    if family == "sky130":
        # sky130A-cifin.tech: LIPIN/MET1PIN/WELLPIN use datatype 16 and
        # declare ports; datatype 5 is text only. SUBPIN is the pwell port.
        assert labels["VPWR"] == (68, 16)
        assert labels["VGND"] == (68, 16)
        assert labels["VPB"] == (64, 16)
        assert labels["VNB"] == (122, 16)
        for element in top.elements:
            if element.kind == 12:
                assert element.datatype == 16
        text_values = []
        for element in top.elements:
            if element.kind == 12:
                text_values.extend(r.text().rstrip("\0") for r in element.records
                                   if r.record_type == 25)
        assert text_values.count("VNB") == 1
        assert text_values.count("VPB") == 1

    if cut is not None:
        source_ids = {layer.name: layer.key for layer in silicon_pdk.gds_layers()}
        assert source_ids[cut] == cut_id
        expected_cuts = [box for _net, ids, box in net_gds_boxes(result, silicon_pdk)
                         if ids == cut_id]
        actual_cuts = [box for layer, datatype, box in actual
                       if (layer, datatype) == cut_id]
        assert actual_cuts == expected_cuts
        assert len(actual_cuts) == 2
    else:
        source_ids = {layer.name: layer.key for layer in silicon_pdk.gds_layers()}
        # Source: ihp-sg13g2-GDS.tech VIA5 125:0; ihp-sg13g2.tech maps the
        # Magic via5 cut to LEF TopVia1.  Never omit an unknown cut layer.
        assert source_ids["via5"] == (125, 0)
        assert source_ids["m6"] == (126, 0)
        assert source_ids["m7"] == (134, 0)


def test_gds_writer_still_rejects_unknown_cut_layer(tmp_path):
    """Do not turn an unmapped cut into None or silently discard its shape."""
    from pijl_silicon.route import RoutedNet, RouteResult, Via
    from pijl_silicon.route.gds import write_routed_gds

    layers = (
        RoutingLayer("Metal1", 0, "HORIZONTAL", 1.0, 0.0, 0.2, 0.2),
        RoutingLayer("Metal2", 1, "VERTICAL", 1.0, 0.0, 0.2, 0.2),
    )
    via = Via("V", "Metal1", "Metal2", "not-a-pdk-cut", 0, 1000)
    net = RoutedNet("n", (), (
        Point(0, 0, 0), Point(0, 1000, 0),
        Point(1, 1000, 0), Point(1, 1000, 1000),
    ), (via,))
    document = defio.parse("VERSION 5.8 ;\nDESIGN unknown_cut ;\n"
                           "UNITS DISTANCE MICRONS 1000 ;\nEND DESIGN\n")
    result = RouteResult(document, "gf180mcu", 0, (net,), layers, {
        "routed_nets": 1, "unrouted_nets": 0, "via_count": 1,
        "wirelength_dbu": 2000,
        "drc": {"ours": None, "oracle": None, "agree": None},
        "lvs": {"pass": None},
    })
    with pytest.raises(KeyError, match="no exact GDS mapping.*not-a-pdk-cut"):
        write_routed_gds(result, tmp_path / "unknown.gds", pdk.load("gf180mcu"))
    assert not (tmp_path / "unknown.gds").exists()


def test_equal_cost_astar_tie_breaks_toward_target():
    """An endpoint-aligned detour must precede an equal-cost bend first.

    This is the topology needed when a real LI terminal has no MCON track:
    the aligned via track and LI escape remain available, while spending the
    detour before the via creates an illegal non-enclosed contact beside it.
    """
    from pijl_silicon.route import ViaGeometry
    from pijl_silicon.route.grid import route_two

    layers = (
        RoutingLayer("li1", 0, "VERTICAL", 1.0, 0.0, 0.1, 0.1),
        RoutingLayer("met1", 1, "HORIZONTAL", 1.0, 0.0, 0.1, 0.1),
    )
    via = ViaGeometry("V", "li1", "met1", "cut", (("li1", (-0.1, -0.1, 0.1, 0.1)),
                                   ("met1", (-0.1, -0.1, 0.1, 0.1))))
    start, end = Point(1, 0, 0), Point(0, 2000, 1000)
    path = route_two(start, end, layers, {(0, 1): via}, 1000,
                     (-1000, -1000, 4000, 3000), {},
                     ((0, (2000, 0, 2000, 2000)),), net="n")
    assert Point(1, 2000, 0) in path
    assert path.index(Point(1, 2000, 0)) < path.index(Point(0, 2000, 0))
    assert path[0] == start and path[-1] == end


def test_unlisted_macro_power_pins_block_other_routes():
    """Implicit macro power rails are physical obstacles on real sky130 LEF."""
    placed = defio.parse("""VERSION 5.8 ;
DESIGN inverter ;
UNITS DISTANCE MICRONS 2000 ;
DIEAREA ( 0 0 ) ( 4600 5440 ) ;
COMPONENTS 1
- inverter/3 sky130_fd_sc_hd__inv_1 + PLACED ( 0 0 ) N ;
END COMPONENTS
PINS 1
- a + NET a + DIRECTION INPUT + USE SIGNAL + LAYER met1 ( -70 -70 ) ( 70 70 ) + PLACED ( 3400 2390 ) N ;
END PINS
NETS 1
- a ( PIN a ) ( inverter/3 A ) + USE SIGNAL ;
END NETS
END DESIGN
""")
    result = route(placed, pdk.load("sky130"))
    assert result.metrics["unrouted_nets"] == 0
    a = result.nets[0]
    for start, end in zip(a.points, a.points[1:]):
        if start.layer == end.layer == 1:  # met1
            lo, hi = sorted((start.y, end.y))
            # VPWR is y=4960..5920 DBU and VGND y=-480..480 DBU.
            assert not (lo < 480 and hi > -480)
            assert not (lo < 5920 and hi > 4960)
    assert any(p.layer == 1 for p in a.points)



@slow
def test_sky130_gds_uses_primitive_signal_port_spelling(tmp_path):
    """Physical wrapper ports match the installed primitive's exact case.

    Generic logical ports remain lower-case in DEF/JSON.  Only sky130's
    source-backed physical TEXT names are translated; GF180's established
    lower-case wrapper and its byte-exact GDS are not affected.  The GF180
    digest pins the separately validated logical-wrapper TEXT correction.
    """
    import hashlib
    import json
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    from pijl_silicon.route.gds import write_routed_gds
    from pijl_silicon.io.gds import read

    generic = Path(__file__).parents[1] / "designs/inverter/v1/generic.json"
    sky = pdk.load("sky130")
    placed = defio.parse(text(place(sky, json.loads(generic.read_text()))))
    result = route(placed, sky)
    assert [pin.name for pin in result.document.pins] == ["a", "y"]
    assert [(instance, pin) for net in result.nets
            for instance, pin in net.connections if instance == "PIN"] == [
                ("PIN", "a"), ("PIN", "y")]
    output = tmp_path / "sky130-inverter.gds"
    write_routed_gds(result, output, sky)
    labels = [(element.first(25).values()[0].rstrip("\0"), element.layer,
               element.first(22).values()[0])
              for element in read(output).structures[-1].elements
              if element.kind == 12]
    assert [name for name, _layer, _texttype in labels] == [
        "A", "Y", "VPWR", "VGND", "VNB", "VPB"]
    assert set(labels) == {("A", 68, 16), ("Y", 68, 16),
                           ("VPWR", 68, 16), ("VGND", 68, 16),
                           ("VNB", 122, 16), ("VPB", 64, 16)}

    gf180 = pdk.load("gf180mcu")
    gf_placed = defio.parse(text(place(gf180, json.loads(generic.read_text()))))
    gf_output = tmp_path / "gf180-inverter.gds"
    write_routed_gds(route(gf_placed, gf180), gf_output, gf180)
    assert hashlib.sha256(gf_output.read_bytes()).hexdigest() == (
        "f996b402d002ed9dfb5bc38d55a3c4fe2c82319ca576f9851c098727a9c14387")



@pytest.mark.parametrize(
    ("source", "logical_ports", "physical_ports"),
    [
        ("nand2/v2/sky130.json", ["a", "b", "y"], ["A", "B", "Y"]),
        ("inverter/v3/sky130.json", ["a", "y"], ["A", "Y"]),
    ],
)
def test_sky130_physical_wrapper_uses_placed_def_connectivity(
        source, logical_ports, physical_ports):
    """Writer-only check, independent of the currently red multi-pin routes."""
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    from pijl_silicon.route.gds import physical_port_names

    design_path = Path(__file__).parents[1] / "designs" / source
    design = json.loads(design_path.read_text())
    process = pdk.load("sky130")
    placed = defio.parse(text(place(process, design, seed=0)))
    assert [pin.name for pin in placed.pins] == logical_ports
    names = physical_port_names(placed, process.name)
    assert [names[pin] for pin in logical_ports] == physical_ports
    # This mapping is only for physical TEXT: no mutation of the placed DEF.
    assert [pin.name for pin in placed.pins] == logical_ports


def test_physical_wrapper_rejects_shared_primitive_port_names():
    """Distinct logical outputs must not become one physical port name."""
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import dumps
    from pijl_silicon.route.gds import physical_port_names

    design_path = Path(__file__).parents[1] / "designs/half_adder/v3/sky130.json"
    design = json.loads(design_path.read_text())
    process = pdk.load("sky130")
    placed = defio.parse(dumps(place(process, design, seed=0)))
    with pytest.raises(ValueError, match="physical top port 'X' is shared"):
        physical_port_names(placed, process.name)

def test_same_net_via_pads_are_path_geometry_not_invisible():
    """A later stacked via must clear an earlier via on its own path."""
    from pijl_silicon.route import ViaGeometry
    layers = (RoutingLayer("li1", 0, "VERTICAL", 4.6, 2.3, 0.17, 0.17),
              RoutingLayer("met1", 1, "HORIZONTAL", 3.4, 1.7, 0.14, 0.14),
              RoutingLayer("met2", 2, "VERTICAL", 4.6, 2.3, 0.14, 0.15))
    vias = {
        (0, 1): ViaGeometry("mcon", "li1", "met1", "mcon", (
            ("li1", (-0.085, -0.085, 0.085, 0.085)),
            ("met1", (-0.145, -0.115, 0.145, 0.115)),
            ("mcon", (-0.085, -0.085, 0.085, 0.085)))),
        (1, 2): ViaGeometry("via", "met1", "met2", "via", (
            ("met1", (-0.16, -0.13, 0.16, 0.13)),
            ("met2", (-0.13, -0.16, 0.13, 0.16)),
            ("via", (-0.075, -0.075, 0.075, 0.075)))),
    }
    start = Point(0, 390, 2150)
    end = Point(2, 460, 3060)
    path = route_two(start, end, layers, vias, 1000, (0, 0, 5520, 32640),
                     {}, net="signal")
    # The direct 70-DBU jog places disjoint met1 via pads only 80 DBU apart.
    assert path != [start, Point(1, 390, 2150), Point(1, 460, 2150),
                    Point(1, 460, 3060), end]


def test_same_net_terminal_shadow_does_not_block_its_own_access():
    """A one-DBU connection site must not fence off its own outgoing wire."""
    layers = (RoutingLayer("met1", 0, "HORIZONTAL", 1.0, 0.0, 0.1, 0.1),)
    start = Point(0, 0, 500)
    end = Point(0, 1000, 500)
    left = (0, 500, 1, 501)
    right = (1000, 500, 1001, 501)
    blockers = {0: [RouteBox(*left, "signal"), RouteBox(*right, "signal")]}
    path = route_two(start, end, layers, {}, 100, (0, 0, 2000, 2000),
                     blockers, [(0, left), (0, right)], net="signal")
    assert path[0] == start and path[-1] == end
    assert len(path) >= 2


def test_same_net_filter_keeps_foreign_pin_spacing_intact():
    layers = (RoutingLayer("met1", 0, "HORIZONTAL", 1.0, 0.0, 0.1, 0.1),)
    start = Point(0, 0, 500)
    end = Point(0, 1000, 500)
    left = (0, 500, 1, 501)
    right = (1000, 500, 1001, 501)
    # This full-width foreign pin leaves no legal same-layer crossing.  Own-net
    # filtering must never turn it into an exempt connection-site corridor.
    foreign = (0, 450, 2000, 550)
    blockers = {0: [RouteBox(*left, "signal"), RouteBox(*right, "signal"),
                     RouteBox(*foreign, "other")]}
    with pytest.raises(ValueError, match="no obstruction-free route"):
        route_two(start, end, layers, {}, 100, (0, 0, 2000, 2000),
                  blockers, [(0, left), (0, right)], net="signal")



def test_terminal_access_via_notch_uses_terminal_aligned_bend():
    """The first via must not make a concave notch with terminal access."""
    from pijl_silicon.route import ViaGeometry
    layers = (RoutingLayer("li1", 0, "VERTICAL", .46, .23, .17, .17),
              RoutingLayer("met1", 1, "HORIZONTAL", .34, .17, .14, .14))
    via = ViaGeometry("mcon", "li1", "met1", "mcon", (
        ("li1", (-.085, -.085, .085, .085)),
        ("met1", (-.145, -.115, .145, .115)),
        ("mcon", (-.085, -.085, .085, .085))))
    start, end = Point(1, 7360, 8740), Point(0, 2690, 9390)
    path = route_two(start, end, layers, {(0, 1): via}, 2000,
                     (0, 0, 10000, 12000), {},
                     ((1, (7290, 8670, 7430, 8810)),), net="y")
    # Preserve the terminal point but put the via-to-terminal leg on the via
    # track, avoiding the 75-DBU notch of a bend-first terminal escape.
    via_point = Point(1, 3220, 9180)
    aligned = Point(1, 7360, 9180)
    assert via_point in path and aligned in path
    assert path[path.index(aligned) + 1] == via_point
    assert path[0] == start and path[-1] == end



def test_collinear_terminal_track_does_not_hide_via_notch_repair():
    """The real sky130 route's 8840 track must not preserve a met1 notch."""
    from pijl_silicon.route import ViaGeometry
    layers = (RoutingLayer("li1", 0, "VERTICAL", .46, .23, .17, .17),
              RoutingLayer("met1", 1, "HORIZONTAL", .34, .17, .14, .14))
    via = ViaGeometry("mcon", "li1", "met1", "mcon", (
        ("li1", (-.085, -.085, .085, .085)),
        ("met1", (-.145, -.115, .145, .115)),
        ("mcon", (-.085, -.085, .085, .085))))
    # The target rectangle supplies the exact real LI terminal access.  Its
    # track choice reproduces start, bend, redundant track, via on current
    # sky130 LEF data without depending on the placement implementation.
    start, end = Point(1, 7360, 8740), Point(0, 2690, 9390)
    path = route_two(start, end, layers, {(0, 1): via}, 2000,
                     (0, 0, 10000, 12000), {},
                     ((0, (2520, 8840, 2860, 9560)),
                      (1, (7290, 8670, 7430, 8810))), net="y")
    terminal, aligned, contact = (Point(1, 7360, 8740),
                                  Point(1, 7360, 9180),
                                  Point(1, 3220, 9180))
    assert path[:3] == [terminal, aligned, contact]
    assert Point(1, 3220, 8740) not in path
    assert Point(1, 3220, 8840) not in path
    assert path[-1] == end


@slow
@pytest.mark.parametrize("version", ["v1", "v2"])
def test_gf180_half_adder_default_negotiates_constrained_terminal_nets(version: str):
    """Default hard-first fallback routes every signal and real supply net."""
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    process = pdk.load("gf180mcu")
    design_name = "generic" if version == "v1" else "gf180mcu"
    design = json.loads((Path(__file__).parents[1] /
                         f"designs/half_adder/{version}/{design_name}.json").read_text())
    placed = defio.parse(text(place(process, design, seed=0)))
    signal_names = {net.name for net in placed.nets}
    assert signal_names == {
        "__port/half_adder/1/0", "__port/half_adder/2/0",
        "__port/half_adder/3/0", "__port/half_adder/4/0"}
    with pytest.raises(RouteError, match="cannot reach"):
        from pijl_silicon.route import _route_hard
        _route_hard(placed, process, seed=0)

    routed = route(placed, process, seed=0)

    supply_names = {"VDD", "VSS"}
    assert routed.metrics["routed_nets"] == len(signal_names) + len(supply_names)
    assert routed.metrics["unrouted_nets"] == 0
    assert routed.metrics["routing_algorithm"] == "pathfinder-negotiated-v1"
    assert routed.metrics["wirelength_dbu"] == 188800
    assert routed.metrics["via_count"] == 2
    assert [entry["overuse"] for entry in routed.metrics["negotiation_history"]] == [24, 16, 0]
    assert {net.name for net in routed.nets} == signal_names | supply_names
    for net in routed.nets:
        assert len(net.points) >= 2


@slow
def test_real_gf180mcu_nand2_seed_zero_retries_constrained_order():
    """An unreachable DEF-order route retries without weakening blockers."""
    from pijl_silicon.place import place
    from pijl_silicon.route import route

    silicon_pdk = pdk.load("gf180mcu")
    design = json.loads((Path(__file__).parents[1] / "designs/nand2/v2/gf180mcu.json").read_text())
    placed = place(silicon_pdk, design, seed=0, iterations=0)
    with pytest.raises(RouteError, match="cannot reach"):
        # This is the exact old strategy, retained as a negative control.
        from pijl_silicon.route import _route_once
        _route_once(placed.def_document(), silicon_pdk, seed=0)
    result = route(placed.def_document(), silicon_pdk, seed=0)
    assert result.metrics["routed_nets"] == 3
    assert result.metrics["unrouted_nets"] == 0
    assert [net.name for net in result.nets] == [
        "__port/nand2/2/0", "__port/nand2/1/0", "__port/nand2/3/0"]
    assert {net.name for net in result.nets} == {net.name for net in placed.def_document().nets}


@slow
def test_sky130_point_layers_survive_json_def_and_gds(tmp_path):
    """LEF indices are not positional indices into reversed display order."""
    from pijl_silicon.place import place
    from pijl_silicon.route.gds import write_routed_gds

    silicon_pdk = pdk.load("sky130")
    design = json.loads((Path(__file__).parents[1] /
                         "designs/inverter/v2/sky130.json").read_text())
    placed = place(silicon_pdk, design, seed=0, iterations=0)
    result = route(placed.def_document(), silicon_pdk, seed=0)
    names = {layer.index: layer.name for layer in result.layers}
    assert names[0] == "li1" and names[1] == "met1"
    report = json.loads(result.json())
    assert report["layers"][0]["name"] == "li1"
    for net, emitted in zip(result.nets, report["nets"]):
        assert [point["layer"] for point in emitted["points"]] == [
            names[point.layer] for point in net.points]
    assert result.nets[0].points[0].layer == 1
    assert report["nets"][0]["points"][0]["layer"] == "met1"
    assert report["nets"][0]["points"][-1]["layer"] == "li1"

    output = tmp_path / "inverter.def"
    route_file(placed.def_document(), silicon_pdk, seed=0, def_output=output)
    text = output.read_text()
    assert "+ ROUTED met1 ( * * ) ( 1380 * )" in text
    assert "+ NEW li1 ( * * )" in text
    assert defio.dumps(defio.parse(defio.dumps(defio.read(output)))) == defio.dumps(defio.read(output))

    gds = tmp_path / "inverter.gds"
    again = tmp_path / "again.gds"
    write_routed_gds(result, gds, silicon_pdk)
    write_routed_gds(route(placed.def_document(), silicon_pdk, seed=0), again, silicon_pdk)
    assert gds.read_bytes() == again.read_bytes()


def test_layer_index_lookup_uses_declared_indices_not_tuple_position():
    from pijl_silicon.route import layer_by_index
    layers = (RoutingLayer("met1", 1, "HORIZONTAL", 1, 0, 1, 1),
              RoutingLayer("li1", 0, "VERTICAL", 1, 0, 1, 1))
    assert layer_by_index(layers, 0).name == "li1"
    assert layer_by_index(layers, 1).name == "met1"
    with pytest.raises(RouteError, match="unknown routing layer index 2"):
        layer_by_index(layers, 2)


@slow
def test_gf180_gds_uses_logical_top_ports_and_preserves_child_names(tmp_path):
    """Top TEXT follows logical a/b/y DEF ports; installed child pins stay A1/A2/ZN."""
    from pijl_silicon.place import place
    from pijl_silicon.route.gds import physical_port_names, write_routed_gds
    from pijl_silicon.io.gds import read

    process = pdk.load("gf180mcu")
    design = json.loads((Path(__file__).parents[1] /
                         "designs/nand2/v2/gf180mcu.json").read_text())
    placed = place(process, design, seed=23, iterations=0).def_document()
    assert [pin.name for pin in placed.pins] == ["a", "b", "y"]
    # No primitive-to-top renaming applies to the GF180 logical wrapper.
    assert physical_port_names(placed, process.name) == {}
    assert [pin.name for pin in placed.pins] == ["a", "b", "y"]
    result = route(placed, process, seed=23)
    output = tmp_path / "gf180-nand2.gds"
    write_routed_gds(result, output, process)
    library = read(output)
    labels = [(element.first(25).values()[0].rstrip("\0"), element.layer,
               element.first(22).values()[0])
              for element in library.structures[-1].elements
              if element.kind == 12]
    assert [name for name, _layer, _texttype in labels] == [
        "a", "b", "y", "VDD", "VSS", "VNW", "VPW"]
    assert set(labels) == {("a", 34, 10), ("b", 34, 10),
                           ("y", 34, 10), ("VDD", 34, 10),
                           ("VSS", 34, 10), ("VNW", 21, 10),
                           ("VPW", 204, 10)}
    child = library.structure("gf180mcu_fd_sc_mcu7t5v0__nand2_1")
    child_text = {element.first(25).values()[0].rstrip("\0")
                  for element in child.elements if element.kind == 12}
    assert {"A1", "A2", "ZN"}.issubset(child_text)


@pytest.mark.parametrize("family,version", [
    ("gf180mcu", "v2/gf180mcu.json"),
    ("sky130", "v3/sky130.json"),
    ("ihp-sg13g2", "v3/ihp-sg13g2.json"),
])
def test_seed_rotated_path_root_is_first_reported_terminal(family, version):
    from pijl_silicon.place import place
    from pijl_silicon.route import _top_pin_geometry
    silicon_pdk = pdk.load(family)
    design = json.loads((Path(__file__).parents[1] / "designs" / "nand2" / version).read_text())
    placed = place(silicon_pdk, design, seed=23, iterations=0).def_document()
    result = route(placed, silicon_pdk, seed=23)
    for net in result.nets:
        if net.connections[0][0] == "PIN":
            pin = next(pin for pin in result.document.pins
                       if pin.name == net.connections[0][1])
            point, _rect = _top_pin_geometry(
                pin, result.layers, result.document.units_per_micron)
            assert net.points[0] == point


def test_gf180_nand2_seeded_path_root_strict_gds_rc():
    """Seeded component roots remain the reported root through GDS extraction."""
    from pijl_silicon.place import place
    from pijl_silicon.route.gds import write_routed_gds
    from pijl_silicon.extract.rc import extract_routed_rc
    silicon_pdk = pdk.load("gf180mcu")
    design = json.loads((Path(__file__).parents[1] / "designs/nand2/v2/gf180mcu.json").read_text())
    placed = place(silicon_pdk, design, seed=23, iterations=0, placer="anneal").def_document()
    result = route(placed, silicon_pdk, seed=23)
    net = next(net for net in result.nets if net.name == "__port/nand2/1/0")
    assert net.connections[0] == ("nand2/4", "A1")
    assert net.points[0] == Point(0, 4415, 11200)
    assert ("PIN", "a") in net.connections
    write_routed_gds(result, Path("/tmp/pijl-route-root-gf180-nand2.gds"), silicon_pdk)
    report = extract_routed_rc(
        result, Path("/tmp/pijl-route-root-gf180-nand2.gds"), silicon_pdk)
    assert {net["name"] for net in report["nets"]} == {"__port/nand2/1/0", "__port/nand2/2/0", "__port/nand2/3/0", "VDD", "VSS"}



@slow
def test_gf180_nand2_routed_m1_reaches_real_a1_a2_pin_rectangles():
    """Route metrics cannot hide a disconnected real terminal.

    The GDS emitted by the same route must contain positive-area M1 overlap
    with each real LEF terminal rectangle.  This distinguishes physical route
    connectivity from an extractor's separate child-label binding guard.
    """
    from pijl_silicon.place import place
    from pijl_silicon.route import _macro_geometry, _path_geometry, _via_models
    from pijl_silicon.route.gds import net_gds_boxes, write_routed_gds
    from pijl_silicon.route.geometry import macro_geometry
    from pijl_silicon.io.gds import read

    silicon_pdk = pdk.load("gf180mcu")
    design = json.loads(Path("designs/nand2/v2/gf180mcu.json").read_text())
    placed = place(silicon_pdk, design, seed=23, iterations=0, placer="anneal").def_document()
    result = route(placed, silicon_pdk, seed=23)
    geometry = macro_geometry(result.document, _macro_geometry(silicon_pdk),
                              {layer.name: layer.index for layer in result.layers})
    by_name = {net.name: net for net in result.nets}
    expected = {
        "A1": ((3600, 10720, 5230, 11480), (3600, 8950, 4330, 10720)),
        "A2": ((2390, 9960, 3120, 12220),),
    }
    for pin, boxes in expected.items():
        terminals = geometry.pins[("nand2/4", pin)]
        assert tuple(box for layer, box in terminals if layer == 0) == boxes
        net = by_name[f"__port/nand2/{1 if pin == 'A1' else 2}/0"]
        assert net.connections[0] == ("nand2/4", pin)
        metal = [box.box for box in _path_geometry(
            net, result.layers, _via_models(silicon_pdk, result.layers),
            result.document.units_per_micron, result.document.die_area)
            if box.layer == 0]
        assert any(
            min(wire[2], terminal[2]) - max(wire[0], terminal[0]) > 0
            and min(wire[3], terminal[3]) - max(wire[1], terminal[1]) > 0
            for wire in metal for terminal in boxes), pin

    output = Path("/tmp/pijl-route-gf180-nand2-pin-access.gds")
    write_routed_gds(result, output, silicon_pdk)
    gds_m1 = [box for _name, layer, box in net_gds_boxes(result, silicon_pdk)
              if layer == (34, 0)]
    layout = read(output)
    # The rectangle-to-GDS conversion uses one exact scale, and both top-level
    # port texts attach to M1 in the same artifact used for physical checks.
    for box in gds_m1:
        assert box[2] > box[0] and box[3] > box[1]
    top = layout.structure(result.document.design)
    texts = [element for element in top.elements if element.kind == 12]
    assert {"a", "b"}.issubset(
        {element.first(25).values()[0].rstrip("\0") for element in texts})
    assert not {"A1", "A2"}.intersection(
        element.first(25).values()[0].rstrip("\0") for element in texts)

@slow
def test_gf180_full_adder_seed23_prefix_does_not_block_earlier_input():
    """A later input must not wall off the earlier input on a real two-net row.

    This is a focused reproduction of the inherited full_adder seed-23
    ``__port/full_adder/2/0 cannot reach ('full_adder/6/5','A2')`` failure:
    limiting the same placed DEF to just its first two nets already fails the
    first input ``PIN a``.  Deterministic multi-net escape/rip-up must
    preserve both physical signals plus the real VDD/VSS supply terminals.
    """
    from pijl_silicon.place import place

    silicon_pdk = pdk.load("gf180mcu")
    design = json.loads((Path("designs") / "full_adder/v2/gf180mcu.json").read_text())
    placed = place(silicon_pdk, design, seed=23, iterations=0).def_document()
    nets = placed.section("NETS")
    assert [net.name for net in placed.nets][:2] == [
        "__port/full_adder/1/0", "__port/full_adder/2/0"]
    nets.statements[:] = [net.statement for net in placed.nets[:2]]
    result = route(placed, silicon_pdk, seed=23)
    assert result.metrics["unrouted_nets"] == 0
    assert result.metrics["routed_nets"] == 4
    assert {net.name for net in result.nets} == {
        "__port/full_adder/1/0", "__port/full_adder/2/0", "VDD", "VSS"}
    assert [entry["overuse"] for entry in result.metrics["negotiation_history"]] == [32, 20, 28, 8, 0]


def test_negotiated_costs_apply_only_to_explicit_soft_route_geometry():
    """Congestion search prices old wires, never hard foreign obstacles."""
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class SoftBox:
        x0: int
        y0: int
        x1: int
        y1: int
        net: str = "old"
        soft: bool = True

        @property
        def box(self):
            return (self.x0, self.y0, self.x1, self.y1)

    layer = RoutingLayer("m1", 0, "HORIZONTAL", 1, 0, .2, .1)
    start, end = Point(0, 0, 1000), Point(0, 3000, 1000)
    obstacle = SoftBox(1200, -100, 1800, 2100)
    blockers = {0: [obstacle]}
    die = (0, 0, 3000, 3000)
    detour = route_two(start, end, (layer,), {}, 1000, die, blockers)
    assert any(point.y == 3000 for point in detour)
    path = route_two(start, end, (layer,), {}, 1000, die, blockers,
                     soft_costs={(0, obstacle.box): 10000})
    assert path[0] == start and path[-1] == end
    assert any(point.y > 2000 for point in path)
    # Supplying a cost map does not make ordinary geometry soft.
    hard = RouteBox(1200, -1000, 1800, 4000, "old")
    with pytest.raises(ValueError, match="no obstruction-free route"):
        route_two(start, end, (layer,), {}, 1000, die, {0: [hard]},
                  soft_costs={(0, hard.box): 10000})

@slow
def test_gf180_full_adder_seed23_complete_design_routes_after_joint_prefix():
    """The two-net escape also preserves every later real net in the design."""
    from pijl_silicon.place import place

    silicon_pdk = pdk.load("gf180mcu")
    design = json.loads((Path("designs") / "full_adder/v2/gf180mcu.json").read_text())
    placed = place(silicon_pdk, design, seed=23, iterations=0).def_document()
    assert len(placed.nets) == 8
    signal_names = {net.name for net in placed.nets}
    assert signal_names == {
        "__port/full_adder/1/0", "__port/full_adder/2/0",
        "__port/full_adder/3/0", "__port/full_adder/4/0",
        "__port/full_adder/5/0", "__port/full_adder/6/3/0",
        "__port/full_adder/6/4/0", "__port/full_adder/7/4/0"}
    result = route(placed, silicon_pdk, seed=23)
    assert result.metrics["routed_nets"] == len(signal_names) + 2
    assert result.metrics["unrouted_nets"] == 0
    assert len(result.nets) == len(signal_names) + 2
    assert result.metrics["routing_algorithm"] == "pathfinder-negotiated-v1"
    assert [entry["overuse"] for entry in result.metrics["negotiation_history"]] == [
        148, 156, 196, 176, 40, 56, 44, 40, 28, 16, 16, 16, 0]
    assert {net.name for net in result.nets} == signal_names | {"VDD", "VSS"}
    assert all(len(net.points) >= 2 for net in result.nets)

def test_gds_reflected_sref_uses_unsigned_strans_flags():
    """GDS bit 15 is an unsigned reflection flag, not a signed integer."""
    from pijl_silicon.io import gds as io
    from pijl_silicon.route.gds import sref

    reflected = sref("cell", 0, 0, "FN")
    assert reflected.first(io.STRANS).values()[0] == 32768
    assert sref("cell", 0, 0, "N").first(io.STRANS) is None


def test_pathfinder_history_survives_detailed_segment_refragmentation():
    from pijl_silicon.route.negotiate import inherited_history, resource_key

    layers = (RoutingLayer("Metal1", 0, "HORIZONTAL", 0.28, 0, 0.14, 0.24),)
    old = resource_key(0, "metal1", (1000, 0, 2000, 140))
    # The next iteration may merge/split this exact physical wire.  History
    # must attach to its physical resource, not to the old rectangle identity.
    merged = RouteBox(0, 0, 3000, 140, "n", 0, "metal1")
    disjoint = RouteBox(5000, 0, 6000, 140, "n", 0, "metal1")
    assert inherited_history(merged, layers, 1000, {old: 3}) == 3
    assert inherited_history(disjoint, layers, 1000, {old: 3}) == 0


def test_pathfinder_history_present_cost_and_overuse_are_deterministic():
    from pijl_silicon.route.negotiate import (
        Shape, history_update, overuse, resource_key,
    )
    key_a = resource_key(0, None, (0, 0, 100, 10))
    key_b = resource_key(0, None, (20, 0, 120, 10))
    shapes = [Shape(key_b, "b", 0), Shape(key_a, "a", 0)]
    counts, pairs = overuse(shapes)
    assert len(pairs) == 1
    assert counts == {key_a: 1, key_b: 1}
    assert history_update({}, counts) == {key_a: 1, key_b: 1}
    assert history_update({key_a: 2}, counts) == {key_a: 3, key_b: 1}
    # (base + history) * (1 + present), evaluated independently per use.
    assert (1 + 3) * (1 + 2) == 12


def test_pathfinder_prices_only_soft_geometry():
    hard = RouteBox(2000, 0, 3000, 100, None, 0)
    soft = RouteBox(2000, 0, 3000, 100, "other", 0,
                    history=2, present=3, soft=True)
    args = ((0, 0, 0), (0, 4000, 0),
            [RoutingLayer("Metal1", 0, "HORIZONTAL", 0.28, 0, 0.14, 0.24)],
            {}, 1000, (0, -1000, 10000, 1000))
    hard_path = route_two(*args, [hard], negotiated=True)
    low = RouteBox(2000, 0, 3000, 100, "other", 0,
                   history=0, present=0, soft=True)
    low_path = route_two(*args, [low], negotiated=True)
    high_path = route_two(*args, [soft], negotiated=True)
    def crosses(path):
        return any(a.y == b.y == 0 and min(a.x, b.x) < 3000
                   and max(a.x, b.x) > 2000
                   for a, b in zip(path, path[1:]))
    assert crosses(low_path)
    assert not crosses(high_path)
    assert high_path == hard_path


@slow
def test_forced_negotiated_real_slice_has_zero_overuse_and_hard_replay():
    placed = defio.parse(GF180_PLACED)
    first = route(placed, pdk.load("gf180mcu"), negotiated=True,
                  negotiated_force=True, negotiated_iterations=2)
    second = route(placed, pdk.load("gf180mcu"), negotiated=True,
                   negotiated_force=True, negotiated_iterations=2)
    assert first.json() == second.json()
    # Physical hierarchical VDD/VSS ports became explicit nets in 8c980894;
    # retain the original signal-net assertion alongside the real supplies.
    assert first.metrics["routed_nets"] == 3
    assert first.metrics["unrouted_nets"] == 0
    assert {net.name for net in first.nets} == {"n1", "VDD", "VSS"}
    assert first.metrics["routing_algorithm"] == "pathfinder-negotiated-v1"
    assert first.metrics["negotiation_history"] == [
        {"iteration": 1, "overuse": 0, "conflict_pairs": 0,
         "resource_overuse": 0, "history_resources": 0,
         "physical_history_resources": 0, "history_factor": 3.0,
         "present_factor": 1.0}
    ]
    assert defio.dumps(defio.parse(defio.dumps(first.document))) == defio.dumps(first.document)


def test_grid_exact_spatial_index_preserves_remote_terminal_and_soft_rules():
    """Caching never extends terminal access or hardens negotiable geometry."""
    layer = RoutingLayer("Metal1", 0, "HORIZONTAL", 1.0, 0.0, 0.2, 0.2)
    terminal = (0, 400, 100, 600)
    foreign = (1000, 400, 1100, 600)
    with pytest.raises(ValueError, match="no obstruction-free route"):
        route_two(Point(0, 0, 500), Point(0, 2000, 500), (layer,), {}, 1000,
                  (0, 400, 2000, 600), {0: [foreign]}, [(0, terminal)])
    low = RouteBox(2000, 0, 3000, 100, "other", 0,
                   history=0, present=0, soft=True)
    high = RouteBox(2000, 0, 3000, 100, "other", 0,
                    history=2, present=3, soft=True)
    args = ((0, 0, 0), (0, 4000, 0), (layer,), {}, 1000,
            (0, -1000, 10000, 1000))
    low_path = route_two(*args, [low], negotiated=True)
    high_path = route_two(*args, [high], negotiated=True)
    assert any(point.y == 0 for point in low_path)
    assert all(point.y != 0 for point in high_path[1:-1])


def test_grid_clearance_fast_paths_preserve_exact_geometry_predicates():
    """Empty-terminal and no-prior-via cases keep the original semantics."""
    from pijl_silicon.route.grid import _ObstacleIndex

    # The terminal-free partition is the complete candidate, not an empty set.
    # In particular, its obstacle/spacing query must still reject this edge.
    layer = RoutingLayer("Metal1", 0, "HORIZONTAL", 1.0, 0.0, 0.2, 0.2)
    foreign = RouteBox(1000, 400, 1100, 600, "other", 0)
    with pytest.raises(ValueError, match="no obstruction-free route"):
        route_two(Point(0, 0, 500), Point(0, 2000, 500), (layer,), {}, 1000,
                  (0, 400, 2000, 600), {0: [foreign]})

    # Index traversal remains exact at strict-X-overlap boundaries.
    obstacles = [RouteBox(0, 0, 10, 10, "a", 0),
                 RouteBox(20, 0, 30, 10, "b", 0),
                 RouteBox(40, 0, 50, 10, "c", 0)]
    index = _ObstacleIndex(obstacles)
    assert index.candidates(10, 20) == []
    assert index.candidates(9, 21) == obstacles[:2]


def test_grid_2d_candidate_index_matches_exact_spatial_filter():
    """Bucket lookup preserves strict X/Y relevance and stable X ordering."""
    from pijl_silicon.route.grid import _ObstacleIndex

    # Different X/Y extents, duplicate coordinates, negative DBU and a large
    # spanning rectangle exercise bucket insertion and duplicate suppression.
    obstacles = [
        RouteBox(-30, -20, -10, 20, "west", 0),
        RouteBox(0, 0, 10, 10, "origin-a", 0),
        RouteBox(0, 0, 10, 10, "origin-b", 0),
        RouteBox(12, 0, 18, 10, "touch-left", 0),
        RouteBox(40, 40, 50, 50, "remote", 0),
        RouteBox(-100, -100, 100, 100, "span", 0),
        RouteBox(20, 11, 30, 30, "above", 0),
        RouteBox(20, -30, 30, -11, "below", 0),
    ]
    index = _ObstacleIndex(obstacles)
    queries = [
        (-40, 40, -40, 40),
        (10, 12, 0, 10),
        (9, 13, -1, 11),
        (20, 30, 10, 11),
        (20, 30, 11, 12),
        (20, 30, -12, -11),
        (20, 30, -10, -9),
        (60, 70, 60, 70),
    ]
    for lo, hi, ylo, yhi in queries:
        expected = [obstacle for obstacle in index.candidates(lo, hi)
                    if obstacle.y0 < yhi and obstacle.y1 > ylo]
        assert index.candidates_2d(lo, hi, ylo, yhi) == expected

    # Every 2D result is exactly the old X-index result with the additional
    # strict-Y relevance window applied, never a reordered approximation.
    for lo, hi, ylo, yhi in queries:
        expected = [obstacle for obstacle in index.candidates(lo, hi)
                    if obstacle.y0 < yhi and obstacle.y1 > ylo]
        assert index.candidates_2d(lo, hi, ylo, yhi) == expected

# The accelerated query uses the same stable X ordering as ``candidates``;
# compare against that canonical order rather than construction order.
def test_grid_2d_candidate_index_uses_stable_x_order():
    from pijl_silicon.route.grid import _ObstacleIndex
    obstacles = [RouteBox(-30, -20, -10, 20, "west", 0),
                 RouteBox(0, 0, 10, 10, "origin-a", 0),
                 RouteBox(0, 0, 10, 10, "origin-b", 0),
                 RouteBox(12, 0, 18, 10, "touch-left", 0),
                 RouteBox(40, 40, 50, 50, "remote", 0),
                 RouteBox(-100, -100, 100, 100, "span", 0),
                 RouteBox(20, 11, 30, 30, "above", 0),
                 RouteBox(20, -30, 30, -11, "below", 0)]
    index = _ObstacleIndex(obstacles)
    assert index.candidates_2d(-40, 40, -40, 40) == [
        obstacles[5], obstacles[0], obstacles[1], obstacles[2],
        obstacles[3], obstacles[6], obstacles[7]]


def test_grid_2d_candidate_long_edge_matches_segment_tree_with_tuples():
    """The bounded long-edge path is exact and retains generic box support."""
    from pijl_silicon.route.grid import _ObstacleIndex

    obstacles = [
        (-100, -20, -90, 90),
        (-30, -20, -10, 20),
        (0, 0, 10, 10),
        (0, 0, 10, 10),
        (12, 0, 18, 10),
        (40, 40, 50, 50),
        (-100, -100, 100, 100),
        (20, 11, 30, 30),
        (20, -30, 30, -11),
    ]
    index = _ObstacleIndex(obstacles)
    # The query spans more uniform buckets than there are candidates before
    # HI, selecting the segment-tree path.  Compare to the canonical X query
    # rather than merely checking membership or construction order.
    for query in [(-200, 200, -200, 200), (-200, 200, 11, 12),
                  (-200, 200, -12, -11), (-200, 200, 50, 60)]:
        lo, hi, ylo, yhi = query
        expected = [obstacle for obstacle in index.candidates(lo, hi)
                    if obstacle[1] < yhi and obstacle[3] > ylo]
        assert index.candidates_2d(*query) == expected


def test_negotiated_shared_static_index_is_reused_across_nets():
    """Different nets share the immutable LEF index and exact clearance."""
    from pijl_silicon.route.grid import _ObstacleIndex, _clear_with_shared_static

    static = RouteBox(1000, 400, 1100, 600)
    shared = _ObstacleIndex((static,))
    a, b = {}, {}
    cache = {"static_blockers": {0: (static,)},
             "terminal_blockers": {"a": {}, "b": {0: ()}},
             "shared_indices": {0: shared}, "a": a, "b": b}
    a[0, "net"] = "a"
    b[0, "net"] = "b"
    calls = []
    def clear_static(layer, geometry, terminals, **kwargs):
        calls.append((layer, geometry, terminals, kwargs))
        return ((), 0)
    reference = ((), 0)
    args = (0, (500, 450, 900, 550), ())
    assert _clear_with_shared_static(*args, (*args, "a"), cache, 0.2, clear_static, {}, {}, True, None) == reference
    assert _clear_with_shared_static(*args, (*args, "b"), cache, 0.2, clear_static, {}, {}, True, None) == reference
    assert cache["shared_indices"][0] is shared
    assert cache["static_blockers"][0] == (static,)
    assert len(calls) == 3
    assert calls[0][2] == calls[1][2] == ()


def test_negotiated_shared_static_cache_preserves_dynamic_soft_costs():
    """LEF clearance reuse never reuses routed-net history/present results."""
    layer = RoutingLayer("Metal1", 0, "HORIZONTAL", 0.28, 0, 0.14, 0.24)
    hard = RouteBox(6000, 2000, 6400, 3000, None, 0)
    low = RouteBox(2000, 0, 3000, 100, "other", 0,
                   history=0, present=0, soft=True)
    high = RouteBox(2000, 0, 3000, 100, "other", 0,
                    history=2, present=3, soft=True)
    args = ((0, 0, 0), (0, 10000, 0), (layer,), {}, 1000,
            (0, -1000, 12000, 5000))
    cache = {"blockers": (hard,), "indices": None, "clear": {}}
    low_cached = route_two(*args, [hard, low], negotiated=True, _cache=cache)
    # Production resets the combined work predicates at each net boundary;
    # static ownerless clearance remains shared for the whole iteration.
    cache["work"] = {}
    high_cached = route_two(*args, [hard, high], negotiated=True, _cache=cache)
    assert low_cached == route_two(*args, [hard, low], negotiated=True)
    assert high_cached == route_two(*args, [hard, high], negotiated=True)
    assert low_cached != high_cached
    assert cache["clear"]
    # A cached static conflict stays a hard conflict even without soft shapes.
    blocked = RouteBox(2000, -1000, 3000, 5000, None, 0)
    cache = {"blockers": (blocked,), "indices": None, "clear": {}}
    with pytest.raises(ValueError, match="no obstruction-free route"):
        route_two(*args, [blocked], negotiated=True, _cache=cache)
    with pytest.raises(ValueError, match="no obstruction-free route"):
        route_two(*args, [blocked], negotiated=True, _cache=cache)


@slow
def test_gf180_explicit_supplies_have_real_paths_and_round_trip():
    result = route(defio.parse(GF180_PLACED), pdk.load("gf180mcu"), seed=23)
    assert {net.name for net in result.nets} == {"n1", "VDD", "VSS"}
    for name, use in (("VDD", "POWER"), ("VSS", "GROUND")):
        net = next(net for net in result.nets if net.name == name)
        assert len(net.points) >= 2
        assert set(net.connections) == {
            ("PIN", name), ("u1", name), ("u2", name)}
        document_net = next(net for net in result.document.nets if net.name == name)
        assert use in defio.DEFDocument._words(document_net.statement)
        assert document_net.routed_layers == ["Metal1"]
        pin = next(pin for pin in result.document.pins if pin.name == name)
        assert pin.value("USE") == use
        assert pin.value("NET") == name
    reread = defio.parse(defio.dumps(result.document))
    assert {net.name for net in reread.nets} == {"n1", "VDD", "VSS"}


@slow
def test_explicit_supplies_add_real_ports_and_fail_on_preserved_short():
    from pijl_silicon.route import _macro_geometry, _layer_models
    from pijl_silicon.route.supplies import explicit_supply_nets
    process = pdk.load("gf180mcu")
    placed = defio.parse(GF180_PLACED)
    layers = _layer_models(process)
    document = explicit_supply_nets(placed, _macro_geometry(process), layers)
    nets = {net.name: net for net in document.nets}
    assert "POWER" in defio.DEFDocument._words(nets["VDD"].statement)
    assert "GROUND" in defio.DEFDocument._words(nets["VSS"].statement)
    assert set(nets["VDD"].connections) == {("PIN", "VDD"), ("u1", "VDD"), ("u2", "VDD")}
    assert set(nets["VSS"].connections) == {("PIN", "VSS"), ("u1", "VSS"), ("u2", "VSS")}
    assert defio.parse(defio.dumps(document)).nets[-1].name == "VSS"
    placed_path = (Path(__file__).parents[1] / "oracle/wake635_physical_ladder" /
                   "inputs/half_adder.v2.seed23.placed.def")
    with pytest.raises(RouteError, match=r"physical supply short VSS .* / VDD .*1120, 15080, 10080, 16280"):
        route(defio.read(placed_path), process, seed=23)


def test_sky130_composite_supply_uses_exact_source_access_witness():
    """A sky130 LEF supply centre is not necessarily on its real met1 path."""
    import json
    from pijl_silicon.place import place
    from pijl_silicon.route import Point, _layer_models, _macro_geometry
    from pijl_silicon.route.geometry import source_access_geometry

    process = pdk.load("sky130")
    design = json.loads((Path(__file__).parents[1] / "designs/inverter/v2/sky130.json").read_text())
    document = place(process, design, seed=0, iterations=0, placer="anneal").def_document()
    layers = _layer_models(process)
    macros = _macro_geometry(process)
    witnesses = source_access_geometry(process, document, macros, layers)
    expected = {
        ("inverter/3", "VGND", "met1"): ((1380, 5440), (920, 4960, 3680, 5920)),
        ("inverter/3", "VPWR", "met1"): ((1380, 10880), (920, 10400, 3680, 11360)),
    }
    assert witnesses == expected

    result = route(document, process, seed=0)
    assert {pin.net: pin.point for pin in result.physical_pins
            if pin.layer == "met1"} == {"VGND": (1380, 5440),
                                        "VPWR": (1380, 10880)}
    for name, point in (("VGND", (1380, 5440)), ("VPWR", (1380, 10880))):
        net = next(net for net in result.nets if net.name == name)
        assert net.points[-1] == Point(1, *point)

    # Retain the exact LEF access rectangle while changing the witness: only
    # the abstract centre changes, never a synthetic drawing boundary.
    assert all(point != ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
               for point, box in witnesses.values())


def test_sky130_composite_supply_rejects_missing_or_mislabeled_source(monkeypatch):
    """No text, wrong text type, or absent LI/MCON must produce no witness."""
    import json
    from pijl_silicon.io import gds
    from pijl_silicon.place import place
    from pijl_silicon.route import _layer_models, _macro_geometry
    from pijl_silicon.route.geometry import source_access_geometry

    process = pdk.load("sky130")
    design = json.loads((Path(__file__).parents[1] / "designs/inverter/v2/sky130.json").read_text())
    document = place(process, design, seed=0, iterations=0).def_document()
    original = gds.flatten_gds(gds.read(process.cell_gds_path),
                               "sky130_fd_sc_hd__inv_1", include_text=True)
    for damage in ("text", "texttype", "li1", "mcon", "met1-path"):
        def damaged(_library, _top, **_kwargs):
            shapes = []
            for shape in original.shapes:
                is_label = shape.kind == "text" and shape.text in {"VGND", "VPWR"}
                if damage == "text" and is_label:
                    continue
                if damage == "li1" and shape.identity == (67, 20):
                    continue
                if damage == "mcon" and shape.identity == (67, 44):
                    continue
                if damage == "met1-path" and shape.kind == "path" and shape.identity == (68, 20):
                    continue
                if damage == "texttype" and is_label:
                    shape = gds.FlattenedShape(shape.layer, 0, shape.points,
                        shape.path, shape.properties, shape.kind, shape.width, shape.text)
                shapes.append(shape)
            return gds.FlattenedLayout(tuple(shapes), original.units,
                                       original.dbu_per_um, original.top)
        monkeypatch.setattr(gds, "flatten_gds", damaged)
        assert source_access_geometry(process, document, _macro_geometry(process),
                                      _layer_models(process)) == {}


def test_supply_access_physical_history_prices_the_complete_direct_edge():
    """A supply A* target must see the whole wire's physical-history cost.

    This is a 20,000 x 6,000 dbu one-layer VDD access reproduction.  The
    direct 10,000 dbu edge intersects one 200 dbu history rectangle with
    count 1000; its exact physical-history contribution is 280,000 dbu-cost
    units.  The two-track-detoured rectangle has zero contribution.  The
    bounded access search must therefore not return the direct crossing.
    """
    from pijl_silicon.route.grid import route_access
    from pijl_silicon.route.negotiate import PhysicalHistory, TrackCosts

    layer = RoutingLayer("Metal1", 0, "HORIZONTAL", 0.28, 0, 0.14, 0.24)
    layers = (layer,)
    raw = (6000, -70, 6200, 70)
    history = {(0, "", raw): 1000}
    costs = TrackCosts({}, history, (), layers, 1000,
                       PhysicalHistory(history))
    costs.net = "VDD"
    assert costs.box_cost(0, (0, -70, 10000, 70)) == 280000
    assert costs.box_cost(0, (0, 490, 10000, 630)) == 0
    path, _, _ = route_access(((0, 0, 0),), ((0, 10000, 0),), layers, {}, 1000,
                              (0, -1000, 20000, 5000),
                              [RouteBox(*raw, "other", 0, soft=True)],
                              net="VDD", negotiated=True, soft_costs=costs)
    assert not any(a.y == b.y == 0 and min(a.x, b.x) < 6200
                   and max(a.x, b.x) > 6000
                   for a, b in zip(path, path[1:])), path


def test_physical_history_vectorized_cost_matches_exact_reference():
    """Every spacing boundary and count is preserved by array accounting."""
    from pijl_silicon.route.negotiate import PhysicalHistory

    boxes = (
        (0, 0, 100, 10), (20, -30, 40, 100),
        (-500, 400, 10000, 420), (1000, 1000, 1010, 1020),
    )
    counts = {(0, "Metal1", raw): i + 1 for i, raw in enumerate(boxes)}
    history = PhysicalHistory(counts)
    queries = (
        (0, -10, 200, 20), (-501, 390, 0, 430),
        (-1, -1, 0, 0), (99, 9, 101, 11),
        (2000, 2000, 2010, 2020),
    )
    for spacing in (0, 7, 100):
        for raw in queries:
            for pitch in (1, 280):
                expected = sum(
                    pitch * counts[key] for key in sorted(counts)
                    for other in (key[2],)
                    if (raw[0] < other[2] + spacing
                        and other[0] < raw[2] + spacing
                        and raw[1] < other[3] + spacing
                        and other[1] < raw[3] + spacing)
                )
                assert history.cost(0, raw, spacing, pitch) == expected
    assert history.cost(1, queries[0], 100, 280) == 0


def test_connectivity_rejects_discontinuous_layer_transition():
    """A via may not bridge two different XY coordinates or fake continuity."""
    from pijl_silicon.route import RoutedNet, Via, _connectivity

    start, jump, remote = (Point(0, 0, 1000), Point(1, 1000, 2000),
                           Point(1, 1000, 3000))
    net = RoutedNet("n", (("u", "A"), ("PIN", "a")),
                    (start, jump, remote),
                    (Via("v", "Metal1", "Metal2", "Via1", 0, 1000),))
    pins = {("u", "A"): [start], ("PIN", "a"): [remote]}
    with pytest.raises(RouteError) as error:
        _connectivity([net], pins)
    assert error.value.args == ("net n has a discontinuous layer transition at "
                                "Point(layer=0, x=0, y=1000) -> "
                                "Point(layer=1, x=1000, y=2000)",), error.value.args

    diagonal = RoutedNet("n", net.connections, (jump, Point(1, 2000, 4000)), ())
    with pytest.raises(RouteError, match="diagonal route edge"):
        _connectivity([diagonal], pins)
    valid = RoutedNet("n", net.connections,
                      (start, Point(1, 0, 1000), Point(1, 0, 3000), remote),
                      net.vias)
    _connectivity([valid], pins)


def test_candidate_index_vectorized_xy_matches_bucket_reference():
    """The exact numpy mask must preserve bucket candidates and X order."""
    import numpy as np
    from pijl_silicon.route.grid import _ObstacleIndex, box

    rng = np.random.default_rng(1907)
    obstacles = [(int(x), int(y), int(x + rng.integers(1, 100)),
                  int(y + rng.integers(1, 100)), i)
                 for i, (x, y) in enumerate(rng.integers(-1000, 1000, (400, 2)))]
    index = _ObstacleIndex(obstacles)
    for query in [(-1000, -999, -1000, -999), (-1000, 1000, -1000, 1000),
                  (-50, 50, -50, 50), (100, 200, -500, 500)]:
        lo, hi, ylo, yhi = query
        vectorized = index.candidates_2d(lo, hi, ylo, yhi)
        expected = [item for x, item in index._items
                    if (box(item)[0] < hi and box(item)[2] > lo
                        and box(item)[1] < yhi and box(item)[3] > ylo)]
        assert vectorized == expected, query


def test_shared_occupancy_matches_per_net_cost_snapshots():
    """Excluding self must equal rebuilding each net's occupancy map."""
    from collections import defaultdict
    from pijl_silicon.route.negotiate import TrackCosts

    layer = RoutingLayer("Metal1", 0, "HORIZONTAL", 0.28, 0, 0.14, 0.24)
    resource = ("wire", 0, 0, 0, 280, 0)
    routed = {"a": {resource}, "b": {resource}, "c": set()}
    shared = defaultdict(set)
    for name, resources in routed.items():
        for item in resources:
            shared[item].add(name)
    for current in routed:
        copied = defaultdict(set)
        for name, resources in routed.items():
            if name != current:
                for item in resources:
                    copied[item].add(name)
        reference = TrackCosts(copied, {resource: 4}, ((), ()), (layer,), 1000,
                               present_factor=1.4)
        reference.net = current
        candidate = TrackCosts(shared, {resource: 4}, ((), ()), (layer,), 1000,
                               present_factor=1.4)
        candidate.net = current
        assert candidate._edge_cost((0, 0, 0), (0, 280, 0)) == \
               reference._edge_cost((0, 0, 0), (0, 280, 0))


def test_track_cost_long_terminal_edge_uses_canonical_subresources():
    """A long access edge must see occupancy on each interval it traverses."""
    from pijl_silicon.route.negotiate import TrackCosts, path_resources

    layer = RoutingLayer("Metal1", 0, "HORIZONTAL", 0.28, 0, 0.14, 0.23)
    occupied = ("wire", 0, 280, 0, 560, 0)
    costs = TrackCosts({occupied: {"other"}}, {occupied: 2},
                       ((0, 280, 560, 840), (0,)), (layer,), 1000,
                       present_factor=1.4)
    costs.net = "current"
    # 280 * (1 + 2) * 1.4 on the occupied interval; the first interval is free.
    assert costs.path_cost((0, 0, 0), (0, 840, 0)) == 1176
    assert path_resources([Point(0, 0, 0), Point(0, 840, 0)],
                          costs.axes) == {
        ("wire", 0, 0, 0, 280, 0), occupied,
        ("wire", 0, 560, 0, 840, 0),
    }


def test_current_physical_occupancy_prices_spacing_beyond_resources():
    """Adjacent nonidentical resources can still be a physical conflict."""
    from pijl_silicon.route.negotiate import PhysicalPresent

    layer = RoutingLayer("Metal1", 0, "HORIZONTAL", 0.28, 0, 0.14, 0.23)
    other = RouteBox(0, 0, 1000, 140, "other", 0)
    present = PhysicalPresent((layer,), 1000)
    present.present_factor = 1.4
    present.update({"other": (other,), "current": ()})
    # The next track is a distinct canonical resource, but only 280 DBU
    # centreline separation gives a 0 DBU gap for 140 DBU wires.
    assert present.cost(0, (0, 140, 1000, 420), 230, 280, "current") == 392
    assert present.cost(0, (0, 140, 1000, 420), 230, 280, "other") == 0
    present.update({"current": (other,)})
    assert present.cost(0, (0, 140, 1000, 420), 230, 280, "current") == 0


def test_physical_cost_index_matches_a_full_scan():
    """Bucketed candidates give exactly the full-scan present and history costs."""
    import random
    from pijl_silicon.route.negotiate import PhysicalHistory, PhysicalPresent

    rng = random.Random(7)
    layer = RoutingLayer("Metal1", 0, "HORIZONTAL", 0.28, 0, 0.14, 0.23)
    boxes, counts = {}, {}
    for i in range(600):
        x, y = rng.randrange(-20000, 20000), rng.randrange(-20000, 20000)
        w = rng.randrange(1, 400) if i % 10 else rng.randrange(1, 30000)
        h = rng.randrange(1, 400) if i % 7 else rng.randrange(1, 30000)
        box = RouteBox(x, y, x + w, y + h, f"n{i % 40}", 0)
        boxes.setdefault(box.net, []).append(box)
        counts[(0, "", (x, y, x + w, y + h))] = 1 + i % 3
    present = PhysicalPresent((layer,), 1000)
    present.update(boxes)
    history = PhysicalHistory(counts)

    def scan_present(raw, spacing, net):
        return sum(b.net != net and b.box[2] > raw[0] - spacing
                   and b.box[0] < raw[2] + spacing and b.box[3] > raw[1] - spacing
                   and b.box[1] < raw[3] + spacing
                   for group in boxes.values() for b in group)

    def scan_history(raw, spacing):
        return sum(c for (_, _, b), c in counts.items()
                   if b[2] > raw[0] - spacing and b[0] < raw[2] + spacing
                   and b[3] > raw[1] - spacing and b[1] < raw[3] + spacing)

    for _ in range(400):
        x, y = rng.randrange(-22000, 22000), rng.randrange(-22000, 22000)
        size = rng.choice((10, 300, 3000, 40000))
        raw = (x, y, x + rng.randrange(1, size), y + rng.randrange(1, size))
        assert present.cost(0, raw, 230, 1, "n3") == scan_present(raw, 230, "n3")
        assert history.cost(0, raw, 230, 1) == scan_history(raw, 230)



def test_split_axis_binary_search_matches_sorted_reference():
    """Long and one-track edges retain exact canonical subintervals."""
    from pijl_silicon.route.negotiate import _split_axis

    axes = (-700, -280, 0, 140, 420, 700, 1400)
    queries = ((-280, 420), (-1000, 2000), (0, 140), (140, 0),
               (-700, -280), (701, 1399), (-1, 1), (5, 5))
    for lo, hi in queries:
        low, high = min(lo, hi), max(lo, hi)
        cuts = sorted({low, high, *(x for x in axes if low < x < high)})
        expected = tuple(zip(cuts, cuts[1:]))
        assert _split_axis(low, high, axes) == expected


def test_negotiated_resume_state_restores_complete_deterministic_inputs():
    """A saved state carries costs, rip-up sets and geometry, not just metrics."""
    silicon_pdk = pdk.load("gf180mcu")
    from pijl_silicon.route.negotiate import PhysicalHistory

    saved = {}
    from pijl_silicon.place import place
    from pijl_silicon.route import _layer_models, _via_models
    from pijl_silicon.route.negotiate import _track_axes, negotiate
    layers = _layer_models(silicon_pdk)
    design = json.loads((Path(__file__).parents[1] / "designs/inverter/v2/gf180mcu.json").read_text())
    placed = place(silicon_pdk, design, seed=23, iterations=0).def_document()
    vias = _via_models(silicon_pdk, layers)
    unit = placed.units_per_micron
    axes = _track_axes(layers, unit, tuple(placed.die_area))

    def capture(state):
        saved.update(state)

    # A zero-iteration resume is rejected rather than silently restarting.
    state = {"format": 1,
             "identity": (placed.design, 23, unit, tuple(placed.die_area), tuple(axes)),
             "next_iteration": 1}
    with pytest.raises(RouteError, match="resume iteration"):
        negotiate(placed, silicon_pdk, 23, layers, vias, unit,
                  tuple(placed.die_area), max_iterations=1,
                  resume_state={**state, "next_iteration": 2})
    with pytest.raises(RouteError, match="does not match"):
        negotiate(placed, silicon_pdk, 24, layers, vias, unit,
                  tuple(placed.die_area), max_iterations=1, resume_state=state)
    assert PhysicalHistory({}).cost(0, (0, 0, 1, 1), 1, 1) == 0


def test_negotiation_file_checkpoint_runs_without_python_reporter(tmp_path, monkeypatch):
    """The production environment hook writes a complete state on its own."""
    import pickle
    from pijl_silicon.place import place
    from pijl_silicon.route import route

    silicon_pdk = pdk.load("gf180mcu")
    design = json.loads((Path(__file__).parents[1] / "designs/half_adder/v2/gf180mcu.json").read_text())
    placed = place(silicon_pdk, design, seed=23, iterations=0).def_document()
    state = tmp_path / "negotiated.pkl"
    monkeypatch.setenv("PIJL_NEGOTIATION_STATE", str(state))
    with pytest.raises(RouteError, match="did not converge"):
        route(placed, silicon_pdk, seed=23, negotiated=True,
              negotiated_force=True, negotiated_iterations=1)
    with state.open("rb") as stream:
        saved = pickle.load(stream)
    assert saved["format"] == 1
    assert saved["next_iteration"] == 1
    assert saved["previous_routes"]
    assert saved["congested"]
    assert saved["report"][0]["iteration"] == 1


def test_negotiation_wire_and_via_pad_share_one_physical_conflict_layer():
    """LEF names on via pads must not hide same-metal wire conflicts."""
    from pijl_silicon.route.negotiate import overuse, shapes_for

    layer = RoutingLayer("Metal2", 1, "VERTICAL", .56, 0, .28, .28)
    wire = RouteBox(9700, 10920, 10460, 11480, "signal", 1)
    pad = RouteBox(8680, 9800, 9240, 22680, "VSS", 1, "Metal2")
    cut = RouteBox(9000, 10000, 9200, 10200, "VSS", None, "Via1")
    counts, pairs = overuse([shapes_for(item, (layer,), 2000)
                             for item in (wire, pad, cut)])
    assert len(pairs) == 1
    assert {left.net for left in pairs[0]} | {pairs[0][1].net} == {"signal", "VSS"}
    assert sum(counts.values()) == 2


def test_final_gate_rejects_illegal_emitted_segment_even_with_legal_detour():
    """An alternate A* path must never launder an illegal stored rectangle."""
    from pijl_silicon.route.grid import route_two
    from pijl_silicon.route.negotiate import validate_candidates
    from pijl_silicon.route import RoutedNet

    layer = RoutingLayer("m1", 0, "HORIZONTAL", 1.0, 0, 0.2, 0.1)
    start, end = Point(0, 0, 1000), Point(0, 3000, 1000)
    # Straight stored edge crosses this foreign wire, while a legal detour
    # exists below/above it.  Its owner differs from the candidate net.
    obstacle = RouteBox(1200, -100, 1800, 2100, "other", 0)
    assert route_two(start, end, (layer,), {}, 1000, (0, 0, 3000, 3000),
                     {0: [obstacle]})[-1] == end
    candidate = RoutedNet("candidate", (), (start, end), ())
    with pytest.raises(RouteError, match="emitted-geometry.*candidate"):
        validate_candidates([candidate], (layer,), {}, 1000,
                            (0, 0, 3000, 3000), [obstacle], [], {})


def test_final_gate_complete_set_rejects_coincident_foreign_metal1_candidates():
    """Two coincident Metal1 nets fail together, never one net at a time."""
    from pijl_silicon.route import RoutedNet
    from pijl_silicon.route.negotiate import validate_candidates
    from pijl_silicon.route import _layer_models

    # Use the installed GF180 Metal1 rule/width data, not a synthetic weaker
    # spacing model.  Distinct net names make every rectangle foreign to the
    # other candidate even though their centerlines and extents coincide.
    layers = tuple(layer for layer in _layer_models(pdk.load("gf180mcu"))
                   if layer.name == "Metal1")
    start, end = Point(0, 1000, 1000), Point(0, 3000, 1000)
    first = RoutedNet("metal1_A", (), (start, end), ())
    second = RoutedNet("metal1_B", (), (start, end), ())
    die = (0, 0, 4000, 3000)

    # Preserve the rejected isolation behavior as a negative control: each
    # subset contains no foreign routed geometry and therefore passes alone.
    for candidate in (first, second):
        validate_candidates([candidate], layers, {}, 1000, die, [],
                            {candidate.name: []}, {})
    with pytest.raises(RouteError, match="emitted-geometry.*metal1_A"):
        validate_candidates([first, second], layers, {}, 1000, die, [],
                            {"metal1_A": [], "metal1_B": []}, {})


def _reference_supply_short_pairs(rails):
    """Independent, deliberately quadratic specification of the sweep."""
    from pijl_silicon.route import RouteError

    for i, (net, instance, pin, layer, box) in enumerate(rails):
        for other_net, other_instance, other_pin, other_layer, other in rails[i + 1:]:
            if net == other_net or layer != other_layer:
                continue
            overlap = (max(box[0], other[0]), max(box[1], other[1]),
                       min(box[2], other[2]), min(box[3], other[3]))
            if overlap[0] < overlap[2] and overlap[1] < overlap[3]:
                raise RouteError(
                    f"physical supply short {net} ({instance}/{pin}) / "
                    f"{other_net} ({other_instance}/{other_pin}) on layer {layer}: {overlap}")


def test_explicit_supply_initialization_reuses_semantic_def_views():
    """Supply validation must not rebuild the whole DEF net view per cell."""
    routing = import_module("pijl_silicon.route")
    from pijl_silicon.route.supplies import explicit_supply_nets

    doc = defio.parse(GF180_PLACED)
    original_nets = type(doc).nets
    net_reads = 0
    connection_reads = 0

    def counted_nets(document):
        nonlocal net_reads
        net_reads += 1
        return original_nets.fget(document)

    real_connections = defio.DEFNet.connections

    def connections(net):
        nonlocal connection_reads
        connection_reads += 1
        return real_connections.fget(net)

    try:
        type(doc).nets = property(counted_nets)
        defio.DEFNet.connections = property(connections)
        initial_net_count = len(original_nets.fget(doc))
        cache = {}
        silicon_pdk = pdk.load("gf180mcu")
        explicit_supply_nets(doc, routing._macro_geometry(silicon_pdk),
                             routing._layer_models(silicon_pdk), cache=cache)
        assert net_reads == 1
        assert connection_reads == initial_net_count
        assert cache["nets"] and cache["owned"]
    finally:
        type(doc).nets = original_nets
        defio.DEFNet.connections = real_connections


def test_supply_short_sweep_exactly_matches_pairwise_specification():
    from pijl_silicon.route.supplies import _reject_supply_short_pairs
    import numpy as np

    rng = np.random.default_rng(2018)
    cases = [
        [("VDD", "a", "VDD", "Metal1", (0, 0, 10, 10)),
         ("VSS", "b", "VSS", "Metal1", (10, 0, 20, 10))],
        [("VDD", "a", "VDD", "Metal1", (0, 0, 10, 10)),
         ("VSS", "b", "VSS", "Metal1", (9, 9, 20, 20))],
        [("VDD", "a", "VDD", "Metal1", (0, 0, 100, 100)),
         ("VDD", "b", "VDD", "Metal1", (0, 0, 100, 100)),
         ("VSS", "c", "VSS", "Metal1", (50, 50, 60, 60))],
    ]
    for _ in range(100):
        rails = []
        for index in range(30):
            x0, y0 = (int(value) for value in rng.integers(-50, 51, 2))
            width, height = (int(value) for value in rng.integers(1, 40, 2))
            rails.append((f"N{index % 4}", f"u{index}", "P",
                          "Metal1" if index % 2 else "Metal2",
                          (x0, y0, x0 + width, y0 + height)))
        cases.append(rails)
    for rails in cases:
        outcomes = []
        for implementation in (_reference_supply_short_pairs,
                               _reject_supply_short_pairs):
            try:
                implementation(rails)
            except RouteError as exc:
                outcomes.append(str(exc))
            else:
                outcomes.append(None)
        assert outcomes[0] == outcomes[1]


def test_supply_short_sweep_large_disjoint_case_returns():
    from pijl_silicon.route.supplies import _reject_supply_short_pairs

    # Equal x ranges force every prior same-layer rail through the active
    # set; same-net and y-disjoint different-net rectangles must not match.
    rails = [(f"N{index % 2}", f"u{index}", "P", "Metal1",
              (0, index * 100, 10, index * 100 + 10))
             for index in range(2000)]
    _reject_supply_short_pairs(rails)


def test_negotiated_source_access_emits_real_orthogonal_track_intersections():
    """A source rectangle exposes exact track pairs, without changing hard mode."""
    from pijl_silicon.route.geometry import pin_access
    from pijl_silicon.route import RoutingLayer

    layers = (
        RoutingLayer("li1", 0, "VERTICAL", 0.46, 0.23, 0.17, 0.17),
        RoutingLayer("met1", 1, "HORIZONTAL", 0.34, 0.17, 0.14, 0.14),
        RoutingLayer("met2", 2, "VERTICAL", 0.46, 0.23, 0.14, 0.14),
    )
    rectangles = ((0, (640, 2150, 1300, 2630)),
                  (1, (640, 2150, 1300, 2630)),
                  (2, (640, 2150, 1300, 2630)))
    ordinary = pin_access(rectangles, layers, 1000, Point)
    source = pin_access(rectangles, layers, 1000, Point, source_tracks=True)
    assert pin_access(rectangles, layers, 1000, Point,
                      source_tracks=False) == ordinary
    preferred = ({Point(0, x, 2390) for x in (690, 1150)} |
                 {Point(1, 970, y) for y in (2210, 2550)} |
                 {Point(2, x, 2390) for x in (690, 1150)})
    intersections = {Point(layer, x, y)
                     for layer, _box in rectangles
                     for x in (690, 1150) for y in (2210, 2550)}
    assert {a.point for a in ordinary} == preferred
    assert {a.point for a in source} == preferred | intersections
    assert len(source) == 18
    assert [a.point for a in source] == sorted(a.point for a in source)
    for access in source:
        point = access.point
        x0, y0, x1, y1 = access.box
        assert x0 <= point.x <= x1 and y0 <= point.y <= y1
        if point in intersections:
            assert (point.x - 230) % 460 == 0
            assert (point.y - 170) % 340 == 0
    # The rejected generator had only one axis and therefore no pairs.
    assert Point(1, 690, 2210) not in {a.point for a in ordinary}
    assert Point(1, 690, 2210) in intersections


def test_negotiated_source_access_reaches_iteration_and_final_gate_pin_access(monkeypatch):
    """Public negotiated routing must activate real source access on every pass."""
    routing = import_module("pijl_silicon.route")
    geometry = import_module("pijl_silicon.route.geometry")
    real_route_once = routing._route_once
    real_pin_access = geometry.pin_access
    pin_calls = []
    route_calls = []

    def checked_pin_access(*args, **kwargs):
        pin_calls.append(kwargs.get("source_tracks"))
        return real_pin_access(*args, **kwargs)

    def checked_route_once(*args, **kwargs):
        start = len(pin_calls)
        result = real_route_once(*args, **kwargs)
        # Do not accept a flag that stops at _route_once: each production pass
        # must invoke the real helper with source_tracks=True.
        assert kwargs.get("source_track_access") is True
        assert pin_calls[start:] and all(pin_calls[start:])
        route_calls.append({"only_net": kwargs.get("only_net"),
                            "final_candidates": kwargs.get("final_candidates")})
        return result

    monkeypatch.setattr(geometry, "pin_access", checked_pin_access)
    monkeypatch.setattr(routing, "_route_once", checked_route_once)
    process = pdk.load("gf180mcu")
    result = route(defio.parse(GF180_PLACED), process, negotiated=True,
                   negotiated_force=True, negotiated_iterations=1)

    assert result.metrics["routed_nets"] == 3
    assert result.metrics["unrouted_nets"] == 0
    assert [call["only_net"] for call in route_calls[:-1]] == ["n1", "VDD", "VSS"]
    assert all(call["final_candidates"] is None for call in route_calls[:-1])
    assert route_calls[-1]["only_net"] is None
    assert route_calls[-1]["final_candidates"] is not None
    assert pin_calls and all(flag is True for flag in pin_calls)
    assert pin_calls and all(flag is True for flag in pin_calls)


def test_synthetic_supply_pin_avoids_an_existing_port():
    from pijl_silicon.route.supplies import _supply_pin_spot
    rails = [(1120, 38970, 5830, 39430), (1120, 22920, 14560, 24120)]
    die = (0, 0, 54880, 70560)
    # widest rail row on the left edge when it is free
    assert _supply_pin_spot(rails, die, [(0, 26880)], 2240) == (0, 23520)
    # a signal port on that row: the next rail row
    assert _supply_pin_spot(rails, die, [(0, 23520)], 2240) == (0, 39200)
    # every left-edge row taken: the right edge
    assert _supply_pin_spot(rails, die, [(0, 23520), (0, 39200)], 2240) == (54880, 23520)


def _via_variant_case():
    from pijl_silicon.route import ViaGeometry, ViaModels

    layers = (
        RoutingLayer("li1", 0, "VERTICAL", 1.0, 0.0, 0.1, 0.1),
        RoutingLayer("met1", 1, "HORIZONTAL", 1.0, 0.0, 0.1, 0.1),
    )
    wide = ViaGeometry("V_HH", "li1", "met1", "cut", (
        ("cut", (-0.05, -0.05, 0.05, 0.05)),
        ("li1", (-0.3, -0.1, 0.3, 0.1)), ("met1", (-0.3, -0.1, 0.3, 0.1))))
    narrow = ViaGeometry("V_VV", "li1", "met1", "cut", (
        ("cut", (-0.05, -0.05, 0.05, 0.05)),
        ("li1", (-0.1, -0.3, 0.1, 0.3)), ("met1", (-0.1, -0.3, 0.1, 0.3))))
    models = ViaModels({(0, 1): wide})
    models.variants[(0, 1)] = (wide, narrow)
    models.by_name.update({"V_HH": wide, "V_VV": narrow})
    return layers, models, wide, narrow


def test_router_uses_a_narrower_via_only_where_the_default_does_not_fit():
    from pijl_silicon.route.grid import route_two

    layers, models, wide, narrow = _via_variant_case()
    start, end = Point(1, 0, 0), Point(0, 0, 2000)
    die = (-1000, -1000, 3000, 3000)
    # A foreign li1 strap 0.35 um from the only li1 track: the default
    # pad (0.3 wide each side, plus 0.1 spacing) cannot sit on that track.
    wall = {0: [RouteBox(350, -1000, 450, 3000, "other")]}
    with pytest.raises(ValueError):
        route_two(start, end, layers, {(0, 1): wide}, 1000, die, wall, net="n")
    path = route_two(start, end, layers, models, 1000, die, wall, net="n")
    assert path[0] == start and path[-1] == end
    assert set(path.via_picks.values()) == {narrow}
    # With nothing in the way the default master is kept.
    clear = route_two(start, end, layers, models, 1000, die, {}, net="n")
    assert set(clear.via_picks.values()) == {wide}


def test_chosen_via_master_reaches_route_geometry():
    from pijl_silicon.route import RoutedNet, Via, _path_geometry

    layers, models, wide, narrow = _via_variant_case()
    net = RoutedNet("n", (), (Point(1, 0, 0), Point(0, 0, 0)),
                    (Via("V_VV", "li1", "met1", "cut", 0, 0),))
    boxes = {(box.layer, (box.x0, box.y0, box.x1, box.y1))
             for box in _path_geometry(net, layers, models, 1000)}
    assert (0, (-100, -300, 100, 300)) in boxes
    assert (0, (-300, -100, 300, 100)) not in boxes


@pytest.mark.slow
def test_gf180_via_masters_offer_the_four_single_cut_shapes():
    from pijl_silicon.route import _layer_models, _via_models

    silicon_pdk = pdk.load("gf180mcu")
    layers = _layer_models(silicon_pdk)
    models = _via_models(silicon_pdk, layers)
    names = [model.name for model in models.variants[(0, 1)]]
    assert names[0] == models[(0, 1)].name == "Via1_HH"
    assert sorted(names) == ["Via1_HH", "Via1_HV", "Via1_VH", "Via1_VV"]


@pytest.mark.slow
def test_gf180_aligned_vias_put_pads_along_the_tracks_first():
    """_aligned_vias (negotiated searches, PIJL_VIA_ALIGNED=1) puts first the
    master whose metal pads reach least across their own layer's tracks;
    the PDK's smallest master stays recorded as the classic one, which the
    tall-pad checks skip, and the plain models are unchanged."""
    from pijl_silicon.route import _aligned_vias, _layer_models, _via_models

    silicon_pdk = pdk.load("gf180mcu", variant="gf180mcuD")
    layers = _layer_models(silicon_pdk)
    models = _via_models(silicon_pdk, layers)
    aligned = _aligned_vias(models, layers)
    assert [aligned[(i, i + 1)].name for i in range(4)] == [
        "Via1_HV", "Via2_VH", "Via3_HV", "Via4_VH"]
    assert [aligned.variants[(0, 1)][i].name for i in range(4)] == [
        "Via1_HV", "Via1_HH", "Via1_VV", "Via1_VH"]
    assert [aligned.classic[(i, i + 1)].name for i in range(4)] == [
        "Via1_HH", "Via2_HH", "Via3_HH", "Via4_HH"]
    assert models[(0, 1)].name == models.classic[(0, 1)].name == "Via1_HH"
    assert models.variants[(0, 1)][0].name == "Via1_HH"


def test_off_tree_root_access_joins_only_through_the_pins_own_metal():
    """A branch from another access point of the root pin is joined by an
    unchecked straight wire, so that wire must stay inside the pin."""
    from pijl_silicon.route import _jump_inside_pin

    rail = [(0, (0, 0, 40000, 900))]
    assert _jump_inside_pin(Point(0, 1000, 450), Point(0, 30000, 450), rail)
    # Same axis, but above the rail: the join would cross other metal.
    assert not _jump_inside_pin(Point(0, 1000, 1400), Point(0, 30000, 1400), rail)
    # Another layer, or not axis-aligned, is never a join.
    assert not _jump_inside_pin(Point(1, 1000, 450), Point(1, 30000, 450), rail)
    assert not _jump_inside_pin(Point(0, 1000, 450), Point(0, 30000, 600), rail)




def test_notch_fill_closes_a_same_net_gap_under_spacing():
    import numpy as np
    from pijl_silicon.route.notch import _clear, _gap_fills, _touching

    # A via pad (380 x 260) 20 dbu under its own pin bar, joined by a strip.
    pad = (0, 0, 380, 260)
    bar = (-200, 280, 600, 560)
    strip = (75, 260, 305, 280)
    own = np.array([pad, bar, strip])
    assert _gap_fills(own, 460) == [(0, 260, 380, 280)]
    # Gaps at or beyond the spacing are left alone.
    assert _gap_fills(np.array([(0, 0, 10, 10), (0, 470, 10, 480)]), 460) == []
    # A fill must keep the full spacing from other nets' metal.
    assert _clear((0, 260, 380, 280), np.array([(900, 0, 1000, 600)]), 460)
    assert not _clear((0, 260, 380, 280), np.array([(700, 0, 800, 600)]), 460)
    # Unowned metal drawn over a net's own shape is part of that shape.
    assert _touching(np.array([(0, 0, 5, 5), (50, 50, 60, 60)]),
                     np.array([(4, 4, 20, 20)])).tolist() == [True, False]


def test_min_area_grows_a_lone_stacked_via_pad():
    """A via pad where two vias stack through a layer (no wire on it) is
    under GF180's 0.1444 um^2 minimum area; the pass stretches it along the
    layer's routing direction, centred or to the side that stays clear."""
    import numpy as np
    from pijl_silicon.route.notch import _area_growths, _pieces, _union_area

    pad = (0, 0, 380, 380)                      # 0.036 um^2 at 2000 dbu/um
    need = round(0.1444 * 2000 * 2000)          # 577600 dbu^2
    assert _union_area(np.array([pad])) < need
    # Two overlapping pads count once.
    assert _union_area(np.array([(0, 0, 10, 10), (5, 0, 15, 10)])) == 150
    growths = _area_growths(pad, need, horizontal=False)
    centred, north, south = growths[:3]
    for fill in growths:
        x0, y0, x1, y1 = fill
        assert x0 <= 0 and y0 <= 0 and x1 >= 380 and y1 >= 380
        assert (x1 - x0) * (y1 - y0) >= need
        assert all(v % 10 == 0 for v in fill)
    # Vertical layer: stretched north-south first, keeping the pad's width.
    assert centred[0] == 0 and centred[2] == 380 and centred[1] < 0 < 380 < centred[3]
    assert north[1] == 0 and south[3] == 380
    # Touching rectangles form one piece; separate ones don't.
    assert _pieces(np.array([(0, 0, 10, 10), (10, 0, 20, 10), (50, 50, 60, 60)])) == [[0, 1], [2]]


def test_min_area_reads_the_technology_lef(tmp_path):
    from pijl_silicon.route.notch import min_areas
    lef = tmp_path / "t.lef"
    lef.write_text("LAYER Metal1\n  TYPE ROUTING ;\n  AREA 0.1444 ;   # Mn.3\nEND Metal1\n"
                   "LAYER Via1\n  TYPE CUT ;\nEND Via1\n"
                   "LAYER Metal5\n  TYPE ROUTING ;\n  AREA    0.5625 ;\nEND Metal5\n")
    assert min_areas(lef) == {"Metal1": 0.1444, "Metal5": 0.5625}


def test_edge_run_cut_by_the_die_is_widened_inward():
    """A wire run along the south edge into an edge pin is cut to half its
    width at DIEAREA (GF180 M2.1 on ripple32); the pass offers the full-width
    piece on the die's side.  Wires that only touch the edge are left alone."""
    import numpy as np
    from pijl_silicon.route.notch import _edge_widenings
    die = (0, 0, 10000, 10000)
    run = (4200, 0, 7000, 280)        # 0.28 um M2 centred on y=0, clipped
    stub = (6440, 0, 7000, 4000)      # a full-width wire down to the pin
    west = (0, 3000, 115, 5000)       # M1 run on the west edge
    assert _edge_widenings(np.array([run, stub, west]), die, 560) == \
        [(4200, 0, 7000, 560), (0, 3000, 560, 5000)]


def test_notch_fill_patches_reach_route_geometry():
    from pijl_silicon.route import RoutedNet, _path_geometry

    layers = (RoutingLayer("met1", 0, "HORIZONTAL", 1.0, 0.0, 0.2, 0.2),)
    net = RoutedNet("n", (), (Point(0, 0, 0), Point(0, 1000, 0)), (),
                    patches=((0, (10, 100, 20, 110)),))
    boxes = _path_geometry(net, layers, {}, 1000)
    assert boxes[-1].box == (10, 100, 20, 110) and boxes[-1].layer == 0



def test_router_keeps_wires_off_the_die_edge_where_a_detour_exists():
    """A wire along DIEAREA's edge is clipped to half its width (illegal
    metal).  "ban" refuses it, "price" keeps it as a last resort, and the
    bare grid's default keeps its historical costs."""
    from pijl_silicon.route.grid import route_access
    layer = RoutingLayer("m1", 0, "HORIZONTAL", 1, 0, 0.2, 0)
    start, end = Point(0, 1000, 0), Point(0, 2000, 0)
    die = (0, 0, 3000, 3000)
    along = route_two(start, end, (layer,), {}, 1000, die, {})
    assert {p.y for p in along} == {0}
    for mode in ("ban", "price"):
        inside = route_two(start, end, (layer,), {}, 1000, die, {}, edge_runs=mode)
        assert inside[0] == start and inside[-1] == end
        # The only wires left on y=0 leave the edge: none runs along it.
        for a, b in zip(inside, inside[1:]):
            assert not (a.y == b.y == 0 and a.x != b.x)
    # Where no detour exists (one track), only "price" still routes.
    narrow = (0, 0, 3000, 0)
    assert route_two(start, end, (layer,), {}, 1000, narrow, {}, edge_runs="price")
    with pytest.raises(ValueError, match="no obstruction-free route"):
        route_two(start, end, (layer,), {}, 1000, narrow, {}, edge_runs="ban")
    # A wire lying on the net's own edge-centred pin metal is never refused.
    rail = (0, (800, -200, 2200, 200))
    on_rail, _, _ = route_access((start,), (end,), (layer,), {}, 1000, die, {},
                                 {rail}, edge_runs="ban")
    assert {p.y for p in on_rail} == {0}


def test_route_bans_die_edge_runs_first_and_prices_them_only_on_retry(monkeypatch):
    grid = import_module("pijl_silicon.route.grid")
    real = grid.route_access
    seen = []

    def recording(*args, **kwargs):
        seen.append(kwargs.get("edge_runs", True))
        return real(*args, **kwargs)

    monkeypatch.setattr(grid, "route_access", recording)
    result = route(defio.parse(GF180_PLACED), pdk.load("gf180mcu"))
    assert result.metrics["unrouted_nets"] == 0
    # This slice's cells sit on the die's bottom edge, so the banned pass
    # fails and the retry prices edge runs; nothing is ever unrestricted.
    assert seen[0] == "ban" and set(seen) == {"ban", "price"}
    assert seen == sorted(seen)  # every banned search precedes the retry




@slow
def test_negotiated_static_clearance_memo_is_bounded_and_changes_nothing(monkeypatch):
    """ripple32's negotiation grew the shared static-clearance memo to
    millions of entries and was killed for memory.  The memo is now dropped
    at a net boundary past STATIC_CLEAR_CACHE_LIMIT; being pure, dropping it
    every time gives the same route."""
    from pijl_silicon import route as route_module
    from pijl_silicon.route import negotiate as negotiate_module
    process = pdk.load("gf180mcu")
    placed = defio.parse(GF180_PLACED)
    options = dict(negotiated=True, negotiated_force=True, negotiated_iterations=2)
    reference = route(placed, process, **options)
    assert reference.metrics["routing_algorithm"] == "pathfinder-negotiated-v1"

    seen = []
    original = route_module._route_once
    def spy(*args, **kwargs):
        cache = kwargs.get("routing_cache")
        if cache is not None:
            seen.append(len(cache["clear"]))
        return original(*args, **kwargs)
    monkeypatch.setattr(route_module, "_route_once", spy)
    monkeypatch.setattr(negotiate_module, "STATIC_CLEAR_CACHE_LIMIT", 0)
    bounded = route(placed, process, **options)
    assert seen and max(seen) == 0
    assert bounded.json() == reference.json()


@slow
def test_negotiated_net_cost_memo_is_dropped_once_its_net_is_routed(monkeypatch):
    """Each net's TrackCosts memo only serves that net's search; kept until
    the iteration ended, ripple32 held every rerouted net's memo at once.
    By the time the next net is routed, the previous net's memo is empty."""
    from pijl_silicon import route as route_module
    process = pdk.load("gf180mcu")
    placed = defio.parse(GF180_PLACED)
    options = dict(negotiated=True, negotiated_force=True, negotiated_iterations=2)
    reference = route(placed, process, **options)

    used, leftover = [], []
    original = route_module._route_once
    def spy(*args, **kwargs):
        if used:
            leftover.append(len(used[-1].cache))
        costs = kwargs.get("negotiation_costs")
        result = original(*args, **kwargs)
        if costs:
            item, = costs.values()
            if item.cache:
                used.append(item)
        return result
    monkeypatch.setattr(route_module, "_route_once", spy)
    again = route(placed, process, **options)
    assert used and leftover and max(leftover) == 0
    assert again.json() == reference.json()


def test_negotiated_search_honors_fixed_geometry_passed_as_blockers():
    """Production negotiation passes LEF pins, OBS and other fixed geometry
    as ordinary (non-soft) blockers while ``_cache["blockers"]`` stays empty.
    The negotiated search used to index only ``_cache["blockers"]`` and soft
    shapes, so it walked straight through fixed geometry (ripple32: a wire
    across a well tap's VDD pin, caught only by the final gate)."""
    layer = RoutingLayer("Metal1", 0, "HORIZONTAL", 0.28, 0, 0.14, 0.24)
    wall = RouteBox(4000, -200, 5000, 200, "VDD", 0)
    args = ((0, 0, 0), (0, 10000, 0), (layer,), {}, 1000,
            (0, -1000, 12000, 5000))
    plain = route_two(*args, [wall])
    cache = {"blockers": (), "indices": None, "clear": {}}
    negotiated = route_two(*args, [wall], negotiated=True, _cache=cache)
    assert all(p.y == 0 for p in plain) is False
    assert all(p.y == 0 for p in negotiated) is False
    assert negotiated == route_two(*args, [wall], negotiated=True)


def test_negotiated_memo_from_a_pin_owner_does_not_open_its_pin_to_others():
    """Each negotiated net searches its own copy of the blockers, sharing one
    clearance memo.  The copy used to drop the net's own shapes, so the
    owner of a pin stored "clear" for wire next to that pin with no owner
    noted, and the next net reused it (ripple32 on 5-metal: a wire 0.005 um
    from an xor2's Z pin, caught only by the final gate)."""
    from pijl_silicon.route import _net_view
    layer = RoutingLayer("Metal1", 0, "HORIZONTAL", 0.28, 0, 0.14, 0.24)
    pin = RouteBox(4000, -200, 5000, 200, "a", 0)
    blockers = {0: [pin]}
    args = ((0, 0, 0), (0, 10000, 0), (layer,), {}, 1000, (0, -1000, 12000, 5000))
    cache = {"blockers": (), "indices": None, "clear": {}}
    def search(net):
        cache["work"] = {}
        cache["dynamic_complete"] = {}
        return route_two(*args, _net_view(blockers, net, True), net=net,
                         negotiated=True, _cache=cache)
    assert all(p.y == 0 for p in search("a"))       # its own pin is passable
    assert not all(p.y == 0 for p in search("b"))   # someone else's is a wall
    assert search("b") == route_two(*args, _net_view(blockers, "b", True), net="b",
                                    negotiated=True)


def test_negotiated_static_memo_is_not_shared_with_a_shape_owner():
    """The shared static-clearance memo serves every net.  A shape owned by
    net "a" is passable for "a" only, so an answer computed near it must not
    reach "a" from another net, nor reach another net from "a"."""
    from pijl_silicon.route.grid import _ObstacleIndex, _clear_with_shared_static
    pin = RouteBox(1000, 400, 1100, 600, "a", 0)
    static = _ObstacleIndex((pin,))
    def clear_static(layer, geometry, terminals, *, indices=None, own=None):
        owners = clear_static.owners = set()
        for _, obstacle in (indices[layer] if indices is not None else static)._items:
            if obstacle.net is not None:
                owners.add(obstacle.net)
                if obstacle.net == clear_static.net:
                    continue
            return None
        return ((), 0)
    empty = _ObstacleIndex(())
    def query(net):
        clear_static.net = net
        return _clear_with_shared_static(0, (500, 450, 1500, 550), (),
                                         (0, (500, 450, 1500, 550), (), net), cache,
                                         0.2, clear_static, {}, {0: empty}, True, None)
    cache = {"clear": {}}
    assert query("b") is None          # someone else's pin is a wall
    assert query("a") == ((), 0)       # ... but not for its owner
    assert query("c") is None
    assert query("a") == ((), 0)


@slow
def test_power_grid_route_falls_back_to_negotiating_only_signal_nets(monkeypatch):
    """With a power grid a failed hard route used to stop there.  It now
    negotiates, with the grid laid down by every call as fixed geometry and
    only the signal nets rerouted."""
    from pijl_silicon import route as route_module
    from pijl_silicon.route import RouteError
    placed = defio.parse(GF180_PLACED)
    process = pdk.load("gf180mcu")

    def hard_fails(*args, **kwargs):
        raise RouteError("net n1 cannot reach its terminals without crossing LEF OBS")
    monkeypatch.setattr(route_module, "_route_hard", hard_fails)
    rerouted = []
    original = route_module._route_once
    def spy(*args, **kwargs):
        if kwargs.get("only_net"):
            rerouted.append(kwargs["only_net"])
            assert kwargs.get("power_grid") is True
        return original(*args, **kwargs)
    monkeypatch.setattr(route_module, "_route_once", spy)
    result = route(placed, process, power_grid=True, negotiated_iterations=4)
    assert result.metrics["routing_algorithm"] == "pathfinder-negotiated-v1"
    assert set(rerouted) == {"n1"}
    assert {net.name for net in result.nets} == {"n1", "VDD", "VSS"}
    assert result.metrics["unrouted_nets"] == 0


@slow
def test_negotiation_reuses_setup_across_nets_with_identical_routes(monkeypatch):
    """Each negotiated per-net call used to redo the whole document setup
    (copy, LEF geometry, pin access, supplies, power grid).  It is now built
    once per negotiation and restored; routes must come out identical."""
    from pijl_silicon import route as route_module
    from pijl_silicon.route import supplies
    process = pdk.load("gf180mcu")
    placed = defio.parse(GF180_PLACED)
    options = dict(negotiated=True, negotiated_force=True, negotiated_iterations=2)
    monkeypatch.setattr(route_module, "_REUSE_SETUP", False)
    reference = route(placed, process, **options)
    assert reference.metrics["routing_algorithm"] == "pathfinder-negotiated-v1"

    monkeypatch.setattr(route_module, "_REUSE_SETUP", True)
    current = []
    setups = []
    original = supplies.explicit_supply_nets
    def counted(*args, **kwargs):
        if current:
            setups.append(current[-1])
        return original(*args, **kwargs)
    monkeypatch.setattr(supplies, "explicit_supply_nets", counted)
    negotiated_calls = []
    original_once = route_module._route_once
    def spy(*args, **kwargs):
        if kwargs.get("only_net"):
            negotiated_calls.append(kwargs["only_net"])
            current.append(kwargs["only_net"])
        try:
            return original_once(*args, **kwargs)
        finally:
            if kwargs.get("only_net"):
                current.pop()
    monkeypatch.setattr(route_module, "_route_once", spy)
    reused = route(placed, process, **options)
    assert reused.json() == reference.json()
    assert len(negotiated_calls) > 1
    # The setup ran for the first negotiated net only.
    assert setups == negotiated_calls[:1]




def test_wrong_way_cost_moves_a_long_north_south_run_to_the_vertical_layer(monkeypatch):
    """A north-south run on horizontal Metal1 costs extra with the charge on.

    Free, the 10 um run stays on Metal1 between two Metal1 terminals.  At
    PIJL_WRONG_WAY=2 it costs three times its length there, so the route
    takes two vias and runs on vertical Metal2 instead.
    """
    from pijl_silicon.route import ViaGeometry
    from pijl_silicon.route import grid

    layers = (RoutingLayer("Metal1", 0, "HORIZONTAL", 0.56, 0, 0.23, 0.23),
              RoutingLayer("Metal2", 1, "VERTICAL", 0.56, 0, 0.28, 0.28))
    vias = {(0, 1): ViaGeometry("via1", "Metal1", "Metal2", "Via1", (
        ("Metal1", (-0.18, -0.13, 0.18, 0.13)),
        ("Metal2", (-0.13, -0.18, 0.13, 0.18)),
        ("Via1", (-0.13, -0.13, 0.13, 0.13))))}
    start, end = Point(0, 2800, 1120), Point(0, 2800, 11200)
    die = (0, 0, 5600, 12320)

    monkeypatch.setattr(grid, "WRONG_WAY_COST", 0.0)
    assert route_two(start, end, layers, vias, 1000, die, {}, net="n") == [start, end]

    monkeypatch.setattr(grid, "WRONG_WAY_COST", 2.0)
    path = route_two(start, end, layers, vias, 1000, die, {}, net="n")
    assert path[0] == start and path[-1] == end
    assert [p.layer for p in path] == [0, 1, 1, 0]
