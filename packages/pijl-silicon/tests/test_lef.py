"""LEF round-trip tests using hand-written input and all three real cell LEFs."""
import os
from pathlib import Path

import pytest

from pijl_silicon.io import lef

PDK_ROOT = Path(os.environ.get("PDK_ROOT", "/opt/pdks"))
PDK_LEFS = [
    PDK_ROOT / "gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0/lef/gf180mcu_fd_sc_mcu7t5v0.lef",
    PDK_ROOT / "sky130A/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef",
    PDK_ROOT / "ihp-sg13g2/libs.ref/sg13g2_stdcell/lef/sg13g2_stdcell.lef",
]

SAMPLE = r'''# retained copyright
VERSION 5.8 ;
BUSBITCHARS "[]" ;
DIVIDERCHAR "/" ;
UNITS DATABASE MICRONS 1000 ;
MACRO example_nand2_1
  CLASS CORE ;
  ORIGIN 0 0 ;
  FOREIGN example_nand2_1 0 0 ;
  SIZE 2.0 BY 4.0 ;
  SYMMETRY X Y ;
  SITE unithd ;
  PROPERTY custom "quoted value" ;
  PIN A
    DIRECTION INPUT ;
    USE SIGNAL ;
    PORT
      LAYER li1 ;
        RECT 0.1 0.2 0.3 0.4 ;
        POLYGON 0 0 1 0 1 1 0 0 ;
    END
  END A
  PIN Y
    DIRECTION OUTPUT ;
    USE SIGNAL ;
    PORT
      LAYER met1 ;
        RECT 1.0 1.0 1.5 1.5 ;
    END
  END Y
  OBS
    LAYER met2 ;
      RECT 0 0 2 4 ;
  END
END example_nand2_1
END LIBRARY
'''


def test_semantic_macro_pin_and_shape_accessors():
    library = lef.parse(SAMPLE)
    macro = library.macro("example_nand2_1")
    assert macro.klass == "CORE"
    assert macro.size == (2.0, 4.0)
    assert macro.symmetry == ["X", "Y"]
    assert macro.properties == {"custom": '"quoted value"'}
    assert macro.pin("A").direction == "INPUT"
    geometry = macro.pin("A").ports[0].layers[0]
    assert geometry.name == "li1"
    assert [shape.kind for shape in geometry.shapes] == ["RECT", "POLYGON"]
    assert geometry.shapes[0].numbers() == [0.1, 0.2, 0.3, 0.4]
    assert macro.obstructions[0].layers[0].name == "met2"


def test_comments_tokens_and_second_pass_stability():
    first = lef.parse(SAMPLE)
    once = lef.dumps(first)
    assert "# retained copyright" in once
    assert 'BUSBITCHARS "[]" ;' in once
    second = lef.parse(once)
    assert lef.semantic_snapshot(first) == lef.semantic_snapshot(second)
    assert lef.dumps(second) == once


@pytest.mark.parametrize("path", PDK_LEFS, ids=lambda p: p.name)
def test_installed_cell_lefs_no_loss_and_second_pass_stable(path, tmp_path):
    if not path.is_file():
        pytest.skip(f"PDK cell LEF not installed: {path}")
    first = lef.read(path)
    once = lef.dumps(first)
    second = lef.parse(once)
    assert lef.semantic_snapshot(first) == lef.semantic_snapshot(second)
    assert lef.dumps(second) == once
    output = tmp_path / "cells.lef"
    lef.write(second, output)
    assert output.read_bytes() == once.encode("utf-8")
    assert len(first.macros) > 0
    for macro in first.macros:
        assert macro.size is not None, macro.name
        assert macro.klass is not None, macro.name


def test_missing_macro_fails_clearly():
    with pytest.raises(StopIteration):
        lef.parse(SAMPLE).macro("does_not_exist")
