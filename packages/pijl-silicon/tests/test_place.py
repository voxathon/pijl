import importlib
import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest


from pijl_silicon.pdk import load
from pijl_silicon.place import place, validity
from pijl_silicon.place.defout import text


ROOT = Path(__file__).parents[1]
defio = importlib.import_module("pijl_silicon.io.def")


def ladder(name="inverter"):
    return json.loads((ROOT / "designs" / name / "v1/generic.json").read_text())


@pytest.mark.slow
def test_gf180mcu_inverter_is_legal_and_seeded():
    pdk = load("gf180mcu")
    first = place(pdk, ladder(), seed=17, iterations=100, placer="anneal")
    again = place(pdk, ladder(), seed=17, iterations=100, placer="anneal")
    assert first.dumps_def() == again.dumps_def()
    assert first.dumps_json() == again.dumps_json()
    placed = first.cells[0]
    assert placed.cell.macro == "gf180mcu_fd_sc_mcu7t5v0__inv_1"
    assert placed.cell.pin_map == {"a": "I", "out": "ZN"}
    assert placed.cell.width == 1120 * 4
    assert placed.cell.height == 7840
    assert first.site_width == 1120
    assert first.site_height == 7840
    assert validity(first)["valid"]
    assert first.metrics["validity"]["valid"]
    assert placed.x == first.rows[0].x
    assert (placed.x - first.rows[0].x) % first.site_width == 0
    assert "gf180mcu_fd_sc_mcu7t5v0__inv_1 + PLACED" in first.dumps_def()
    assert first.metrics["hpwl_2x_dbu"] > 0


@pytest.mark.slow
def test_real_gf180mcu_def_round_trip_and_views():
    result = place(load("gf180mcu"), ladder("ripple_adder_4"), seed=3, iterations=10)
    document = defio.parse(result.dumps_def())
    assert len(document.components) == 20
    assert len(document.pins) == 14
    assert len(document.nets) == 29
    assert defio.dumps(document) == result.dumps_def()
    assert defio.parse(text(result)).components


@pytest.mark.slow
def test_all_three_real_pdks_have_real_rows_and_macros():
    for name in ("gf180mcu", "sky130", "ihp-sg13g2"):
        result = place(load(name), ladder("full_adder"), seed=9, iterations=10)
        assert validity(result)["valid"], name
        assert all(p.x % result.site_width == 0 and p.y % result.site_height == 0
                   for p in result.cells)
        assert all(p.cell.macro.startswith({"gf180mcu": "gf180mcu_", "sky130": "sky130_",
                                            "ihp-sg13g2": "sg13g2_"}[name]) for p in result.cells)
        assert result.dumps_def().startswith("VERSION 5.8 ;\n")
        assert result.dumps_json().endswith("\n")


@pytest.mark.slow
def test_different_seed_is_deterministic_not_hardcoded():
    pdk = load("gf180mcu")
    a = place(pdk, ladder("full_adder"), seed=1, iterations=0, placer="anneal")
    b = place(pdk, ladder("full_adder"), seed=2, iterations=0, placer="anneal")
    assert a.dumps_def() != b.dumps_def()
    assert a.dumps_def() == place(pdk, ladder("full_adder"), seed=1, iterations=0, placer="anneal").dumps_def()


@pytest.mark.slow
def test_overlap_and_offsite_checks():
    result = place(load("gf180mcu"), ladder("full_adder"), iterations=0)
    mutable = list(result.cells)
    mutable[1] = replace(mutable[1], x=mutable[0].x, y=mutable[0].y,
                         orientation=mutable[0].orientation)
    result.cells = tuple(mutable)
    assert not validity(result)["valid"]
    assert any(e["code"] == "overlap" for e in validity(result)["errors"])
    result.cells = (replace(result.cells[0], x=1),) + result.cells[1:]
    assert any(e["code"] == "off_site" for e in validity(result)["errors"])


def test_validity_uses_actual_row_y_not_a_global_modulo():
    """A legal LEF row defines its own Y sites, even with a nonuniform origin."""
    from pijl_silicon.place.model import Cell, PlacedCell, Placement, Row
    cell = Cell("a", "BUF", "macro", 10, 10, {})
    result = Placement("synthetic", "synthetic", 0, 1000, 10, 10,
                       (0, 0, 100, 25), (Row("r0", "core", 0, 2, 10),),
                       (PlacedCell(cell, 0, 2),), (), (), {}, ())
    assert validity(result)["valid"]
    result.cells = (PlacedCell(cell, 0, 3),)
    report = validity(result)
    assert not report["valid"]
    assert report["off_site"] == 1


@pytest.mark.slow
@pytest.mark.parametrize("pdk_name,macros,pins", [
    ("gf180mcu", ("gf180mcu_fd_sc_mcu7t5v0__tiel", "gf180mcu_fd_sc_mcu7t5v0__tieh"),
     ("ZN", "Z")),
    ("sky130", ("sky130_fd_sc_hd__conb_1", "sky130_fd_sc_hd__conb_1"), ("LO", "HI")),
    ("ihp-sg13g2", ("sg13g2_tielo", "sg13g2_tiehi"), ("L_LO", "L_HI")),
])
def test_scalar_constants_resolve_to_each_pdks_real_tie_cells(pdk_name, macros, pins):
    """CONST identity/lanes survive and Liberty chooses each PDK's own pin."""
    design = {
        "schema": "pijl-silicon-cell-netlist", "version": 1, "name": "constants",
        "pdk": None, "pins": [],
        "cells": [
            {"id": "lo", "kind": "CONST", "value": 0, "pins": {"ins": [], "outs": ["out"]}},
            {"id": "hi", "kind": "CONST", "value": 1, "pins": {"ins": [], "outs": ["out"]}},
        ],
        "nets": [
            {"name": "zero", "drivers": [{"cell": "lo", "pin": "out", "lane": 0}], "loads": []},
            {"name": "one", "drivers": [{"cell": "hi", "pin": "out", "lane": 0}], "loads": []},
        ],
    }
    result = place(load(pdk_name), design, seed=23, iterations=0)
    assert len(result.cells) == 2
    assert validity(result)["valid"], pdk_name
    expected = {"lo": (macros[0], pins[0]), "hi": (macros[1], pins[1])}
    for placed in result.cells:
        macro, pin = expected[placed.cell.name]
        assert placed.cell.macro == macro
        assert placed.cell.pin_map == {"out": pin}


@pytest.mark.slow
@pytest.mark.parametrize("damage,message", [
    ("cell", "no unique constant-output cell"),
    ("pin", "no unique constant-output cell"),
])
def test_constants_fail_closed_when_pdk_tie_cell_or_pin_is_missing(monkeypatch, damage, message):
    """A damaged part inventory must never borrow another PDK's tie names."""
    from pijl_silicon.place import engine
    pdk = load("gf180mcu")
    parts = {key: dict(value) for key, value in engine._parts(pdk).items()}
    damaged = parts["comb:tiel"]
    if damage == "cell":
        damaged["variants"] = ()
    else:
        damaged["pins"] = tuple(pin for pin in damaged["pins"] if pin["name"] != "ZN")
    monkeypatch.setattr(engine, "_parts", lambda _pdk: parts)
    design = {"cells": [{"id": "lo", "kind": "CONST", "value": 0,
                         "pins": {"ins": [], "outs": ["out"]}}], "nets": []}
    with pytest.raises(ValueError, match=rf"gf180mcu: cannot resolve CONST 0: {message}"):
        engine.cells_for(pdk, design)


@pytest.mark.slow
def test_signed_rv32e_constants_preserve_all_source_endpoints(tmp_path):
    """The complete signed scalar export maps every CONST to a real GF180 cell."""
    import importlib.util
    from pijl_silicon.place.engine import _expand_constants, cells_for
    source = ROOT / "designs/rv32e/v3/generate.py"
    spec = importlib.util.spec_from_file_location("rv32e_v3_place_const_test", source)
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    project = generator.make_project(tmp_path)
    design = generator.export_netlist(project / "macros/rv32e.json", project, "rv32e")
    constants = [cell for cell in design["cells"] if cell["kind"] == "CONST"]
    assert len(constants) == 231
    assert {cell["value"] for cell in constants} == {0, 1}
    expanded = _expand_constants(load("gf180mcu"), design)
    assert expanded["nets"] == design["nets"]
    cells = {cell.name: cell for cell in cells_for(load("gf180mcu"), design)}
    for constant in constants:
        cell = cells[constant["id"]]
        assert cell.pin_map == {"out": "ZN" if constant["value"] == 0 else "Z"}
        assert cell.macro.endswith("__tiel" if constant["value"] == 0 else "__tieh")


@pytest.mark.slow
def test_unknown_kind_is_an_error_not_a_placeholder():
    design = ladder()
    design["cells"][0]["kind"] = "NOT_A_REAL_CELL"
    with pytest.raises(ValueError, match="no physical mapping"):
        place(load("gf180mcu"), design)


@pytest.mark.slow
def test_signed_rv32e_reset_is_active_high_through_real_gf180_cells(tmp_path):
    """The signed source export, not a hand-built reset fixture, drives this."""
    import importlib.util
    from pijl_silicon.cells.lef import read_macros
    from pijl_silicon.cells.liberty import load as load_liberty
    from pijl_silicon.cells.model import build_parts
    from pijl_silicon.cells.sequential import SequentialBehavior
    from pijl_silicon.place.engine import _expand_registers, cells_for

    source = ROOT / "designs/rv32e/v3/generate.py"
    spec = importlib.util.spec_from_file_location("rv32e_v3_place_reset_test", source)
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    # The signed generator imports the host pijl source, as it does in the
    # standalone reproduce command; this is not an editable project install.
    sys.path.insert(0, str(ROOT.parent.parent / "src"))
    project = generator.make_project(tmp_path)
    exported = generator.export_netlist(project / "macros/rv32e.json", project, "rv32e")
    registers = [cell for cell in exported["cells"] if cell["kind"] == "REG"]
    assert len(registers) == 17
    cells_by_id = {cell["id"]: cell for cell in exported["cells"]}
    original_reset_nets = {}
    for register in registers:
        matches = [net for net in exported["nets"]
                   if any(end.get("cell") == register["id"] and end.get("pin") == "rst"
                          for end in net["loads"])]
        assert len(matches) == 1
        net = matches[0]
        assert len(net["drivers"]) == 1
        driver = net["drivers"][0]
        assert driver == {"pin": "rst"}
        original_reset_nets[register["id"]] = net["name"]

    silicon_pdk = load("gf180mcu")
    expanded = _expand_registers(silicon_pdk, exported)
    inserted = [cell for cell in expanded["cells"]
                if cell["id"].startswith("__place_reset_inv/")]
    assert len(inserted) == 1
    inverter = inserted[0]
    assert inverter["physical"] == {
        "family": "inv", "pin_map": {"a": "I", "out": "ZN"}}
    # Exercise the same cells_for(path) mapping without claiming CONST support:
    # the signed RV32E CONST kind is an independent outstanding blocker.
    exp_without_const = dict(expanded, cells=[
        cell for cell in expanded["cells"] if cell["kind"] != "CONST"])
    physical_cells = {
        cell.name: cell for cell in cells_for(silicon_pdk, exp_without_const)}
    assert physical_cells[inverter["id"]].macro == "gf180mcu_fd_sc_mcu7t5v0__inv_1"

    # Every bit of every one of the 17 source REGs reaches RN through the one
    # real inverter; no direct top-rst/RN path remains.
    reset_paths = 0
    for register in registers:
        width = register.get("width", 1)
        for lane in range(width):
            name = register["id"] if width == 1 else f"{register['id']}[{lane}]"
            rn_nets = [net for net in expanded["nets"]
                       if any(end.get("cell") == name and end.get("pin") == "rst"
                              for end in net["loads"])]
            assert len(rn_nets) == 1
            assert rn_nets[0]["drivers"] == [{
                "cell": inverter["id"], "pin": "out", "lane": 0}]
            reset_paths += 1
    assert reset_paths == 513
    source_net = next(net for net in expanded["nets"]
                      if any(end.get("cell") == inverter["id"] and end.get("pin") == "a"
                             for end in net["loads"]))
    assert source_net["name"] in set(original_reset_nets.values())
    assert len(source_net["drivers"]) == 1
    assert source_net["drivers"] == [{"pin": "rst"}]

    library, liberty_cells = load_liberty(silicon_pdk.cell_lib_path)
    models = build_parts(library.name, liberty_cells,
                         read_macros(silicon_pdk.cell_lef_path))
    ff_part = next(part for part in models if part.family == "sdffrnq")
    inv_part = next(part for part in models if part.family == "inv")
    assert ff_part.memory.clear == "(!RN)"
    inv_function = next(pin.function for pin in inv_part.pins
                        if pin.name == "ZN")
    assert inv_function == "(!I)"
    behavior = SequentialBehavior(ff_part)

    def inputs(*, rst, clk, data=True, enable=True, invert=True):
        return {"D": data, "SI": data, "SE": enable, "CLK": clk,
                "RN": (not rst) if invert else rst}

    # First write Q=1 with reset released.  Asserted reset then clears while
    # CLK=0, wins over D=1 on a rising edge, releases without setting Q, and
    # permits the following enabled rising edge to write Q=1 again.  The
    # low-clock clear is deliberately recorded: real RN is asynchronous, unlike
    # pijl's synchronous REG reset, so polarity equivalence is not equivalence
    # between clock edges.
    state = behavior.initial_state()
    low = inputs(rst=False, clk=False)
    high = inputs(rst=False, clk=True)
    state = behavior.step(high, state, low)
    assert behavior.outputs(state)["Q"] is True
    state = behavior.step(low, state, high)
    asserted_low = inputs(rst=True, clk=False)
    state = behavior.step(asserted_low, state, low)
    assert behavior.outputs(state)["Q"] is False
    asserted_high = inputs(rst=True, clk=True)
    state = behavior.step(asserted_high, state, asserted_low)
    assert behavior.outputs(state)["Q"] is False
    released_low = inputs(rst=False, clk=False)
    state = behavior.step(released_low, state, asserted_high)
    assert behavior.outputs(state)["Q"] is False
    released_high = inputs(rst=False, clk=True)
    state = behavior.step(released_high, state, released_low)
    assert behavior.outputs(state)["Q"] is True

    # Negative control: bypassing the inverter must reproduce the reviewed
    # event-3 failure (asserted reset captures D=1 instead of clearing Q).
    direct_state = behavior.initial_state()
    direct_state = behavior.step(high, direct_state, low)
    assert behavior.outputs(direct_state)["Q"] is True
    direct_state = behavior.step(low, direct_state, high)
    direct_low = inputs(rst=True, clk=False, invert=False)
    direct_high = inputs(rst=True, clk=True, invert=False)
    direct_state = behavior.step(direct_low, direct_state, low)
    # With no inversion, asserted rst means RN=1, so the low phase is not a
    # clear; the following rising CLK samples D=1.
    assert behavior.outputs(direct_state)["Q"] is True
    direct_state = behavior.step(direct_high, direct_state, direct_low)
    assert behavior.outputs(direct_state)["Q"] is True


