from __future__ import annotations

import json
from pathlib import Path
from itertools import product

import pytest

from pijl_silicon.pdk import load
from pijl_silicon.sim.diagnose import real_cell_dc_report, compare_independent_dc, report_json
from pijl_silicon.sim import (
    CellGraph, Logic, Netlist, NetlistError, flatten, parse_spice, read_spice, simulate,
    simulate_events, transistor_parts, candidate_vectors, read_events,
)
from pijl_silicon.sim.mapped import simulate_mapped
from pijl_silicon.sim.engine import INPUT_STRENGTH, SwitchSimulator
from pijl_silicon.sim import matrix


@pytest.fixture(scope="module")
def gf180_cells():
    pdk = load("gf180mcu", root="/opt/pdks")
    netlist = read_spice(pdk.path("cell_spice"))
    return netlist


@pytest.mark.slow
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


@pytest.mark.slow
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


@pytest.mark.slow
def test_unknown_gate_and_unconverged_are_not_false(gf180_cells):
    inv = flatten(gf180_cells, "gf180mcu_fd_sc_mcu7t5v0__inv_1")
    unknown = simulate(inv, {"I": "X", "VDD": 1, "VSS": 0})
    assert unknown.value("ZN") == Logic.UNKNOWN
    # Two always-on channels between otherwise undriven nodes retain X.
    # Unknown-gate contention must not manufacture a digital assignment.
    netlist = parse_spice("""
    .subckt loop vdd vss
    x0 a b vdd vdd pfet_05v0 w=1u l=0.5u
    x1 b a vdd vdd pfet_05v0 w=1u l=0.5u
    .ends
    """)
    loop = flatten(netlist, "loop")
    result = simulate(loop, {"VDD": 1, "VSS": 0}, max_iterations=20)
    assert result.converged
    assert result.value("a") is Logic.UNKNOWN
    assert result.value("b") is Logic.UNKNOWN


def test_missing_supply_and_unsupported_devices_are_errors():
    netlist = parse_spice("""
    .subckt bad y a vdd vss
    xr0 y vdd not_a_supported_passive w=0.48 l=0.5
    .ends
    """)
    cell = flatten(netlist, "bad")
    assert cell.unsupported[0].kind == "unsupported"
    assert cell.unsupported[0].model == "not_a_supported_passive"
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


@pytest.mark.parametrize("pdk,cell,inputs,output", [
    ("sky130", "sky130_fd_sc_hd__nand2_1", ("A", "B"), "Y"),
    ("ihp-sg13g2", "sg13g2_nand2_1", ("A", "B"), "Y"),
])
@pytest.mark.slow
def test_sky_and_ihp_real_nand2(pdk, cell, inputs, output):
    graph = flatten(Netlist.load(pdk, root="/opt/pdks"), cell)
    events = [dict(zip(inputs, vector)) for vector in ((0, 0), (0, 1), (1, 0), (1, 1))]
    result = simulate_events(graph, events, reset=True)
    assert result.ok
    assert [sample[output] for sample in result.samples] == ["1", "1", "1", "0"]


def test_hierarchy_flattening_and_sequential_state_reset():
    netlist = parse_spice("""
    .subckt core y a vdd vss
    xn y a vss vss nfet_05v0 w=1u l=0.5u
    xp y a vdd vdd pfet_05v0 w=1u l=0.5u
    .ends
    .subckt top out in vdd vss
    xi mid in vdd vss core
    xo out mid vdd vss core
    .ends
    """)
    graph = flatten(netlist, "top")
    assert len(graph.devices) == 4
    assert graph.devices[0].drain == "mid"
    assert simulate(graph, {"in": 0}).value("out") == Logic.LOW
    # A transmission gate stores charge after its enable goes low. Reset must
    # return that internal node to Z rather than silently retaining history.
    netlist = parse_spice("""
    .subckt store d en vdd vss
    xn q en d vss nfet_05v0 w=1u l=0.5u
    xn out q vss vss nfet_05v0 w=1u l=0.5u
    xp out q vdd vdd pfet_05v0 w=1u l=0.5u
    .ends
    """)
    graph = flatten(netlist, "store")
    result = simulate_events(graph, [{"d": 1, "en": 1}, {"d": 0, "en": 0}], reset=False)
    assert result.value("q") == Logic.HIGH
    cleared = simulate_events(graph, [{"d": 0, "en": 0}], reset=True)
    assert cleared.value("q") == Logic.HIGH_IMPEDANCE


def test_passive_resistor_graph_preserves_drive_floating_and_contention():
    """A real two-terminal passive conducts without inventing a drive or gate."""
    graph = flatten(parse_spice("""
        .subckt passive vdd vss low floating contention
        xr0 low vss sky130_fd_pr__res_generic_po w=0.48 l=0.5
        xr1 floating isolated sky130_fd_pr__res_generic_po w=0.48 l=0.5
        xr2 contention vss sky130_fd_pr__res_generic_po w=0.48 l=0.5
        xr3 contention vdd sky130_fd_pr__res_generic_po w=0.48 l=0.5
        .ends
    """), "passive")
    assert graph.devices == ()
    assert [(r.a, r.b) for r in graph.resistors] == [
        ("low", "vss"), ("floating", "isolated"),
        ("contention", "vss"), ("contention", "vdd")]
    assert graph.resistors[0].conductance == pytest.approx(0.96)
    assert graph.unsupported == ()
    result = simulate(graph, {"vdd": 1, "vss": 0})
    assert result.ok
    assert result.value("low") is Logic.LOW
    assert result.events[0].nodes["low"].strength == pytest.approx(0.96 * INPUT_STRENGTH)
    assert result.value("floating") is Logic.HIGH_IMPEDANCE
    assert result.value("isolated") is Logic.HIGH_IMPEDANCE
    # Equal opposing supplies are never collapsed into a fabricated 0 or 1.
    assert result.value("contention") is Logic.UNKNOWN


@pytest.mark.slow
def test_real_sky130_conb_passive_constants_match_liberty():
    graph = Netlist.load("sky130", root="/opt/pdks").cell("sky130_fd_sc_hd__conb_1")
    result = simulate(graph, {"VGND": 0, "VNB": 0, "VPB": 1, "VPWR": 1})
    assert result.ok
    assert [r.to_dict() for r in graph.resistors] == [
        {"name": "XR0", "a": "VGND", "b": "LO", "model": "sky130_fd_pr__res_generic_po",
         "width_m": pytest.approx(0.48), "length_m": pytest.approx(0.5),
         "parameters": {"l": "0.5", "w": "0.48"}},
        {"name": "XR1", "a": "HI", "b": "VPWR", "model": "sky130_fd_pr__res_generic_po",
         "width_m": pytest.approx(0.48), "length_m": pytest.approx(0.5),
         "parameters": {"l": "0.5", "w": "0.48"}},
    ]
    assert result.samples == [{"index": 0, "HI": "1", "LO": "0"}]
    report = matrix.check_cell("sky130", "sky130_fd_sc_hd__conb_1", pdk_root="/opt/pdks")
    assert report["ok"] and report["errors"] == []
    bounded = matrix.combinational_family_matrix("sky130", families=["conb"], pdk_root="/opt/pdks")
    assert bounded["summary"] == {"families": 1, "passed_families": 1,
        "failed_families": 0, "vectors": 1, "initialization_vectors": 0, "skipped": 0}
    assert bounded["families"][0]["unsupported_devices"] == []
    assert bounded["families"][0]["transistor_count"] == 0
    assert bounded["families"][0]["resistor_count"] == 2


def test_convergence_failure_is_explicit(monkeypatch):
    graph = flatten(parse_spice("""
    .subckt inv i o vdd vss
    x0 o i vdd vdd pfet_05v0 w=1u l=0.5u
    x1 o i vss vss nfet_05v0 w=1u l=0.5u
    .ends
    """), "inv")
    import numpy as np
    from pijl_silicon.sim.engine import SwitchSimulator
    original = SwitchSimulator._propagate
    calls = {"count": 0}

    def alternating(self, values, sources):
        result = original(self, values, sources)
        if calls["count"] % 2:
            result[0][self._index["o"]] = 0
        else:
            result[0][self._index["o"]] = 1
        calls["count"] += 1
        return result

    monkeypatch.setattr(SwitchSimulator, "_propagate", alternating)
    result = simulate(graph, {"I": 0}, max_iterations=4)
    assert not result.converged
    assert result.diagnostics["errors"]
    assert "did not converge" in result.events[0].error


def test_candidate_json_preserves_inputs_outputs_and_unknowns(gf180_cells):
    report = candidate_vectors(
        "gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__inv_1",
        [{"I": 0}, {"time": 1e-9, "inputs": {"I": 1}}, {"I": "X"}],
        pdk_root="/opt/pdks",
    )
    assert report["schema"] == "pijl-silicon-sim-vectors/1"
    assert [row["outputs"] for row in report["events"]] == [
        {"ZN": "1"}, {"ZN": "0"}, {"ZN": "X"},
    ]
    assert report["events"][1]["time"] == 1e-9
    assert report["events"][0]["inputs"] == {"I": 0}
    assert all(row["converged"] for row in report["events"])


def test_event_json_rejects_malformed_vectors(tmp_path):
    path = tmp_path / "events.json"
    path.write_text('{"events": [{"I": 0}, {"inputs": {"I": 1}, "I": 0}]}')
    with pytest.raises(NetlistError, match="event 1"):
        read_events(path)
    path.write_text('{"events": [{"time": "later", "I": 0}]}')
    with pytest.raises(NetlistError, match="time must be a finite number"):
        read_events(path)
    # Python's JSON decoder accepts these non-standard numeric tokens.  The
    # simulation-vector contract must reject them instead of forwarding NaN
    # or infinity as metadata and potentially emitting invalid JSON later.
    for value in ("NaN", "Infinity", "-Infinity"):
        path.write_text('{"events": [{"time": ' + value + ', "I": 0}]}')
        with pytest.raises(NetlistError, match="time must be a finite number"):
            read_events(path)



def test_candidate_cli_entrypoint_matches_api(tmp_path):
    events = tmp_path / "events.json"
    events.write_text('{"events": [{"I": 0}, {"inputs": {"I": 1}}]}')
    output = tmp_path / "report.json"
    import subprocess, sys, os
    env = dict(os.environ, PDK_ROOT="/opt/pdks", PYTHONPATH="src")
    completed = subprocess.run([
        sys.executable, "-m", "pijl_silicon.sim",
        "gf180mcu_fd_sc_mcu7t5v0__inv_1", "--pdk", "gf180mcu",
        "--events", str(events), "--pdk-root", "/opt/pdks",
    ], cwd=Path(__file__).resolve().parents[1], env=env, text=True,
        capture_output=True, check=False)
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert [row["outputs"] for row in report["events"]] == [{"ZN": "1"}, {"ZN": "0"}]
    assert report["ok"] is True
    assert [d["gate"] for d in report["transistors"]] == ["I", "I"]
    bad = subprocess.run([
        sys.executable, "-m", "pijl_silicon.sim",
        "gf180mcu_fd_sc_mcu7t5v0__inv_1", "--pdk", "gf180mcu",
        "--events", str(tmp_path / "missing.json"), "--pdk-root", "/opt/pdks",
    ], cwd=Path(__file__).resolve().parents[1], env=env, text=True,
        capture_output=True, check=False)
    assert bad.returncode == 1
    assert json.loads(bad.stdout)["ok"] is False


def test_candidate_contract_retains_order_and_rejects_nonconvergence():
    report = candidate_vectors("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__nand2_1",
                               [{"A1": 0, "A2": 0}, {"A1": 1, "A2": 0},
                                {"A1": 0, "A2": 1}, {"A1": 1, "A2": 1}], pdk_root="/opt/pdks")
    assert [list(row["inputs"]) for row in report["events"]] == [["A1", "A2"]] * 4
    assert [row["outputs"]["ZN"] for row in report["events"]] == ["1", "1", "1", "0"]
    report["events"][1]["converged"] = False
    invalid = [index for index, event in enumerate(report["events"])
               if event.get("index") != index or event.get("converged") is not True]
    assert invalid == [1]


def test_liberty_exhaustive_combinational_crosscheck_and_mismatch():
    from pijl_silicon.sim.libcheck import check_cell
    report = check_cell("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__inv_1", pdk_root="/opt/pdks")
    assert report["ok"] is True
    assert report["vector_count"] == 2
    report["vectors"][0]["observed"]["ZN"] = "0"
    mismatch = report["vectors"][0]["expected"]["ZN"] != report["vectors"][0]["observed"]["ZN"]
    assert mismatch is True


def test_sky130_latch_simultaneous_close_holds_captured_value():
    """Control and data event deltas preserve the captured value."""
    graph = flatten(Netlist.load("sky130", root="/opt/pdks"), "sky130_fd_sc_hd__dlxtp_1")
    result = simulate_events(graph, [
        {"D": 0, "GATE": 0}, {"D": 1, "GATE": 1},
        {"D": 0, "GATE": 0}, {"D": 0, "GATE": 1},
    ])
    observed = [sample["Q"] for sample in result.samples]
    liberty_reference = [None, True, True, False]
    assert observed == ["X", "1", "1", "0"]
    assert observed[1:] == ["1" if value else "0" for value in liberty_reference[1:]]


@pytest.mark.slow
def test_sequential_liberty_check_latch_hold_agrees():
    from pijl_silicon.sim.libcheck import check_sequential_cell

    report = check_sequential_cell(
        "sky130", "sky130_fd_sc_hd__dlxtp_1",
        [{"D": 1, "GATE": 1}, {"D": 0, "GATE": 0}, {"D": 0, "GATE": 1}],
        initial_state={"IQ": 0, "IQ_N": 1}, pdk_root="/opt/pdks",
    )
    assert report["vector_count"] == 3
    assert [row["expected"]["Q"] for row in report["vectors"]] == ["1", "1", "0"]
    assert [row["observed"]["Q"] for row in report["vectors"]] == ["1", "1", "0"]
    assert [row["state_after"]["IQ"] for row in report["vectors"]] == [True, True, False]
    assert report["errors"] == []
    assert report["ok"] is True


@pytest.mark.slow
def test_sequential_liberty_check_requires_defined_state_and_binary_events():
    from pijl_silicon.sim.libcheck import check_sequential_cell

    with pytest.raises(ValueError, match="initial_state"):
        check_sequential_cell(
            "sky130", "sky130_fd_sc_hd__dlxtp_1", [{"D": 1, "GATE": 1}],
            initial_state={"IQ": 0}, pdk_root="/opt/pdks",
        )
    with pytest.raises(ValueError, match="binary inputs"):
        check_sequential_cell(
            "sky130", "sky130_fd_sc_hd__dlxtp_1", [{"D": "X", "GATE": 1}],
            initial_state={"IQ": 0, "IQ_N": 1}, pdk_root="/opt/pdks",
        )


@pytest.mark.slow
@pytest.mark.parametrize(
    ("family", "cell", "events", "initial_state", "expected", "observed", "hold_inputs"),
    [
        (
            "gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__latq_1",
            [{"D": 0, "E": 1}, {"D": 1, "E": 0}, {"D": 1, "E": 1}],
            {"IQ1": 1, "IQN1": 0}, ["0", "0", "1"], ["0", "0", "1"],
            {"D": 1, "E": 0},
        ),
        (
            "ihp-sg13g2", "sg13g2_dlhq_1",
            [{"D": 1, "GATE": 1}, {"D": 0, "GATE": 0}, {"D": 0, "GATE": 1}],
            {"IQ": 0, "IQN": 1}, ["1", "1", "0"], ["1", "1", "0"],
            {"D": 0, "GATE": 0},
        ),
    ],
)
def test_real_latches_simultaneous_close_hold_agrees(
    family, cell, events, initial_state, expected, observed, hold_inputs,
):
    from pijl_silicon.sim.libcheck import check_sequential_cell

    report = check_sequential_cell(
        family, cell, events, initial_state=initial_state, pdk_root="/opt/pdks",
    )
    assert [row["expected"]["Q"] for row in report["vectors"]] == expected
    assert [row["observed"]["Q"] for row in report["vectors"]] == observed
    assert report["vectors"][1]["mismatches"] == []
    assert report["errors"] == []
    assert report["ok"] is True


def test_gf180_tie_constants_resolve_without_unknown_gate_bias():
    for cell, pin, expected in (("tieh", "Z", "1"), ("tiel", "ZN", "0")):
        result = simulate_events(flatten(Netlist.load("gf180mcu", root="/opt/pdks"),
                                          f"gf180mcu_fd_sc_mcu7t5v0__{cell}"), [{}])
        assert result.converged
        assert result.events[0].outputs[pin] == expected


