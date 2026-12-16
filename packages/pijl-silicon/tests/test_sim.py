from __future__ import annotations

import json
from pathlib import Path

import pytest

from pijl_silicon.pdk import load
from pijl_silicon.sim import (
    Logic, NetlistError, flatten, parse_spice, read_spice, simulate,
    simulate_events, transistor_parts,
)


@pytest.fixture(scope="module")
def gf180_cells():
    pdk = load("gf180mcu", root="/opt/pdks")
    netlist = read_spice(pdk.path("cell_spice"))
    return netlist


def test_gf180_real_inv_graph_and_truth(gf180_cells):
    cell = flatten(gf180_cells, "gf180mcu_fd_sc_mcu7t5v0__inv_1")
    assert cell.pin_order == ("I", "ZN", "VDD", "VNW", "VPW", "VSS")
    assert len(cell.devices) == 2
    assert [d.kind for d in cell.devices] == ["NMOS", "PMOS"]
    assert cell.devices[0].w_m == pytest.approx(8.2e-7)
    assert cell.devices[1].l_m == pytest.approx(5e-7)
    low = simulate(cell, {"I": 0, "VDD": 1, "VSS": 0})
    high = simulate(cell, {"I": 1, "VDD": 1, "VSS": 0})
    assert low.converged and high.converged
    assert low.value("ZN") == Logic.HIGH
    assert high.value("ZN") == Logic.LOW
    assert low.state["VNW"] == Logic.HIGH
    assert low.state["VPW"] == Logic.LOW


def test_gf180_real_nand2_all_input_vectors_and_determinism(gf180_cells):
    cell = flatten(gf180_cells, "gf180mcu_fd_sc_mcu7t5v0__nand2_1")
    events = [{"A1": a, "A2": b} for a in (0, 1) for b in (0, 1)]
    supplies = {"VDD": 1, "VSS": 0}
    result = simulate_events(cell, events, supplies=supplies, reset=True)
    assert result.ok
    assert [s["ZN"] for s in result.samples] == ["1", "1", "1", "0"]
    assert [s["index"] for s in result.samples] == [0, 1, 2, 3]
    again = simulate_events(cell, events, supplies=supplies, reset=True)
    assert json.dumps(result.as_dict(), sort_keys=True) == json.dumps(again.as_dict(), sort_keys=True)


def test_unknown_gate_and_unconverged_are_not_false(gf180_cells):
    inv = flatten(gf180_cells, "gf180mcu_fd_sc_mcu7t5v0__inv_1")
    unknown = simulate(inv, {"I": "X", "VDD": 1, "VSS": 0})
    assert unknown.value("ZN") == Logic.UNKNOWN
    # A feed-forward loop of opposite-gate controls has no stable switch
    # assignment.  Non-convergence is explicit, never silently clamped.
    netlist = parse_spice("""
    .subckt loop a b vdd vss
    x0 a b vdd vdd pfet_05v0 w=1u l=0.5u
    x1 b a vdd vdd pfet_05v0 w=1u l=0.5u
    .ends
    """)
    loop = flatten(netlist, "loop")
    result = simulate(loop, {"VDD": 1, "VSS": 0}, max_iterations=20)
    assert not result.converged
    assert result.diagnostics["code"] == "unconverged"
    assert result.diagnostics["code"] == "unconverged"


def test_missing_supply_and_unsupported_devices_are_errors():
    netlist = parse_spice("""
    .subckt bad y a vdd vss
    xr0 y vdd sky130_fd_pr__res_generic_po w=0.48 l=0.5
    .ends
    """)
    cell = flatten(netlist, "bad")
    assert cell.unsupported[0].kind == "unsupported"
    assert cell.unsupported[0].model.endswith("res_generic_po")
    with pytest.raises(NetlistError, match="unsupported devices"):
        simulate(cell, {"a": 0, "vdd": 1, "vss": 0})
    good = parse_spice("""
    .subckt inv y a vdd vss
    xn y a vss vss nfet_05v0 w=1u l=0.5u
    xp y a vdd vdd pfet_05v0 w=1u l=0.5u
    .ends
    """)
    with pytest.raises(NetlistError, match="no path to a logic supply"):
        simulate(flatten(good, "inv"), {"a": 0, "vdd": "X", "vss": 0})


def test_transistor_parts_are_stable_and_serializable():
    parts = transistor_parts()
    assert [p["family"] for p in parts] == ["NMOS", "PMOS"]
    assert all(p["terminals"] == ["d", "g", "s", "b"] for p in parts)
    assert json.loads(json.dumps(parts, sort_keys=True))[1]["on_logic"] == "gate == 0"
