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
        (LIB, LEF, 61, 16),
        (
            Path("/opt/pdks/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"),
            Path("/opt/pdks/sky130A/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef"),
            153,
            31,
        ),
        (
            Path("/opt/pdks/ihp-sg13g2/libs.ref/sg13g2_stdcell/lib/sg13g2_stdcell_typ_1p20V_25C.lib"),
            Path("/opt/pdks/ihp-sg13g2/libs.ref/sg13g2_stdcell/lef/sg13g2_stdcell.lef"),
            43,
            10,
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