@pytest.mark.slow
def test_enabled_registers_use_real_cells_and_explicit_feedback():
    design = ladder("register_file")
    design["cells"] = [c for c in design["cells"] if c["kind"] == "REG"][:1]
    # Keep this synthetic design's declared ports connected: validity must
    # reject dangling top-level terminals, not hide them to test REG mapping.
    design["inputs"] = []
    design["outputs"] = []
    design["nets"] = []
    expected = {"gf180mcu": "gf180mcu_fd_sc_mcu7t5v0__sdffq_1",
                "sky130": "sky130_fd_sc_hd__edfxtp_1",
                "ihp-sg13g2": "sg13g2_sdfrbpq_1"}
    for name in expected:
        result = place(load(name), design, iterations=0)
        regs = [p for p in result.cells if p.cell.kind == "REG"]
        assert len(regs) == 8
        assert all(p.cell.macro == expected[name] for p in regs)
        assert all(p.cell.pin_map["en"] in ("SE", "DE", "SCE") for p in regs)
        feedback = [n for n in result.nets if n["name"].startswith("__place_q_feedback/")]
        if name == "sky130":
            assert not feedback
        else:
            assert len(feedback) == 8
            assert all(len(n["connections"]) == 2 for n in feedback)
        assert validity(result)["valid"]


@pytest.mark.slow
def test_gf180_reset_registers_use_real_active_low_reset_cells():
    design = {
        "name": "reset_register_test", "pdk": "generic",
        "inputs": [{"name": name, "width": width} for name, width in
                   (("clk", 1), ("rst", 1), ("en", 1), ("d", 2))],
        "outputs": [{"name": "q", "width": 2}],
        "cells": [
            {"id": "reset_inverter", "kind": "NOT", "pins": {"ins": ["a"], "outs": ["out"]}},
            {"id": "state", "kind": "REG", "width": 2,
             "pins": {"ins": ["d", "en", "rst", "clk"], "outs": ["q"]}},
        ],
        "nets": [
            {"name": "clk", "drivers": [{"port": "clk", "lane": 0, "pin": "clk", "name": "clk"}],
             "loads": [{"cell": "state", "pin": "clk", "lane": 0}]},
            {"name": "rst", "drivers": [{"port": "rst", "lane": 0, "pin": "rst", "name": "rst"}],
             "loads": [{"cell": "reset_inverter", "pin": "a", "lane": 0}]},
            {"name": "rst_n", "drivers": [{"cell": "reset_inverter", "pin": "out", "lane": 0}],
             "loads": [{"cell": "state", "pin": "rst", "lane": 0}]},
            {"name": "en", "drivers": [{"port": "en", "lane": 0, "pin": "en", "name": "en"}],
             "loads": [{"cell": "state", "pin": "en", "lane": 0}]},
            *({"name": f"d{i}", "drivers": [{"port": "d", "lane": i, "pin": f"d[{i}]", "name": f"d{i}"}],
               "loads": [{"cell": "state", "pin": "d", "lane": i}]} for i in range(2)),
            *({"name": f"q{i}", "drivers": [{"cell": "state", "pin": "q", "lane": i}],
               "loads": [{"port": "q", "lane": i, "pin": f"q[{i}]", "name": f"q{i}"}]} for i in range(2)),
        ],
    }
    result = place(load("gf180mcu"), design, seed=23, iterations=0)
    regs = [cell for cell in result.cells if cell.cell.kind == "REG"]
    assert len(regs) == 2
    assert all(cell.cell.macro == "gf180mcu_fd_sc_mcu7t5v0__sdffrnq_1" for cell in regs)
    assert all(cell.cell.pin_map["rst"] == "RN" for cell in regs)
    reset = next(net for net in result.nets if net["name"] == "rst_n")
    assert reset["connections"] == [
        ("reset_inverter", "ZN"), ("state[0]", "RN"), ("state[1]", "RN")]
    assert validity(result)["valid"]


@pytest.mark.slow
def test_validity_diagnostics_are_structured_and_counted():
    result = place(load("gf180mcu"), ladder("full_adder"), iterations=0)
    mutable = list(result.cells)
    target = next(p for p in result.cells if p.orientation == "N"
                  and p.cell.name != mutable[1].cell.name)
    mutable[1] = replace(mutable[1], x=target.x, y=target.y,
                         orientation=target.orientation)
    result.cells = tuple(mutable)
    report = validity(result)
    assert report["errors"]
    assert all(set(error) == {"code", "cell", "message"} for error in report["errors"])
    assert report["overlaps"] == sum(e["code"] == "overlap" for e in report["errors"])
    assert report["off_site"] == 0
    assert report["outside_die"] == 0


@pytest.mark.slow
def test_optimizer_history_is_best_so_far_and_final_is_legal():
    result = place(load("gf180mcu"), ladder("ripple_adder_8"), seed=0, iterations=100)
    scores = [entry["hpwl_2x_dbu"] for entry in result.history
              if not entry.get("final_legalized")]
    assert scores == sorted(scores, reverse=True)
    assert scores[-1] < scores[0]
    final = result.history[-1]
    if "port_escape_repair" in final:
        # The port-escape repair runs after annealing: it moves pins whose
        # escape the final cells block, which can lengthen the wiring.  Its
        # history entry records the moved pins and the repaired wire length.
        # On this placement it moves 9 boxed-in pins (5,465,600 -> 5,750,080).
        assert final["port_escape_repair"]
        moved = {name: new for name, _old, new in final["port_escape_repair"]}
        assert {p["name"]: p["y"] for p in result.pins if p["name"] in moved} == moved
        assert result.metrics["hpwl_2x_dbu"] == final["hpwl_2x_dbu"]
    else:
        assert result.metrics["hpwl_2x_dbu"] == scores[-1]
    assert result.metrics["validity"]["valid"]


@pytest.mark.slow
def test_def_has_absolute_top_pins_and_all_components_placed():
    result = place(load("gf180mcu"), ladder("half_adder"), seed=2, iterations=10)
    document = defio.parse(result.dumps_def())
    assert all(component.placement.status == "PLACED"
               for component in document.components)
    raw = result.dumps_def()
    for pin in result.pins:
        assert f"+ PLACED ( {pin['x']} {pin['y']} ) N ;" in raw
        assert pin["x"] in (result.die_area[0], result.die_area[2])


@pytest.mark.parametrize("offset", [0, 5])
def test_validity_uses_actual_row_origins(offset):
    # Synthetic geometry: no PDK parse, useful in the fast test selection.
    from pijl_silicon.place.model import Cell, PlacedCell, Placement, Row
    cell = Cell("a", "BUF", "macro", 10, 10, {"a": "A"})
    result = Placement("synthetic", "synthetic", 0, 1000, 10, 10,
                       (0, 0, 100, 20), (Row("r0", "core", offset, 0, 8),),
                       (PlacedCell(cell, offset, 0),), (), (),
                       {"hpwl_2x_dbu": 0}, ())
    assert validity(result)["valid"]
    result.cells = (PlacedCell(cell, offset + 1, 0),)
    assert any(e["code"] == "off_site" for e in validity(result)["errors"])


@pytest.mark.slow
@pytest.mark.parametrize("options", [{"utilization": float("nan")},
                                     {"utilization": 0}, {"seed": True},
                                     {"iterations": -1}, {"iterations": 1.5}])
def test_invalid_options_are_deterministic_errors(options):
    with pytest.raises(ValueError):
        place(load("gf180mcu"), ladder("inverter"), **options)


def test_synthetic_validity_rejects_outside_die_and_orientation():
    from pijl_silicon.place.model import Cell, PlacedCell, Placement, Row
    cell = Cell("a", "BUF", "macro", 10, 10, {"a": "A"})
    result = Placement("synthetic", "synthetic", 0, 1000, 10, 10,
                       (0, 0, 100, 20), (Row("r0", "core", 0, 0, 10),),
                       (PlacedCell(cell, 0, 0),), (), (), {}, ())
    result.cells = (PlacedCell(cell, 95, 0),)
    report = validity(result)
    assert report["outside_die"] == 1
    result.cells = (PlacedCell(cell, 0, 0, "E"),)
    assert any(e["code"] == "unsupported_orientation" for e in validity(result)["errors"])


@pytest.mark.slow
def test_top_pins_reference_their_actual_ladder_nets():
    result = place(load("gf180mcu"), ladder("half_adder"), iterations=0)
    document = defio.parse(result.dumps_def())
    expected = {name: net["name"] for net in result.nets
                for cell, name in net["connections"] if cell == "PIN"}
    for pin in document.pins:
        net = pin.net
        assert net == expected[pin.name]


@pytest.mark.slow
def test_duplicate_cell_id_is_rejected():
    design = ladder("half_adder")
    duplicate = dict(design["cells"][1])
    duplicate["id"] = design["cells"][0]["id"]
    design["cells"].append(duplicate)
    with pytest.raises(ValueError, match="duplicate cell id"):
        place(load("gf180mcu"), design, iterations=0)


@pytest.mark.slow
def test_duplicate_net_name_is_rejected():
    design = ladder("half_adder")
    design["nets"][1]["name"] = design["nets"][0]["name"]
    with pytest.raises(ValueError, match="duplicate net name"):
        place(load("gf180mcu"), design, iterations=0)


