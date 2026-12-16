from pathlib import Path

import pytest
from pijl_silicon.pdk import DEFAULT_LOCK, available, load


def test_three_real_pdks_only():
    assert available() == ("gf180mcu", "ihp-sg13g2", "sky130")


@pytest.mark.parametrize("name", available())
def test_installed_pins_and_files(name):
    pdk = load(name, root="/opt/pdks")
    assert pdk.pdk_root == Path("/opt/pdks") / pdk.variant
    assert len(pdk.ciel_hash) == 40
    pdk.require()
    assert pdk.cell_lef_path.is_file()
    assert pdk.cell_gds_path.is_file()
    assert pdk.cell_lib_path.is_file()
    assert pdk.tech_lef_path.is_file()
    assert pdk.oracle["magic_tech"].is_file()
    assert pdk.oracle["netgen_setup"].is_file()


def test_unknown_pdk():
    with pytest.raises(ValueError, match="unknown PDK"):
        load("pijlium")


def test_lock_is_next_to_package():
    assert DEFAULT_LOCK.name == "pdks.lock"
    assert DEFAULT_LOCK.is_file()


def test_missing_pin_is_an_error(tmp_path):
    pdk = load("gf180mcu", root=tmp_path)
    with pytest.raises(OSError, match="variant directory"):
        pdk.require()


def test_explicit_root_does_not_use_process_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("PDK_ROOT", "/definitely/not/the/pdk")
    assert load("sky130", root=tmp_path).pdk_root == tmp_path / "sky130A"


def test_core_gds_layer_identity_is_explicit():
    from pijl_silicon.pdk.layers import gds_layers, layer_name, named_layers
    gf = {v.name: v.key for v in gds_layers("gf180mcu")}
    assert gf["m1"] == (34, 0)
    assert gf["via4"] == (41, 0)
    assert layer_name("gf180mcu", 34, 5) == "gds_34_5"
    assert named_layers("sky130", [(68, 20)]) == {"m1": (68, 20)}
    assert {v.name: v.key for v in gds_layers("ihp-sg13g2")}["m6"] == (126, 0)


def test_pdk_deck_resolution_is_explicit():
    from pijl_silicon.drc import parse_deck
    pdk = load("gf180mcu")
    layers = pdk.deck_layers(parse_deck("rule M1 width m1 230\n"))
    assert layers == {"m1": (34, 0)}
    with pytest.raises(ValueError, match="comp_mv"):
        pdk.deck_layers(parse_deck("rule D width comp_mv 300\n"))
