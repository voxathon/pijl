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


@pytest.mark.slow
@pytest.mark.parametrize("name", available())
def test_installed_vendor_def_applicability_is_explicit(name):
    """OQ-014: no applicable vendor DEF exists; do not invent a corpus."""
    pdk = load(name, root="/opt/pdks")
    assert pdk.record["vendor_def_files"] == []
    assert pdk.vendor_def_paths == ()


def test_pinned_vendor_def_is_required(tmp_path):
    pdk = load("gf180mcu", root=tmp_path)
    (tmp_path / pdk.variant).mkdir()
    pdk.record["files"] = {}
    pdk.record["vendor_def_files"] = ["libs.ref/example/design.def"]
    with pytest.raises(OSError, match="missing vendor DEF"):
        pdk.require()


def test_unknown_pdk():
    with pytest.raises(ValueError, match="unknown PDK"):
        load("pijlium")


def test_lock_is_next_to_package():
    assert DEFAULT_LOCK.name == "pdks.lock"
    assert DEFAULT_LOCK.is_file()


def test_packaged_lock_matches_repository_pin():
    packaged = Path(__file__).parents[1] / "src/pijl_silicon/pdk/pdks.lock"
    assert packaged.read_bytes() == (Path(__file__).parents[1] / "pdks.lock").read_bytes()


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
                  Shape(999, 99, [(0, 0), (10, 0), (10, 10), (0, 10)]))
        top = "top"

    class Library:
        pass

    monkeypatch.setattr(adapter, "flatten_gds", lambda library, top=None, include_text=False: Layout(), raising=False)
    monkeypatch.setattr(adapter, "convert_to_dbu", lambda layout, target: layout, raising=False)
    monkeypatch.setattr(adapter, "read", lambda source: Library(), raising=False)
    value = adapter.gds_polygons(load("gf180mcu"), Library(),
                                 parse_deck("rule M1 width m1 230\n"))
    assert value.polygons["m1"] == ([0, 0, 230, 300],)
    assert value.ignored_identities == ((999, 99, 1),)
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
    # The raw-only public map must still reject derived Magic paint identities;
    # gds_polygons separately resolves them through the installed CIF sources.
    module = importlib.import_module(f"pijl_silicon.drc.{module_name}")
    with pytest.raises(ValueError, match="deck layers lack source-backed GDS mappings"):
        pdk.deck_layers(module.deck())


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