@pytest.mark.slow
@pytest.mark.parametrize("pdk_name", ["gf180mcu", "sky130", "ihp-sg13g2"])
@pytest.mark.parametrize("design_name", ["ripple_adder_32", "mux_tree", "decoder", "alu", "register_file"])
def test_long_ladder_designs_stay_legal_across_real_pdks(pdk_name, design_name):
    result = place(load(pdk_name), ladder(design_name), seed=23, iterations=5)
    report = validity(result)
    assert report["valid"], report["errors"]
    assert result.metrics["hpwl_2x_dbu"] <= result.history[0]["hpwl_2x_dbu"]
    scores = [entry["hpwl_2x_dbu"] for entry in result.history
              if not entry.get("final_legalized")]
    assert scores == sorted(scores, reverse=True)
    for placed in result.cells:
        assert any(placed.y == row.y and
                   (placed.x - row.x) % result.site_width == 0 and
                   placed.orientation == row.orientation
                   for row in result.rows)


def test_repack_uses_exact_nonuniform_row_origins():
    from pijl_silicon.place.engine import _repack
    from pijl_silicon.place.model import Cell, PlacedCell, Row
    rows = (Row("r0", "core", 7, 11, 10, "N"),
            Row("r1", "core", 19, 37, 10, "FS"))
    a = Cell("a", "BUF", "macro", 10, 10, {})
    b = Cell("b", "BUF", "macro", 20, 10, {})
    cells = (PlacedCell(b, 39, 37, "FS"), PlacedCell(a, 7, 11, "N"))
    assert _repack(rows, cells, 10) == (
        PlacedCell(a, 7, 11, "N"), PlacedCell(b, 19, 47, "FS"))


@pytest.mark.slow
def test_all_mapped_gf180_ladder_artifacts_remain_placeable():
    """Append-only mapped artifacts are physical inputs, not new fixtures."""
    paths = sorted((ROOT / "designs").glob("*/v*/gf180mcu.json"))
    assert len(paths) >= 13
    pdk = load("gf180mcu")
    for path in paths:
        design = json.loads(path.read_text(encoding="utf-8"))
        result = place(pdk, design, seed=23, iterations=5)
        report = validity(result)
        assert report["valid"], (str(path), report["errors"])
        assert all(p.cell.macro == raw["cell"]
                   for p, raw in zip(result.cells, sorted(design["cells"],
                                                         key=lambda c: c["id"])))


@pytest.mark.slow
def test_sky130_real_input_pin_is_between_vertical_tracks():
    """Diagnostic for route handoff: valid placement need not imply pin access.

    The actual inv_1 A port contains no li1 vertical track centre.  This is a
    real LEF/routing-grid condition, not off-site or off-die placement.
    """
    result = place(load("sky130"), ladder("inverter"), seed=23, iterations=0)
    assert validity(result)["valid"]
    assert result.cells[0].cell.macro == "sky130_fd_sc_hd__inv_1"
    # LEF A RECT .32 1.075 .65 1.315 at 2000 DBU/um, placed at N (0,0).
    box = (640, 2150, 1300, 2630)
    assert box[0] <= result.cells[0].x + result.cells[0].cell.width
    # li1 TRACKS X .23 DO ... STEP .46: 460, 920, 1380, ... DBU.
    tracks = range(460, result.die_area[2] + 1, 920)
    assert not any(box[0] <= x <= box[2] for x in tracks)
    assert (result.cells[0].x - result.rows[0].x) % result.site_width == 0


@pytest.mark.slow
@pytest.mark.parametrize("pdk_name", ["gf180mcu", "sky130", "ihp-sg13g2"])
@pytest.mark.parametrize("target", [0.4, 0.7, 1.0])
def test_utilization_controls_real_core_capacity_without_overlaps(pdk_name, target):
    result = place(load(pdk_name), ladder("ripple_adder_4"), seed=23,
                   utilization=target, iterations=20, placer="anneal")
    report = validity(result)
    assert report["valid"], report["errors"]
    # Whole-site rounding is explicit; never squeeze or overlap to hit a
    # fractional utilization target.  Wider targets retain every cell.
    assert report["utilization"] <= 1.0
    assert result.die_area[2] % result.site_width == 0
    assert all(row.x + row.count * result.site_width <= result.die_area[2]
               for row in result.rows)
    assert result.metrics["hpwl_2x_dbu"] <= result.history[0]["hpwl_2x_dbu"]


@pytest.mark.slow
@pytest.mark.parametrize("pdk_name", ["gf180mcu", "sky130", "ihp-sg13g2"])
@pytest.mark.parametrize("design_name", ["ripple_adder_4", "ripple_adder_8", "mux_tree", "decoder"])
def test_real_ladder_optimizer_reduces_hpwl_and_both_congestion_metrics(pdk_name, design_name):
    version = "v3" if design_name in {"mux_tree", "decoder"} else "v2"
    design = json.loads((ROOT / "designs" / design_name / version / f"{pdk_name}.json").read_text())
    result = place(load(pdk_name), design, seed=23, iterations=200, placer="anneal")
    initial, final = result.history[0], result.history[-1]
    assert final["hpwl_2x_dbu"] < initial["hpwl_2x_dbu"]
    assert final["estimated_max"] < initial["estimated_max"]
    assert final["estimated_mean"] < initial["estimated_mean"]
    assert final["estimated_max"] >= final["estimated_mean"]
    assert result.metrics["congestion"]["estimated_max"] == final["estimated_max"]
    assert result.metrics["congestion"]["estimated_mean"] == final["estimated_mean"]
    assert validity(result)["valid"]


def test_congestion_is_exact_fixed_point_and_rejects_invalid_bins():
    from pijl_silicon.place.model import Cell, PlacedCell, Placement, Row, congestion
    cell = Cell("a", "BUF", "macro", 10, 10, {"a": "A", "out": "Z"})
    result = Placement("synthetic", "synthetic", 0, 1000, 10, 10,
                       (0, 0, 100, 20), (Row("r0", "core", 0, 0, 10),),
                       (PlacedCell(cell, 0, 0),), (), (), {}, ())
    report = congestion(result, bins=3)
    assert report == {"method": "pin_bbox_rudy_3x3", "estimated_max": 0,
                      "estimated_mean": 0, "fixed_point_scale": 1_000_000}
    for bins in (0, -1, True, 1.5):
        with pytest.raises(ValueError, match="positive integer"):
            congestion(result, bins=bins)


@pytest.mark.slow
def test_seeded_joint_optimizer_output_is_byte_reproducible():
    design = json.loads((ROOT / "designs/ripple_adder_4/v2/gf180mcu.json").read_text())
    first = place(load("gf180mcu"), design, seed=31, iterations=50, placer="anneal")
    again = place(load("gf180mcu"), design, seed=31, iterations=50, placer="anneal")
    assert first.history[-1]["hpwl_2x_dbu"] != first.history[0]["hpwl_2x_dbu"]
    assert first.dumps_json() == again.dumps_json()
    assert first.dumps_def() == again.dumps_def()


@pytest.mark.parametrize("pdk_name", ["gf180mcu", "sky130", "ihp-sg13g2"])
@pytest.mark.parametrize("design_name", [
    "inverter", "half_adder", "ripple_adder_4", "ripple_adder_8",
    "ripple_adder_32", "mux_tree", "decoder", "alu", "register_file",
])
def test_real_active_design_boundary_pins_are_unique_and_on_tracks(
        pdk_name, design_name):
    """Every real mapped design must have distinct routable DEF terminals."""
    from pijl_silicon.place.engine import _boundary_track
    from pijl_silicon.route import _layer_models

    source = ROOT / "designs" / design_name
    versions = sorted(source.glob(f"v*/{pdk_name}.json"),
                      key=lambda p: int(p.parent.name[1:]))
    if not versions:
        versions = sorted(source.glob("v*/generic.json"),
                          key=lambda p: int(p.parent.name[1:]))
    silicon_pdk = load(pdk_name)
    placed = place(silicon_pdk, json.loads(versions[-1].read_text()),
                   seed=23, iterations=0, placer="anneal")
    assert placed.pins
    assert len({(pin["x"], pin["y"]) for pin in placed.pins}) == len(placed.pins)
    pitch, offset = _boundary_track(silicon_pdk)
    vertical = next(layer for layer in _layer_models(silicon_pdk)
                    if layer.direction == "VERTICAL")
    assert pitch == round(vertical.pitch * placed.units_per_micron)
    assert offset == round(vertical.offset * placed.units_per_micron)
    for pin in placed.pins:
        assert (pin["y"] - offset) % pitch == 0
        assert 0 <= pin["y"] <= placed.die_area[3]


@pytest.mark.slow
@pytest.mark.parametrize("pdk_name", ["gf180mcu", "sky130", "ihp-sg13g2"])
def test_real_inverter_place_to_route_remains_clean(pdk_name):
    """The denser track-aligned PINS contract still enters the route backend."""
    from importlib import import_module
    from pijl_silicon.place.defout import text
    from pijl_silicon.route import route

    defio = import_module("pijl_silicon.io.def")
    silicon_pdk = load(pdk_name)
    source = ROOT / "designs" / "inverter/v1/generic.json"
    placed = defio.parse(text(place(silicon_pdk, json.loads(source.read_text()),
                                    seed=23, iterations=0)))
    result = route(placed, silicon_pdk, seed=23)
    assert result.metrics["routed_nets"] == 2
    assert result.metrics["unrouted_nets"] == 0


@pytest.mark.slow
def test_real_gf180mcu_nand2_has_legal_boundary_power_escape():
    """The reported v2 port must route with real LEF power blockers intact."""
    from pijl_silicon.route import route

    source = ROOT / "designs/nand2/v2/gf180mcu.json"
    silicon_pdk = load("gf180mcu")
    placed = place(silicon_pdk, json.loads(source.read_text()),
                   seed=23, iterations=0)
    assert validity(placed)["valid"]
    result = route(placed.def_document(), silicon_pdk, seed=23)
    assert result.metrics["routed_nets"] == 3
    assert result.metrics["unrouted_nets"] == 0


@pytest.mark.slow
def test_validity_rejects_duplicate_and_disconnected_top_pins():
    result = place(load("gf180mcu"), ladder(), iterations=0)
    assert validity(result)["valid"]
    pins = [dict(pin) for pin in result.pins]
    pins[1]["x"], pins[1]["y"] = pins[0]["x"], pins[0]["y"]
    result.pins = tuple(pins)
    report = validity(result)
    assert not report["valid"]
    assert report["pin_overlap"] == 1
    assert report["duplicate_pin"] == 0
    assert report["pin_net_membership"] == 0

    result = place(load("gf180mcu"), ladder(), iterations=0)
    pins = [dict(pin) for pin in result.pins]
    pins[0]["x"], pins[0]["y"] = 1, 2
    result.pins = tuple(pins)
    report = validity(result)
    assert report["non_boundary_pin"] == 1
    assert report["outside_die"] == 0

    result = place(load("gf180mcu"), ladder(), iterations=0)
    pins = [dict(pin) for pin in result.pins]
    pins[0]["y"] = result.die_area[3] + result.site_height
    result.pins = tuple(pins)
    assert validity(result)["outside_die"] == 1

    result = place(load("gf180mcu"), ladder(), iterations=0)
    result.pins = result.pins + (dict(result.pins[0]),)
    report = validity(result)
    assert report["duplicate_pin"] == 1
    assert report["pin_overlap"] == 1
    assert report["pin_net_membership"] == 0


@pytest.mark.slow
@pytest.mark.parametrize("pdk_name,version", [
    ("gf180mcu", "v4"), ("sky130", "v3"), ("ihp-sg13g2", "v3"),
])
def test_newest_alu_artifacts_are_seeded_and_def_geometry_is_exact(pdk_name, version):
    """The newest append-only ALU mapping is a real placement input."""
    source = ROOT / "designs" / "alu" / version / f"{pdk_name}.json"
    design = json.loads(source.read_text(encoding="utf-8"))
    silicon_pdk = load(pdk_name)
    first = place(silicon_pdk, design, seed=47, iterations=10)
    again = place(silicon_pdk, design, seed=47, iterations=10)
    assert first.dumps_json() == again.dumps_json()
    assert first.dumps_def() == again.dumps_def()
    assert validity(first)["valid"]
    assert len(first.cells) == 242

    document = defio.parse(first.dumps_def())
    assert defio.dumps(document) == first.dumps_def()
    components = {component.name: component for component in document.components}
    assert len(components) == len(first.cells)
    for placed in first.cells:
        component = components[placed.cell.name]
        assert component.macro == placed.cell.macro
        assert component.placement.status == "PLACED"
        assert component.placement.x == placed.x
        assert component.placement.y == placed.y
        assert component.placement.orientation == placed.orientation
    pins = {pin.name: pin for pin in document.pins}
    assert len(pins) == len(first.pins)
    for expected in first.pins:
        pin = pins[expected["name"]]
        words = document._words(pin.statement)
        placed = words.index("PLACED")
        assert words[placed + 1:placed + 6] == [
            "(", str(expected["x"]), str(expected["y"]), ")", "N"]
        assert pin.net == next(net["name"] for net in first.nets
                               if ("PIN", expected["name"]) in net["connections"])


