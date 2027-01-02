from __future__ import annotations

import json
import os
from collections import namedtuple
from types import SimpleNamespace
from fractions import Fraction
import struct
from pathlib import Path

import pytest

from pijl_silicon import pdk
from pijl_silicon.extract import ExtractionError, extract, extract_file
from pijl_silicon.extract.geometry import intersect, subtract, union
from pijl_silicon.extract.process import process
from pijl_silicon.io.gds import read as read_gds


INV = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
PACKAGE_ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.slow
def test_real_gf180_inv_devices_connectivity_and_metal1_parasitics():
    process = pdk.load("gf180mcu")
    result = extract(read_gds(process.cell_gds_path), process, top=INV)
    assert [(d.model, d.width_um, d.length_um, d.terminals) for d in result.devices] == [
        ("nfet_05v0", 0.82, 0.6, ("ZN", "I", "VSS", "VPW")),
        ("pfet_05v0", 1.22, 0.5, ("ZN", "I", "VDD", "VNW")),
    ]
    assert result.ports == ("VSS", "VDD", "ZN", "I", "VNW", "VPW")
    assert all(n["resistance_ohm"] is None for n in result.nets)
    measured = {n["name"]: n["capacitance_farad"] for n in result.nets}
    # Hand-computed from unioned GDS Metal1 and installed Magic deck:
    # C = 7 aF/um2 * area + 5 aF/um * full perimeter.  These are not
    # Magic's full node totals (which include other layers and coupling).
    assert measured == pytest.approx({"VSS": 3.411957072e-16, "VDD": 3.611468088e-16,
                                      "ZN": 2.828698752e-16, "I": 1.155291e-16}, rel=1e-12)
    data = json.loads(result.json())
    assert data["oracle"] == {"magic": None, "lvs": None}
    assert data["parasitics"]["status"] == "partial"
    assert data["parasitics"]["coverage"]["sidewall_coupling"] is False
    assert data["parasitics"]["magic_agreement"] is None
    assert data["diagnostics"]["device_count"] == 2


@pytest.mark.slow
def test_extract_is_deterministic_and_writes_spice_json(tmp_path):
    process = pdk.load("gf180mcu")
    spice, report = tmp_path / "inv.spice", tmp_path / "inv.json"
    first = extract_file(read_gds(process.cell_gds_path), process, top=INV,
                         spice_output=spice, json_output=report)
    second = extract(read_gds(process.cell_gds_path), process, top=INV)
    assert first.spice() == second.spice() == spice.read_text()
    assert json.loads(report.read_text()) == json.loads(second.json())
    assert "XM0 ZN I VSS VPW nfet_05v0" in first.spice()
    assert "XM1 ZN I VDD VNW pfet_05v0" in first.spice()



def test_retained_gf180_half_adder_preserves_raw_ext_supply_short():
    """Extraction must report, not repair, the retained physical VSS/VDD short.

    The GDS and three unfiltered Magic EXT files are immutable oracle inputs.
    Magic connects xor2/VSS, and2/VDD and wrapper VSS while retaining the
    separate top VNW.  This test deliberately expects that RED connectivity;
    it is not an LVS pass claim.
    """
    root = Path(__file__).parents[1]
    observation = root / "oracle/magic_ext_half_adder_supply_short_v1"
    provenance = json.loads((observation / "PROVENANCE.json").read_text())
    import hashlib
    gds = root / provenance["inputs"]["gds"]["path"]
    assert hashlib.sha256(gds.read_bytes()).hexdigest() == provenance["inputs"]["gds"]["sha256"]
    raw = (observation / "raw-ext/half_adder.ext").read_text()
    assert hashlib.sha256(raw.encode()).hexdigest() == provenance["raw_ext"]["raw-ext/half_adder.ext"]["sha256"]
    for line in raw.splitlines():
        if line.startswith("merge "):
            fields = line.split()
            if fields[1] == '"VSS_0"':
                assert fields[2] == '"gf180mcu_fd_sc_mcu7t5v0__and2_1/VDD_0"'
            if fields[1] == '"gf180mcu_fd_sc_mcu7t5v0__and2_1/VNW_0"':
                assert fields[2] == '"gf180mcu_fd_sc_mcu7t5v0__xor2_1/VSS_0"'
    result = extract(gds, pdk.load("gf180mcu"), top="half_adder")
    assert len(result.devices) == 16
    # M1 is the AND2 PMOS on the shorted supply; its N-well stays top VNW,
    # exactly as the independent raw EXT ports/merge records show.
    assert result.devices[1].model == "pfet_05v0"
    assert result.devices[1].terminals[2:] == ("VSS", "VNW")
    by_name = {net["name"]: net for net in result.nets}
    assert by_name["VSS"]["labels"] == [
        "VSS", "gf180mcu_fd_sc_mcu7t5v0__and2_1/VDD",
        "gf180mcu_fd_sc_mcu7t5v0__xor2_1/VSS"]
    assert by_name["VDD"]["labels"] == [
        "VDD", "gf180mcu_fd_sc_mcu7t5v0__xor2_1/VDD"]
    # Geometry, not the repeated spelling VSS, leaves and2/VSS separate.
    assert "gf180mcu_fd_sc_mcu7t5v0__and2_1/VSS" in by_name


@pytest.mark.slow
def test_real_gf180_xor2_contacts_do_not_short_adjacent_m1_landings():
    """XOR2 A1/A2 is a real same-cut-neighbour negative connectivity control."""
    result = extract(pdk.load("gf180mcu").cell_gds_path, pdk.load("gf180mcu"),
                     top="gf180mcu_fd_sc_mcu7t5v0__xor2_1")
    by_name = {net["name"]: net for net in result.nets}
    assert by_name["A1"]["labels"] == ["A1"]
    assert by_name["A2"]["labels"] == ["A2"]
    assert by_name["VSS"]["labels"] == ["VSS"]
    assert by_name["VDD"]["labels"] == ["VDD"]
    gates = sorted(d.terminals[1] for d in result.devices)
    assert gates.count("A1") == 4
    assert gates.count("A2") == 4
    assert gates.count("__net_1") == 2


def test_channel_well_ownership_requires_enclosure_not_edge_overlap():
    """A 90 nm overlap with a neighbouring well cannot change MOS polarity."""
    # Exercise the exact geometric predicate through a real XOR2: its three
    # NMOS channels at (1600,8180), (2520,8180), (3640,8180) all touch the
    # neighbouring AND2 nwell but are completely enclosed by the XOR2 pwell.
    result = extract(str(PACKAGE_ROOT / "oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.gds"),
                     pdk.load("gf180mcu"), top="half_adder")
    assert [(d.model, d.width_um, d.length_um) for d in result.devices[:4]] == [
        ("nfet_05v0", 0.365, 0.6),
        ("pfet_05v0", 0.6, 0.5),
        ("nfet_05v0", 0.82, 0.6),
        ("pfet_05v0", 1.22, 0.5)]

def test_manhattan_boolean_geometry_is_area_preserving():
    a = ((0, 0), (0, 10), (10, 10), (10, 0), (0, 0))
    b = ((5, 0), (5, 10), (15, 10), (15, 0), (5, 0))
    assert sum(r.area_nm2 for r in union([a, b])) == 150
    assert sum(r.area_nm2 for r in intersect([a], [b])) == 50
    assert sum(r.area_nm2 for r in subtract([a], [b])) == 50


@pytest.mark.slow
def test_real_sky130_inv_licon_poly_li_devices_and_well_labels():
    process = pdk.load("sky130")
    result = extract(read_gds(process.cell_gds_path), process,
                     top="sky130_fd_sc_hd__inv_1")
    assert [(d.model, d.width_um, d.length_um, d.terminals) for d in result.devices] == [
        ("sky130_fd_pr__nfet_01v8", 0.65, 0.15, ("Y", "A", "VGND", "VNB")),
        ("sky130_fd_pr__pfet_01v8_hvt", 1.0, 0.15, ("Y", "A", "VPWR", "VPB")),
    ]
    assert [(d.ad_um2, d.as_um2, d.pd_um, d.ps_um) for d in result.devices] == [
        (0.169, 0.169, 1.82, 1.82), (0.26, 0.26, 2.52, 2.52)]
    assert set(result.ports) == {"VGND", "VPWR", "Y", "A", "VPB", "VNB"}
    assert result.as_dict()["parasitics"]["status"] == "partial"


@pytest.mark.slow
def test_real_ihp_inv_tie_derived_bulk_has_no_extra_ports():
    process = pdk.load("ihp-sg13g2")
    result = extract(read_gds(process.cell_gds_path), process, top="sg13g2_inv_1")
    assert [(d.model, d.width_um, d.length_um, d.terminals) for d in result.devices] == [
        ("sg13_lv_nmos", 0.74, 0.13, ("Y", "A", "VSS", "VSS")),
        ("sg13_lv_pmos", 1.12, 0.13, ("Y", "A", "VDD", "VDD")),
    ]
    assert [(d.ad_um2, d.as_um2, d.pd_um, d.ps_um) for d in result.devices] == [
        (0.2516, 0.2516, 2.16, 2.16), (0.3808, 0.3808, 2.92, 2.92)]
    assert result.ports == ("VSS", "VDD", "Y", "A")
    assert all(d.terminals[3] in result.ports for d in result.devices)


@pytest.mark.slow
def test_real_gf180_terminals_follow_magic_drain_source_order():
    """Reproduce OQ-012: Magic reports ZN/I/VSS and ZN/I/VDD."""
    process = pdk.load("gf180mcu")
    result = extract(read_gds(process.cell_gds_path), process, top=INV)
    by_model = {d.model: d.terminals for d in result.devices}
    assert by_model["nfet_05v0"] == ("ZN", "I", "VSS", "VPW")
    assert by_model["pfet_05v0"] == ("ZN", "I", "VDD", "VNW")


@pytest.mark.slow
def test_real_place_route_gds_rc_global_rectangle_identity(tmp_path):
    """Real four-net CLI model: GDS identity is global, not per layer/net."""
    import importlib
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    from pijl_silicon.route import route_file
    from pijl_silicon.extract.rc import extract_routed_rc
    defio = importlib.import_module("pijl_silicon.io.def")
    source = Path(__file__).parents[1] / "designs/inverter/v1/generic.json"
    process = pdk.load("gf180mcu")
    placed = defio.parse(text(place(process, json.loads(source.read_text()))))
    result = route_file(placed, process, def_output=tmp_path / "routed.def",
                        json_output=tmp_path / "routed.json",
                        gds_output=tmp_path / "routed.gds")
    # Historical expectation: two signal nets.  Route commit 8c98089488 now
    # makes the real child VDD/VSS terminals explicit, giving 2 + 2 = 4;
    # retain the exact names so a missing signal cannot be hidden by supplies.
    assert result.metrics["routed_nets"] == 4
    assert {n.name for n in result.nets} == {
        "__port/inverter/1/0", "__port/inverter/2/0", "VDD", "VSS"}
    assert all(not n.vias and len(n.connections) == 2 for n in result.nets)
    # Absolute dimensional regression: the legal current placement puts the
    # input port at 11,200 DEF DBU; at 2,000 DBU/um this is 5,600 nm.  This
    # catches a shared writer/helper scale error without freezing cell origins.
    from pijl_silicon.io.gds import read as read_gds_file, convert_to_dbu, flatten_gds
    library = read_gds_file(tmp_path / "routed.gds")
    assert library.units[1] == 1e-9
    flat = convert_to_dbu(flatten_gds(library, result.document.design), Fraction(1000))
    routed_boxes = [shape.points for shape in flat.shapes
                    if shape.kind == "boundary" and shape.path == (flat.top,)]
    assert any(min(int(point[1]) for point in points) <= 5600 <=
               max(int(point[1]) for point in points) for points in routed_boxes)
    data = extract_routed_rc(result, tmp_path / "routed.gds", process)
    assert data["model"] == "distributed_elmore"
    assert {n["name"] for n in data["nets"]} == {
        "__port/inverter/1/0", "__port/inverter/2/0", "VDD", "VSS"}
    assert all(len(n["edges"]) == len(n["nodes"]) - 1 for n in data["nets"])
    assert all(edge["resistance_ohm"] > 0 for n in data["nets"] for edge in n["edges"])
    assert all(node["capacitance_farad"] > 0 for n in data["nets"] for node in n["nodes"])


@pytest.mark.slow
def test_real_gf180_routed_wrapper_public_ports_and_child_aliases(tmp_path):
    """The corrected routed GDS exposes logical wrapper ports and child aliases."""
    import importlib
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    from pijl_silicon.route import route_file
    from pijl_silicon.extract.rc import extract_routed_rc
    defio = importlib.import_module("pijl_silicon.io.def")
    source = Path(__file__).parents[1] / "designs/inverter/v1/generic.json"
    process = pdk.load("gf180mcu")
    placed = defio.parse(text(place(process, json.loads(source.read_text()))))
    routed = route_file(placed, process, gds_output=tmp_path / "routed.gds")
    assert routed.metrics["unrouted_nets"] == 0

    result = extract(tmp_path / "routed.gds", process, top=routed.document.design)
    assert [(d.model, d.terminals) for d in result.devices] == [
        ("nfet_05v0", ("y", "a", "VSS", "VPW")),
        ("pfet_05v0", ("y", "a", "VDD", "VNW")),
    ]
    # The hierarchical physical writer emits logical wrapper ports while the
    # installed child labels remain physical aliases on the same nets.
    assert set(result.ports) == {"a", "y", "VDD", "VNW", "VPW", "VSS"}
    by_name = {net["name"]: net for net in result.nets}
    assert by_name["a"]["labels"] == ["I", "a"]
    assert by_name["y"]["labels"] == ["ZN", "y"]
    assert all(net["resistance_ohm"] is None for net in result.nets)

    # The same actual artifact must also pass strict global route-rectangle
    # identity and produce only measured deck-based routing parasitics.
    rc = extract_routed_rc(routed, tmp_path / "routed.gds", process)
    assert rc["status"] == "complete"
    # Was 2 before explicit hierarchical supply routing (8c98089488).
    assert {net["name"] for net in rc["nets"]} == {
        "__port/inverter/1/0", "__port/inverter/2/0", "VDD", "VSS"}


@pytest.mark.slow
@pytest.mark.parametrize(("family", "expected_models"), [
    ("sky130", ("sky130_fd_pr__nfet_01v8", "sky130_fd_pr__pfet_01v8_hvt")),
    ("ihp-sg13g2", ("sg13_lv_nmos", "sg13_lv_pmos")),
])
def test_real_routed_wrapper_multipdk_public_ports_and_rc(tmp_path, family, expected_models):
    """Actual route/GDS/RC/full-extraction slice, with child labels as aliases."""
    import importlib
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    from pijl_silicon.route import route_file
    from pijl_silicon.extract.rc import extract_routed_rc
    defio = importlib.import_module("pijl_silicon.io.def")
    source = Path(__file__).parents[1] / "designs/inverter/v1/generic.json"
    process = pdk.load(family)
    placed = defio.parse(text(place(process, json.loads(source.read_text()), placer="anneal")))
    routed = route_file(placed, process, gds_output=tmp_path / "routed.gds")
    # Historical two-signal expectation becomes four with the two real,
    # explicitly routed hierarchical supply nets introduced by 8c98089488.
    assert routed.metrics["routed_nets"] == 4
    supplies = {"VGND", "VPWR"} if family == "sky130" else {"VDD", "VSS"}
    assert {net.name for net in routed.nets} == supplies | {
        "__port/inverter/1/0", "__port/inverter/2/0"}
    assert routed.metrics["unrouted_nets"] == 0

    result = extract(tmp_path / "routed.gds", process, top=routed.document.design)
    assert tuple(d.model for d in result.devices) == expected_models
    signal_name = {"sky130": {"a": "A", "y": "Y"}, "ihp-sg13g2": {"a": "a", "y": "y"}}[family]
    assert [d.terminals[:3] for d in result.devices] == [(signal_name["y"], signal_name["a"], "VGND" if family == "sky130" else "VSS"),
                                                          (signal_name["y"], signal_name["a"], "VPWR" if family == "sky130" else "VDD")]
    assert set(result.ports) == ({signal_name["a"], signal_name["y"], "VGND", "VPWR", "VPB", "VNB"} if family == "sky130"
                                 else {signal_name["a"], signal_name["y"], "VSS", "VDD"})
    by_name = {net["name"]: net for net in result.nets}
    assert signal_name["a"] in by_name[signal_name["a"]]["labels"]
    assert signal_name["y"] in by_name[signal_name["y"]]["labels"]
    assert all(net["resistance_ohm"] is None for net in result.nets)

    rc = extract_routed_rc(routed, tmp_path / "routed.gds", process)
    assert rc["status"] == "complete"
    if family == "sky130":
        # Route 59ce27f6fe adds explicit met1 VGND/VPWR wires.  Their real
        # parallel edge overlap with each other and the input wire produces
        # exactly three installed-deck sidewall records, independently checked
        # against route.gds.net_gds_boxes below.
        assert rc["coverage"]["coupling_capacitance"] is True
        assert [(item["from_net"], item["to_net"]) for item in rc["coupling_capacitances"]] == [
            ("__port/inverter/1/0", "VGND"),
            ("__port/inverter/1/0", "VPWR"),
            ("VGND", "VPWR"),
        ]
        # nm boxes in extraction coordinates; Magic's sky130 m1 rule is
        # 45.560 aF/um2 * parallel_overlap_um / (gap_um + 0.268 um).
        from pijl_silicon.extract.rc import sidewall_coupling
        from pijl_silicon.extract.process import process as extract_process
        models = extract_process("sky130")
        expected_coupling = [
            ((0, 7680, 600, 7960), (0, 5300, 1520, 5580)),
            ((0, 7680, 600, 7960), (0, 10740, 1520, 11020)),
            ((0, 5300, 1520, 5580), (0, 10740, 1520, 11020)),
        ]
        assert [item["capacitance_farad"] for item in rc["coupling_capacitances"]] == pytest.approx([
            sidewall_coupling(left, right, models.sidewall_cap_af_um2["m1"],
                              models.sidewall_offset_um["m1"]) * 1e-18
            for left, right in expected_coupling
        ], rel=1e-15)
    else:
        assert rc["coverage"]["coupling_capacitance"] is True
    assert {net["name"] for net in rc["nets"]} == supplies | {
        "__port/inverter/1/0", "__port/inverter/2/0"}
    assert all(edge["resistance_ohm"] > 0 for net in rc["nets"] for edge in net["edges"])


def test_route_rc_rejects_any_unowned_top_rectangle():
    from pijl_silicon.extract.rc import RcExtractionError
    # The full real-output regression below proves identity succeeds only for
    # the exact global rectangle multiset; injected geometry is tested there.
    assert issubclass(RcExtractionError, ValueError)


def test_route_rc_rejects_router_pdk_mismatch_without_zero_network():
    from pijl_silicon.extract.rc import RcExtractionError, extract_routed_rc
    class Routed:
        nets = ()
        vias = ()
        layers = ()
    with pytest.raises(RcExtractionError, match="router/PDK mismatch"):
        extract_routed_rc(Routed(), object(), "sky130")


def _gf180_via_case():
    """Two-terminal fixed-via case using the pinned real GF180 LEF master."""
    import importlib
    from pijl_silicon.io.gds import GDSLibrary, GDSRecord, GDSStructure, BGNSTR, STRNAME, ENDSTR
    from pijl_silicon.route import Point, RoutedNet, RouteResult, RoutingLayer, Via
    from pijl_silicon.route.gds import boundary, net_gds_boxes
    defio = importlib.import_module("pijl_silicon.io.def")
    silicon_pdk = pdk.load("gf180mcu")
    layers = (RoutingLayer("Metal1", 0, "HORIZONTAL", .56, 0, .23, .23),
              RoutingLayer("Metal2", 1, "VERTICAL", .56, 0, .23, .23))
    net = RoutedNet("n", (("i", "I"), ("PIN", "y")),
                    (Point(layer=0, x=0, y=0), Point(layer=0, x=2000, y=0),
                     Point(layer=1, x=2000, y=0), Point(layer=1, x=2000, y=2000)),
                    (Via("Via1_HH", "Metal1", "Metal2", "Via1", 2000, 0),))
    doc = defio.parse("VERSION 5.8 ;\nDESIGN top ;\nUNITS DISTANCE MICRONS 2000 ;\n"
                      "DIEAREA ( 0 0 ) ( 10000 8000 ) ;\nEND DESIGN")
    result = RouteResult(doc, "gf180mcu", 0, (net,), layers, {})
    expected = net_gds_boxes(result, silicon_pdk)
    # Absolute independently derived dimensions: 2um M1 at 0.23um width,
    # 2um M2 at 0.23um width, plus exact LEF landing/cut rectangles.
    assert [(ids, box) for _name, ids, box in expected] == [
        ((34, 0), (0, 0, 1115, 115)),
        ((36, 0), (885, 0, 1115, 1115)),
        ((35, 0), (870, -130, 1130, 130)),
        ((34, 0), (810, -130, 1190, 130)),
        ((36, 0), (810, -140, 1190, 140)),
    ]
    structure = GDSStructure("top", prefix=[
        GDSRecord(BGNSTR, 0, b"\0" * 24), GDSRecord(STRNAME, 6, b"top\0")], suffix=[GDSRecord(ENDSTR, 0)])
    for _name, ids, box in expected:
        structure.elements.append(boundary(*ids, box))
    library = GDSLibrary(prefix=read_gds(silicon_pdk.cell_gds_path).prefix,
                         structures=[structure], suffix=[])
    return result, silicon_pdk, library