def test_gds_adapter_supplies_raw_sources_for_derived_selectors(monkeypatch):
    import numpy as np
    from pijl_silicon.drc import parse_deck
    from pijl_silicon.drc.derived import source_spec
    from pijl_silicon.pdk import gds_adapter as adapter

    class Shape:
        def __init__(self, layer, datatype, points):
            self.layer, self.datatype = layer, datatype
            self.points = np.asarray(points)
            self.kind, self.path = "boundary", ("top",)

    rectangle = [(0, 0), (230, 0), (230, 300), (0, 300), (0, 0)]
    class Layout:
        shapes = (Shape(21, 0, rectangle), Shape(22, 0, rectangle),
                  Shape(32, 0, rectangle), Shape(55, 0, rectangle),
                  Shape(999, 99, rectangle))
        top = "top"

    class Library:
        pass

    pdk = load("gf180mcu")

    class Resolver:
        label_sources = set()
        raw_identities = {"NWELL": (21, 0), "l01": (21, 0), "DIFF": (22, 0),
                          "NPLUS": (32, 0), "DUALGATE": (55, 0)}
        contacts = {}
        aliases = {}

        def __init__(self):
            # Match the real resolver's read-only source contract. This
            # synthetic raw layout has no classified cuts, so the installed
            # wiring declarations cannot fabricate any contact image.
            self.spec = source_spec(pdk.name, pdk.pdk_root.parent)
            self.raw = None

        def selector(self, name):
            raise KeyError(name)

        def with_geometry(self, raw, labels=None):
            self.raw = raw
            self.labels = labels
            return self

        def resolve_deck(self, deck, *, allow_unused=False):
            assert allow_unused is True
            # The derived selector needs NWELL even though DIFF is unused by
            # this deck. Both raw streams must nevertheless be available.
            assert set(self.raw) == {"NWELL", "l01", "DIFF", "NPLUS", "DUALGATE"}
            assert self.raw["NWELL"].tolist() == [[0, 0, 230, 300]]
            assert self.raw["l01"].tolist() == self.raw["NWELL"].tolist()
            assert self.raw["DIFF"].tolist() == self.raw["NWELL"].tolist()
            assert self.raw["NPLUS"].tolist() == self.raw["NWELL"].tolist()
            assert self.raw["DUALGATE"].tolist() == self.raw["NWELL"].tolist()
            return {"allnwell": self.raw["NWELL"]}

    resolver = Resolver()
    monkeypatch.setattr(adapter, "_raw_source_identities",
                        lambda pdk: (resolver, {(21, 0): ["NWELL", "l01"],
                                                (22, 0): ["DIFF"],
                                                (32, 0): ["NPLUS"],
                                                (55, 0): ["DUALGATE"]}))
    monkeypatch.setattr(adapter, "flatten_gds", lambda library, top=None, include_text=False: Layout(), raising=False)
    monkeypatch.setattr(adapter, "convert_to_dbu", lambda layout, target: layout, raising=False)
    monkeypatch.setattr(adapter, "read", lambda source: Library(), raising=False)
    value = adapter.gds_polygons(pdk, Library(),
                                 parse_deck("rule N width allnwell 860\n"))
    assert value.polygons["allnwell"] == ([0, 0, 230, 300],)
    assert value.ignored_identities == ((999, 99, 1),)


def test_gds_adapter_still_rejects_unresolved_derived_selector(monkeypatch):
    import numpy as np
    from pijl_silicon.drc import parse_deck
    from pijl_silicon.drc.engine import UnresolvedSelectorError
    from pijl_silicon.pdk import gds_adapter as adapter

    class Layout:
        shapes = ()
        top = "top"

    class Library:
        pass

    monkeypatch.setattr(adapter, "flatten_gds", lambda library, top=None, include_text=False: Layout(), raising=False)
    monkeypatch.setattr(adapter, "convert_to_dbu", lambda layout, target: layout, raising=False)
    monkeypatch.setattr(adapter, "read", lambda source: Library(), raising=False)
    with pytest.raises(UnresolvedSelectorError, match="not_a_real_magic_layer"):
        adapter.gds_polygons(load("gf180mcu"), Library(),
                             parse_deck("rule X width not_a_real_magic_layer 1\n"))


@pytest.mark.slow
def test_sky130_raw_metal1_flush_paths_reach_source_resolver():
    """The installed inv_1 supply rails must not be discarded or rejected."""
    from pijl_silicon.drc import parse_deck
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    pdk = load("sky130")
    geometry = gds_polygons(
        pdk, pdk.cell_gds_path, parse_deck("rule M1 width m1 140\n"),
        top="sky130_fd_sc_hd__inv_1",
    )
    assert sorted(geometry.polygons["m1"]) == [
        [0, -240, 1380, 240], [0, 2480, 1380, 2960],
    ]
    assert geometry.layer_counts["m1"] == 2


@pytest.mark.parametrize("points,width,message", [
    ([(0, 0), (100, 0)], 0, "positive finite width"),
    ([(0, 0), (100, 0)], 481, "odd width"),
    ([(0, 0), (100, 100)], 480, "non-Manhattan"),
    ([(0, 0), (0, 0)], 480, "zero-length"),
])
def test_gds_adapter_rejects_unsupported_path_geometry(points, width, message):
    import numpy as np
    from pijl_silicon.pdk.gds_adapter import _flush_path_polygons

    class Shape:
        layer, datatype, path = 68, 20, ("top",)

    shape = Shape()
    shape.points = np.asarray(points)
    shape.width = width
    with pytest.raises(ValueError, match=message):
        _flush_path_polygons(shape)