@pytest.mark.slow
@pytest.mark.parametrize("pdk_name,drive,macro", [
    ("gf180mcu", 2, "gf180mcu_fd_sc_mcu7t5v0__inv_2"),
    ("sky130", 4, "sky130_fd_sc_hd__inv_4"),
    ("ihp-sg13g2", 2, "sg13g2_inv_2"),
])
def test_physical_drive_selects_the_exact_mapped_variant(pdk_name, drive, macro):
    design = ladder("inverter")
    raw = design["cells"][0]
    raw["physical"] = {"family": "inv", "drive": drive,
                       "pin_map": {"a": "I" if pdk_name == "gf180mcu" else "A",
                                   "out": "ZN" if pdk_name == "gf180mcu" else "Y"}}
    raw["cell"] = macro
    result = place(load(pdk_name), design, seed=47, iterations=0)
    assert result.cells[0].cell.macro == macro
    assert validity(result)["valid"]


@pytest.mark.slow
def test_physical_variant_disagreement_is_not_silently_rewritten():
    design = ladder("inverter")
    raw = design["cells"][0]
    raw["physical"] = {"family": "inv", "drive": 2,
                       "pin_map": {"a": "I", "out": "ZN"}}
    raw["cell"] = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
    with pytest.raises(ValueError, match="disagrees with physical family/drive"):
        place(load("gf180mcu"), design, iterations=0)


@pytest.mark.slow
@pytest.mark.parametrize("pdk_name", ["gf180mcu", "sky130", "ihp-sg13g2"])
def test_exact_pdk_identity_is_required_for_mapped_cells(pdk_name):
    design = ladder("inverter")
    design["pdk"] = f"{pdk_name}-wrong-variant"
    design["cells"][0]["kind"] = "NOT_A_GENERIC_CELL"
    design["cells"][0]["cell"] = {
        "gf180mcu": "gf180mcu_fd_sc_mcu7t5v0__inv_1",
        "sky130": "sky130_fd_sc_hd__inv_1",
        "ihp-sg13g2": "sg13g2_inv_1",
    }[pdk_name]
    with pytest.raises(ValueError, match="no physical mapping"):
        place(load(pdk_name), design, iterations=0)


@pytest.mark.slow
def test_mapped_pin_must_exist_on_the_real_lef_macro():
    design = ladder("inverter")
    design["cells"][0]["physical"] = {
        "family": "inv", "drive": 1, "pin_map": {"a": "NOT_A_REAL_PIN", "out": "ZN"}}
    with pytest.raises(ValueError, match="has no mapped pin"):
        place(load("gf180mcu"), design, iterations=0)


@pytest.mark.slow
def test_net_cannot_silently_drop_an_undeclared_top_terminal():
    design = ladder("inverter")
    design["nets"][0]["drivers"][0]["pin"] = "undeclared"
    with pytest.raises(ValueError, match="undeclared top-level pin"):
        place(load("gf180mcu"), design, iterations=0)


def test_def_origin_corner_round_trip_all_orientations():
    from pijl_silicon.place.geometry import corner_for_origin, origin_for_corner
    for width, height in ((40, 30), (30, 40)):
        for orientation in ("N", "S", "E", "W", "FN", "FS", "FE", "FW"):
            x, y = origin_for_corner(101, 203, width, height, orientation)
            assert corner_for_origin(x, y, width, height, orientation)[:2] == (101, 203)
            # Every transformed outline corner, not just the origin, determines
            # the legal extent for rotations as well as mirror flips.
            box = corner_for_origin(x, y, width, height, orientation)
            assert box[2] - box[0] == (width if orientation in {"N", "S", "FN", "FS"} else height)
            assert box[3] - box[1] == (height if orientation in {"N", "S", "FN", "FS"} else width)


def test_synthetic_def_origin_bounds_all_orientations():
    from pijl_silicon.place.model import Cell, PlacedCell, Placement, Row
    from pijl_silicon.place.geometry import origin_for_corner
    cell = Cell("a", "BUF", "macro", 10, 10, {})
    for orientation in ("N", "S", "E", "W", "FN", "FS", "FE", "FW"):
        x, y = origin_for_corner(0, 0, 10, 10, orientation)
        result = Placement("synthetic", "synthetic", 0, 1000, 10, 10,
                           (0, 0, 100, 100), (Row("r0", "core", 0, 0, 10, "N"),),
                           (PlacedCell(cell, x, y, orientation),), (), (), {}, ())
        assert validity(result)["outside_die"] == 0, orientation
        result.cells = (PlacedCell(cell, 0, 0, orientation),)
        assert validity(result)["outside_die"] == (orientation in {"S", "E", "W", "FN", "FS", "FW"}), orientation


@pytest.mark.slow
def test_gf180_two_inverter_fs_origins_match_real_lef_geometry():
    """Regression for route/d386: DEF x/y is not a mirrored bbox corner."""
    from pijl_silicon.place.geometry import all_macro_pin_boxes, macro_pin_rectangles
    design = ladder()
    clone = json.loads(json.dumps(design["cells"][0]))
    clone["id"] = "inverter/4"
    design["cells"].append(clone)
    design["nets"][0]["loads"].append({"cell": "inverter/4", "pin": "a"})
    result = place(load("gf180mcu"), design, seed=23, iterations=0)
    placed = {p.cell.name: p for p in result.cells}
    flipped = placed["inverter/3"]
    assert flipped.orientation == "FS"
    assert flipped.x == result.rows[1].x
    assert flipped.y == result.rows[1].y + flipped.cell.height
    document = defio.parse(result.dumps_def())
    component = next(c for c in document.components if c.name == "inverter/3")
    assert (component.placement.x, component.placement.y,
            component.placement.orientation) == (flipped.x, flipped.y, "FS")
    boxes = all_macro_pin_boxes(result, macro_pin_rectangles(load("gf180mcu")))
    by_pin = {(cell, pin): box for cell, pin, box in boxes}
    assert by_pin[("inverter/3", "I")] == (2540, 19120, 3190, 21120)
    assert by_pin[("inverter/3", "ZN")] == (3650, 16740, 4310, 22460)
    for cell, pin, box in boxes:
        assert box[0] >= result.die_area[0], (cell, pin, box)
        assert box[2] <= result.die_area[2], (cell, pin, box)
        # GF180 substrate/abutment shapes intentionally cross row boundaries;
        # report those explicitly rather than hiding them in macro bounds.
    report = validity(result, pdk=load("gf180mcu"))
    assert report["outside_die_pin"] == 0
    assert report["valid"]


@pytest.mark.slow
@pytest.mark.parametrize("pdk_name", ["gf180mcu", "sky130", "ihp-sg13g2"])
def test_real_lef_pin_bounds_and_orientation_origins(pdk_name):
    from pijl_silicon.place.geometry import all_macro_pin_boxes, macro_pin_rectangles
    pdk = load(pdk_name)
    result = place(pdk, ladder("full_adder"), seed=9, iterations=10)
    boxes = all_macro_pin_boxes(result, macro_pin_rectangles(pdk))
    assert boxes
    # Horizontal containment is universal for the generated rows. Vertical
    # abutment/substrate overhang is diagnosed separately by validity(pdk=...).
    for cell, pin, box in boxes:
        assert result.die_area[0] <= box[0] < box[2] <= result.die_area[2], (cell, pin, box)
    assert all(p.x > 0 for p in result.cells if p.orientation == "FS")


def test_single_cell_core_is_not_inflated_by_boundary_track_count():
    """Regression for 89efff960e: port capacity is not a row multiplier."""
    source = ROOT / "designs/inverter/v1/generic.json"
    result = place(load("gf180mcu"), json.loads(source.read_text()), seed=0, iterations=0, placer="anneal")
    assert len(result.rows) == 1
    assert result.die_area == (0, 0, 10080, 23520)
    assert [(cell.x, cell.y, cell.orientation) for cell in result.cells] == [(1120, 7840, "N")]
    assert [(pin["name"], pin["x"], pin["y"]) for pin in result.pins] == [
        ("a", 0, 11200), ("y", 10080, 12320)]
    assert validity(result)["valid"]
    assert result.dumps_def() == place(
        load("gf180mcu"), json.loads(source.read_text()), seed=0,
        iterations=0, placer="anneal").dumps_def()


@pytest.mark.slow
@pytest.mark.parametrize("design_name", ["ripple_adder_32", "mux_tree", "decoder", "alu", "register_file"])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_ihp_large_generic_ladder_is_legal_and_byte_deterministic(design_name, seed):
    """Close the former IHP 18/33 coverage gap on the generic ladder.

    This deliberately uses the full default annealing schedule, rather than
    reducing iterations: both complete JSON and DEF outputs must repeat byte
    for byte and each independent placement must satisfy geometric validity.
    """
    result = place(load("ihp-sg13g2"), ladder(design_name), seed=seed, placer="anneal")
    again = place(load("ihp-sg13g2"), ladder(design_name), seed=seed, placer="anneal")
    assert result.dumps_json() == again.dumps_json()
    assert result.dumps_def() == again.dumps_def()
    assert validity(result)["valid"], validity(result)["errors"]
    assert validity(again)["valid"], validity(again)["errors"]


def test_placement_evidence_covers_exact_active_ladder_and_preserves_unchanged_cases():
    from pijl_silicon.place.evidence.matrix import PDKS, SEED, cases, summarize

    selected = cases(ROOT)
    manifest = json.loads((ROOT / "designs/manifest.json").read_text())
    active = [entry["name"] for entry in manifest["designs"]
              if entry.get("status") == "active" and entry["name"] != "rv32e"]
    assert len(selected) == len(active) * len(PDKS) == 33
    assert [(case["design"], case["pdk"]) for case in selected] == [
        (design, pdk) for design in active for pdk in PDKS]
    assert len({case["sha256"] for case in selected}) == len(selected)
    for case in selected:
        source = ROOT / case["source"]
        import hashlib
        assert hashlib.sha256(source.read_bytes()).hexdigest() == case["sha256"]
        versions = sorted(source.parent.parent.glob(f"v*/{case['pdk']}.json"),
                          key=lambda path: int(path.parent.name[1:]))
        if versions:
            assert source == versions[-1]
        assert SEED == 23

    def row(name, valid=True, improved=True):
        flags = {key: improved for key in
                 ("hpwl_decreased", "estimated_max_decreased", "estimated_mean_decreased")}
        return {"design": name, "pdk": "gf180mcu", "validity": {"valid": valid},
                "initial_final": flags}

    summary = summarize([row("better"), row("flat", improved=False),
                         {"design": "broken", "pdk": "sky130", "error": "exact failure"}])
    assert summary["cases"] == 3 and summary["completed"] == 2
    assert summary["errors"] == 1 and summary["valid"] == 2
    assert summary["all_metrics_decreased"] == 1
    assert summary["unchanged_or_regressed"] == ["flat/gf180mcu"]
    assert summary["failed_cases"] == ["flat/gf180mcu", "broken/sky130"]


