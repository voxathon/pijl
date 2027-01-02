"""Focused Stage-5 graph tests against installed typical Liberty tables.

These are table/graph checks only: no ngspice agreement or stage-green claim.

Bounded triage disposition on exact main
5c7da44c585d3a982812d4c289dc7d974af8e8d3 (sta/58ad; evidence only):

* Reproduction from ``packages/pijl-silicon`` used
  ``PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1
  UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/sta58ad-uv uv run --project ../..
  --frozen --group dev pytest -q tests/test_sta.py --tb=short``.
  The real probes used the same environment/PYTHONPATH=src with
  ``python oracle/extracted_sta_ngspice.py evidence <work> --json
  <work>/comparison.json`` and ``python
  evidence/sta/runs/sta036f/probe.py <work> sta58ad all ihp-sg13g2``.
* The stale-audit paths ``sta/ngspice.py`` and ``oracle/sta_reference.py`` do
  not exist in this tree or any ref.  The orchestrator confirmed that there is
  no missing reproducer.  No alias was invented.
* ``oracle/extracted_sta_ngspice.py`` against real GF180 completed with
  candidate_valid=oracle_valid=true, agree=false and exactly the two output
  slew REDs: fall candidate/reference 83.57973820733774/73.29578591341004 ps;
  rise 201.2616757047231/176.39208551942406 ps.  No KeyError occurred.
* ``evidence/sta/runs/sta036f/probe.py`` against real IHP completed with
  candidate_valid=oracle_valid=true, agree=false and exactly two output slew
  REDs: fall 20.319964031981551/12.434304720473259 ps; rise
  19.032400996612687/9.234199095998993 ps.  The probe's reference measures
  30--70%, while installed IHP Liberty declares 20--80% with derate one.
  The existing source-threshold control measures that waveform in the Liberty
  domain and passes at the unchanged 5 ps tolerance.  Thus the discrepancy is
  a non-STA-owned reference protocol issue, not evidence for fitting delay or
  slew to an RC result.
* The fresh routed GF180 inverter extraction has eight top-level coupling
  records, all with a VDD/VSS endpoint.  Its signal nets have no coupling
  records and the rail nets are excluded by source-declared POWER/GROUND
  alignment.  There is no complete/extracted identity for the four additional records
  needed to force the expected 12; doing so would suppress real source facts
  rather than fix STA.
* The two sky130 failures reach the extractor's physical VGND terminal source
  composite check.  ``evidence/route/SKY130_SOURCE_IDENTITY_BLOCKER.md`` owns
  that boundary; STA must not drop the signal load or relax geometry.
* Generic-source GF180 inverter/v2 has a physical pin map but no source-backed
  mapping from logical NOT pins a/out to physical I/ZN.  Treating NOT as a
  cartoon cannot justify a Liberty alias or timing pass.

No test, tolerance, engine, oracle, extraction, PDK or append-only evidence
was changed by this disposition.  No stage, parity, freeze or sign-off claim.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pytest

from pijl_silicon.pdk import load
from pijl_silicon.sta import (TimingError, align_routed_rc_to_design, analyze, dumps,
                             interpolate, read_timing_library)
from pijl_silicon.sta.graph import Netlist, _Engine, _parasitics

GF = "gf180mcu_fd_sc_mcu7t5v0__clkinv_1"
DFF = "gf180mcu_fd_sc_mcu7t5v0__dffnq_1"


def netlist(cells, nets, inputs=(), outputs=()):
    return {
        "format": "pijl-silicon-cell-netlist", "version": 1, "name": "sta_test",
        "pdk": "gf180mcu", "inputs": [{"name": n, "width": 1} for n in inputs],
        "outputs": [{"name": n, "width": 1} for n in outputs],
        "cells": [{"id": name, "kind": kind} for name, kind in cells],
        "nets": nets,
    }


def net(name, driver, loads):
    return {"name": name, "drivers": [driver] if driver else [], "loads": loads}


def endpoint(cell, pin):
    return {"cell": cell, "pin": pin, "lane": 0}


@pytest.fixture(scope="module")
def gf_library():
    pdk = load("gf180mcu")
    return read_timing_library(pdk.cell_lib_path)


def test_gf180_clkinv_lookup_matches_independent_decimal() -> None:
    """OQ-017 smallest-arc calculation, independently checked with Decimal.

    OpenSTA a259399c861a807c2592f7097eafdc45338e234f in explicit
    ``lumped_cap`` mode returns these same table values for 20 ps input slew
    and 0.003743 pF load.  The load is between 0.002416 and 0.007385 pF;
    this check deliberately uses only the installed axes and source entries.
    """
    from decimal import Decimal, getcontext

    from pijl_silicon.pdk import load
    from pijl_silicon.sta import read_timing_library

    getcontext().prec = 50
    library = read_timing_library(load("gf180mcu").cell_lib_path)
    arc = next(arc for arc in library.arcs[(GF, "ZN")]
               if arc.related_pin == "I")
    fraction = ((Decimal("0.003743") - Decimal("0.002416")) /
                (Decimal("0.007385") - Decimal("0.002416")))
    expected_ps = {
        "cell_rise": Decimal("252.24489836989333869993962567921110887502515596700"),
        "cell_fall": Decimal("180.22272086939021936003219963775407526665325015094"),
        "rise_transition": Decimal("368.63077077882873817669551217548802575971020326021"),
        "fall_transition": Decimal("241.85306902797343529885288790501106862547796337291"),
    }
    for kind, table in [*arc.delay.items(), *arc.transition.items()]:
        # Exact 0.02 ns input row; interpolate only between load columns 1,2.
        independent = (Decimal(str(table.values[0][1])) +
                       (Decimal(str(table.values[0][2])) -
                        Decimal(str(table.values[0][1]))) * fraction) * 1000
        assert independent == expected_ps[kind]
        lookup = library.table_seconds(table, 0.02e-9, 3.743e-15)
        assert lookup.extrapolated == ()
        assert lookup.value * 1e12 == pytest.approx(float(expected_ps[kind]), rel=2e-15)
        if kind in {"rise_transition", "fall_transition"}:
            # OpenSTA Liberty.hh:329-334: measured = table * slew derate.
            assert library.output_slew_s(lookup.value) * 1e12 == pytest.approx(
                float(expected_ps[kind] / 2), rel=2e-15)
        off_grid = library.table_seconds(table, 0.021e-9, 3.743e-15)
        assert off_grid.value != lookup.value
        assert off_grid.extrapolated == ()


def test_output_slew_report_names_source_declared_measurement(gf_library) -> None:
    """Do not mislabel a 20/80 unit-derated result as universal 30/70.

    The independent IHP NAND2 extracted-path source-domain probe preserves the
    historical 30/70 RED and also compares the same waveform at 20/80.  Only
    the latter is the installed library's output-slew domain; both path and
    cell delays are identical between those measurements.  The graph now
    exports this domain explicitly so clients cannot silently mix them.
    """
    ihp = read_timing_library(load("ihp-sg13g2").cell_lib_path)
    assert gf_library.output_slew_measurement() == {
        "domain": "liberty_declared", "lower_pct": 30.0, "upper_pct": 70.0,
        "slew_derate_from_library": 0.5,
        "equation": "output_slew_s = transition_table_s * slew_derate_from_library"}
    assert ihp.output_slew_measurement() == {
        "domain": "liberty_declared", "lower_pct": 20.0, "upper_pct": 80.0,
        "slew_derate_from_library": 1.0,
        "equation": "output_slew_s = transition_table_s * slew_derate_from_library"}

    report = analyze(netlist(
        [("u0", GF)],
        [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
         net("z", endpoint("u0", "ZN"), [{"pin": "z"}])],
        ["a"], ["z"]), "gf180mcu", input_slew_s=20e-12,
        output_loads_f={"z": 3.743e-15})
    measurement = report["timing_assumptions"]["output_slew_measurement"]
    assert measurement == gf_library.output_slew_measurement()
    assert measurement["lower_pct"] == 30.0
    assert measurement["upper_pct"] == 70.0
    # Existing numeric table/derate behavior is unchanged.
    arc = report["arc_delays"][0]
    table = next(item for item in gf_library.arcs[(GF, "ZN")]
                 if item.related_pin == "I").transition[
                     "rise_transition" if arc["output_transition"] == "rise"
                     else "fall_transition"]
    table_value = gf_library.table_seconds(table, 20e-12, 3.743e-15).value
    assert arc["output_slew_s"] == pytest.approx(table_value * 0.5)


def test_gf180_clkinv_graph_boundaries_are_explicit(gf_library) -> None:
    """OQ-017 diagnostic: expose every boundary of the one-cell calculation."""
    design = netlist(
        [("u0", GF)],
        [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
         net("z", endpoint("u0", "ZN"), [{"pin": "z"}])],
        ["a"], ["z"])
    report = analyze(design, "gf180mcu", input_slew_s=20e-12,
                     output_loads_f={"z": 3.743e-15})
    assert report["load_model"] == "fanout"
    assert set(report["net_loads_f"]) == {"a", "z"}
    assert all(value == pytest.approx(3.743e-15, abs=1e-30)
               for value in report["net_loads_f"].values())
    assert report["pins"]["u0.I"]["rise"]["slew_s"] == 20e-12
    assert report["pins"]["u0.I"]["fall"]["slew_s"] == 20e-12
    assert len(report["arc_delays"]) == 2
    expected_ps = {"rise": (252.24489836989334, 368.63077077882874),
                   "fall": (180.22272086939022, 241.85306902797344)}
    for output_transition, (delay_ps, table_slew_ps) in expected_ps.items():
        arc = next(item for item in report["arc_delays"]
                   if item["output_transition"] == output_transition)
        assert (arc["from"], arc["to"], arc["timing_type"]) == ("u0.I", "u0.ZN", "combinational")
        assert arc["extrapolated"] == []
        assert arc["delay_s"] * 1e12 == pytest.approx(delay_ps, rel=1e-12)
        assert arc["output_slew_s"] * 1e12 == pytest.approx(table_slew_ps * 0.5, rel=1e-12)
        pin = report["pins"]["u0.ZN"][output_transition]
        assert pin["arrival_s"] == arc["delay_s"]
        assert pin["slew_s"] == arc["output_slew_s"]
        path = next(item for item in report["longest_paths"]
                    if item["endpoint"] == "z" and item["transition"] == output_transition)
        assert path["table_slew_s"] * 1e12 == pytest.approx(table_slew_ps, rel=1e-12)
        assert path["slew_s"] == arc["output_slew_s"]


def test_bilinear_interpolation_and_extrapolation_are_explicit():
    lookup = interpolate((0.0, 1.0), ((0.0, 2.0), (10.0, 12.0)), 0.25,
                         (0.0, 2.0), 0.5)
    assert lookup.value == pytest.approx(3.0)
    assert lookup.extrapolated == ()
    outside = interpolate((0.0, 1.0), ((0.0,), (1.0,)), 2.0)
    assert outside.value == 2.0
    assert outside.extrapolated == ("index_1",)


@pytest.mark.slow
def test_gf180_inverter_chain_uses_real_slew_load_tables(gf_library):
    design = netlist(
        [("u0", GF), ("u1", GF)],
        [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
         net("n1", endpoint("u0", "ZN"), [endpoint("u1", "I")]),
         net("y", endpoint("u1", "ZN"), [{"pin": "y"}])],
        ["a"], ["y"],
    )
    cap = 0.003743
    # Exact hand interpolation of installed clkinv_1 at 0.02 ns and 3.743 fF.
    arc = next(a for a in gf_library.arcs[(GF, "ZN")] if a.related_pin == "I")
    table = arc.delay["cell_fall"]
    fraction = (0.02 - table.index_1[0]) / (table.index_1[1] - table.index_1[0])
    load_fraction = (cap - table.index_2[0]) / (table.index_2[1] - table.index_2[0])
    expected_fall = ((table.values[0][0] * (1 - load_fraction) + table.values[0][1] * load_fraction) * (1 - fraction) +
                     (table.values[1][0] * (1 - load_fraction) + table.values[1][1] * load_fraction) * fraction) * 1e-9
    trans = arc.transition["fall_transition"]
    expected_transition = ((trans.values[0][0] * (1 - load_fraction) + trans.values[0][1] * load_fraction) * (1 - fraction) +
                           (trans.values[1][0] * (1 - load_fraction) + trans.values[1][1] * load_fraction) * fraction) * 1e-9
    report = analyze(design, "gf180mcu", input_slew_s=0.02e-9,
                     output_loads_f={"y": cap * 1e-12})
    arcs = report["arc_delays"]
    assert len(arcs) == 4  # both rise/fall transitions for each inverter
    u0 = next(arc for arc in arcs if arc["cell"] == GF and arc["from"] == "u0.I" and arc["output_transition"] == "fall")
    assert u0["delay_s"] == pytest.approx(expected_fall, rel=1e-12)
    # Liberty transition tables use normalized slew; physical pin reports do not.
    derate = float(gf_library.thresholds["slew_derate_from_library"])
    assert u0["output_slew_s"] == pytest.approx(expected_transition * derate, rel=1e-12)
    assert gf_library.output_slew_s(expected_transition) == pytest.approx(expected_transition * derate)
    assert report["critical_path"]["arrival_s"] == pytest.approx(sum(arc["delay_s"] for arc in report["critical_path"]["arcs"]), rel=1e-12)
    assert report["max_clock_hz"] is None
    assert report["combinational_loops"] == []
    assert report["cartoon_paths"] == []
    assert all(d["code"] == "table_extrapolation" for d in report["diagnostics"])
    assert report["timing_corner"] == "tt_025C_1v80"


@pytest.mark.slow
def test_gf180_dff_launch_setup_and_minimum_clock(gf_library):
    design = netlist(
        [("ff", DFF), ("u0", GF)],
        [net("clk", {"pin": "clk"}, [endpoint("ff", "CLKN")]),
         net("q", endpoint("ff", "Q"), [endpoint("u0", "I"), {"pin": "q"}]),
         net("d", endpoint("u0", "ZN"), [endpoint("ff", "D")])],
        ["clk"], ["q"],
    )
    q_cap = 2 * 0.003743  # u0.I pin plus external q load
    launch_arc = next(a for a in gf_library.arcs[(DFF, "Q")] if a.sequential_launch and a.related_pin == "CLKN")
    inv_cap = gf_library.pin_capacitance(DFF, "D")
    inv_arc = next(a for a in gf_library.arcs[(GF, "ZN")] if a.related_pin == "I")
    setup_arc = next(a for a in gf_library.arcs[(DFF, "D")] if a.timing_type == "setup_falling")
    report = analyze(design, "gf180mcu", clock_slew_s=0.02e-9,
                     output_loads_f={"q": 0.003743e-12})
    assert len(report["paths"]) == 2  # worst rise and worst fall endpoint paths
    path = report["critical_path"]
    launch_transition = path["arcs"][0]["output_transition"]
    inv_transition = path["arcs"][-1]["output_transition"]
    launch = gf_library.table_seconds(launch_arc.delay[f"cell_{launch_transition}"], 0.02e-9, q_cap * 1e-12).value
    launch_slew = gf_library.table_seconds(launch_arc.transition[f"{launch_transition}_transition"], 0.02e-9, q_cap * 1e-12).value
    input_transition = path["arcs"][-1]["input_transition"]
    inv_delay = gf_library.table_seconds(inv_arc.delay[f"cell_{inv_transition}"], launch_slew, inv_cap).value
    inv_output_slew = gf_library.table_seconds(inv_arc.transition[f"{inv_transition}_transition"], launch_slew, inv_cap).value
    # Raw table slew propagates as the next table/constraint index.  Derating
    # here would change delay/setup, not merely the physical reported slew.
    setup = gf_library.table_seconds(setup_arc.constraint[f"{path["transition"]}_constraint"], inv_output_slew, 0.02e-9).value
    assert path["table_slew_s"] == pytest.approx(inv_output_slew, rel=1e-12)
    assert path["slew_s"] == pytest.approx(inv_output_slew * float(gf_library.thresholds["slew_derate_from_library"]), rel=1e-12)
    assert path["launch_delay_s"] == pytest.approx(launch, rel=1e-12)
    assert path["setup_s"] == pytest.approx(setup, rel=1e-12)
    assert path["required_period_s"] == pytest.approx(launch + inv_delay + setup, rel=1e-12)
    assert report["max_clock_hz"] == pytest.approx(1.0 / (launch + inv_delay + setup), rel=1e-12)
    assert report["combinational_loops"] == []


def test_cartoon_zero_delay_is_flagged_and_loop_not_broken():
    cartoon = netlist(
        [("u0", "NOT")],
        [net("a", {"pin": "a"}, [endpoint("u0", "a")]),
         net("y", endpoint("u0", "out"), [{"pin": "y"}])], ["a"], ["y"])
    report = analyze(cartoon, "gf180mcu")
    assert report["critical_path"]["arrival_s"] == 0.0
    assert report["critical_path"]["contains_cartoon"] is True
    assert report["critical_path"] in report["cartoon_paths"]
    assert any(d["code"] == "cartoon_no_real_delay" for d in report["diagnostics"])

    loop = netlist(
        [("u0", "NOT"), ("u1", "NOT")],
        [net("n0", endpoint("u1", "out"), [endpoint("u0", "a")]),
         net("n1", endpoint("u0", "out"), [endpoint("u1", "a")])])
    report = analyze(loop, "gf180mcu")
    assert report["combinational_loops"] == [{"cells": ["u0", "u1"], "real_delay": False}]
    assert report["critical_path"] is None
    assert any(d["code"] == "combinational_loop" for d in report["diagnostics"])


@pytest.mark.slow
def test_missing_capacitance_and_unknown_cell_are_not_silent(gf_library):
    design = netlist([("u0", GF)],
                     [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                      net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    with pytest.raises(TimingError, match="absent"):
        analyze(netlist([("u0", "not_a_real_cell")], design["nets"], ["a"], ["y"]), gf_library)
    with pytest.raises(TimingError, match="output_loads_f"):
        analyze(design, gf_library, output_loads_f={"other": 1e-15})


def test_unknown_input_slew_name_is_not_silent(gf_library):
    design = netlist([("u0", GF)],
                     [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                      net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    with pytest.raises(TimingError, match="input_slew_s references unknown inputs: typo_a"):
        analyze(design, gf_library, input_slew_s={"typo_a": 20e-12})
    # Named and wildcard constraints retain their existing valid behavior.
    for constraint in ({"a": 20e-12}, {"*": 20e-12}):
        report = analyze(design, gf_library, input_slew_s=constraint)
        assert report["pins"]["u0.I"]["rise"]["slew_s"] == 20e-12


@pytest.mark.slow
def test_analyze_file_and_deterministic_json(tmp_path):
    source = tmp_path / "real_clkinv.json"
    source.write_text(json.dumps(netlist(
        [("u0", GF)],
        [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
         net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])), encoding="utf-8")
    pdk = load("gf180mcu")
    first = analyze(source, pdk)
    second = analyze(source, pdk)
    assert first == second
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["net_loads_f"]["y"] == 0.0


@pytest.mark.slow
@pytest.mark.parametrize(
    ("pdk_name", "lib_suffix", "inv", "ff", "inv_out", "inv_in"),
    [
        ("sky130", "sky130_fd_sc_hd__tt_025C_1v80.lib", "sky130_fd_sc_hd__inv_1", "sky130_fd_sc_hd__dfxtp_1", "Y", "A"),
        ("ihp-sg13g2", "sg13g2_stdcell_typ_1p20V_25C.lib", "sg13g2_inv_1", "sg13g2_dfrbpq_1", "Y", "A"),
    ],
)
def test_real_sky130_and_ihp_liberty_sequential_paths(pdk_name, lib_suffix, inv, ff, inv_out, inv_in):
    library = read_timing_library(load(pdk_name).cell_lib_path)
    assert library.path.name == lib_suffix
    design = netlist(
        [("ff", ff), ("u", inv)],
        [net("clk", {"pin": "clk"}, [endpoint("ff", "CLK")]),
         net("q", endpoint("ff", "Q"), [endpoint("u", inv_in), {"pin": "q"}]),
         net("d", endpoint("u", inv_out), [endpoint("ff", "D")])],
        ["clk"], ["q"],
    )
    report = analyze(design, pdk_name, clock_slew_s=0.02e-9,
                     output_loads_f={"q": 1e-15})
    path = report["critical_path"]
    assert path["startpoint"] == "ff.CLK" and path["endpoint"] == "ff.D"
    assert [arc["cell"] for arc in path["arcs"]] == [ff, inv]
    assert len(report["paths"]) == 2
    # Independently recompute launch, inverter delay and setup from installed tables.
    # DFF Q rises and therefore presents the inverter's characterized rise
    # input capacitance (not its scalar pin capacitance) on this path.
    q_cap = library.pin_capacitance_for_transition(inv, inv_in, "rise") + 1e-15
    lt, it = path["arcs"][0]["output_transition"], path["arcs"][-1]["output_transition"]
    d_cap = library.pin_capacitance_for_transition(ff, "D", it)
    launch_arc = next(a for a in library.arcs[(ff, "Q")] if a.sequential_launch and a.related_pin == "CLK")
    inv_arc = next(a for a in library.arcs[(inv, inv_out)] if a.related_pin == inv_in)
    launch = library.table_seconds(launch_arc.delay[f"cell_{lt}"], 0.02e-9, q_cap).value
    launch_slew = library.table_seconds(launch_arc.transition[f"{lt}_transition"], 0.02e-9, q_cap).value
    inv_delay = library.table_seconds(inv_arc.delay[f"cell_{it}"], launch_slew, d_cap).value
    inv_slew = library.table_seconds(inv_arc.transition[f"{it}_transition"], launch_slew, d_cap).value
    setup_arc = next(a for a in library.arcs[(ff, "D")] if a.timing_type.startswith("setup"))
    setup = library.table_seconds(setup_arc.constraint[f"{path['transition']}_constraint"], inv_slew, 0.02e-9).value
    assert path["launch_delay_s"] == pytest.approx(launch, rel=1e-12)
    assert path["required_period_s"] == pytest.approx(launch + inv_delay + setup, rel=1e-12)
    assert report["max_clock_hz"] == pytest.approx(1.0 / (launch + inv_delay + setup), rel=1e-12)

    # Minimum analysis independently selects the earliest arc and arrival at
    # every merge, but still uses the propagated earliest table slew for its
    # hold lookup.  Slack is earliest arrival minus hold in the declared
    # same-edge, zero-skew/zero-uncertainty model.
    holds = report["hold_analysis"]["hold_checks"]
    assert len(holds) == 2 and all(item["status"] == "checked" for item in holds)
    hold_path = next(item for item in holds if item["transition"] == path["transition"])
    hold_arc = next(a for a in library.arcs[(ff, "D")]
                    if a.timing_type.startswith("hold_"))
    expected_hold = library.table_seconds(
        hold_arc.constraint[f"{path['transition']}_constraint"],
        hold_path["table_slew_s"], 0.02e-9).value
    assert hold_path["arrival_s"] <= path["arrival_s"]
    assert hold_path["hold_s"] == pytest.approx(expected_hold, rel=1e-12)
    assert hold_path["slack_s"] == pytest.approx(
        hold_path["arrival_s"] - expected_hold, rel=1e-12)
    assert report["setup_endpoint_coverage"]["status"] == "complete"


@pytest.mark.slow
def test_minimum_mode_selects_earliest_cell_and_net_arrivals(gf_library):
    """Real Liberty arcs merge by minimum for hold, independently of setup."""
    cell = "gf180mcu_fd_sc_mcu7t5v0__nand2_1"
    design = netlist(
        [("u", cell)],
        [net("a", {"pin": "a"}, [endpoint("u", "A1")]),
         net("b", {"pin": "b"}, [endpoint("u", "A2")]),
         net("z", endpoint("u", "ZN"), [{"pin": "z"}])],
        ["a", "b"], ["z"])
    graph = Netlist.from_dict(design, gf_library)
    for latest in (True, False):
        engine = _Engine(graph, gf_library, {}, {}, {"*": 0.02e-9},
                         {"z": 1e-15}, 0.02e-9, latest=latest)
        engine.calculate_loads()
        engine.initialize()
        engine.propagate_nets()
        engine.propagate_cell("u")
        for transition in ("rise", "fall"):
            expected = {}
            for pin in ("A1", "A2"):
                arc = next(a for a in gf_library.arcs[(cell, "ZN")]
                           if a.related_pin == pin)
                expected[pin] = gf_library.table_seconds(
                    arc.delay[f"cell_{transition}"], 0.02e-9, 1e-15).value
            selected = engine.states["u.ZN"].get(transition)
            choose = max if latest else min
            assert selected.predecessor["from"] == f"u.{choose(expected, key=expected.get)}"
            assert selected.arrival == pytest.approx(choose(expected.values()), rel=1e-12)

    # A cell with primary and registered data sources is the concrete hold
    # regression: earlier primary arrival must survive net-state merging.

@pytest.mark.slow
def test_hold_uses_earliest_arrival_and_extracted_data_wire_delay(gf_library):
    design = netlist(
        [("ff", DFF), ("u0", GF)],
        [net("clk", {"pin": "clk"}, [endpoint("ff", "CLKN")]),
         net("q", endpoint("ff", "Q"), [endpoint("u0", "I")]),
         net("d", endpoint("u0", "ZN"), [endpoint("ff", "D")])],
        ["clk"], [])
    kwargs = dict(clock_slew_s=0.02e-9)
    without_rc = analyze(design, gf_library, **kwargs)
    rc = {"d": {"resistance_ohm": 1000.0, "capacitance_farad": 2e-15}}
    with_rc = analyze(design, gf_library, parasitics=rc, **kwargs)
    before = without_rc["hold_analysis"]["hold_checks"]
    after = with_rc["hold_analysis"]["hold_checks"]
    assert len(before) == len(after) == 2
    for early, delayed in zip(before, after):
        endpoint_cap = gf_library.pin_capacitance_for_transition(
            DFF, "D", early["transition"])
        expected_wire = 1000.0 * (endpoint_cap + 1e-15)
        wire_arc = next(arc for arc in delayed["arcs"]
                        if arc["timing_type"] == "lumped_elmore_wire")
        assert wire_arc["delay_s"] == pytest.approx(expected_wire, rel=1e-12)
        # Adding C also changes the upstream inverter's characterized delay
        # and output slew; the actual wire component must nevertheless be the
        # independently computed sink-C plus half-wire-C Elmore delay.
        assert delayed["arrival_s"] > early["arrival_s"] + expected_wire
        assert delayed["hold_s"] == pytest.approx(
            gf_library.table_seconds(
                next(a for a in gf_library.arcs[(DFF, "D")]
                     if a.timing_type.startswith("hold_")).constraint[
                         f"{delayed['transition']}_constraint"],
                delayed["table_slew_s"], 0.02e-9).value, rel=1e-12)
        assert delayed["arrival_s"] <= next(
            path["arrival_s"] for path in with_rc["sequential_paths"]
            if path["transition"] == delayed["transition"])


@pytest.mark.slow
def test_uncovered_setup_endpoint_withholds_whole_design_max_clock(gf_library):
    design = netlist(
        [("ff", DFF), ("orphan", DFF), ("u0", GF)],
        [net("clk", {"pin": "clk"}, [endpoint("ff", "CLKN"),
                                      endpoint("orphan", "CLKN")]),
         net("q", endpoint("ff", "Q"), [endpoint("u0", "I")]),
         net("d", endpoint("u0", "ZN"), [endpoint("ff", "D")]),
         net("undriven", None, [endpoint("orphan", "D")])],
        ["clk"], [])
    report = analyze(design, gf_library, clock_slew_s=0.02e-9)
    assert report["setup_endpoint_coverage"] == {
        "status": "incomplete", "expected_endpoints": ["ff.D", "orphan.D"],
        "covered_endpoints": ["ff.D"], "missing_endpoints": ["orphan.D"],
        "missing_checks": [{"endpoint": "orphan.D", "transition": "fall"},
                           {"endpoint": "orphan.D", "transition": "rise"}]}
    assert report["critical_path"]["required_period_s"] > 0
    assert report["max_clock_hz"] is None
    assert any(item["code"] == "missing_setup_path" and
               item["endpoint"] == "orphan.D" for item in report["diagnostics"])
    unknown = next(item for item in report["hold_analysis"]["hold_checks"]
                   if item["endpoint"] == "orphan.D")
    assert unknown["status"] == "unknown" and unknown["slack_s"] is None


def test_one_sided_setup_data_transition_withholds_max_clock(gf_library, monkeypatch):
    """A rise-only path cannot cover the source's characterized fall setup."""
    setup_arcs = [arc for arc in gf_library.arcs[(DFF, "D")]
                  if arc.timing_type.startswith("setup_")]
    assert {key for arc in setup_arcs for key in arc.constraint} == {
        "rise_constraint", "fall_constraint"}
    design = netlist(
        [("src", GF), ("ff", DFF)],
        [net("a", {"pin": "a"}, [endpoint("src", "I")]),
         net("d", endpoint("src", "ZN"), [endpoint("ff", "D")]),
         net("clk", {"pin": "clk"}, [endpoint("ff", "CLKN")])],
        ["a", "clk"], [])
    original_initialize = _Engine.initialize

    def initialize_without_input_fall(self):
        original_initialize(self)
        # Model an edge-specific characterization/source without altering the
        # installed Liberty or inventing a zero-delay falling data path.
        self.states["a"].rise = None

    monkeypatch.setattr(_Engine, "initialize", initialize_without_input_fall)
    report = analyze(design, gf_library, input_slew_s=20e-12,
                     clock_slew_s=20e-12)
    assert [path["transition"] for path in report["sequential_paths"]] == ["rise"]
    assert report["setup_endpoint_coverage"]["status"] == "incomplete"
    assert report["setup_endpoint_coverage"]["missing_endpoints"] == ["ff.D"]
    assert report["setup_endpoint_coverage"]["missing_checks"] == [
        {"endpoint": "ff.D", "transition": "fall"}]
    assert report["max_clock_hz"] is None

    monkeypatch.undo()
    both = analyze(design, gf_library, input_slew_s=20e-12,
                   clock_slew_s=20e-12)
    assert {path["transition"] for path in both["sequential_paths"]} == {"rise", "fall"}
    assert both["setup_endpoint_coverage"]["status"] == "complete"
    assert both["setup_endpoint_coverage"]["missing_checks"] == []
    assert both["max_clock_hz"] is not None


