from pathlib import Path

import pytest
from pijl_silicon.pdk import DEFAULT_LOCK, available, load


def test_three_real_pdks_only():
    assert available() == ("gf180mcu", "ihp-sg13g2", "sky130")


@pytest.mark.slow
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


@pytest.mark.slow
def test_core_gds_layer_identity_is_explicit():
    from pijl_silicon.pdk.layers import gds_layers, layer_name, named_layers
    gf = {v.name: v.key for v in gds_layers("gf180mcu")}
    assert gf["m1"] == (34, 0)
    assert gf["via4"] == (41, 0)
    assert layer_name("gf180mcu", 34, 5) == "gds_34_5"
    assert named_layers("sky130", [(68, 20)]) == {"m1": (68, 20)}
    assert {v.name: v.key for v in gds_layers("ihp-sg13g2")}["m6"] == (126, 0)


@pytest.mark.slow
def test_pdk_deck_resolution_is_explicit():
    from pijl_silicon.drc import parse_deck
    pdk = load("gf180mcu")
    layers = pdk.deck_layers(parse_deck("rule M1 width m1 230\n"))
    assert layers == {"m1": (34, 0)}
    with pytest.raises(ValueError, match="comp_mv"):
        pdk.deck_layers(parse_deck("rule D width comp_mv 300\n"))



def test_gds_adapter_preserves_identity_and_rejects_derived_selector(monkeypatch):
    import numpy as np
    from pijl_silicon.drc import parse_deck
    from pijl_silicon.pdk import gds_adapter as adapter

    class Shape:
        def __init__(self, layer, datatype, points):
            self.layer, self.datatype, self.points = layer, datatype, np.asarray(points)
            self.kind, self.path = "boundary", ("top",)

    class Layout:
        shapes = (Shape(34, 0, [(0, 0), (230, 0), (230, 300), (0, 300), (0, 0)]),
                  Shape(112, 1, [(0, 0), (10, 0), (10, 10), (0, 10)]))
        top = "top"

    class Library:
        pass

    monkeypatch.setattr(adapter, "flatten_gds", lambda library, top=None: Layout(), raising=False)
    monkeypatch.setattr(adapter, "convert_to_dbu", lambda layout, target: layout, raising=False)
    monkeypatch.setattr(adapter, "read", lambda source: Library(), raising=False)
    value = adapter.gds_polygons(load("gf180mcu"), Library(),
                                 parse_deck("rule M1 width m1 230\n"))
    assert value.polygons["m1"] == ([0, 0, 230, 300],)
    assert value.ignored_identities == ((112, 1, 1),)
    assert value.dbu_per_um == 1000
    with pytest.raises(ValueError, match="comp_mv"):
        adapter.gds_polygons(load("gf180mcu"), Library(),
                             parse_deck("rule D width comp_mv 300\n"))



@pytest.mark.slow
@pytest.mark.parametrize("name,module_name", [
    ("gf180mcu", "gf180mcu"), ("sky130", "sky130"), ("ihp-sg13g2", "ihp_sg13g2"),
])
def test_real_pdk_flatten_nm_and_unmapped_inventories(name, module_name):
    import importlib
    from pijl_silicon.io import gds
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    pdk = load(name)
    library = gds.read(pdk.cell_gds_path)
    cell = library.structures[0].name
    converted = gds.convert_to_dbu(gds.flatten_gds(library, top=cell), 1000)
    assert converted.dbu_per_um == 1000
    assert converted.shapes
    assert all(shape.points.dtype.name == "int64" for shape in converted.shapes)
    # Full vendor decks contain derived Magic paint identities. They must stop
    # adaptation, not disappear into an apparently clean geometry set.
    module = importlib.import_module(f"pijl_silicon.drc.{module_name}")
    with pytest.raises(ValueError, match="deck layers lack source-backed GDS mappings"):
        gds_polygons(pdk, library, module.deck(), top=cell)


@pytest.mark.slow
def test_pdk_parse_cache_reuses_identical_file_and_honours_bypass(monkeypatch):
    from pijl_silicon.pdk import cache
    cache.clear()
    pdk = load("gf180mcu")
    first = cache.read_lef(pdk.cell_lef_path)
    assert cache.read_lef(pdk.cell_lef_path) is first
    monkeypatch.setenv("PIJL_SILICON_PDK_CACHE", "0")
    assert cache.read_lef(pdk.cell_lef_path) is not first
    cache.clear()