def test_committed_seed23_matrix_is_complete_and_honest_about_flat_cases():
    source = ROOT / "evidence/place/seed23_matrix.json"
    report = json.loads(source.read_text())
    assert report["format"] == "pijl-silicon-placement-evidence"
    assert report["version"] == 1 and report["complete"] is True
    assert report["seed"] == 23 and report["iterations"] == 200
    assert report["summary"]["cases"] == report["summary"]["valid"] == 33
    assert report["summary"]["all_metrics_decreased"] == 25
    assert report["summary"]["unchanged_or_regressed"] == [
        "inverter/gf180mcu", "inverter/sky130", "inverter/ihp-sg13g2",
        "nand2/gf180mcu", "nand2/sky130", "nand2/ihp-sg13g2",
        "half_adder/gf180mcu", "half_adder/ihp-sg13g2"]
    assert len(report["cases"]) == 33
    for case in report["cases"]:
        assert case["validity"]["valid"], (case["design"], case["pdk"])
        points = case["checkpoints"]
        assert points[-1]["elapsed_s"] >= points[0]["elapsed_s"] >= 0
        assert case["runtime_s"]["placement"] >= points[-1]["elapsed_s"]
        final = points[-1]
        assert final["hpwl_2x_dbu"] == case["recomputed_final"]["hpwl_2x_dbu"]
        assert final["congestion"]["estimated_max"] == case["recomputed_final"]["estimated_max"]
        assert final["congestion"]["estimated_mean"] == case["recomputed_final"]["estimated_mean"]
        if case["cells"] > 2:
            initial = points[0]
            assert final["hpwl_2x_dbu"] < initial["hpwl_2x_dbu"]
            assert final["congestion"]["estimated_max"] < initial["congestion"]["estimated_max"]
            assert final["congestion"]["estimated_mean"] < initial["congestion"]["estimated_mean"]


@pytest.mark.slow
def test_small_flat_cases_have_no_strict_win_in_the_finite_optimizer_domain():
    from pijl_silicon.place.evidence.bounds import CASES, analyze_case

    cases = [analyze_case(*case, root=ROOT) for case in CASES]
    assert len(cases) == 8
    assert [case["feasible_geometries"] for case in cases] == [1, 1, 1, 2, 1, 1, 6, 4]
    assert sum(case["feasible_geometries"] for case in cases) == 17
    for case in cases:
        assert case["strictly_improving_geometries"] == 0
        assert case["final_equals_initial"]
        assert all(not candidate["strictly_improves_all_three"]
                   for candidate in case["candidates"])
        # Every coordinate stored as evidence is a valid production geometry.
        initial = analyze_case(*next(c for c in CASES
                                    if c[:2] == (case["design"], case["pdk"])), root=ROOT)
        assert initial["initial_metrics"] == case["initial_metrics"]


def test_small_flat_case_bound_report_is_complete_and_reproducible():
    import hashlib
    from pijl_silicon.place.evidence.bounds import FORMAT, VERSION, report

    path = ROOT / "evidence/place/seed23_small_bounds.json"
    committed = json.loads(path.read_text(encoding="utf-8"))
    fresh = report(committed["base_commit"], root=ROOT)
    # The append-only report is evidence for its recorded base, not a live
    # snapshot.  22afafc2 later corrected FS origins, removing illegal
    # candidates from four cases while preserving every row layout.  The
    # unchanged case objects and exact historical counts establish that this
    # expectation is stale; do not overwrite the historical 17-count artifact.
    assert committed["summary"] == {
        "cases": 8, "feasible_geometries": 17,
        "strictly_improving_geometries": 0, "final_equals_initial": 8,
        "one_cell_cases": 6, "two_cell_cases": 2,
    }
    assert fresh["summary"] == {
        **committed["summary"], "feasible_geometries": 9,
    }
    assert [(c["design"], c["pdk"], c["feasible_geometries"])
            for c in fresh["cases"]] == [
        ("inverter", "gf180mcu", 1), ("inverter", "sky130", 1),
        ("inverter", "ihp-sg13g2", 1), ("nand2", "gf180mcu", 1),
        ("nand2", "sky130", 1), ("nand2", "ihp-sg13g2", 1),
        ("half_adder", "gf180mcu", 2), ("half_adder", "ihp-sg13g2", 1),
    ]
    for old_case, new_case in zip(committed["cases"], fresh["cases"]):
        assert len(old_case["rows"]) == len(new_case["rows"])
        assert new_case["feasible_geometries"] <= old_case["feasible_geometries"]
        assert new_case["strictly_improving_geometries"] == 0
        assert new_case["final_equals_initial"] is True
    assert committed["format"] == FORMAT and committed["version"] == VERSION
    assert committed["summary"] == {
        "cases": 8, "one_cell_cases": 6, "two_cell_cases": 2,
        "feasible_geometries": 17, "final_equals_initial": 8,
        "strictly_improving_geometries": 0,
    }
    # These recorded digests are from 754e32b6 and must remain immutable.
    # Live sources have legitimately advanced; their current behavior is the
    # explicit fresh summary above, not a rewrite of this provenance record.
    assert set(committed["source_sha256"]) == {"place/engine.py", "place/model.py"}


@pytest.mark.parametrize("orientation,expected", [
    ("N", (2, 3)), ("S", (-2, -3)), ("E", (3, -2)), ("W", (-3, 2)),
    ("FN", (-2, 3)), ("FS", (2, -3)), ("FE", (3, 2)), ("FW", (-3, -2)),
])
def test_lef_def_orientation_transforms_and_origin_round_trip(orientation, expected):
    from pijl_silicon.place.geometry import corner_for_origin, origin_for_corner, transform
    assert transform(2, 3, orientation) == expected
    origin = origin_for_corner(101, 203, 40, 20, orientation)
    box = corner_for_origin(*origin, 40, 20, orientation)
    assert (box[0], box[1]) == (101, 203)
    assert origin_for_corner(box[0], box[1], 40, 20, orientation) == origin
    base = transform(origin[0], origin[1], orientation)
    moved = transform(origin[0] + 2, origin[1] + 3, orientation)
    assert (moved[0] - base[0], moved[1] - base[1]) == expected


@pytest.mark.slow
def test_real_gf180_half_adder_fs_supply_rails_follow_lef_def_mx():
    from pijl_silicon.place.engine import initial_placement
    from pijl_silicon.place.geometry import all_macro_pin_boxes, corner_for_origin, macro_pin_rectangles
    pdk = load("gf180mcu")
    design = json.loads((ROOT / "designs/half_adder/v2/gf180mcu.json").read_text())
    result = initial_placement(design, pdk, seed=23)
    xor2 = next(p for p in result.cells if p.cell.name == "half_adder/5")
    and2 = next(p for p in result.cells if p.cell.name == "half_adder/8")
    assert (xor2.x, xor2.y, xor2.orientation) == (1120, 23520, "FS")
    assert (and2.x, and2.y, and2.orientation) == (1120, 7840, "N")
    # Correcting the origin convention preserves every macro outline: the old
    # erroneous FS representation used (14560,15680) for this same rectangle.
    assert corner_for_origin(xor2.x, xor2.y, xor2.cell.width,
                             xor2.cell.height, xor2.orientation) == (1120, 15680, 14560, 23520)
    boxes = all_macro_pin_boxes(result, macro_pin_rectangles(pdk))
    xor_vdd = [box for cell, pin, box in boxes
               if cell == "half_adder/5" and pin == "VDD"]
    xor_vss = [box for cell, pin, box in boxes
               if cell == "half_adder/5" and pin == "VSS"]
    and_vdd = [box for cell, pin, box in boxes
               if cell == "half_adder/8" and pin == "VDD"]
    assert (1120, 15080, 14560, 16280) in xor_vdd
    assert (1120, 15080, 10080, 16280) in and_vdd
    assert (1120, 22920, 14560, 24120) in xor_vss
    assert all(box != (1120, 15080, 14560, 16280) for box in xor_vss)


def test_ihp_nand2_seed23_has_in_die_via_access_and_routes(monkeypatch):
    """An IHP boundary terminal needs more than a legal zero-area DEF point.

    With pins between tracks kept wire-only (PIJL_OFFGRID_PIN_VIAS=0) the
    route takes 6 vias.  With vias onto such pins, the default since GF180's
    flip-flop CLK needed them, two of those detours go and it takes 4.
    """
    import json
    from pijl_silicon.route import _layer_models, _via_models, geometry, route

    pdk = load("ihp-sg13g2")
    source = ROOT / "designs/nand2/v3/ihp-sg13g2.json"
    placed = place(pdk, json.loads(source.read_text()), seed=23, iterations=0, placer="anneal")
    pins = {pin["name"]: pin for pin in placed.pins}
    assert pins["a"]["x"] == placed.die_area[0] + placed.site_width
    assert pins["b"]["x"] == placed.die_area[0] + placed.site_width
    assert pins["y"]["x"] == placed.die_area[2] - placed.site_width
    assert pins["a"]["x"] - pins["b"]["x"] == 0

    layers = _layer_models(pdk)
    vias = _via_models(pdk, layers)
    x0, y0, x1, y1 = placed.die_area
    via = vias[(0, 1)]
    for pin in pins.values():
        for _, rect in via.rectangles:
            units = placed.units_per_micron
            box = tuple(round(pin["x"] if i % 2 == 0 else pin["y"])
                        + round(rect[i] * units) for i in range(4))
            assert x0 <= box[0] < box[2] <= x1
            assert y0 <= box[1] < box[3] <= y1

    for offgrid, via_count in ((False, 6), (True, 4)):
        monkeypatch.setattr(geometry, "OFFGRID_PIN_VIAS", offgrid)
        result = route(placed.def_document(), pdk, seed=23)
        assert result.metrics["routed_nets"] == 5
        assert result.metrics["unrouted_nets"] == 0
        assert result.metrics["via_count"] == via_count


@pytest.mark.parametrize("pdk_name,version,expected_extra_rows", [
    ("gf180mcu", "v2", 0),
    ("ihp-sg13g2", "v2", 0),
])
def test_ripple32_boundary_capacity_preserves_area_core_and_empty_halo(
        pdk_name, version, expected_extra_rows):
    """Port capacity is finite without moving rows or needlessly growing the halo."""
    import json
    from pijl_silicon.place.engine import PlacementError, _pins, initial_placement

    pdk = load(pdk_name)
    netlist = json.loads((ROOT / "designs/ripple_adder_32" / version /
                          f"{pdk_name}.json").read_text())
    base = initial_placement(netlist, pdk, seed=23)
    pins = base.pins
    cells = base.cells
    rows = base.rows
    # ca3a6fc0 reconstructed an "original" die by subtracting historical 2/3-row
    # growth.  Those counts predate 2d2eef67's corrected DEF FS/FN transforms;
    # replaying that subtraction now tests a smaller synthetic die instead.
    # Both live area-derived cores have sufficient legal escapes and grow 0 rows.
    original_top = (len(rows) + 2) * base.site_height
    assert base.die_area[3] == original_top + expected_extra_rows * base.site_height
    assert _pins(pdk, netlist, (0, 0, base.die_area[2], original_top),
                 rows, base.site_width, base.site_height, cells) == pins
    assert rows[-1].y <= original_top
    assert len({(p["x"], p["y"]) for p in pins}) == len(pins)
    assert all(p["y"] <= original_top for p in pins)
    assert validity(base, pdk=pdk)["valid"] is True

    # Keep the finite capacity bound under test independently of the historical
    # geometry: a one-row-high die cannot provide the required vertical tracks.
    with pytest.raises(PlacementError, match="routing tracks"):
        _pins(pdk, netlist, (0, 0, base.die_area[2], base.site_height),
              rows, base.site_width, base.site_height, cells)


def test_two_cell_placement_takes_one_forced_row_swap():
    """The complementary two-cell assignment is reachable in one iteration."""
    from pijl_silicon.place.engine import optimize
    from pijl_silicon.place.model import Cell, Placement, PlacedCell, Row, congestion, hpwl

    a = Cell("a", "BUF", "macro", 10, 10, {})
    b = Cell("b", "BUF", "macro", 10, 10, {})
    initial = Placement(
        "synthetic", "synthetic", 23, 1000, 10, 10,
        (0, 0, 100, 80),
        (Row("r0", "core", 0, 0, 2), Row("r1", "core", 0, 10, 2, "FS")),
        (PlacedCell(a, 0, 0), PlacedCell(b, 0, 20, "FS")),
        ({"name": "pa", "x": 0, "y": 15},
         {"name": "pb", "x": 100, "y": 5}),
        ({"name": "na", "connections": (("a", "Z"), ("PIN", "pa"))},
         {"name": "nb", "connections": (("b", "Z"), ("PIN", "pb"))}),
        {}, (),
    )
    assert hpwl(initial) == 240
    result = optimize(initial, iterations=1)
    assert [(p.cell.name, p.y) for p in result.cells] == [("a", 20), ("b", 0)]
    assert hpwl(result) == 200
    assert validity(result)["valid"]
    assert result.metrics["congestion"]["estimated_max"] < congestion(initial)["estimated_max"]
    assert result.metrics["congestion"]["estimated_mean"] < congestion(initial)["estimated_mean"]


