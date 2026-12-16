"""Focused DEF model, no-loss and deterministic writer tests."""
import importlib

import pytest


defio = importlib.import_module("pijl_silicon.io.def")

SAMPLE = r'''VERSION 5.8 ;
DIVIDERCHAR "/" ;
BUSBITCHARS "[]" ;
DESIGN tiny ;
UNITS DISTANCE MICRONS 1000 ;
DIEAREA ( 0 0 ) ( 10000 8000 ) ;
# keep this routing comment
COMPONENTS 2 ;
- u1 gf180mcu_fd_sc_mcu7t5v0__nand2_1 + PLACED ( 100 200 ) N ;
- u2 gf180mcu_fd_sc_mcu7t5v0__inv_1 + FIXED ( 500 600 ) FS + WEIGHT 3 ;
END COMPONENTS
PINS 2 ;
- A + NET A + DIRECTION INPUT + USE SIGNAL ;
- Y + NET Y + DIRECTION OUTPUT + USE SIGNAL ;
END PINS
NETS 2 ;
- A ( PIN A ) ( u1 A1 ) + USE SIGNAL ;
- Y ( u1 ZN ) ( u2 I ) ( PIN Y ) + ROUTED met2 ( 100 200 ) ( * 600 ) NEW met1 ;
END NETS
END DESIGN
'''


def test_typed_views_do_not_discard_source():
    doc = defio.parse(SAMPLE)
    assert doc.design == "tiny"
    assert doc.units_per_micron == 1000
    assert doc.die_area == (0, 0, 10000, 8000)
    assert [(c.name, c.macro) for c in doc.components] == [
        ("u1", "gf180mcu_fd_sc_mcu7t5v0__nand2_1"),
        ("u2", "gf180mcu_fd_sc_mcu7t5v0__inv_1"),
    ]
    assert doc.components[0].placement == defio.DEFPlacement("PLACED", 100, 200, "N")
    assert doc.components[1].placement.status == "FIXED"
    assert [(p.name, p.net, p.direction) for p in doc.pins] == [
        ("A", "A", "INPUT"), ("Y", "Y", "OUTPUT")]
    assert doc.nets[0].connections == [("PIN", "A"), ("u1", "A1")]
    assert doc.nets[1].connections == [("u1", "ZN"), ("u2", "I"), ("PIN", "Y")]
    assert doc.nets[1].routed_layers == ["met2"]
    # Coordinate tuples are not mistaken for instance/pin connections.
    assert all(isinstance(pin, str) for _, pin in doc.nets[1].connections)


def test_semantic_no_loss_and_second_pass_bytes(tmp_path):
    first = defio.parse(SAMPLE)
    once = defio.dumps(first)
    second = defio.parse(once)
    assert defio.semantic_snapshot(first) == defio.semantic_snapshot(second)
    assert defio.dumps(second) == once
    assert "# keep this routing comment" in once
    output = tmp_path / "placed.def"
    defio.write(second, output)
    assert output.read_bytes() == once.encode()
    assert defio.read(output).design == "tiny"


def test_unknown_section_and_extensions_are_retained():
    text = "DESIGN x ;\nGROUPS 1 ;\n- g + REGION r + PROPERTY custom 9 ;\nEND GROUPS\nBEGINEXT\nCUSTOM unknown data ;\nEND BEGINEXT\nEND DESIGN\n"
    first = defio.parse(text)
    once = defio.dumps(first)
    assert defio.dumps(defio.parse(once)) == once
    assert defio.semantic_snapshot(first) == defio.semantic_snapshot(defio.parse(once))
    assert "CUSTOM unknown data ;" in once


def test_unterminated_input_is_rejected():
    with pytest.raises(defio.DEFError, match="unterminated"):
        defio.parse("DESIGN bad ;\nNETS 1 ;\n- n ( u A )\n")