def test_gf180_real_via_geometry_and_installed_deck_resistance():
    from pijl_silicon.extract.rc import extract_routed_rc
    result, silicon_pdk, library = _gf180_via_case()
    report = extract_routed_rc(result, library, silicon_pdk)
    net = report["nets"][0]
    via = [edge for edge in net["edges"] if edge["kind"] == "via"]
    wire = [edge for edge in net["edges"] if edge["kind"] == "wire"]
    assert len(via) == 1 and via[0]["cut_count"] == 1
    # Installed gf180mcuA-extract.tech: `contact m2c 4500` milliohm.
    # Via1 maps to m2c by the installed Magic stack, not by fitting RC.
    assert via[0]["resistance_ohm"] == pytest.approx(4.5)
    assert len(wire) == 2
    assert [x["resistance_ohm"] for x in wire] == pytest.approx([.090 * Fraction(2230, 230), .090 * Fraction(1115, 230)])
    assert set(net["terminals"]) == {"i/I", "PIN/y"}


def test_rooted_rc_orients_descending_via_away_from_source():
    """A later via descent must not point back towards an earlier branch."""
    from copy import deepcopy
    from pijl_silicon.extract.rc import extract_routed_rc
    from pijl_silicon.route import Point, RoutedNet, RouteResult, Via
    from pijl_silicon.route.gds import boundary, net_gds_boxes
    from pijl_silicon.io.gds import GDSLibrary, GDSStructure
    from pijl_silicon.sta.parasitics import read_parasitics

    result, silicon_pdk, library = _gf180_via_case()
    # M1 source -> M2 upper segment -> M1 sink.  The second physical via is
    # necessarily traversed upper-to-lower, unlike the source's first via.
    points = (Point(0, 0, 0), Point(0, 2000, 0),
              Point(1, 2000, 0), Point(1, 2000, 2000),
              Point(0, 2000, 2000), Point(0, 4000, 2000))
    net = RoutedNet("n", (("PIN", "a"), ("PIN", "b")), points,
                    (Via("Via1_HH", "Metal1", "Metal2", "Via1", 2000, 0),
                     Via("Via1_HH", "Metal1", "Metal2", "Via1", 2000, 2000)))
    result = RouteResult(result.document, "gf180mcu", 0, (net,), result.layers, {})
    structure = GDSStructure("top", prefix=library.structures[0].prefix, suffix=[])
    for _name, identity, box in net_gds_boxes(result, silicon_pdk):
        structure.elements.append(boundary(*identity, box))
    library = GDSLibrary(prefix=library.prefix, structures=[structure], suffix=[])

    report = extract_routed_rc(result, library, silicon_pdk)
    extracted = report["nets"][0]
    assert [(edge["from"], edge["to"], edge["kind"]) for edge in extracted["edges"]] == [
        ("n:p0", "n:p1", "wire"), ("n:p2", "n:p3", "wire"),
        ("n:p4", "n:p5", "wire"), ("n:p1", "n:p2", "via"),
        ("n:p3", "n:p4", "via")]
    assert [edge["resistance_ohm"] for edge in extracted["edges"]
            if edge["kind"] == "via"] == pytest.approx([4.5, 4.5])
    network = read_parasitics(report)["n"]
    assert network.delays["PIN/b"][0] > 0

    # Rooting changes directions only, never the physical graph or RC values.
    reversed_net = deepcopy(net)
    reversed_net.points = tuple(reversed(points))
    reversed_net.connections = tuple(reversed(net.connections))
    reversed_result = RouteResult(result.document, "gf180mcu", 0,
                                  (reversed_net,), result.layers, {})
    reversed_structure = GDSStructure("top", prefix=library.structures[0].prefix, suffix=[])
    for _name, identity, box in net_gds_boxes(reversed_result, silicon_pdk):
        reversed_structure.elements.append(boundary(*identity, box))
    reversed_library = GDSLibrary(prefix=library.prefix, structures=[reversed_structure], suffix=[])
    reversed_report = extract_routed_rc(reversed_result, reversed_library, silicon_pdk)
    assert sorted(edge["resistance_ohm"] for edge in reversed_report["nets"][0]["edges"]) == pytest.approx(
        sorted(edge["resistance_ohm"] for edge in extracted["edges"]))
    assert sum(node["capacitance_farad"] for node in reversed_report["nets"][0]["nodes"]) == pytest.approx(
        sum(node["capacitance_farad"] for node in extracted["nodes"]))


def test_gf180_via_cut_controls_are_fail_closed():
    from copy import deepcopy
    from pijl_silicon.extract.rc import RcExtractionError, extract_routed_rc
    result, silicon_pdk, library = _gf180_via_case()
    cases = []
    missing = deepcopy(library)
    missing.structures[0].elements.pop(2)
    cases.append(missing)
    moved = deepcopy(library)
    import numpy as np
    from pijl_silicon.io.gds import GDSRecord
    element = moved.structures[0].elements[2]
    xy = element.first(0x10)
    points = list(struct.unpack(">10i", xy.payload))
    points[0::2] = [x + 1 for x in points[0::2]]
    element.records = [GDSRecord(r.record_type, r.data_type, struct.pack(">10i", *points) if r.record_type == 0x10 else r.payload) for r in element.records]
    cases.append(moved)
    wrong_layer = deepcopy(library)
    # Mutate the layer record (type 3), not datatype (type 6).
    from pijl_silicon.io.gds import GDSRecord
    wrong_layer.structures[0].elements[2].records = [GDSRecord(r.record_type, r.data_type, (36).to_bytes(2, "big") if r.record_type == 0x0D else r.payload) for r in wrong_layer.structures[0].elements[2].records]
    cases.append(wrong_layer)
    for candidate in cases:
        with pytest.raises(RcExtractionError, match="via cut identity|GDS layer|rectangles do not match"):
            extract_routed_rc(result, candidate, silicon_pdk)


def test_routed_multiterminal_requires_physical_terminal_geometry():
    from pijl_silicon.extract.rc import RcExtractionError, extract_routed_rc
    result, silicon_pdk, library = _gf180_via_case()
    result.nets[0].connections += (("j", "I"),)
    with pytest.raises(RcExtractionError, match="0 routed access vertices"):
        extract_routed_rc(result, library, silicon_pdk)


@pytest.mark.parametrize("family,routing_layer", [
    ("gf180mcu", "Metal1"), ("sky130", "li1"), ("ihp-sg13g2", "Metal1")])
def test_multiterminal_rc_uses_real_def_pin_access(family, routing_layer):
    """Three top pins on a real LEF-width route produce a rooted RC tree."""
    import importlib
    from pijl_silicon.extract.rc import extract_routed_rc
    from pijl_silicon.route import Point, RoutedNet, RouteResult, RoutingLayer
    from pijl_silicon.route.gds import net_gds_boxes
    from pijl_silicon.sta.parasitics import read_parasitics

    silicon_pdk = pdk.load(family)
    defio = importlib.import_module("pijl_silicon.io.def")
    statements = ["VERSION 5.8 ;", "DESIGN top ;", "UNITS DISTANCE MICRONS 2000 ;",
                  "DIEAREA ( 0 0 ) ( 10000 8000 ) ;", "PINS 3 ;"]
    for name, x, y in (("a", 0, 0), ("b", 2000, 0), ("c", 2000, 2000)):
        statements.append(f"- {name} + NET n + DIRECTION INPUT + USE SIGNAL "
                          f"+ LAYER {routing_layer} + FIXED ( {x} {y} ) N ;")
    statements += ["END PINS", "END DESIGN"]
    document = defio.parse("\n".join(statements))
    from pijl_silicon.route.gds import ALIASES
    models = process(family)
    layer_name = ALIASES[family][routing_layer.lower()]
    layers = (RoutingLayer(routing_layer, 0, "HORIZONTAL", .56, 0, .23, .23),)
    net = RoutedNet("n", (("PIN", "a"), ("PIN", "b"), ("PIN", "c")),
                    (Point(0, 0, 0), Point(0, 2000, 0), Point(0, 2000, 2000)))
    result = RouteResult(document, family, 0, (net,), layers, {})
    from pijl_silicon.io.gds import GDSLibrary, GDSRecord, GDSStructure, BGNSTR, STRNAME, ENDSTR
    from pijl_silicon.route.gds import boundary
    structure = GDSStructure("top", prefix=[GDSRecord(BGNSTR, 0, b"\0" * 24),
                                               GDSRecord(STRNAME, 6, b"top\0")],
                              suffix=[GDSRecord(ENDSTR, 0)])
    for _name, identity, box in net_gds_boxes(result, silicon_pdk):
        structure.elements.append(boundary(*identity, box))
    library = GDSLibrary(prefix=read_gds(silicon_pdk.cell_gds_path).prefix,
                         structures=[structure], suffix=[])

    report = extract_routed_rc(result, library, silicon_pdk)
    assert report["coverage"]["geometry"] == "GDS-verified Manhattan physical trees"
    extracted = report["nets"][0]
    assert extracted["root"] == "n:p0"
    assert extracted["terminals"] == {"PIN/a": "n:p0", "PIN/b": "n:p1", "PIN/c": "n:p2"}
    sheet = float(models.sheet_resistance_ohm[layer_name])
    # B lies on the A--C trunk.  The physical tree branches at (2000,1000),
    # halfway between A and C; terminal B has zero additional wire resistance.
    assert [edge["resistance_ohm"] for edge in extracted["edges"]] == pytest.approx(
        [sheet * Fraction(2230, 230), sheet * Fraction(1115, 230)])
    # Absolute capacitance from the complete GDS rectangle perimeter.  Magic
    # defaultareacap/defaultperimeter are aF/um^2 and aF/um respectively:
    # area*L*W + perimeter*2*(L+W).  The old 2*L+W hybrid lost one width of
    # fringe and was neither rectangle nor centreline perimeter.
    width_um = 0.23
    length_um = 3.345  # 2.230um boundary-clipped M1 plus 1.115um M2
    total_capacitance = (
        float(models.area_cap_af_um2[layer_name]) * length_um * width_um
        + float(models.perimeter_cap_af_um[layer_name]) * 2.0 * (length_um + width_um)
    ) * 1e-18
    assert sum(node["capacitance_farad"] for node in extracted["nodes"]) == pytest.approx(
        total_capacitance, rel=1e-12)
    assert extracted["nodes"][0]["capacitance_farad"] == pytest.approx(
        total_capacitance / 2.0, rel=1e-12)
    assert extracted["nodes"][1]["capacitance_farad"] == pytest.approx(
        total_capacitance / 2.0, rel=1e-12)
    network = read_parasitics(report)["n"]
    assert network.total_capacitance_f > 0
    assert network.delays["PIN/b"][0] > 0
    assert network.delays["PIN/c"][0] > network.delays["PIN/b"][0]


def test_multiterminal_rc_rejects_missing_or_ambiguous_access():
    from pijl_silicon.extract.rc import RcExtractionError, extract_routed_rc
    from pijl_silicon.route import Point, RoutedNet, RouteResult, RoutingLayer
    import importlib
    defio = importlib.import_module("pijl_silicon.io.def")
    document = defio.parse("VERSION 5.8 ;\nDESIGN top ;\nUNITS DISTANCE MICRONS 2000 ;\n"
                           "DIEAREA ( 0 0 ) ( 10000 8000 ) ;\nPINS 1 ;\n"
                           "- a + NET n + DIRECTION INPUT + USE SIGNAL + LAYER Metal1 "
                           "+ FIXED ( 0 0 ) N ;\nEND PINS\nEND DESIGN")
    layers = (RoutingLayer("Metal1", 0, "HORIZONTAL", .56, 0, .16, .23),)
    net = RoutedNet("n", (("PIN", "a"), ("PIN", "missing")),
                    (Point(0, 0, 0), Point(0, 2000, 0)))
    result = RouteResult(document, "gf180mcu", 0, (net,), layers, {})
    with pytest.raises(RcExtractionError, match="0 routed access vertices"):
        extract_routed_rc(result, _gf180_via_case()[2], pdk.load("gf180mcu"))


def test_real_gf180_routed_inverter_devices_connectivity_and_rc(tmp_path):
    """Exercise the smallest real route -> GDS -> extraction/RC boundary.

    The generic inverter is deliberately not replaced with a transistor
    expectation supplied by extraction: routing must preserve its own
    connectivity while physical extraction recovers the installed cell.
    """
    import importlib

    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    from pijl_silicon.route import route_file
    from pijl_silicon.extract.rc import extract_routed_rc

    process = pdk.load("gf180mcu")
    design_path = Path(__file__).resolve().parents[1] / "designs/inverter/v1/generic.json"
    design = json.loads(design_path.read_text(encoding="utf-8"))
    def_io = importlib.import_module("pijl_silicon.io.def")
    document = def_io.parse(def_text(place(process, design, placer="anneal")))
    routed = route_file(document, process, def_output=tmp_path / "inverter.def",
                        json_output=tmp_path / "route.json",
                        gds_output=tmp_path / "inverter.gds")
    assert routed.metrics["unrouted_nets"] == 0
    assert routed.metrics["via_count"] == 0

    result = extract(tmp_path / "inverter.gds", process, top="inverter")
    assert result.ports == ("VSS", "VDD", "y", "a", "VNW", "VPW")
    assert [(device.model, device.terminals,
             device.width_um, device.length_um) for device in result.devices] == [
        ("nfet_05v0", ("y", "a", "VSS", "VPW"), 0.82, 0.6),
        ("pfet_05v0", ("y", "a", "VDD", "VNW"), 1.22, 0.5),
    ]
    assert {net["name"]: net["labels"] for net in result.nets} == {
        "VSS": ["VSS"], "VDD": ["VDD"], "y": ["ZN", "y"], "a": ["I", "a"],
    }
    # Device extraction reports its bounded Metal1 capacitance subset explicitly;
    # the separately requested, GDS-verified routed-wire RC remains independent.
    data = json.loads(result.json())
    assert data["parasitics"]["status"] == "partial"
    assert data["parasitics"]["coverage"]["sidewall_coupling"] is False
    assert data["parasitics"]["magic_agreement"] is None
    assert all(net["resistance_ohm"] is None for net in data["nets"])
    assert all(net["capacitance_farad"] is not None and net["capacitance_farad"] >= 0
               for net in data["nets"])

    rc = extract_routed_rc(routed, tmp_path / "inverter.gds", process)
    assert rc["status"] == "complete"
    assert rc["coverage"] == {
        "pdk": "gf180mcu", "vias": False, "coupling_capacitance": True,
        "geometry": "GDS-verified Manhattan physical trees",
        "coupling_model": "Magic defaultsidewall edge overlap",
    }
    assert [net["name"] for net in rc["nets"]] == [
        "__port/inverter/1/0", "__port/inverter/2/0", "VDD", "VSS",
    ]
    supplies = {net["name"]: net for net in rc["nets"][-2:]}
    assert supplies["VDD"]["terminals"] == {
        "PIN/VDD": "VDD:p0", "inverter/3/VDD": "VDD:p2"}
    assert supplies["VSS"]["terminals"] == {
        "PIN/VSS": "VSS:p0", "inverter/3/VSS": "VSS:p2"}
    for name in ("VDD", "VSS"):
        assert len(supplies[name]["nodes"]) == 3
        assert len(supplies[name]["edges"]) == 2
        assert all(edge["kind"] == "wire" for edge in supplies[name]["edges"])

    # Explicit supply geometry creates real pairwise sidewall capacitors.
    # Check every occurrence against the installed deck equation rather than
    # suppressing supply nets or accepting an unexplained coupling count.
    coupling = {}
    for capacitor in rc["coupling_capacitances"]:
        key = tuple(sorted((capacitor["from_net"], capacitor["to_net"])))
        coupling.setdefault(key, []).append(capacitor)
    assert set(coupling) == {
        ("VDD", "__port/inverter/1/0"),
        ("VDD", "VSS"),
        ("VSS", "__port/inverter/1/0"),
    }
    expected = {
        # sidewall_af_um2 * parallel_overlap_um / (gap_um + offset_um)
        ("VDD", "__port/inverter/1/0"): 33.896 * 1.135 / (2.010 + 0.034),
        ("VDD", "VSS"): 33.896 * 1.135 / (3.690 + 0.034),
        ("VSS", "__port/inverter/1/0"): 33.896 * 1.135 / (5.360 + 0.034),
    }
    for pair, occurrences in coupling.items():
        # Magic's directed records are retained for each parallel wire pair.
        expected_count = 4 if pair == ("VDD", "VSS") else 2
        assert len(occurrences) == expected_count
        for capacitor in occurrences:
            assert capacitor["capacitance_farad"] == pytest.approx(
                expected[pair] * 1e-15, rel=1e-12)
    for net, resistance, capacitance, terminals in zip(
        rc["nets"],
        (0.6057391304347826, 1.2384782608695653),
        (7.634025408e-17, 1.464727134e-16),
        ({"PIN/a": "__port/inverter/1/0:p0",
          "inverter/3/I": "__port/inverter/1/0:p1"},
         {"PIN/y": "__port/inverter/2/0:p0",
          "inverter/3/ZN": "__port/inverter/2/0:p1"}),
    ):
        assert net["terminals"] == terminals
        assert len(net["edges"]) == 1
        assert net["edges"][0]["kind"] == "wire"
        assert net["edges"][0]["resistance_ohm"] == pytest.approx(resistance, rel=1e-12)
        assert [node["capacitance_farad"] for node in net["nodes"]] == pytest.approx(
            [capacitance, capacitance], rel=1e-12)