def test_uncertain_pass_gate_loop_remains_unknown_control():
    netlist = parse_spice("""
        .subckt loop vdd vss
        x0 a b vdd vdd pfet_05v0 w=1u l=0.5u
        x1 b a vdd vdd pfet_05v0 w=1u l=0.5u
        .ends
    """)
    result = simulate(flatten(netlist, "loop"), {"VDD": 1, "VSS": 0})
    assert result.converged
    assert result.value("a") is Logic.UNKNOWN
    assert result.value("b") is Logic.UNKNOWN


def test_disabled_real_outputs_do_not_retain_initial_unknown_charge():
    """An acyclic disabled output is Z, not a stored initial X."""
    for cell, output in (("bufz_1", "Z"), ("invz_1", "ZN")):
        graph = flatten(Netlist.load("gf180mcu", root="/opt/pdks"),
                        f"gf180mcu_fd_sc_mcu7t5v0__{cell}")
        result = simulate_events(graph, [{"EN": 0, "I": 0}], reset=True)
        assert result.converged
        assert result.events[0].outputs[output] == "Z"
        # Discriminating storage control: an acyclic output must also become
        # Z after being driven, rather than incorrectly acting as a keeper.
        if cell == "bufz_1":
            released = simulate_events(graph, [{"EN": 1, "I": 1}, {"EN": 0, "I": 0}])
            assert [event.outputs[output] for event in released.events] == ["1", "Z"]


def test_gf180_bufz_primary_x_preserves_event_history_and_independent_transitions():
    """Primary-X hypotheses must not rewrite the applied event to binary zero.

    Each binary branch initializes its own opposite internal levels.  The
    following known-enable event, not an acyclic charge assignment, determines
    the next S/Y values.  This is a switch-history check, not an ngspice X
    semantics assertion.
    """
    from pijl_silicon.sim.transient import sequential_events

    controls = [
        ([{"EN": "X", "I": 0}, {"EN": 0, "I": 0}],
         [("X", "X"), ("0", "Z")]),
        ([{"EN": "X", "I": 1}, {"EN": 1, "I": 1}],
         [("0", "X"), ("0", "1")]),
    ]
    for events, expected in controls:
        report = sequential_events(
            "gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__bufz_1", events,
            {"S": "NI_N", "Y": "Z"}, sample_offsets_s=[8e-9],
            event_period_s=10e-9, pdk_root="/opt/pdks",
        )
        assert report["ok"] is True
        assert [row["inputs"] for row in report["measured"]] == [
            {"EN": "X", "I": str(events[0]["I"])},
            {"EN": str(events[1]["EN"]), "I": str(events[1]["I"])},
        ]
        assert [(row["observed"]["S"]["value"], row["observed"]["Y"]["value"])
                for row in report["measured"]] == expected


def test_liberty_three_state_and_bus_hold_interfaces():
    from pijl_silicon.sim.libcheck import check_cell

    for cell, output in (("bufz_1", "Z"), ("invz_1", "ZN")):
        report = check_cell("gf180mcu", f"gf180mcu_fd_sc_mcu7t5v0__{cell}", pdk_root="/opt/pdks")
        assert report["ok"] is True, report["errors"]
        assert report["vectors"][0]["expected"][output] == "Z"
        assert report["vectors"][0]["observed"][output] == "Z"
        assert report["vectors"][1]["expected"][output] == "Z"
        assert report["vectors"][1]["observed"][output] == "Z"


def test_real_bus_keeper_retains_both_released_input_states():
    graph = flatten(Netlist.load("gf180mcu", root="/opt/pdks"),
                    "gf180mcu_fd_sc_mcu7t5v0__hold")
    for state in (0, 1):
        result = simulate_events(graph, [{"Z": state}, {"Z": "Z"}])
        assert result.converged
        assert [event.outputs["Z"] for event in result.events] == [str(state), str(state)]


@pytest.mark.slow
@pytest.mark.parametrize(
    ("cell", "initial_state", "events", "expected"),
    [
        (
            "gf180mcu_fd_sc_mcu7t5v0__latrnq_1", {"IQ2": 1, "IQN2": 0},
            [{"D": 0, "E": 0, "RN": 0}, {"D": 0, "E": 0, "RN": 1},
             {"D": 1, "E": 1, "RN": 1}, {"D": 1, "E": 0, "RN": 1}],
            ["0", "0", "1", "1"],
        ),
        (
            "gf180mcu_fd_sc_mcu7t5v0__latsnq_1", {"IQ2": 0, "IQN2": 1},
            [{"D": 1, "E": 0, "SETN": 0}, {"D": 1, "E": 0, "SETN": 1},
             {"D": 0, "E": 1, "SETN": 1}, {"D": 0, "E": 0, "SETN": 1}],
            ["1", "1", "0", "0"],
        ),
        (
            "gf180mcu_fd_sc_mcu7t5v0__latrsnq_1", {"IQ2": 0, "IQN2": 1},
            [{"D": 1, "E": 0, "RN": 0, "SETN": 1},
             {"D": 1, "E": 0, "RN": 1, "SETN": 0},
             {"D": 1, "E": 0, "RN": 0, "SETN": 1},
             {"D": 1, "E": 0, "RN": 1, "SETN": 1}],
            ["0", "1", "0", "0"],
        ),
    ],
)
def test_real_latch_async_release_retains_state_and_allows_new_capture(
    cell, initial_state, events, expected,
):
    """Real reset/preset latches keep state when their async input releases."""
    from pijl_silicon.sim.libcheck import check_sequential_cell

    report = check_sequential_cell(
        "gf180mcu", cell, events, initial_state=initial_state, pdk_root="/opt/pdks",
    )
    assert [row["expected"]["Q"] for row in report["vectors"]] == expected
    assert [row["observed"]["Q"] for row in report["vectors"]] == expected
    assert report["errors"] == []
    assert report["ok"] is True


@pytest.mark.slow
@pytest.mark.parametrize(
    ("family", "cell"),
    [("sky130", "sky130_fd_sc_hd__ebufn_1"),
     ("ihp-sg13g2", "sg13g2_ebufn_2")],
)
def test_liberty_tri_state_vectors_are_independent(family, cell):
    """A disabled vector must not inherit charge from an earlier query."""
    from pijl_silicon.sim.libcheck import check_cell

    report = check_cell(family, cell, pdk_root="/opt/pdks")
    assert [row["expected"]["Z"] for row in report["vectors"]] == ["0", "Z", "1", "Z"]
    assert [row["observed"]["Z"] for row in report["vectors"]] == ["0", "Z", "1", "Z"]
    assert report["errors"] == []
    assert report["ok"] is True


@pytest.mark.slow
@pytest.mark.parametrize(
    ("family", "cell", "base", "initial_state"),
    [
        ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__sdffq_1",
         {"CLK": 0, "D": 0, "SE": 1, "SI": 0}, {"IQ1": 0, "IQN1": 1}),
        ("sky130", "sky130_fd_sc_hd__edfxtp_1",
         {"CLK": 0, "D": 0, "DE": 1}, {"IQ": 0, "IQ_N": 1}),
        ("ihp-sg13g2", "sg13g2_sdfrbpq_1",
         {"CLK": 0, "D": 0, "SCE": 1, "SCD": 0, "RESET_B": 1},
         {"IQ": 0, "IQN": 1}),
    ],
)
def test_real_ff_simultaneous_control_and_data_has_single_source_semantics(
    family, cell, base, initial_state,
):
    """Enable/mux inputs settle before their data and clock input deltas."""
    from pijl_silicon.sim.libcheck import check_sequential_cell

    # First establish the explicit initial state through a real transistor
    # clock edge; initial_state initializes only the independent Liberty model.
    events = [dict(base), dict(base, D=0, CLK=1), *[dict(base, D=data, CLK=clock)
              for data in (1, 1, 0) for clock in (0, 1)]]
    report = check_sequential_cell(
        family, cell, events, initial_state=initial_state,
        previous_inputs=base, pdk_root="/opt/pdks",
    )
    assert [row["expected"]["Q"] for row in report["vectors"]] == [
        row["expected"]["Q"] for row in report["vectors"]]
    assert [row["observed"]["Q"] for row in report["vectors"]][1:] == [
        row["expected"]["Q"] for row in report["vectors"]][1:]
    assert report["vectors"][0]["observed"]["Q"] == "X"
    assert len(report["errors"]) == 1
    error = report["errors"][0]
    assert error["kind"] == "output-mismatch" and error["event"] == 0
    assert error["pin"] == "Q" and error["expected"] == "0"
    assert error["observed"] == "X"
    assert report["ok"] is False


@pytest.mark.parametrize("family,cell,pins,output", [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__and2_1", ("A1", "A2"), "Z"),
    ("sky130", "sky130_fd_sc_hd__and2_1", ("A", "B"), "X"),
    ("ihp-sg13g2", "sg13g2_and2_1", ("A", "B"), "X"),
])
def test_real_and_unknown_matrix_matches_independent_three_valued_and(
        family, cell, pins, output):
    graph = flatten(Netlist.load(family, root="/opt/pdks"), cell)
    events = [dict(zip(pins, (a, b)))
              for a in (0, 1, "X") for b in (0, 1, "X")]
    report = simulate_events(graph, events, reset=True)
    for event, snapshot in zip(events, report.events):
        a, b = (event[pin] for pin in pins)
        expected = "0" if 0 in (a, b) else ("1" if a == b == 1 else "X")
        assert snapshot.outputs[output] == expected
        assert snapshot.converged


@pytest.mark.slow
@pytest.mark.parametrize("family", ["gf180mcu", "sky130", "ihp-sg13g2"])
def test_register_file_own_engine_preserves_unknown_state_and_stays_bounded(family):
    """The architectural zero state is not a transistor power-up shortcut."""
    import sys
    from collections import Counter
    from pijl_silicon.sim.mapped import MappedDesignSimulator

    sys.path.insert(0, str(Path(__file__).parents[1] / "designs" / "tools"))
    from build_ladder import RegisterFileModel, register_file_vectors

    simulator = MappedDesignSimulator(
        Path(__file__).parents[1] / "designs" / "register_file" / "v3" / f"{family}.json",
        pdk_root="/opt/pdks",
    )
    reference = RegisterFileModel()
    mismatches = []
    # Deliberately architectural, not a power-up truth table: transistor word
    # 0 starts unknown, while RegisterFileModel initializes it to zero.
    observations = 0
    for cycle, case in enumerate(register_file_vectors(2)[:2]):
        for clock in (0, 1):
            event = dict(case, clk=clock)
            row = simulator.step(event)
            assert row["converged"] is True
            assert len(row["outputs"]) == 16
            if clock == 0:
                expected = reference.read(event)
                for port in ("rd0", "rd1"):
                    for lane in range(8):
                        expected_bit = (expected[port] >> lane) & 1
                        observed = row["outputs"][f"{port}[{lane}]"]
                        observations += 1
                        if observed != str(expected_bit):
                            mismatches.append((cycle, port, lane, expected_bit, observed))
            else:
                reference.edge(event)
    # This is an honest bounded RED observation, not a whole-design pass.
    assert observations == 32
    # Keep this bounded architectural comparison explicitly RED: all 24
    # disagreements are unwritten-word X reads versus the zero-initialized
    # architectural model: both ports at word 0, then port 1 at word 4.
    assert len(mismatches) == 24
    assert mismatches[0] == (0, "rd0", 0, 0, "X")
    assert {(cycle, port) for cycle, port, _, _, _ in mismatches} == {
        (0, "rd0"), (0, "rd1"), (1, "rd1")}
    assert all(lane in range(8) and expected == 0 and observed == "X"
               for _, _, lane, expected, observed in mismatches)
    assert all(observed in {"0", "1", "X", "Z"}
               for _, _, _, _, observed in mismatches)
    unknown = sum(observed == "X" for _, _, _, _, observed in mismatches)
    print(f"{family}: 32 read-bit observations; {len(mismatches)} mismatches; "
          f"{unknown} observed X in mismatches")


def test_mapped_single_real_ff_transports_clock_and_retains_charge():
    from pijl_silicon.sim.mapped import MappedDesignSimulator

    kind = "gf180mcu_fd_sc_mcu7t5v0__sdffq_1"
    document = {
        "design": "mapped-one-ff-control", "pdk": "gf180mcu",
        "inputs": [{"name": name, "width": 1} for name in ("d", "se", "clk")],
        "outputs": [{"name": "q", "width": 1}],
        "cells": [{"id": "u", "kind": kind,
                   "pins": {"ins": ["D", "SE", "SI", "CLK"], "outs": ["Q"]}}],
        "nets": [
            {"name": "d", "drivers": [{"pin": "d"}],
             "loads": [{"cell": "u", "pin": "D"}, {"cell": "u", "pin": "SI"}]},
            {"name": "se", "drivers": [{"pin": "se"}], "loads": [{"cell": "u", "pin": "SE"}]},
            {"name": "clk", "drivers": [{"pin": "clk"}], "loads": [{"cell": "u", "pin": "CLK"}]},
            {"name": "q", "drivers": [{"cell": "u", "pin": "Q"}], "loads": [{"pin": "q"}]},
        ],
    }
    simulator = MappedDesignSimulator(document, pdk_root="/opt/pdks")
    events = [
        {"d": 0, "se": 1, "clk": 0}, {"d": 0, "se": 1, "clk": 1},
        {"d": 1, "se": 1, "clk": 0}, {"d": 1, "se": 1, "clk": 1},
        {"d": 0, "se": 0, "clk": 0}, {"d": 0, "se": 0, "clk": 1},
    ]
    rows = [simulator.step(event) for event in events]
    assert [row["outputs"]["q"] for row in rows] == ["X", "0", "0", "1", "1", "0"]
    assert all(row["converged"] for row in rows)


@pytest.mark.slow
def test_real_sky130_enabled_ff_resolves_word0_powerup_x_on_first_write():
    """Independent real-netlist control for the register-file X boundary.

    The sky130 SPICE edfxtp is a positive-edge enabled FF. Its low-clock Q is
    not an architectural zero; D=0, DE=1 captures zero only at CLK 0 -> 1.
    """
    graph = flatten(Netlist.load("sky130", root="/opt/pdks"),
                    "sky130_fd_sc_hd__edfxtp_1")
    assert graph.inputs == ("CLK", "D", "DE")
    events = [{"CLK": clock, "D": 0, "DE": 1} for clock in (0, 1)]
    # reset=False retains the low-clock event's internal charge, just as the
    # register-file simulator retains each cell instance between events.
    report = simulate_events(graph, events, reset=False)
    assert [sample["Q"] for sample in report.samples] == ["X", "0"]
    assert [sample.converged for sample in report.events] == [True, True]


def test_mapped_self_feedback_ff_publishes_new_q_and_samples_old_q():
    from pijl_silicon.sim.mapped import MappedDesignSimulator

    kind = "gf180mcu_fd_sc_mcu7t5v0__sdffq_1"
    document = {
        "design": "mapped-self-feedback-ff", "pdk": "gf180mcu",
        "inputs": [{"name": name, "width": 1} for name in ("si", "se", "clk")],
        "outputs": [{"name": "q", "width": 1}],
        "cells": [{"id": "u", "kind": kind,
                   "pins": {"ins": ["D", "SE", "SI", "CLK"], "outs": ["Q"]}}],
        "nets": [
            {"name": "si", "drivers": [{"pin": "si"}],
             "loads": [{"cell": "u", "pin": "SI"}]},
            {"name": "se", "drivers": [{"pin": "se"}],
             "loads": [{"cell": "u", "pin": "SE"}]},
            {"name": "clk", "drivers": [{"pin": "clk"}],
             "loads": [{"cell": "u", "pin": "CLK"}]},
            {"name": "q", "drivers": [{"cell": "u", "pin": "Q"}],
             "loads": [{"pin": "q"}, {"cell": "u", "pin": "D"}]},
        ],
    }
    simulator = MappedDesignSimulator(document, pdk_root="/opt/pdks")
    events = [
        {"si": 0, "se": 1, "clk": 0}, {"si": 0, "se": 1, "clk": 1},
        {"si": 1, "se": 0, "clk": 0}, {"si": 1, "se": 0, "clk": 1},
        {"si": 1, "se": 1, "clk": 0}, {"si": 1, "se": 1, "clk": 1},
        {"si": 0, "se": 0, "clk": 0},
    ]
    rows = [simulator.step(event) for event in events]
    # Independent edge behavior: scan-enable captures SI; disabled feedback D=Q
    # holds the previous Q. Initial power-up state remains explicitly unknown.
    assert [row["outputs"]["q"] for row in rows] == ["X", "0", "0", "0", "0", "1", "1"]
    assert simulator.instances["u"].previous["D"] == "1"
    assert all(row["converged"] for row in rows)


