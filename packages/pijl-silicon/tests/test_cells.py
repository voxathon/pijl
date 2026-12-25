from __future__ import annotations

import json
from pathlib import Path

import pytest

from pijl_silicon.cellgen import dumps, generate
from pijl_silicon.cells.lef import read_macros
from pijl_silicon.cells.liberty import load, parse
from pijl_silicon.cells.model import build_parts, split_drive


def test_parse_combinational_and_ff_and_latch():
    root = parse(r'''
      library(example) {
        cell(test__nand2_1) {
          pin(A1) { direction : input; }
          pin(A2) { direction : input; }
          pin(ZN) { direction : output; function : "(!(A1&A2))"; }
        }
        cell(test__nand2_2) {
          pin(A1) { direction : input; }
          pin(A2) { direction : input; }
          pin(ZN) { direction : output; function : "(!(A1&A2))"; }
        }
        cell(test__dffq_1) {
          ff(IQ, IQN) { clocked_on : "CLK"; next_state : "D";
            clear : "!RN"; preset : "!SN"; }
          pin(CLK) { direction : input; }
          pin(D) { direction : input; }
          pin(Q) { direction : output; }
        }
        cell(test__latq_1) {
          latch(IQ, IQN) { enable : "GATE"; data_in : "D"; }
          pin(D) { direction : input; }
          pin(GATE) { direction : input; }
          pin(Q) { direction : output; }
        }
      }
    ''')
    cells = root.first("library").find("cell")
    assert len(cells) == 4
    dff = cells[2].first("ff")
    assert dff.name == "IQ, IQN"
    assert dff.get("clocked_on") == "CLK"
    assert cells[3].first("latch").get("data_in") == "D"


def test_collapses_drives_and_reads_lef_sizes(tmp_path: Path):
    lib = tmp_path / "test.lib"
    lef = tmp_path / "test.lef"
    lib.write_text('''
      library(test) {
        cell(test__nand2_2) {
          pin(A1) { direction : input; }
          pin(A2) { direction : input; }
          pin(ZN) { direction : output; function : "(!(A1&A2))"; }
        }
        cell(test__nand2_1) {
          pin(A1) { direction : input; }
          pin(A2) { direction : input; }
          pin(ZN) { direction : output; function : "(!(A1&A2))"; }
        }
        cell(test__dffq_1) {
          ff(IQ, IQN) { clocked_on : "CLK"; next_state : "D"; }
          pin(CLK) { direction : input; }
          pin(D) { direction : input; }
          pin(Q) { direction : output; }
        }
      }
    ''', encoding="utf-8")
    lef.write_text('''
      MACRO test__nand2_1
        SIZE 5.600 BY 3.920 ;
        PIN A1
          DIRECTION INPUT ;
        END A1
        PIN A2
          DIRECTION INPUT ;
        END A2
        PIN ZN
          DIRECTION OUTPUT ;
        END ZN
      END test__nand2_1
      MACRO test__nand2_2
        SIZE 6.720 BY 3.920 ;
      END test__nand2_2
      MACRO test__dffq_1
        SIZE 20.160 BY 3.920 ;
      END test__dffq_1
    ''', encoding="utf-8")
    parts = generate(lib, lef)
    assert len(parts) == 2
    nand = next(part for part in parts if part["family"] == "nand2")
    assert [v["drive"] for v in nand["variants"]] == [1, 2]
    assert [v["width_um"] for v in nand["variants"]] == [5.6, 6.72]
    assert nand["variants"][0]["height_um"] == 3.92
    dff = next(part for part in parts if part["family"] == "dffq")
    assert dff["sequential"] is True
    assert dff["memory"]["kind"] == "ff"
    assert dff["memory"]["state"] == ["IQ", "IQN"]
    assert dff["memory"]["next_state"] == "D"
    assert dumps(parts) == dumps(generate(lib, lef))


def test_drive_split_requires_suffix():
    assert split_drive("sky130_fd_sc_hd__nand2_4") == ("sky130_fd_sc_hd__nand2", 4)
    with pytest.raises(ValueError):
        split_drive("sky130_fd_sc_hd__tap")