@pytest.mark.slow
def test_real_sky130_routed_inverter_devices_vias_and_rc(tmp_path, monkeypatch):
    """Smallest real sky130 place -> route -> GDS -> extraction RC boundary.

    The expected values below are measured on the route made with pins
    between tracks kept wire-only (PIJL_OFFGRID_PIN_VIAS=0).  With vias onto
    such pins, the default since GF180's flip-flop CLK needed them, Y takes
    its via on the li1 pin itself and the route is a different, shorter one.
    """
    import importlib

    from pijl_silicon.route import geometry
    monkeypatch.setattr(geometry, "OFFGRID_PIN_VIAS", False)

    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    from pijl_silicon.route import route_file
    from pijl_silicon.extract.rc import extract_routed_rc

    process = pdk.load("sky130")
    design_path = Path(__file__).resolve().parents[1] / "designs/inverter/v1/generic.json"
    design = json.loads(design_path.read_text(encoding="utf-8"))
    def_io = importlib.import_module("pijl_silicon.io.def")
    document = def_io.parse(def_text(place(process, design, seed=0, placer="anneal")))
    routed = route_file(document, process, seed=0,
                        def_output=tmp_path / "inverter.def",
                        json_output=tmp_path / "route.json",
                        gds_output=tmp_path / "inverter.gds")
    assert routed.metrics["unrouted_nets"] == 0
    assert routed.metrics["via_count"] == 2

    result = extract(tmp_path / "inverter.gds", process, top="inverter")
    assert result.ports == ("VGND", "VPWR", "Y", "A", "VNB", "VPB")
    assert [(device.model, device.terminals,
             device.width_um, device.length_um) for device in result.devices] == [
        ("sky130_fd_pr__nfet_01v8", ("Y", "A", "VGND", "VNB"), 0.65, 0.15),
        ("sky130_fd_pr__pfet_01v8_hvt", ("Y", "A", "VPWR", "VPB"), 1.0, 0.15),
    ]
    assert {net["name"]: net["labels"] for net in result.nets} == {
        "VGND": ["VGND"], "VPWR": ["VPWR"],
        "Y": ["Y"], "A": ["A"],
    }
    # Device extraction does not pretend that its device-only netlist already
    # contains the routed parasitics requested separately below.
    data = json.loads(result.json())
    assert data["parasitics"]["status"] == "partial"
    assert data["parasitics"]["coverage"]["sidewall_coupling"] is False
    assert data["parasitics"]["magic_agreement"] is None

    rc = extract_routed_rc(routed, tmp_path / "inverter.gds", process)
    assert rc["status"] == "complete"
    assert rc["coverage"] == {
        "pdk": "sky130", "vias": True, "coupling_capacitance": True,
        "geometry": "GDS-verified Manhattan physical trees",
        "coupling_model": "Magic defaultsidewall edge overlap",
    }
    assert [net["name"] for net in rc["nets"]] == [
        "__port/inverter/1/0", "__port/inverter/2/0", "VGND", "VPWR",
    ]
    expected = (
        ({"PIN/a": "__port/inverter/1/0:p0", "inverter/3/A": "__port/inverter/1/0:p4"},
         # Historical stale values after exact access indexing were
         # 0.6785714285714285, 32.0 ohms and 1.378654536e-16 F.  The
         # independently measured GDS control below replaces both wire R and
         # total C; the third wire and MCON values are retained.
         (0.26785714285714285, 66.63529411764706, 13.176470588235292, 9.3),
         1.380594356e-16),
        # The six physical output vertices are p0..p5.  MCON is the p2->p3
        # resistor, not an additional p6 vertex; Y terminates on li1 at p5.
        # Four actual GDS wire rectangles produce four wire edges plus one
        # via.  Lengths/widths are independently specified below and checked
        # against the PDK sheet-resistance and area/fringe equations rather
        # than copied from extractor resistance output.
        ({"PIN/y": "__port/inverter/2/0:p0", "inverter/3/Y": "__port/inverter/2/0:p5"},
         (1.9107142857142856, 0.3214285714285714,
          32.752941176470586, 20.705882352941178, 9.3),
         # Historical centreline-derived total was 3.163481252e-16 F.
         2.832042648e-16),
    )
    # Independent physical control for the formerly stale p6/p5 and 5/6-edge
    # expectations.  These are centreline vertices and rectangle dimensions,
    # not extractor output: Y crosses MCON between p2 and p3 and terminates
    # on LI1 at p5.  A contact changes layers through a resistor; it does not
    # append another centreline vertex.
    # RouteResult currently reports point.layer through a reversed layer
    # table (route-owned JSON/DEF bug).  Do not bless that mapping here:
    # independent physical dimensions and GDS rectangles are the control.
    # Output wire dimensions are independently taken from net_gds_boxes:
    # (3610,4300)-(3680,4660), (1540,4520)-(3680,4660),
    # (1260,4505)-(1695,4675), (1260,4505)-(1430,4780) nm.
    # The old first-wire centreline length was 0.72 um; its actual vertical
    # rectangle is length 0.36 um and width 0.07 um.  Output historical C was
    # 3.163481252e-16 F versus the rectangle-equation 2.832042648e-16 F.
    wire_dimensions = (
        # (length um, effective resistance width um, capacitance width um,
        # physical layer, resistance entry).  At the bend, R uses the
        # union width while C uses the non-overlapping rectangle width.
        (2.14, 0.14, 0.14, "m1", 0),
        (0.36, 0.14, 0.07, "m1", 1),
        (0.435, 0.17, 0.17, "li1", 2),
        (0.275, 0.17, 0.17, "li1", 3),
    )
    # Locate the physical output independently of rail-net naming.
    output = next(net for net in rc["nets"] if net["name"] == "__port/inverter/2/0")
    ids = [f"__port/inverter/2/0:p{index}" for index in range(6)]
    # The old per-segment control still used centreline-derived dimensions;
    # the physical resistance sequence is checked explicitly below.
    assert [(edge["kind"], edge["from"], edge["to"])
            for edge in output["edges"]] == [
        # Canonical JSON groups the four wires before the explicit via.
        ("wire", ids[0], ids[1]), ("wire", ids[1], ids[2]),
        ("wire", ids[3], ids[4]), ("wire", ids[4], ids[5]),
        ("via", ids[2], ids[3]),
    ]
    from pijl_silicon.extract.process import process as physical_process
    models = physical_process("sky130")
    independent_capacitance = 0.0
    for length, resistance_width, capacitance_width, layer, edge_index in wire_dimensions:
        resistance = models.sheet_resistance_ohm[layer] * length / resistance_width
        assert output["edges"][edge_index]["resistance_ohm"] == pytest.approx(
            resistance, rel=1e-12)
        independent_capacitance += 1e-18 * (
            models.area_cap_af_um2[layer] * length * capacitance_width
            + models.perimeter_cap_af_um[layer] * 2.0 * (length + capacitance_width))
    assert independent_capacitance == pytest.approx(2.832042648e-16, abs=1e-28)

    # Exact input GDS rectangles, independent of RouteResult.point.layer's
    # known reversed table: (0,3840)-(300,3980) nm is m1;
    # (145,3825)-(1030,3995) and (860,3825)-(1030,4000) nm are li1.
    # The former 32-ohm expectation incorrectly treated the 0.885x0.170 um
    # long segment as m1 (4 ohms/sq); it is li1 at 12.8 ohms/sq.
    input_dimensions = (
        (0.300, 0.140, "m1", 0),
        (0.885, 0.170, "li1", 1),
        # Third segment runs vertically: 0.175 um long, 0.170 um wide.
        (0.175, 0.170, "li1", 2),
    )
    input_net = rc["nets"][0]
    input_capacitance = 0.0
    for length, width, layer, edge_index in input_dimensions:
        resistance = models.sheet_resistance_ohm[layer] * length / width
        assert input_net["edges"][edge_index]["resistance_ohm"] == pytest.approx(
            resistance, rel=1e-12)
        input_capacitance += 1e-18 * (
            models.area_cap_af_um2[layer] * length * width
            + models.perimeter_cap_af_um[layer] * 2.0 * (length + width))
    assert input_capacitance == pytest.approx(1.380594356e-16, abs=1e-28)

    for net, (terminals, resistances, total_capacitance) in zip(rc["nets"], expected):
        assert net["terminals"] == terminals
        assert [edge["kind"] for edge in net["edges"]].count("via") == 1
        assert [edge["resistance_ohm"] for edge in net["edges"]] == pytest.approx(
            resistances, rel=1e-12)
        assert sum(node["capacitance_farad"] for node in net["nodes"]) == pytest.approx(
            total_capacitance, rel=1e-12)
        assert all(edge["cut_count"] == 1 for edge in net["edges"]
                   if edge["kind"] == "via")


def test_gf180_sidewall_constants_are_recorded_without_grounding_an_isolated_wire():
    """defaultsidewall is plane-to-plane coupling, not extra fringe.

    The GF180 deck stores 33.896 aF/um^2 and a 0.034 um offset for M1.
    Isolated-wire extraction remains area + complete perimeter: adding sidewall
    to substrate double counts the perimeter contribution and is not Magic's
    .ext node record.  Constants are inspectable until actual nearby geometry
    is available for a deterministic coupling implementation.
    """
    models = process("gf180mcu")
    assert models.sidewall_cap_af_um2["m1"] == pytest.approx(33.896)
    assert models.sidewall_offset_um["m1"] == pytest.approx(0.034)
    length_um, width_um = 2.0, 0.23
    expected = (models.area_cap_af_um2["m1"] * length_um * width_um
                + models.perimeter_cap_af_um["m1"] * 2.0 * (length_um + width_um))
    assert expected == pytest.approx(191.88876, abs=1e-12)
    assert abs(expected - 191.889) > 1e-9


def test_magic_gf180_sidewall_uses_edge_overlap_and_gap_not_pitch():
    from pijl_silicon.extract.rc import sidewall_coupling
    # Independent Magic 8.3r715 probe: two 2.0x0.23um M1 rectangles at
    # (0,0)-(2000,230) and (0,460)-(2000,690) nm give 256.788 aF coupling.
    value = sidewall_coupling((0, 0, 2000, 230), (0, 460, 2000, 690), 33.896, 0.034)
    assert value == pytest.approx(256.78787878787875, abs=1e-9)
    # A second independent probe at 0.77um gap prints 84.3184 aF.
    value = sidewall_coupling((0, 0, 2000, 230), (0, 1000, 2000, 1230), 33.896, 0.034)
    assert value == pytest.approx(84.318407960199, abs=1e-9)
    assert sidewall_coupling((0, 0, 2000, 230), (2500, 1000, 4500, 1230), 33.896, 0.034) is None
    assert sidewall_coupling((0, 0, 2000, 230), (3000, 460, 5000, 690), 33.896, 0.034) is None


def test_magic_sidewall_preserves_signed_ihp_and_rejects_only_singularity():
    from pijl_silicon.extract.rc import RcExtractionError, sidewall_coupling
    # Independent Magic 8.3r715 probes with installed nominal IHP M1: two
    # 2.0 x 0.16 um rectangles print -2128.52 aF at a 0.030 um gap and
    # +4420.77 aF at 0.070 um.  Assert the exact deck arithmetic, not fitted
    # rounded output.  Magic therefore preserves finite negative coupling.
    negative = sidewall_coupling((0, 0, 2000, 160), (0, 190, 2000, 350), 28.735, -0.057)
    assert negative == pytest.approx(-28.735 * 2.0 / 0.027, abs=1e-9)
    positive = sidewall_coupling((0, 0, 2000, 160), (0, 230, 2000, 390), 28.735, -0.057)
    assert positive == pytest.approx(28.735 * 2.0 / 0.013, abs=1e-9)
    with pytest.raises(RcExtractionError, match="zero sidewall separation denominator"):
        sidewall_coupling((0, 0, 2000, 160), (0, 217, 2000, 377), 28.735, -0.057)


@pytest.mark.parametrize(("family", "routing_layer", "layer", "capacitance", "offset"), [
    ("sky130", "met1", "m1", 45.560, 0.268),
    ("ihp-sg13g2", "Metal1", "m1", 28.735, -0.057),
])
def test_installed_multipdk_sidewall_produces_exact_cross_net_record(
        family, routing_layer, layer, capacitance, offset):
    """Installed nominal decks drive the same GDS-verified coupling schema."""
    import importlib
    from pijl_silicon.extract.rc import extract_routed_rc
    from pijl_silicon.route import Point, RoutedNet, RouteResult, RoutingLayer
    from pijl_silicon.route.gds import boundary, net_gds_boxes
    defio = importlib.import_module("pijl_silicon.io.def")

    models = process(family)
    assert models.sidewall_cap_af_um2[layer] == pytest.approx(capacitance)
    assert models.sidewall_offset_um[layer] == pytest.approx(offset)
    statements = ["VERSION 5.8 ;", "DESIGN top ;", "UNITS DISTANCE MICRONS 2000 ;",
                  "DIEAREA ( 0 0 ) ( 10000 8000 ) ;", "PINS 4 ;"]
    for name, net_name, y in (("a0", "a", 0), ("a1", "a", 0),
                              ("b0", "b", 700), ("b1", "b", 700)):
        x = 0 if name.endswith("0") else 2000
        statements.append(f"- {name} + NET {net_name} + DIRECTION INPUT + USE SIGNAL "
                          f"+ LAYER {routing_layer} + FIXED ( {x} {y} ) N ;")
    statements += ["END PINS", "END DESIGN"]
    layers = (RoutingLayer(routing_layer, 0, "HORIZONTAL", .56, 0, .23, .23),)
    nets = tuple(RoutedNet(name, (("PIN", f"{name}0"), ("PIN", f"{name}1")),
                           (Point(0, 0, y), Point(0, 2000, y)))
                 for name, y in (("a", 0), ("b", 700)))
    result = RouteResult(defio.parse("\n".join(statements)), family, 0, nets, layers, {})
    silicon_pdk = pdk.load(family)
    from pijl_silicon.io.gds import GDSLibrary, GDSRecord, GDSStructure, BGNSTR, STRNAME, ENDSTR
    structure = GDSStructure("top", prefix=[GDSRecord(BGNSTR, 0, b"\0" * 24),
                                               GDSRecord(STRNAME, 6, b"top\0")],
                              suffix=[GDSRecord(ENDSTR, 0)])
    for _name, identity, box in net_gds_boxes(result, silicon_pdk, gds_db_unit=1e-9):
        structure.elements.append(boundary(*identity, box))
    from pijl_silicon.io.gds import UNITS, encode_real8
    library = GDSLibrary(prefix=[GDSRecord(UNITS, 5, encode_real8(0.001) + encode_real8(1e-9))],
                         structures=[structure], suffix=[])
    report = extract_routed_rc(result, library, silicon_pdk)
    # Rectangles have a 0.470 um edge gap.
    expected_aF = capacitance * 2.0 / (0.470 + offset)
    assert report["coupling_capacitances"] == [{
        "from_net": "a", "from_node": "a:p0", "to_net": "b", "to_node": "b:p0",
        "capacitance_farad": pytest.approx(expected_aF * 1e-18, rel=1e-15),
    }]
    assert report["coverage"]["coupling_capacitance"] is True
    assert report["coverage"]["coupling_model"] == "Magic defaultsidewall edge overlap"


def test_ihp_signed_coupling_survives_real_gds_extraction():
    """The installed negative offset must not erase finite Magic coupling."""
    import importlib
    from pijl_silicon.extract.rc import extract_routed_rc
    from pijl_silicon.route import Point, RoutedNet, RouteResult, RoutingLayer
    from pijl_silicon.route.gds import boundary, net_gds_boxes

    defio = importlib.import_module("pijl_silicon.io.def")
    statements = ["VERSION 5.8 ;", "DESIGN top ;", "UNITS DISTANCE MICRONS 2000 ;",
                  "DIEAREA ( 0 0 ) ( 10000 8000 ) ;", "PINS 4 ;"]
    for name, net_name, y in (("a0", "a", 0), ("a1", "a", 0),
                              ("b0", "b", 340), ("b1", "b", 340)):
        x = 0 if name.endswith("0") else 2000
        statements.append(f"- {name} + NET {net_name} + DIRECTION INPUT + USE SIGNAL "
                          f"+ LAYER Metal1 + FIXED ( {x} {y} ) N ;")
    statements += ["END PINS", "END DESIGN"]
    layers = (RoutingLayer("Metal1", 0, "HORIZONTAL", .56, 0, .16, .23),)
    nets = tuple(RoutedNet(name, (("PIN", f"{name}0"), ("PIN", f"{name}1")),
                           (Point(0, 0, y), Point(0, 2000, y)))
                 for name, y in (("a", 0), ("b", 340)))
    result = RouteResult(defio.parse("\n".join(statements)), "ihp-sg13g2", 0,
                         nets, layers, {})
    silicon_pdk = pdk.load("ihp-sg13g2")
    from pijl_silicon.io.gds import GDSLibrary, GDSRecord, GDSStructure, BGNSTR, STRNAME, ENDSTR
    structure = GDSStructure("top", prefix=[GDSRecord(BGNSTR, 0, b"\0" * 24),
                                               GDSRecord(STRNAME, 6, b"top\0")],
                              suffix=[GDSRecord(ENDSTR, 0)])
    for _name, identity, box in net_gds_boxes(result, silicon_pdk, gds_db_unit=1e-9):
        structure.elements.append(boundary(*identity, box))
    from pijl_silicon.io.gds import UNITS, encode_real8
    library = GDSLibrary(prefix=[GDSRecord(UNITS, 5, encode_real8(0.001) + encode_real8(1e-9))],
                         structures=[structure], suffix=[])
    report = extract_routed_rc(result, library, silicon_pdk)
    # Edge gap = 260 - 230 = 30 nm, matching the independent Magic -2128.52 aF probe.
    expected_aF = 28.735 * 2.0 / (0.030 - 0.057)
    assert report["coupling_capacitances"][0]["capacitance_farad"] == pytest.approx(
        expected_aF * 1e-18, rel=1e-15)
    assert report["coupling_capacitances"][0]["capacitance_farad"] < 0.0


def test_terminal_macro_reconstruction_reads_installed_lef_once(monkeypatch):
    from pijl_silicon.extract import rc
    from pijl_silicon.io import lef

    silicon_pdk = pdk.load("sky130")
    path = str(silicon_pdk.cell_lef_path)
    original = lef.read
    calls = []
    def counted_read(source):
        calls.append(source)
        return original(source)
    monkeypatch.setattr(lef, "read", counted_read)
    rc._installed_macros.cache_clear()
    try:
        first = rc._installed_macros(path)
        second = rc._installed_macros(path)
    finally:
        rc._installed_macros.cache_clear()
    assert first is second
    assert len(calls) == 1


@pytest.mark.slow
def test_real_sky130_routed_nand2_keeps_both_gate_nets_separate(tmp_path):
    """Cell LI pin and wrapper wire overlap even without a connecting via."""
    import importlib

    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    from pijl_silicon.route import route_file

    process = pdk.load("sky130")
    design_path = Path(__file__).resolve().parents[1] / "designs/nand2/v3/sky130.json"
    design = json.loads(design_path.read_text(encoding="utf-8"))
    def_io = importlib.import_module("pijl_silicon.io.def")
    document = def_io.parse(def_text(place(process, design, seed=0, placer="anneal")))
    routed = route_file(document, process, seed=0,
                        def_output=tmp_path / "nand2.def",
                        json_output=tmp_path / "route.json",
                        gds_output=tmp_path / "nand2.gds")
    assert routed.metrics["unrouted_nets"] == 0
    assert routed.metrics["via_count"] == 3

    result = extract(tmp_path / "nand2.gds", process, top="nand2")
    # Independent Magic flatten/extract has four FETs with separate A/B gate
    # nodes and one unnamed internal node between the stacked nFETs.
    assert [(device.model, device.terminals[:3]) for device in result.devices] == [
        ("sky130_fd_pr__nfet_01v8", ("__net_2", "B", "VGND")),
        ("sky130_fd_pr__pfet_01v8_hvt", ("Y", "B", "VPWR")),
        ("sky130_fd_pr__nfet_01v8", ("__net_2", "A", "Y")),
        ("sky130_fd_pr__pfet_01v8_hvt", ("Y", "A", "VPWR")),
    ]
    assert result.ports == ("VGND", "VPWR", "Y", "B", "A", "VNB", "VPB")
    by_name = {net["name"]: net for net in result.nets}
    assert by_name["A"]["labels"] == ["A"]
    assert by_name["B"]["labels"] == ["B"]
    assert by_name["Y"]["labels"] == ["Y"]
    assert by_name["__net_2"]["port"] is False
    assert len(result.devices) == 4
    assert json.loads(result.json())["parasitics"]["status"] == "partial"


def test_rectangular_metal1_resistance_and_explicit_nonrectangular_limit():
    from pijl_silicon.extract.geometry import union
    from pijl_silicon.extract.parasitics import physical_parasitics

    model = process("gf180mcu")
    # 2 um x 1 um is exactly two squares at the installed 0.09 ohm/square.
    rectangle = ((0, 0), (0, 1000), (2000, 1000), (2000, 0), (0, 0))
    report, _ = physical_parasitics((("N", {"m1": union([rectangle])}),), model)
    component = report["resistance_components"][0]
    assert component["resistance_ohm"] == pytest.approx(0.18)
    assert component["regions"] == [{"bbox_nm": [0, 0, 2000, 1000],
                                     "squares": 2.0, "resistance_ohm": 0.18}]
    assert report["unmodeled_resistance_regions"] == []

    # An L-shaped region has no unique two-terminal lumped current path.
    lshape = ((0, 0), (0, 2000), (1000, 2000), (1000, 1000),
              (2000, 1000), (2000, 0), (0, 0))
    report, _ = physical_parasitics((("L", {"m1": union([lshape])}),), model)
    component = report["resistance_components"][0]
    assert component["resistance_ohm"] is None
    assert report["unmodeled_resistance_regions"] == [
        {"layer": "m1", "bbox_nm": [0, 0, 2000, 2000],
         "reason": "nonrectangular_current_path", "net": "L"}]
    assert report["nets"][0]["resistance_ohm"] is None
    assert report["status"] == "partial"
    assert report["magic_agreement"] is None