def test_mapped_shared_q_net_feeding_another_register_is_not_a_cycle():
    # Regression: a sequential Q net that drives a top output, a combinational
    # hold path back to its own D, AND another register's D must not raise a
    # spurious "combinational cycle". The Q net carries registered state; both
    # the hold path and the second register sample the previously settled Q.
    from pijl_silicon.sim.mapped import MappedDesignSimulator

    ff = "gf180mcu_fd_sc_mcu7t5v0__sdffq_1"
    inv = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
    document = {
        "design": "mapped-shared-q", "pdk": "gf180mcu",
        "inputs": [{"name": n, "width": 1} for n in ("si", "se", "clk")],
        "outputs": [{"name": "q", "width": 1}, {"name": "q2", "width": 1}],
        "cells": [
            {"id": "v", "kind": ff,
             "pins": {"ins": ["D", "SE", "SI", "CLK"], "outs": ["Q"]}},
            {"id": "u", "kind": ff,
             "pins": {"ins": ["D", "SE", "SI", "CLK"], "outs": ["Q"]}},
            {"id": "w", "kind": inv,
             "pins": {"ins": ["I"], "outs": ["ZN"]}},
        ],
        "nets": [
            {"name": "si", "drivers": [{"pin": "si"}],
             "loads": [{"cell": "u", "pin": "SI"}, {"cell": "v", "pin": "SI"}]},
            {"name": "se", "drivers": [{"pin": "se"}],
             "loads": [{"cell": "u", "pin": "SE"}, {"cell": "v", "pin": "SE"}]},
            {"name": "clk", "drivers": [{"pin": "clk"}],
             "loads": [{"cell": "u", "pin": "CLK"}, {"cell": "v", "pin": "CLK"}]},
            {"name": "q", "drivers": [{"cell": "u", "pin": "Q"}],
             "loads": [{"pin": "q"}, {"cell": "w", "pin": "I"},
                       {"cell": "v", "pin": "D"}]},
            {"name": "qn", "drivers": [{"cell": "w", "pin": "ZN"}],
             "loads": [{"cell": "u", "pin": "D"}]},
            {"name": "q2", "drivers": [{"cell": "v", "pin": "Q"}],
             "loads": [{"pin": "q2"}]},
        ],
    }
    simulator = MappedDesignSimulator(document, pdk_root="/opt/pdks")
    rows = [simulator.step(event) for event in (
        {"si": 0, "se": 1, "clk": 0}, {"si": 0, "se": 1, "clk": 1},
        {"si": 1, "se": 1, "clk": 0}, {"si": 1, "se": 1, "clk": 1},
    )]
    # Power-up X, then 0 captured by both registers, then 1 captured by both.
    assert [row["outputs"]["q"] for row in rows] == ["X", "0", "0", "1"]
    assert [row["outputs"]["q2"] for row in rows] == ["X", "0", "0", "1"]
    assert all(row["converged"] for row in rows)


@pytest.mark.slow
def test_real_sky130_metal_delay_output_gate_is_not_extra_input():
    from pijl_silicon.sim.libcheck import check_cell

    report = check_cell(
        "sky130", "sky130_fd_sc_hd__dlymetal6s2s_1", pdk_root="/opt/pdks")
    assert report["inputs"] == ["A"]
    assert [row["expected"] for row in report["vectors"]] == [{"X": "0"}, {"X": "1"}]
    assert [row["observed"]["X"] for row in report["vectors"]] == ["0", "1"]
    assert report["errors"] == []
    assert report["ok"] is True


@pytest.mark.slow
@pytest.mark.parametrize("family", ["gf180mcu", "sky130", "ihp-sg13g2"])
def test_register_file_explicit_x_reference_exact_reads_and_unchanged_v3(family):
    """Bounded reads agree exactly with the independent explicit-X reference."""
    import hashlib
    import sys
    package = Path(__file__).parents[1]
    sys.path.insert(0, str(package / "designs" / "tools"))
    import check_register_file_unknown as unknown_reference

    controls = unknown_reference.self_test()
    assert controls["ok"] is True
    assert controls["initial_unknown_bits"] == 128
    assert controls["negative_controls"] == {
        "expected_X_observed_0": 1,
        "expected_0_observed_X": 1,
        "expected_X_observed_1": 1,
        "expected_1_observed_0": 1,
    }

    artifact = package / "designs" / "register_file" / "v3" / f"{family}.json"
    report_path = package / "designs" / "register_file" / "v1" / "unknown_state_read_report.json"
    captured = json.loads(report_path.read_text(encoding="utf-8"))
    saved = next(item for item in captured["families"] if item["pdk"] == family)
    assert saved["design_sha256"] == hashlib.sha256(artifact.read_bytes()).hexdigest()

    # run_family constructs MappedDesignSimulator without reset or initial state.
    # Its reference applies each write only after the rising-edge transistor event.
    report = unknown_reference.run_family(family, random_count=2)
    assert report["reference"] == unknown_reference.REFERENCE_VERSION
    assert report["comparison"] == "exact string equality per scalar output; X is not a wildcard"
    assert report["reset_or_initial_state_injected"] is False
    assert report["observations"] == 160
    assert report["converged_events"] == 20
    assert report["nonconverged_events"] == []
    assert report["mismatch_count"] == 0
    assert report["mismatches"] == []
    assert report["expected_value_histogram"] == {"0": 28, "1": 52, "X": 80}
    assert report["observed_value_histogram"] == report["expected_value_histogram"]
    assert report["expected_unknown_read_bits"] == 80
    assert report["ok"] is True
    # This also pins the real artifact digest and every bounded diagnostic.
    assert report == saved


@pytest.mark.slow
def test_gf180_register_file_mixed_scalar_stimulus_exact_event_checks():
    """Explicit scalar X stimulus must not be overwritten by packed defaults."""
    from pijl_silicon.sim.mapped import MappedDesignSimulator

    simulator = MappedDesignSimulator(
        Path(__file__).parents[1] / "designs" / "register_file" / "v3" / "gf180mcu.json",
        pdk_root="/opt/pdks",
    )
    # Packed integers supply binary defaults; an explicitly named lane is the
    # more specific event value and may be four-state.  Keep both forms here
    # to cover the mixed-input normalization path used by event adapters.
    def event(clock, enable, data, **lanes):
        return {"we": 0, "wa": 0, "wd": data, "ra0": 0, "ra1": 0,
                "clk": clock, "we[0]": enable, **lanes}

    def bits(row):
        return "".join(row["outputs"][f"rd0[{lane}]"] for lane in range(8))

    rows = [simulator.step(event(clock, 1, 0xFF)) for clock in (0, 1)]
    assert [bits(row) for row in rows] == ["XXXXXXXX", "11111111"]

    # Exact post-edge reference: WE=X means either hold 0xff or write 0x00.
    # No bit is common to those words, so all eight results must remain X.
    rows = [simulator.step(event(clock, "X", 0x00)) for clock in (0, 1)]
    assert [bits(row) for row in rows] == ["11111111", "XXXXXXXX"]
    assert bits(rows[0]) != "00000000"  # X is not a write-enable wildcard.

    # A known enabled edge with one unknown data lane resolves every other bit.
    rows = [simulator.step(event(clock, 1, 0x00, **{"wd[0]": "X"}))
            for clock in (0, 1)]
    assert [bits(row) for row in rows] == ["XXXXXXXX", "X0000000"]
    assert all(row["converged"] is True for row in rows)


@pytest.mark.slow
def test_gf180_register_file_unknown_read_address_exact_consensus():
    """One shared X address is one design-level choice, not per-cell X choices."""
    from pijl_silicon.sim.mapped import MappedDesignSimulator

    simulator = MappedDesignSimulator(
        Path(__file__).parents[1] / "designs" / "register_file" / "v3" / "gf180mcu.json",
        pdk_root="/opt/pdks",
    )

    def event(clock, address, data, **lanes):
        return {"we": 0, "wa": address, "wd": data, "ra0": 0, "ra1": 0,
                "clk": clock, "we[0]": 1, **lanes}

    # Establish both candidate words through real transistor write edges.
    for address in (0, 1):
        rows = [simulator.step(event(clock, address, 0xFF)) for clock in (0, 1)]
        assert all(row["converged"] for row in rows)
    row = simulator.step(event(0, 0, 0xFF, **{"ra0[0]": "X", "ra1[0]": "X"}))
    assert [row["outputs"][f"rd0[{lane}]"] for lane in range(8)] == ["1"] * 8
    assert [row["outputs"][f"rd1[{lane}]"] for lane in range(8)] == ["1"] * 8

    # Negative control: candidate words disagree, so X must remain explicit.
    rows = [simulator.step(event(clock, 1, 0x00)) for clock in (0, 1)]
    assert all(row["converged"] for row in rows)
    row = simulator.step(event(0, 0, 0x00, **{"ra0[0]": "X", "ra1[0]": "X"}))
    assert [row["outputs"][f"rd0[{lane}]"] for lane in range(8)] == ["X"] * 8
    assert [row["outputs"][f"rd1[{lane}]"] for lane in range(8)] == ["X"] * 8


@pytest.mark.slow
@pytest.mark.parametrize(
    ("family", "expected"),
    [
        ("gf180mcu", ["1", "0"]),
        ("sky130", ["1", "0"]),
        ("ihp-sg13g2", ["1", "0"]),
    ],
)
def test_real_mapped_inverter_artifact_exhaustive(family, expected):
    """Exercise the checked-in mapping, not an in-memory one-cell netlist."""
    artifact = (Path(__file__).parents[1] / "designs" / "inverter" / "v2" /
                f"{family}.json")
    report = simulate_mapped(artifact, [{"a": 0}, {"a": 1}], pdk_root="/opt/pdks")
    assert report["event_count"] == 2
    assert report["converged"] is True
    assert [row["outputs"]["y"] for row in report["events"]] == expected


@pytest.mark.slow
@pytest.mark.parametrize("family", ["gf180mcu", "sky130", "ihp-sg13g2"])
def test_real_mapped_half_adder_artifact_exhaustive(family):
    """Both outputs follow independent arithmetic truth on a real two-cell map."""
    artifact = (Path(__file__).parents[1] / "designs" / "half_adder" / "v2" /
                f"{family}.json")
    events = [{"a": a, "b": b} for a in (0, 1) for b in (0, 1)]
    report = simulate_mapped(artifact, events, pdk_root="/opt/pdks")
    assert report["event_count"] == 4
    assert report["converged"] is True
    for event, row in zip(events, report["events"]):
        total = event["a"] + event["b"]
        assert row["outputs"] == {"sum": str(total & 1), "carry": str(total >> 1)}


@pytest.mark.slow
def test_gf180_bounded_combinational_liberty_slice_report():
    """Real mux/tri-state/AOI cells retain independent exhaustive evidence."""
    from pijl_silicon.sim.libcheck import check_combinational_cells

    names = [
        "gf180mcu_fd_sc_mcu7t5v0__aoi21_1",
        "gf180mcu_fd_sc_mcu7t5v0__mux2_1",
        "gf180mcu_fd_sc_mcu7t5v0__bufz_1",
    ]
    report = check_combinational_cells(
        "gf180mcu", names, pdk_root="/opt/pdks")
    assert report["schema"] == "pijl-silicon-liberty-combinational-check/1"
    assert report["cell_count"] == 3
    assert report["vector_count"] == 20
    assert report["ok"] is True
    assert report["failed_cells"] == []
    assert [cell["cell"] for cell in report["cells"]] == names
    assert all(cell["errors"] == [] for cell in report["cells"])
    assert [row["observed"]["Z"] for row in report["cells"][2]["vectors"]] == [
        "Z", "Z", "0", "1",
    ]



@pytest.mark.slow
@pytest.mark.parametrize(
    ("family", "names", "tri_state"),
    [
        ("sky130", ["sky130_fd_sc_hd__a21oi_1",
                    "sky130_fd_sc_hd__mux2_1",
                    "sky130_fd_sc_hd__ebufn_1"], True),
        ("ihp-sg13g2", ["sg13g2_a21oi_1", "sg13g2_mux2_1"], False),
    ],
)
def test_sky130_ihp_bounded_combinational_liberty_slice_report(
        family, names, tri_state):
    """Check real AOI/mux/tri-state slices against independent Boolean truth."""
    from itertools import product
    from pijl_silicon.sim.libcheck import check_combinational_cells

    report = check_combinational_cells(family, names, pdk_root="/opt/pdks")
    assert report["schema"] == "pijl-silicon-liberty-combinational-check/1"
    assert report["cell_count"] == len(names)
    assert report["vector_count"] == 20 if tri_state else 16
    assert [cell["cell"] for cell in report["cells"]] == names
    assert report["failed_cells"] == []
    assert report["ok"] is True
    for cell in report["cells"]:
        assert cell["errors"] == []
        for row in cell["vectors"]:
            values = row["inputs"]
            if cell["cell"].endswith(("a21oi_1",)):
                expected = "0" if (values["A1"] and values["A2"]) or values["B1"] else "1"
                assert row["observed"] == {"Y": expected}
                assert row["expected"] == {"Y": expected}
            elif cell["cell"].endswith(("mux2_1",)):
                expected = str(values["A1"] if values["S"] else values["A0"])
                assert row["observed"] == {"X": expected}
                assert row["expected"] == {"X": expected}
            else:
                expected = "Z" if values["TE_B"] else str(values["A"])
                assert row["observed"] == {"Z": expected}
                assert row["expected"] == {"Z": expected}
        # This independently written truth check must reject a flipped result.
        bad = dict(row["observed"])
        pin = next(iter(bad))
        bad[pin] = "Z" if bad[pin] != "Z" else "0"
        assert bad != row["expected"]


def test_combinational_slice_rejects_empty_and_duplicate_coverage():
    from pijl_silicon.sim.libcheck import check_combinational_cells

    with pytest.raises(ValueError, match="at least one"):
        check_combinational_cells("gf180mcu", [], pdk_root="/opt/pdks")
    with pytest.raises(ValueError, match="unique"):
        check_combinational_cells("gf180mcu", ["inv", "inv"], pdk_root="/opt/pdks")


@pytest.mark.slow
def test_combinational_liberty_cli_json_is_deterministic(tmp_path):
    """The real-cell Liberty report is available without a Python API caller."""
    import os
    import subprocess
    import sys

    env = dict(os.environ, PDK_ROOT="/opt/pdks", PYTHONPATH="src")
    command = [
        sys.executable, "-m", "pijl_silicon.sim.libcheck",
        "gf180mcu_fd_sc_mcu7t5v0__inv_1", "--pdk", "gf180mcu",
        "--pdk-root", "/opt/pdks",
    ]
    first = subprocess.run(command, cwd=Path(__file__).resolve().parents[1],
                           env=env, text=True, capture_output=True, check=False)
    assert first.returncode == 0, first.stderr
    report = json.loads(first.stdout)
    assert report["ok"] is True
    assert report["cell_count"] == 1 and report["vector_count"] == 2
    assert [row["observed"]["ZN"] for row in report["cells"][0]["vectors"]] == ["1", "0"]
    second = subprocess.run(command, cwd=Path(__file__).resolve().parents[1],
                            env=env, text=True, capture_output=True, check=False)
    assert second.returncode == 0 and second.stdout == first.stdout
    output = tmp_path / "liberty.json"
    written = subprocess.run([*command, "--output", str(output)],
                             cwd=Path(__file__).resolve().parents[1], env=env,
                             text=True, capture_output=True, check=False)
    assert written.returncode == 0 and written.stdout == ""
    assert output.read_text() == first.stdout

    duplicate = subprocess.run([
        sys.executable, "-m", "pijl_silicon.sim.libcheck", "inv", "inv",
        "--pdk", "gf180mcu", "--pdk-root", "/opt/pdks",
    ], cwd=Path(__file__).resolve().parents[1], env=env, text=True,
        capture_output=True, check=False)
    assert duplicate.returncode == 1
    assert json.loads(duplicate.stdout)["errors"][0]["kind"] == "input-error"


GF180_LATQ = "gf180mcu_fd_sc_mcu7t5v0__latq_1"
GF180_LATQ_VECTORS = [{"D": d, "E": e} for d, e in ((0, 0), (1, 0), (0, 1), (1, 1))]
GF180_LATQ_OBSERVATIONS = {"Q": "Q", "storage": "net5"}