@pytest.mark.slow
def test_extracted_null_rc_is_explicit_error_not_zero(gf_library):
    design = netlist([("u", GF)], [net("a", {"pin": "a"}, [endpoint("u", "I")]),
                                   net("y", endpoint("u", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    with pytest.raises(TimingError, match="explicitly missing"):
        analyze(design, gf_library, parasitics={"y": {"resistance_ohm": None, "capacitance_farad": 1e-15}})


@pytest.mark.slow
def test_real_latch_data_arcs_are_retained_and_max_clock_is_not_invented():
    library = read_timing_library(load("gf180mcu").cell_lib_path)
    cell = "gf180mcu_fd_sc_mcu7t5v0__latq_1"
    design = netlist([("l", cell)], [net("d", {"pin": "d"}, [endpoint("l", "D")]),
                                     net("q", endpoint("l", "Q"), [{"pin": "q"}])], ["d"], ["q"])
    report = analyze(design, library, input_slew_s=0.02e-9, output_loads_f={"q": 1e-15})
    path = report["critical_path"]
    assert path["startpoint"] == "l.D" and path["endpoint"] == "q"
    assert path["arcs"][0]["timing_type"] == "combinational"
    arc = next(a for a in library.arcs[(cell, "Q")] if a.related_pin == "D")
    table = arc.delay[f"cell_{path['transition']}"]
    expected = library.table_seconds(table, 0.02e-9, 1e-15).value
    assert path["arrival_s"] == pytest.approx(expected, rel=1e-12)
    assert len(report["paths"]) == 2
    assert all(p["latch"] and p["required_period_s"] is None for p in report["paths"])
    assert report["max_clock_hz"] is None
    assert all("time borrowing" in p["timing_assumption"] for p in report["paths"])


@pytest.mark.slow
def test_lumped_rc_preserves_cell_and_wire_arcs_and_fanout(gf_library):
    design = netlist(
        [("u0", GF), ("u1", GF), ("u2", GF)],
        [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
         net("n", endpoint("u0", "ZN"), [endpoint("u1", "I"), endpoint("u2", "I")]),
         net("y", endpoint("u1", "ZN"), [{"pin": "y"}])],
        ["a"], ["y"],
    )
    parasitics = {"n": {"resistance_ohm": 100.0, "capacitance_farad": 2e-15}}
    report = analyze(design, gf_library, input_slew_s=0.02e-9,
                     parasitics=parasitics, output_loads_f={"y": 1e-15})
    expected_fanout = 2e-15 + 2 * gf_library.pin_capacitance(GF, "I")
    assert report["net_loads_f"]["n"] == pytest.approx(expected_fanout)
    expected_wire = 100.0 * (gf_library.pin_capacitance(GF, "I") + 1e-15)
    path = report["critical_path"]
    assert path["startpoint"] == "u0.I"
    assert [arc["timing_type"] for arc in path["arcs"]] == ["combinational", "lumped_elmore_wire", "combinational"]
    assert path["arcs"][1]["delay_s"] == pytest.approx(expected_wire, rel=1e-12)
    assert path["arrival_s"] == pytest.approx(sum(arc["delay_s"] for arc in path["arcs"]), rel=1e-12)
    # With n attached to both inputs, both loads receive exactly one wire delay.
    assert report["pins"]["u1.I"][path["arcs"][1]["output_transition"]]["arrival_s"] == pytest.approx(
        report["pins"]["u2.I"][path["arcs"][1]["output_transition"]]["arrival_s"])


def test_public_dumps_export_and_canonical_determinism():
    assert dumps({"b": 1, "a": 2}) == '{\n  "a": 2,\n  "b": 1\n}\n'
    with pytest.raises(ValueError):
        dumps({"bad": float("nan")})


@pytest.mark.slow
@pytest.mark.parametrize("design_name", ["inverter", "half_adder"])
def test_real_generic_designs_are_explicit_cartoons_and_deterministic(design_name):
    path = Path(__file__).parents[1] / "designs" / design_name / "v1" / "generic.json"
    report = analyze(path, "gf180mcu")
    assert report["critical_path"]["contains_cartoon"] is True
    assert report["critical_path"]["arrival_s"] == 0.0
    assert report["max_clock_hz"] is None
    assert report["cartoon_cells"]
    assert report["cartoon_paths"]
    assert [d["code"] for d in report["diagnostics"]] == ["cartoon_no_real_delay"] * len(report["cartoon_cells"])
    assert len({json.dumps(d, sort_keys=True) for d in report["diagnostics"]}) == len(report["diagnostics"])
    assert dumps(report) == dumps(analyze(path, "gf180mcu"))


@pytest.mark.slow
def test_distributed_rc_tree_is_topology_sensitive_and_deterministic(gf_library):
    design = netlist(
        [("u0", GF), ("u1", GF), ("u2", GF)],
        [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
         net("n", endpoint("u0", "ZN"), [endpoint("u1", "I"), endpoint("u2", "I")]),
         net("y", endpoint("u1", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    pin_cap = gf_library.pin_capacitance(GF, "I")
    rc = {"format": "pijl-silicon-extracted-rc", "version": 1,
          "model": "distributed_elmore", "nets": [{
              "name": "n", "root": "driver",
              "nodes": [{"id": "driver", "capacitance_farad": 0.0},
                        {"id": "stem", "capacitance_farad": 2e-15},
                        {"id": "left", "capacitance_farad": 3e-15},
                        {"id": "right", "capacitance_farad": 4e-15}],
              "edges": [{"from": "driver", "to": "stem", "resistance_ohm": 100.0},
                        {"from": "stem", "to": "left", "resistance_ohm": 20.0},
                        {"from": "stem", "to": "right", "resistance_ohm": 30.0}],
              "terminals": {"u0.ZN": "driver", "u1.I": "left", "u2.I": "right"}}]}
    report = analyze(design, gf_library, input_slew_s=2e-11,
                     output_loads_f={"y": 1e-15}, parasitics=rc)
    assert report == analyze(design, gf_library, input_slew_s=2e-11,
                             output_loads_f={"y": 1e-15}, parasitics=rc)
    assert report["load_model"] == "extracted_distributed_elmore_rc"
    assert report["net_loads_f"]["n"] == pytest.approx(9e-15 + 2 * pin_cap)
    left = 100.0 * (9e-15 + 2 * pin_cap) + 20.0 * (3e-15 + pin_cap)
    right = 100.0 * (9e-15 + 2 * pin_cap) + 30.0 * (4e-15 + pin_cap)
    assert report["pins"]["u1.I"]["rise"]["arrival_s"] == pytest.approx(
        report["pins"]["u0.ZN"]["rise"]["arrival_s"] + left, rel=1e-12, abs=1e-24)
    assert report["pins"]["u2.I"]["rise"]["arrival_s"] == pytest.approx(
        report["pins"]["u0.ZN"]["rise"]["arrival_s"] + right, rel=1e-12, abs=1e-24)
    wire = next(a for a in report["arc_delays"]
                if a["to"] == "u2.I" and a["timing_type"] == "distributed_elmore_wire")
    assert wire["delay_s"] == pytest.approx(right, rel=1e-12, abs=1e-24)


@pytest.mark.slow
def test_distributed_rc_uses_external_load_at_mapped_node(gf_library):
    design = netlist([("u0", GF)],
                     [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                      net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    rc = {"format": "pijl-silicon-extracted-rc", "version": 1,
          "model": "distributed_elmore", "nets": [{
        "name": "y", "root": "r", "nodes": [{"id": "r", "capacitance_farad": 1e-15},
                                                {"id": "p", "capacitance_farad": 0.0}],
        "edges": [{"from": "r", "to": "p", "resistance_ohm": 50.0}],
        "terminals": {"u0.ZN": "r", "y": "p"}}]}
    report = analyze(design, gf_library, parasitics=rc, output_loads_f={"y": 2e-15})
    assert report["net_loads_f"]["y"] == pytest.approx(3e-15)
    wire_delay = next(a["delay_s"] for a in report["arc_delays"]
                      if a["to"] == "y" and a["timing_type"] == "distributed_elmore_wire")
    # Root capacitance is downstream of no resistor and therefore adds no
    # Elmore delay.  The 50 ohm segment sees only p's extracted C and the
    # explicitly mapped external 2 fF load.
    assert wire_delay == pytest.approx(50.0 * 2e-15, rel=1e-12, abs=1e-24)
    assert report["critical_path"]["arcs"][-1]["delay_s"] == pytest.approx(
        100e-15, rel=1e-12, abs=1e-24)


@pytest.mark.slow
def test_distributed_input_wire_is_not_double_counted_in_cell_arc(gf_library):
    """Input Elmore arrival is counted once and its slew feeds Liberty once."""
    design = netlist([("u0", GF)],
                     [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                      net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    rc = {"format": "pijl-silicon-extracted-rc", "version": 1,
          "model": "distributed_elmore", "nets": [{
        "name": "a", "root": "r", "nodes": [{"id": "r", "capacitance_farad": 0.0},
                                                {"id": "p", "capacitance_farad": 1e-15}],
        "edges": [{"from": "r", "to": "p", "resistance_ohm": 50.0}],
        "terminals": {"a": "r", "u0.I": "p"}}]}
    report = analyze(design, gf_library, parasitics=rc, input_slew_s=20e-12,
                     output_loads_f={"y": 2e-15})
    baseline = analyze(design, gf_library, input_slew_s=20e-12,
                       output_loads_f={"y": 2e-15})
    path = report["critical_path"]
    baseline_path = baseline["critical_path"]
    expected_wire = next(arc["delay_s"] for arc in report["arc_delays"]
                         if arc["to"] == "u0.I" and arc["output_transition"] == path["transition"])
    assert path["arcs"][0]["timing_type"] == "distributed_elmore_wire"
    assert path["arcs"][0]["delay_s"] == pytest.approx(expected_wire, rel=1e-12)
    assert expected_wire > 50.0 * 1e-15  # u0.I's characterized load is also downstream.
    input_transition = path["arcs"][0]["output_transition"]
    lower = gf_library.thresholds[f"slew_lower_threshold_pct_{input_transition}"]
    upper = gf_library.thresholds[f"slew_upper_threshold_pct_{input_transition}"]
    degraded_slew = 20e-12 + expected_wire * math.log(
        (100.0 - lower) / (100.0 - upper))
    liberty_arc = next(arc for arc in gf_library.arcs[(GF, "ZN")]
                       if arc.related_pin == "I" and not arc.conditional
                       and f"cell_{path['transition']}" in arc.delay)
    expected_cell = gf_library.table_seconds(
        liberty_arc.delay[f"cell_{path['transition']}"], degraded_slew, 2e-15).value
    assert path["arcs"][1]["delay_s"] == pytest.approx(expected_cell, rel=1e-12)
    assert path["arrival_s"] == pytest.approx(
        expected_wire + expected_cell, rel=1e-12, abs=1e-24)
    assert path["arrival_s"] == pytest.approx(
        sum(arc["delay_s"] for arc in path["arcs"]), rel=1e-12, abs=1e-24)
    cell_arc = next(arc for arc in report["arc_delays"]
                    if arc["timing_type"] == "combinational"
                    and arc["output_transition"] == path["transition"])
    assert cell_arc["delay_s"] == pytest.approx(expected_cell, rel=1e-12)
    assert abs(expected_cell - baseline_path["arcs"][0]["delay_s"]) > 1e-14


@pytest.mark.slow
@pytest.mark.parametrize("mutation,message", [
    (lambda rc: rc["nets"][0]["edges"].append({"from": "r", "to": "p", "resistance_ohm": 1}), "cycle"),
    (lambda rc: rc["nets"][0].update(root="p"), "cycle"),
    (lambda rc: rc["nets"][0]["terminals"].pop("u0.ZN"), "mapping mismatch"),
    (lambda rc: rc["nets"][0]["terminals"].update({"u9.I": "p"}), "mapping mismatch"),
    (lambda rc: rc["nets"][0]["nodes"].append({"id": "floating", "capacitance_farad": 1e-15}), "not a tree"),
    (lambda rc: rc["nets"][0]["edges"][0].update(resistance_ohm=None), "missing/null resistance"),
    (lambda rc: rc["nets"][0]["nodes"][1].update(capacitance_farad=float("nan")), "finite and nonnegative"),
    (lambda rc: rc.update(nets=[rc["nets"][0], rc["nets"][0]]), "repeat net"),
])
def test_distributed_rc_rejects_invalid_topology_and_values(gf_library, mutation, message):
    design = netlist([("u0", GF)],
                     [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                      net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    rc = {"format": "pijl-silicon-extracted-rc", "version": 1,
          "model": "distributed_elmore", "nets": [{
        "name": "y", "root": "r", "nodes": [{"id": "r", "capacitance_farad": 1e-15},
                                                {"id": "p", "capacitance_farad": 0.0}],
        "edges": [{"from": "r", "to": "p", "resistance_ohm": 50.0}],
        "terminals": {"u0.ZN": "r", "y": "p"}}]}
    mutation(rc)
    with pytest.raises(TimingError, match=message):
        analyze(design, gf_library, parasitics=rc, output_loads_f={"y": 2e-15})


@pytest.mark.slow
def test_extraction_envelope_requires_complete_parasitics(gf_library):
    design = netlist([("u0", GF)],
                     [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                      net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    envelope = {"schema": 1, "parasitics": {"status": "not_implemented", "nets": []}}
    with pytest.raises(TimingError, match="not 'complete'"):
        analyze(design, gf_library, parasitics=envelope)
    envelope["parasitics"] = {"status": "complete", "nets": [
        {"name": "y", "resistance_ohm": 0.0, "capacitance_farad": 1e-15}]}
    assert analyze(design, gf_library, parasitics=envelope)["net_loads_f"]["y"] == 1e-15


@pytest.mark.slow
def test_real_gf180_mapped_design_cli_json_round_trip(tmp_path):
    source = tmp_path / "real_clkinv.json"
    source.write_text(dumps(netlist([("u0", GF)],
        [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
         net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])), encoding="utf-8")
    output = tmp_path / "sta.json"
    from pijl_silicon.cli import main
    code = main(["sta", str(source), "--pdk", "gf180mcu", "--input-slew-s", "0.02e-9",
                 "--output-load-f", "0.003743e-12", "--output", str(output)])
    assert code == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["format"] == "pijl-silicon-sta" and report["version"] == 1
    assert report["design"] == "sta_test"
    assert report["load_model"] == "fanout"
    assert report["net_loads_f"]["y"] == pytest.approx(3.743e-15)
    assert report["thresholds"]["delay_threshold_pct"] == 50.0
    assert report["thresholds"]["slew_lower_threshold_pct_rise"] == 30.0
    assert report["thresholds"]["slew_upper_threshold_pct_fall"] == 70.0
    assert report["thresholds"]["source"] == "liberty_library_header"
    assert report["critical_path"]["arcs"][0]["cell"] == GF
    assert not any(d["code"] == "table_extrapolation" for d in report["diagnostics"])
    assert dumps(report) == output.read_text(encoding="utf-8")


@pytest.mark.slow
def test_real_gf180_clkinv_exact_table_lookup_is_in_bounds(gf_library):
    cell = "gf180mcu_fd_sc_mcu7t5v0__clkinv_1"
    design = netlist([("u0", cell)],
                     [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                      net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    report = analyze(design, gf_library, input_slew_s=0.02e-9,
                     output_loads_f={"y": 0.003743e-12})
    arc = report["critical_path"]["arcs"][0]
    assert arc["extrapolated"] == []
    assert not any(d["code"] == "table_extrapolation" for d in report["diagnostics"])
    source_arc = next(a for a in gf_library.arcs[(cell, "ZN")] if a.related_pin == "I")
    for transition in ("rise", "fall"):
        delay = gf_library.table_seconds(source_arc.delay[f"cell_{transition}"], 0.02e-9, 3.743e-15)
        slew = gf_library.table_seconds(source_arc.transition[f"{transition}_transition"], 0.02e-9, 3.743e-15)
        assert delay.extrapolated == () and slew.extrapolated == ()
        assert delay.value > 0 and slew.value > 0
    assert report["liberty_interpolation"] == "bilinear_in_table_order_with_explicit_extrapolation"


def test_mixed_lumped_and_distributed_records_are_explicitly_supported():
    rc = {"nets": [
        {"name": "a", "resistance_ohm": 5.0, "capacitance_farad": 1e-15},
        {"name": "b", "root": "r", "nodes": [{"id": "r", "capacitance_farad": 2e-15}],
         "edges": [], "terminals": {"u0.ZN": "r"}}]}
    lumped, distributed = _parasitics(rc)
    assert lumped == {"a": (5.0, 1e-15)}
    assert set(distributed) == {"b"}
    assert distributed["b"].total_capacitance_f == 2e-15


@pytest.mark.slow
def test_setup_arc_export_and_extrapolation_are_explicit(gf_library):
    design = netlist(
        [("ff", DFF), ("u0", GF)],
        [net("clk", {"pin": "clk"}, [endpoint("ff", "CLKN")]),
         net("a", {"pin": "a"}, []),
         net("q", endpoint("ff", "Q"), [endpoint("u0", "I")]),
         net("d", endpoint("u0", "ZN"), [endpoint("ff", "D")])], ["clk", "a"], ["q"])
    report = analyze(design, gf_library, input_slew_s=2e-11,
                     output_loads_f={"q": 3.743e-15}, clock_slew_s=2e-11)
    setup_arcs = [arc for arc in report["arc_delays"] if arc.get("constraint")]
    assert len(setup_arcs) == 2
    assert {arc["timing_type"] for arc in setup_arcs} == {"setup_falling"}
    assert all(arc["delay_s"] > 0 for arc in setup_arcs)
    assert all("extrapolated" in arc for arc in setup_arcs)
    for path in report["sequential_paths"]:
        matching = [arc for arc in setup_arcs if arc["to"] == path["endpoint"]
                    and arc["input_transition"] == path["transition"]]
        assert len(matching) == 1
        assert matching[0]["delay_s"] == path["setup_s"]


def test_vector_primary_input_lanes_and_output_coverage(gf_library):
    design = netlist(
        [("u0", GF), ("u1", GF)],
        [net("a0_net", {"pin": "a[0]"}, [endpoint("u0", "I")]),
         net("a1_net", {"pin": "a[1]"}, [endpoint("u1", "I")]),
         net("y0_net", endpoint("u0", "ZN"), [{"pin": "y[0]"}]),
         net("y1_net", endpoint("u1", "ZN"), [{"pin": "y[1]"}])],
        ["a"], ["y"])
    design["inputs"] = [{"name": "a", "width": 2}]
    design["outputs"] = [{"name": "y", "width": 2}]
    report = analyze(design, gf_library, input_slew_s={"a": 2e-11})
    assert report["critical_path"]["arrival_s"] > 0
    assert report["critical_path"]["endpoint"] in {"y[0]", "y[1]"}
    assert report["critical_path"]["startpoint"] in {"u0.I", "u1.I"}
    assert report["path_coverage"]["outputs_reachable"] == ["y"]
    assert report["path_coverage"]["output_nodes_reachable"] == 2


def test_partial_vector_output_coverage_is_not_complete(gf_library):
    design = netlist(
        [("u0", GF)],
        [net("a0_net", {"pin": "a[0]"}, [endpoint("u0", "I")]),
         net("y0_net", endpoint("u0", "ZN"), [{"pin": "y[0]"}]),
         net("y1_net", None, [{"pin": "y[1]"}])],
        ["a"], ["y"])
    design["inputs"] = [{"name": "a", "width": 2}]
    design["outputs"] = [{"name": "y", "width": 2}]
    report = analyze(design, gf_library, input_slew_s={"a": 2e-11})
    assert report["path_coverage"]["status"] == "incomplete"
    assert report["path_coverage"]["outputs_reachable"] == []
    assert report["path_coverage"]["outputs_partially_reachable"] == ["y"]
    assert report["path_coverage"]["output_nodes_reachable"] == 1
    assert report["path_coverage"]["output_nodes_total"] == 2


@pytest.mark.slow
def test_real_alu_v4_all_vector_outputs_are_timed():
    report = analyze(Path(__file__).parent.parent / "designs/alu/v4/gf180mcu.json", "gf180mcu")
    assert report["path_coverage"]["status"] == "complete"
    assert report["path_coverage"]["outputs_reachable"] == ["cout", "result"]
    assert report["path_coverage"]["output_nodes_reachable"] == 9
    assert report["critical_path"]["arrival_s"] == pytest.approx(3.208948345932093e-08)
    assert len(report["critical_path"]["arcs"]) == 22
    assert sum(item["code"] == "table_extrapolation"
               for item in report["diagnostics"]) == 11


@pytest.mark.slow
def test_real_register_file_v2_sequential_and_vector_output_paths():
    report = analyze(Path(__file__).parent.parent / "designs/register_file/v2/gf180mcu.json", "gf180mcu")
    assert report["path_coverage"]["status"] == "complete"
    assert report["path_coverage"]["outputs_reachable"] == ["rd0", "rd1"]
    assert report["path_coverage"]["output_nodes_reachable"] == 16
    assert len(report["sequential_paths"]) == 512
    assert report["critical_path"]["endpoint"].endswith(".SE")
    assert report["critical_path"]["required_period_s"] > 0
    # Scan SI endpoints have no launch path in this append-only design.  The
    # 512 covered setup paths remain useful, but cannot prove a whole-design
    # max clock while any other setup endpoint is uncovered.
    assert report["setup_endpoint_coverage"]["status"] == "incomplete"
    assert len(report["setup_endpoint_coverage"]["missing_endpoints"]) == 128
    assert all(endpoint.endswith(".SI")
               for endpoint in report["setup_endpoint_coverage"]["missing_endpoints"])
    assert report["max_clock_hz"] is None


@pytest.mark.slow
def test_real_route_rc_producer_feeds_real_inverter_sta(tmp_path):
    """Actual place→route→GDS→extract producer, not synthetic RC values."""
    import importlib
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    from pijl_silicon.route import route_file
    from pijl_silicon.extract.rc import extract_routed_rc
    from pijl_silicon import pdk

    process = pdk.load("gf180mcu")
    source = Path(__file__).parents[1] / "designs/inverter/v1/generic.json"
    placement = place(process, json.loads(source.read_text()))
    placed = importlib.import_module("pijl_silicon.io.def").parse(text(placement))
    result = route_file(placed, process, def_output=tmp_path / "routed.def",
                        json_output=tmp_path / "routed.json",
                        gds_output=tmp_path / "routed.gds")
    extracted = extract_routed_rc(result, tmp_path / "routed.gds", process)
    report = analyze(source, process,
                     parasitics=align_routed_rc_to_design(
                         extracted, source,
                         {cell.cell.name: dict(cell.cell.pin_map) for cell in placement.cells},
                         {cell.cell.name: cell.cell.macro for cell in placement.cells},
                         pdk=process),
                     input_slew_s=2e-11, output_loads_f={"y": 3.743e-15})
    assert report["load_model"] == "extracted_distributed_elmore_rc"
    assert report["path_coverage"]["status"] == "complete"
    assert report["critical_path"]["arrival_s"] > 0
    wire_arcs = [arc for arc in report["arc_delays"]
                 if arc["timing_type"] == "distributed_elmore_wire"]
    assert wire_arcs and all(arc["delay_s"] > 0 for arc in wire_arcs)
    assert len(wire_arcs) == 2


@pytest.mark.slow
def test_gf180_two_inverter_chain_matches_independent_opensta(gf_library) -> None:
    """Real GF180 chain agreement, independent of the ngspice comparison.

    Reference: OpenSTA 3.2.0, source a259399c861a807c2592f7097eafdc45338e234f,
    with ``set_delay_calc lumped_cap``, 20 ps input transitions and a 3.743 fF
    output load.  The intermediate load is the installed I-pin capacitance.
    Values below are OpenSTA's printed ns results; comparison tolerance is
    2e-5 ns (20 as), covering Liberty's decimal-to-binary table parsing only.
    """
    design = netlist(
        [("u0", GF), ("u1", GF)],
        [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
         net("n1", endpoint("u0", "ZN"), [endpoint("u1", "I")]),
         net("y", endpoint("u1", "ZN"), [{"pin": "y"}])],
        ["a"], ["y"])
    report = analyze(design, gf_library, input_slew_s=20e-12,
                     output_loads_f={"y": 3.743e-15})

    # (cell, output transition): (cell delay, Liberty table slew), in ns.
    expected_arcs = {
        ("u0", "fall"): (0.180222734809, 0.241853073239),
        ("u0", "rise"): (0.252244889736, 0.368630766869),
        ("u1", "fall"): (0.297477424145, 0.267180383205),
        ("u1", "rise"): (0.343641012907, 0.370594024658),
    }
    assert len(report["arc_delays"]) == len(expected_arcs)
    for arc in report["arc_delays"]:
        cell = arc["from"].split(".", 1)[0]
        delay_ns, table_slew_ns = expected_arcs[(cell, arc["output_transition"])]
        assert arc["delay_s"] * 1e9 == pytest.approx(delay_ns, abs=2e-5)
        assert arc["output_slew_s"] * 1e9 == pytest.approx(table_slew_ns * 0.5, abs=2e-5)
        assert arc["extrapolated"] == []

    # OpenSTA get_pin arrival_max_{rise,fall}, including both chain stages.
    for pin, transition, expected_ns in [
        ("u0.ZN", "rise", 0.252244889736),
        ("u0.ZN", "fall", 0.180222734809),
        ("u1.ZN", "rise", 0.523863901),
        ("u1.ZN", "fall", 0.549722313881),
    ]:
        assert report["pins"][pin][transition]["arrival_s"] * 1e9 == pytest.approx(
            expected_ns, abs=2e-5)
    assert report["critical_path"]["arrival_s"] * 1e9 == pytest.approx(
        0.549722313881, abs=2e-5)
    assert report["critical_path"]["contains_cartoon"] is False
    assert report["diagnostics"] == []


@pytest.mark.slow
def test_gf180_register_loop_matches_independent_opensta(gf_library) -> None:
    """Sequential launch, combinational feedback and setup against OpenSTA.

    OpenSTA 3.2.0 (a259399c861a807c2592f7097eafdc45338e234f) uses the
    installed GF180 typical Liberty in lumped_cap mode.  A 10 ns clock has
    explicit 20 ps clock transitions (not zero-delay input transitions), and
    q has a 3.743 fF external load.  OpenSTA reports the worst reg-to-reg path
    at 3.060377359390 ns, a 1.291083335876 ns setup margin, and thus a
    4.351460695266 ns zero-slack period.
    """
    ff = "gf180mcu_fd_sc_mcu7t5v0__dffq_1"
    design = netlist(
        [("ff", ff), ("u", GF)],
        [net("clk", {"pin": "clk"}, [endpoint("ff", "CLK")]),
         net("q", endpoint("ff", "Q"), [endpoint("u", "I"), {"pin": "q"}]),
         net("d", endpoint("u", "ZN"), [endpoint("ff", "D")])],
        ["clk"], ["q"])
    report = analyze(design, gf_library, clock_slew_s=20e-12,
                     output_loads_f={"q": 3.743e-15})
    path = report["critical_path"]
    assert (path["startpoint"], path["endpoint"], path["transition"]) == (
        "ff.CLK", "ff.D", "fall")
    assert path["arrival_s"] * 1e9 == pytest.approx(3.060377359390, abs=2e-5)
    assert path["launch_delay_s"] * 1e9 == pytest.approx(2.744696140289, abs=2e-5)
    assert path["arcs"][1]["delay_s"] * 1e9 == pytest.approx(0.315681278706, abs=2e-5)
    assert path["arcs"][1]["table_slew_s"] * 1e9 == pytest.approx(0.281921654940, abs=2e-5)
    assert path["setup_s"] * 1e9 == pytest.approx(1.291083335876, abs=2e-5)
    assert path["required_period_s"] * 1e9 == pytest.approx(4.351460695266, abs=2e-5)
    assert report["max_clock_hz"] * 4.351460695266e-9 == pytest.approx(1.0, abs=2e-5)
    assert path["contains_cartoon"] is False
    assert path["setup_extrapolated"] == []


@pytest.mark.slow
@pytest.mark.parametrize("pdk_name,cell,expected", [
    ("sky130", "sky130_fd_sc_hd__inv_1", {
        ("u0", "fall"): (0.024043792859, 0.015706932172),
        ("u0", "rise"): (0.035743277520, 0.029868455604),
        ("u1", "fall"): (0.033060368150, 0.023062748834),
        ("u1", "rise"): (0.042105156928, 0.040906466544),
        "arrival": 0.068803646067,
    }),
])
def test_real_two_inverter_chains_match_independent_opensta(
        pdk_name, cell, expected) -> None:
    """Sky130 OpenSTA 3.2.0 a259399 lumped-cap chain agreement."""
    pdk = load(pdk_name)
    library = read_timing_library(pdk.cell_lib_path)
    design = netlist(
        [("u0", cell), ("u1", cell)],
        [net("a", {"pin": "a"}, [endpoint("u0", "A")]),
         net("n1", endpoint("u0", "Y"), [endpoint("u1", "A")]),
         net("y", endpoint("u1", "Y"), [{"pin": "y"}])], ["a"], ["y"])
    report = analyze(design, library, input_slew_s=20e-12,
                     output_loads_f={"y": 3.743e-15})
    for arc in report["arc_delays"]:
        stage = arc["from"].split(".", 1)[0]
        delay_ns, slew_ns = expected[(stage, arc["output_transition"])]
        assert arc["delay_s"] * 1e9 == pytest.approx(delay_ns, abs=2e-5)
        assert arc["output_slew_s"] * 1e9 == pytest.approx(slew_ns, abs=2e-5)
        assert arc["extrapolated"] == []
    assert report["critical_path"]["arrival_s"] * 1e9 == pytest.approx(
        expected["arrival"], abs=2e-5)
    assert report["critical_path"]["contains_cartoon"] is False
    assert report["diagnostics"] == []


def test_incremental_propagation_matches_full_recomputation(gf_library) -> None:
    """A source feeding both inputs still uses the maximum source arrival.

    This also guards the indexed topological traversal against a second net
    driver on the same load pin and a driver-cell name containing dots.
    """
    cells = [("source", GF), ("left", GF), ("right", GF), ("output", GF)]
    nets = [
        net("a", {"pin": "a"}, [endpoint("source", "I")]),
        net("n", endpoint("source", "ZN"), [endpoint("left", "I")]),
        net("n", endpoint("source", "ZN"), [endpoint("right", "I")]),
        net("l", endpoint("left", "ZN"), [endpoint("output", "I")]),
        net("y", endpoint("output", "ZN"), [{"pin": "y"}]),
    ]
    # Two independently named nets cannot share a load pin in the on-disk
    # model, so the normal representation is one net with both loads.
    nets[1]["loads"].append(nets.pop(2)["loads"][0])
    design = netlist(cells, nets, ["a"], ["y"])
    report = analyze(design, gf_library, input_slew_s=20e-12,
                     output_loads_f={"y": 3.743e-15})
    assert report["pins"]["right.I"] == report["pins"]["left.I"]
    assert report["critical_path"]["endpoint"] == "y"
    assert [item["code"] for item in report["diagnostics"]] == ["table_extrapolation"]


def test_route_rc_identity_uses_only_design_pin_map() -> None:
    design = {"format": "pijl-silicon-cell-netlist", "name": "inverter",
              "inputs": [{"name": "a", "width": 1}],
              "outputs": [{"name": "y", "width": 1}],
              "cells": [{"id": "u0", "kind": "physical_inv",
                         "physical": {"family": "inv", "pin_map": {"a": "I", "out": "ZN"}}}],
              "nets": [{"name": "in", "drivers": [{"pin": "a"}],
                        "loads": [{"cell": "u0", "pin": "a", "lane": 0}]},
                       {"name": "out", "drivers": [{"cell": "u0", "pin": "ZN", "lane": 0}],
                        "loads": [{"pin": "y"}]}]}
    def rc(terminals):
        return {"format": "pijl-silicon-extracted-rc", "version": 1,
                "model": "distributed_elmore", "status": "complete",
                "nets": [{"name": "in", "root": "n0",
                          "nodes": [{"id": "n0", "capacitance_farad": 1e-15}],
                          "edges": [], "terminals": terminals}]}
    aligned = align_routed_rc_to_design(rc({"PIN/a": "n0", "u0/I": "n0"}), design)
    assert aligned["nets"][0]["terminals"] == {"a": "n0", "u0.a": "n0"}
    # Both spellings are accepted when the declared mapping identifies the
    # same design endpoint; the electrical record itself is not modified.
    assert aligned["nets"][0]["nodes"] == rc({})["nets"][0]["nodes"]
    with pytest.raises(TimingError, match="physical.pin_map identity"):
        align_routed_rc_to_design(rc({"u0/UNKNOWN": "n0"}), design)
    with pytest.raises(TimingError, match="unknown top-level port"):
        align_routed_rc_to_design(rc({"PIN/unknown": "n0"}), design)
    with pytest.raises(TimingError, match="unknown cell"):
        align_routed_rc_to_design(rc({"missing/I": "n0"}), design)


def test_route_rc_identity_rejects_alias_collision_and_generic_guess() -> None:
    design = {"format": "pijl-silicon-cell-netlist", "name": "inverter",
              "inputs": [{"name": "a", "width": 1}], "outputs": [],
              "cells": [{"id": "u0", "kind": "physical_inv",
                         "physical": {"family": "inv", "pin_map": {"a": "I"}}}],
              "nets": [{"name": "in", "drivers": [{"pin": "a"}],
                        "loads": [{"cell": "u0", "pin": "a", "lane": 0}]}]}
    rc = {"format": "pijl-silicon-extracted-rc", "version": 1,
          "model": "distributed_elmore", "status": "complete",
          "nets": [{"name": "in", "root": "n0",
                    "nodes": [{"id": "n0", "capacitance_farad": 1e-15}],
                    "edges": [], "terminals": {"u0/a": "n0", "u0/I": "n0"}}]}
    with pytest.raises(TimingError, match="collide"):
        align_routed_rc_to_design(rc, design)
    generic = dict(design)
    generic["cells"] = [{"id": "u0", "kind": "NOT", "pins": {"ins": ["a"], "outs": ["out"]}}]
    generic["nets"] = [{"name": "in", "drivers": [{"pin": "a"}],
                        "loads": [{"cell": "u0", "pin": "a", "lane": 0}]}]
    with pytest.raises(TimingError, match="physical.pin_map identity"):
        align_routed_rc_to_design(rc, generic)


DESIGN_ROOT = Path(__file__).resolve().parents[1] / "designs"


def _physical_v2_routed_inverter_rc(tmp_path, family: str):
    from pijl_silicon.place import place
    from pijl_silicon.route import route
    from pijl_silicon.route.gds import write_routed_gds as write_gds
    from pijl_silicon.extract.rc import extract_routed_rc

    design_path = DESIGN_ROOT / "inverter" / "v2" / f"{family}.json"
    design = json.loads(design_path.read_text())
    pdk = load(family)
    placement = place(pdk, design, seed=0, iterations=0)
    def_path = tmp_path / "physical-v2-placement.def"
    def_path.write_text(placement.dumps_def(), encoding="utf-8")
    routed = route(def_path, pdk, seed=0)
    assert len(routed.nets) > 0 and all(len(n.points) > 1 for n in routed.nets)
    source = tmp_path / "physical-v2-inverter.gds"
    write_gds(routed, source, pdk)
    return design, extract_routed_rc(routed, source, pdk)


@pytest.mark.slow
@pytest.mark.parametrize("family", ["gf180mcu", "sky130", "ihp-sg13g2"])
def test_real_route_rc_physical_v2_identity_feeds_sta(tmp_path, family: str) -> None:
    design, parasitics = _physical_v2_routed_inverter_rc(tmp_path, family)
    aligned = align_routed_rc_to_design(parasitics, design)
    # The original GDS-verified electrical result remains untouched.
    assert parasitics["nets"][0]["terminals"] != aligned["nets"][0]["terminals"]
    report = analyze(design, family, parasitics=aligned, input_slew_s=20e-12)
    assert report["load_model"] == "extracted_distributed_elmore_rc"
    assert report["critical_path"]["arrival_s"] > 0.0
    assert report["path_coverage"]["status"] == "complete"
    pin_map = design["cells"][0]["physical"]["pin_map"]
    assert [set(net["terminals"]) for net in aligned["nets"]] == [
        {"a", f"inverter/3.{pin_map['a']}"},
        {"y", f"inverter/3.{pin_map['out']}"}]
    assert sum(arc["timing_type"] == "distributed_elmore_wire"
               for arc in report["arc_delays"]) == 2
    assert not any(d["code"] == "cartoon_no_real_delay" for d in report["diagnostics"])
    coupling = [record for record in aligned["coupling_capacitances"]]
    assert report["coupling_capacitor_count"] == len(coupling)
    if coupling:
        # Consume actual extractor records, not a zero-coupling stand-in.
        # Each record contributes 2*abs(C) at both endpoints.
        from copy import deepcopy
        uncoupled = deepcopy(parasitics)
        uncoupled["coupling_capacitances"] = []
        uncoupled["coverage"]["coupling_capacitance"] = False
        control = analyze(design, family,
                          parasitics=align_routed_rc_to_design(uncoupled, design),
                          input_slew_s=20e-12)
        for net_name in report["net_loads_f"]:
            expected = 2.0 * sum(abs(record["capacitance_farad"])
                                 for record in coupling
                                 if net_name in (record["from_net"], record["to_net"]))
            assert report["net_loads_f"][net_name] - control["net_loads_f"][net_name] == pytest.approx(
                expected, rel=1e-12, abs=1e-30)
        assert report["coupling_model"] == "worst_case_opposite_switching_miller_2x_at_both_endpoints"
        assert any(d["code"] == "coupling_worst_case_miller" for d in report["diagnostics"])
    else:
        assert report["coupling_model"] is None


def _coupled_single_cell_rc(capacitance: float = 2e-15):
    return {"format": "pijl-silicon-extracted-rc", "version": 1,
            "model": "distributed_elmore", "status": "complete",
            "coverage": {"coupling_capacitance": True},
            "nets": [
                {"name": "a", "root": "ar",
                 "nodes": [{"id": "ar", "capacitance_farad": 0.0},
                           {"id": "ap", "capacitance_farad": 0.0}],
                 "edges": [{"from": "ar", "to": "ap", "resistance_ohm": 0.0}],
                 "terminals": {"a": "ar", "u0.I": "ap"}},
                {"name": "y", "root": "yr",
                 "nodes": [{"id": "yr", "capacitance_farad": 1e-15},
                           {"id": "yp", "capacitance_farad": 0.0}],
                 "edges": [{"from": "yr", "to": "yp", "resistance_ohm": 50.0}],
                 "terminals": {"u0.ZN": "yr", "y": "yp"}}],
            "coupling_capacitances": [
                {"from_net": "a", "from_node": "ap", "to_net": "y", "to_node": "yp",
                 "capacitance_farad": capacitance}]}


def test_extracted_coupling_uses_explicit_conservative_miller_elmore(gf_library):
    design = netlist([("u0", GF)],
                     [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                      net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    coupled = _coupled_single_cell_rc()
    report = analyze(design, gf_library, parasitics=coupled, output_loads_f={"y": 2e-15})
    # Each endpoint sees 2*abs(C).  The y:yp contribution is charged through the
    # 50-ohm victim edge; a:ap has no upstream resistance in that input tree.
    assert report["net_loads_f"]["y"] == pytest.approx(7e-15)
    assert report["net_loads_f"]["a"] == pytest.approx(4e-15)
    wire = next(a for a in report["arc_delays"]
                if a["timing_type"] == "distributed_elmore_wire" and a["to"] == "y")
    assert wire["delay_s"] == pytest.approx(50.0 * 6e-15)
    assert report["coupling_model"] == "worst_case_opposite_switching_miller_2x_at_both_endpoints"
    assert report["coupling_capacitor_count"] == 1
    assert report["timing_assumptions"]["coupling"].startswith("2*abs(C) at each endpoint")
    assert report["diagnostics"][-1]["code"] == "coupling_worst_case_miller"
    uncoupled = _coupled_single_cell_rc(0.0)
    uncoupled["coupling_capacitances"] = []
    uncoupled["coverage"]["coupling_capacitance"] = False
    control = analyze(design, gf_library, parasitics=uncoupled, output_loads_f={"y": 2e-15})
    assert control["net_loads_f"]["y"] == pytest.approx(3e-15)
    assert control["coupling_capacitor_count"] == 0
    assert control["coupling_model"] is None


def test_declared_supply_coupling_keeps_source_ledger_and_signal_load(gf_library):
    """Excluded rail trees retain provenance without inventing timing nets."""
    from copy import deepcopy
    design = netlist([("u0", GF)],
                     [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                      net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    coupled = _coupled_single_cell_rc()
    coupled["alignment"] = {"excluded_supply_nets": ["VDD", "VSS"]}
    coupled["coupling_capacitances"].extend([
        {"from_net": "a", "from_node": "ap", "to_net": "VDD", "to_node": "vp",
         "capacitance_farad": 4e-15},
        {"from_net": "VDD", "from_node": "vp", "to_net": "VSS", "to_node": "sp",
         "capacitance_farad": 8e-15},
    ])
    report = analyze(design, gf_library, parasitics=coupled, output_loads_f={"y": 2e-15})
    # a--y gives 4 fF at a and 7 fF total at y.  The a--VDD capacitor adds
    # another 8 fF at a.  VDD--VSS has no logical timing endpoint.
    assert report["net_loads_f"]["a"] == pytest.approx(12e-15)
    assert report["net_loads_f"]["y"] == pytest.approx(7e-15)
    assert report["coupling_capacitor_count"] == 3
    assert report["coupling_timing_net_capacitor_count"] == 2
    assert report["coupling_fixed_supply_capacitor_count"] == 1
    assert {"coupling_worst_case_miller", "coupling_fixed_supply_only"} <= {
        item["code"] for item in report["diagnostics"]}

    supply_only = _coupled_single_cell_rc()
    supply_only["alignment"] = {"excluded_supply_nets": ["VDD", "VSS"]}
    supply_only["coupling_capacitances"] = [deepcopy(coupled["coupling_capacitances"][-1])]
    control = analyze(design, gf_library, parasitics=supply_only, output_loads_f={"y": 2e-15})
    assert control["net_loads_f"]["a"] == pytest.approx(0.0)
    assert control["net_loads_f"]["y"] == pytest.approx(3e-15)
    assert control["coupling_capacitor_count"] == 1
    assert control["coupling_timing_net_capacitor_count"] == 0
    assert control["coupling_fixed_supply_capacitor_count"] == 1
    assert control["coupling_model"] is None
    assert "coupling_fixed_supply_only" in {item["code"] for item in control["diagnostics"]}


def test_signed_extracted_coupling_uses_conservative_absolute_miller_bound(gf_library):
    """Finite signed IHP Magic coupling must not reduce worst-case load."""
    design = netlist([("u0", GF)],
                     [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                      net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    signed = analyze(design, gf_library, parasitics=_coupled_single_cell_rc(-2e-15),
                     output_loads_f={"y": 2e-15})
    positive = analyze(design, gf_library, parasitics=_coupled_single_cell_rc(2e-15),
                       output_loads_f={"y": 2e-15})
    assert signed["net_loads_f"] == positive["net_loads_f"]
    assert signed["critical_path"] == positive["critical_path"]
    assert signed["coupling_capacitor_count"] == 1
    assert "2*abs(C)" in signed["timing_assumptions"]["coupling"]


def test_extracted_coupling_rejects_unknown_identity_and_missing_coverage(gf_library):
    design = netlist([("u0", GF)],
                     [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                      net("y", endpoint("u0", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    unknown = _coupled_single_cell_rc()
    unknown["coupling_capacitances"][0]["to_node"] = "missing"
    with pytest.raises(TimingError, match="unknown nodes"):
        analyze(design, gf_library, parasitics=unknown)
    missing_coverage = _coupled_single_cell_rc()
    missing_coverage["coverage"]["coupling_capacitance"] = False
    with pytest.raises(TimingError, match="explicit coupling coverage"):
        analyze(design, gf_library, parasitics=missing_coverage)


def test_extracted_coupling_survives_declared_physical_terminal_mapping(gf_library):
    design = netlist([("u0", GF), ("u1", GF)],
                     [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                      net("y", endpoint("u0", "ZN"), [endpoint("u1", "I")])], ["a"], ["y"])
    rc = {"format": "pijl-silicon-extracted-rc", "version": 1,
          "model": "distributed_elmore", "status": "complete",
          "coverage": {"coupling_capacitance": True},
          "nets": [
              {"name": "a", "root": "ar", "physical_pin_map": {"PIN/a": "ar"},
               "nodes": [{"id": "ar", "capacitance_farad": 0.0}],
               "edges": [], "terminals": {"PIN/a": "ar", "u0/I": "ar"}},
              {"name": "y", "root": "driver",
               "physical_pin_map": {"u0/ZN": "driver", "u1/I": "sink"},
               "nodes": [{"id": "driver", "capacitance_farad": 1e-15},
                         {"id": "sink", "capacitance_farad": 0.0}],
               "edges": [{"from": "driver", "to": "sink", "resistance_ohm": 25.0}],
               "terminals": {"u0/ZN": "driver", "u1/I": "sink"}}],
          "coupling_capacitances": [
              {"from_net": "a", "from_node": "ar", "to_net": "y", "to_node": "sink",
               "capacitance_farad": 3e-15}]}
    aligned = align_routed_rc_to_design(rc, design, {"u0": {"ZN": "ZN"}, "u1": {"I": "I"}})
    y_record = next(n for n in aligned["nets"] if n["name"] == "y")
    assert y_record["terminals"]["u1.I"] == "sink"
    assert aligned["coupling_capacitances"][0]["to_node"] == "sink"
    report = analyze(design, gf_library, parasitics=aligned, output_loads_f={"y": 0.0})
    assert report["net_loads_f"]["y"] == pytest.approx(7e-15)
    assert report["net_loads_f"]["a"] == pytest.approx(6e-15)
    assert report["coupling_capacitor_count"] == 1
    wire = next(a for a in report["arc_delays"]
                if a["timing_type"] == "distributed_elmore_wire" and a["to"] == "u1.I")
    assert wire["delay_s"] == pytest.approx(25.0 * 6e-15)


def test_coupling_elmore_matches_hand_derived_branched_rc_control():
    """Opposite-switching Miller C enters each victim tree exactly once.

    Effective node capacitances are r=1.5, a=2, b=10 and c=10 fF after
    adding 2*abs(C); external b/c loads are 5/7 fF.  Thus downstream C is
    35.5 fF at r, 34 fF at a, 15 fF at b and 17 fF at c.  The hand-derived
    delays are 10*34+20*15=640 fs at b and 10*34+30*17=850 fs at c.
    """
    aggressors = [{"name": f"aggressor{index}", "root": f"unused{index}",
                   "nodes": [{"id": f"unused{index}", "capacitance_farad": 0.0}],
                   "edges": [], "terminals": {"port": f"unused{index}"}}
                  for index in range(3)]
    rc = {"format": "pijl-silicon-extracted-rc", "version": 1,
          "model": "distributed_elmore", "status": "complete",
          "coverage": {"coupling_capacitance": True},
          "nets": [{"name": "n", "root": "r",
                    "nodes": [{"id": "r", "capacitance_farad": 1e-15},
                              {"id": "a", "capacitance_farad": 2e-15},
                              {"id": "b", "capacitance_farad": 4e-15},
                              {"id": "c", "capacitance_farad": 8e-15}],
                    "edges": [{"from": "r", "to": "a", "resistance_ohm": 10.0},
                              {"from": "a", "to": "b", "resistance_ohm": 20.0},
                              {"from": "a", "to": "c", "resistance_ohm": 30.0}],
                    "terminals": {"driver": "r", "left": "b", "right": "c"}},
                   *aggressors],
          "coupling_capacitances": [
              {"from_net": "n", "from_node": "r", "to_net": "aggressor0",
               "to_node": "unused0", "capacitance_farad": 0.25e-15},
              {"from_net": "n", "from_node": "b", "to_net": "aggressor1",
               "to_node": "unused1", "capacitance_farad": 3e-15},
              {"from_net": "aggressor2", "from_node": "unused2", "to_net": "n",
               "to_node": "c", "capacitance_farad": 1e-15}]}
    network = _parasitics(rc)[1]["n"]
    delays = network.terminal_delays({"left": 5e-15, "right": 7e-15})
    assert network.total_capacitance_f == pytest.approx(16.5e-15)
    assert delays["left"] == pytest.approx(640e-15)
    assert delays["right"] == pytest.approx(850e-15)


@pytest.mark.slow
@pytest.mark.parametrize("family,version", [("gf180mcu", "v2"), ("sky130", "v3")])
def test_real_nonzero_route_gds_coupling_changes_elmore_as_derived(tmp_path, family, version):
    """Real GF180/sky130 routes must exercise records, not a zero-C stub."""
    from copy import deepcopy
    from pijl_silicon.place import place
    from pijl_silicon.route import route
    from pijl_silicon.route.gds import write_routed_gds
    from pijl_silicon.extract.rc import extract_routed_rc

    design_path = DESIGN_ROOT / "nand2" / version / f"{family}.json"
    design = json.loads(design_path.read_text())
    pdk = load(family)
    placement = place(pdk, design, seed=0, iterations=0, placer="anneal")
    def_path = tmp_path / "coupled-placement.def"
    def_path.write_text(placement.dumps_def(), encoding="utf-8")
    routed = route(def_path, pdk, seed=0)
    source = tmp_path / "coupled-route.gds"
    write_routed_gds(routed, source, pdk)
    parasitics = extract_routed_rc(routed, source, pdk)
    coupling = parasitics["coupling_capacitances"]
    assert coupling, f"{family} regression route no longer exercises coupling"
    aligned = align_routed_rc_to_design(parasitics, design)
    uncoupled = deepcopy(parasitics)
    uncoupled["coupling_capacitances"] = []
    uncoupled["coverage"]["coupling_capacitance"] = False
    report = analyze(design, family, parasitics=aligned,
                     input_slew_s=20e-12)
    control = analyze(design, family, parasitics=align_routed_rc_to_design(uncoupled, design),
                      input_slew_s=20e-12)
    assert report["coupling_capacitor_count"] == len(coupling)
    assert control["coupling_capacitor_count"] == 0
    assert control["coupling_model"] is None

    # Alignment is provenance-preserving: raw rail trees are not timing nets,
    # but every original capacitor still has both source identities.
    assert aligned["coupling_capacitances"] == coupling
    excluded_supply = set(aligned.get("alignment", {}).get("excluded_supply_nets", []))
    for name in sorted(excluded_supply):
        assert name not in report["net_loads_f"]
    expected_timing = sum(any(net not in excluded_supply for net in
                              (record["from_net"], record["to_net"]))
                          for record in coupling)
    assert report["coupling_timing_net_capacitor_count"] == expected_timing
    assert report["coupling_fixed_supply_capacitor_count"] == len(coupling) - expected_timing

    # Independent tree sum: for each terminal, every record at a downstream
    # node contributes R*2*abs(C) through each resistor above that node.
    # Raw supply-only trees have no logical graph terminals; their coupling
    # still contributes at every surviving signal endpoint below.
    for net_record in parasitics["nets"]:
        name = net_record["name"]
        if name in excluded_supply:
            continue
        children = {node["id"]: [] for node in net_record["nodes"]}
        resistance = {}
        for edge in net_record["edges"]:
            children[edge["from"]].append(edge["to"])
            resistance[(edge["from"], edge["to"])] = edge["resistance_ohm"]
        effective = {node["id"]: 0.0 for node in net_record["nodes"]}
        for record in coupling:
            for net_name, node in ((record["from_net"], record["from_node"]),
                                   (record["to_net"], record["to_node"])):
                if net_name == name:
                    effective[node] += 2.0 * abs(record["capacitance_farad"])
        downstream = {}
        def sum_below(node):
            downstream[node] = effective[node] + sum(sum_below(child) for child in children[node])
            return downstream[node]
        sum_below(net_record["root"])
        path_delay = {net_record["root"]: 0.0}
        frontier = [net_record["root"]]
        while frontier:
            parent = frontier.pop()
            for child in children[parent]:
                path_delay[child] = (path_delay[parent] +
                                     resistance[(parent, child)] * downstream[child])
                frontier.append(child)
        expected_net_delta = sum(effective.values())
        assert report["net_loads_f"][name] - control["net_loads_f"][name] == pytest.approx(
            expected_net_delta, rel=1e-12, abs=1e-30)
        for terminal, node in net_record["terminals"].items():
            # Alignment changes only terminal spelling, never electrical nodes.
            aligned_net = next(n for n in aligned["nets"] if n["name"] == name)
            mapped_terminal = next(key for key, value in aligned_net["terminals"].items()
                                   if value == node)
            before = [a for a in control["arc_delays"]
                      if a["timing_type"] == "distributed_elmore_wire" and a["to"] == mapped_terminal]
            after = [a for a in report["arc_delays"]
                     if a["timing_type"] == "distributed_elmore_wire" and a["to"] == mapped_terminal]
            # Primary-input port terminals have no launch arc in the graph;
            # their load contribution was checked above. Driven endpoints do.
            assert len(before) == len(after)
            for early, late in zip(before, after):
                assert late["output_transition"] == early["output_transition"]
                assert late["delay_s"] - early["delay_s"] == pytest.approx(
                    path_delay[node], rel=1e-11, abs=1e-27)


@pytest.mark.slow
@pytest.mark.parametrize(("cell", "related", "edge"), [
    ("gf180mcu_fd_sc_mcu7t5v0__icgtn_1", "CLKN", "rise"),
    ("gf180mcu_fd_sc_mcu7t5v0__icgtp_1", "CLK", "fall"),
])
def test_gf180_edge_specific_combinational_arc_has_graph_candidates(
        gf_library, cell: str, related: str, edge: str) -> None:
    """Liberty edge-specific arcs restrict only their output transition.

    The installed ICGs have clock->Q arcs with just one cell/transition
    table. Their positive_unate sense means only the corresponding input
    edge can propagate; the old launch_slew rule excluded that edge too.
    """
    from dataclasses import replace
    from pijl_silicon.sta.graph import Netlist, _Engine, PinState, Transition

    arcs = [arc for arc in gf_library.arcs[(cell, "Q")]
            if arc.timing_type == f"combinational_{edge}"]
    assert len(arcs) == 1
    arc = arcs[0]
    assert arc.related_pin == related
    assert arc.conditional
    assert set(arc.delay) == {f"cell_{edge}"}
    assert set(arc.transition) == {f"{edge}_transition"}
    assert arc.sense == "positive_unate"

    design = Netlist.from_dict({
        "cells": [{"id": "u0", "kind": cell}],
        "inputs": [{"name": "clock"}], "outputs": [{"name": "q"}],
        "nets": [{"name": "clock", "drivers": [{"pin": "clock"}],
                  "loads": [endpoint("u0", related)]},
                 {"name": "q", "drivers": [endpoint("u0", "Q")],
                  "loads": [{"pin": "q"}]}]}, gf_library)
    engine = _Engine(design, gf_library, {}, {}, {"*": 20e-12}, {}, 20e-12)
    engine.net_loads["q"] = 1e-15
    engine.output_loads["q"] = 1e-15
    launch = PinState(Transition(0.0, 20e-12), Transition(0.0, 20e-12))
    # Use the real table and pin, but isolate this single arc in a fresh
    # immutable object so the other same-related-pin arcs cannot mask it.
    isolated = replace(arc, conditional=False)
    engine.library.arcs[(cell, "Q")] = (isolated,)
    candidates = engine._arc_candidates("u0", "Q", related, launch, 1e-15)
    assert [item[0] for item in candidates] == [edge]
    transition, value, selected, _ = candidates[0]
    assert selected is isolated
    expected_delay = gf_library.table_seconds(
        arc.delay[f"cell_{edge}"], 20e-12, 1e-15)
    assert expected_delay.extrapolated == ()
    assert value.arrival == pytest.approx(expected_delay.value)
    assert gf_library.output_slew_s(value.slew) == pytest.approx(
        gf_library.output_slew_s(gf_library.table_seconds(
            arc.transition[f"{edge}_transition"], 20e-12, 1e-15).value))
    assert transition == edge


@pytest.mark.parametrize("family,cell,output_load_name", [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__inv_1", "y"),
    ("sky130", "sky130_fd_sc_hd__inv_1", "y"),
    ("ihp-sg13g2", "sg13g2_inv_1", "y"),
])
def test_physical_zero_load_is_explicit_and_source_characterization_is_in_bounds(
        family, cell, output_load_name):
    """A physical source axis needs a characterized load/slew, not zero/fake data."""
    design = {
        "format": "pijl-silicon-cell-netlist", "name": "source-axis",
        "inputs": [{"name": "a", "width": 1}],
        "outputs": [{"name": output_load_name, "width": 1}],
        "cells": [{"id": "u0", "kind": cell, "pins": {
            "ins": ["A" if family == "sky130" else "I"],
            "outs": [output_load_name],
        }}],
        "nets": [
            {"name": "a", "drivers": [{"pin": "a"}], "loads": [{"cell": "u0", "pin": "in"}]},
            {"name": output_load_name, "drivers": [{"cell": "u0", "pin": "out"}], "loads": [{"pin": output_load_name}]},
        ],
    }
    # sg13g2's parsed Liberty arcs expose the source pin spelling; avoid any
    # assumed PDK alias by deriving the design's source name from its arcs.
    library = read_timing_library(load(family).cell_lib_path)
    output_pin = next(iter({output for name, output in library.arcs if name == cell}))
    arcs = library.arcs[(cell, output_pin)]
    source_pin = next(arc.related_pin for arc in arcs if arc.propagating)
    design["cells"][0]["pins"] = {"ins": [source_pin], "outs": [output_pin]}
    design["nets"][0]["loads"] = [{"cell": "u0", "pin": source_pin}]
    design["nets"][1]["drivers"] = [{"cell": "u0", "pin": output_pin}]
    input_min = max(table.index_1[0] for arc in arcs if arc.propagating
                    for table in (*arc.delay.values(), *arc.transition.values()))
    output_min = max(table.index_2[0] for arc in arcs if arc.propagating
                     for table in (*arc.delay.values(), *arc.transition.values()))
    input_slew = input_min * library.time_unit_s
    characterized_load = output_min * library.capacitance_unit_f

    zero = analyze(design, family, input_slew_s=20e-12)
    zero_arc = next(arc for arc in zero["arc_delays"]
                    if not arc.get("conditional", False))
    assert zero_arc["extrapolated"] == ["index_2"]
    assert any(item["code"] == "table_extrapolation" for item in zero["diagnostics"])

    bounded = analyze(design, family, input_slew_s=input_slew,
                      output_loads_f={output_load_name: characterized_load})
    assert all(arc["extrapolated"] == [] for arc in bounded["arc_delays"])
    assert not any("table_extrapolation" in item
                   for item in bounded["diagnostics"])
    assert bounded["net_loads_f"][output_load_name] == characterized_load


@pytest.mark.slow
def test_branched_rc_wire_slew_uses_elmore_and_liberty_thresholds(gf_library):
    """Hand-derived RC slew must feed, not merely precede, the next cell arc."""
    design = netlist(
        [("u0", GF), ("u1", GF)],
        [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
         net("n", endpoint("u0", "ZN"), [endpoint("u1", "I")]),
         net("y", endpoint("u1", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    cap = gf_library.pin_capacitance(GF, "I")
    rc = {"format": "pijl-silicon-extracted-rc", "version": 1,
          "model": "distributed_elmore", "nets": [{
              "name": "n", "root": "driver",
              "nodes": [{"id": "driver", "capacitance_farad": 1e-15},
                        {"id": "stem", "capacitance_farad": 2e-15},
                        {"id": "sink", "capacitance_farad": 3e-15}],
              "edges": [{"from": "driver", "to": "stem", "resistance_ohm": 100.0},
                        {"from": "stem", "to": "sink", "resistance_ohm": 20.0}],
              "terminals": {"u0.ZN": "driver", "u1.I": "sink"}}]}
    report = analyze(design, gf_library, input_slew_s=20e-12,
                     output_loads_f={"y": 1e-15}, parasitics=rc)
    tau = 100.0 * (6e-15 + cap) + 20.0 * (3e-15 + cap)
    factors = {edge: math.log(
        (100.0 - gf_library.thresholds[f"slew_lower_threshold_pct_{edge}"]) /
        (100.0 - gf_library.thresholds[f"slew_upper_threshold_pct_{edge}"]))
        for edge in ("rise", "fall")}
    for edge in ("rise", "fall"):
        driver = report["pins"]["u0.ZN"][edge]["slew_s"]
        sink = report["pins"]["u1.I"][edge]["slew_s"]
        assert report["pins"]["u1.I"][edge]["arrival_s"] == pytest.approx(
            report["pins"]["u0.ZN"][edge]["arrival_s"] + tau, rel=1e-12)
        assert sink == pytest.approx(driver + tau * factors[edge], rel=1e-12)
    wire = next(arc for arc in report["arc_delays"]
                if arc["timing_type"] == "distributed_elmore_wire")
    assert wire["delay_s"] == pytest.approx(tau, rel=1e-12)
    assert wire["rc_slew_s"] == pytest.approx(tau * factors[wire["output_transition"]], rel=1e-12)
    assert wire["slew_s"] == pytest.approx(
        wire["driver_slew_s"] + wire["rc_slew_s"], rel=1e-12)
    assert wire["output_slew_s"] == pytest.approx(
        wire["slew_s"] * float(gf_library.thresholds["slew_derate_from_library"]), rel=1e-12)
    assert report["timing_assumptions"]["wire_slew"]["model"] == "additive_first_order_elmore"
    assert dumps(report) == dumps(analyze(
        design, gf_library, input_slew_s=20e-12,
        output_loads_f={"y": 1e-15}, parasitics=rc))


@pytest.mark.slow
def test_lumped_rc_wire_slew_matches_hand_derived_elmore(gf_library):
    design = netlist(
        [("u0", GF), ("u1", GF)],
        [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
         net("n", endpoint("u0", "ZN"), [endpoint("u1", "I")]),
         net("y", endpoint("u1", "ZN"), [{"pin": "y"}])], ["a"], ["y"])
    cap = gf_library.pin_capacitance(GF, "I")
    report = analyze(design, gf_library, input_slew_s=20e-12,
                     output_loads_f={"y": 1e-15},
                     parasitics={"n": {"resistance_ohm": 100.0,
                                       "capacitance_farad": 2e-15}})
    tau = 100.0 * (cap + 1e-15)
    lower = gf_library.thresholds["slew_lower_threshold_pct_fall"]
    upper = gf_library.thresholds["slew_upper_threshold_pct_fall"]
    assert report["pins"]["u1.I"]["fall"]["slew_s"] == pytest.approx(
        report["pins"]["u0.ZN"]["fall"]["slew_s"] +
        tau * math.log((100.0 - lower) / (100.0 - upper)) *
        float(gf_library.thresholds["slew_derate_from_library"]), rel=1e-12)
    assert report["pins"]["u1.I"]["fall"]["arrival_s"] == pytest.approx(
        report["pins"]["u0.ZN"]["fall"]["arrival_s"] + tau, rel=1e-12)


def test_gf180_inv_extracted_probe_load_and_slew_have_no_fit(gf_library) -> None:
    """Exact inputs of the real extracted inverter/ngspice probe.

    The RC load is 2*0.1464727134 fF plus the independent 3.743 fF port
    capacitor. With the exact pre-simulated 20.0021804244 ps table slew,
    independently interpolate both installed inv_1 transition tables.
    These are source-table expectations, not values fitted to ngspice.
    """
    from decimal import Decimal

    cell = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
    arc = next(item for item in gf_library.arcs[(cell, "ZN")]
               if item.related_pin == "I")
    input_slew = Decimal("20.002180424393537")  # ps, table domain
    load = Decimal("4.0359454268")  # fF == 0.0040359454268 pF
    table_slew_ps = {}
    for transition in ("fall", "rise"):
        table = arc.transition[f"{transition}_transition"]
        x0, x1 = (Decimal(str(value)) for value in table.index_1[:2])
        y1, y2 = (Decimal(str(value)) for value in table.index_2[1:3])
        assert (x0, x1) == (Decimal("0.02"), Decimal("0.1027"))
        assert (y1, y2) == (Decimal("0.002414"), Decimal("0.007378"))
        row0, row1 = table.values[0], table.values[1]
        u = (input_slew / 1000 - x0) / (x1 - x0)
        v = (load / 1000 - y1) / (y2 - y1)
        low = Decimal(str(row0[1])) * (1 - v) + Decimal(str(row0[2])) * v
        high = Decimal(str(row1[1])) * (1 - v) + Decimal(str(row1[2])) * v
        table_slew_ps[transition] = (low * (1 - u) + high * u) * 1000
        lookup = gf_library.table_seconds(table, float(input_slew) * 1e-12,
                                          float(load) * 1e-15)
        assert lookup.extrapolated == ()
        assert lookup.value * 1e12 == pytest.approx(float(table_slew_ps[transition]), rel=2e-15)
        assert gf_library.output_slew_s(lookup.value) == lookup.value * 0.5
    assert float(table_slew_ps["fall"]) == pytest.approx(float(Decimal("167.15947641467549")), rel=2e-15)
    assert float(table_slew_ps["rise"]) == pytest.approx(float(Decimal("402.52335140944618")), rel=2e-15)


def test_gf180_inv_extracted_candidate_is_one_table_lookup() -> None:
    """Pin down the actual RED candidate without invoking or changing its oracle.

    A 1.238478260869565 ohm output wire contributes only 4.08 fs of slew.
    Driver values below are exactly one table transition times Liberty's 0.5
    derate; the independently calculated RC slew additions are then 2.040729
    fs at each port. No second derate or RC/load adjustment is justified.
    """
    design = netlist(
        [("u0", "gf180mcu_fd_sc_mcu7t5v0__inv_1")],
        [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
         net("z", endpoint("u0", "ZN"), [{"pin": "y"}])],
        ["a"], ["y"])
    parasitics = {"z": {"model": "distributed_elmore", "root": "driver",
                        "nodes": [{"id": "driver", "capacitance_farad": 1.464727134e-16},
                                  {"id": "port", "capacitance_farad": 1.464727134e-16}],
                        "edges": [{"from": "driver", "to": "port",
                                   "resistance_ohm": 1.238478260869565}],
                        "terminals": {"u0.ZN": "driver", "y": "port"}}}
    report = analyze(design, "gf180mcu", input_slew_s=20.002180424393537e-12,
                     output_loads_f={"y": 3.743e-15}, parasitics=parasitics)
    assert report["net_loads_f"]["z"] == pytest.approx(4.0359454268e-15, rel=2e-15)
    assert report["diagnostics"] == []
    expected = {"fall": 167.15947641467549e-12, "rise": 402.52335140944618e-12}
    for transition, table_slew in expected.items():
        arc = next(item for item in report["arc_delays"]
                   if item.get("cell") and item["output_transition"] == transition)
        assert arc["output_slew_s"] == pytest.approx(table_slew * 0.5, rel=2e-15)
        output = report["pins"]["y"][transition]
        output["slew_s"] == pytest.approx(arc["output_slew_s"] + 4.083939765716739e-15, rel=2e-15)
    assert report["pins"]["y"]["fall"]["slew_s"] * 1e12 == pytest.approx(83.58177893584322, abs=5e-12)
    assert report["pins"]["y"]["rise"]["slew_s"] * 1e12 == pytest.approx(201.26371643322858, abs=5e-12)


@pytest.mark.slow
def test_gf180_extracted_output_slew_red_is_not_an_rc_graph_mismatch(tmp_path):
    """Real driver/port slew evidence; do not fit Liberty to this residual."""
    import importlib.util
    import os
    import subprocess
    import sys

    oracle_path = DESIGN_ROOT.parent / "oracle" / "extracted_sta_ngspice.py"
    spec = importlib.util.spec_from_file_location("sta_real_extracted_slew_probe", oracle_path)
    assert spec is not None and spec.loader is not None
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    environment = dict(os.environ, PYTHONPATH=str(DESIGN_ROOT.parent / "src"),
                       PDK_ROOT="/opt/pdks")
    command = [sys.executable, str(oracle_path), "evidence", str(tmp_path),
               "--json", str(tmp_path / "comparison.json")]
    result = subprocess.run(command, cwd=DESIGN_ROOT.parent, env=environment,
                            text=True, capture_output=True, timeout=150)
    assert result.returncode == 1, result.stdout + result.stderr
    comparison = json.loads((tmp_path / "comparison.json").read_text())
    reference = json.loads((tmp_path / "reference.json").read_text())
    assert comparison["candidate_valid"] and comparison["oracle_valid"]
    assert not comparison["agree"] and len(comparison["metrics"]) == 10
    assert [(item["transition"], item["metric"]) for item in comparison["metrics"]
            if abs(item["candidate"] - item["reference"]) > max(
                comparison["tolerance"]["absolute_s"],
                comparison["tolerance"]["relative"] * abs(item["reference"]))] == [
                    ("fall", "output_slew_s"), ("rise", "output_slew_s")]
    expected = {
        "fall": (83.57973820733775, 73.29578591341004),
        "rise": (201.2616757047231, 176.39208551942406),
    }
    for transition, values in expected.items():
        summary = comparison["summary_ps"][f"{transition}.output_slew_s"]
        assert (summary["candidate"], summary["reference"]) == pytest.approx(values, rel=1e-13)
        crossings = reference["references"][transition]["crossings_s"]
        cell_slew = abs(crossings["zn"]["70"] - crossings["zn"]["30"])
        port_slew = abs(crossings["y"]["70"] - crossings["y"]["30"])
        assert abs(cell_slew - port_slew) < 3e-18
        assert summary["reference"] == pytest.approx(port_slew * 1e12)


@pytest.mark.slow
def test_gf180_output_slew_comparison_uses_a_different_cell_model(tmp_path):
    """Discriminate the preserved slew RED from its transistor model source.

    This is evidence only: it does not change Liberty mapping or the two RED
    comparisons above.  The extracted inverter's explicit NFET junction parasitics differ from
    installed inv_1, which uses the same L=0.6u but no ad/as/pd/ps.
    Replay the same ideal-load stimulus with the actual installed subcircuit.
    A matching source model still does not imply a constant threshold factor.
    """
    import importlib.util
    import os
    import subprocess
    import sys

    oracle_path = DESIGN_ROOT.parent / "oracle" / "extracted_sta_ngspice.py"
    spec = importlib.util.spec_from_file_location("sta_model_mismatch_probe", oracle_path)
    assert spec is not None and spec.loader is not None
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    cell = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
    source = Path("/opt/pdks/gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0/spice/gf180mcu_fd_sc_mcu7t5v0.spice")
    spice = source.read_text()
    assert f".SUBCKT {cell} I ZN VDD VNW VPW VSS\n" in spice
    assert "X_i_0 ZN I VSS VPW nfet_05v0 W=8.2e-07 L=6e-07\n" in spice
    assert "X_i_1 ZN I VDD VNW pfet_05v0 W=1.22e-06 L=5e-07\n" in spice

    # Generate the unchanged real extraction/oracle inputs, not a modified
    # comparison.  Its failure is expected and preserved separately above.
    # The oracle replays the annealing placer's evidence: name that placer
    # now that the analytic one is the default.
    env = dict(os.environ, PYTHONPATH=str(DESIGN_ROOT.parent / "src"),
               PDK_ROOT="/opt/pdks", PIJL_PLACER="anneal")
    result = subprocess.run([sys.executable, str(oracle_path), "evidence",
                             str(tmp_path), "--json", str(tmp_path / "comparison.json")],
                            cwd=DESIGN_ROOT.parent, env=env, text=True,
                            capture_output=True, timeout=150)
    assert result.returncode == 1, result.stdout + result.stderr
    extracted = (tmp_path / "extracted.spice").read_text()
    assert "nfet_05v0 ad=0.3608p pd=2.52u as=0.3608p ps=2.52u w=0.82u l=0.6u" in extracted

    models = tmp_path / "models.spice"
    models.write_text(f".include {source}\n" + extracted)
    installed_deck = (tmp_path / "installed.cir")
    deck = (tmp_path / "reference.cir").read_text().replace(
        "XDUT vss vdd zn i vnw vpw inverter", "XDUT vss vdd zn i vnw vpw installed")
    deck = deck.replace(str(tmp_path / "extracted.spice"), str(models))
    deck = deck.replace(str(tmp_path / "wave.dat"), str(tmp_path / "installed-wave.dat"))
    deck = deck.replace("CLOAD y 0 3.7430000000000003e-15",
                        "CLOAD zn 0 3.7430000000000003e-15")
    # Keep only driver-local extraction capacitance and the direct load; this
    # compares cell models at the same load without the port RC wire.
    deck = "\n".join(line for line in deck.splitlines()
                      if not line.startswith(("C_i ", "R_ZN_y ", "C_y "))) + "\n"
    installed_deck.write_text(deck.replace("\n.end\n", f"\n.subckt installed VSS VDD ZN I VNW VPW\n"
                               f"XI0 I ZN VDD VNW VPW VSS {cell}\n.ends\n.end\n"))
    run = subprocess.run(["/usr/bin/ngspice", "-b", str(installed_deck)],
                         cwd="/opt/pdks/gf180mcuA/libs.tech/ngspice",
                         text=True, capture_output=True, timeout=60)
    assert run.returncode == 0, run.stdout + run.stderr
    rows = probe.read_waveform(tmp_path / "installed-wave.dat")
    measured = {}
    for transition, start in (("fall", 100e-12), ("rise", 2.9e-9)):
        crossings = {pct: probe._cross(rows, 3, 1.8 * pct / 100,
                                      start, start + 1.5e-9)
                     for pct in (30, 70)}
        measured[transition] = abs(crossings[70] - crossings[30]) * 1e12
    assert measured == pytest.approx({"fall": 57.78498792733357,
                                      "rise": 138.8632606110496}, rel=1e-10)
    assert measured["fall"] < 71.56742976425065
    assert measured["rise"] < 172.21270750973187


@pytest.mark.slow
def test_gf180_output_slew_has_no_source_faithful_threshold_fit(tmp_path, gf_library):
    """Independent-cell controls preserve the output-slew RED disposition.

    Use the installed inv_1 subcircuit (not its extracted diodes), three
    Liberty load columns, and a linear 100 ps input ramp. Neither raw NLDM
    10--90 nor library-derated 30--70 agrees across this independent load
    matrix. Their measured waveform ratios vary with load and direction, so
    these controls cannot justify changing the parser or fitting the two
    original extracted-cell mismatches.
    """
    import os
    import subprocess
    import sys

    package = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(package / "oracle"))
    import extracted_sta_ngspice as probe

    sys.path.pop(0)
    cell = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
    arc = next(item for item in gf_library.arcs[(cell, "ZN")]
               if item.related_pin == "I")
    ngspice = Path("/opt/pdks/gf180mcuA/libs.tech/ngspice")
    spice = Path("/opt/pdks/gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0/spice/gf180mcu_fd_sc_mcu7t5v0.spice")
    rows_by_load = {}
    for external_f in (2.414e-15, 3.743e-15, 7.378e-15):
        name = f"ideal-{external_f * 1e15:g}"
        deck = f"""* Independent installed-cell threshold control; not an oracle change.
.temp 25
.include {ngspice / 'design.ngspice'}
.lib {ngspice / 'sm141064.ngspice'} typical
.include {spice}
VDD vdd 0 1.8
VSS vss 0 0
VNW vnw 0 1.8
VPW vpw 0 0
VIN a 0 PWL(0 0 100p 0 200p 1.8 3000p 1.8 3100p 0 5n 0)
XDUT a zn vdd vnw vpw vss {cell}
CLOAD zn 0 {external_f:.17g}
.control
set wr_singlescale
set wr_vecnames
tran 0.5p 5n 0 0.5p
wrdata {tmp_path / (name + '.dat')} v(a) v(zn)
.endc
"""
        path = tmp_path / (name + ".cir")
        path.write_text(deck)
        result = subprocess.run(["/usr/bin/ngspice", "-b", str(path)],
                                cwd=ngspice, env=dict(os.environ, PDK_ROOT="/opt/pdks"),
                                text=True, capture_output=True, timeout=60)
        assert result.returncode == 0, result.stdout + result.stderr
        rows = []
        for line in (tmp_path / (name + ".dat")).read_text().splitlines():
            try:
                values = tuple(float(value) for value in line.split())
            except ValueError:
                continue
            if len(values) == 3 and all(math.isfinite(value) for value in values):
                rows.append(values)
        assert len(rows) > 100
        measurements = {}
        for transition, lo, hi in (("fall", 100e-12, 1e-9),
                                    ("rise", 2.9e-9, 4.5e-9)):
            crossings = {pct: probe._cross(rows, 2, 1.8 * pct / 100, lo, hi)
                         for pct in (10, 30, 70, 90)}
            raw = gf_library.table_seconds(
                arc.transition[f"{transition}_transition"],
                20.002180424393537e-12, external_f).value * 1e12
            slew30_70 = abs(crossings[70] - crossings[30]) * 1e12
            slew10_90 = abs(crossings[90] - crossings[10]) * 1e12
            assert raw / slew10_90 > 1.06
            assert raw * 0.5 / slew30_70 > 1.20
            measurements[transition] = (raw, slew30_70, slew10_90)
        rows_by_load[external_f] = measurements

    # A linear-waveform 10--90 to 30--70 conversion would be exactly two.
    # Real measured ratios vary materially, and no fitted ratio is introduced.
    ratios = [slew10_90 / slew30_70
              for values in rows_by_load.values()
              for _, slew30_70, slew10_90 in values.values()]
    assert max(ratios) - min(ratios) > 0.12
    assert gf_library.thresholds["slew_lower_threshold_pct_rise"] == 30.0
    assert gf_library.thresholds["slew_upper_threshold_pct_rise"] == 70.0
    assert float(gf_library.thresholds["slew_derate_from_library"]) == 0.5


@pytest.mark.slow
def test_gf180_output_slew_full_rc_junction_control(tmp_path, gf_library):
    """Preserve REDs while localizing their SPICE/Liberty physical-model gap.

    This is a diagnostic only: changing no timing, extraction, tolerance or
    oracle code.  Keep every generated RC/source/load element and replace only
    the extracted transistor junction parameters, then independently install
    the PDK inv_1 subcircuit at the same terminal binding.
    """
    import importlib.util
    import os
    import re
    import subprocess
    import sys

    oracle_path = DESIGN_ROOT.parent / "oracle" / "extracted_sta_ngspice.py"
    spec = importlib.util.spec_from_file_location("sta_full_rc_control", oracle_path)
    assert spec is not None and spec.loader is not None
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    # The oracle replays the annealing placer's evidence: name that placer
    # now that the analytic one is the default.
    env = dict(os.environ, PYTHONPATH=str(DESIGN_ROOT.parent / "src"),
               PDK_ROOT="/opt/pdks", PIJL_PLACER="anneal")
    result = subprocess.run([sys.executable, str(oracle_path), "evidence",
                             str(tmp_path), "--json", str(tmp_path / "comparison.json")],
                            cwd=DESIGN_ROOT.parent, env=env, text=True,
                            capture_output=True, timeout=150)
    assert result.returncode == 1, result.stdout + result.stderr
    comparison = json.loads((tmp_path / "comparison.json").read_text())
    assert comparison["candidate_valid"] is True
    assert comparison["oracle_valid"] is True
    assert [Path(error.split(":", 1)[0]).name for error in comparison["errors"]] == [
        "fall.output_slew_s", "rise.output_slew_s"]
    summary = comparison["summary_ps"]
    for transition, expected in (("fall", 73.29578591341004),
                                 ("rise", 176.39208551942406)):
        assert summary[f"{transition}.output_slew_s"]["reference"] == pytest.approx(expected)
    original = (tmp_path / "reference.cir").read_text()
    source = Path("/opt/pdks/gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0/spice/gf180mcu_fd_sc_mcu7t5v0.spice")
    cell = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
    measured = {}
    for name, nojunction, installed in (("extracted", False, False),
                                        ("nojunction", True, False),
                                        ("installed", False, True)):
        models = tmp_path / f"{name}.spice"
        spice = (tmp_path / "extracted.spice").read_text()
        if nojunction:
            spice = re.sub(r" ad=[^ ]+ pd=[^ ]+ as=[^ ]+ ps=[^ ]+", "", spice)
        models.write_text((f".include {source}\n" if installed else "") + spice)
        deck = original.replace(str(tmp_path / "extracted.spice"), str(models))
        deck = deck.replace(str(tmp_path / "wave.dat"), str(tmp_path / f"{name}-wave.dat"))
        if installed:
            deck = deck.replace("XDUT vss vdd zn i vnw vpw inverter",
                                "XDUT vss vdd zn i vnw vpw installed")
            deck = deck.replace("\n.end\n", f"\n.subckt installed VSS VDD ZN I VNW VPW\n"
                                  f"XI0 I ZN VDD VNW VPW VSS {cell}\n.ends installed\n.end\n")
        path = tmp_path / f"{name}.cir"
        path.write_text(deck)
        run = subprocess.run(["/usr/bin/ngspice", "-b", str(path)],
                             cwd="/opt/pdks/gf180mcuA/libs.tech/ngspice",
                             text=True, capture_output=True, timeout=60)
        assert run.returncode == 0, run.stdout + run.stderr
        rows = probe.read_waveform(tmp_path / f"{name}-wave.dat")
        measured[name] = {}
        for transition, start in (("fall", 100e-12), ("rise", 2.9e-9)):
            crossings = {pct: probe._cross(rows, 3, 1.8 * pct / 100,
                                          start, start + 1.5e-9)
                         for pct in (30, 70)}
            measured[name][transition] = abs(crossings[70] - crossings[30]) * 1e12
    assert measured["extracted"] == pytest.approx(
        {"fall": 73.29578372696324, "rise": 176.3920832638568})
    assert measured["nojunction"] == pytest.approx(
        {"fall": 59.513521631972544, "rise": 143.0426104563603})
    assert measured["installed"] == measured["nojunction"]
    # Read-only header assertions; never a fitted conversion.
    assert gf_library.thresholds["slew_lower_threshold_pct_rise"] == 30.0
    assert gf_library.thresholds["slew_upper_threshold_pct_rise"] == 70.0
    assert float(gf_library.thresholds["slew_derate_from_library"]) == 0.5


@pytest.mark.parametrize("family", ["ihp-sg13g2", "gf180mcu"])
def test_cached_nand2_comparison_uses_selected_input_path(family):
    """Diagnostic cache: never pair an A arc with the worst B/A2 output path.

    This independently reconstructs a selected-input path from immutable
    published STA and ngspice evidence. It changes neither tolerance nor the
    historical RED comparison and is not an acceptance test.
    """
    root = (Path(__file__).resolve().parents[1] / "evidence" / "sta" /
            "runs" / "sta036f" / family)
    sta = json.loads((root / "sta.json").read_text())
    reference = json.loads((root / "reference.json").read_text())
    control = json.loads((root.parent.parent / "stab810" / "selected-path-controls.json").read_text())
    pin = "A" if family == "ihp-sg13g2" else "A1"
    other_pin = "B" if family == "ihp-sg13g2" else "A2"
    for input_edge in ("rise", "fall"):
        output_edge = "fall" if input_edge == "rise" else "rise"
        arc = next(item for item in sta["arc_delays"]
                   if item.get("cell") and item["from"] == f"nand2/4.{pin}"
                   and item["output_transition"] == output_edge)
        worst = next(item for item in sta["longest_paths"]
                     if item["endpoint"] == "y" and item["transition"] == output_edge)
        assert any(item["from"] == f"nand2/4.{other_pin}" for item in worst["arcs"])
        measured = reference["references"][input_edge]
        path_delay = (arc["delay_s"] + measured["input_rc_delay_s"]
                      + measured["output_rc_delay_s"])
        tolerance = max(5e-12, 0.1 * abs(measured["path_delay_s"]))
        if family == "ihp-sg13g2":
            assert abs(path_delay - measured["path_delay_s"]) <= tolerance
        else:
            assert abs(path_delay - measured["path_delay_s"]) > tolerance
        expected = control["families"][family]["transitions"][input_edge]
        assert expected["metrics"]["path_delay_s"]["candidate_s"] == path_delay
        assert expected["historical_worst_path"]["historical_path_metric"]["candidate"] != path_delay
        assert not expected["metrics"]["output_slew_s"]["within_unchanged_tolerance"]
        expected_delay_pass = family == "ihp-sg13g2"
        for metric in ("cell_delay_s", "path_delay_s"):
            assert expected["metrics"][metric]["within_unchanged_tolerance"] is expected_delay_pass


def _load_sta036f_probe():
    """Load the generator with its own arguments, not pytest's argv."""
    import importlib.util
    import sys
    import tempfile

    path = (DESIGN_ROOT.parent / "evidence" / "sta" / "runs" /
            "sta036f" / "probe.py")
    spec = importlib.util.spec_from_file_location("sta036f_deck_regression", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # probe.py creates its output directory during import but executes an
    # action only under __main__. Supply an isolated directory and restore
    # pytest's argv even if importing fails.
    with tempfile.TemporaryDirectory(prefix="sta036f-import-") as root:
        previous_argv = sys.argv[:]
        sys.argv = [str(path), root, "test-import"]
        try:
            spec.loader.exec_module(module)
        finally:
            sys.argv = previous_argv
    return module


def test_sta036f_deck_binds_extracted_logical_top_ports(tmp_path):
    """External RC attaches to logical ports, independently of child pin names."""
    probe = _load_sta036f_probe()
    family = "ihp-sg13g2"
    design = json.loads((DESIGN_ROOT / "nand2" / "v2" /
                         f"{family}.json").read_text())
    # Tiny, topology-independent RC: one distinct terminal node per signal.
    rc = {"nets": [
        {"name": "a", "root": "port", "nodes": [
            {"id": "port", "capacitance_farad": 0.0}],
         "edges": [], "terminals": {"PIN/a": "port", "nand2/4/A": "port"}},
        {"name": "b", "root": "port", "nodes": [
            {"id": "port", "capacitance_farad": 0.0}],
         "edges": [], "terminals": {"PIN/b": "port", "nand2/4/B": "port"}},
        {"name": "y", "root": "port", "nodes": [
            {"id": "port", "capacitance_farad": 0.0}],
         "edges": [], "terminals": {
             "PIN/y": "port", "nand2/4/Y": "port"}},
    ], "coupling_capacitances": []}
    meta = {"family": family, "top": "nand2", "vdd": 1.2,
            "input_slew_s": 20e-12, "derate": 1.0,
            "selected_input": "a", "selected_output": "y",
            "output_loads_f": {"y": 1e-15}, "cell_id": "nand2/4",
            "pin_map": {"a": "A", "b": "B", "out": "Y"}}
    (tmp_path / "extracted.spice").write_text(
        ".subckt nand2 VSS VDD y b a\n.ends nand2\n")
    probe.make_deck(tmp_path, meta, rc, design)

    assert meta["ports"] == ["VSS", "VDD", "y", "b", "a"]
    assert meta["binding"] == {
        "VSS": "vss", "VDD": "vdd", "a": "n0", "b": "n1", "y": "n2"}
    assert not set(meta["binding"]) & {"A", "B", "Y"}
    deck = (tmp_path / "reference.cir").read_text()
    assert "VIN n0 0 PWL(" in deck
    assert "VSTATIC_b n1 0 1.2" in deck
    assert "XDUT vss vdd n2 n1 n0 nand2" in deck
    assert "CLOAD_y n2 0 1.0000000000000001e-15" in deck
    assert meta["observed_nodes"] == {
        "a": "n0", "i": "n0", "zn": "n2", "y": "n2"}


def test_sta036f_deck_keeps_physical_port_compatibility(tmp_path):
    """Older physical top names remain aliases of the same logical RC nodes."""
    probe = _load_sta036f_probe()
    family = "gf180mcu"
    design = json.loads((DESIGN_ROOT / "nand2" / "v2" /
                         f"{family}.json").read_text())
    cell_id = design["cells"][0]["id"]
    pin_map = design["cells"][0]["physical"]["pin_map"]
    rc = {"nets": [
        {"name": name, "root": "port", "nodes": [
            {"id": "port", "capacitance_farad": 0.0}], "edges": [],
         "terminals": {f"PIN/{name}": "port",
                       f"{cell_id}/{pin_map[logical]}": "port"}}
        for name, logical in (("a", "a"), ("b", "b"), ("y", "out"))],
        "coupling_capacitances": []}
    meta = {"family": family, "top": "nand2", "vdd": 1.8,
            "input_slew_s": 20e-12, "derate": 1.0,
            "selected_input": "a", "selected_output": "y",
            "output_loads_f": {"y": 1e-15}, "cell_id": cell_id,
            "pin_map": pin_map}
    (tmp_path / "extracted.spice").write_text(
        ".subckt nand2 VSS VDD VNW VPW ZN A2 A1\n.ends nand2\n")
    probe.make_deck(tmp_path, meta, rc, design)

    assert meta["binding"] == {
        "VSS": "vss", "VDD": "vdd", "VNW": "vnw", "VPW": "vpw",
        "A1": "n0", "A2": "n1", "ZN": "n2"}
    deck = (tmp_path / "reference.cir").read_text()
    assert "XDUT vss vdd vnw vpw n2 n1 n0 nand2" in deck
    assert "CLOAD_y n2 0 1.0000000000000001e-15" in deck


def test_sta036f_gf180_candidate_is_exact_table_domain_lookup(gf_library):
    """The GF180 probe supplies table-domain slew; do not derate it twice.

    Hand interpolation at the first input-slew row uses only the first two
    load columns.  The external 1 fF load and extracted ground/coupling caps
    give 1.5575074001096546 fF, so the load fraction is exactly
    0.0005575074001096546 / 0.0013.  These are the selected A1 arcs from the
    real full probe; the separate A2 max-arrival arcs must not be substituted.
    """
    cell = "gf180mcu_fd_sc_mcu7t5v0__nand2_1"
    arc = next(item for item in gf_library.arcs[(cell, "ZN")]
               if item.related_pin == "A1" and not item.conditional)
    load_f = 1.5575074001096546e-15
    load_fraction = ((load_f / gf_library.capacitance_unit_f - 0.001) /
                     (0.0023 - 0.001))
    expected_ps = {}
    for name in ("cell_fall", "cell_rise", "fall_transition", "rise_transition"):
        table = arc.delay.get(name) or arc.transition[name]
        row = table.values[0]
        hand_value = row[0] + (row[1] - row[0]) * load_fraction
        lookup = gf_library.table_seconds(table, 20e-12, load_f)
        assert table.index_1[0] == 0.02
        assert lookup.extrapolated == ()
        assert lookup.value * 1e12 == pytest.approx(hand_value * 1000, rel=2e-15)
        expected_ps[name] = hand_value * 1000
    assert expected_ps == pytest.approx({
        "cell_fall": 177.19479981811758,
        "cell_rise": 241.7420034348096,
        "fall_transition": 223.91550709697223,
        "rise_transition": 319.16565509916534,
    }, rel=2e-13)
    assert gf_library.output_slew_s(expected_ps["fall_transition"] * 1e-12) * 1e12 == pytest.approx(111.95775354848611)
    assert gf_library.output_slew_s(expected_ps["rise_transition"] * 1e-12) * 1e12 == pytest.approx(159.58282754958267)



@pytest.mark.slow
def test_sta036f_ihp_source_threshold_control_does_not_fit_30_70_references(tmp_path):
    """Run the real probe, retaining RED while checking Liberty thresholds.

    IHP is characterized at 20--80%, unlike this historical probe's 30--70%
    measurement.  The control measures the same generated waveform at both
    threshold pairs.  It does not rewrite references or relax the 5 ps bound.
    """
    import importlib.util
    import os
    import subprocess
    import sys
    import tempfile

    package = DESIGN_ROOT.parent
    path = package / "evidence" / "sta" / "runs" / "sta036f" / "probe.py"
    env = dict(os.environ, PYTHONPATH=str(package / "src"), PDK_ROOT="/opt/pdks",
               PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run(
        [sys.executable, str(path), str(tmp_path), "sta081e-threshold-control",
         "all", "ihp-sg13g2"], cwd=package, env=env, text=True,
        capture_output=True, timeout=180)
    assert result.returncode == 0, result.stdout + result.stderr
    work = tmp_path / "ihp-sg13g2"
    comparison = json.loads((work / "comparison.json").read_text())
    assert comparison["candidate_valid"] and comparison["oracle_valid"]
    assert not comparison["agree"]
    assert [(transition, metric) for transition, details in comparison["details"].items()
            for metric, item in details["metrics"].items() if not item["pass"]] == [
                ("fall", "output_slew_s"), ("rise", "output_slew_s")]

    spec = importlib.util.spec_from_file_location("sta036f_threshold_control", path)
    assert spec is not None and spec.loader is not None
    with tempfile.TemporaryDirectory(prefix="sta036f-threshold-import-") as root:
        sys.argv = [str(path), root, "threshold-control", "none"]
        probe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(probe)

    meta = json.loads((work / "meta.json").read_text())
    reference = json.loads((work / "reference.json").read_text())
    rows = []
    for line in (work / "wave.dat").read_text().splitlines():
        try:
            values = tuple(float(value) for value in line.split())
        except ValueError:
            continue
        if len(values) == 5 and all(math.isfinite(value) for value in values):
            rows.append(values)
    assert len(rows) > 100
    # Current source preserves the extractor's rail coupling instead of
    # rewriting rail endpoints to null.  This changes the actual transient,
    # so bind both the input and measured outputs, not merely the waveform SHA.
    assert hashlib.sha256((work / "wave.dat").read_bytes()).hexdigest() == (
        "c983c6d0666769aaa5891d364dfbf9578ff430048e953db99cb119dd3fb954c0")
    aligned = json.loads((work / "aligned-rc.json").read_text())
    coupling = aligned["coupling_capacitances"]
    assert len(coupling) == 13
    assert sum(item["from_net"] == "VDD" and item["to_net"] == "VSS"
               for item in coupling) == 1
    assert sum("source_reference" in item for item in coupling) == 0
    assert aligned["alignment"] == {"excluded_supply_nets": ["VDD", "VSS"]}
    # d9abf72440 deduplicates repeated traversal vertices and 74ead1f4a0
    # orients physical RC edges from their roots.  The measured transient is
    # unchanged; bind only the aligned-RC provenance to that corrected tree.
    assert hashlib.sha256((work / "aligned-rc.json").read_bytes()).hexdigest() == (
        "db437c8ed6d68f7b939f587a7f2483a40d6b0620630269109b6f60455326cb8e")
    expected = {
        "rise": (12.385898842698566, 19.402052423370606, 20.914665986300374),
        "fall": (9.206580149069607, 15.105748401065307, 15.750166913392077),
    }
    for transition, start in (("rise", meta["rise_s"][0]),
                              ("fall", meta["fall_s"][0])):
        lo, hi = start - 20e-12, start + 800e-12
        crossings = {
            pct: probe.cross(rows, 4, meta["vdd"] * pct / 100, lo + 1e-12, hi)
            for pct in (20, 30, 70, 80)
        }
        slew30_70 = abs(crossings[70] - crossings[30]) * 1e12
        source_slew = abs(crossings[80] - crossings[20]) * 1e12
        old_reference = reference["references"][transition]["output_slew_s"] * 1e12
        out_edge = "fall" if transition == "rise" else "rise"
        cell_arc = next(
            arc for arc in json.loads((work / "sta.json").read_text())["arc_delays"]
            if arc.get("from") == "nand2/4.A" and arc.get("to") == "nand2/4.Y"
            and arc["output_transition"] == out_edge and not arc["conditional"])
        candidate = cell_arc["output_slew_s"] * 1e12
        expected_30_70, expected_source, expected_candidate = expected[transition]
        assert old_reference == pytest.approx(expected_30_70, rel=1e-13)
        assert slew30_70 == pytest.approx(expected_30_70, rel=1e-13)
        assert source_slew == pytest.approx(expected_source, rel=1e-13)
        assert candidate == pytest.approx(expected_candidate, rel=1e-13)
        assert abs(candidate - source_slew) * 1e-12 < 5e-12
        assert abs(candidate - slew30_70) * 1e-12 > 5e-12


def test_gf180_nand2_characterization_control_is_source_derived(gf_library) -> None:
    """Pin the Liberty-domain control independently of the ngspice residual.

    The selected A1->ZN arc is on the first row and column of every installed
    table: 20 ps input transition and 1 fF load.  Thus no interpolation or
    fitted factor enters these expectations.  GF180's source header declares
    30/70 slew thresholds and a 0.5 slew derate; only the reported physical
    output slew, not the table lookup coordinate, receives that conversion.
    """
    from dataclasses import replace

    cell = "gf180mcu_fd_sc_mcu7t5v0__nand2_1"
    arcs = [arc for arc in gf_library.arcs[(cell, "ZN")]
            if arc.related_pin == "A1" and not arc.conditional]
    assert len(arcs) == 1
    arc = arcs[0]
    assert gf_library.time_unit_s == 1e-9
    assert gf_library.capacitance_unit_f == 1e-12
    assert gf_library.thresholds["slew_lower_threshold_pct_rise"] == 30.0
    assert gf_library.thresholds["slew_upper_threshold_pct_rise"] == 70.0
    assert gf_library.thresholds["slew_lower_threshold_pct_fall"] == 30.0
    assert gf_library.thresholds["slew_upper_threshold_pct_fall"] == 70.0
    assert float(gf_library.thresholds["slew_derate_from_library"]) == 0.5

    # Decimal source entries are in ns.  Expected values below are simply
    # entry * 1000 ps, and transition expectations additionally use derate .5.
    expected = {
        "cell_fall": (arc.delay["cell_fall"], 163.3, None),
        "cell_rise": (arc.delay["cell_rise"], 221.2, None),
        "fall_transition": (arc.transition["fall_transition"], 200.2, 100.1),
        "rise_transition": (arc.transition["rise_transition"], 284.3, 142.15),
    }
    for kind, (table, raw_ps, physical_ps) in expected.items():
        assert table.index_1[0] == 0.02
        assert table.index_2 is not None and table.index_2[0] == 0.001
        lookup = gf_library.table_seconds(table, 20e-12, 1e-15)
        assert lookup.extrapolated == ()
        assert lookup.value * 1e12 == pytest.approx(raw_ps, abs=1e-12)
        if physical_ps is not None:
            assert gf_library.output_slew_s(lookup.value) * 1e12 == pytest.approx(
                physical_ps, abs=1e-12)

    # A malformed/missing derate must never silently turn into unit derate.
    for invalid in (None, 0.0, -0.5, 1.01, math.nan, math.inf, "bad", True):
        thresholds = dict(gf_library.thresholds)
        thresholds["slew_derate_from_library"] = invalid
        broken = replace(gf_library, thresholds=thresholds)
        with pytest.raises(TimingError, match="slew_derate_from_library"):
            broken.output_slew_s(200.2e-12)




def test_sky130_native_parser_preserves_unit_cancelling_geometry():
    """Exact sta036f sky130-launcher-native-v4 geometry, without evaluation."""
    from pijl_silicon.sta.native import sky130_dimension, rewrite_sky130_extracted

    assert sky130_dimension("{ 0.65u/1u }", "w", 4) == "0.65"
    assert sky130_dimension("{ 0.15u/1u }", "l", 5) == "0.15"
    assert sky130_dimension("0.65u", "w", 4) == "0.65"
    assert sky130_dimension("0.15u", "l", 5) == "0.15"

    resolution = {"sky130_fd_pr__nfet_01v8": {"native_wrapper": True}}
    extracted = """.subckt tiny VGND VPWR Y A VNB VPB
XM0 Y A VGND VNB sky130_fd_pr__nfet_01v8 w={ 0.65u/1u } l={ 0.15u/1u } nf=1
.ends
"""
    lines, report = rewrite_sky130_extracted(extracted, resolution)
    assert lines[1] == (
        "XM0 Y A VGND VNB sky130_fd_pr__nfet_01v8 "
        "w=0.65 l=0.15 nf=1"
    )
    assert "0.65u" not in lines[1] and "0.15u" not in lines[1]
    assert report["devices"] == ["sky130_fd_pr__nfet_01v8"]


def test_sky130_native_parser_rejects_geometry_or_structure_mutations():
    from pijl_silicon.sta.native import rewrite_sky130_extracted, sky130_dimension

    for bad in ("{ 0.65u/2u }", "{ 0.65u/0u }", "{ 0.65u/1.0u }",
                "{ 0.65u/1e0u }", "{ 0.65/1u }",
                "{ 0.65n/1u }", "{ 0.65u/1n }", "{ 0.65u }",
                "{ 0.65u/1u } }", "{ { 0.65u/1u }", "0.65", "0.65m",
                "nan", "inf", "0u", "-0.65u", "0.65u*2", "0.65 u"):
        with pytest.raises(ValueError):
            sky130_dimension(bad, "w", 4)

    resolution = {"sky130_fd_pr__nfet_01v8": {"native_wrapper": True}}
    good = (".subckt tiny d g s b\n"
            "XM0 d g s b sky130_fd_pr__nfet_01v8 w={ 0.65u/1u } "
            "l={ 0.15u/1u }\n.ends tiny\n")
    bad_decks = (
        good.replace("w={ 0.65u/1u }", "w={ 0.65u/2u }"),
        good.replace("w={ 0.65u/1u }", "w=0.65u l=0.15u"),
        good.replace("w={ 0.65u/1u }", "w={ 0.65u/1u"),
        good.replace("l={ 0.15u/1u }", "l={ 0.15u/1u"),
        good.replace("w={ 0.65u/1u }", "w={ 0.65u/1u } l={ 0.15u/1u }"),
        good.replace("w={ 0.65u/1u }", "W={ 0.65u/1u } w={ 1u/1u }"),
        good.replace("sky130_fd_pr__nfet_01v8", "sky130_fd_pr__nfet_01v8_lvt"),
        good.replace("XM0", "X0"),
        good.replace(".ends tiny", ".ends other"),
        good.replace(".ends tiny", ""),
    )
    for bad in bad_decks:
        with pytest.raises(ValueError):
            rewrite_sky130_extracted(bad, resolution)


def test_frozen_native_v4_launcher_uses_parser_without_editing_evidence(tmp_path):
    """In-memory adapter replays the frozen launcher; no evidence is rewritten."""
    import importlib.util
    import sys

    from pijl_silicon.sta import native as product

    evidence = Path(__file__).parents[1] / "evidence/sta/runs/sta036f/sky130-launcher-native-v4"
    spec = importlib.util.spec_from_file_location("sta036f_native_v4_control", evidence / "probe.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    old_argv = sys.argv
    try:
        sys.argv = [str(evidence / "probe.py"), str(tmp_path), "control", "build"]
        spec.loader.exec_module(module)
    finally:
        sys.argv = old_argv
    # Exercise the actual frozen call graph with only its resolver symbol bound
    # to the product parser.  No source/evidence file is monkeypatched on disk.
    original = module.native.rewrite_sky130_extracted
    module.native.rewrite_sky130_extracted = product.rewrite_sky130_extracted
    try:
        extracted = """.subckt tiny VGND VPWR Y A VNB VPB
XM0 Y A VGND VNB sky130_fd_pr__nfet_01v8 w={ 0.65u/1u } l={ 0.15u/1u }
XM1 Y A VPWR VPB sky130_fd_pr__pfet_01v8_hvt w={ 1.0u/1u } l={ 0.15u/1u }
.ends
"""
        lines, report = module.native.rewrite_sky130_extracted(extracted)
        assert "w=0.65 l=0.15" in lines[1]
        assert "w=1.0 l=0.15" in lines[2]
        assert report["method"] == (
            "installed-native-wrappers; numeric scaled l/w; no copied bins; no ng_nomodcheck"
        )
        assert set(report["models"]) == {
            "sky130_fd_pr__nfet_01v8", "sky130_fd_pr__pfet_01v8_hvt"
        }
    finally:
        module.native.rewrite_sky130_extracted = original



def test_sky130_native_parser_replays_all_frozen_v2_model_controls(tmp_path):
    """Historical model checks are unchanged; only the product symbols differ."""
    import importlib.util

    from pijl_silicon.sta import native as product

    path = (Path(__file__).parents[1] /
            "evidence/sta/runs/sta036f/sky130-model-resolution-v2/probe_model.py")
    spec = importlib.util.spec_from_file_location("sta036f_model_controls", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.sky130_model_resolution = product.sky130_model_resolution
    module.rewrite_sky130_extracted = product.rewrite_sky130_extracted
    module.assert_balanced_subckts = product.assert_balanced_subckts
    result = module.controls(tmp_path)
    assert result["status"] == "pass"
    assert result["ng_nomodcheck"] is False
    assert len(result["negative_controls"]) == 10
    assert all(c["rejected"] for c in result["negative_controls"])
    assert result["positive"]["models"]["sky130_fd_pr__nfet_01v8"]["bin_count"] == 180
    assert result["positive"]["models"]["sky130_fd_pr__pfet_01v8_hvt"]["bin_count"] == 198


def test_nonforbidden_physical_slew_residuals_are_measurement_domain_errors() -> None:
    """Keep real-wave REDs intact; do not fit an STA correction to them.

    Installed IHP and sky130 Liberty both declare 20--80% slews, but the
    historical comparison measures ngspice at 30--70% and compares that value
    to the STA table-domain output.  Re-read the real frozen waveforms at the
    source thresholds.  This is a diagnostic, not a relabeling of either RED.
    """
    package = DESIGN_ROOT.parent
    expected = {
        "ihp-sg13g2": (
            package / "evidence/sta/runs/sta036f/ihp-liberty-source-v4/outputs/ihp-sg13g2",
            {"rise": (12.434304720473259, 19.477021936622577, 20.319964031981552),
             "fall": (9.234199095998992, 15.150528829953414, 19.032400996612687)}),
        "sky130": (
            package / "evidence/sta/runs/sta036f/sky130-liberty-thresholds-v3/outputs/sky130",
            {"rise": (3.5697902064358873, 5.651682418392635, 9.068741815450952),
             "fall": (7.746241918538208, 12.609646638624312, 16.837418804009168)}),
    }
    for family, (root, cases) in expected.items():
        comparison = json.loads((root / "comparison.json").read_text())
        meta = json.loads((root / "meta.json").read_text())
        assert comparison["candidate_valid"] and comparison["oracle_valid"]
        assert not comparison["agree"]
        assert comparison["errors"] == [
            next(message for message in comparison["errors"]
                 if message.startswith("fall.output_slew_s:")),
            next(message for message in comparison["errors"]
                 if message.startswith("rise.output_slew_s:")),
        ]
        thresholds = meta["liberty_measurement"]["thresholds"]
        assert thresholds["slew_lower_threshold_pct_rise"] == 20.0
        assert thresholds["slew_upper_threshold_pct_fall"] == 80.0
        rows = []
        for line in (root / "wave.dat").read_text().splitlines():
            try:
                values = tuple(float(value) for value in line.split())
            except ValueError:
                continue
            if len(values) == 5 and all(math.isfinite(value) for value in values):
                rows.append(values)
        assert len(rows) == 40020
        for transition, start in (("rise", meta["rise_s"][0]),
                                  ("fall", meta["fall_s"][0])):
            lo, hi = start - 20e-12, start + 800e-12
            crossings = {}
            for pct in (20, 30, 70, 80):
                level = meta["vdd"] * pct / 100
                matches = []
                for left, right in zip(rows, rows[1:]):
                    a, b = left[4], right[4]
                    if a != b and min(a, b) <= level <= max(a, b):
                        time = left[0] + (level - a) / (b - a) * (right[0] - left[0])
                        if lo + 1e-12 <= time <= hi:
                            matches.append(time)
                assert len(matches) == 1
                crossings[pct] = matches[0]
            reference_30_70 = abs(crossings[70] - crossings[30]) * 1e12
            reference_20_80 = abs(crossings[80] - crossings[20]) * 1e12
            candidate = comparison["details"][transition]["metrics"][
                "output_slew_s"]["candidate"] * 1e12
            old, source, table = cases[transition]
            assert (reference_30_70, reference_20_80, candidate) == pytest.approx(
                (old, source, table), rel=1e-12)
            assert abs(candidate - reference_30_70) > max(5.0, 0.1 * reference_30_70)
            assert abs(candidate - reference_20_80) <= max(5.0, 0.1 * reference_20_80)
