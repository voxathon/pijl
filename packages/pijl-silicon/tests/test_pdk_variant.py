"""Per-design PDK variants: RV32E routes on gf180mcuD's five metals."""
from pathlib import Path

import pytest
from pijl_silicon.pdk import load, variant_for


def test_default_variant_is_unchanged(tmp_path):
    pdk = load("gf180mcu", root=tmp_path)
    assert pdk.variant == "gf180mcuA"
    assert pdk.path("magic_tech") == tmp_path / "gf180mcuA/libs.tech/magic/gf180mcuA.tech"
    assert variant_for("gf180mcu", "inverter") == "gf180mcuA"
    assert variant_for("sky130", "rv32e") == "sky130A"


@pytest.mark.parametrize("name", ["rv32e", "RV32E", "rv-32e", "rv32_e"])
def test_rv32e_uses_gf180mcu_d(name, tmp_path):
    assert variant_for("gf180mcu", name) == "gf180mcuD"
    pdk = load("gf180mcu", root=tmp_path, design=name)
    assert pdk.variant == "gf180mcuD"
    assert pdk.pdk_root == tmp_path / "gf180mcuD"
    for key in ("magic_tech", "magic_drc", "magic_extract", "magic_rc",
                "magic_gds", "netgen_setup"):
        assert "gf180mcuA" not in str(pdk.path(key)), key
        assert "gf180mcuD" in pdk.path(key).name, key
    # Variant-independent library files keep their pinned relative paths.
    assert pdk.record["files"]["cell_lef"] == load("gf180mcu", root=tmp_path).record["files"]["cell_lef"]


def test_explicit_variant_wins_and_is_checked(tmp_path):
    assert load("gf180mcu", root=tmp_path, variant="gf180mcuA", design="rv32e").variant == "gf180mcuA"
    with pytest.raises(ValueError, match="not installed"):
        load("gf180mcu", root=tmp_path, variant="gf180mcuZ")
    with pytest.raises(ValueError, match="no pinned variant_files"):
        load("gf180mcu", root=tmp_path, variant="gf180mcuB")


def test_cli_reads_design_name(tmp_path):
    from pijl_silicon.cli import _design_name
    netlist = tmp_path / "x.json"
    netlist.write_text('{"name": "rv32e"}')
    placed = tmp_path / "x.def"
    placed.write_text("VERSION 5.8 ;\nDESIGN rv32e ;\nEND DESIGN\n")
    assert _design_name(netlist) == "rv32e"
    assert _design_name(placed) == "rv32e"
    assert _design_name(tmp_path / "missing.def") is None


@pytest.mark.slow
def test_installed_gf180mcu_d_has_five_routing_layers():
    from pijl_silicon.route import _layer_models
    pdk = load("gf180mcu", root="/opt/pdks", design="rv32e")
    pdk.require()
    names = [layer.name for layer in _layer_models(pdk)]
    assert names == ["Metal1", "Metal2", "Metal3", "Metal4", "Metal5"]
    assert [layer.name for layer in _layer_models(load("gf180mcu", root="/opt/pdks"))] == [
        "Metal1", "Metal2", "Metal3"]