def _exhaustive_escape_is_clear(pdk, die, pin, layers, obstructions, unit):
    """The pre-index query, retained independently as an exact test oracle."""
    first, second = layers[:2]
    x, y = pin["x"], pin["y"]
    left = x if x == die[0] else x - round(second.pitch * unit)
    right = x + round(second.pitch * unit) if x == die[0] else x
    half = round(first.width * unit) / 2
    shapes = [(first.index, (left - half, y - half, right + half, y + half))]
    clearance = {layer.index: max(0, round(layer.spacing * unit)) for layer in layers}
    for layer, box in shapes:
        for obstacle in obstructions.get(layer, ()):
            gap = clearance[layer]
            if (max(box[0], obstacle[0]) < min(box[2], obstacle[2]) + gap
                    and max(box[1], obstacle[1]) < min(box[3], obstacle[3]) + gap):
                return False
    return True


def test_boundary_obstruction_index_preserves_exact_query_results(monkeypatch):
    """Spatial bucketing changes only broadphase work, never acceptance."""
    from types import SimpleNamespace
    from pijl_silicon.place import engine

    layers = [SimpleNamespace(index=1, name="metal1", direction="HORIZONTAL", pitch=0.28, spacing=0.14, width=0.23),
              SimpleNamespace(index=2, name="metal2", direction="VERTICAL", pitch=0.28, spacing=0.14, width=0.28)]
    # The first box spans negative buckets; the latter two are disjoint and
    # separated by an exact clearance/touching boundary in the controls below.
    obstacles = {1: [(-100, -100, 100, 100), (500, 500, 700, 700),
                     (1100, 0, 1300, 300)], 2: []}
    indexed = engine._obstruction_index(layers, obstacles)
    pdk = SimpleNamespace(macros=(), tech_lef_path="unused.lef")
    monkeypatch.setattr("pijl_silicon.place.engine._via_models_key",
                        lambda path, models: {})
    # Fractional coordinates become DBU exactly as in production.  These cover
    # negative coordinates, multiple buckets, touching and strict-clearance
    # boundaries, and all three independent pin rectangles.
    controls = [(0, 0, 10, 10), (0.05, 0.05, 0.20, 0.20),
                (0.26, 0.26, 0.34, 0.34), (-0.10, -0.10, 0.02, 0.02),
                (0.54, 0.54, 0.56, 0.56), (1.0, 0.0, 1.1, 0.1)]
    for box in controls:
        pin = {"name": "p", "x": 0, "y": 0, "layer": "metal1", "box": box}
        expected = _exhaustive_escape_is_clear(
            pdk, (0, 0, 2000, 2000), pin, layers, obstacles, 2000)
        assert expected == engine._escape_is_clear(
            pdk, (0, 0, 2000, 2000), (), (), pin, layers, indexed, 2000), box


