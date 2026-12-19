"""Focused DEF model, no-loss and deterministic writer tests."""
import importlib
import os
from pathlib import Path

import pytest


defio = importlib.import_module("pijl_silicon.io.def")

PDK_ROOT = Path(os.environ.get("PDK_ROOT", "/opt/pdks"))
PDK_CELL_LIBRARIES = {
    "gf180mcu": PDK_ROOT / "gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0",
    "sky130": PDK_ROOT / "sky130A/libs.ref/sky130_fd_sc_hd",
    "ihp-sg13g2": PDK_ROOT / "ihp-sg13g2/libs.ref/sg13g2_stdcell",
}
DEF_SUFFIXES = (".def", ".def.gz", ".def.bz2", ".def.xz", ".def.zip")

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


@pytest.mark.parametrize("family", sorted(PDK_CELL_LIBRARIES))
def test_installed_cell_library_has_no_vendor_def(family):
    """Record OQ-014's empty real-input corpus; this is not a DEF round trip.

    Stage 0 remains uncertified.  If a pinned installation later supplies a
    DEF, this assertion must be replaced by real no-loss/second-pass tests,
    not satisfied with SAMPLE or any engine-generated placement.
    """
    root = PDK_CELL_LIBRARIES[family]
    if not root.is_dir():
        pytest.skip(f"PDK cell library not installed: {root}")
    files = [path for path in root.rglob("*") if path.is_file()]
    assert files, root
    assert not [path for path in files
                if path.name.lower().endswith(DEF_SUFFIXES)]


def test_unterminated_input_is_rejected():
    with pytest.raises(defio.DEFError, match="unterminated"):
        defio.parse("DESIGN bad ;\nNETS 1 ;\n- n ( u A )\n")


def test_pin_physical_statements_are_one_logical_statement():
    """The place writer's actual multi-line PINS spelling keeps geometry.

    DEF permits each ``+`` attribute to have its own semicolon.  Those
    semicolons do not end the named pin.  Keep every token in the same
    semantic statement so routing can see the layer and placement.
    """
    text = """VERSION 5.8 ;
DESIGN inverter ;
UNITS DISTANCE MICRONS 2000 ;
DIEAREA ( 0 0 ) ( 6720 7840 ) ;
COMPONENTS 1 ;
- inverter/3 gf180mcu_fd_sc_mcu7t5v0__inv_1 + PLACED ( 0 0 ) N ;
END COMPONENTS
PINS 2 ;
- a + NET input_net + DIRECTION INPUT + USE SIGNAL ;
+ LAYER Metal1 ( 0 0 ) ( 1 1 ) ;
+ PLACED ( 0 3920 ) N ;
- y + NET output_net + DIRECTION OUTPUT + USE SIGNAL ;
+ LAYER Metal1 ( 0 0 ) ( 1 1 ) ;
+ PLACED ( 6720 3920 ) N ;
END PINS
NETS 2 ;
- input_net ( PIN a ) ( inverter/3 I ) ;
- output_net ( PIN y ) ( inverter/3 ZN ) ;
END NETS
END DESIGN
"""
    first = defio.parse(text)
    assert len(first.pins) == 2
    assert [pin.value("LAYER") for pin in first.pins] == ["Metal1", "Metal1"]
    assert [defio.DEFDocument._words(pin.statement)[-6:]
            for pin in first.pins] == [
        ["PLACED", "(", "0", "3920", ")", "N"],
        ["PLACED", "(", "6720", "3920", ")", "N"],
    ]
    once = defio.dumps(first)
    second = defio.parse(once)
    assert defio.semantic_snapshot(second) == defio.semantic_snapshot(first)
    assert defio.dumps(second) == once
    assert once.count("+ PLACED") == 3  # one component plus two top pins


def test_pin_continuation_comments_and_unknown_attributes_are_retained():
    text = """DESIGN x ;
PINS 1 ;
- a + NET n + USE SIGNAL ;
# geometry belongs to a, not an anonymous pin
+ LAYER Metal1 ( 0 0 ) ( 1 1 ) ;
+ PLACED ( 0 10 ) N ;
+ PROPERTY custom 9 ;
END PINS
NETS 1 ;
- n ( PIN a ) + USE SIGNAL ;
END NETS
END DESIGN
"""
    first = defio.parse(text)
    pin = first.pins[0]
    assert pin.value("LAYER") == "Metal1"
    assert pin.value("PROPERTY") == "custom"
    assert len(first.pins) == 1
    once = defio.dumps(first)
    assert "# geometry belongs to a, not an anonymous pin" in once
    second = defio.parse(once)
    assert defio.semantic_snapshot(first) == defio.semantic_snapshot(second)
    assert defio.dumps(second) == once