def test_sky130_uppercase_coreli_uses_installed_coreid_definition():
    from pijl_silicon.drc import parse_deck
    from pijl_silicon.pdk.gds_adapter import _bind_sky130_coreli
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    resolver = DerivedLayerResolver(
        source_spec("sky130", "/opt/pdks"),
        {"LI": [(0, 0, 100, 100)], "COREID": [(20, 20, 80, 80)],
         "LIRES": [], "LISHORT": [], "LITXT": [], "LIPIN": []},
    )
    _bind_sky130_coreli(resolver)
    deck = parse_deck("rule CORE width CORELI 140\n")
    resolved = resolver.with_geometry(resolver._pending_raw).resolve_deck(
        deck, allow_unused=True,
    )
    assert resolved["CORELI"].tolist() == [[20, 20, 80, 80]]
    # Ordinary locali excludes COREID; this is not an LI alias or empty plane.
    assert sorted(resolver.selector("locali").tolist()) == [
        [0, 0, 100, 20], [0, 20, 20, 80], [0, 80, 100, 100], [80, 20, 100, 80],
    ]


def test_gds_adapter_transports_exact_text_for_ihp_tagged_selector(monkeypatch):
    """A real GDS TEXT anchor selects its connected DIFF component only."""
    import numpy as np
    from pijl_silicon.drc import parse_deck
    from pijl_silicon.pdk import gds_adapter as adapter

    class Shape:
        def __init__(self, kind, layer, datatype, points, text=None):
            self.kind, self.layer, self.datatype = kind, layer, datatype
            self.points = np.asarray(points, dtype=np.int64)
            self.path, self.text, self.width = ("top",), text, None

    left = [(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)]
    right = [(200, 0), (300, 0), (300, 100), (200, 100), (200, 0)]
    shapes = [
        Shape("boundary", 1, 0, left), Shape("boundary", 1, 0, right),
        Shape("boundary", 14, 0, left), Shape("boundary", 14, 0, right),
        Shape("boundary", 40, 0, left), Shape("boundary", 40, 0, right),
        Shape("text", 1, 0, [(25, 25)], "sub!"),
        Shape("text", 1, 0, [(225, 25)], "other"),
        Shape("text", 999, 99, [(25, 25)], "unmapped"),
    ]

    class Layout:
        top = "top"

    Layout.shapes = tuple(shapes)

    class Library:
        pass

    monkeypatch.setattr(adapter, "flatten_gds",
                        lambda library, top=None, include_text=False: Layout(), raising=False)
    monkeypatch.setattr(adapter, "convert_to_dbu", lambda layout, target: layout, raising=False)
    monkeypatch.setattr(adapter, "read", lambda source: Library(), raising=False)
    value = adapter.gds_polygons(
        load("ihp-sg13g2"), Library(), parse_deck("rule P width ptaparea 1\n")
    )
    assert value.polygons["ptaparea"] == ([0, 0, 100, 100],)
    assert value.labels == {"DIFF": {
        "other": ((225, 25, 225, 25),), "sub!": ((25, 25, 25, 25),),
    }}
    assert value.as_dict()["label_counts"] == {"DIFF": 2}
    assert value.ignored_identities == ((999, 99, 1),)


@pytest.mark.slow
def test_real_ihp_inverter_transports_only_its_actual_gds_text():
    from pijl_silicon.drc import parse_deck
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    pdk = load("ihp-sg13g2")
    geometry = gds_polygons(
        pdk, pdk.cell_gds_path, parse_deck("rule M width m1 1\n"),
        top="sg13g2_inv_1",
    )
    assert sorted(geometry.labels["MET1TXT"]) == ["A", "VDD", "VSS", "Y"]
    assert sum(map(len, geometry.labels["MET1TXT"].values())) == 4
    assert "sub!" not in geometry.labels["MET1TXT"]
    assert geometry.as_dict()["label_counts"] == {"MET1TXT": 4}