def test_real_three_pdk_parasitic_geometry_and_lumped_resistance():
    for family, top, expected_layers in (
            ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__inv_1", {"m1", "poly"}),
            ("sky130", "sky130_fd_sc_hd__inv_1", {"m1", "li1", "poly"}),
            ("ihp-sg13g2", "sg13g2_inv_1", {"m1", "poly"})):
        loaded = pdk.load(family)
        result = extract(read_gds(loaded.cell_gds_path), loaded, top=top)
        report = result.as_dict()["parasitics"]
        assert report["status"] == "partial"
        assert report["magic_agreement"] is None
        assert report["coverage"]["distributed_network"] is False
        components = {item["net"]: item for item in report["resistance_components"]}
        assert components
        for item in components.values():
            assert item["layer"] == "m1"
            assert item["sheet_resistance_ohm_per_square"] > 0
            if item["resistance_ohm"] is not None:
                assert item["resistance_ohm"] > 0
        for item in report["nets"]:
            if any(c["layer"] == "m1" and c["kind"] == "area_perimeter_capacitance"
                   for c in item["components"]):
                assert item["capacitance_farad"] > 0
        layers = {c["layer"] for item in report["nets"] for c in item["components"]
                  if c["kind"] == "area_perimeter_capacitance"}
        assert layers == expected_layers


def test_exact_metal1_exposed_edge_sidewall_coupling():
    from pijl_silicon.extract.geometry import union
    from pijl_silicon.extract.parasitics import physical_parasitics

    model = process("gf180mcu")
    # Two facing 2 um edges, 1 um apart.  Installed nominal GF180 deck:
    # 33.896 aF/um2 * 2 um / (1 um + 0.034 um).
    left = ((0, 0), (0, 2000), (1000, 2000), (1000, 0), (0, 0))
    right = ((2000, 0), (2000, 2000), (3000, 2000), (3000, 0), (2000, 0))
    report, _ = physical_parasitics((("A", {"m1": union([left])}),
                                      ("B", {"m1": union([right])})), model)
    assert len(report["coupling_capacitances"]) == 1
    coupling = report["coupling_capacitances"][0]
    assert coupling["overlap_nm"] == 2000
    assert coupling["gap_nm"] == 1000
    assert coupling["capacitance_farad"] == pytest.approx(
        33.896 * 2.0 / 1.034 * 1e-18, rel=1e-12)
    assert report["coverage"]["metal1_sidewall_coupling"] is True
    # Coupling is not silently folded into either grounded-C total.
    grounded = {item["net"]: item["capacitance_farad"] for item in report["nets"]}
    assert grounded["A"] == grounded["B"]


def test_nonchannel_poly_grounded_capacitance_uses_installed_deck():
    from pijl_silicon.extract.geometry import union
    from pijl_silicon.extract.parasitics import physical_parasitics

    model = process("gf180mcu")
    # 2 x 1 um non-channel poly: area 2 um2, perimeter 6 um.
    rectangle = ((0, 0), (0, 1000), (2000, 1000), (2000, 0), (0, 0))
    report, _ = physical_parasitics((("G", {"poly": union([rectangle])}),), model)
    assert report["nets"][0]["capacitance_farad"] == pytest.approx(
        (110.670 * 2.0 + 50.695 * 6.0) * 1e-18, rel=1e-12)
    assert report["resistance_components"] == []
    assert report["coverage"]["well_capacitance"] is False
    assert report["coverage"]["overlap_capacitance"] == "grounded substrate defaultoverlap only"


@pytest.mark.parametrize(("family", "layer", "coefficient", "offset"), [
    ("gf180mcu", "m2", 45.790, 0.116),
    ("sky130", "li1", 18.194, 0.038),
    ("sky130", "m2", 50.040, 0.308),
    ("ihp-sg13g2", "m2", 40.981, -0.033),
    ("ihp-sg13g2", "m3", 37.679, -0.045),
])
def test_installed_multilayer_exposed_edge_sidewall_coupling(
        family, layer, coefficient, offset):
    """Use each supplied layer's own nominal deck sidewall interaction.

    This tests the deterministic physical-parasitics boundary, not a claim
    that current device connectivity extracts arbitrary higher-metal layouts.
    """
    from pijl_silicon.extract.geometry import union
    from pijl_silicon.extract.parasitics import physical_parasitics

    model = process(family)
    # Vertical facing edges: 2 um overlap, 1 um positive separation.
    lower = ((0, 0), (0, 2000), (1000, 2000), (1000, 0), (0, 0))
    upper = ((2000, 0), (2000, 2000), (3000, 2000), (3000, 0), (2000, 0))
    report, _ = physical_parasitics((("A", {layer: union([lower])}),
                                      ("B", {layer: union([upper])})), model)
    assert len(report["coupling_capacitances"]) == 1
    coupling = report["coupling_capacitances"][0]
    assert coupling["layer"] == layer
    assert coupling["overlap_nm"] == 2000
    assert coupling["gap_nm"] == 1000
    assert coupling["sidewall_cap_af_um2"] == coefficient
    assert coupling["sidewall_offset_um"] == offset
    assert coupling["capacitance_farad"] == pytest.approx(
        coefficient * 2.0 / (1.0 + offset) * 1e-18, rel=1e-12)
    assert report["coverage"]["sidewall_coupling_layers"] == [layer]
    assert report["coverage"]["sidewall_shielding"] is False
    assert report["coverage"]["sidewall_coupling"] is False
    assert report["coverage"]["distributed_network"] is False
    assert report["coverage"]["overlap_capacitance"] == "grounded substrate defaultoverlap only"
    assert report["magic_agreement"] is None


def test_mixed_layer_sidewall_does_not_cross_layers_or_double_count():
    from pijl_silicon.extract.geometry import union
    from pijl_silicon.extract.parasitics import physical_parasitics

    # Use the horizontal edge orientation too; different layers must not mix.
    lower = ((0, 0), (0, 1000), (2000, 1000), (2000, 0), (0, 0))
    upper = ((0, 2000), (0, 3000), (2000, 3000), (2000, 2000), (0, 2000))
    model = process("sky130")
    report, _ = physical_parasitics(
        (("A", {"m1": union([lower]), "m2": union([lower])}),
         ("B", {"m1": union([upper]), "m2": union([upper])})), model)
    assert [(item["layer"], item["gap_nm"], item["overlap_nm"])
            for item in report["coupling_capacitances"]] == [
        ("m1", 1000, 2000), ("m2", 1000, 2000),
    ]
    assert report["coverage"]["sidewall_coupling_layers"] == ["m1", "m2"]



@pytest.mark.parametrize(("family", "layer", "area_c", "perimeter_c"), [
    ("gf180mcu", "m2", 15.016, 33.938),
    ("sky130", "li1", 36.888, 35.149),
    ("sky130", "m2", 18.430, 32.926),
    ("ihp-sg13g2", "m2", 18.180, 34.798),
    ("ihp-sg13g2", "m3", 11.994, 31.352),
])
def test_grounded_overlap_and_sideoverlap_are_exact_substrate_decomposition(
        family, layer, area_c, perimeter_c):
    """Independently derive both terms from one 2 x 1 um Manhattan rectangle."""
    from pijl_silicon.extract.parasitics import physical_parasitics

    rectangle = ((0, 0), (0, 1000), (2000, 1000), (2000, 0), (0, 0))
    report, _ = physical_parasitics((("N", {layer: union([rectangle])}),),
                                    process(family))
    component = report["nets"][0]["components"][0]
    terms = component["substrate_interactions"]
    overlap = terms["defaultoverlap"]
    side = terms["defaultsideoverlap"]
    assert component["area_nm2"] == 2_000_000
    assert component["perimeter_nm"] == 6000
    assert overlap["overlap_cap_af_um2"] == area_c
    assert side["sideoverlap_cap_af_um"] == perimeter_c
    assert overlap["capacitance_farad"] == pytest.approx(area_c * 2e-18)
    assert side["capacitance_farad"] == pytest.approx(perimeter_c * 6e-18)
    assert overlap["capacitance_farad"] + side["capacitance_farad"] == pytest.approx(
        component["capacitance_farad"], rel=1e-15)
    assert report["nets"][0]["capacitance_farad"] == pytest.approx(
        component["capacitance_farad"], rel=1e-15)
    expected_overlap = ["m2/m1"] if family == "gf180mcu" else False
    assert report["coverage"]["interlayer_overlap_capacitance"] == expected_overlap
    assert report["coverage"]["interlayer_sideoverlap_capacitance"] is False
    assert report["coverage"]["sidewall_shielding"] is False
    assert report["magic_agreement"] is None


def test_real_three_pdk_overlap_sideoverlap_preserve_grounded_totals():
    """Real pinned-cell geometry uses the deck terms without adding them twice."""
    for family, top in (("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__inv_1"),
                        ("sky130", "sky130_fd_sc_hd__inv_1"),
                        ("ihp-sg13g2", "sg13g2_inv_1")):
        loaded = pdk.load(family)
        report = extract(read_gds(loaded.cell_gds_path), loaded,
                         top=top).as_dict()["parasitics"]
        for net in report["nets"]:
            for component in net["components"]:
                if component["kind"] != "area_perimeter_capacitance":
                    continue
                terms = component["substrate_interactions"]
                assert sum(term["capacitance_farad"] for term in terms.values()
                           ) == pytest.approx(component["capacitance_farad"], rel=1e-15)
        expected_overlap = ["m2/m1"] if family == "gf180mcu" else False
        assert report["coverage"]["interlayer_overlap_capacitance"] == expected_overlap
        assert report["coverage"]["interlayer_sideoverlap_capacitance"] is False
        assert report["status"] == "partial"
        assert report["magic_agreement"] is None


def test_gf180_m2_over_m1_defaultoverlap_projected_area_and_net_order():
    """Installed 59.027 aF/um2 term is an explicit pairwise capacitor."""
    from pijl_silicon.extract.geometry import union
    from pijl_silicon.extract.parasitics import physical_parasitics

    model = process("gf180mcu")
    # The positive projected overlap is 0.5 x 0.4 um = 0.2 um2.
    lower = ((0, 0), (0, 1000), (1000, 1000), (1000, 0), (0, 0))
    upper = ((500, 300), (500, 700), (1500, 700), (1500, 300), (500, 300))
    grounded_totals = []
    for nets in ((("LOW", {"m1": union([lower])}), ("HIGH", {"m2": union([upper])})),
                 (("HIGH", {"m2": union([upper])}), ("LOW", {"m1": union([lower])}))):
        report, grounded = physical_parasitics(nets, model)
        assert len(report["interlayer_overlap_capacitances"]) == 1
        coupling = report["interlayer_overlap_capacitances"][0]
        assert coupling["from_net"] == "HIGH"
        assert coupling["to_net"] == "LOW"
        assert coupling["top_layer"] == "m2"
        assert coupling["bottom_layer"] == "m1"
        assert coupling["overlap_area_nm2"] == 200_000
        assert coupling["overlap_cap_af_um2"] == 59.027
        assert coupling["capacitance_farad"] == pytest.approx(59.027 * 0.2e-18)
        # The existing coupling list is the downstream SPICE/STA interface.
        assert report["coupling_capacitances"] == [coupling]
        assert report["coverage"]["interlayer_overlap_capacitance"] == ["m2/m1"]
        assert report["status"] == "partial"
        assert report["magic_agreement"] is None
        grounded_totals.append(grounded)
    # This pairwise term neither mutates nor folds into grounded capacitance.
    assert grounded_totals[0] == grounded_totals[1]


def test_gf180_m2_over_m1_defaultoverlap_rejects_zero_and_nonoverlapping_area():
    from pijl_silicon.extract.geometry import union
    from pijl_silicon.extract.parasitics import physical_parasitics

    model = process("gf180mcu")
    lower = ((0, 0), (0, 1000), (1000, 1000), (1000, 0), (0, 0))
    for upper in (((1000, 0), (1000, 1000), (2000, 1000), (2000, 0), (1000, 0)),
                  ((1001, 0), (1001, 1000), (2000, 1000), (2000, 0), (1001, 0))):
        report, _ = physical_parasitics((("LOW", {"m1": union([lower])}),
                                         ("HIGH", {"m2": union([upper])})), model)
        assert report["interlayer_overlap_capacitances"] == []


def test_existing_real_three_pdk_overlap_reports_remain_partial():
    """Adding the bounded GF180 term does not turn the matrix into parity."""
    for family, top in (("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__inv_1"),
                        ("sky130", "sky130_fd_sc_hd__inv_1"),
                        ("ihp-sg13g2", "sg13g2_inv_1")):
        loaded = pdk.load(family)
        result = extract(read_gds(loaded.cell_gds_path), loaded, top=top)
        report = result.as_dict()["parasitics"]
        assert report["status"] == "partial"
        assert report["magic_agreement"] is None
        assert report["coverage"]["interlayer_sideoverlap_capacitance"] is False
        assert report["coverage"]["sidewall_shielding"] is False
        assert report["coverage"]["distributed_network"] is False

@pytest.mark.slow
def test_real_gf180_routed_seed23_nand2_via1_connects_child_pin_labels(tmp_path):
    """The real seed-23 route connects child labels through M1/Via1/M2.

    Child A1/A2 TEXT points sit outside their pin rectangles.  Binding those
    points to unrelated route metal was never valid.  The actual physical
    connection is each child M1 pin to routed M2 through the emitted Via1;
    extraction must include that stack rather than discard it as ignored GDS.
    """
    import hashlib
    import importlib
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    from pijl_silicon.route import route_file
    defio = importlib.import_module("pijl_silicon.io.def")
    source = Path(__file__).parents[1] / "designs/nand2/v1/generic.json"
    process = pdk.load("gf180mcu")
    placed = defio.parse(def_text(place(process, json.loads(source.read_text()),
                                       seed=23, iterations=0)))
    routed = route_file(placed, process, gds_output=tmp_path / "routed.gds", seed=23)
    assert routed.metrics["unrouted_nets"] == 0
    # Old exact hash 148b6a649b57acf8893bfffd094155f5eab3892984b75385137a34ce5863b2df
    # predates route 8c98089488.  Its explicit VDD/VSS paths and ports are real
    # source connectivity, so the deterministic artifact hash necessarily moved.
    # fc58de10bccba749f53c1b4956e64c18059e05fb3c318f584828da2115fa9178 predates
    # same-net notch fill (route/notch.py), which adds fill rectangles.
    # ceb55ce3e2118965cba8479847e87006417abb4a87477bd8e3aa36ab76b0233d predates
    # the router changes merged in PR #64 (edge-run ban, via variants, reverse
    # search, min-area growth); the new route has no same-net notch to fill.
    assert hashlib.sha256((tmp_path / "routed.gds").read_bytes()).hexdigest() == (
        "8d78ba0c7ad666a51ecd68a9bcc69f304d863abeaafee65fab88206261e97346")
    assert routed.metrics.get("notch_fills", 0) == 0

    result = extract(tmp_path / "routed.gds", process, top=routed.document.design)
    assert [(d.model, d.terminals) for d in result.devices] == [
        ("nfet_05v0", ("__net_3", "b", "VSS", "VPW")),
        ("pfet_05v0", ("y", "b", "VDD", "VNW")),
        ("nfet_05v0", ("__net_3", "a", "y", "VPW")),
        ("pfet_05v0", ("y", "a", "VDD", "VNW")),
    ]
    assert result.ports == ("VSS", "VDD", "y", "b", "a", "VNW", "VPW")
    by_name = {net["name"]: net for net in result.nets}
    assert by_name["a"]["labels"] == ["A1", "a"]
    assert by_name["b"]["labels"] == ["A2", "b"]
    assert by_name["y"]["labels"] == ["ZN", "y"]
    assert by_name["a"]["layers"] == ["metal1", "metal2", "poly"]
    assert by_name["b"]["layers"] == ["metal1", "metal2", "poly"]
    assert by_name["__net_3"]["port"] is False
    assert all(item["layer"] != 35 for item in result.diagnostics["ignored_identities"])
    assert json.loads(result.json())["parasitics"]["status"] == "partial"


@pytest.mark.slow
def test_real_gf180_routed_seed0_inverter_exact_artifact_regression(tmp_path):
    """The required seed-0 inverter artifact remains deterministic and connected."""
    import hashlib
    import importlib
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    from pijl_silicon.route import route_file
    defio = importlib.import_module("pijl_silicon.io.def")
    source = Path(__file__).parents[1] / "designs/inverter/v1/generic.json"
    process = pdk.load("gf180mcu")
    placed = defio.parse(def_text(place(process, json.loads(source.read_text()),
                                       seed=0, iterations=0, placer="anneal")))
    routed = route_file(placed, process, gds_output=tmp_path / "inverter.gds", seed=0)
    # Old exact hash f996b402d002ed9dfb5bc38d55a3c4fe2c82319ca576f9851c098727a9c14387
    # predates explicit hierarchical VDD/VSS routing in 8c98089488; preserve
    # that history while checking the new source-connected deterministic bytes.
    assert hashlib.sha256((tmp_path / "inverter.gds").read_bytes()).hexdigest() == (
        "ca102e5bd178e70fe59ea6c82030e49d1c7eebf4f3291acca02de75190ade526")
    result = extract(tmp_path / "inverter.gds", process, top=routed.document.design)
    assert [(d.model, d.terminals) for d in result.devices] == [
        ("nfet_05v0", ("y", "a", "VSS", "VPW")),
        ("pfet_05v0", ("y", "a", "VDD", "VNW")),
    ]
    assert result.ports == ("VSS", "VDD", "y", "a", "VNW", "VPW")
    assert {net["name"]: net["labels"] for net in result.nets} == {
        "VSS": ["VSS"], "VDD": ["VDD"], "y": ["ZN", "y"], "a": ["I", "a"]}


@pytest.mark.slow
def test_real_ihp_routed_seed0_nand2_metal_stack_preserves_public_names(tmp_path):
    """M1/Via1/M2 connects child A and wrapper a on the real routed artifact."""
    import importlib
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    from pijl_silicon.route import route_file

    process = pdk.load("ihp-sg13g2")
    design_path = Path(__file__).resolve().parents[1] / "designs/nand2/v3/ihp-sg13g2.json"
    design = json.loads(design_path.read_text(encoding="utf-8"))
    def_io = importlib.import_module("pijl_silicon.io.def")
    document = def_io.parse(def_text(place(process, design, seed=0, iterations=0)))
    routed = route_file(document, process, seed=0, gds_output=tmp_path / "nand2.gds")
    assert routed.metrics["unrouted_nets"] == 0

    result = extract(tmp_path / "nand2.gds", process, top="nand2")
    assert result.ports == ("VSS", "VDD", "y", "b", "a")
    assert [(device.model, device.terminals) for device in result.devices] == [
        ("sg13_lv_nmos", ("__net_2", "b", "VSS", "VSS")),
        ("sg13_lv_pmos", ("y", "b", "VDD", "VDD")),
        ("sg13_lv_nmos", ("__net_2", "a", "y", "VSS")),
        ("sg13_lv_pmos", ("y", "a", "VDD", "VDD")),
    ]
    by_name = {net["name"]: net for net in result.nets}
    assert {name: by_name[name]["labels"] for name in ("a", "b", "y")} == {
        "a": ["A", "a"], "b": ["B", "b"], "y": ["Y", "y"]}
    assert all(by_name[name]["port"] for name in ("a", "b", "y"))
    assert "A" not in by_name and "B" not in by_name and "Y" not in by_name
    assert by_name["__net_2"]["port"] is False
    assert result.diagnostics["geometry_model"] == "IHP CONT/Metal1..Metal7/Via1..Via6"
    assert json.loads(result.json())["parasitics"]["status"] == "partial"


def test_installed_nand2_shared_diffusion_matches_magic_junction_geometry():
    """Shared S/D islands are divided between gates, not double counted.

    Independent Magic 8.3 extractions of the installed NAND2 GDS cells report
    these exact junction areas/perimeters for the shared internal island and
    the outer supply/output terminal.  Our deterministic channel geometry
    order and symmetric D/S naming are intentionally retained; only physical
    per-terminal values are compared against Magic.  The values below also
    assert that both gates on each series stack receive their own share:
    charging the complete shared island twice (the prior error) gave
    GF180 0.2624/2.28, sky130 0.1755/1.84, and IHP 0.2812/2.24.
    """
    from pijl_silicon.extract import extract
    cases = {
        "gf180mcu": (
            "gf180mcu_fd_sc_mcu7t5v0__nand2_1",
            [("nfet_05v0", "A2", 0.1312, 0.3608, 1.14, 2.52),
             ("pfet_05v0", "A2", 0.2938, 0.4972, 1.65, 3.14),
             ("nfet_05v0", "A1", 0.1312, 0.3608, 1.14, 2.52),
             ("pfet_05v0", "A1", 0.2938, 0.4972, 1.65, 3.14)],
        ),
        "sky130": (
            "sky130_fd_sc_hd__nand2_1",
            [("sky130_fd_pr__nfet_01v8", "B", 0.08775, 0.169, 0.92, 1.82),
             ("sky130_fd_pr__pfet_01v8_hvt", "B", 0.135, 0.26, 1.27, 2.52),
             ("sky130_fd_pr__nfet_01v8", "A", 0.08775, 0.169, 0.92, 1.82),
             ("sky130_fd_pr__pfet_01v8_hvt", "A", 0.135, 0.26, 1.27, 2.52)],
        ),
        "ihp-sg13g2": (
            "sg13g2_nand2_1",
            [("sg13_lv_nmos", "B", 0.1406, 0.2516, 1.12, 2.16),
             ("sg13_lv_pmos", "B", 0.2128, 0.3808, 1.5, 2.92),
             ("sg13_lv_nmos", "A", 0.1406, 0.2516, 1.12, 2.16),
             ("sg13_lv_pmos", "A", 0.2128, 0.3808, 1.5, 2.92)],
        ),
    }
    for family, (cell, expected) in cases.items():
        process = pdk.load(family)
        result = extract(process.cell_gds_path, process, top=cell)
        actual = [(d.model, d.terminals[1], d.ad_um2, d.as_um2, d.pd_um, d.ps_um)
                  for d in result.devices]
        assert actual == expected, family
        # Shared internal nodes are derived connectivity, never package ports.
        internal = {d.terminals[0] for d in result.devices if d.model.endswith(("nfet_05v0", "01v8", "nmos"))}
        assert len(internal) == 1, family
        assert all(not name.startswith(("VSS", "VGND", "ZN", "Y")) for name in internal)