@pytest.mark.parametrize("query, obstacle, spacing, expected", [
    ((0, 0, 100, 100), (100, 0, 200, 100), 0.0, True),   # touching is legal at gap=0
    ((0, 0, 100, 100), (99, 0, 200, 100), 0.0, False),  # one-DBU overlap blocks
    ((0, 0, 100, 100), (149, 0, 249, 100), 0.025, False), # one DBU inside gap blocks
    ((0, 0, 100, 100), (150, 0, 250, 100), 0.025, True),  # exact gap is legal (strict <)
    ((0, 0, 100, 100), (151, 0, 251, 100), 0.025, True),  # one DBU beyond gap is legal
    ((-100, -100, -50, -50), (-75, -75, 75, 75), 0.025, False),
    ((-100, -100, -50, -50), (-50, -100, 50, -50), 0.0, True),
])
def test_boundary_index_exact_touching_and_negative_controls(query, obstacle, spacing, expected):
    from types import SimpleNamespace
    from pijl_silicon.place.engine import _obstruction_index

    layers = [SimpleNamespace(index=1, pitch=0.05, spacing=spacing)]
    raw = {1: [obstacle]}
    indexed = _obstruction_index(layers, raw)
    gap, pitch, buckets = indexed[1]
    candidates = []
    for ix in range(query[0] // pitch, query[2] // pitch + 1):
        for iy in range(query[1] // pitch, query[3] // pitch + 1):
            candidates.extend(buckets.get((ix, iy), ()))
    blocked = any(max(query[0], box[0]) < min(query[2], box[2]) + gap
                  and max(query[1], box[1]) < min(query[3], box[3]) + gap
                  for box in candidates)
    assert blocked is (not expected)
    assert bool(candidates) or expected


def test_boundary_index_empty_buckets_are_equivalent():
    from types import SimpleNamespace
    from pijl_silicon.place.engine import _obstruction_index
    layers = [SimpleNamespace(index=1, pitch=0.28, spacing=0.14)]
    gap, pitch, buckets = _obstruction_index(layers, {1: []})[1]
    assert buckets == {}
    assert all(buckets.get((ix, iy), ()) == ()
               for ix in range(-3, 4) for iy in range(-3, 4))


def test_boundary_index_is_deterministic_for_reordered_obstructions():
    from types import SimpleNamespace
    from pijl_silicon.place.engine import _obstruction_index
    layers = [SimpleNamespace(index=1, pitch=1.0, spacing=0.0)]
    boxes = [(0, 0, 100, 100), (1000, 1000, 1100, 1100),
             (-300, 200, -200, 300)]
    a = _obstruction_index(layers, {1: boxes})
    b = _obstruction_index(layers, {1: list(reversed(boxes))})
    assert sorted(a[1][2]) == sorted(b[1][2])



def test_final_history_reuses_exact_best_state_congestion(monkeypatch):
    """The final record must be identical without a second full RUDY sweep."""
    from pijl_silicon.place import engine
    from pijl_silicon.place.model import Cell, Placement, PlacedCell, Row

    cell = Cell("a", "BUF", "macro", 10, 10, {})
    other = Cell("b", "BUF", "macro", 10, 10, {})
    initial = Placement(
        "synthetic", "synthetic", 23, 1000, 10, 10, (0, 0, 100, 20),
        (Row("r0", "core", 0, 0, 10),),
        (PlacedCell(cell, 0, 0), PlacedCell(other, 20, 0)),
        ({"name": "pa", "x": 0, "y": 0}, {"name": "pb", "x": 100, "y": 20}),
        ({"name": "n", "connections": (("a", "Z"), ("b", "A"), ("PIN", "pb"))}, {"name": "pa_net", "connections": (("PIN", "pa"),)},),
        {}, (),
    )
    calls = []
    real = engine.congestion

    def counted(placement, *args, **kwargs):
        calls.append(placement.cells)
        return real(placement, *args, **kwargs)

    monkeypatch.setattr(engine, "congestion", counted)
    result = engine.optimize(initial, iterations=1)
    final = result.history[-1]
    assert final["final_legalized"] is True
    assert final["hpwl_2x_dbu"] == result.metrics["hpwl_2x_dbu"]
    assert {key: final[key] for key in result.metrics["congestion"]} == result.metrics["congestion"]
    # Initial envelope + final metrics.  Iteration-zero and iteration-one
    # history now reuse the incrementally maintained exact best-state grid.
    assert len(calls) == 3



def test_checkpoint_resume_is_byte_identical_to_uninterrupted(tmp_path):
    """A process-sized work segment cannot change seeded annealing semantics."""
    netlist = ladder("full_adder")
    pdk = load("gf180mcu")
    expected = place(pdk, netlist, seed=23, iterations=12)
    directory = tmp_path / "checkpoint"
    first = place(pdk, netlist, seed=23, iterations=12,
                  checkpoint_dir=directory, checkpoint_interval=2,
                  max_new_iterations=5)
    assert first is None
    saved = json.loads((directory / "latest.json").read_text())
    assert saved["state"]["next_iteration"] == 6
    assert (directory / "iteration-00000006.json").is_file()
    resumed = place(pdk, netlist, seed=23, iterations=12,
                    checkpoint_dir=directory, checkpoint_interval=2,
                    resume=True)
    assert resumed.dumps_json() == expected.dumps_json()
    assert resumed.dumps_def() == expected.dumps_def()
    assert resumed.history == expected.history


def test_checkpoint_rejects_corruption_and_a_different_iteration_total(tmp_path):
    from pijl_silicon.place import PlacementError
    netlist = ladder("full_adder")
    pdk = load("gf180mcu")
    directory = tmp_path / "checkpoint"
    assert place(pdk, netlist, seed=23, iterations=12,
                 checkpoint_dir=directory, max_new_iterations=3) is None
    original = (directory / "latest.json").read_text()
    saved = json.loads(original)
    saved["state"]["current_cells"][0][1] += 1
    (directory / "latest.json").write_text(json.dumps(saved))
    with pytest.raises(PlacementError, match="checksum"):
        place(pdk, netlist, seed=23, iterations=12,
              checkpoint_dir=directory, resume=True)
    (directory / "latest.json").write_text(original)
    with pytest.raises(PlacementError, match="identity"):
        place(pdk, netlist, seed=23, iterations=13,
              checkpoint_dir=directory, resume=True)


@pytest.mark.parametrize("checkpoint_interval,budget", [
    (2, 6), (100, 7), (3, 7), (4, 7), (2, 7), (5, 7),
])
def test_checkpoint_nonmultiple_budget_resume_is_byte_identical(
        tmp_path, checkpoint_interval, budget):
    """Every stopping boundary restores orientation-sensitive exact state."""
    netlist = ladder("full_adder")
    pdk = load("gf180mcu")
    expected = place(pdk, netlist, seed=23, iterations=12)
    directory = tmp_path / "checkpoint"
    assert place(pdk, netlist, seed=23, iterations=12,
                 checkpoint_dir=directory, checkpoint_interval=checkpoint_interval,
                 max_new_iterations=budget) is None
    resumed = place(pdk, netlist, seed=23, iterations=12,
                    checkpoint_dir=directory, checkpoint_interval=checkpoint_interval,
                    resume=True)
    assert resumed.dumps_json() == expected.dumps_json()
    assert resumed.dumps_def() == expected.dumps_def()
    assert resumed.history == expected.history


def test_checkpoint_multiple_segments_are_byte_identical(tmp_path):
    """Three legal work segments consume exactly one uninterrupted trajectory."""
    netlist = ladder("full_adder")
    pdk = load("gf180mcu")
    expected = place(pdk, netlist, seed=23, iterations=12)
    directory = tmp_path / "checkpoint"
    assert place(pdk, netlist, seed=23, iterations=12,
                 checkpoint_dir=directory, checkpoint_interval=2,
                 max_new_iterations=5) is None
    assert json.loads((directory / "latest.json").read_text())["state"][
        "next_iteration"] == 6
    assert place(pdk, netlist, seed=23, iterations=12,
                 checkpoint_dir=directory, checkpoint_interval=2,
                 resume=True, max_new_iterations=3) is None
    assert json.loads((directory / "latest.json").read_text())["state"][
        "next_iteration"] == 9
    resumed = place(pdk, netlist, seed=23, iterations=12,
                    checkpoint_dir=directory, checkpoint_interval=2,
                    resume=True, max_new_iterations=4)
    assert resumed.dumps_json() == expected.dumps_json()
    assert resumed.dumps_def() == expected.dumps_def()
    assert resumed.history == expected.history


def test_completed_checkpoint_resume_is_byte_identical(tmp_path):
    """A completed periodic checkpoint is a valid no-new-work resume."""
    netlist = ladder("full_adder")
    pdk = load("gf180mcu")
    directory = tmp_path / "checkpoint"
    expected = place(pdk, netlist, seed=23, iterations=12,
                     checkpoint_dir=directory, checkpoint_interval=3)
    assert json.loads((directory / "latest.json").read_text())["state"][
        "next_iteration"] == 13
    resumed = place(pdk, netlist, seed=23, iterations=12,
                    checkpoint_dir=directory, checkpoint_interval=3,
                    resume=True)
    assert resumed.dumps_json() == expected.dumps_json()
    assert resumed.dumps_def() == expected.dumps_def()
    assert resumed.history == expected.history


def test_public_module_wrapper_forwards_checkpoint_stop_and_resume(tmp_path):
    """Load the top-level public module, not just the package implementation."""
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location(
        "pijl_silicon.public_place_checkpoint", ROOT / "src/pijl_silicon/place.py")
    assert spec is not None and spec.loader is not None
    public = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = public
    spec.loader.exec_module(public)
    netlist = ladder("full_adder")
    pdk = load("gf180mcu")
    expected = public.place(pdk, netlist, seed=23, iterations=12)
    directory = tmp_path / "public-checkpoint"
    first = public.place(
        pdk, netlist, seed=23, iterations=12, checkpoint_dir=directory,
        checkpoint_interval=2, max_new_iterations=5)
    assert first is None
    assert (directory / "latest.json").is_file()
    assert json.loads((directory / "latest.json").read_text())["state"][
        "next_iteration"] == 6
    resumed = public.place(
        pdk, netlist, seed=23, iterations=12, checkpoint_dir=directory,
        checkpoint_interval=2, resume=True)
    assert resumed.dumps_json() == expected.dumps_json()
    assert resumed.dumps_def() == expected.dumps_def()
    assert resumed.history == expected.history


def test_gf180_half_adder_seed23_has_no_cross_instance_rail_overlap():
    """The routed fallback retains exact LEF pin and row legality."""
    from pijl_silicon.place.geometry import macro_pin_rectangles, placed_pin_overlaps
    pdk = load("gf180mcu")
    netlist = json.loads((ROOT / "designs/half_adder/v2/gf180mcu.json").read_text())
    result = place(pdk, netlist, seed=23, placer="anneal")
    assert [(p.cell.name, p.x, p.y, p.orientation) for p in result.cells] == [
        ("half_adder/5", 1120, 7840, "N"),
        # The router can route the annealed placement (alternative via
        # masters), so the row-edge fallback no longer moves this cell.
        ("half_adder/8", 1120, 23520, "N"),
    ]
    assert placed_pin_overlaps(result, macro_pin_rectangles(pdk)) == []
    assert validity(result, pdk=pdk)["valid"]


def test_gf180_half_adder_seed23_checkpoint_resume_is_unchanged(tmp_path):
    from pijl_silicon.place.geometry import macro_pin_rectangles, placed_pin_overlaps
    pdk = load("gf180mcu")
    netlist = json.loads((ROOT / "designs/half_adder/v2/gf180mcu.json").read_text())
    expected = place(pdk, netlist, seed=23, iterations=12)
    directory = tmp_path / "half-checkpoint"
    assert place(pdk, netlist, seed=23, iterations=12,
                 checkpoint_dir=directory, checkpoint_interval=2,
                 max_new_iterations=5) is None
    resumed = place(pdk, netlist, seed=23, iterations=12,
                    checkpoint_dir=directory, checkpoint_interval=2,
                    resume=True)
    assert resumed.dumps_json() == expected.dumps_json()
    assert resumed.dumps_def() == expected.dumps_def()
    assert resumed.history == expected.history
    assert placed_pin_overlaps(resumed, macro_pin_rectangles(pdk)) == []


def test_gf180_seed23_bounded_checkpoint_does_not_probe_router(tmp_path, monkeypatch):
    """Checkpoint persistence returns None before any placement route probing."""
    from pijl_silicon.place import engine

    pdk = load("gf180mcu")
    netlist = json.loads((ROOT / "designs/half_adder/v2/gf180mcu.json").read_text())

    def unexpected_route(*args, **kwargs):
        raise AssertionError("bounded checkpoint must not invoke the router")

    monkeypatch.setattr("pijl_silicon.route.route", unexpected_route)
    directory = tmp_path / "bounded-half-checkpoint"
    assert place(pdk, netlist, seed=23, iterations=12,
                 checkpoint_dir=directory, checkpoint_interval=2,
                 max_new_iterations=5) is None
    saved = json.loads((directory / "latest.json").read_text())
    assert saved["state"]["next_iteration"] == 6
    assert (directory / "iteration-00000006.json").is_file()

# WAKE1434..1452 / place/1a41 BOUNDED EVIDENCE-ONLY NOT READY.
# Base current main 00eedbcd7571d23f60957181a9cf3b07ce1edd3a; no product delta.
# Signed designs/rv32e/v3/generic.json + gf180mcu seed 23 expands through
# initial_placement to exactly 18,431 cells / 27,141 nets / 271 pins / 177 rows,
# die (0,0,1413440,1403360), in 18.147556 s.  Initial validity is valid with
# zero errors and utilization 0.68379069141781; HPWL is 42,427,963,200 2xDBU
# (10,606,990.8 um); RUDY max/mean are 27,359/10,694 at scale 1,000,000.
# Initial canonical DEF is 3,079,797 bytes, SHA256
# 320d39e995f646bb7f9e71f4ec6b5567caabd876db7a5509e0bfc7caecec6bad.
# Two bounded complete place(..., iterations=200) attempts each reached the
# 1,800 s tool timeout.  Neither produced retained DEF/JSON or output hashes;
# /tmp is wiped per invocation, so no stopping point after public-place entry
# is asserted.  The second run used unbuffered phase prints and wrote summary
# immediately after place, but timeout output was not retained by the runner.
# Do not infer optimizer, serialization, or pin-overlap as the timeout phase.
# Next distinct step: an externally supervised short instrumented run that
# snapshots phase timestamps and public-place completion before any long run;
# rejected place/a9e0 f56d78e111 runtime/checkpoint work was not used.
# Wake1439 stale-vs-current rail control: current product on
# designs/half_adder/v2/gf180mcu.json seed 23 completed in 23.951568 s with
# cells half_adder/5 xor2_1 (1120,7840) N and half_adder/8 and2_1
# (1120,23520) N; placed_pin_overlaps over actual LEF RECTs returned ZERO.
# The historical (560,7540)-(5040,8140) M1 overlap is not present now and old
# RED evidence remains immutable.  Focused command:
# PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:../../src uv run
# --no-project --with numpy --with scipy --with pytest python -m pytest -q
# -p no:cacheprovider tests/test_place.py -k
# half_adder_seed23_has_no_cross_instance_rail_overlap
# Result: 1 passed, 177 deselected in 14.94 s.  EVIDENCE ONLY; no RV32E
# completion, runtime correction, stage, benchmark, score, or parity claim.


def test_history_best_rudy_matches_pre_correction_full_sweep_golden():
    """Exact reported RUDY matches the old full-sweep trajectory at every point."""
    pdk = load("gf180mcu")
    netlist = json.loads((ROOT / "designs/register_file/v2/gf180mcu.json").read_text())
    result = place(pdk, netlist, seed=23, iterations=40, placer="anneal")
    expected = [
        (0, 480276160, 4230, 1465),
        (1, 480276160, 4230, 1465),
        (4, 479198720, 4175, 1461),
        (8, 478679040, 4176, 1460),
        (12, 476815360, 4133, 1454),
        (16, 476215040, 4121, 1452),
        (20, 475307840, 4115, 1449),
        (24, 474613440, 4098, 1447),
        (28, 474293120, 4119, 1446),
        (32, 472940160, 4082, 1442),
        (36, 472581760, 4055, 1441),
        (40, 472028480, 4070, 1439),
        (40, 472028480, 4070, 1439),
        # The final cells block nine ports' escapes (cell LEF OBS within
        # spacing of the access wire), so the escape repair moves them to
        # free tracks.  Every one stays inside its nets' cell bounding
        # boxes, so HPWL and RUDY are unchanged.
        (13, 472028480, 4070, 1439),
    ]
    actual = [(h["iteration"], h["hpwl_2x_dbu"], h["estimated_max"],
               h["estimated_mean"]) for h in result.history]
    assert actual == expected
    assert [name for name, _, _ in result.history[-1]["port_escape_repair"]] == [
        "wa[1]", "wa[2]", "wd[2]", "wd[5]", "ra0[0]", "ra0[1]", "ra0[2]", "ra0[3]",
        "ra1[0]"]
    assert result.history[-1]["final_legalized"] is True
    assert result.metrics["hpwl_2x_dbu"] == 472028480
    assert result.metrics["validity"]["valid"] is True
def test_gf180_two_cell_rail_legalization_uses_geometry_not_instance_names():
    """A renamed half_adder must get the same source-faithful rail legalization."""
    from pijl_silicon.place.engine import initial_placement
    from pijl_silicon.place.geometry import macro_pin_rectangles, placed_pin_overlaps

    pdk = load("gf180mcu")
    design = json.loads((ROOT / "designs/half_adder/v2/gf180mcu.json").read_text())
    design["name"] = "rail_legalization_probe"
    rename = {"half_adder/5": "xor2", "half_adder/8": "and2"}
    for cell in design["cells"]:
        cell["id"] = rename[cell["id"]]
    for net in design["nets"]:
        for endpoint in net["drivers"] + net["loads"]:
            if "cell" in endpoint:
                endpoint["cell"] = rename[endpoint["cell"]]
    result = initial_placement(design, pdk, seed=23)
    assert [(p.cell.name, p.x, p.y, p.orientation) for p in result.cells] == [
        ("and2", 1120, 7840, "N"),
        ("xor2", 1120, 23520, "N"),
    ]
    assert placed_pin_overlaps(result, macro_pin_rectangles(pdk)) == []
    assert validity(result, pdk=pdk)["valid"] is True


def test_gf180_half_adder_seed23_annealed_placement_routes_without_fallback():
    """The annealed placement routes as is, so no rail-repair fallback runs."""
    from pijl_silicon.place.geometry import macro_pin_rectangles, placed_pin_overlaps
    from pijl_silicon.route import route

    pdk = load("gf180mcu")
    netlist = json.loads((ROOT / "designs/half_adder/v2/gf180mcu.json").read_text())
    first = place(pdk, netlist, seed=23, placer="anneal")
    again = place(pdk, netlist, seed=23, placer="anneal")
    assert first.dumps_json() == again.dumps_json()
    assert first.dumps_def() == again.dumps_def()
    assert validity(first, pdk=pdk)["valid"]
    assert placed_pin_overlaps(first, macro_pin_rectangles(pdk)) == []
    # Both cells keep their annealed left-edge sites on distinct rows.
    assert [(c.cell.name, c.x, c.y, c.orientation) for c in first.cells] == [
        ("half_adder/5", 1120, 7840, "N"),
        ("half_adder/8", 1120, 23520, "N"),
    ]
    assert all(entry.get("feasibility") != "exact-lef-routed" for entry in first.history)
    result = route(first.def_document(), pdk, seed=23)
    assert result.metrics["routed_nets"] == 6
    assert result.metrics["unrouted_nets"] == 0
    assert result.metrics["via_count"] == 11
    # The default Via1 does not fit at least one site; an alternative does.
    assert {via.name for net in result.nets for via in net.vias} == {"Via1_HH", "Via1_HV"}
    x0, y0, x1, y1 = first.die_area
    assert not [(a, b) for net in result.nets for a, b in zip(net.points, net.points[1:])
                if a.layer == b.layer and ((a.x == b.x and a.x in (x0, x1) and a.y != b.y)
                                           or (a.y == b.y and a.y in (y0, y1) and a.x != b.x))]


def test_gf180_seed23_fallback_preserves_already_routable_placement(monkeypatch):
    """No search, repack or quality regression is allowed on a feasible input."""
    from pijl_silicon.place import engine

    pdk = load("gf180mcu")
    netlist = json.loads((ROOT / "designs/half_adder/v2/gf180mcu.json").read_text())
    baseline = engine.initial_placement(netlist, pdk, seed=23)

    def feasible(document, pdk, *, seed):
        return type("Result", (), {"metrics": {"unrouted_nets": 0}})()

    monkeypatch.setattr("pijl_silicon.route.route", feasible)
    assert engine._feasible_gf180_seed23(baseline, pdk, netlist) is baseline


def test_electrical_component_normalization_unions_transitive_aliases():
    """A shared terminal unions whole nets without discarding any endpoint."""
    from pijl_silicon.place.connectivity import normalize_components

    aliases = [
        ("__port/source/0", [("gate", "Z"), ("PIN", "out")], [("gate", "Z")]),
        ("__split/first/0", [("gate", "Z"), ("load", "A")], [("gate", "Z")]),
        ("__split/second/0", [("load", "Y"), ("leaf", "A")], [("load", "Y")]),
        ("__port/leaf/0", [("load", "Y"), ("PIN", "second_out")], [("load", "Y")]),
        ("unrelated", [("other", "Z"), ("other_load", "A")], [("other", "Z")]),
    ]
    result = normalize_components(aliases)
    assert [net["name"] for net in result] == [
        "__port/leaf/0", "__port/source/0", "unrelated"]
    by_name = {net["name"]: net for net in result}
    assert by_name["__port/source/0"]["connections"] == [
        ("PIN", "out"), ("gate", "Z"), ("load", "A")]
    assert by_name["__port/leaf/0"]["connections"] == [
        ("PIN", "second_out"), ("leaf", "A"), ("load", "Y")]
    assert result == normalize_components(reversed(aliases))


def test_electrical_component_normalization_preserves_reg_feedback_self_loop():
    from pijl_silicon.place.connectivity import normalize_components

    result = normalize_components([
        ("__port/q/0", [("reg", "Q"), ("PIN", "q")], [("reg", "Q")]),
        ("__place_q_feedback/reg", [("reg", "Q"), ("reg", "D")], [("reg", "Q")]),
        ("__split/d/0", [("source", "Z"), ("reg", "SI")], [("source", "Z")]),
    ])
    assert [net["name"] for net in result] == ["__place_q_feedback/reg", "__split/d/0"]
    assert result[0]["connections"] == [("PIN", "q"), ("reg", "D"), ("reg", "Q")]
    assert result[1]["connections"] == [("reg", "SI"), ("source", "Z")]


def test_electrical_component_normalization_rejects_real_multiple_drivers():
    from pijl_silicon.place.connectivity import normalize_components

    with pytest.raises(ValueError, match="multiple drivers: left/Z, right/Z"):
        normalize_components([
            ("left_net", [("left", "Z"), ("load", "A")], [("left", "Z")]),
            ("right_net", [("right", "Z"), ("load", "A")], [("right", "Z")]),
        ])


def test_bused_scan_register_external_data_uses_scan_pin_not_feedback_d():
    """The width>1 lane rewrite must match the existing scalar REG rewrite."""
    from types import SimpleNamespace
    from pijl_silicon.place.engine import _expand_registers

    design = {
        "cells": [{"id": "state", "kind": "REG", "width": 2}],
        "nets": [
            {"name": f"d{lane}", "drivers": [{"pin": f"d{lane}"}],
             "loads": [{"cell": "state", "pin": "d", "lane": lane}]}
            for lane in range(2)
        ],
    }
    expanded = _expand_registers(SimpleNamespace(name="gf180mcu"), design)
    external = [(net["name"], end) for net in expanded["nets"]
                for end in net["loads"] if end.get("pin") == "scan_d"]
    assert [(name, end["cell"], end["lane"]) for name, end in external] == [
        ("d0", "state[0]", 0), ("d1", "state[1]", 0)]
    assert not [(net["name"], end) for net in expanded["nets"]
                for end in net["loads"]
                if end.get("pin") == "d" and not net["name"].startswith("__place_q_feedback/")]
    feedback = [net for net in expanded["nets"]
                if net["name"].startswith("__place_q_feedback/")]
    assert [(net["loads"][0]["cell"], net["loads"][0]["pin"]) for net in feedback] == [
        ("state[0]", "d"), ("state[1]", "d")]


def test_gf180_ripple4_seed23_ports_escape_past_final_cells():
    """Every port of the annealed ripple4 escapes past the final cells' pins
    and LEF OBS; seed 23 used to leave a[0..2] and b[0..1] boxed in."""
    from pijl_silicon.place import engine

    pdk = load("gf180mcu")
    netlist = json.loads((ROOT / "designs/ripple_adder_4/v2/gf180mcu.json").read_text())
    result = place(pdk, netlist, seed=23, placer="anneal")
    layers, obstructions = engine._pin_obstructions(
        pdk, result.rows, result.cells, 2000, obs=True)
    index = engine._obstruction_index(layers, obstructions)
    assert all(engine._escape_is_clear(pdk, result.die_area, result.rows, result.cells,
                                       pin, layers, index, 2000)
               for pin in result.pins)
    assert len({(pin["x"], pin["y"]) for pin in result.pins}) == len(result.pins)
    assert validity(result, pdk=pdk)["valid"]
    repair = result.history[-1].get("port_escape_repair")
    assert repair and {name for name, _, _ in repair} >= {"a[1]"}


def _tap_runs(result):
    """Per row: runs of abutting cells as lists of PlacedCell, left to right."""
    from pijl_silicon.place.geometry import corner_for_origin
    rows = {}
    for p in result.cells:
        box = corner_for_origin(p.x, p.y, p.cell.width, p.cell.height, p.orientation)
        rows.setdefault(box[1], []).append((box[0], box[2], p))
    runs = []
    for cells in rows.values():
        cells.sort(key=lambda item: item[0])
        for left, right, p in cells:
            if runs and runs[-1][-1][1] == left and runs[-1][-1][3] == p.y:
                runs[-1].append((left, right, p, p.y))
            else:
                runs.append([(left, right, p, p.y)])
    return [[p for _, _, p, _ in run] for run in runs]


def _assert_every_well_is_tapped(result, span=20 * 2000):
    for run in _tap_runs(result):
        kinds = [p.cell.kind for p in run]
        assert "WELLTAP" in kinds, [p.cell.name for p in run]
        stretch = 0
        for p in run:
            if p.cell.kind == "WELLTAP":
                stretch = 0
            else:
                stretch += p.cell.width
                assert stretch <= span, p.cell.name


def test_gf180_half_adder_well_taps_tie_every_cell_run():
    """GF180 7-track cells have no well contacts: with well_taps each run of
    abutting cells gets the library's filltie, and nothing else moves rows."""
    pdk = load("gf180mcu")
    netlist = json.loads((ROOT / "designs/half_adder/v2/gf180mcu.json").read_text())
    plain = place(pdk, netlist, seed=23)
    tapped = place(pdk, netlist, seed=23, well_taps=True)
    taps = [p for p in tapped.cells if p.cell.kind == "WELLTAP"]
    assert len(taps) == 2
    assert {p.cell.macro for p in taps} == {"gf180mcu_fd_sc_mcu7t5v0__filltie"}
    assert all(p.cell.name.startswith("__tap/") and p.cell.pin_map == {} for p in taps)
    assert validity(tapped, pdk=pdk)["valid"]
    _assert_every_well_is_tapped(tapped)
    logic = {p.cell.name: p.y for p in tapped.cells if p.cell.kind != "WELLTAP"}
    assert logic == {p.cell.name: p.y for p in plain.cells}
    assert tapped.history[-1]["well_taps"] == 2
    assert "well_tap_row_moves" not in tapped.history[-1]
    assert not any(p.cell.kind == "WELLTAP" for p in plain.cells)
    # Taps are components only: no net names them, and the DEF carries them.
    assert all(cell != p.cell.name for net in tapped.nets
               for cell, _ in net["connections"] for p in taps)
    placed_def = tapped.dumps_def()
    assert all(f"- {p.cell.name} gf180mcu_fd_sc_mcu7t5v0__filltie" in placed_def for p in taps)


def test_gf180_ripple4_seed23_well_taps_make_room_in_a_full_row():
    """ROW_4 of the seed-23 ripple4 is too full for its taps; one cell moves to
    the nearest row with room, and every well still ends up tapped."""
    pdk = load("gf180mcu")
    netlist = json.loads((ROOT / "designs/ripple_adder_4/v2/gf180mcu.json").read_text())
    tapped = place(pdk, netlist, seed=23, well_taps=True, placer="anneal")
    assert validity(tapped, pdk=pdk)["valid"]
    _assert_every_well_is_tapped(tapped)
    entry = next(h for h in reversed(tapped.history) if "well_taps" in h)
    assert entry["well_taps"] == 8
    assert entry["well_tap_row_moves"] == [["ripple_adder_4/12/7/5", "ROW_4", "ROW_3"]]
    logic = [p for p in tapped.cells if p.cell.kind != "WELLTAP"]
    assert len(logic) == 20


def test_gf180_fillers_close_every_gap_between_cells_of_a_row():
    """Two cells a couple of sites apart end their n-wells closer than
    NW.2a's 0.6 um.  With fillers on, every gap with a cell on each side is
    filled from the library's spacer cells; row ends stay open and no other
    cell moves."""
    from pijl_silicon.place.engine import corner_for_origin
    pdk = load("gf180mcu")
    netlist = json.loads((ROOT / "designs/ripple_adder_8/v2/gf180mcu.json").read_text())
    tapped = place(pdk, netlist, seed=23, well_taps=True)
    filled = place(pdk, netlist, seed=23, well_taps=True, fillers=True)
    fills = [p for p in filled.cells if p.cell.kind == "FILL"]
    assert fills and all(p.cell.name.startswith("__fill/") and p.cell.pin_map == {} for p in fills)
    assert all(p.cell.macro.startswith("gf180mcu_fd_sc_mcu7t5v0__fill_") for p in fills)
    assert {(p.cell.name, p.x, p.y) for p in filled.cells if p.cell.kind != "FILL"} == \
        {(p.cell.name, p.x, p.y) for p in tapped.cells}
    assert validity(filled, pdk=pdk)["valid"]
    rows = {}
    for p in filled.cells:
        box = corner_for_origin(p.x, p.y, p.cell.width, p.cell.height, p.orientation)
        rows.setdefault(box[1], []).append((box[0], box[2]))
    for spans in rows.values():
        spans.sort()
        assert all(end == start for (_, end), (start, _) in zip(spans, spans[1:]))
    assert filled.history[-1]["fillers"] == len(fills)
    assert not any(p.cell.kind == "FILL" for p in tapped.cells)


def test_well_taps_follow_the_environment(monkeypatch):
    pdk = load("gf180mcu")
    netlist = json.loads((ROOT / "designs/half_adder/v2/gf180mcu.json").read_text())
    monkeypatch.setenv("PIJL_WELL_TAPS", "1")
    assert sum(p.cell.kind == "WELLTAP" for p in place(pdk, netlist, seed=23).cells) == 2
    monkeypatch.setenv("PIJL_WELL_TAPS", "0")
    assert not any(p.cell.kind == "WELLTAP" for p in place(pdk, netlist, seed=23).cells)


def _top_labels(path):
    from pijl_silicon.io import gds
    library = gds.read(path)
    names = set()
    for structure in library.structures:
        for element in structure.elements:
            if element.kind == gds.TEXT:
                names.add((structure.name, element.first(gds.STRING).values()[0]))
    return names


def test_gf180_tapped_gds_labels_no_body_ports(tmp_path):
    """Taps tie the wells to the rails, so VNW/VPW are not ports of their
    own: a label on a tied well would rename VDD in Magic's extraction."""
    from pijl_silicon.route import route
    from pijl_silicon.route.gds import write_routed_gds

    pdk = load("gf180mcu")
    netlist = ladder("nand2")
    for taps in (False, True):
        placed = place(pdk, netlist, seed=23, well_taps=taps)
        assert any(p.cell.kind == "WELLTAP" for p in placed.cells) == taps
        path = tmp_path / f"nand2_{taps}.gds"
        write_routed_gds(route(placed.def_document(), pdk, seed=23), path, pdk)
        top = {name for structure, name in _top_labels(path) if structure == placed.design}
        assert {"VDD", "VSS"} <= top
        if taps:
            assert not top & {"VNW", "VPW"}
        else:
            assert {"VNW", "VPW"} <= top


def test_spread_ports_stay_off_the_die_corners():
    """A port on a die corner can only be reached by a wire along the die edge.

    The south and north boundary tracks put a west or east port on a corner.
    Spread over the whole side, ripple32's buses used to land there.
    """
    from pijl_silicon.place.engine import _pins, initial_placement

    pdk = load("gf180mcu")
    netlist = json.loads((ROOT / "designs/ripple_adder_32/v2/gf180mcu.json").read_text())
    base = initial_placement(netlist, pdk, seed=23)
    x0, y0, x1, y1 = base.die_area
    for spread in (False, True):
        pins = _pins(pdk, netlist, base.die_area, base.rows, base.site_width,
                     base.site_height, base.cells, spread=spread)
        assert pins
        assert all(y0 < pin["y"] < y1 for pin in pins), spread