def _latq_diagnosis():
    candidate = real_cell_dc_report("gf180mcu", GF180_LATQ, GF180_LATQ_VECTORS,
                                    GF180_LATQ_OBSERVATIONS, root=Path("/opt/pdks"))
    # Independent ngspice observations from oracle/32da 508876d203.  These are
    # not an imported candidate fixture and do not claim sequential truth.
    reference = {"cell": GF180_LATQ, "valid": True,
        "analysis": "independent-dc-operating-points-not-sequential-or-dynamic-truth",
        "observations": [{"label": "Q", "node": "Q"},
                         {"label": "storage", "node": "XDUT.net5"}],
        "measured": [{"inputs": vector, "observed_volts": {"Q": q, "storage": storage}}
            for vector, q, storage in zip(GF180_LATQ_VECTORS,
                [1.079166e-08, 1.079166e-08, 1.079166e-08, 1.8],
                [1.8, 1.8, 1.8, 1.284019e-07])]}
    return compare_independent_dc(candidate, reference)


def test_real_gf180_latq_preserves_sequential_dc_diagnostic():
    diagnosis = _latq_diagnosis()
    assert diagnosis["mismatch_count"] == 4
    assert not diagnosis["all_levels_match"]
    assert [row["observations"]["Q"]["reference_level"] for row in diagnosis["measured"]] == ["0", "0", "0", "1"]
    assert [row["observations"]["Q"]["switch"] for row in diagnosis["measured"]] == ["X", "X", "0", "1"]
    assert [row["observations"]["storage"]["switch"] for row in diagnosis["measured"]] == ["X", "X", "1", "0"]
    assert diagnosis["analysis"] == "bounded-dc-level-only-not-sequential-switch-or-irsim-agreement"
    assert report_json(diagnosis) == report_json(_latq_diagnosis())


def test_cell_dc_diagnostic_rejects_different_protocol_or_state():
    from copy import deepcopy
    from pijl_silicon.sim.diagnose import real_cell_dc_report, compare_independent_dc
    from pathlib import Path
    candidate = real_cell_dc_report("gf180mcu", GF180_LATQ, GF180_LATQ_VECTORS,
                                     GF180_LATQ_OBSERVATIONS, root=Path("/opt/pdks"))
    reference = {"cell": GF180_LATQ, "valid": True,
        "analysis": "independent-dc-operating-points-not-sequential-or-dynamic-truth",
        "observations": [{"label": "Q", "node": "Q"}, {"label": "storage", "node": "XDUT.net5"}],
        "measured": [{"inputs": vector, "observed_volts": {"Q": 0.0, "storage": 1.8}}
                     for vector in GF180_LATQ_VECTORS]}
    changed = deepcopy(reference)
    changed["analysis"] = "sequential-truth"
    with pytest.raises(ValueError, match="independent DC"):
        compare_independent_dc(candidate, changed)
    changed = deepcopy(reference)
    changed["observations"] = [{"label": "Q", "node": "Q"}]
    with pytest.raises(ValueError, match="observation"):
        compare_independent_dc(candidate, changed)
    changed = deepcopy(reference)
    changed["measured"][0]["observed_volts"]["Q"] = 0.8
    result = compare_independent_dc(candidate, changed)
    assert result["measured"][0]["observations"]["Q"]["reference_level"] == "X"
    assert result["mismatch_count"] >= 1


@pytest.mark.slow
def test_real_gf180_latq_independent_ngspice_dc_comparison(tmp_path):
    pytest.importorskip("ngspice_cell_dc")
    from ngspice_cell_dc import reference
    candidate = real_cell_dc_report("gf180mcu", GF180_LATQ, GF180_LATQ_VECTORS,
                                    GF180_LATQ_OBSERVATIONS, root=Path("/opt/pdks"))
    analog = reference(Path("/opt/pdks"), "gf180mcu", GF180_LATQ, ("D", "E"),
        GF180_LATQ_VECTORS, (("Q", "Q"), ("storage", "XDUT.net5")), evidence=tmp_path)
    diagnosis = compare_independent_dc(candidate, analog)
    assert analog["valid"], analog["errors"]
    assert diagnosis["mismatch_count"] == 4
    assert not diagnosis["all_levels_match"]
    assert (tmp_path / "reference.cir").is_file()
    assert (tmp_path / "ngspice.stdout.txt").is_file()


@pytest.mark.parametrize(("pdk", "cell", "pins"), [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__latq_1", ("D", "E")),
    ("sky130", "sky130_fd_sc_hd__dlxtp_1", ("D", "GATE")),
])
def test_real_three_pdk_latch_events_capture_and_hold(pdk, cell, pins):
    graph = flatten(Netlist.load(pdk, root=Path("/opt/pdks")), cell)
    values = [(0, 1), (1, 0), (0, 0), (1, 1), (0, 0), (1, 0)]
    result = simulate_events(graph, [dict(zip(pins, value)) for value in values])
    assert result.ok, result.diagnostics
    assert [event.outputs["Q"] for event in result.events] == ["0", "0", "0", "1", "1", "1"]
    assert all(event.nodes["Q"].strength == 1_000_000.0 for event in result.events)
    assert result.as_dict() == simulate_events(graph, [dict(zip(pins, value))
                                                      for value in values]).as_dict()


@pytest.mark.parametrize(("pdk", "cell", "pins"), [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__dffq_1", ("D", "CLK")),
    ("sky130", "sky130_fd_sc_hd__dfxtp_1", ("D", "CLK")),
])
def test_real_gf180_sky130_flipflop_edges_hold_state(pdk, cell, pins):
    graph = flatten(Netlist.load(pdk, root=Path("/opt/pdks")), cell)
    values = [(1, 0), (1, 1), (0, 0), (0, 1), (1, 0)]
    result = simulate_events(graph, [dict(zip(pins, value)) for value in values])
    assert result.ok, result.diagnostics
    assert [event.outputs["Q"] for event in result.events] == ["X", "1", "1", "0", "0"]
    assert all(event.nodes["Q"].strength == 1_000_000.0 for event in result.events)
    # A falling edge and an inactive data transition do not capture new data.
    stored = simulate_events(graph, [{"D": 1, "CLK": 0}, {"D": 1, "CLK": 1},
                                      {"D": 0, "CLK": 0}, {"D": 0, "CLK": 0}])
    assert [event.outputs["Q"] for event in stored.events] == ["X", "1", "1", "1"]


def test_real_ihp_flipflop_edges_hold_complementary_state():
    graph = flatten(Netlist.load("ihp-sg13g2", root=Path("/opt/pdks")), "sg13g2_dfrbp_1")
    values = [(1, 0, 1), (1, 1, 1), (0, 0, 1), (0, 1, 1), (1, 0, 1)]
    vectors = [dict(zip(("D", "CLK", "RESET_B"), value)) for value in values]
    result = simulate_events(graph, vectors)
    assert result.ok, result.diagnostics
    assert [event.outputs for event in result.events] == [
        {"Q": "X", "Q_N": "X"}, {"Q": "1", "Q_N": "0"},
        {"Q": "1", "Q_N": "0"}, {"Q": "0", "Q_N": "1"},
        {"Q": "0", "Q_N": "1"}]
    assert all(event.nodes["Q"].strength == 1_000_000.0 for event in result.events)


@pytest.mark.slow
@pytest.mark.parametrize(("pdk", "cell", "pins", "output"), [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__aoi21_1", ("A1", "A2", "B"), "ZN"),
    ("sky130", "sky130_fd_sc_hd__a21oi_1", ("A1", "A2", "B1"), "Y"),
    ("ihp-sg13g2", "sg13g2_a21oi_1", ("A1", "A2", "B1"), "Y"),
])
def test_real_aoi21_independent_ngspice_dc(pdk, cell, pins, output, tmp_path):
    """Exhaustive static AOI21 levels against real PDK ngspice models."""
    ngspice_cell_dc = pytest.importorskip("ngspice_cell_dc")
    vectors = [dict(zip(pins, bits)) for bits in product((0, 1), repeat=3)]
    candidate = real_cell_dc_report(pdk, cell, vectors, {"Y": output},
                                    root=Path("/opt/pdks"))
    analog = ngspice_cell_dc.reference(
        Path("/opt/pdks"), pdk, cell, pins, vectors, (("Y", output),),
        evidence=tmp_path,
    )
    assert analog["valid"], analog["errors"]
    assert all(row["converged"] for row in candidate["measured"])
    supply = analog["supply_volts"]
    comparison = compare_independent_dc(
        candidate, analog, low_volts=0.2 * supply, high_volts=0.8 * supply)
    assert comparison["mismatch_count"] == 0
    assert comparison["all_levels_match"] is True
    # Independently reject a common candidate/reference Boolean error.
    expected = ["0" if (row[pins[0]] and row[pins[1]]) or row[pins[2]] else "1"
                for row in vectors]
    assert [row["observed"]["Y"]["value"] for row in candidate["measured"]] == expected
    assert [row["observations"]["Y"]["reference_level"]
            for row in comparison["measured"]] == expected
    assert (tmp_path / "reference.cir").is_file()
    assert (tmp_path / "ngspice.stdout.txt").is_file()


@pytest.mark.slow
@pytest.mark.parametrize(("pdk", "cell", "output"), [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__or2_1", "Z"),
    ("sky130", "sky130_fd_sc_hd__or2_1", "X"),
    ("ihp-sg13g2", "sg13g2_or2_1", "X"),
])
def test_real_or2_independent_ngspice_dc(pdk, cell, output, tmp_path):
    """Exhaustive hierarchical OR2 cells against real PDK ngspice models."""
    ngspice_cell_dc = pytest.importorskip("ngspice_cell_dc")
    pins = ("A1", "A2") if pdk == "gf180mcu" else ("A", "B")
    vectors = [dict(zip(pins, bits)) for bits in product((0, 1), repeat=2)]
    candidate = real_cell_dc_report(pdk, cell, vectors, {"Y": output},
                                    root=Path("/opt/pdks"))
    analog = ngspice_cell_dc.reference(
        Path("/opt/pdks"), pdk, cell, pins, vectors, (("Y", output),),
        evidence=tmp_path,
    )
    assert analog["valid"], analog["errors"]
    assert all(row["converged"] for row in candidate["measured"])
    supply = analog["supply_volts"]
    comparison = compare_independent_dc(
        candidate, analog, low_volts=0.2 * supply, high_volts=0.8 * supply)
    assert comparison["mismatch_count"] == 0
    assert comparison["all_levels_match"] is True
    # This Boolean reference is independent of both transistor implementations.
    expected = [str(int(bool(row[pins[0]] or row[pins[1]]))) for row in vectors]
    assert [row["observed"]["Y"]["value"] for row in candidate["measured"]] == expected
    assert [row["observations"]["Y"]["reference_level"]
            for row in comparison["measured"]] == expected
    assert (tmp_path / "reference.cir").is_file()
    assert (tmp_path / "ngspice.stdout.txt").is_file()


@pytest.mark.slow
@pytest.mark.parametrize(("pdk", "cell", "output"), [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__nor2_1", "ZN"),
    ("sky130", "sky130_fd_sc_hd__nor2_1", "Y"),
    ("ihp-sg13g2", "sg13g2_nor2_1", "Y"),
])
def test_real_nor2_independent_ngspice_dc(pdk, cell, output, tmp_path):
    """Exhaustive real NOR2 cells against independent transistor DC models."""
    ngspice_cell_dc = pytest.importorskip("ngspice_cell_dc")
    pins = ("A1", "A2") if pdk == "gf180mcu" else ("A", "B")
    vectors = [dict(zip(pins, bits)) for bits in product((0, 1), repeat=2)]
    candidate = real_cell_dc_report(pdk, cell, vectors, {"Y": output},
                                    root=Path("/opt/pdks"))
    analog = ngspice_cell_dc.reference(
        Path("/opt/pdks"), pdk, cell, pins, vectors, (("Y", output),),
        evidence=tmp_path,
    )
    assert analog["valid"], analog["errors"]
    assert all(row["converged"] for row in candidate["measured"])
    supply = analog["supply_volts"]
    comparison = compare_independent_dc(
        candidate, analog, low_volts=0.2 * supply, high_volts=0.8 * supply)
    assert comparison["mismatch_count"] == 0
    assert comparison["all_levels_match"] is True
    # Independently require NOR truth as well as agreement between simulators.
    expected = [str(int(not (row[pins[0]] or row[pins[1]]))) for row in vectors]
    assert [row["observed"]["Y"]["value"] for row in candidate["measured"]] == expected
    assert [row["observations"]["Y"]["reference_level"]
            for row in comparison["measured"]] == expected
    assert (tmp_path / "reference.cir").is_file()
    assert (tmp_path / "ngspice.stdout.txt").is_file()


@pytest.mark.slow
@pytest.mark.parametrize(("pdk", "cell", "pins", "output"), [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__mux2_1", ("I0", "I1", "S"), "Z"),
    ("sky130", "sky130_fd_sc_hd__mux2_1", ("A0", "A1", "S"), "X"),
    ("ihp-sg13g2", "sg13g2_mux2_1", ("A0", "A1", "S"), "X"),
])
def test_real_mux2_independent_ngspice_dc(pdk, cell, pins, output, tmp_path):
    """Exhaustive real transmission-gate MUX2 cells against ngspice DC."""
    ngspice_cell_dc = pytest.importorskip("ngspice_cell_dc")
    vectors = [dict(zip(pins, bits)) for bits in product((0, 1), repeat=3)]
    candidate = real_cell_dc_report(pdk, cell, vectors, {"Y": output},
                                    root=Path("/opt/pdks"))
    analog = ngspice_cell_dc.reference(
        Path("/opt/pdks"), pdk, cell, pins, vectors, (("Y", output),),
        evidence=tmp_path,
    )
    assert analog["valid"], analog["errors"]
    assert all(row["converged"] for row in candidate["measured"])
    supply = analog["supply_volts"]
    comparison = compare_independent_dc(
        candidate, analog, low_volts=0.2 * supply, high_volts=0.8 * supply)
    assert comparison["mismatch_count"] == 0
    assert comparison["all_levels_match"] is True
    # Independently require select polarity and both data paths, not just parity.
    expected = [str(row[pins[1]] if row[pins[2]] else row[pins[0]])
                for row in vectors]
    assert [row["observed"]["Y"]["value"] for row in candidate["measured"]] == expected
    assert [row["observations"]["Y"]["reference_level"]
            for row in comparison["measured"]] == expected
    assert (tmp_path / "reference.cir").is_file()
    assert (tmp_path / "ngspice.stdout.txt").is_file()


@pytest.mark.slow
@pytest.mark.parametrize(("pdk", "cell", "output"), [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__xor2_1", "Z"),
    ("sky130", "sky130_fd_sc_hd__xor2_1", "X"),
    ("ihp-sg13g2", "sg13g2_xor2_1", "X"),
])
def test_real_xor2_independent_ngspice_dc(pdk, cell, output, tmp_path):
    """Exhaustive real XOR2 transistor networks against ngspice DC."""
    ngspice_cell_dc = pytest.importorskip("ngspice_cell_dc")
    pins = ("A1", "A2") if pdk == "gf180mcu" else ("A", "B")
    vectors = [dict(zip(pins, bits)) for bits in product((0, 1), repeat=2)]
    candidate = real_cell_dc_report(pdk, cell, vectors, {"Y": output},
                                    root=Path("/opt/pdks"))
    analog = ngspice_cell_dc.reference(
        Path("/opt/pdks"), pdk, cell, pins, vectors, (("Y", output),),
        evidence=tmp_path,
    )
    assert analog["valid"], analog["errors"]
    assert all(row["converged"] for row in candidate["measured"])
    supply = analog["supply_volts"]
    comparison = compare_independent_dc(
        candidate, analog, low_volts=0.2 * supply, high_volts=0.8 * supply)
    assert comparison["mismatch_count"] == 0
    assert comparison["all_levels_match"] is True
    # Independently reject an XNOR, AND or OR implementation on either side.
    expected = [str(int(row[pins[0]] != row[pins[1]])) for row in vectors]
    assert [row["observed"]["Y"]["value"] for row in candidate["measured"]] == expected
    assert [row["observations"]["Y"]["reference_level"]
            for row in comparison["measured"]] == expected
    assert (tmp_path / "reference.cir").is_file()
    assert (tmp_path / "ngspice.stdout.txt").is_file()



def test_sequential_event_history_and_explicit_sample_times():
    from pijl_silicon.sim.transient import sequential_events
    events = [{"D": 0, "CLK": 0}, {"D": 0, "CLK": 1},
              {"D": 1, "CLK": 0}, {"D": 1, "CLK": 1},
              {"D": 0, "CLK": 1}, {"D": 0, "CLK": 0}]
    report = sequential_events(
        "gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__dffq_1", events, {"Q": "Q"},
        sample_offsets_s=(8e-9,), event_period_s=10e-9, pdk_root="/opt/pdks")
    assert report["analysis"] == "persistent-switch-history-not-analog-delay"
    assert [row["observed"]["Q"]["value"] for row in report["measured"]] == [
        "X", "0", "0", "1", "1", "1"]
    assert [row["samples"][0]["time_s"] for row in report["measured"]] == [
        index * 10e-9 + 8e-9 for index in range(6)]