def test_suffixless_logic_cells_are_parts_not_dropped(tmp_path: Path):
    lib = tmp_path / "test.lib"
    lef = tmp_path / "test.lef"
    lib.write_text('''
      library(test) {
        cell(test__tiehi) { pin(HI) { direction : output; function : "1"; } }
        cell(test__hold) { pin(Z) { direction : inout; function : "Z"; three_state : "1"; } }
        cell(test__filler_1) { pg_pin(VDD) { voltage_name : VDD; } }
      }
    ''', encoding="utf-8")
    lef.write_text('''
      MACRO test__tiehi
        SIZE 1.0 BY 2.0 ;
      END test__tiehi
      MACRO test__hold
        SIZE 1.0 BY 2.0 ;
      END test__hold
      MACRO test__filler_1
        SIZE 1.0 BY 2.0 ;
      END test__filler_1
    ''', encoding="utf-8")
    parts = generate(lib, lef)
    assert [part["family"] for part in parts] == ["hold", "tiehi"]
    assert all(part["drives"] if "drives" in part else [v["drive"] for v in part["variants"]] == [1]
               for part in parts)
    assert next(part for part in parts if part["family"] == "tiehi")["pins"][0]["function"] == "1"


def test_mismatched_family_pins_are_not_silently_merged():
    root = parse('''
      library(t) {
        cell(t__x_1) { pin(A) { direction : input; } pin(Y) { function : "A"; } }
        cell(t__x_2) { pin(B) { direction : input; } pin(Y) { function : "B"; } }
      }
    ''')
    lib = root.first("library")
    cells = lib.find("cell")
    macros = {c.name: read_macros_from_size(c.name) for c in cells}
    with pytest.raises(ValueError, match="differs in pins"):
        build_parts("t", cells, macros)


def read_macros_from_size(name):
    class Macro:
        width_um = 1.0
        height_um = 1.0
    return Macro()


PDK = Path("/opt/pdks/gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0")
LIB = PDK / "lib/gf180mcu_fd_sc_mcu7t5v0__tt_025C_3v30.lib"
LEF = PDK / "lef/gf180mcu_fd_sc_mcu7t5v0.lef"


@pytest.mark.skipif(not LIB.exists() or not LEF.exists(), reason="installed gf180mcu PDK required")
def test_gf180mcu_nand2_and_dffq_vertical_slice():
    parts = generate(LIB, LEF)
    nand = next(p for p in parts if p["family"] == "nand2")
    assert nand["kind"] == "comb:nand2"
    assert [v["drive"] for v in nand["variants"]] == [1, 2, 4]
    assert nand["variants"][0]["cell"] == "gf180mcu_fd_sc_mcu7t5v0__nand2_1"
    assert nand["variants"][0]["width_um"] == 2.8
    assert nand["variants"][0]["height_um"] == 3.92
    zn = next(p for p in nand["pins"] if p["name"] == "ZN")
    assert zn["direction"] == "output"
    assert zn["function"] == "((!A1)|(!A2))"
    dff = next(p for p in parts if p["family"] == "dffq")
    assert dff["sequential"] is True
    assert dff["memory"] == {
        "kind": "ff", "state": ["IQ1", "IQN1"], "clocked_on": "CLK",
        "next_state": "D", "enable": None, "data_in": None,
        "clear": None, "preset": None, "clear_preset_var1": None,
        "clear_preset_var2": None,
    }
    assert len({p["family"] for p in parts}) == len(parts)
    assert json.loads(dumps(parts)) == parts


@pytest.mark.parametrize(
    ("lib", "lef", "families", "sequential"),
    [
        (LIB, LEF, 64, 18),
        (
            Path("/opt/pdks/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"),
            Path("/opt/pdks/sky130A/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef"),
            154,
            33,
        ),
        (
            Path("/opt/pdks/ihp-sg13g2/libs.ref/sg13g2_stdcell/lib/sg13g2_stdcell_typ_1p20V_25C.lib"),
            Path("/opt/pdks/ihp-sg13g2/libs.ref/sg13g2_stdcell/lef/sg13g2_stdcell.lef"),
            45,
            12,
        ),
    ],
)
def test_all_installed_pdk_families(lib, lef, families, sequential):
    parts = generate(lib, lef)
    assert len(parts) == families
    assert sum(part["sequential"] for part in parts) == sequential
    assert all(part["variants"] for part in parts)
    assert all(variant["width_um"] > 0 and variant["height_um"] > 0
               for part in parts for variant in part["variants"])
    assert [part["family"] for part in parts] == sorted(part["family"] for part in parts)
    assert json.loads(dumps(parts)) == parts


