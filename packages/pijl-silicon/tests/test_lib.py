"""Liberty syntax-tree, timing-table and real-PDK round-trip tests."""
import os
from pathlib import Path

import pytest

from pijl_silicon.io import lib

PDK_ROOT = Path(os.environ.get("PDK_ROOT", "/opt/pdks"))
PDK_LIBS = [
    PDK_ROOT / "gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0/lib/gf180mcu_fd_sc_mcu7t5v0__tt_025C_1v80.lib",
    PDK_ROOT / "sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib",
    PDK_ROOT / "ihp-sg13g2/libs.ref/sg13g2_stdcell/lib/sg13g2_stdcell_typ_1p20V_25C.lib",
]
if not PDK_LIBS[-1].is_file():
    candidates = list((PDK_ROOT / "ihp-sg13g2/libs.ref/sg13g2_stdcell/lib").glob("*typ*25*.lib"))
    PDK_LIBS[-1] = candidates[0] if candidates else PDK_LIBS[-1]

SAMPLE = r'''/* copyright stays attached to the library */
library ("tiny_tt") {
  time_unit : "1ns" ;
  capacitive_load_unit (1,pf) ;
  voltage_unit : "1V" ;
  lu_table_template ("delay_2x2") {
    variable_1 : input_transition_time ;
    variable_2 : total_output_net_capacitance ;
    index_1 ("0.01, 0.1") ;
    index_2 ("0.001, 0.01") ;
  }
  cell ("nand2_1") {
    area : 12.5 ;
    pin ("A") {
      direction : input ;
      capacitance : 0.002 ;
      related_pin : "VPWR" ;
    }
    pin ("Y") {
      direction : output ;
      function : "(!(A*B))" ;
      timing () {
        related_pin : "A" ;
        timing_type : combinational ;
        cell_rise ("delay_2x2") {
          index_1 ("0.01, 0.1") ;
          index_2 ("0.001, 0.01") ;
          values ("0.1, 0.2", \
                  "0.3, 0.4") ;
        }
      }
    }
  }
  cell ("dff_1") {
    ff ("IQ", "IQN") {
      clocked_on : "CLK" ;
      next_state : "D" ;
    }
    pin ("Q") { direction : output ; function : "IQ" ; }
  }
}
'''


def test_semantic_cells_pins_and_tables():
    doc = lib.parse(SAMPLE)
    assert doc.library.name == "tiny_tt"
    assert doc.library.get("time_unit") == "1ns"
    assert [c.name for c in doc.cells] == ["nand2_1", "dff_1"]
    cell = doc.cell("nand2_1")
    assert cell.pins["A"].get("capacitance") == "0.002"
    assert cell.pins["Y"].get("function") == "(!(A*B))"
    assert cell.sequential is None
    assert doc.cell("dff_1").sequential.kind == "ff"
    timing = cell.pins["Y"].first("timing")
    table = lib.LibertyTimingTable(timing.first("cell_rise"))
    assert table.index_1 == (0.01, 0.1)
    assert table.values == ((0.1, 0.2), (0.3, 0.4))


def test_semantic_no_loss_and_second_pass_bytes(tmp_path):
    first = lib.parse(SAMPLE)
    once = lib.dumps(first)
    second = lib.parse(once)
    assert lib.semantic_snapshot(first) == lib.semantic_snapshot(second)
    assert lib.dumps(second) == once
    assert "/* copyright stays attached to the library */" in once
    assert 'related_pin : "VPWR" ;' in once
    output = tmp_path / "tiny.lib"
    lib.write(second, output)
    assert output.read_bytes() == once.encode()
    assert lib.read(output).cell("dff_1").sequential.kind == "ff"


def test_malformed_input_rejected():
    with pytest.raises(lib.LibertyError):
        lib.parse('library (x) { cell (c) { function : "oops ; } }')


@pytest.mark.parametrize("path", PDK_LIBS, ids=lambda p: p.name)
def test_installed_typical_libraries_lossless_and_stable(path):
    if not path.is_file():
        pytest.skip(f"PDK typical Liberty not installed: {path}")
    first = lib.read(path)
    assert first.cells
    once = lib.dumps(first)
    second = lib.parse(once)
    assert lib.semantic_snapshot(first) == lib.semantic_snapshot(second)
    assert lib.dumps(second) == once
    for cell in first.cells:
        # Both combinatorial and sequential cells survive the same model.
        assert cell.name
        for pin in cell.pins.values():
            assert pin.name