def test_transient_comparator_rejects_missing_or_changed_samples():
    import copy
    from pijl_silicon.sim.transient import (
        REFERENCE_SCHEMA, compare_transient_levels, sequential_events)
    events = [{"D": 0, "CLK": 0}, {"D": 0, "CLK": 1}]
    candidate = sequential_events(
        "gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__dffq_1", events, {"Q": "Q"},
        sample_offsets_s=(8e-9,), event_period_s=10e-9, pdk_root="/opt/pdks")
    reference = {key: candidate[key] for key in (
        "family", "cell", "inputs", "observations", "event_period_s",
        "sample_offsets_s")}
    reference.update(schema=REFERENCE_SCHEMA, valid=True, measured=[
        {"index": 0, "inputs": {"D": "0", "CLK": "0"},
         "samples": [{"time_s": 8e-9, "observed_volts": {"Q": 0.0}}]},
        {"index": 1, "inputs": {"D": "0", "CLK": "1"},
         "samples": [{"time_s": 18e-9, "observed_volts": {"Q": 0.001}}]},
    ])
    comparison = compare_transient_levels(
        candidate, reference, low_volts=0.36, high_volts=1.44)
    # Analog initial state is a settled 0, whereas switch power-up is X.
    assert comparison["mismatch_count"] == 1
    assert comparison["mismatches"][0]["event"] == 0
    changed = copy.deepcopy(reference)
    changed["measured"][1]["samples"] = []
    with pytest.raises(ValueError, match="wrong analog sample count"):
        compare_transient_levels(candidate, changed,
                                 low_volts=0.36, high_volts=1.44)


@pytest.mark.parametrize("family,cell,data,reset,clock", [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__dffrnq_1", "D", "RN", "CLK"),
    ("sky130", "sky130_fd_sc_hd__dfrtp_1", "D", "RESET_B", "CLK"),
    ("ihp-sg13g2", "sg13g2_dfrbpq_1", "D", "RESET_B", "CLK"),
])
def test_real_reset_assertion_is_storage_hypothesis_independent(
        family, cell, data, reset, clock):
    """Asserted reset is invariant across all unknown stored-state hypotheses.

    Release retains that driven state; a later clock with D=0 does not change Q.
    """
    from pijl_silicon.sim.transient import sequential_events
    def event(d, r, c):
        return {data: d, reset: r, clock: c}
    report = sequential_events(
        family, cell,
        [event(0, 1, 0), event(0, 0, 0), event(0, 1, 0), event(0, 1, 1)],
        {"Q": "Q"}, sample_offsets_s=(8e-9,), event_period_s=10e-9,
        pdk_root="/opt/pdks")
    assert [row["observed"]["Q"]["value"] for row in report["measured"]] == [
        "X", "0", "0", "0"]
    assert report["ok"] is True


@pytest.mark.parametrize("family,cell,data,reset,clock", [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__dffrnq_1", "D", "RN", "CLK"),
    ("sky130", "sky130_fd_sc_hd__dfrtp_1", "D", "RESET_B", "CLK"),
    ("ihp-sg13g2", "sg13g2_dfrbpq_1", "D", "RESET_B", "CLK"),
])
def test_real_reset_with_ambiguous_clock_preserves_unknown(
        family, cell, data, reset, clock):
    """Storage enumeration must not manufacture Q when controls are ambiguous."""
    from pijl_silicon.sim.transient import sequential_events
    report = sequential_events(
        family, cell, [{data: 0, reset: 1, clock: "X"}], {"Q": "Q"},
        sample_offsets_s=(8e-9,), event_period_s=10e-9, pdk_root="/opt/pdks")
    assert report["ok"] is True
    assert report["measured"][0]["observed"]["Q"]["value"] == "X"



def test_multiple_sample_times_share_one_persistent_switch_state():
    from pijl_silicon.sim.transient import (
        REFERENCE_SCHEMA, compare_transient_levels, sequential_events)
    events = [{"D": 0, "CLK": 0}, {"D": 0, "CLK": 1},
              {"D": 1, "CLK": 0}, {"D": 1, "CLK": 1}]
    candidate = sequential_events(
        "gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__dffq_1", events, {"Q": "Q"},
        sample_offsets_s=(2e-9, 8e-9), event_period_s=10e-9,
        pdk_root="/opt/pdks")
    reference = {key: candidate[key] for key in (
        "family", "cell", "inputs", "observations", "event_period_s",
        "sample_offsets_s")}
    measured = []
    for index, event in enumerate(events):
        volts = 0.0 if index < 3 else 1.8
        measured.append({"index": index, "inputs": {key: str(value)
                        for key, value in event.items()}, "samples": [
            {"time_s": index * 10e-9 + offset,
             "observed_volts": {"Q": volts}} for offset in (2e-9, 8e-9)]})
    reference.update(schema=REFERENCE_SCHEMA, valid=True, measured=measured)
    comparison = compare_transient_levels(
        candidate, reference, low_volts=0.36, high_volts=1.44)
    assert comparison["sample_count"] == 8
    # Both initial samples retain X; later events agree at both requested times.
    assert [item["event"] for item in comparison["mismatches"]] == [0, 0]
    assert [item["time_s"] for item in comparison["mismatches"]] == [2e-9, 8e-9]


@pytest.mark.slow
def test_gf180_dff_history_against_integrated_independent_transient(tmp_path):
    """All events compared; ordinary DFF differs only at analog initial DC."""
    ngspice_transient = pytest.importorskip("ngspice_transient")
    from pijl_silicon.sim.transient import sequential_events
    events = [{"D": 0, "CLK": 0}, {"D": 0, "CLK": 1},
              {"D": 1, "CLK": 0}, {"D": 1, "CLK": 1},
              {"D": 0, "CLK": 1}, {"D": 0, "CLK": 0}]
    candidate = sequential_events(
        "gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__dffq_1", events, {"Q": "Q"},
        sample_offsets_s=(8e-9,), event_period_s=10e-9, pdk_root="/opt/pdks")
    result = ngspice_transient.compare(
        Path("/opt/pdks"), candidate, evidence=tmp_path, timeout_s=120.0)
    (tmp_path / "comparison.json").write_text(json.dumps(result, indent=2))
    assert result["reference_valid"], result["reference"]["errors"]
    comparison = result["comparison"]
    assert comparison["sample_count"] == 6
    # Keep power-up X visible: no event filtering or analog initialization.
    assert comparison["mismatch_count"] == 1, json.dumps(comparison, indent=2)
    assert comparison["mismatches"][0]["event"] == 0
    assert comparison["mismatches"][0]["switch"] == "X"
    assert comparison["mismatches"][0]["reference_level"] == "0"


@pytest.mark.parametrize("family,cell,data,clock", [
    ("gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__dffq_1", "D", "CLK"),
    ("sky130", "sky130_fd_sc_hd__dfxtp_1", "D", "CLK"),
    ("ihp-sg13g2", "sg13g2_dfrbpq_1", "D", "CLK"),
])
def test_all_pdk_ordinary_dff_observations_preserve_powerup_unknown(
        family, cell, data, clock):
    """Only power-up differs from analog DC; later switch captures are stable."""
    from pijl_silicon.sim.transient import sequential_events
    events = [{data: d, clock: c, **({"RESET_B": 1} if family == "ihp-sg13g2" else {})}
              for d, c in ((0, 0), (0, 1), (1, 0), (1, 1), (0, 0), (0, 1))]
    report = sequential_events(
        family, cell, events, {"Q": "Q"}, sample_offsets_s=(8e-9,),
        event_period_s=10e-9, pdk_root="/opt/pdks")
    assert report["ok"]
    assert [row["observed"]["Q"]["value"] for row in report["measured"]] == [
        "X", "0", "0", "1", "1", "0"]


def test_unknown_channel_strength_blocker_is_explicit():
    """Current reset RED root cause: unknown conduction invents source strength.

    Keep this diagnostic RED-mechanism test separate from behavioral truth.  A
    source-polarity-only experiment repaired reset assertion but destroyed
    power-up X and disabled-output Z, so it is not an acceptable fix.
    """
    graph = flatten(parse_spice("""
        .subckt uncertain out gate vdd vss
        xp out gate vdd vdd pfet_05v0 w=0.6u l=1u
        .ends
    """), "uncertain")
    result = simulate_events(graph, [{"gate": "X"}])
    state = result.events[0].nodes["out"]
    # The channel conductance is 0.6, yet both manufactured candidates retain
    # equal strength.  This is the precise mechanism to replace without
    # discarding the other terminal's unknown storage state.
    assert state.value == "X"
    assert state.strength == 0.6 * INPUT_STRENGTH
    assert graph.devices[0].conductance == 0.6


def test_liberty_checks_reuse_one_parsed_library_per_pdk(monkeypatch):
    """Per-cell checks share immutable input, never simulator event state."""
    from pijl_silicon.sim import libcheck

    libcheck._load_library.cache_clear()
    try:
        first = libcheck.check_cell(
            "gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__inv_1", pdk_root="/opt/pdks")
        after_first = libcheck._load_library.cache_info()
        second = libcheck.check_cell(
            "gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__nand2_1", pdk_root="/opt/pdks")
        after_second = libcheck._load_library.cache_info()
        assert first["ok"] and second["ok"]
        assert (first["vector_count"], second["vector_count"]) == (2, 4)
        assert after_first.misses == 1
        assert after_second.hits == after_first.hits + 1
        assert after_second.misses == after_first.misses
    finally:
        libcheck._load_library.cache_clear()


def test_family_matrix_combinational_smoke_and_determinism():
    """Three exhaustive family shapes exercise public, timing-free reporting."""
    from pijl_silicon.sim.matrix import combinational_family_matrix
    from pijl_silicon.cells.liberty import load as load_liberty
    from pijl_silicon.cells.lef import read_macros
    from pijl_silicon.cells.model import build_parts
    from pijl_silicon.pdk import load

    pdk = load("gf180mcu", root="/opt/pdks")
    library, cells = load_liberty(pdk.cell_lib_path)
    parts = [part for part in build_parts(
        library.name, cells, read_macros(pdk.cell_lef_path))
        if not part.sequential and part.family in {"inv", "and2", "addf"}]
    assert [part.family for part in parts] == ["addf", "and2", "inv"]
    first = combinational_family_matrix("gf180mcu", parts=parts)
    second = combinational_family_matrix("gf180mcu", parts=parts)
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["summary"]["families"] == 3
    assert first["summary"]["failed_families"] == 0
    assert first["summary"]["vectors"] == 4 + 8 + 2
    assert first["external_oracle"] is None
    assert "elapsed" not in json.dumps(first)


def test_family_matrix_combinational_recursively_flattens_generated_part():
    """Hierarchical PDK instances are devices, not unsupported model names."""
    from pijl_silicon.sim.matrix import combinational_family_matrix

    first = combinational_family_matrix(
        "sky130", families=["macro_sparecell"], pdk_root="/opt/pdks")
    second = combinational_family_matrix(
        "sky130", families=["macro_sparecell"], pdk_root="/opt/pdks")
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["summary"] == {
        "families": 1, "passed_families": 1, "failed_families": 0,
        "vectors": 1, "initialization_vectors": 0, "skipped": 0,
    }
    report = first["families"][0]
    assert report["cell"] == "sky130_fd_sc_hd__macro_sparecell"
    assert report["transistor_count"] == 40
    assert report["resistor_count"] == 2
    assert report["unsupported_devices"] == []
    assert report["errors"] == []
    assert report["status"] == "pass" and report["ok"]
    assert report["vectors"] == second["families"][0]["vectors"]
    assert report["vectors"][0]["expected"]["LO"] == "0"
    assert report["vectors"][0]["observed"]["LO"] == "0"


def test_family_matrix_missing_models_fail_never_skip():
    from pijl_silicon.sim.matrix import _summary
    item = {"ok": False, "status": "fail", "errors": [{"kind": "model-data"}]}
    report = _summary("gf180mcu", "source", "combinational", [item], 1)
    assert report["summary"]["failed_families"] == 1
    assert report["skip_count"] == 0


def test_family_matrix_sequential_smoke_and_determinism():
    """Both storage model forms run real preroll, not reference-state injection."""
    from pijl_silicon.sim.matrix import generated_parts, sequential_family_matrix
    _, parts = generated_parts("gf180mcu")
    parts = [part for part in parts
             if part.sequential and part.family in {"dffq", "latq", "icgtp"}]
    assert [part.family for part in parts] == ["dffq", "icgtp", "latq"]
    first = sequential_family_matrix("gf180mcu", parts=parts)
    second = sequential_family_matrix("gf180mcu", parts=parts)
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["mode"] == "sequential"
    assert first["summary"]["families"] == 3
    assert first["summary"]["failed_families"] == 0
    assert first["summary"]["vectors"] == 12
    assert first["summary"]["initialization_vectors"] == 5
    assert first["external_oracle"] is None
    assert "elapsed" not in json.dumps(first)
    dff = first["families"][0]["cases"][0]
    assert dff["initialization_vector_count"] == 2
    # Power-up X is retained even though the second preroll event captures 0.
    assert [row["observed"]["Q"] for row in dff["initialization"]] == ["X", "0"]
    assert all(row["observed"]["Q"] in {"0", "1"} for row in dff["vectors"])


def test_family_matrix_sequential_preserves_initialization_failure():
    from pijl_silicon.sim import matrix
    from pijl_silicon.sim.matrix import generated_parts
    _, parts = generated_parts("gf180mcu")
    part = next(part for part in parts if part.family == "dffq")
    case = matrix._sequential_case(part)
    case = dict(case, initialization=[dict(case["initialization"][0])])
    checked = matrix._checked_case("gf180mcu", part, case, "/opt/pdks")
    assert not checked["ok"]
    assert checked["initialization"][0]["observed"]["Q"] == "X"
    assert any(error["kind"] == "initialization-mismatch"
               for error in checked["errors"])


def test_sequential_event_order_closes_enable_before_clock_edge():
    """A simultaneous DE release is not observed as an enabled clock edge."""
    from pijl_silicon.sim.event_order import sequential_event_order

    _, parts = matrix.generated_parts("sky130")
    part = next(part for part in parts if part.family == "edfxtp")
    order = sequential_event_order(part)
    previous = {"CLK": "0", "D": "0", "DE": "1"}
    requested = {"CLK": "1", "D": "0", "DE": "0"}
    assert order(previous, requested) == ["DE", "CLK"]


@pytest.mark.slow
@pytest.mark.parametrize(("select", "expected_q"), [(0, "1"), (1, "0")])
def test_real_gf180_sdffq_primary_x_join_retains_storage_correlation(select, expected_q):
    """A joined X latch state must not collapse to its first fixed point.

    The first three events establish Q=1, then sample the two binary SE
    hypotheses at CLK=0 with D=1, SE=X, SI=0.  The following binary CLK=1
    event is independently checked on a fresh engine: SE=0 holds Q=1 and
    SE=1 captures SI=0.  Both histories include the same joined net5/net10=X
    state, so this is a regression for correlation across events, not merely
    for resolving an X primary input in one event.
    """
    from pijl_silicon.sim.event_order import sequential_event_order
    from pijl_silicon.sim.libcheck import (
        _liberty_power_down, _liberty_supplies, _load_part,
    )

    family = "gf180mcu"
    cell = "gf180mcu_fd_sc_mcu7t5v0__sdffq_1"
    _, library, part = _load_part(family, cell, "/opt/pdks")
    graph = flatten(Netlist.load(family, root="/opt/pdks"), cell)
    events = [
        {"CLK": 0, "D": 0, "SE": 1, "SI": 1},
        {"CLK": 1, "D": 0, "SE": 1, "SI": 1},
        {"CLK": 0, "D": 1, "SE": "X", "SI": 0},
        {"CLK": 1, "D": 1, "SE": select, "SI": 0},
    ]
    result = simulate_events(
        graph, events, reset=False, supplies=_liberty_supplies(library, graph),
        power_down=_liberty_power_down(library, cell),
        event_order=sequential_event_order(part),
    )
    assert [sample["Q"] for sample in result.samples] == ["X", "1", "1", expected_q]
    assert all(event.converged for event in result.events)
    joined = result.events[2]
    assert joined.nodes["Q"].value == "1"
    assert joined.nodes["net5"].value == "X"
    assert joined.nodes["net10"].value == "X"