def test_actual_place_output_keeps_pin_geometry_through_route(tmp_path):
    """Regression: real ``pijl silicon place --def`` followed by route.

    Placement writes each pin's ``+ LAYER``/``+ PLACED`` as its own
    semicolon-terminated physical statement, matching real DEF files.  The
    parsed pins must expose that geometry and the router must consume it.
    """
    import json
    from pathlib import Path
    from pijl_silicon.pdk import load
    from pijl_silicon.place import place
    from pijl_silicon.route import route_file

    family = "gf180mcu"
    silicon_pdk = load(family)
    design = json.loads(
        (Path(__file__).parents[1] / "designs/inverter/v1/generic.json").read_text()
    )
    placed = place(silicon_pdk, design, seed=0)
    raw = placed.dumps_def()
    assert raw.count("+ LAYER ") == len(placed.pins)
    assert raw.count("+ PLACED (") == len(placed.pins) + len(placed.cells)
    placed_path = tmp_path / "placed.def"
    placed.write_def(placed_path)

    document = defio.read(placed_path)
    assert len(document.pins) == len(placed.pins)
    for pin in document.pins:
        assert pin.value("LAYER") == "Metal1"
        words = defio.DEFDocument._words(pin.statement)
        assert "PLACED" in words

    routed_def = tmp_path / "routed.def"
    report = route_file(placed_path, silicon_pdk, seed=0,
                        def_output=routed_def)
    # The router must make real physical LEF POWER/GROUND terminals explicit.
    # gf180mcu's inverter has VDD and VSS on routed Metal1, so the routed DEF
    # contains the two original signal nets plus two real supply nets.  Never
    # hide those unions behind the pre-route signal-only ``placed.nets`` view.
    signal_nets = {net["name"] for net in placed.nets}
    supply_nets = {"VDD", "VSS"}
    assert signal_nets.isdisjoint(supply_nets)
    assert len(signal_nets) == 2
    assert report.metrics["routed_nets"] == len(signal_nets) + len(supply_nets)
    assert report.metrics["unrouted_nets"] == 0
    routed = defio.read(routed_def)
    assert {net.name for net in routed.nets} == signal_nets | supply_nets
    net_by_name = {net.name: net for net in routed.nets}
    for supply in sorted(supply_nets):
        words = defio.DEFDocument._words(net_by_name[supply].statement)
        assert ("PIN", supply) in net_by_name[supply].connections
        assert ("inverter/3", supply) in net_by_name[supply].connections
        use = words.index("USE")
        expected_use = "POWER" if supply == "VDD" else "GROUND"
        assert words[use + 1] == expected_use
        assert "ROUTED" in words

    # Original top pins keep their placed geometry and placement.  The router
    # additionally emits one DIEAREA-edge external port per real supply net;
    # these preserve the physical return/supply path instead of dropping it.
    placed_by_name = {pin["name"]: pin for pin in placed.pins}
    routed_by_name = {pin.name: pin for pin in routed.pins}
    assert set(routed_by_name) == set(placed_by_name) | supply_nets
    for name, pin in placed_by_name.items():
        assert routed_by_name[name].name == pin["name"]
        assert routed_by_name[name].direction == pin["direction"]
    die_x0, die_y0, _die_x1, die_y1 = placed.die_area
    for supply in sorted(supply_nets):
        pin = routed_by_name[supply]
        assert pin.net == supply
        assert pin.direction == "INOUT"
        expected_use = "POWER" if supply == "VDD" else "GROUND"
        assert pin.value("USE") == expected_use
        assert pin.value("LAYER") == "Metal1"
        words = defio.DEFDocument._words(pin.statement)
        placed_at = words.index("PLACED")
        x, y = int(words[placed_at + 2]), int(words[placed_at + 3])
        assert x == die_x0
        assert die_y0 <= y <= die_y1
    assert all("PLACED" in defio.DEFDocument._words(p.statement)
               for p in routed.pins)
    assert defio.dumps(defio.parse(defio.dumps(routed))) == defio.dumps(routed)


def test_multiple_multiline_pins_do_not_merge_at_semicolon_continuation():
    """Only a leading-plus physical continuation extends the previous pin.

    Real OpenROAD/IHP DEF commonly omits semicolons until the end of a pin.
    A following '- b ... ;' is a new entry, not a continuation of '- a'.
    """
    text = """DESIGN pins ;
PINS 2 ;
- a + NET a + DIRECTION INPUT + USE SIGNAL
  + PORT
    + LAYER met1 ( 0 0 ) ( 10 10 )
    + PLACED ( 20 30 ) N ;
- b + NET b + DIRECTION OUTPUT + USE SIGNAL
  + PORT
    + LAYER met2 ( 0 0 ) ( 10 10 )
    + FIXED ( 40 50 ) S ;
END PINS
END DESIGN
"""
    first = defio.parse(text)
    assert [pin.name for pin in first.pins] == ["a", "b"]
    assert [pin.net for pin in first.pins] == ["a", "b"]
    assert [pin.value("LAYER") for pin in first.pins] == ["met1", "met2"]
    assert len(first.section("PINS").statements) == 2
    once = defio.dumps(first)
    second = defio.parse(once)
    assert [pin.name for pin in second.pins] == ["a", "b"]
    assert defio.semantic_snapshot(second) == defio.semantic_snapshot(first)
    assert defio.dumps(second) == once