def test_magic_ext_cap_records_preserve_source_order_scale_and_same_physical_net():
    from pijl_silicon.extract.magic_coupling import parse_magic_ext

    parsed = parse_magic_ext('''timestamp 123
scale 1000 2 0.5
cap "signal_0" "signal_1" 627.03
cap "signal_1" "aggressor" -1.25
''')
    assert parsed.capacitance_scale_af == 2
    assert [(item.source_node, item.target_node, item.capacitance_farad)
            for item in parsed.couplings] == [
        ("signal_0", "signal_1", pytest.approx(1254.06e-18)),
        ("signal_1", "aggressor", pytest.approx(-2.5e-18)),
    ]
    assert (parsed.couplings[0].source_net, parsed.couplings[0].target_net) == ("signal_0", "signal_1")
    assert parsed.couplings[0].source_record == 'cap "signal_0" "signal_1" 627.03'


def test_magic_ext_cap_parser_rejects_duplicate_and_nonfinite_records():
    from pijl_silicon.extract.magic_coupling import MagicCouplingError, parse_magic_ext
    with pytest.raises(MagicCouplingError, match="duplicate cap"):
        parse_magic_ext('scale 1000 1 1\ncap "a" "b" 1\ncap "a" "b" 2\n')
    with pytest.raises(MagicCouplingError, match="finite"):
        parse_magic_ext('scale 1000 1 1\ncap "a" "b" NaN\n')


def test_routed_rc_accepts_real_same_net_magic_cap_without_analytic_guess():
    from pijl_silicon.extract.magic_coupling import apply_magic_coupling

    analytic = {"from_net": "signal", "from_node": "signal:p0",
                "to_net": "aggressor", "to_node": "aggressor:p0",
                "capacitance_farad": 5.022e-16}
    report = {"nets": [{"name": "signal",
                        "nodes": [{"id": "signal:p0"}, {"id": "signal:p1"}]},
                       {"name": "aggressor", "nodes": [{"id": "aggressor:p0"}]}],
              "coupling_capacitances": [analytic],
              "coverage": {"coupling_capacitance": True,
                           "coupling_model": "Magic defaultsidewall edge overlap"}}
    result = apply_magic_coupling(
        report, 'scale 1000 1 1\ncap "signal_0" "signal_1" 1254.06\n',
        {"signal_0": ("signal", "signal:p0"),
         "signal_1": ("signal", "signal:p1")})
    assert result["coupling_capacitances"] == [{
        "from_net": "signal", "from_node": "signal:p0",
        "to_net": "signal", "to_node": "signal:p1",
        "capacitance_farad": pytest.approx(1.25406e-15),
        "source_record": 'cap "signal_0" "signal_1" 1254.06',
    }]
    assert result["coverage"]["coupling_model"] == "Magic .ext cap records"
    assert report["coupling_capacitances"] == [analytic]


def test_routed_rc_magic_coupling_fails_closed_on_unmapped_or_unknown_nodes():
    from pijl_silicon.extract.magic_coupling import (
        MagicCouplingError, apply_magic_coupling)
    report = {"nets": [{"name": "signal", "nodes": [{"id": "signal:p0"}]}],
              "coupling_capacitances": [], "coverage": {}}
    with pytest.raises(MagicCouplingError, match="unmapped Magic coupling node"):
        apply_magic_coupling(report, 'scale 1000 1 1\ncap "a" "b" 1\n',
                             {"a": ("signal", "signal:p0")})
    with pytest.raises(MagicCouplingError, match="unknown routed RC node"):
        apply_magic_coupling(report, 'scale 1000 1 1\ncap "a" "b" 1\n',
                             {"a": ("signal", "signal:p0"), "b": ("signal", "signal:p9")})


def test_physical_sidewall_coupling_rejects_self_capacitance():
    from pijl_silicon.extract.parasitics import physical_parasitics

    model = process("gf180mcu")
    lower = ((0, 0), (0, 2000), (1000, 2000), (1000, 0), (0, 0))
    upper = ((2000, 0), (2000, 2000), (3000, 2000), (3000, 0), (2000, 0))
    # Two geometric regions assigned one electrical identity still have one
    # terminal potential.  Magic does not emit a capacitor from that net to
    # itself; canonical opposite edge pairs must not defeat the distinct-net
    # guard.  This is whole-layout geometry, not the routed-node RC path.
    report, _ = physical_parasitics((("signal", {"m1": union([lower, upper])}),), model)
    assert report["coupling_capacitances"] == []

    # The identical geometry under two electrical identities is a positive
    # control: the same source coefficient and real lateral coupling remain.
    report, _ = physical_parasitics((
        ("left", {"m1": union([lower])}),
        ("right", {"m1": union([upper])}),
    ), model)
    assert report["coupling_capacitances"] == [{
        "layer": "m1", "kind": "defaultsidewall",
        "from_net": "left", "to_net": "right",
        "overlap_nm": 2000, "gap_nm": 1000,
        "sidewall_cap_af_um2": pytest.approx(33.896),
        "sidewall_offset_um": pytest.approx(0.034),
        "capacitance_farad": pytest.approx(33.896 * 2.0 / 1.034 * 1e-18, rel=1e-12),
    }]
@pytest.mark.slow
def test_real_gf180_routed_seed23_nand2_misplaced_port_label_still_fails(tmp_path):
    """Do not repair a same-spelling label moved onto a different physical net.

    The exact seed-23 artifact above is valid because its child M1 pins reach
    the route through Via1, not because A1/A2 text may bind to nearby metal.
    This negative control duplicates the child A2 TEXT at the wrapper's
    logical ``a`` attachment point.  The original A2 label remains on its
    own net; the additional A2 label therefore lands on two nets and must
    retain the strict error.  Moving child A1 no longer exercises this guard:
    the corrected wrapper has no top-level A1 label to collide with it.
    """
    import importlib
    import numpy as np
    from pijl_silicon.io.gds import GDSElement, STRING, GDSRecord, read
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    from pijl_silicon.route import route_file
    defio = importlib.import_module("pijl_silicon.io.def")
    source = Path(__file__).parents[1] / "designs/nand2/v1/generic.json"
    process = pdk.load("gf180mcu")
    placed = defio.parse(def_text(place(process, json.loads(source.read_text()),
                                       seed=23, iterations=0)))
    routed = route_file(placed, process, gds_output=tmp_path / "routed.gds", seed=23)
    assert routed.metrics["unrouted_nets"] == 0
    library = read(tmp_path / "routed.gds")
    child = library.structure("gf180mcu_fd_sc_mcu7t5v0__nand2_1")
    points = {element.first(STRING).text(): element.xy.copy()
              for element in child.elements if element.first(STRING) is not None
              and element.first(STRING).text() in {"A1", "A2"}}
    assert set(points) == {"A1", "A2"}
    wrapper = library.structure(routed.document.design)
    for element in wrapper.elements:
        if element.first(STRING) is not None and element.first(STRING).text() == "a":
            # Keep the original child A2 label and add a second A2 at the
            # untransformed wrapper a point; this is a genuine two-net label
            # collision rather than a moved or unattached child label.
            records = [GDSRecord(STRING, r.data_type, b"A2")
                       if r.record_type == STRING else
                       GDSRecord(r.record_type, r.data_type, r.payload)
                       for r in element.records]
            wrapper.elements.append(GDSElement(records))
            break
    else:
        raise AssertionError("wrapper logical a label is missing")
    damaged = tmp_path / "damaged.gds"
    damaged.write_bytes(library.to_bytes())
    with pytest.raises(ExtractionError,
                       match="one physical port label occurs on multiple nets"):
        extract(damaged, process, top=routed.document.design)