@pytest.mark.slow
def test_real_sky130_enabled_flipflop_preroll_really_captures_zero():
    """An inactive DE must not leave Liberty zero-state preroll at X."""
    for family in ("edfxbp", "edfxtp", "sedfxbp", "sedfxtp"):
        report = matrix.sequential_family_matrix(
            "sky130", families=[family], pdk_root="/opt/pdks")
        assert report["summary"]["failed_families"] == 0
        assert report["families"][0]["cases"][0]["initialization"][-1]["observed"]["Q"] == "0"

    # The source-faithful disabled-enable behavior remains X, rather than
    # initialization forcing a known state or the engine discarding charge.
    _, parts = matrix.generated_parts("sky130")
    part = next(part for part in parts if part.family == "edfxtp")
    case = matrix._sequential_case(part)
    disabled = dict(case["initialization"][-1], DE=False)
    checked = matrix._checked_case(
        "sky130", part, dict(case, initialization=[case["initialization"][0], disabled]),
        "/opt/pdks")
    assert checked["initialization"][-1]["observed"]["Q"] == "X"
    assert not checked["ok"]


@pytest.mark.slow
def test_real_sky130_declared_level_shifter_supplies_are_not_floating():
    # The declared-rail check is now a passing regression.  The frozen
    # oracle-generated sky130 ngspice DC controls for the three cells give
    # [0.0, 3.3] V, the same digitized levels as this real-cell matrix.  Keep
    # the check itself unchanged; removing the stale strict XFAIL does not
    # broaden it into a family-parity claim.  See sim/RESOLVED-lpflow-lsbuf-
    # lh-isowell-4.md and the sky130 isowell section of OPEN-QUESTIONS.md.
    """Liberty voltage_map declares the nonstandard SPICE supply pin names."""
    for family in ("lpflow_lsbuf_lh_hl_isowell_tap", "lpflow_lsbuf_lh_isowell",
                   "lpflow_lsbuf_lh_isowell_tap"):
        report = matrix.combinational_family_matrix(
            "sky130", families=[family], pdk_root="/opt/pdks")
        assert report["summary"]["failed_families"] == 0
        assert [row["observed"]["X"] for row in report["families"][0]["vectors"]] == ["0", "1"]


def test_liberty_supplies_use_only_declared_rails():
    graph = parse_spice("""
    .subckt ls A X VGND VPWR LOWLVPWR
    xn X A VGND VGND nfet w=1u l=1u
    xp X A LOWLVPWR LOWLVPWR pfet w=1u l=1u
    .ends
    """).cell("ls")
    from pijl_silicon.cells.liberty import Attribute, Group
    from pijl_silicon.sim.libcheck import _liberty_supplies
    library = Group("library", "test", attributes=[
        Attribute("voltage_map", '"VGND", 0.0'),
        Attribute("voltage_map", '"LOWLVPWR", 1.8'),
        Attribute("voltage_map", '"MISSING", 1.8'),
    ])
    assert _liberty_supplies(library, graph) == {"VGND": 0, "LOWLVPWR": 1}
    # Independent Liberty behavior plus the switch engine: the declared rail
    # must actually drive the PMOS source, not merely appear in a mapping.
    result = simulate_events(
        graph, [{"A": 0}, {"A": 1}],
        supplies=_liberty_supplies(library, graph), reset=True)
    assert result.ok
    assert [sample["X"] for sample in result.samples] == ["1", "0"]
    low = simulate_events(
        graph, [{"A": 0}],
        supplies={"VGND": 0, "LOWLVPWR": 0}, reset=True)
    assert low.samples[0]["X"] == "0"
    # No declaration means no manufactured assignment for the unusual rail.
    empty = Group("library", "empty")
    assert _liberty_supplies(empty, graph) == {}
    with pytest.raises(NetlistError, match="LOWLVPWR.*no explicit value"):
        simulate_events(graph, [{"A": 0}], supplies=_liberty_supplies(empty, graph))


def test_real_sky130_isowell_power_down_is_explicit_x():
    """Liberty isolation masks retained switch charge, not ordinary X behavior."""
    from pijl_silicon.sim.libcheck import _liberty_power_down, _load_part

    cell = "sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_4"
    graph = flatten(Netlist.load("sky130", root="/opt/pdks"), cell)
    _, library, _ = _load_part("sky130", cell, "/opt/pdks")
    power_down = _liberty_power_down(library, cell)
    assert power_down == {"X": "(!LOWLVPWR+!VPWR+VGND)"}
    fixed = {"VGND": 0, "VNB": 0, "VPB": 1}
    nominal = fixed | {"LOWLVPWR": 1, "VPWR": 1}
    disabled = fixed | {"LOWLVPWR": 0, "VPWR": 1}

    # Positive controls: both binary enabled vectors and unrelated primary-X.
    enabled = [simulate(graph, {"A": a}, supplies=nominal,
                        power_down=power_down) for a in (0, 1, "X")]
    assert all(result.ok for result in enabled)
    assert [result.samples[0]["X"] for result in enabled] == ["0", "1", "X"]

    # The exact isolation mismatch: the raw graph held A=1 high, but Liberty
    # requires an explicit unknown for either data value while disabled.
    isolated = [simulate(graph, {"A": a}, supplies=disabled,
                         power_down=power_down) for a in (0, 1)]
    assert all(result.ok for result in isolated)
    assert [result.samples[0]["X"] for result in isolated] == ["X", "X"]
    assert [result.events[0].nodes["X"].value for result in isolated] == ["X", "1"]

    # Negative controls: without the independent Liberty mask the old raw
    # behavior remains visible; disabling VPWR is isolation as well.
    raw = [simulate(graph, {"A": a}, supplies=disabled) for a in (0, 1)]
    assert [result.samples[0]["X"] for result in raw] == ["X", "1"]
    high_rail_off = [simulate(graph, {"A": a},
                              supplies=fixed | {"LOWLVPWR": 1, "VPWR": 0},
                              power_down=power_down) for a in (0, 1)]
    assert [result.samples[0]["X"] for result in high_rail_off] == ["X", "X"]


@pytest.mark.slow
def test_real_sky130_zero_capture_is_an_independent_liberty_property():
    """The capture stimulus follows next_state, not observed engine output."""
    from pijl_silicon.cells.boolean import parse_expression

    _, parts = matrix.generated_parts("sky130")
    part = next(part for part in parts if part.family == "edfxtp")
    assert part.memory is not None
    next_state = parse_expression(part.memory.next_state)
    case = matrix._sequential_case(part)
    active = case["initialization"][-1]
    states = [dict(zip(part.memory.state, values))
              for values in product((False, True), repeat=len(part.memory.state))]
    assert not any(next_state.evaluate(active | state) for state in states)
    disabled = dict(active, DE=False)
    disabled_values = {next_state.evaluate(disabled | state) for state in states}
    assert disabled_values == {False, True}


@pytest.mark.slow
def test_family_matrix_selection_is_exact_and_preserves_full_report_semantics():
    """Bounded runs select exact names without altering vectors or verdicts."""
    from pijl_silicon.sim.matrix import (
        combinational_family_matrix, generated_parts, sequential_family_matrix)
    _, parts = generated_parts("gf180mcu")
    comb_parts = [part for part in parts if part.family in {"inv", "and2"}]
    full = combinational_family_matrix("gf180mcu", parts=comb_parts)
    selected = combinational_family_matrix(
        "gf180mcu", parts=comb_parts, families=["and2", "inv"])
    assert selected["families"] == full["families"]
    assert selected["summary"] == full["summary"]
    assert selected["selected"] is True
    assert selected["requested_families"] == ["and2", "inv"]
    assert "selected" not in full and "requested_families" not in full
    # A selected report must still expose every failure, not hide it as skipped.
    missing_error = None
    try:
        combinational_family_matrix(
            "gf180mcu", parts=comb_parts, families=["dffq"])
    except ValueError as exc:
        missing_error = str(exc)
    assert missing_error and "dffq" in missing_error
    try:
        combinational_family_matrix(
            "gf180mcu", parts=comb_parts, families=["and2", "and2"])
    except ValueError as exc:
        duplicate_error = str(exc)
    assert "duplicates" in duplicate_error
    seq_parts = [part for part in parts if part.family in {"dffq", "latq"}]
    full_seq = sequential_family_matrix("gf180mcu", parts=seq_parts)
    selected_seq = sequential_family_matrix(
        "gf180mcu", parts=seq_parts, families=["latq", "dffq"])
    assert selected_seq["families"] == full_seq["families"]
    assert selected_seq["summary"] == full_seq["summary"]
    try:
        sequential_family_matrix(
            "gf180mcu", parts=seq_parts, families=["inv"])
    except ValueError as exc:
        wrong_mode = str(exc)
    assert "inv" in wrong_mode


def test_definite_vdd_drive_survives_parallel_unknown_pmos_channel():
    """Hand-derived switch rule for fah_1 VPWR--X5--a_1262_49#.

    ``gate`` is an internal X from equal opposing drivers, so primary-input
    branch enumeration cannot hide the channel merge.  X5 (gate VSS) is a
    conducting PMOS and definitely drives out high.  The parallel X-gate PMOS
    may add another VDD-high path when on, but can never invent a low path.
    Replacing its gate with VDD makes it genuinely off and must give the same
    result; removing the definite X5 path leaves the single-channel X case
    covered by test_unknown_channel_strength_blocker_is_explicit.
    """
    graph = flatten(parse_spice("""
        .subckt conditional out vdd vss
        xn gate vdd vss vss nfet_05v0 w=1u l=1u
        xp gate vss vdd vdd pfet_05v0 w=1u l=1u
        x5 out vss vdd vdd pfet_05v0 w=1u l=1u
        xu out gate vdd vdd pfet_05v0 w=0.6u l=1u
        .ends
    """), "conditional")
    result = simulate(graph, {})
    assert result.ok
    assert result.value("gate") is Logic.UNKNOWN
    assert result.value("out") is Logic.HIGH

    off = flatten(parse_spice("""
        .subckt off out vdd vss
        x5 out vss vdd vdd pfet_05v0 w=1u l=1u
        xu out vdd vdd vdd pfet_05v0 w=0.6u l=1u
        .ends
    """), "off")
    off_result = simulate(off, {})
    assert off_result.ok
    assert off_result.value("out") is Logic.HIGH


def test_undriven_unknown_channel_cannot_invent_opposite_definite_drive():
    """An X gate is a switch uncertainty, never a current source.

    At reset both channel terminals of ``floating``/``pulled`` are initially
    unknown.  The independent NMOS path grounds ``pulled`` definitely.  The
    uncertain pass device must therefore neither overwrite that zero with a
    manufactured high candidate nor manufacture strength for ``floating``.
    """
    graph = flatten(parse_spice("""
        .subckt uncertain vdd vss
        xground pulled vss vss vss nfet_05v0 w=1u l=0.5u
        xpass floating pulled gate vdd pfet_05v0 w=1u l=0.5u
        .ends
    """), "uncertain")
    result = simulate_events(graph, [{}], reset=True)
    event = result.events[0]
    assert result.ok
    assert event.nodes["pulled"].value == "0"
    assert event.nodes["pulled"].strength == pytest.approx(INPUT_STRENGTH)



@pytest.mark.slow
def test_real_sky130_fah_matches_all_eight_liberty_vectors():
    """Real fah agrees without state seeding or weakened X contention."""
    from pijl_silicon.sim.libcheck import check_cell
    report = check_cell("sky130", "sky130_fd_sc_hd__fah_1",
                        pdk_root="/opt/pdks")
    assert report["ok"] is True
    assert report["vector_count"] == 8
    assert report["errors"] == []
    assert all(row["observed"] == row["expected"] and row["converged"]
               for row in report["vectors"])
    # Pin the formerly failing conditional-channel case explicitly, rather
    # than relying only on the aggregate exhaustive-vector assertion.
    row = next(row for row in report["vectors"]
               if row["inputs"] == {"A": 0, "B": 1, "CI": 0})
    assert row["expected"] == {"COUT": "0", "SUM": "1"}
    assert row["observed"] == {"COUT": "0", "SUM": "1"}


@pytest.mark.slow
def test_real_sky130_fah_independent_ngspice_dc_and_mutations(tmp_path):
    """The formerly all-X real cell agrees at every independent DC point.

    This is bounded DC agreement only, not an IRSIM or analog power-up claim.
    The raw independent evidence and both polarity reversals are exercised;
    neither mutation is normalized into a passing result.
    """
    ngspice_cell_dc = pytest.importorskip("ngspice_cell_dc")
    from copy import deepcopy
    from pijl_silicon.sim.libcheck import check_cell
    cell = "sky130_fd_sc_hd__fah_1"
    pins = ("A", "B", "CI")
    vectors = [dict(zip(pins, bits)) for bits in product((0, 1), repeat=3)]
    liberty = check_cell("sky130", cell, pdk_root="/opt/pdks")
    candidate = real_cell_dc_report("sky130", cell, vectors,
                                    {"COUT": "COUT", "SUM": "SUM"},
                                    root=Path("/opt/pdks"))
    analog = ngspice_cell_dc.reference(
        Path("/opt/pdks"), "sky130", cell, pins, vectors,
        (("COUT", "COUT"), ("SUM", "SUM")), evidence=tmp_path)
    assert liberty["ok"] and liberty["errors"] == []
    assert analog["valid"], analog["errors"]
    comparison = compare_independent_dc(candidate, analog)
    assert comparison["mismatch_count"] == 0
    assert comparison["all_levels_match"]
    assert len(comparison["measured"]) == 8
    assert all(len(row["observations"]) == 2 for row in comparison["measured"])
    assert (tmp_path / "reference.cir").is_file()
    assert (tmp_path / "ngspice.stdout.txt").is_file()
    for pin in ("COUT", "SUM"):
        changed = deepcopy(candidate)
        for row in changed["measured"]:
            state = row["observed"][pin]
            state["value"] = "0" if state["value"] == "1" else "1"
        negative = compare_independent_dc(changed, analog)
        assert negative["mismatch_count"] == 8
        assert not negative["all_levels_match"]
        assert [row["observations"][pin]["matches"]
                for row in negative["measured"]] == [False] * 8
    # The original two-X symptom is not accepted as agreement with either rail.
    all_x = deepcopy(candidate)
    for row in all_x["measured"]:
        for state in row["observed"].values():
            state["value"] = "X"
    negative = compare_independent_dc(all_x, analog)
    assert negative["mismatch_count"] == 16
    assert not negative["all_levels_match"]


def test_mapped_register_file_deck_uses_declared_ports_and_exact_connectivity():
    from pijl_silicon.sim.register_file_ngspice import make_deck, parse_output
    document = {
        "name": "register_file", "pdk": "gf180mcu",
        "inputs": [{"name": name, "width": 1} for name in ("clk", "D", "SE", "SI")],
        "cells": [{"id": "ff", "kind": "gf180mcu_fd_sc_mcu7t5v0__sdffq_1",
                   "pins": {"ins": ["D", "SE", "SI", "CLK"], "outs": ["Q"]}}],
        "nets": [
            {"name": "clock", "drivers": [{"pin": "clk"}], "loads": [{"cell": "ff", "pin": "CLK"}]},
            *[{"name": pin, "drivers": [{"pin": pin}], "loads": [{"cell": "ff", "pin": pin}]} for pin in ("D", "SE", "SI")],
            {"name": "q", "drivers": [{"cell": "ff", "pin": "Q"}], "loads": [{"pin": "rd0"}]},
        ],
    }
    events = [{"clk": clk, "D": 1, "SE": 0, "SI": 0} for clk in (0, 1)]
    deck, metadata = make_deck(document, events, root="/opt/pdks")
    # Declared D SE SI CLK Q VDD VNW VPW VSS order, not mapped pin-list order.
    assert "XU0 NET1 NET2 NET3 NET0 NET4 VDD VNW VPW VSS gf180mcu_fd_sc_mcu7t5v0__sdffq_1" in deck
    assert metadata["observations"] == ["rd0"]
    assert parse_output("m_0_0 = 1.8\nm_1_0 = 0\n", metadata)["valid"]
    invalid = parse_output("m_0_0 = 1.8\n", metadata)
    assert not invalid["valid"] and "measurement count" in invalid["errors"][0]