def test_quoted_group_names_and_continuation():
    root = parse('library ("x") { cell ("p__inv_1") {\n'
                 '  function : "a";\n'
                 '  values("1", \\\n         "2");\n'
                 '  pin(Y) { direction : output; function : "!A"; }\n'
                 '} }')
    assert root.first("library").name == "x"
    assert root.first("library").first("cell").name == "p__inv_1"


def test_boolean_grammar_precedence_postfix_and_truth_table():
    from pijl_silicon.cells.boolean import BooleanSyntaxError, parse_expression, truth_table
    expression = parse_expression("A | B * !C' ^ D")
    # postfix ' applies to C, ! then flips it back; * binds more tightly than |
    assert expression.evaluate({"A": 0, "B": 1, "C": 0, "D": 1}) is True
    assert expression.evaluate({"A": 0, "B": 1, "C": 0, "D": 0}) is False
    assert parse_expression("A''").evaluate({"A": 1}) is True
    assert parse_expression("A+B").evaluate({"A": 0, "B": 1}) is True
    assert len(truth_table("!(A1&A2)")) == 4
    assert [out for _, out in truth_table("A&B", ("A", "B"))] == [False, False, False, True]
    for bad in ("", "A&", "(A", "A B", "A;", "__import__('os')"):
        with pytest.raises(BooleanSyntaxError):
            parse_expression(bad)
    with pytest.raises(KeyError):
        parse_expression("A&B").evaluate({"A": True})
    with pytest.raises(ValueError):
        parse_expression("A").evaluate({"A": 2})


def test_statetable_parser_and_transition():
    from pijl_silicon.cells.statetable import parse_statetable
    table = parse_statetable('CLK GATE", "M0', 'L L : - : L,L H : - : H,H - : - : N')
    assert table.inputs == ("CLK", "GATE")
    assert table.state == ("M0",)
    assert len(table.rows) == 3
    assert table.transition({"CLK": "0", "GATE": "H"}, ("0",)) == ("1",)
    assert table.transition({"CLK": "H", "GATE": "L"}, ("1",)) == ("N",)
    assert parse_statetable('"CLK GATE", "M0"', '0 0 : - : 0').inputs == ("CLK", "GATE")
    with pytest.raises(ValueError, match="no state-table row"):
        table.transition({"CLK": "X", "GATE": "L"}, ("0",))
    with pytest.raises(ValueError, match="colons"):
        parse_statetable("CLK,M0", "L : H")


def test_cartoon_parts_match_builtin_generic_gate_contract():
    from pijl_silicon.cells.boolean import truth_table
    from pijl_silicon.cells.generic import generic_cartoon_dicts
    parts = generic_cartoon_dicts()
    assert [p["family"] for p in parts] == ["AND", "BUF", "NAND", "NOT", "OR", "TRI", "XOR"]
    assert all(p["library"] == "pijl-generic" and p["cartoon"] for p in parts)
    assert all(not p["real_delay"] and p["variants"] == [] for p in parts)
    functions = {p["family"]: next(pin["function"] for pin in p["pins"] if pin["direction"] == "output")
                 for p in parts}
    assert [out for _, out in truth_table(functions["NAND"])] == [True, True, True, False]
    assert [out for _, out in truth_table(functions["XOR"])] == [False, True, True, False]
    assert next(p for p in parts if p["family"] == "TRI")["pins"][-1]["three_state"] == "en"
    assert dumps(parts) == dumps(generic_cartoon_dicts())


def test_invalid_boolean_reference_is_not_silently_merged():
    root = parse('library(t) { cell(t__bad_1) { pin(A) { direction : input; } '
                 'pin(Y) { direction : output; function : "A&B"; } } }')
    cell = root.first("library").first("cell")
    with pytest.raises(ValueError, match="undeclared"):
        build_parts("t", [cell], {cell.name: read_macros_from_size(cell.name)})


def test_statetable_is_retained_in_generated_part():
    lib = LIB
    if not lib.exists():
        pytest.skip("installed gf180mcu PDK required")
    parts = generate(lib, LEF)
    gate = next(p for p in parts if p["family"] == "icgtn")
    assert gate["sequential"] and gate["kind"] == "statetable:icgtn"
    assert gate["memory"] is None
    assert gate["state_table"]["inputs"] == ["CLKN", "E", "TE"]
    assert gate["state_table"]["state"] == ["IQ3", "IQN3"]
    assert len(gate["state_table"]["rows"]) == 4