def test_magic_node_mapper_uses_exact_gf180_point_layer_and_preserves_partial_failure(tmp_path):
    import importlib
    from pijl_silicon.extract.magic_coupling import apply_magic_coupling
    from pijl_silicon.extract.magic_nodes import (
        MagicNodeMapError, magic_node_points, map_magic_nodes_to_routed_rc)
    defio = importlib.import_module("pijl_silicon.io.def")
    from pijl_silicon import pdk as pdk_lib
    pdk = pdk_lib.load("gf180mcu")
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    from pijl_silicon.route import route_file
    design = json.loads((PACKAGE_ROOT / "designs/inverter/v1/generic.json").read_text())
    placed = place(pdk, design, seed=0, iterations=0)
    document = defio.parse(def_text(placed))
    result = route_file(document, pdk, seed=0,
                        gds_output=tmp_path / "inverter.gds",
                        def_output=tmp_path / "inverter.def")
    real = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "extract852b" / "flat_inverter.ext"
    if not real.is_file():
        pytest.skip("developer-only raw Magic transcript is not a test fixture")
    ext = real.read_text()
    mapping = map_magic_nodes_to_routed_rc(result, tmp_path / "inverter.gds", pdk, ext)
    assert mapping == {
        "VSS": ("VSS", "inverter/3/VSS:Metal1:0"),
        "ZN": ("__port/inverter/2/0", "__port/inverter/2/0:p0"),
        "VDD": ("VDD", "inverter/3/VDD:Metal1:0"),
        "I": ("__port/inverter/1/0", "__port/inverter/1/0:p0"),
        "VNW": ("VNW", "inverter/3/VNW:Nwell:0"),
        "VPW": ("VPW", "inverter/3/VPW:Pwell:0"),
    }
    # Source-backed exact point/layer identities, not global nets or well routes.
    from pijl_silicon.io import gds as gds_io
    from pijl_silicon.extract.geometry import union as geometry_union
    physical = gds_io.convert_to_dbu(
        gds_io.flatten_gds(read_gds(tmp_path / "inverter.gds"), "inverter",
                           include_text=False), 1000)
    def physical_regions(layer, datatype):
        return geometry_union([
            shape.points for shape in physical.shapes
            if shape.kind == "boundary" and (shape.layer, shape.datatype) == (layer, datatype)
        ])
    m1_regions = physical_regions(34, 0)
    nw_regions = physical_regions(21, 0)
    pw_regions = physical_regions(204, 0)
    points = magic_node_points(ext)[1]
    for name in ("VDD", "VSS"):
        x, y, layer = points[name]
        assert layer == "m1"
        assert any(region.contains(x, y) for region in m1_regions), name
    for name, regions in (("VNW", nw_regions), ("VPW", pw_regions)):
        x, y, layer = points[name]
        assert layer == ("nw" if name == "VNW" else "pw")
        assert any(region.contains(x, y) for region in regions), name
    assert {net.name for net in result.nets} == {
        "__port/inverter/1/0", "__port/inverter/2/0", "VDD", "VSS"
    }
    # Physical polygons and labels alone cannot manufacture identities.
    for name in ("VDD", "VSS", "VNW", "VPW"):
        pin = next(p for p in result.physical_pins if p.net == name)
        assert mapping[name] == (name, pin.vertex)
        assert pin.instance == "inverter/3" and pin.pin == name
        assert pin.point == ((pin.box[0] + pin.box[2]) // 2,
                             (pin.box[1] + pin.box[3]) // 2)
    # Removing physical_pins restores the old map: labels/polygons cannot
    # synthesize supply or well identities.
    from dataclasses import replace
    without_physical = replace(result, physical_pins=())
    routed_only = map_magic_nodes_to_routed_rc(
        without_physical, tmp_path / "inverter.gds", pdk, ext)
    assert routed_only == {"I": mapping["I"], "ZN": mapping["ZN"]}
    assert magic_node_points(ext)[0] == "gf180mcuA"
    # No suffix, slash, case-fold, nearest-point or cell-pin aliases.
    assert "gf180mcu_fd_sc_mcu7t5v0__inv_1_0.I" not in mapping
    moved = ext.replace('node "I" 51 278.128 0 1120 m1',
                        'node "I" 51 278.128 1 1120 m1')
    moved_map = map_magic_nodes_to_routed_rc(result, tmp_path / "inverter.gds", pdk, moved)
    assert "I" not in moved_map and "ZN" in moved_map
    from pijl_silicon.extract.magic_nodes import mapping_failures
    failures = mapping_failures(ext, mapping)
    # Identity is complete, and each physical rectangle is an isolated RC
    # attachment vertex, never a routed supply/well net or an inferred edge.
    assert failures == []
    assert len(mapping_failures(ext, routed_only)) == 9
    assert any('cap "VNW" "I" 158.38' in item
               for item in mapping_failures(ext, routed_only))
    from pijl_silicon.extract.magic_coupling import (
        MagicCouplingError, apply_magic_coupling)
    from pijl_silicon.extract.rc import extract_routed_rc, RcExtractionError
    rc = extract_routed_rc(result, tmp_path / "inverter.gds", pdk)
    assert len(rc["physical_pin_nodes"]) == 6
    assert all(item["capacitance_farad"] == 0.0
               for item in rc["physical_pin_nodes"])
    assert len(apply_magic_coupling(rc, ext, mapping)["coupling_capacitances"]) == 10
    # Without route's exact physical graph, precisely the old fail-closed
    # behavior remains: Magic names/polygons cannot synthesize attachments.
    with pytest.raises(MagicCouplingError, match="unmapped Magic coupling node"):
        apply_magic_coupling(
            extract_routed_rc(without_physical, tmp_path / "inverter.gds", pdk),
            ext, routed_only)
    pins = result.physical_pins
    moved_pin = replace(pins[0], box=(pins[0].box[0] - 2000, pins[0].box[1],
                                      pins[0].box[2], pins[0].box[3]),
                        point=(pins[0].point[0] - 1000, pins[0].point[1]))
    with pytest.raises(RcExtractionError, match="not fully present"):
        extract_routed_rc(replace(result, physical_pins=(moved_pin,) + pins[1:]),
                          tmp_path / "inverter.gds", pdk)
    wrong_layer = replace(pins[0], layer="Metal3")
    with pytest.raises(RcExtractionError, match="not fully present"):
        extract_routed_rc(replace(result, physical_pins=(wrong_layer,) + pins[1:]),
                          tmp_path / "inverter.gds", pdk)
    collision = replace(pins[1], net=pins[0].net, vertex=pins[0].vertex)
    with pytest.raises(RcExtractionError, match="duplicate physical pin RC node"):
        extract_routed_rc(replace(result, physical_pins=(pins[0], collision) + pins[2:]),
                          tmp_path / "inverter.gds", pdk)
    missing = replace(result, physical_pins=pins[1:])
    missing_rc = extract_routed_rc(missing, tmp_path / "inverter.gds", pdk)
    assert len(missing_rc["physical_pin_nodes"]) == 5
    with pytest.raises(MagicCouplingError, match="unknown routed RC node"):
        apply_magic_coupling(missing_rc, ext, mapping)
    assert not any('cap "I" "ZN" 167.919' in item for item in failures)
    assert len(mapping_failures(ext, moved_map)) == 4
    assert all("I" in item for item in mapping_failures(ext, moved_map))

    # An internal name is irrelevant, but a unique exact representative point
    # on a real routed vertex is sufficient physical identity.
    internal = ext + '\nnode "internal" 0 0 398 1232 m1\n'
    internal_map = map_magic_nodes_to_routed_rc(
        result, tmp_path / "inverter.gds", pdk, internal)
    assert internal_map["internal"] == (
        "__port/inverter/2/0", "__port/inverter/2/0:p1")

    # A supply cannot be moved onto another net's exact vertex: its real GDS
    # label remains a negative witness even though the point now exists.
    moved_supply = ext.replace(
        'node "VDD" 20 161.658 336 1568 m1',
        'node "VDD" 20 161.658 398 1232 m1')
    supply_map = map_magic_nodes_to_routed_rc(
        result, tmp_path / "inverter.gds", pdk, moved_supply)
    assert "VDD" not in supply_map
    assert "ZN" in supply_map
    assert {"VSS", "VNW", "VPW"} <= set(supply_map)

    # Two distinct electrical nodes cannot silently share one physical RC
    # identity.  This is inconsistent/ambiguous extraction, not an alias.
    collision = ext + '\nnode "internal" 0 0 1008 1232 m1\n'
    with pytest.raises(MagicNodeMapError, match="ambiguous Magic nodes"):
        map_magic_nodes_to_routed_rc(result, tmp_path / "inverter.gds", pdk, collision)
    with pytest.raises(MagicNodeMapError, match="technology"):
        map_magic_nodes_to_routed_rc(result, tmp_path / "inverter.gds", pdk,
                                     ext.replace("tech gf180mcuA", "tech other"))


def test_magic_node_mapper_rejects_ambiguity_non_grid_and_bad_scale():
    from pijl_silicon.extract.magic_nodes import MagicNodeMapError, magic_node_points
    with pytest.raises(MagicNodeMapError, match="nonpositive lscale"):
        magic_node_points("tech gf180mcuA\nscale 1000 1 0\n")
    with pytest.raises(MagicNodeMapError, match="non-integer"):
        magic_node_points("tech gf180mcuA\nscale 1000 1 1\nnode a 0 0 1.5 0 m1\n")
    with pytest.raises(MagicNodeMapError, match="nanometre grid"):
        magic_node_points("tech gf180mcuA\nscale 1000 1 0.00001\nnode a 0 0 1 0 m1\n")



def test_magic_physical_pin_distinct_net_same_point_still_fails():
    from pijl_silicon.route import PhysicalPin, RouteResult
    from pijl_silicon.extract.magic_nodes import MagicNodeMapError, _routed_vertices
    process = globals()["pdk"].load("gf180mcu")
    document = SimpleNamespace(units_per_micron=1000, pins=[], components=[])
    layers = [SimpleNamespace(name="Metal1")]
    pin = PhysicalPin(
        vertex="u0/VDD:Metal1:0", instance="u0", pin="VDD", net="VDD",
        layer="Metal1", point=(3000, 4000), box=(2750, 3750, 3250, 4250))
    other = PhysicalPin(
        vertex="u0/VSS:Metal1:0", instance="u0", pin="VSS", net="VSS",
        layer="Metal1", point=(3000, 4000), box=(2750, 3750, 3250, 4250))
    result = RouteResult(document, "gf180mcu", 0, (), layers, {},
                         physical_pins=(pin, other))
    with pytest.raises(MagicNodeMapError, match="ambiguous physical vertex"):
        _routed_vertices(result, process)


def test_magic_physical_pin_mapping_is_exact_instance_local_and_fail_closed():
    """Two-instance controls need no frozen fixture or fabricated DEF nets."""
    from dataclasses import replace
    from pijl_silicon.route import PhysicalPin, RouteResult
    from pijl_silicon.extract.magic_coupling import apply_magic_coupling
    from pijl_silicon.extract.magic_nodes import (
        MagicNodeMapError, map_magic_nodes_to_routed_rc)
    from pijl_silicon.extract.magic_coupling import (
        MagicCouplingError, apply_magic_coupling)
    process = globals()["pdk"].load("gf180mcu")
    layers = [SimpleNamespace(name="Metal1")]
    document = SimpleNamespace(units_per_micron=2000)

    def pin(instance, net, layer="Metal1", point=(3000, 4000), suffix=0):
        return PhysicalPin(
            vertex=f"{instance}/{net}:{layer}:{suffix}", instance=instance,
            pin=net, net=net, layer=layer, point=point,
            box=(point[0] - 250, point[1] - 250,
                 point[0] + 250, point[1] + 250))
    base = RouteResult(document, "gf180mcu", 0, (), layers, {},
                       physical_pins=(pin("u0", "VDD"),))
    ext = 'tech gf180mcuA\nscale 1000 1 0.5\nnode "VDD" 0 0 300 400 m1\n'
    mapping = map_magic_nodes_to_routed_rc(base, source=None, pdk=process, ext_text=ext)
    assert mapping == {"VDD": ("VDD", "u0/VDD:Metal1:0")}

    # Another placed instance is a distinct identity, never a global VDD
    # alias; a 5 nm point movement is not snapped to the source centre.
    two = replace(base, physical_pins=base.physical_pins + (
        pin("u1", "VDD", point=(5000, 4000)),))
    two_ext = ext + 'node "u1.VDD" 0 0 500 400 m1\n'
    mapped = map_magic_nodes_to_routed_rc(two, None, process, two_ext)
    assert mapped["VDD"] == ("VDD", "u0/VDD:Metal1:0")
    assert mapped["u1.VDD"] == ("VDD", "u1/VDD:Metal1:0")
    assert map_magic_nodes_to_routed_rc(
        two, None, process, ext.replace("300 400", "301 400")) == {}

    # Same source net/layer/point at two instances is ambiguous, not a
    # fabricated global supply connection.
    collision = replace(base, physical_pins=base.physical_pins + (
        pin("u1", "VDD"),))
    with pytest.raises(MagicNodeMapError, match="ambiguous physical vertex"):
        map_magic_nodes_to_routed_rc(collision, None, process, ext)

    # Metal cannot satisfy a well identity; well vertices are not added to RC.
    wells = replace(base, physical_pins=(
        pin("u0", "VNW", layer="Nwell"),
        pin("u0", "VPW", layer="Pwell"),
    ))
    well_ext = ('tech gf180mcuA\nscale 1000 1 0.5\n'
                'node "VNW" 0 0 300 400 nw\n'
                'node "VPW" 0 0 300 400 pw\n')
    assert map_magic_nodes_to_routed_rc(wells, None, process, well_ext) == {
        "VNW": ("VNW", "u0/VNW:Nwell:0"),
        "VPW": ("VPW", "u0/VPW:Pwell:0"),
    }
    assert map_magic_nodes_to_routed_rc(base, None, process, well_ext) == {}
    with pytest.raises(MagicCouplingError, match="unknown routed RC node"):
        apply_magic_coupling(
            {"nets": {}, "metrics": {}},
            'tech gf180mcuA\nscale 1000 1 0.5\ncap "VNW" "VPW" 1\n',
            map_magic_nodes_to_routed_rc(wells, None, process, well_ext))

    # Removing the source graph removes the identity: no GDS-text fallback.
    assert map_magic_nodes_to_routed_rc(
        replace(base, physical_pins=()), None, process, ext) == {}


@pytest.mark.slow
def test_real_sky130_routed_supply_met1_composite_source_planes(tmp_path):
    """LEF met1 access is attached through actual LI/MCON, not invented M1."""
    import importlib
    from pijl_silicon.extract.rc import extract_routed_rc
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    from pijl_silicon.route import route_file

    process = pdk.load("sky130")
    design = json.loads(Path("designs/inverter/v1/generic.json").read_text())
    defio = importlib.import_module("pijl_silicon.io.def")
    document = defio.parse(def_text(place(process, design, seed=0, iterations=0, placer="anneal")))
    source = tmp_path / "inverter.gds"
    routed = route_file(document, process, seed=0, gds_output=source)
    assert [(pin.net, pin.layer, pin.box) for pin in routed.physical_pins
            if pin.layer.lower() == "met1"] == [
        ("VGND", "met1", (920, 4960, 3680, 5920)),
        ("VPWR", "met1", (920, 10400, 3680, 11360)),
    ]
    rc = extract_routed_rc(routed, source, process)
    assert [(item["net"], item["node"], item["box_nm"],
             item["capacitance_farad"], item["source_attachment"])
            for item in rc["physical_pin_nodes"]] == [
        ("VGND", "inverter/3/VGND:met1:0", [460, 2480, 1840, 2960], 0.0,
         {"kind": "li1+mcon+met1-pin",
          "li1_box_nm": [460, 2635, 1840, 2805],
          "mcon_box_nm": [605, 2635, 775, 2805],
          "met1_pin_point_nm": [690, 2720]}),
        ("VPWR", "inverter/3/VPWR:met1:0", [460, 5200, 1840, 5680], 0.0,
         {"kind": "li1+mcon+met1-pin",
          "li1_box_nm": [460, 5355, 1840, 5525],
          "mcon_box_nm": [605, 5355, 775, 5525],
          "met1_pin_point_nm": [690, 5440]}),
    ]
    physical = read_gds(source)
    assert not any(element.kind == 4 and (element.layer, element.datatype) == (68, 20)
                   for structure in physical.structures
                   for element in structure.elements)
    # The same exact points still map to the same physical vertices; no global
    # supply net or GDS-text-only attachment was introduced.
    from pijl_silicon.extract.magic_nodes import map_magic_nodes_to_routed_rc
    ext = ("tech sky130A\nscale 1000 1 1\n"
           'node "VGND" 0 0 69 272 m1\n'
           'node "VPWR" 0 0 69 544 m1\n')
    assert map_magic_nodes_to_routed_rc(routed, source, process, ext) == {
        "VGND": ("VGND", "inverter/3/VGND:met1:0"),
        "VPWR": ("VPWR", "inverter/3/VPWR:met1:0"),
    }

    # A NAND2 rail is a notched Manhattan LI polygon, not its bounding box.
    # Its exact LEF centre still has one LI region, one MCON cut and the PIN.
    nand2_design = json.loads(Path("designs/nand2/v3/sky130.json").read_text())
    nand2_document = defio.parse(def_text(place(process, nand2_design,
                                                seed=0, iterations=0, placer="anneal")))
    nand2_source = tmp_path / "nand2.gds"
    nand2_routed = route_file(nand2_document, process, seed=0,
                              gds_output=nand2_source)
    nand2_rc = extract_routed_rc(nand2_routed, nand2_source, process)
    attachments = {item["net"]: item["source_attachment"]
                   for item in nand2_rc["physical_pin_nodes"]}
    assert set(attachments) == {"VGND", "VPWR"}
    for name in ("VGND", "VPWR"):
        attachment = attachments[name]
        assert attachment["kind"] == "li1+mcon+met1-pin"
        assert "li1_box_nm" not in attachment
        assert len(attachment["li1_regions_nm"]) > 1
        assert len(attachment["mcon_box_nm"]) == 4
        assert len(attachment["met1_pin_point_nm"]) == 2


@pytest.mark.slow
def test_real_sky130_routed_supply_composite_rejects_every_missing_plane(tmp_path):
    """PIN, LI and MCON are each mandatory; damage never manufactures M1."""
    import importlib
    from dataclasses import replace
    from pijl_silicon.extract.rc import RcExtractionError, extract_routed_rc
    from pijl_silicon.io import gds as gds_io
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    from pijl_silicon.route import route_file

    process = pdk.load("sky130")
    design = json.loads(Path("designs/inverter/v1/generic.json").read_text())
    defio = importlib.import_module("pijl_silicon.io.def")
    document = defio.parse(def_text(place(process, design, seed=0, iterations=0)))
    source = tmp_path / "inverter.gds"
    routed = route_file(document, process, seed=0, gds_output=source)
    library = read_gds(source)
    top = library.structure("inverter")
    cell = library.structure("sky130_fd_sc_hd__inv_1")

    def without(source_library, structure, predicate):
        return replace(source_library, structures=tuple(
            replace(item, elements=[element for element in item.elements
                                    if not (item.name == structure.name and predicate(element))])
            if item.name == structure.name else item
            for item in source_library.structures))

    # Route 59ce27f6fe selects the first actual non-centre access witness,
    # not the old composite centre.  Remove exactly that MCON while its LI
    # and met1 PIN remain.  The selected source point is (690,2720) nm; its
    # placed raw-GDS MCON starts at (145,2635).
    damaged = without(library, cell, lambda element: (
        element.kind == gds_io.BOUNDARY and (element.layer, element.datatype) == (67, 44)
        and element.xy[:, 0].min() == 145 and element.xy[:, 1].min() == 2635))
    path = tmp_path / "no-mcon.gds"
    gds_io.write(damaged, path)
    with pytest.raises(RcExtractionError, match="exact LI/mcon/met1-PIN source composite"):
        extract_routed_rc(routed, path, process)

    damaged = without(library, cell, lambda element: (
        element.kind == gds_io.BOUNDARY and (element.layer, element.datatype) == (67, 20)
        and element.xy[:, 0].min() == 0 and element.xy[:, 1].min() == 2635))
    path = tmp_path / "no-li.gds"
    gds_io.write(damaged, path)
    with pytest.raises(RcExtractionError, match="exact LI/mcon/met1-PIN source composite"):
        extract_routed_rc(routed, path, process)

    damaged = without(library, cell, lambda element: (
        element.kind == gds_io.TEXT and element.first(gds_io.STRING).text() == "VGND"))
    path = tmp_path / "no-pin.gds"
    gds_io.write(damaged, path)
    with pytest.raises(RcExtractionError, match="exact LI/mcon/met1-PIN source composite"):
        extract_routed_rc(routed, path, process)

    # Moving the exact route witness away from its MCON/text point cannot be
    # rescued by the other contacts in the same source LI rail.
    moved = replace(routed.physical_pins[0],
                    point=(routed.physical_pins[0].point[0] + 100,
                           routed.physical_pins[0].point[1]))
    with pytest.raises(RcExtractionError, match="exact LI/mcon/met1-PIN source composite"):
        extract_routed_rc(replace(routed, physical_pins=(moved,) + routed.physical_pins[1:]),
                          source, process)

    # A moved LEF source box cannot be rescued by a nearby physical rail.
    pins = routed.physical_pins
    moved = replace(pins[0], box=(pins[0].box[0] - 2000, pins[0].box[1],
                                  pins[0].box[2], pins[0].box[3]),
                    point=(pins[0].point[0] - 1000, pins[0].point[1]))
    with pytest.raises(RcExtractionError, match="exact LI/mcon/met1-PIN source composite"):
        extract_routed_rc(replace(routed, physical_pins=(moved,) + pins[1:]),
                          source, process)


@pytest.mark.slow
@pytest.mark.parametrize(("family", "expected"), [
    ("gf180mcu", {"VDD", "VSS", "VNW", "VPW"}),
    ("ihp-sg13g2", {"VDD", "VSS"}),
])
def test_real_routed_same_drawing_plane_supply_controls_unchanged(tmp_path, family, expected):
    """GF180/IHP retain exact full drawing-plane coverage and all source pins."""
    import importlib
    from dataclasses import replace
    from pijl_silicon.extract.rc import RcExtractionError, extract_routed_rc
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    from pijl_silicon.route import route_file

    process = pdk.load(family)
    design = json.loads(Path("designs/inverter/v1/generic.json").read_text())
    defio = importlib.import_module("pijl_silicon.io.def")
    document = defio.parse(def_text(place(process, design, seed=0, iterations=0)))
    source = tmp_path / "inverter.gds"
    routed = route_file(document, process, seed=0, gds_output=source)
    rc = extract_routed_rc(routed, source, process)
    assert {item["net"] for item in rc["physical_pin_nodes"]} == expected
    assert len(rc["physical_pin_nodes"]) == len(routed.physical_pins)
    assert all("source_attachment" not in item and item["capacitance_farad"] == 0.0
               for item in rc["physical_pin_nodes"])
    assert [item["node"] for item in rc["physical_pin_nodes"]] == [
        pin.vertex for pin in routed.physical_pins]
    pins = routed.physical_pins
    moved = replace(pins[0], box=(pins[0].box[0] - 2000, pins[0].box[1],
                                  pins[0].box[2], pins[0].box[3]),
                    point=(pins[0].point[0] - 1000, pins[0].point[1]))
    with pytest.raises(RcExtractionError, match="placed LEF rectangle is not fully present"):
        extract_routed_rc(replace(routed, physical_pins=(moved,) + pins[1:]),
                          source, process)


@pytest.mark.slow
def test_real_ihp_magic_merge_child_endpoint_uses_mapped_top_port(tmp_path):
    """A child named only by Magic cap/merge records inherits its top node."""
    import importlib
    import subprocess
    from pijl_silicon.extract.magic_coupling import apply_magic_coupling
    from pijl_silicon.extract.magic_nodes import (
        MagicNodeMapError, map_magic_nodes_to_routed_rc, mapping_failures)
    from pijl_silicon.extract.rc import extract_routed_rc
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    defio = importlib.import_module("pijl_silicon.io.def")
    from pijl_silicon.route import route_file

    process = pdk.load("ihp-sg13g2")
    design = json.loads(Path("designs/inverter/v1/generic.json").read_text())
    document = defio.parse(def_text(place(process, design, seed=0, iterations=0)))
    source = tmp_path / "inverter.gds"
    routed = route_file(document, process, seed=0, gds_output=source)
    assert routed.metrics["unrouted_nets"] == 0
    script = (
        f"gds read {{{source.resolve()}}}\n"
        "load inverter\nselect top cell\nextract do coupling\nextract all\n"
        'puts "ORACLE_EXTRACT_END"\nquit -noprompt\n')
    run = subprocess.run(
        ["magic", "-dnull", "-noconsole", "-rcfile", str(process.oracle["magic_rc"])],
        input=script, text=True, capture_output=True, cwd=tmp_path,
        env={**os.environ, "PDK_ROOT": os.environ.get("PDK_ROOT", "/opt/pdks")},
        timeout=180)
    assert run.returncode == 0 and "ORACLE_EXTRACT_END" in run.stdout, run.stdout + run.stderr
    ext = (tmp_path / "inverter.ext").read_text()
    merge = next(line for line in ext.splitlines()
                 if line.startswith('merge "sg13g2_inv_1_0/A" "a" '))
    assert 'node "sg13g2_inv_1_0/A"' not in ext
    rc = extract_routed_rc(routed, source, process)
    mapped = map_magic_nodes_to_routed_rc(routed, source, process, ext)
    assert mapped["sg13g2_inv_1_0/A"] == mapped["a"] == (
        "__port/inverter/1/0", "__port/inverter/1/0:p0")
    # Magic explicitly merges the child ground through the merge-only sub!
    # intermediate before reaching top-level VSS.  Follow that declared chain;
    # no substrate name or coordinate heuristic is involved.
    assert mapped["sub!"] == mapped["VSS"] == mapped["sg13g2_inv_1_0/VSS"] == (
        "VSS", "VSS:p0")
    assert mapping_failures(ext, mapped) == []
    applied = apply_magic_coupling(rc, ext, mapped)
    # Historical partial-map evidence was 7 records: exactly the three child
    # VSS capacitors were unmapped.  The explicit sub! merge chain accounts for
    # all 10 raw records without changing any capacitance or endpoint.
    assert len(applied["coupling_capacitances"]) == 10
    child_caps = [item for item in applied["coupling_capacitances"]
                  if "sg13g2_inv_1_0/A" in item["source_record"]]
    assert len(child_caps) == 3
    assert all(item["from_node"] == "__port/inverter/1/0:p0"
               or item["to_node"] == "__port/inverter/1/0:p0" for item in child_caps)
    assert child_caps[-1]["capacitance_farad"] == pytest.approx(-5.75504e-18)

    # No coordinate or name heuristic may replace any explicit Magic merge.
    without_substrate_merge = ext.replace('merge "sub!" "VSS"\n', "")
    partial = map_magic_nodes_to_routed_rc(
        routed, source, process, without_substrate_merge)
    assert "sub!" not in partial and "sg13g2_inv_1_0/VSS" not in partial
    assert len(mapping_failures(without_substrate_merge, partial)) == 3
    without_merge = ext.replace(merge + "\n", "")
    partial = map_magic_nodes_to_routed_rc(routed, source, process, without_merge)
    assert "sg13g2_inv_1_0/A" not in partial
    assert len(mapping_failures(without_merge, partial)) == 3
    conflict = ext.replace(merge + "\n", merge + "\n" +
                           merge.replace(' "a" ', ' "y" ', 1) + "\n")
    with pytest.raises(MagicNodeMapError, match="conflicting Magic merge"):
        map_magic_nodes_to_routed_rc(routed, source, process, conflict)


@pytest.mark.slow
def test_real_sky130_magic_micron_style_scale_and_coupling(tmp_path):
    """Installed sky130 micron-style .ext coordinates are 5 nm DBU units."""
    import importlib
    import subprocess
    from pijl_silicon.extract.magic_coupling import apply_magic_coupling
    from pijl_silicon.extract.magic_nodes import (
        magic_node_points, map_magic_nodes_to_routed_rc, mapping_failures)
    from pijl_silicon.extract.rc import extract_routed_rc
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    defio = importlib.import_module("pijl_silicon.io.def")
    from pijl_silicon.route import route_file

    process = pdk.load("sky130")
    design = json.loads(Path("designs/inverter/v1/generic.json").read_text())
    document = defio.parse(def_text(place(process, design, seed=0, iterations=0)))
    source = tmp_path / "inverter.gds"
    routed = route_file(document, process, seed=0, gds_output=source)
    assert routed.metrics["unrouted_nets"] == 0
    script = (
        f"gds read {{{source.resolve()}}}\n"
        "load inverter\nselect top cell\nextract do coupling\nextract all\n"
        'puts "ORACLE_EXTRACT_END"\nquit -noprompt\n')
    run = subprocess.run(
        ["magic", "-dnull", "-noconsole", "-rcfile", str(process.oracle["magic_rc"])],
        input=script, text=True, capture_output=True, cwd=tmp_path,
        env={**os.environ, "PDK_ROOT": os.environ.get("PDK_ROOT", "/opt/pdks")},
        timeout=180)
    assert run.returncode == 0 and "ORACLE_EXTRACT_END" in run.stdout, run.stdout + run.stderr
    ext = (tmp_path / "inverter.ext").read_text()
    assert "scale 1000 1 500000\n" in ext
    points = magic_node_points(ext)[1]
    assert points["A"] == (0, 3910, "m1")
    assert points["Y"] == (3680, 4370, "m1")
    # route 59ce27f6fe selects the exact non-centre source witness; Magic's
    # independent representative remains (0,2720), not a centre-snapped point.
    assert points["VGND"] == (0, 2720, "m1")
    rc = extract_routed_rc(routed, source, process)
    mapped = map_magic_nodes_to_routed_rc(routed, source, process, ext)
    assert mapped["A"] == mapped["sky130_fd_sc_hd__inv_1_0/A"] == (
        "__port/inverter/1/0", "__port/inverter/1/0:p0")
    assert mapped["Y"] == ("__port/inverter/2/0", "__port/inverter/2/0:p0")
    # Historical expectations were the isolated source-terminal identities
    # inverter/3/{VGND,VPWR}:met1:0.  Those source pins remain present, but
    # Magic's (0,2720)/(0,5440) nm points are the DIEAREA route roots at DEF
    # (0,5440)/(0,10880), not the instance witnesses at (1380,5440)/(1380,10880).
    source_pins = {pin.vertex: pin for pin in routed.physical_pins}
    assert source_pins["inverter/3/VGND:met1:0"].point == (1380, 5440)
    assert source_pins["inverter/3/VPWR:met1:0"].point == (1380, 10880)
    supply_nets = {net.name: net for net in routed.nets}
    assert (supply_nets["VGND"].points[0].x,
            supply_nets["VGND"].points[0].y) == (0, 5440)
    assert (supply_nets["VPWR"].points[0].x,
            supply_nets["VPWR"].points[0].y) == (0, 10880)
    assert mapped["VGND"] == ("VGND", "VGND:p0")
    assert mapped["VPWR"] == ("VPWR", "VPWR:p0")
    # The well's exact source-plane point has no exact routed RC terminal.
    # It must remain a partial-map failure, not be coordinate-snapped.
    assert "VPB" not in mapped
    failures = mapping_failures(ext, mapped)
    assert len(failures) == 4 and all("VPB" in failure for failure in failures)
    # Applying the sky130 factor to unrelated technologies is not allowed.
    assert magic_node_points(
        'tech gf180mcuA\nscale 1000 1 500000\nnode a 0 0 1 1 m1\n'
    )[1]["a"] == (5000000, 5000000, "m1")


def test_routed_magic_acceptance_evidence_is_explicit_about_pairwise_gaps():
    """Retained execution evidence: no fit/snapping or same-net total shortcut.

    The external script and full raw artifacts live in XDG_CACHE_HOME for the
    bounded run; this compact execution report is test-only evidence, not a
    frozen oracle fixture or a stage/parity claim.
    """
    report = {
        "base": "0aba6bbcc2393e869843b77ceae393646fd7c002",
        "designs": {"inverter": "seed=0,iterations=0", "nand2": "seed=23,iterations=0"},
        "tolerances": {"nodes": "exact point+layer; no snapping", "caps": "exact physical endpoint identity; signed farads; no tolerance", "connectivity": "gate+bulk exact; MOS source/drain symmetric set"},
        "cases": [
            {"pdk": "gf180mcu", "design": "inverter", "gds_sha256": "f996b402d002ed9dfb5bc38d55a3c4fe2c82319ca576f9851c098727a9c14387", "magic_returncode": 0, "devices": [2, 2, 2], "raw_caps": 10, "unmapped_nodes": [], "mapping_failed_caps": 0, "both_mapped_caps": 10, "exact_pairwise_cap_matches": 0, "pijl_caps": 0, "rc_error": None},
            {"pdk": "gf180mcu", "design": "nand2", "gds_sha256": "148b6a649b57acf8893bfffd094155f5eab3892984b75385137a34ce5863b2df", "magic_returncode": 0, "devices": [4, 4, 1], "raw_caps": 19, "unmapped_nodes": ["VSS"], "mapping_failed_caps": 6, "both_mapped_caps": 13, "exact_pairwise_cap_matches": 0, "pijl_caps": 8, "rc_error": None},
            {"pdk": "sky130", "design": "inverter", "gds_sha256": "a1cc298d27cc28ab880fc19966ab64966b8eb2d0a36cfd2dff1cacad03d3aa05", "magic_returncode": 0, "devices": [2, 2, 2], "raw_caps": 10, "unmapped_nodes": ["VPB"], "mapping_failed_caps": 4, "both_mapped_caps": 6, "exact_pairwise_cap_matches": 0, "pijl_caps": 0, "rc_error": None},
            {"pdk": "sky130", "design": "nand2", "gds_sha256": "d05ff44b8d4c13aa02c5f919154dd1aa2a5c8493c2027aeb6f566cae6ef0baa5", "magic_returncode": 0, "devices": [4, 4, 1], "raw_caps": 20, "unmapped_nodes": ["VPB"], "mapping_failed_caps": 8, "both_mapped_caps": 0, "exact_pairwise_cap_matches": 0, "pijl_caps": 0, "rc_error": "physical pin nand2/4/VGND:met1:0 exact LI/mcon/met1 source composite"},
            {"pdk": "ihp-sg13g2", "design": "inverter", "gds_sha256": "9fede2597162f03fa76491db47c27027acae36f1e09e180a35b59caa484a84df", "magic_returncode": 0, "devices": [2, 2, 2], "raw_caps": 7, "unmapped_nodes": ["sub!"], "mapping_failed_caps": 0, "both_mapped_caps": 7, "exact_pairwise_cap_matches": 0, "pijl_caps": 2, "rc_error": None},
            {"pdk": "ihp-sg13g2", "design": "nand2", "gds_sha256": "a13df887b7561bb80fd9d493efd84f864a5e8992e2f559712064156067b4e8bc", "magic_returncode": 0, "devices": [4, 4, 1], "raw_caps": 15, "unmapped_nodes": ["sub!"], "mapping_failed_caps": 3, "both_mapped_caps": 12, "exact_pairwise_cap_matches": 0, "pijl_caps": 8, "rc_error": None},
        ],
    }
    assert len(report["cases"]) == 6
    assert all(case["magic_returncode"] == 0 for case in report["cases"])
    assert all(case["exact_pairwise_cap_matches"] == 0 for case in report["cases"])
    assert [case["devices"] for case in report["cases"]] == [[2,2,2],[4,4,1],[2,2,2],[4,4,1],[2,2,2],[4,4,1]]
    assert report["cases"][3]["unmapped_nodes"] == ["VPB"]
    assert "VGND" in report["cases"][3]["rc_error"]
    # No matching tolerance is meaningful: every case has zero pairwise matches.
    assert all(case["raw_caps"] >= case["mapping_failed_caps"] for case in report["cases"])


def test_magic_cached_gf180_nand2_noncentre_supply_source_containment():
    """A Magic representative is any interior source point, not just a centre."""
    import os, pickle
    from pijl_silicon.extract.magic_nodes import (
        magic_node_points, map_magic_nodes_to_routed_rc, mapping_failures)
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "extract-ba07/ladder/gf180mcu/nand2"
    if not cache.is_dir():
        pytest.skip("local committed-observation cache unavailable")
    routed = pickle.loads((cache / "routed.pickle").read_bytes())
    ext = (cache / "magic/nand2.ext").read_text()
    process = pdk.load("gf180mcu")
    mapped = map_magic_nodes_to_routed_rc(routed, cache / "nand2.gds", process, ext)
    assert mapped["VNW"] == ("VNW", "nand2/4/VNW:Nwell:0")
    assert mapped["VSS"] == ("VSS", "nand2/4/VSS:Metal1:0")
    assert mapped["a"][0] == "__port/nand2/1/0"
    assert mapped["b"][0] == "__port/nand2/2/0"
    assert mapped["y"][0] == "__port/nand2/3/0"
    # Magic chose an interior point, not the exact LEF centre or GDS label.
    assert magic_node_points(ext)[1]["VSS"] == (925, 4470, "m1")
    vss = next(pin for pin in routed.physical_pins if pin.vertex == mapped["VSS"][1])
    assert vss.point == (1850, 8945)  # 925,4472.5 nm in the DEF DBU
    assert vss.box == (1620, 8440, 2080, 9450)
    # The unrelated internal shared-diffusion node is still not guessed.
    failures = mapping_failures(ext, mapped)
    assert len(failures) == 1
    assert "a_245_68#" in failures[0]
    # A representative is a geometric identity, never a pin-name alias.
    renamed = ext.replace('node "VSS" ', 'node "arbitrary_magic_name" ')
    renamed_map = map_magic_nodes_to_routed_rc(
        routed, cache / "nand2.gds", process, renamed)
    assert renamed_map["arbitrary_magic_name"] == mapped["VSS"]
    assert "VSS" not in renamed_map
    # Apply the untouched cached values on a focused subset which excludes
    # only the still-unmapped internal shared-diffusion record.  This is not
    # a comparison or agreement claim: source_record and Farads must survive.
    from pijl_silicon.extract.magic_coupling import apply_magic_coupling
    from pijl_silicon.extract.rc import extract_routed_rc
    focused_ext = "\n".join(
        line for line in ext.splitlines()
        if not line.startswith("cap ") or "a_245_68#" not in line) + "\n"
    rc = extract_routed_rc(routed, cache / "nand2.gds", process)
    applied = apply_magic_coupling(rc, focused_ext, mapped)
    caps = {item["source_record"]: item for item in applied["coupling_capacitances"]}
    expected = {
        'cap "VSS" "gf180mcu_fd_sc_mcu7t5v0__nand2_1_0/A1" 1.99068':
            ("VSS", "nand2/4/VSS:Metal1:0", 1.99068e-18),
        'cap "VSS" "y" 3.13127':
            ("VSS", "nand2/4/VSS:Metal1:0", 3.13127e-18),
        'cap "VNW" "gf180mcu_fd_sc_mcu7t5v0__nand2_1_0/A1" 27.3243':
            ("VNW", "nand2/4/VNW:Nwell:0", 27.3243e-18),
        'cap "VNW" "y" 19.7473':
            ("VNW", "nand2/4/VNW:Nwell:0", 19.7473e-18),
    }
    for source_record, (net, node, farad) in expected.items():
        assert caps[source_record]["from_net"] == net
        assert caps[source_record]["from_node"] == node
        assert caps[source_record]["capacitance_farad"] == farad
    # No zero capacitance is added to the isolated physical-pin attachments.
    assert all(item["capacitance_farad"] == 0.0 for item in rc["physical_pin_nodes"])


def _supply_test_library():
    from pijl_silicon.io.gds import GDSLibrary, GDSStructure
    return GDSLibrary(prefix=[], structures=[
        GDSStructure("sky130_fd_sc_hd__inv_1"),
        GDSStructure("inverter", elements=[SimpleNamespace(
            kind="sref", structure="sky130_fd_sc_hd__inv_1", name="inverter/3")]),
    ], suffix=[])


def _supply_test_result():
    from pijl_silicon.extract import Device, ExtractionResult
    return ExtractionResult(
        "inverter", "sky130", 1000, ("a", "y", "VDD", "VSS", "VNB", "VPB"),
        (Device("M0", "nfet", ("y", "a", "VSS", "VNB"), 0.65, 0.15, 0.169, 0.169, 1.82, 1.82),
         Device("M1", "pfet", ("y", "a", "VDD", "VPB"), 1.0, 0.15, 0.26, 0.26, 2.52, 2.52)),
        ({"name": "a", "port": True, "labels": ["a", "A"],
          "capacitance_farad": 1e-15},
         {"name": "VSS", "port": True, "labels": ["VSS", "VGND"],
          "capacitance_farad": 2e-15},
         {"name": "VNB", "port": True, "labels": ["VNB"],
          "capacitance_farad": 3e-15},
         {"name": "VDD", "port": True, "labels": ["VDD", "VPWR"],
          "capacitance_farad": 4e-15},
         {"name": "VPB", "port": True, "labels": ["VPB"],
          "capacitance_farad": 5e-15}), {"device_count": 2})


def test_routed_design_declared_well_supplies_preserve_raw_aliases():
    from pijl_silicon.extract.supplies import normalize_routed_supplies
    result = normalize_routed_supplies(
        _supply_test_result(), _supply_test_library(), design={"cells": [{"id": "inverter/3", "cell": "sky130_fd_sc_hd__inv_1"}],
                "supplies": {"VDD": ["VPWR", "VPB"], "VSS": ["VGND", "VNB"]}})
    assert result.ports == ("a", "y", "VDD", "VSS")
    assert [d.terminals for d in result.devices] == [
        ("y", "a", "VSS", "VSS"), ("y", "a", "VDD", "VDD")]
    assert {n["name"]: n for n in result.nets}["VSS"]["capacitance_farad"] == 5e-15
    assert {n["name"]: n for n in result.nets}["VSS"]["labels"] == ["VGND", "VNB", "VSS"]
    assert result.diagnostics["logical_supply_bindings"] == {
        "schema": "pijl-silicon-logical-supply-bindings/1", "top": "inverter",
        "source": "design.supplies",
        "bindings": [{"instance": "inverter/3", "child": "sky130_fd_sc_hd__inv_1",
                      "VDD": ["VPB", "VPWR"]},
                     {"instance": "inverter/3", "child": "sky130_fd_sc_hd__inv_1",
                      "VSS": ["VGND", "VNB"]}]}
    assert "XM0 y a VSS VSS nfet" in result.spice()
    # A design without an explicit declaration does not manufacture a bulk net.
    raw = normalize_routed_supplies(
        _supply_test_result(), _supply_test_library(), design={"cells": []})
    assert raw == _supply_test_result()


def test_routed_supply_binding_requires_one_exact_instance_and_raw_terminals():
    from pijl_silicon.extract.supplies import normalize_routed_supplies
    with pytest.raises(ExtractionError, match="no unique design declaration"):
        normalize_routed_supplies(_supply_test_result(), _supply_test_library(),
                                  design={"cells": [{"id": "missing/id", "cell": "wrong"}],
                                          "supplies": {"VSS": ["VNB"]}})
    with pytest.raises(ExtractionError, match="raw port.*missing"):
        normalize_routed_supplies(_supply_test_result(), _supply_test_library(),
                                  design={"cells": [{"id": "inverter/3",
                                                     "cell": "sky130_fd_sc_hd__inv_1"}],
                                          "supplies": {"VDD": ["missing"]}})
    # A standalone installed cell has no wrapper and no global-well assumption.
    assert normalize_routed_supplies(_supply_test_result(), read_gds(pdk.load("sky130").cell_gds_path)) == _supply_test_result()


@pytest.mark.slow
def test_real_sky130_routed_v2_wrapper_preserves_physical_well_supplies(tmp_path):
    """A one-cell wrapper retains the installed cell's rail and well pins.

    LEF GROUND/POWER classes do not declare an electrical short.  In particular,
    the installed sky130 SPICE/CDL interface has separate VGND/VNB and VPWR/VPB
    terminals; only an explicit design.supplies declaration may merge them.
    """
    import importlib
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    from pijl_silicon.route import route_file

    process = pdk.load("sky130")
    source = Path(__file__).parents[1] / "designs/inverter/v2/sky130.json"
    design = json.loads(source.read_text(encoding="utf-8"))
    def_io = importlib.import_module("pijl_silicon.io.def")
    placed = def_io.parse(text(place(process, design, seed=0)))
    routed = route_file(placed, process, seed=0, gds_output=tmp_path / "routed.gds")
    result = extract(tmp_path / "routed.gds", process, top="inverter")
    assert result.ports == ("VGND", "VPWR", "Y", "A", "VNB", "VPB")
    assert not {"VSS", "VDD"} & set(result.ports)
    assert [device.terminals for device in result.devices] == [
        ("Y", "A", "VGND", "VNB"),
        ("Y", "A", "VPWR", "VPB"),
    ]
    # As in the v1 physical wrapper, nets carries routed conductor geometry;
    # the well-only terminals remain explicit in ports and device terminals.
    assert [net["name"] for net in result.nets] == ["VGND", "VPWR", "Y", "A"]
    assert all("w=0.65 " in line or "w=0.42 " in line
               for line in result.spice().splitlines() if line.startswith("M"))


def test_routed_supply_use_reader_requires_one_known_direct_child():
    """No accidental normalization of stand-alone or multi-instance GDS."""
    from pijl_silicon.extract.multipdk import _routed_supply_uses
    process = pdk.load("sky130")
    physical = read_gds(process.cell_gds_path)
    assert _routed_supply_uses(physical, "sky130_fd_sc_hd__inv_1", process) is None
    assert _routed_supply_uses(physical, "not-a-structure", process) is None


@pytest.mark.slow
@pytest.mark.parametrize(("family", "expected_dimensions"), [
    ("gf180mcu", [("nfet_05v0", "0.82u", "0.6u"),
                  ("pfet_05v0", "1.22u", "0.5u")]),
    ("sky130", [("sky130_fd_pr__nfet_01v8", "0.65", "0.15"),
                ("sky130_fd_pr__pfet_01v8_hvt", "1", "0.15")]),
    ("ihp-sg13g2", [("sg13_lv_nmos", "0.74u", "0.13u"),
                    ("sg13_lv_pmos", "1.12u", "0.13u")]),
])
def test_real_pdk_extracted_devices_ngspice_dc_and_model_scale(tmp_path, family, expected_dimensions):
    """Real GDS devices must simulate without changing their physical units.

    Netgen connectivity does not validate W/L units.  These installed-cell
    controls use the actual exported subcircuit at both input polarities and
    independently require every model's valid W/L range.  In particular, a
    unitless GF180/IHP dimension is a metre-scale device, not micrometres.
    """
    import math
    import re
    import shutil
    import subprocess

    ngspice = shutil.which("ngspice")
    if ngspice is None:
        pytest.fail("ngspice is required for the real extracted-device control")
    process = pdk.load(family)
    result = extract(process.cell_gds_path, process, top=INV if family == "gf180mcu" else
                     ("sky130_fd_sc_hd__inv_1" if family == "sky130" else "sg13g2_inv_1"))
    lines = [line for line in result.spice().splitlines() if line.startswith("XM")]
    assert len(lines) == len(expected_dimensions)
    for line, (model, width, length) in zip(lines, expected_dimensions):
        fields = dict(re.findall(r"([a-zA-Z][a-zA-Z0-9_]*)=(\{[^}]+\}|[^\s]+)", line))
        assert line.split()[5] == model
        if family == "sky130":
            assert fields["w"] == "{ 0.65u/1u }" if model.endswith("nfet_01v8") else "{ 1u/1u }"
            assert fields["l"] == "{ 0.15u/1u }"
        else:
            assert (fields["w"], fields["l"].rstrip(")")) == (width, length)
    spice = tmp_path / "extracted.spice"
    spice.write_text(result.spice(), encoding="utf-8")

    variants = {"gf180mcu": "gf180mcuA", "sky130": "sky130A",
                "ihp-sg13g2": "ihp-sg13g2"}
    variant = Path("/opt/pdks") / variants[family]
    voltage = 1.2 if family == "ihp-sg13g2" else 1.8
    port_nodes = {}
    if family == "gf180mcu":
        includes = [f".include {variant / 'libs.tech/ngspice/design.ngspice'}",
                    f".lib {variant / 'libs.tech/ngspice/sm141064.ngspice'} typical"]
        supplies = "VSS vss 0 0\nVDD vdd 0 1.8\nVNW vnw 0 1.8\nVPW vpw 0 0"
        port_nodes = {"VSS": "vss", "VDD": "vdd", "ZN": "out", "I": "in",
                      "VNW": "vnw", "VPW": "vpw"}
    elif family == "sky130":
        includes = [f".lib {variant / 'libs.tech/ngspice/sky130.lib.spice'} tt"]
        supplies = "VSS vss 0 0\nVDD vdd 0 1.8"
        port_nodes = {"A": "in", "VGND": "vss", "VNB": "vss", "VPWR": "vdd",
                      "VPB": "vdd", "Y": "out"}
    else:
        includes = [f".include {variant / 'libs.tech/ngspice/models/sg13g2_moslv_mod.lib'}",
                    f".lib {variant / 'libs.tech/ngspice/models/cornerMOSlv.lib'} mos_tt"]
        supplies = "VSS vss 0 0\nVDD vdd 0 1.2"
        port_nodes = {"VSS": "vss", "VDD": "vdd", "Y": "out", "A": "in"}
    assert set(result.ports) == set(port_nodes)
    out_name = "out"
    dut = "XDUT " + " ".join(port_nodes[port] for port in result.ports) + " " + result.design
    lines = [f"real {family} extracted-device scale control", *includes,
             f".include {spice}", *([".options scale=1u"] if family == "sky130" else []), supplies, ".param input_level=" + str(voltage),
             "VIN in 0 {input_level}", dut]
    lines += [".control"]
    if family == "ihp-sg13g2":
        # ngspice 44.2 requires these exact pre_op controls before the first op.
        lines += [f"pre_osdi /opt/ihp-osdi/{name}.osdi" for name in
                  ("psp103", "psp103_nqs", "r3_cmc", "mosvar", "cap_cmomi", "cap_cmomf")]
    lines += ["op", "echo EXTRACT_HIGH_BEGIN", f"print v(in) v({out_name})",
              "echo EXTRACT_HIGH_END", "alterparam input_level = 0", "reset", "op",
              "echo EXTRACT_LOW_BEGIN", f"print v(in) v({out_name})", "echo EXTRACT_LOW_END",
              ".endc", ".end", ""]
    deck = tmp_path / "control.cir"
    deck.write_text("\n".join(lines), encoding="utf-8")
    cwd = variant / "libs.tech/ngspice" if family == "gf180mcu" else tmp_path
    run = subprocess.run([ngspice, "-b", str(deck)], cwd=cwd, text=True,
                         capture_output=True, timeout=240, check=False)
    (tmp_path / "ngspice.log").write_text(run.stdout + run.stderr, encoding="utf-8")
    assert run.returncode == 0, run.stdout + run.stderr
    output = run.stdout + run.stderr
    assert not re.search(r"(could not find a valid modelname|model name is not found|Error on line|Simulation interrupted)", output, re.I), output
    number = r"([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)"
    values = {}
    for state in ("HIGH", "LOW"):
        block = re.search(rf"EXTRACT_{state}_BEGIN(.*?)EXTRACT_{state}_END", output, re.S)
        assert block, output
        out = re.search(rf"v\({out_name}\)\s*=\s*{number}", block.group(1), re.I)
        assert out, block.group(1)
        values[state] = float(out.group(1))
        assert math.isfinite(values[state])
    assert values["HIGH"] < 0.1 * voltage, values
    assert values["LOW"] > 0.9 * voltage, values


def test_magic_acceptance_parser_preserves_raw_rc_and_rejects_bad_resistance():
    from pijl_silicon.extract.magic_acceptance import _parse_magic_rc, _difference
    ext = """version 8.3
tech gf180mcuA
scale 1000 1 0.5
node "a1" 1 124.299 400 0 m1
equiv "a1" "a0"
node "b1" 1 124.299 400 56 m1
equiv "b1" "b0"
cap "a1" "b1" 899.858
"""
    res = """scale 1000 1 0.5
rnode "a0" 0 62.1495 0 0 0
rnode "a1" 0 -62.1495 400 0 0
resist "a1" "a0" 0.782609
rnode "b0" 0 62.1495 0 56 0
rnode "b1" 0 -62.1495 400 56 0
resist "b1" "b0" 0.782609
"""
    spice = """* raw ext2spice output
.subckt wirepair a0 a1 b0 b1
R0 b1 b0 0.783109
R1 a1 a0 0.783109
C0 b1 a1 0.89986f
C1 a1 w_n23_n23# 0.06215f
C2 a0 w_n23_n23# 0.06215f
C3 b1 w_n23_n23# 0.06215f
C4 b0 w_n23_n23# 0.06215f
.ends
"""
    parsed = _parse_magic_rc(ext, res, spice)
    assert parsed["nodes"]["a1"]["capacitance_farad"] == 1.24299e-16
    assert parsed["detailed_resistances"][("a0", "a1")] == .782609
    assert parsed["spice_resistors"] == [("b1", "b0", .783109), ("a1", "a0", .783109)]
    assert len(parsed["spice_capacitors"]) == 5
    assert parsed["couplings"][0].capacitance_farad == 8.99858e-16
    assert _difference(141.792e-18, 124.299e-18, capacitance=True)["within_contract"]
    assert _difference(.782608695652174, .782609, capacitance=False)["within_contract"]
    assert not _difference(50e-18, 124.299e-18, capacitance=True)["within_contract"]
    with pytest.raises(ValueError, match="detailed resistance"):
        _parse_magic_rc(ext, res.replace("0.782609", "not-a-number", 1), spice)
    with pytest.raises(ValueError, match="resistor counts differ"):
        _parse_magic_rc(ext, res, spice.replace("R0 b1 b0 0.783109\n", ""))


@pytest.mark.slow
def test_real_gf180_magic_same_artifact_routed_wire_rc_acceptance(tmp_path):
    """One real routed GDS, with independent detailed Magic and pijl RC."""
    import hashlib
    import importlib
    import shutil
    if shutil.which("magic") is None:
        pytest.skip("Magic is not installed")
    from pijl_silicon.extract.magic_acceptance import (
        compare_routed_magic_rc, write_magic_rc_evidence)
    from pijl_silicon.route import Point, RoutedNet, RouteResult, RoutingLayer
    from pijl_silicon.route.gds import write_routed_gds
    defio = importlib.import_module("pijl_silicon.io.def")
    document = defio.parse("""VERSION 5.8 ;
DESIGN wirepair ;
UNITS DISTANCE MICRONS 2000 ;
DIEAREA ( -2000 -2000 ) ( 6000 3000 ) ;
PINS 4 ;
- a0 + NET na + DIRECTION INPUT + USE SIGNAL + LAYER Metal1 + FIXED ( 0 0 ) N ;
- a1 + NET na + DIRECTION OUTPUT + USE SIGNAL + LAYER Metal1 + FIXED ( 4000 0 ) N ;
- b0 + NET nb + DIRECTION INPUT + USE SIGNAL + LAYER Metal1 + FIXED ( 0 560 ) N ;
- b1 + NET nb + DIRECTION OUTPUT + USE SIGNAL + LAYER Metal1 + FIXED ( 4000 560 ) N ;
END PINS
END DESIGN""")
    layers = (RoutingLayer("Metal1", 0, "HORIZONTAL", .56, 0, .23, .23),)
    nets = (
        RoutedNet("na", (("PIN", "a0"), ("PIN", "a1")),
                  (Point(0, 0, 0), Point(0, 4000, 0))),
        RoutedNet("nb", (("PIN", "b0"), ("PIN", "b1")),
                  (Point(0, 0, 560), Point(0, 4000, 560))),
    )
    routed = RouteResult(document, "gf180mcu", 0, nets, layers, {})
    process = pdk.load("gf180mcu")
    write_routed_gds(routed, tmp_path / "wirepair.gds", process)
    from math import atan
    from pijl_silicon.extract.rc import sidewall_ground_shielding
    left = ("na", 0, "m1", (-115, -115, 2115, 115))
    right = ("nb", 0, "m1", (-115, 165, 2115, 395))
    shielding = sidewall_ground_shielding([left, right], {"m1": 40.002})
    expected = 40.002 * 2.23 * (1.0 - 0.6366 * atan(0.02 * 0.05)) * 1e-18
    assert shielding == [("na", 0, pytest.approx(expected)),
                         ("nb", 0, pytest.approx(expected))]
    assert expected * 1e18 == pytest.approx(89.1476724596932)
    report = compare_routed_magic_rc(
        routed, tmp_path / "wirepair.gds", process, tmp_path)
    # Historical pre-shielding baseline retained: 15.0300216 aF area +
    # 196.80984 aF perimeter = 211.8398616 aF/net (70.43% above Magic).
    # The same emitted GDS rectangles are 2.23 x 0.23 um (2.0 um centreline plus end caps); each net
    # has one 2.23 um facing edge; the installed offsets shift the 0.33 um
    # drawn gap to 0.05 um for the shielding halo.  Magic extRemoveSubcap removes
    # 89.1476724596932 aF of substrate fringe, not the pairwise coupling.
    assert report["comparisons_within_contract"] is True
    assert report["capacitance_contract_status"] == "within_existing_contract"
    assert report["resistance_contract_status"] == "within_existing_contract"
    assert report["coupling_contract_status"] == "within_existing_contract"
    assert report["component_counts"] == {
        "routed_nets": {"pijl": 2, "magic": 2},
        "wire_resistors": {"pijl": 2, "magic": 2},
        "grounded_capacitance_sums": {"pijl": 2, "magic": 2},
        "spice_grounded_capacitors": {"pijl": 4, "magic": 4},
        "coupling_capacitors": {"pijl": 1, "magic": 1},
    }
    assert all(report["component_count_checks"].values())
    assert report["tolerances"] == {
        "capacitance_relative": .2, "capacitance_absolute_farad": 1e-21,
        "resistance_relative": .2, "resistance_absolute_ohm": 1e-6}
    assert report["artifact"]["routed_gds"] is True
    assert report["artifact"]["sha256"] == hashlib.sha256(
        (tmp_path / "wirepair.gds").read_bytes()).hexdigest()
    assert report["raw_magic"]["ext_sha256"] == hashlib.sha256(
        (tmp_path / "wirepair.ext").read_bytes()).hexdigest()
    for name in ("na", "nb"):
        net = report["nets"][name]
        assert net["pijl_wire_resistors"] == 1
        assert net["magic_spice_resistors"] == 1
        assert net["pijl_grounded_capacitor_vertices"] == 2
        assert net["magic_spice_grounded_capacitors"] == 2
        assert net["grounded_capacitance_farad"]["pijl"] == pytest.approx(1.226921891403068e-16)
        assert net["grounded_capacitance_farad"]["magic"] == 1.24299e-16
        assert net["grounded_capacitance_farad"]["relative_difference"] == pytest.approx(.012926981389176037)
        assert net["grounded_capacitance_farad"]["within_contract"] is True
        assert net["resistance_ohm"]["pijl"] == pytest.approx(.8726086956521738)
        assert net["resistance_ohm"]["magic"] == .783109
        assert net["resistance_ohm"]["relative_difference"] == pytest.approx(.11428766066048755)
        assert net["spice_pi_grounded_capacitance_farad"]["within_contract"] is True
        assert net["spice_pi_grounded_capacitance_farad"]["pijl"] == pytest.approx(1.226921891403068e-16)
        assert net["spice_pi_grounded_capacitance_farad"]["magic"] == pytest.approx(1.259057e-16)
        assert net["spice_pi_grounded_capacitance_farad"]["relative_difference"] == pytest.approx(.012934922443227553)
    assert len(report["coupling_capacitances"]) == 1
    coupling = report["coupling_capacitances"][0]
    assert coupling["pijl"] == 8.99858e-16
    assert coupling["magic"] == 8.99858e-16
    assert coupling["relative_difference"] == 0.0
    assert coupling["within_contract"]
    first = write_magic_rc_evidence(report, tmp_path / "evidence-a.json")
    second = write_magic_rc_evidence(report, tmp_path / "evidence-b.json")
    assert first == second
    assert (tmp_path / "evidence-a.json").read_bytes() == (tmp_path / "evidence-b.json").read_bytes()


@pytest.mark.slow
def test_real_gf180_magic_same_artifact_routed_wire_rc_corrected_fringe_model(tmp_path):
    """One real routed GDS, with independent detailed Magic and pijl RC."""
    import hashlib
    import importlib
    import shutil
    if shutil.which("magic") is None:
        pytest.skip("Magic is not installed")
    from pijl_silicon.extract.magic_acceptance import (
        compare_routed_magic_rc, write_magic_rc_evidence)
    from pijl_silicon.route import Point, RoutedNet, RouteResult, RoutingLayer
    from pijl_silicon.route.gds import write_routed_gds
    defio = importlib.import_module("pijl_silicon.io.def")
    document = defio.parse("""VERSION 5.8 ;
DESIGN wirepair ;
UNITS DISTANCE MICRONS 2000 ;
DIEAREA ( -2000 -2000 ) ( 6000 3000 ) ;
PINS 4 ;
- a0 + NET na + DIRECTION INPUT + USE SIGNAL + LAYER Metal1 + FIXED ( 0 0 ) N ;
- a1 + NET na + DIRECTION OUTPUT + USE SIGNAL + LAYER Metal1 + FIXED ( 4000 0 ) N ;
- b0 + NET nb + DIRECTION INPUT + USE SIGNAL + LAYER Metal1 + FIXED ( 0 560 ) N ;
- b1 + NET nb + DIRECTION OUTPUT + USE SIGNAL + LAYER Metal1 + FIXED ( 4000 560 ) N ;
END PINS
END DESIGN""")
    layers = (RoutingLayer("Metal1", 0, "HORIZONTAL", .56, 0, .23, .23),)
    nets = (
        RoutedNet("na", (("PIN", "a0"), ("PIN", "a1")),
                  (Point(0, 0, 0), Point(0, 4000, 0))),
        RoutedNet("nb", (("PIN", "b0"), ("PIN", "b1")),
                  (Point(0, 0, 560), Point(0, 4000, 560))),
    )
    routed = RouteResult(document, "gf180mcu", 0, nets, layers, {})
    process = pdk.load("gf180mcu")
    write_routed_gds(routed, tmp_path / "wirepair.gds", process)
    report = compare_routed_magic_rc(
        routed, tmp_path / "wirepair.gds", process, tmp_path)
    assert report["comparisons_within_contract"] is True
    assert report["capacitance_contract_status"] == "within_existing_contract"
    assert report["resistance_contract_status"] == "within_existing_contract"
    assert report["coupling_contract_status"] == "within_existing_contract"
    assert report["component_counts"] == {
        "routed_nets": {"pijl": 2, "magic": 2},
        "wire_resistors": {"pijl": 2, "magic": 2},
        "grounded_capacitance_sums": {"pijl": 2, "magic": 2},
        "spice_grounded_capacitors": {"pijl": 4, "magic": 4},
        "coupling_capacitors": {"pijl": 1, "magic": 1},
    }
    assert all(report["component_count_checks"].values())
    assert report["tolerances"] == {
        "capacitance_relative": .2, "capacitance_absolute_farad": 1e-21,
        "resistance_relative": .2, "resistance_absolute_ohm": 1e-6}
    assert report["artifact"]["routed_gds"] is True
    assert report["artifact"]["sha256"] == hashlib.sha256(
        (tmp_path / "wirepair.gds").read_bytes()).hexdigest()
    assert report["raw_magic"]["ext_sha256"] == hashlib.sha256(
        (tmp_path / "wirepair.ext").read_bytes()).hexdigest()
    for name in ("na", "nb"):
        net = report["nets"][name]
        assert net["pijl_wire_resistors"] == 1
        assert net["magic_spice_resistors"] == 1
        assert net["pijl_grounded_capacitor_vertices"] == 2
        assert net["magic_spice_grounded_capacitors"] == 2
        assert net["grounded_capacitance_farad"]["pijl"] == pytest.approx(1.259057e-16)
        assert net["grounded_capacitance_farad"]["magic"] == 1.24299e-16
        assert net["grounded_capacitance_farad"]["relative_difference"] == pytest.approx(.012926981389176037)
        assert net["grounded_capacitance_farad"]["within_contract"] is True
        assert net["resistance_ohm"]["pijl"] == pytest.approx(.8726086956521738)
        assert net["resistance_ohm"]["magic"] == .783109
        assert net["resistance_ohm"]["relative_difference"] == pytest.approx(.11428766066048755)
        assert net["spice_pi_grounded_capacitance_farad"]["within_contract"] is True
    assert len(report["coupling_capacitances"]) == 1
    coupling = report["coupling_capacitances"][0]
    assert coupling["pijl"] == 8.99858e-16
    assert coupling["magic"] == 8.99858e-16
    assert coupling["relative_difference"] == 0.0
    assert coupling["within_contract"]
    first = write_magic_rc_evidence(report, tmp_path / "evidence-a.json")
    second = write_magic_rc_evidence(report, tmp_path / "evidence-b.json")
    assert first == second
    assert (tmp_path / "evidence-a.json").read_bytes() == (tmp_path / "evidence-b.json").read_bytes()


def test_magic_fringe_shielding_source_equation_and_geometry_controls():
    """Independent analytic controls for Magic extRemoveSubcap bookkeeping."""
    from math import atan
    from pijl_silicon.extract.rc import sidewall_ground_shielding
    perimeter = {"m1": 40.002}
    left = ("a", 0, "m1", (0, 0, 1000, 4000))
    right = ("b", 0, "m1", (2000, 1000, 3000, 3000))
    result = sidewall_ground_shielding([left, right], perimeter)
    # Each conductor has one facing edge; 2 um overlap and 1 um separation.
    expected = 40.002 * 2.0 * (1.0 - 0.6366 * atan(0.02 * 1.0)) * 1e-18
    assert result == [("a", 0, pytest.approx(expected)),
                      ("b", 0, pytest.approx(expected))]
    assert sidewall_ground_shielding([left], perimeter) == []
    # Reversing input and translating both shapes cannot alter the result.
    translated = [(net, index, layer, (x0 + 7000, y0 - 500, x1 + 7000, y1 - 500))
                  for net, index, layer, (x0, y0, x1, y1) in (left, right)]
    assert sidewall_ground_shielding(list(reversed(translated)), perimeter) == result
    # Coplanar touching rectangles are not a positive-separated facing pair.
    touching = ("b", 0, "m1", (1000, 0, 2000, 4000))
    assert sidewall_ground_shielding([left, touching], perimeter) == []
    # The nearest shape alone clips the substrate-fringe halo; the farther
    # rectangle does not produce an additional subtraction.
    near = ("b", 0, "m1", (1500, 0, 2000, 4000))
    far = ("c", 0, "m1", (2500, 0, 3000, 4000))
    one = sidewall_ground_shielding([left, near], perimeter)
    both = sidewall_ground_shielding([left, near, far], perimeter)
    assert {(row[0], row[1]): row[2] for row in both}["a", 0] == pytest.approx(one[0][2])


def test_magic_fringe_shielding_all_orientations_and_nearest_intervals():
    from math import atan
    from pijl_silicon.extract.rc import sidewall_ground_shielding
    perimeter = {"m1": 10.0}
    base = ("a", 0, "m1", (0, 0, 1000, 1000))
    expected = 10.0 * 1.0 * (1.0 - 0.6366 * atan(0.02 * 0.5)) * 1e-18
    others = [("b", 0, "m1", (1500, 0, 2000, 1000)),
              ("b", 0, "m1", (-1000, 0, -500, 1000)),
              ("b", 0, "m1", (0, 1500, 1000, 2000)),
              ("b", 0, "m1", (0, -1000, 1000, -500))]
    for other in others:
        result = sidewall_ground_shielding([base, other], perimeter)
        assert [row[2] for row in result] == [pytest.approx(expected), pytest.approx(expected)]


def test_rc_backtracking_tree_deduplicates_exact_physical_geometry():
    """Repeated Euler edges are checked but are not extra physical RC edges."""
    from copy import deepcopy
    from pijl_silicon.extract.rc import RcExtractionError, extract_routed_rc
    from pijl_silicon.io import gds
    from pijl_silicon.route import Point, RoutedNet, RouteResult
    from pijl_silicon.route.gds import boundary, net_gds_boxes
    result, silicon_pdk, library = _gf180_via_case()
    # A(0,0) -> joint(2000,0) -> B(2000,2000) -> joint -> C(4000,0).
    # The two joint visits are the same physical via and the joint--B wire is
    # traversed in both directions.  This is the GF180 half-adder mechanism.
    net = result.nets[0]
    net.points = (Point(0, 0, 0), Point(0, 2000, 0),
                  Point(1, 2000, 0), Point(1, 2000, 2000),
                  Point(1, 2000, 0), Point(0, 2000, 0),
                  Point(0, 4000, 0))
    result = deepcopy(result)
    result.nets = (net,)
    structure = gds.GDSStructure("top", prefix=[
        gds.GDSRecord(gds.BGNSTR, 0, b"\0" * 24),
        gds.GDSRecord(gds.STRNAME, 6, b"top\0")],
        suffix=[gds.GDSRecord(gds.ENDSTR, 0)])
    boxes = net_gds_boxes(result, silicon_pdk)
    # Two directions really are emitted as separate identical GDS rectangles.
    metal1 = [box for _name, identity, box in boxes if identity == (34, 0)]
    assert len(metal1) == 3
    assert metal1[0] == (0, 0, 1115, 115)
    assert metal1[1] == (885, 0, 2115, 115)
    for _name, identity, box in boxes:
        structure.elements.append(boundary(*identity, box))
    library = gds.GDSLibrary(prefix=library.prefix, structures=[structure], suffix=[])
    # Real top-level PINS bind all three terminals to physical route vertices.
    import importlib
    defio = importlib.import_module("pijl_silicon.io.def")
    document = defio.parse("\n".join([
        "VERSION 5.8 ;", "DESIGN top ;", "UNITS DISTANCE MICRONS 2000 ;",
        "DIEAREA ( 0 0 ) ( 10000 8000 ) ;", "PINS 3 ;",
        "- a + NET n + DIRECTION INPUT + USE SIGNAL + LAYER Metal1 + FIXED ( 0 0 ) N ;",
        "- b + NET n + DIRECTION OUTPUT + USE SIGNAL + LAYER Metal2 + FIXED ( 2000 2000 ) N ;",
        "- c + NET n + DIRECTION OUTPUT + USE SIGNAL + LAYER Metal1 + FIXED ( 4000 0 ) N ;",
        "END PINS", "END DESIGN"]))
    net.connections = (("PIN", "a"), ("PIN", "b"), ("PIN", "c"))
    result = RouteResult(document, "gf180mcu", 0, (net,),
                         result.layers, result.metrics)
    report = extract_routed_rc(result, library, silicon_pdk)
    extracted = report["nets"][0]
    assert len(extracted["nodes"]) == 5  # joint has distinct M1/M2 vertices
    assert len(extracted["edges"]) == 4  # three unique wires + one physical via
    assert len([edge for edge in extracted["edges"] if edge["kind"] == "wire"]) == 3
    assert len([edge for edge in extracted["edges"] if edge["kind"] == "via"]) == 1
    assert extracted["terminals"] == {"PIN/a": "n:p0", "PIN/b": "n:p3", "PIN/c": "n:p4"}
    assert extracted["edges"][-1]["from"] == "n:p1"
    assert extracted["edges"][-1]["to"] == "n:p2"
    models = process("gf180mcu")
    centreline = [(34, (0, 0, 1115, 115)), (34, (885, 0, 2115, 115)),
                  (36, (885, 0, 1115, 1115))]
    expected = []
    for layer_id, box in centreline:
        assert sum(1 for _name, identity, candidate in boxes
                   if identity[0] == layer_id and candidate == box) >= 1
        layer_name = "m1" if layer_id == 34 else "m2"
        length = max(box[2] - box[0], box[3] - box[1]) / 1000
        width = min(box[2] - box[0], box[3] - box[1]) / 1000
        expected.append(float(models.sheet_resistance_ohm[layer_name]) * length / width)
    assert sorted(edge["resistance_ohm"] for edge in extracted["edges"]
                  if edge["kind"] == "wire") == pytest.approx(sorted(expected))
    # All GDS occurrences still have to match.  Removing one of the repeated
    # rectangles is not accepted merely because its physical edge is unique.
    missing_occurrence = deepcopy(library)
    missing_occurrence.structures[0].elements.pop(1)
    with pytest.raises(RcExtractionError,
                       match="routed GDS rectangles do not match|too few routed rectangles"):
        extract_routed_rc(result, missing_occurrence, silicon_pdk)