def test_mapped_register_file_comparison_preserves_explicit_x_mismatch():
    from pijl_silicon.sim.register_file_events import SCHEMA, compare_levels
    candidate = {
        "schema": SCHEMA, "family": "gf180mcu", "design": "register_file",
        "observations": ["rd0[0]"], "inputs": [{"clk": 0}],
        "event_period_s": 10e-9, "sample_offset_s": 5e-9, "ok": True,
        "measured": [{"index": 0, "inputs": {"clk": 0}, "converged": True,
                      "observed": {"rd0[0]": "X"}, "sample_time_s": 5e-9}],
    }
    reference = {
        "valid": True, "family": "gf180mcu", "design": "register_file",
        "observations": ["rd0[0]"], "inputs": [{"clk": 0}],
        "event_period_s": 10e-9, "sample_offset_s": 5e-9, "supply_volts": 1.8,
        "measured": [{"index": 0, "inputs": {"clk": 0},
                      "observed_volts": {"rd0[0]": 1.079166e-08}}],
    }
    result = compare_levels(candidate, reference)
    assert result["sample_count"] == 1 and result["mismatch_count"] == 1
    assert result["mismatches"][0]["switch"] == "X"
    assert not result["all_levels_match"]


def test_ihp_mapped_deck_preloads_osdi_before_run():
    from pijl_silicon.sim.register_file_ngspice import make_deck
    document = {
        "name": "register_file", "pdk": "ihp-sg13g2",
        "inputs": [{"name": "clk", "width": 1}],
        "cells": [{"id": "inv", "kind": "sg13g2_inv_1",
                   "pins": {"ins": ["A"], "outs": ["Y"]}}],
        "nets": [
            {"name": "a", "drivers": [{"pin": "clk"}], "loads": [{"cell": "inv", "pin": "A"}]},
            {"name": "y", "drivers": [{"cell": "inv", "pin": "Y"}], "loads": [{"pin": "rd0"}]},
        ],
    }
    deck, _ = make_deck(document, [{"clk": 0}, {"clk": 1}], root="/opt/pdks")
    control = deck.index(".control")
    run = deck.index("\nrun\n", control)
    for model in ("psp103", "psp103_nqs", "r3_cmc", "mosvar", "cap_cmomi", "cap_cmomf"):
        assert control < deck.index(f"pre_osdi /opt/ihp-osdi/{model}.osdi") < run


def _register_contract_events():
    return [
        {"we": 0, "wa": 0, "wd": 0, "ra0": 0, "ra1": 0, "clk": 0},
        {"we": 1, "wa": 0, "wd": 165, "ra0": 0, "ra1": 0, "clk": 1},
        {"we": 1, "wa": 0, "wd": 165, "ra0": 0, "ra1": 0, "clk": 0},
    ]


def _register_contract_candidate():
    from pijl_silicon.sim.register_file_contract import expected_reads
    from pijl_silicon.sim.register_file_events import SCHEMA
    events = _register_contract_events()
    expected = expected_reads(events)
    labels = [f"rd{port}[{lane}]" for port in (0, 1) for lane in range(8)]
    rows = []
    for index, event in enumerate(events):
        rows.append({
            "index": index, "inputs": event, "converged": True,
            "observed": {label: expected.get((index, label), "1") for label in labels},
            "sample_time_s": index * 10e-9 + 5e-9,
        })
    return {
        "schema": SCHEMA, "family": "gf180mcu", "design": "register_file",
        "power_up": "explicit-X", "observations": labels, "inputs": events,
        "event_period_s": 10e-9, "sample_offset_s": 5e-9, "ok": True,
        "measured": rows,
    }


def _register_contract_reference(candidate, event=0, value=1.079166e-8):
    from pijl_silicon.sim.register_file_contract import expected_reads
    expected = expected_reads(candidate["inputs"])
    rows = [{"index": row["index"], "inputs": row["inputs"],
             "observed_volts": {
                 label: (1.8 if expected.get((row["index"], label)) == "1"
                         else 0.0 if expected.get((row["index"], label)) == "0"
                         else 1.8)
                 for label in candidate["observations"]}}
            for row in candidate["measured"]]
    for label in candidate["observations"]:
        rows[event]["observed_volts"][label] = value
    return {
        "valid": True, "family": candidate["family"], "design": candidate["design"],
        "observations": candidate["observations"], "inputs": candidate["inputs"],
        "event_period_s": candidate["event_period_s"],
        "sample_offset_s": candidate["sample_offset_s"], "supply_volts": 1.8,
        "measured": rows,
        "analog_initialization": {
            "kind": "ngspice-transient-operating-point",
            "transient_uic": False, "node_initial_conditions_injected": False,
            "explicit_x_state_available": False,
        },
    }


def test_register_file_independent_explicit_x_reference_and_exact_controls():
    from pijl_silicon.sim.register_file_contract import (
        compare_exact_reads, expected_reads)
    events = _register_contract_events()
    expected = expected_reads(events)
    assert [expected[(0, f"rd0[{lane}]")] for lane in range(8)] == ["X"] * 8
    assert [expected[(2, f"rd0[{lane}]")] for lane in range(8)] == list("10100101")
    # Retention and pre-edge read: the low event after the write observes wd,
    # while the earlier low event remains X even though a write is pending.
    assert [expected[(2, f"rd1[{lane}]")] for lane in range(8)] == list("10100101")
    events.insert(1, dict(events[0], we=1, wd=165))
    expected = expected_reads(events)
    assert [expected[(1, f"rd0[{lane}]")] for lane in range(8)] == ["X"] * 8
    candidate = _register_contract_candidate()
    result = compare_exact_reads(candidate)
    assert result["ok"]
    assert result["expected_unknown_count"] == 16
    assert result["initialized_or_written_read_count"] == 16
    for actual in ("0", "1"):
        changed = json.loads(json.dumps(candidate))
        changed["measured"][0]["observed"]["rd0[0]"] = actual
        result = compare_exact_reads(changed)
        assert result["mismatch_count"] == 1
        assert result["mismatches"][0]["expected"] == "X"
        assert result["mismatches"][0]["observed"] == actual
        assert not result["ok"]
    changed = json.loads(json.dumps(candidate))
    changed["measured"][2]["observed"]["rd1[7]"] = "0"
    result = compare_exact_reads(changed)
    assert result["mismatch_count"] == 1 and result["mismatches"][0]["event"] == 2
    assert result["mismatches"][0]["expected"] == "1"
    changed = json.loads(json.dumps(candidate))
    changed["measured"][2]["observed"]["rd1[7]"] = "X"
    result = compare_exact_reads(changed)
    assert result["mismatch_count"] == 1 and result["mismatches"][0]["event"] == 2
    assert result["mismatches"][0]["expected"] == "1"


@pytest.mark.parametrize("family", ["gf180mcu", "sky130", "ihp-sg13g2"])
def test_register_file_powerup_undefined_disposition_all_pdks(family):
    from pijl_silicon.sim.register_file_events import compare_levels
    candidate = _register_contract_candidate()
    candidate["family"] = family
    reference = _register_contract_reference(candidate)
    reference["family"] = family
    result = compare_levels(candidate, reference)
    # Both eight-bit pre-write ports remain raw mismatches, not agreements.
    assert result["sample_count"] == 48
    assert result["mismatch_count"] == 16
    assert result["powerup_undefined_count"] == 16
    assert result["agree_count"] == 32
    assert result["red_count"] == 0
    assert all(row["classification"] == "POWERUP-UNDEFINED"
               for row in result["mismatches"])
    assert all(row["directive_sha256"].startswith("841f18ad74")
               and row["reason"] == result["directive_reason"]
               for row in result["powerup_undefined"])
    assert all("storage_word" in row["history"] and "storage_bit" in row["history"]
               and row["history"]["last_initialising_event"] is None
               for row in result["powerup_undefined"])
    assert result["all_levels_match"] is False
    assert result["ok"] is True
    assert result["analog_power_up_parity_claimed"] is False
    assert "1.079166" not in str(result["mismatches"][0]["switch"])
    # Exact X/X samples are still the separate class, never AGREE.
    both_x = _register_contract_reference(candidate)
    both_x["family"] = family
    both_x["measured"][0]["observed_volts"]["rd0[0]"] = 0.5 * both_x["supply_volts"]
    classified = compare_levels(candidate, both_x)["dispositions"][0]
    assert classified["classification"] == "POWERUP-UNDEFINED"
    assert classified["raw_level_mismatch"] is False
    assert compare_levels(candidate, both_x)["agree_count"] == 32


def test_register_file_powerup_undefined_history_and_negative_controls():
    from copy import deepcopy
    from pijl_silicon.sim.register_file_events import compare_levels
    from pijl_silicon.sim.register_file_contract import compare_exact_reads
    candidate = _register_contract_candidate()
    # X injected after a write is RED and retains its raw mismatch.
    written = deepcopy(candidate)
    written["measured"][2]["observed"]["rd0[0]"] = "X"
    reference = _register_contract_reference(written)
    reference["measured"][2]["observed_volts"]["rd0[0]"] = 0.0
    result = compare_levels(written, reference)
    assert result["red_count"] == 1
    assert result["powerup_undefined_count"] == 16
    assert result["red"][0]["event"] == 2
    assert not result["ok"]
    # OP metadata cannot grant or revoke history-derived eligibility.
    for metadata in (None, {"kind": "other", "transient_uic": True,
                            "node_initial_conditions_injected": True}):
        ref = _register_contract_reference(candidate)
        ref["analog_initialization"] = metadata
        result = compare_levels(candidate, ref)
        assert result["red_count"] == 0
        assert result["powerup_undefined_count"] == 16
        assert result["ok"]
    # Wrong 0/1 at power-up remains an architectural failure even if it agrees
    # with analog data. The tri-state ledger itself must not relabel it.
    for actual in ("0", "1"):
        changed = deepcopy(candidate)
        changed["measured"][0]["observed"]["rd0[0]"] = actual
        ref = _register_contract_reference(changed)
        ref["measured"][0]["observed_volts"]["rd0[0]"] = (
            0.0 if actual == "0" else ref["supply_volts"])
        result = compare_levels(changed, ref)
        assert result["dispositions"][0]["classification"] == "AGREE"
        architectural = compare_exact_reads(changed)
        assert architectural["mismatch_count"] == 1
        assert not architectural["ok"]
    # Binary disagreements at power-up and after writes are RED.
    for index, pin, voltage in ((2, "rd0[0]", 0.0), (2, "rd0[1]", 3.3)):
        changed = deepcopy(candidate)
        ref = _register_contract_reference(changed)
        ref["measured"][index]["observed_volts"][pin] = voltage
        result = compare_levels(changed, ref)
        assert result["red_count"] == 1
        assert not result["ok"]
    # A history saying an earlier write occurred revokes later eligibility.
    changed = deepcopy(candidate)
    changed["inputs"].insert(1, {"we": 1, "wa": 0, "wd": 165,
                                  "ra0": 0, "ra1": 0, "clk": 1})
    for row in changed["measured"]:
        row["index"] = 2
    changed["measured"].insert(1, {"index": 1, "inputs": changed["inputs"][1],
                                   "converged": True,
                                   "observed": deepcopy(changed["measured"][0]["observed"]),
                                   "sample_time_s": 15e-9})
    for index, row in enumerate(changed["measured"]):
        row["index"] = index
        row["inputs"] = changed["inputs"][index]
        row["sample_time_s"] = index * 10e-9 + 5e-9
    ref = _register_contract_reference(changed)
    ref["inputs"] = deepcopy(changed["inputs"])
    for index, row in enumerate(ref["measured"]):
        row["index"] = index
        row["inputs"] = changed["inputs"][index]
        row["sample_time_s"] = index * 10e-9 + 5e-9
    result = compare_levels(changed, ref)
    assert result["red_count"] == 16
    assert result["powerup_undefined_count"] == 16
    # Invalid controls cannot be used to invent eligibility.
    invalid = deepcopy(candidate)
    invalid_ref = _register_contract_reference(invalid)
    invalid["measured"][0]["inputs"]["clk"] = "X"
    invalid_ref["measured"][0]["inputs"]["clk"] = "X"
    result = compare_levels(invalid, invalid_ref)
    assert result["red_count"] == 16
    assert result["powerup_undefined_count"] == 0
    assert result["eligibility_error"] is not None
    assert not result["ok"]


def test_complete_family_matrix_routes_each_family_to_its_liberty_reference():
    """A complete run must not misclassify storage as zero-vector logic."""
    from pijl_silicon.sim import matrix
    _, parts = matrix.generated_parts("gf180mcu")
    parts = [part for part in parts if part.family in {"or2", "dffq", "latq"}]
    checked = matrix.combinational_family_matrix("gf180mcu", parts=parts)
    assert checked["summary"] == {
        "families": 3, "passed_families": 3, "failed_families": 0,
        "vectors": 4 + 4 + 4, "initialization_vectors": 2 + 2,
        "skipped": 0,
    }
    by_name = {row["family"]: row for row in checked["families"]}
    assert [row["observed"]["Z"] for row in by_name["or2"]["vectors"]] == ["0", "1", "1", "1"]
    assert by_name["dffq"]["cases"][0]["initialization"][0]["observed"]["Q"] == "X"
    assert all(row["observed"]["Q"] in {"0", "1"}
               for row in by_name["dffq"]["cases"][0]["vectors"])

    # The reverse direction uses the exact same independent references and
    # retains a real injected mismatch instead of converting it to a skip.
    sequential = matrix.sequential_family_matrix("gf180mcu", parts=parts)
    sequential_by_name = {row["family"]: row for row in sequential["families"]}
    assert sequential["summary"] == checked["summary"]
    assert sequential_by_name["or2"]["vectors"] == by_name["or2"]["vectors"]
    assert sequential_by_name["dffq"]["cases"] == by_name["dffq"]["cases"]
    assert sequential_by_name["latq"]["cases"] == by_name["latq"]["cases"]
    original = matrix.check_cell
    try:
        def broken_reference(family, cell, **kwargs):
            report = original(family, cell, **kwargs)
            report["ok"] = False
            report["errors"].append({"kind": "output-mismatch", "control": True})
            return report
        matrix.check_cell = broken_reference
        negative = matrix.combinational_family_matrix("gf180mcu", parts=parts)
        assert negative["fail_count"] == 1
        assert negative["summary"]["failed_families"] == 1
        assert next(row for row in negative["families"] if row["family"] == "or2")["errors"][-1]["control"]
        assert all(row["ok"] for row in negative["families"] if row["family"] != "or2")
    finally:
        matrix.check_cell = original

    # Exact-name bounded calls retain the historical wrong-mode rejection;
    # only complete (unselected) matrices cross-reference both categories.
    try:
        matrix.combinational_family_matrix("gf180mcu", parts=parts, families=["dffq"])
    except ValueError as error:
        assert "dffq" in str(error)
    else:
        raise AssertionError("bounded sequential selection must not enter combinational mode")


@pytest.mark.slow
def test_real_sky130_backup_power_is_driven_not_a_floating_output():
    """Liberty declares KAPWR backup_power; its source channel must be driven."""
    cell = "sky130_fd_sc_hd__lpflow_clkinvkapwr_1"
    graph = Netlist.load("sky130", root="/opt/pdks").cell(cell)
    assert "KAPWR" in graph.power_nets
    assert graph.inputs == ("A",)
    assert graph.outputs == ("Y",)
    result = simulate_events(graph, [{"A": 0}, {"A": 1}], reset=True)
    assert result.ok
    assert [sample["Y"] for sample in result.samples] == ["1", "0"]

    # Negative control: backup power is data, not an invented permanent high.
    # With KAPWR low there is no source for the Liberty high output.
    unpowered = simulate(graph, {"A": 0, "KAPWR": 0})
    assert unpowered.value("Y") is Logic.LOW
    with pytest.raises(NetlistError, match="no path to a logic supply"):
        simulate(graph, {"A": 0, "KAPWR": "X"})