@pytest.mark.parametrize(
    ("lib", "lef", "families"),
    [
        (
            Path("/opt/pdks/gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0/lib/gf180mcu_fd_sc_mcu7t5v0__ff_n40C_3v60.lib"),
            LEF,
            64,
        ),
        (
            Path("/opt/pdks/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__ss_n40C_1v60.lib"),
            Path("/opt/pdks/sky130A/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef"),
            154,
        ),
        (
            Path("/opt/pdks/ihp-sg13g2/libs.ref/sg13g2_stdcell/lib/sg13g2_stdcell_slow_1p08V_125C.lib"),
            Path("/opt/pdks/ihp-sg13g2/libs.ref/sg13g2_stdcell/lef/sg13g2_stdcell.lef"),
            45,
        ),
    ],
)
def test_slow_and_fast_liberty_corners(lib, lef, families):
    if not lib.exists() or not lef.exists():
        pytest.skip("installed PDK corner required")
    parts = generate(lib, lef)
    assert len(parts) == families
    assert [p["family"] for p in parts] == sorted({p["family"] for p in parts})
    assert all(p["variants"] for p in parts)


def test_all_installed_corner_function_and_size_outputs_are_equivalent():
    root = Path("/opt/pdks/ihp-sg13g2/libs.ref/sg13g2_stdcell")
    if not root.exists():
        pytest.skip("installed IHP PDK required")
    macros = read_macros(root / "lef/sg13g2_stdcell.lef")
    expected = None
    paths = sorted((root / "lib").glob("*.lib"))
    assert len(paths) == 6
    for path in paths:
        library, cells = load(path)
        parts = build_parts(library.name, cells, macros)
        normalized = []
        for part in parts:
            data = part.to_dict()
            data["library"] = "corner-independent"
            normalized.append(data)
        if expected is None:
            expected = normalized
        assert normalized == expected, path.name


def test_lef_clock_and_power_use_classification():
    if not LEF.exists():
        pytest.skip("installed gf180mcu PDK required")
    macros = read_macros(LEF)
    dff = macros["gf180mcu_fd_sc_mcu7t5v0__dffq_1"]
    assert dff.uses["CLK"] == "CLOCK"
    assert dff.uses["VDD"] == "POWER"
    assert dff.uses["VSS"] == "GROUND"
    assert dff.directions["CLK"] == "INPUT"


@pytest.mark.slow
@pytest.mark.parametrize(
    ("name", "corner_files", "families", "combinational", "sequential", "variants"),
    [
        ("gf180mcu", 15, 64, 46, 18, 214),
        ("sky130", 18, 154, 121, 33, 416),
        ("ihp-sg13g2", 6, 45, 33, 12, 76),
    ],
)
def test_every_installed_liberty_corner_generates_identical_logical_parts(
    name, corner_files, families, combinational, sequential, variants
):
    """Exercise every installed corner, not just the selected typical one.

    Cell identity, function/state semantics, drive assignment and LEF sizing
    must not depend on PVT annotations. Library names and statetable source
    formatting are retained in each generated artifact; only those two source
    annotations are excluded from the cross-corner semantic comparison.
    """
    from pijl_silicon import pdk

    silicon_pdk = pdk.load(name)
    paths = sorted(silicon_pdk.cell_lib_path.parent.glob("*.lib"))
    assert len(paths) == corner_files
    assert silicon_pdk.cell_lib_path in paths
    expected = None
    for path in paths:
        parts = generate(path, silicon_pdk.cell_lef_path)
        assert len(parts) == families
        assert sum(not part["sequential"] for part in parts) == combinational
        assert sum(part["sequential"] for part in parts) == sequential
        assert sum(len(part["variants"]) for part in parts) == variants
        assert len({part["family"] for part in parts}) == families
        assert all(part["variants"] for part in parts)

        # Also prove byte determinism independently at every corner.
        assert dumps(parts) == dumps(generate(path, silicon_pdk.cell_lef_path))
        semantic = json.loads(dumps(parts))
        for part in semantic:
            part["library"] = "corner-independent"
            if part["state_table"] is not None:
                part["state_table"].pop("source")
        normalized = dumps(semantic)
        if expected is None:
            expected = normalized
        assert normalized == expected, path.name
