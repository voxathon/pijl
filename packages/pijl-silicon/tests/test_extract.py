from __future__ import annotations

import json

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
def test_unsupported_pdk_is_error_not_empty_success():
    with pytest.raises(ExtractionError, match="process model not implemented"):
        extract(pdk.load("sky130").cell_gds_path, pdk.load("sky130"), top="sky130_fd_sc_hd__inv_1")


@pytest.mark.slow
def test_real_gf180_terminals_follow_magic_drain_source_order():
    """Reproduce OQ-012: Magic reports ZN/I/VSS and ZN/I/VDD."""
    process = pdk.load("gf180mcu")
    result = extract(read_gds(process.cell_gds_path), process, top=INV)
    by_model = {d.model: d.terminals for d in result.devices}
    assert by_model["nfet_05v0"] == ("ZN", "I", "VSS", "VPW")
    assert by_model["pfet_05v0"] == ("ZN", "I", "VDD", "VNW")