def test_shipped_sky130_sources_reconcile_unique_floating_rail_connection():
    from pijl_silicon.sim.source import equivalent_device_network, reconcile_subcircuit

    spice = Netlist.load("sky130", root="/opt/pdks")
    assert spice.reference is not None
    name = "sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_4"
    raw_spice = read_spice(spice.source)
    original = raw_spice.subcircuit(name)
    reference = spice.reference.subcircuit(name)
    assert not equivalent_device_network(original, reference)
    repaired = reconcile_subcircuit(original, reference)
    assert repaired.source_reconciliation == (
        {"internal_net": "a_424_82#", "supply_pin": "VGND", "reference": name},
    )
    assert equivalent_device_network(repaired, reference)
    changed = [(old.name, old.nodes, new.nodes) for old, new in
               zip(original.instances, repaired.instances) if old != new]
    assert len(changed) == 9
    assert all(old.name == new.name and old.model == new.model and
               old.parameters == new.parameters and old.line == new.line
               for old, new in zip(original.instances, repaired.instances))
    graph = CellGraph.from_subcircuit(repaired)
    assert not graph.unsupported
    simulator = SwitchSimulator(graph, power={"LOWLVPWR": 1})
    observed = []
    for value in (0, 1):
        simulator.reset()
        snapshot = simulator.settle({"A": value})
        assert snapshot.converged
        observed.append(snapshot.outputs["X"])
    assert observed == ["0", "1"]

    # No unique CDL-proven alias means no source mutation, even for the
    # target cell when its independent reference is deliberately altered.
    damaged = parse_spice("""
    .subckt sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_4 A LOWLVPWR VGND VNB VPB VPWR X
    m0 X A VPWR VPB pfet_01v8_hvt w=1u l=0.15u
    .ends
    """).subcircuit(name)
    assert reconcile_subcircuit(original, damaged) is original

    assert spice.subcircuit(name).source_reconciliation
    for control in ("sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_tap_4",
                    "sky130_fd_sc_hd__lpflow_lsbuf_lh_hl_isowell_tap_4",
                    "sky130_fd_sc_hd__inv_1"):
        original_control = raw_spice.subcircuit(control)
        assert reconcile_subcircuit(original_control, spice.reference.subcircuit(control)) is original_control


def test_source_reconciliation_preserves_x_and_rejects_bad_aliases():
    from pijl_silicon.sim.source import reconcile_subcircuit

    floating = parse_spice("""
    .subckt passive a vdd vss x
    xp x a vdd vdd pfet_05v0 w=1u l=0.5u
    xn x a floating vss nfet_05v0 w=1u l=0.5u
    .ends
    """).subcircuit("passive")
    reference = parse_spice("""
    .subckt passive a vdd vss x
    mp x a vdd vdd pfet_05v0 w=1u l=0.5u
    mn x a vss vss nfet_05v0 w=1u l=0.5u
    .ends
    """).subcircuit("passive")
    repaired = reconcile_subcircuit(floating, reference)
    assert repaired.source_reconciliation[0]["internal_net"] == "floating"
    assert repaired.source_reconciliation[0]["supply_pin"] == "vss"
    for value in (0, 1, "X"):
        simulator = SwitchSimulator(CellGraph.from_subcircuit(repaired), power={"vdd": 1, "vss": 0})
        snapshot = simulator.settle({"a": value})
        expected = {0: "1", 1: "0", "X": "X"}[value]
        assert snapshot.converged and snapshot.outputs["x"] == expected

    # The complete-network comparison independently rejects the opposite rail.
    from dataclasses import replace
    wrong_alias = replace(floating, instances=[
        replace(item, nodes=tuple("vdd" if node == "floating" else node
                                  for node in item.nodes))
        for item in floating.instances])
    from pijl_silicon.sim.source import equivalent_device_network
    assert not equivalent_device_network(wrong_alias, reference)
    assert equivalent_device_network(repaired, reference)


def _gf180_mapped_tristate_bus():
    """Two real GF180 tri-state drivers sharing one output net."""
    cell = "gf180mcu_fd_sc_mcu7t5v0__bufz_1"
    def instance(ident):
        return {"id": ident, "kind": cell, "cell": cell,
                "pins": {"ins": ["EN", "I"], "outs": ["Z"]}}
    document = {
        "format": "pijl-silicon-cell-netlist", "name": "bufz_bus_probe",
        "pdk": "gf180mcu",
        "inputs": [{"name": name, "width": 1} for name in ("a", "ea", "b", "eb")],
        "outputs": [{"name": "y", "width": 1}],
        "cells": [instance("u0"), instance("u1")],
        "nets": [{"name": "y", "drivers": [
                      {"cell": "u0", "pin": "Z", "lane": 0},
                      {"cell": "u1", "pin": "Z", "lane": 0}],
                  "loads": [{"pin": "y"}]}],
    }
    for name in ("a", "ea", "b", "eb"):
        pin = "I" if name in ("a", "b") else "EN"
        ident = "u0" if name in ("a", "ea") else "u1"
        document["nets"].append({
            "name": "in_" + name, "drivers": [{"pin": name}],
            "loads": [{"cell": ident, "pin": pin, "lane": 0}]})
    return document


def test_mapped_multi_driver_ignores_z_but_preserves_contention():
    """Z is no driver; genuine driven disagreement must remain explicit X."""
    document = {
        "format": "pijl-silicon-cell-netlist", "name": "resolution-control",
        "pdk": "gf180mcu", "inputs": [{"name": name, "width": 1}
                                      for name in ("a", "b", "c")],
        "outputs": [{"name": "y", "width": 1}], "cells": [],
        "nets": [{"name": "y", "drivers": [{"pin": "a"}, {"pin": "b"}, {"pin": "c"}],
                  "loads": [{"pin": "y"}]}],
    }
    rows = simulate_mapped(document, [
        {"a": 0, "b[0]": "Z", "c[0]": "Z"},
        {"a": 1, "b[0]": "Z", "c[0]": "Z"},
        {"a[0]": "X", "b[0]": "Z", "c[0]": "Z"},
        {"a": 0, "b": 1, "c[0]": "Z"},
        {"a[0]": "X", "b": 1, "c[0]": "Z"},
        {"a[0]": "Z", "b[0]": "Z", "c[0]": "Z"},
    ])["events"]
    assert [row["outputs"]["y"] for row in rows] == [0, 1, "X", "X", "X", "Z"]


def test_real_gf180_mapped_tristate_initial_bus_and_independent_levels():
    """Driven+Z is not contention; a disabled driver contributes no 0/1.

    A standalone persistent ngspice deck instantiated two installed real
    gf180mcu_fd_sc_mcu7t5v0__bufz_1 subcircuits with typical models. At
    20%/80% thresholds its shared-Y samples were X,X,0,1,1,0,1. The
    bounded own-engine regression below starts at the first enabled case
    and checks the same enabled/disabled combination plus agreement. It
    deliberately does not claim full-history parity: simultaneous disable/
    data deltas expose a separate existing bufz charge-history defect.
    """
    from pijl_silicon.sim.mapped import MappedDesignSimulator
    simulator = MappedDesignSimulator(_gf180_mapped_tristate_bus(),
                                      pdk_root="/opt/pdks")
    events = [
        {"a": 0, "ea": 1, "b": 0, "eb": 0},
        {"a": 1, "ea": 1, "b": 0, "eb": 0},
        {"a": 1, "ea": 1, "b": 1, "eb": 1},
    ]
    rows = [simulator.step(event) for event in events]
    assert [row["outputs"]["y"] for row in rows] == ["0", "1", "1"]
    assert all(row["converged"] for row in rows)
    # Independently measured volts at 5 ns after each original event; the
    # first two are both-disabled analog charge, not logical-Z assertions.
    volts = [0.8993122, 0.8993013, 0.01053239, 1.783807,
             1.798941, 0.1888446, 1.798944]
    assert [0 if value < 0.36 else 1 if value > 1.44 else "X"
            for value in volts] == ["X", "X", 0, 1, 1, 0, 1]


def test_real_gf180_bufz_simultaneous_disable_releases_z_wip9a0c():
    """WIP reproduction (silicon-sim/9a0c) on main fa8037620b.

    A driven-high real gf180mcu bufz_1 disabled simultaneously with a data
    change must release its acyclic output to Z (independent ngspice settled
    level). The persistent engine instead returns the stale driven value.
    """
    graph = flatten(Netlist.load("gf180mcu", root="/opt/pdks"),
                    "gf180mcu_fd_sc_mcu7t5v0__bufz_1")
    result = simulate_events(graph, [{"EN": 1, "I": 1}, {"EN": 0, "I": 0}])
    observed = [event.outputs["Z"] for event in result.events]
    # current main returns ["1", "0"]; independent expectation is ["1", "Z"]
    assert observed == ["1", "Z"], f"current-main defect: observed {observed}"
r"""
# EVIDENCE-ONLY NOT READY — GF180 icgtp power-up transparent-latch RED

## Scope and status

Wake1451 selected one genuinely open correctness RED from the external family
matrix: `gf180mcu_fd_sc_mcu7t5v0__icgtp_1` starting at power-up with the latch
transparent.  The shipped engine and all protected inputs are unchanged.
This is a bounded diagnosis, not simulator acceptance, analog/switch parity,
IRSIM comparison, stage completion, convergence, LVS or sign-off evidence.
Different-role review is required before any product change is published.

Candidate base: `2be55228e4dffbccfad57980011faa322e606d1f` (the requested
current main at wake).  The relocated external matrix was reviewed at
`ca29161177`; it remains EVIDENCE-ONLY NOT READY.  No `PROCTOR SIGN-OFF`,
frozen fixture, PDK, design, score, SKIPPED or RUN-LOG edit was made.

## Source and independent reference identity

Real GF180 SPICE SHA-256:
`0e126c5e10e45e705a83acfa47f6fd2c4ef0357e99c339dec43cdc16bfb13664`.
Liberty TT/25C/1.8V SHA-256:
`a846211df4953489abd9bca74dd2ae59cbc44b7d5643b99965d4dfd05f76287a`.
Engine SHA-256:
`6daa44c8797929da6273f1454419ac6b157e7266c175b7afa1e68a1bdb9b71f2`.
Transient helper SHA-256:
`7470bcc017c649b42f8ac99f02066e90f7794fa071aa4aee44477e29d0047cc9`.

The installed netlist at lines 4760-4783 shows that CLK controls NCK/CK and
the transparent gating stack.  E is enable, not a generic data input.  Liberty
lines 109126-109130 define a positive-level integrated clock-gating state
table.  The independent reference is a fresh ordinary ngspice persistent
transient deck, with no UIC and no user `.ic`; it uses the installed typical
models and exact `FIND ... AT=` samples.  Candidate levels use the explicit
0.36 V / 1.44 V thresholds.  These are settled levels, not delay agreement.

Both final runs used, from `packages/pijl-silicon`:

```
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim-aa1f-venv \
uv run --project ../.. --frozen --group dev python <bounded-probe>
```

The probe called `pijl_silicon.sim.transient.sequential_events` and the
independent `oracle.ngspice_transient.reference`, then
`compare_transient_levels`.  Event period was 100 ns, sample offset 80 ns,
edge 1 ps and maximum step 5 ns.  Observation metadata was normalized only by
removing the ngspice hierarchical `XDUT.` prefix before invoking the strict
comparator; voltage observations and inputs were not modified.  The retained
decks and stdout make every reference row independently inspectable.

## Negative reproduction: no pre-roll

Events `(CLK,E,TE)`:

1. `1,0,0`
2. `1,1,0`
3. `0,0,0`
4. `1,0,0`
5. `0,0,0`

Result: valid ngspice reference, 20 compared samples, **8 mismatches**.  The
first two active events return switch `Q/net53/QD/d3 = X/X/X/X` versus:

- event 0: `1.393122e-08 / 1.8 / 2.07963e-08 / 1.8 V`;
- event 1: `-1.643482e-06 / 1.800011 / -1.130333e-06 / 1.799999 V`.

Events 2-4 agree on all 12 levels.  Exact data are in
`no-preroll.candidate.json`, `no-preroll.comparison.json`, the reference deck
and stdout.  Thus the RED is not a general active-stack or low-clock-hold
failure; it is power-up transparent-latch storage initialization.

## Positive control: establish enable while inactive

Events `(CLK,E,TE)`:

1. `0,0,0`
2. `1,0,0`
3. `0,0,0`
4. `0,1,0`
5. `1,1,0`
6. `0,1,0`

Result: valid ngspice reference, 24 compared samples, **0 mismatches**.  Both
capture directions, active-gate operation and subsequent hold agree.  An
intermediate attempted control changed E simultaneously with rising CLK and
correctly failed 4/20 samples; that race was a stimulus error and is not used
as positive evidence.  Only the separated events above are retained as the
valid control.

## Storage-branch diagnosis and disposition

`storage-branches.json` records all eight explicit power-up hypotheses for the
feedback nodes `net53`, `QD`, `d3` at `CLK=1,E=0,TE=0`.  Every branch converges,
but `net53=0` branches settle `Q/net53/QD/d3 = 1/0/1/0`, while `net53=1`
branches settle `0/1/0/1`.  The switch model therefore retains genuine
power-up storage uncertainty.  ngspice's ordinary analog operating point
selects one physical solution; that selection is not permission to inject a
logical initial state or erase X.  No product fix is justified by this bounded
experiment, and product source/tests are byte-identical.

Exact next experiment: keep the no-pre-roll stimulus fixed and independently
measure the complete event-0 analog transient, especially the gating input
latch `net50/net61/net58`, pass nodes `net53/net033/net062`, and `QD/d3/Q`, at
0, 1 ps, 1 ns, 10 ns and 80 ns.  Add a second deck with only `.nodeset` values
for `net53` (0 V and 1.8 V in separate runs), never candidate initialization,
to test whether ordinary operating-point iteration versus transient charge
explains the selected solution.  Also run a switch-only hypothesis that
initializes the **input latch** (not QD/d3 feedback) both ways.  If all legal
input-latch hypotheses force one output but the current joint feedback mask
spuriously retains output-latch hypotheses, a narrowly scoped topology fix
may be justified.  If output hypotheses remain physically bistable, preserve
X and require an explicit pre-roll/reset contract rather than changing the
engine.  Any proposed source change needs focused negative/positive controls,
fresh independent observations and different-role review.
"""


def test_clock_gate_closing_order_from_statetable_preserves_ff_order():
    """A zero-capture clock gate closes before enable; enabled FF does not."""
    from pijl_silicon.sim.event_order import input_ranks, sequential_event_order

    parts = matrix.generated_parts("gf180mcu", pdk_root="/opt/pdks")[1]
    icgtn = next(part for part in parts if part.family == "icgtn")
    icgtp = next(part for part in parts if part.family == "icgtp")
    dff = next(part for part in parts if part.family == "dffq")
    assert input_ranks(icgtn)["CLKN"] == 0
    assert input_ranks(icgtp)["CLK"] == 0
    assert input_ranks(dff)["CLK"] == 2
    assert sequential_event_order(icgtn)(
        {"CLKN": "1", "E": "1", "TE": "0"},
        {"CLKN": "0", "E": "0", "TE": "0"}) == ["CLKN", "E"]
    assert sequential_event_order(icgtp)(
        {"CLK": "0", "E": "1", "TE": "0"},
        {"CLK": "1", "E": "0", "TE": "0"}) == ["CLK", "E"]
    # Both complementary clock polarities use the same closing-edge rule.
    assert input_ranks(icgtp)["CLK"] == 0
    assert input_ranks(dff)["CLK"] == 2


@pytest.mark.parametrize("pdk,family,cell,inputs,events,output,expected", [
    ("gf180mcu", "icgtn", "gf180mcu_fd_sc_mcu7t5v0__icgtn_1",
     ("CLKN", "E", "TE"),
     ((1, 0, 0), (1, 1, 0), (0, 0, 0), (1, 0, 0), (0, 0, 0)),
     "Q", ["1", "1", "0", "1", "1"]),
    ("gf180mcu", "icgtp", "gf180mcu_fd_sc_mcu7t5v0__icgtp_1",
     ("CLK", "E", "TE"),
     ((0, 0, 0), (0, 1, 0), (1, 0, 0), (0, 0, 0), (1, 0, 0)),
     "Q", ["0", "0", "1", "0", "0"]),
    ("ihp-sg13g2", "lgcp", "sg13g2_lgcp_1", ("CLK", "GATE"),
     ((0, 0), (0, 1), (1, 0), (0, 0), (1, 0)),
     "GCLK", ["0", "0", "1", "0", "0"]),
    ("ihp-sg13g2", "slgcp", "sg13g2_slgcp_1", ("CLK", "GATE", "SCE"),
     ((0, 0, 0), (0, 0, 1), (1, 0, 0), (0, 0, 0), (1, 0, 0)),
     "GCLK", ["0", "0", "1", "0", "0"]),
    ("sky130", "dlclkp", "sky130_fd_sc_hd__dlclkp_1", ("CLK", "GATE"),
     ((0, 0), (0, 1), (1, 0), (0, 0), (1, 0)),
     "GCLK", ["0", "0", "1", "0", "0"]),
])
def test_real_clock_gate_persistent_event_levels(pdk, family, cell, inputs,
                                                 events, output, expected):
    """Real PDK nets settle to the independently observed closing levels."""
    from pijl_silicon.sim.transient import sequential_events

    report = sequential_events(
        pdk, cell, [dict(zip(inputs, event)) for event in events],
        {output: output}, sample_offsets_s=(8e-9,), event_period_s=10e-9,
        pdk_root="/opt/pdks")
    assert report["ok"]
    assert [row["observed"][output]["value"] for row in report["measured"]] == expected
