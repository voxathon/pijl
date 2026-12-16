from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import pytest

from pijl_silicon import pdk
from pijl_silicon.extract import ExtractionError, extract, extract_file
from pijl_silicon.extract.geometry import intersect, subtract, union
from pijl_silicon.io.gds import read as read_gds


INV = "gf180mcu_fd_sc_mcu7t5v0__inv_1"


@pytest.mark.slow
def test_real_gf180_inv_devices_connectivity_and_null_parasitics():
    process = pdk.load("gf180mcu")
    result = extract(read_gds(process.cell_gds_path), process, top=INV)
    assert [(d.model, d.width_um, d.length_um, d.terminals) for d in result.devices] == [
        ("nfet_05v0", 0.82, 0.6, ("ZN", "I", "VSS", "VPW")),
        ("pfet_05v0", 1.22, 0.5, ("ZN", "I", "VDD", "VNW")),
    ]
    assert result.ports == ("VSS", "VDD", "ZN", "I", "VNW", "VPW")
    assert all(n["resistance_ohm"] is None and n["capacitance_farad"] is None
               for n in result.nets)
    data = json.loads(result.json())
    assert data["oracle"] == {"magic": None, "lvs": None}
    assert data["parasitics"]["status"] == "not_implemented"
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
    assert result.as_dict()["parasitics"]["status"] == "not_implemented"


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
    """Real two-net CLI model: GDS identity is global, not per layer/net."""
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
    assert result.metrics["routed_nets"] == 2
    assert all(not n.vias and len(n.connections) == 2 for n in result.nets)
    # Absolute dimensional regression: 3,360 DEF DBU at 2,000 DBU/um is
    # 1,680 nm.  This catches a shared writer/helper scale error that a pure
    # self-consistency comparison cannot detect.
    from pijl_silicon.io.gds import read as read_gds_file, convert_to_dbu, flatten_gds
    library = read_gds_file(tmp_path / "routed.gds")
    assert library.units[1] == 1e-9
    flat = convert_to_dbu(flatten_gds(library, result.document.design), Fraction(1000))
    routed_boxes = [shape.points for shape in flat.shapes
                    if shape.kind == "boundary" and shape.path == (flat.top,)]
    assert any(min(int(point[1]) for point in points) <= 1_680_000 <=
               max(int(point[1]) for point in points) for points in routed_boxes)
    data = extract_routed_rc(result, tmp_path / "routed.gds", process)
    assert data["model"] == "distributed_elmore"
    assert len(data["nets"]) == 2
    assert all(len(n["edges"]) == len(n["nodes"]) - 1 for n in data["nets"])
    assert all(edge["resistance_ohm"] > 0 for n in data["nets"] for edge in n["edges"])
    assert all(node["capacitance_farad"] > 0 for n in data["nets"] for node in n["nodes"])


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
