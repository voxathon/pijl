import numpy as np
"""GDS stream tests, including all three installed PDK cell libraries."""
import os
from pathlib import Path
import struct
import time

import pytest

from pijl_silicon.io import gds

PDK_ROOT = Path(os.environ.get("PDK_ROOT", "/opt/pdks"))
PDK_GDS = [
    PDK_ROOT / "gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0/gds/gf180mcu_fd_sc_mcu7t5v0.gds",
    PDK_ROOT / "sky130A/libs.ref/sky130_fd_sc_hd/gds/sky130_fd_sc_hd.gds",
    PDK_ROOT / "ihp-sg13g2/libs.ref/sg13g2_stdcell/gds/sg13g2_stdcell.gds",
]


def record(kind, data_type=0, payload=b""):
    return struct.pack(">HBB", len(payload) + 4, kind, data_type) + payload


def ascii_record(kind, value):
    raw = value.encode("ascii")
    if len(raw) % 2:
        raw += b"\0"
    return record(kind, 6, raw)


def test_real8_boundaries_and_signs_round_trip():
    values = [0.0, 1.0, -1.0, 0.001, 1e-9, -1234.5, 2.0 ** -60]
    for value in values:
        assert gds.decode_real8(gds.encode_real8(value)) == value
    # A known GDS representation: 1.0 = 16^-1 * 16^1.
    assert gds.encode_real8(1.0) == bytes.fromhex("4110000000000000")
    with pytest.raises(gds.GDSError):
        gds.encode_real8(float("nan"))


def test_minimal_stream_is_stable_and_preserves_properties():
    stream = b"".join([
        record(gds.HEADER, 2, struct.pack(">h", 600)),
        ascii_record(gds.LIBNAME, "test.db"),
        record(gds.UNITS, 5, gds.encode_real8(0.001) + gds.encode_real8(1e-9)),
        record(gds.BGNSTR), ascii_record(gds.STRNAME, "TOP"),
        record(gds.BOUNDARY), record(gds.LAYER, 2, struct.pack(">h", 34)),
        record(gds.DATATYPE, 2, struct.pack(">h", 0)),
        record(gds.XY, 3, struct.pack(">8i", 0, 0, 100, 0, 100, 100, 0, 0)),
        record(gds.PROPATTR, 2, struct.pack(">h", 7)),
        ascii_record(gds.PROPVALUE, "keep"), record(gds.ENDEL),
        record(gds.ENDSTR), record(gds.ENDLIB),
    ])
    library = gds.loads(stream)
    assert library.name == "test.db"
    assert library.structure("TOP").elements[0].properties == {7: ["keep"]}
    assert gds.dumps(library) == stream
    assert gds.dumps(gds.loads(gds.dumps(library))) == stream
    assert gds.semantic_snapshot(library) == gds.semantic_snapshot(gds.loads(stream))


def test_iter_records_zero_suffix_check_is_linear_for_sparse_records():
    """Each record must not rescan the rest of the stream for zero padding."""
    # This is intentionally sparse and multi-megabyte, like a real cell
    # library: the old per-record ``any(data[offset:])`` took tens of seconds
    # here even though there is no trailing padding.  A generous wall-clock
    # bound catches the quadratic behaviour without requiring fast hardware.
    stream = b"".join(record(gds.ENDLIB) for _ in range(32_768))
    start = time.perf_counter()
    records = list(gds.iter_records(stream))
    elapsed = time.perf_counter() - start
    assert len(records) == 32_768
    assert all(rec.record_type == gds.ENDLIB for rec in records)
    assert elapsed < 2.0, f"GDS record scan took {elapsed:.3f}s for 32 Ki records"


def test_zero_padded_trailer_is_data_not_a_record():
    stream = b"".join([
        record(gds.HEADER, 2, struct.pack(">h", 600)),
        record(gds.UNITS, 5, gds.encode_real8(0.001) + gds.encode_real8(1e-9)),
        record(gds.ENDLIB),
    ]) + b"\0" * 19
    library = gds.loads(stream)
    assert library.padding == b"\0" * 19
    assert gds.dumps(library) == stream


def test_invalid_stream_is_rejected():
    with pytest.raises(gds.GDSError, match="record length"):
        gds.loads(b"\0\x03\x00\x00")


@pytest.mark.parametrize("path", PDK_GDS, ids=lambda p: p.name)
def test_installed_cell_libraries_lossless_and_second_pass_stable(path, tmp_path):
    if not path.is_file():
        pytest.skip(f"PDK cell library not installed: {path}")
    original = path.read_bytes()
    first = gds.read(path)
    once = gds.dumps(first)
    # The record-preserving writer can and should reproduce these real inputs.
    assert once == original
    second = gds.loads(once)
    assert gds.semantic_snapshot(first) == gds.semantic_snapshot(second)
    assert gds.dumps(second) == once
    output = tmp_path / "roundtrip.gds"
    gds.write(second, output)
    assert output.read_bytes() == once
    # Explicitly exercise Path/Windows-safe fspath handling, not byte paths.
    reread = gds.read(output)
    assert reread.name == first.name


def rec(kind, data_type=0, payload=b""):
    return gds.GDSRecord(kind, data_type, payload)


def xy(points):
    return rec(gds.XY, 3, b"".join(int(v).to_bytes(4, "big", signed=True)
                                  for point in points for v in point))


def boundary(points, layer=1, datatype=2):
    return gds.GDSElement([rec(gds.BOUNDARY), rec(gds.LAYER, 2, layer.to_bytes(2, "big")),
                           rec(gds.DATATYPE, 2, datatype.to_bytes(2, "big")),
                           xy(points), rec(gds.ENDEL)])


def reference(name, points, kind=gds.SREF, **records):
    data = [rec(kind), rec(gds.SNAME, 6, name.encode("ascii"))]
    for key, value in records.items():
        if key == "strans":
            data.append(rec(gds.STRANS, 1, int(value).to_bytes(2, "big")))
        elif key == "angle":
            data.append(rec(gds.ANGLE, 5, gds.encode_real8(value)))
        elif key == "mag":
            data.append(rec(gds.MAG, 5, gds.encode_real8(value)))
        elif key == "colrow":
            data.append(rec(gds.COLROW, 2, b"".join(int(v).to_bytes(2, "big") for v in value)))
    data.extend([xy(points), rec(gds.ENDEL)])
    return gds.GDSElement(data)


def units_record(user=0.001, meters=1e-9):
    return rec(gds.UNITS, 5, gds.encode_real8(user) + gds.encode_real8(meters))


def test_rotated_sref_write_read_and_second_pass_preserve_transform_order(tmp_path):
    """STRANS reflection precedes MAG/ANGLE and survives both write passes."""
    child = gds.GDSStructure(
        "child",
        prefix=[rec(gds.BGNSTR), rec(gds.STRNAME, 6, b"child\0")],
        elements=[boundary([(0, 0), (4, 0), (4, 2), (0, 2), (0, 0)])],
        suffix=[rec(gds.ENDSTR)],
    )
    top = gds.GDSStructure(
        "top",
        prefix=[rec(gds.BGNSTR), rec(gds.STRNAME, 6, b"top\0")],
        # Keep the GDSII optional-record order explicit.  In particular, the
        # reflection bit belongs to STRANS before MAG and ANGLE, not to XY.
        elements=[reference("child", [(10, 20)], strans=0x8000, mag=1.5, angle=90.0)],
        suffix=[rec(gds.ENDSTR)],
    )
    library = gds.GDSLibrary(
        prefix=[rec(gds.HEADER, 2, struct.pack(">h", 600)),
                rec(gds.LIBNAME, 6, b"angle.db"), units_record()],
        structures=[child, top],
        suffix=[rec(gds.ENDLIB)],
    )
    output = tmp_path / "rotated_sref.gds"
    gds.write(library, output)

    first = gds.read(output)
    first_bytes = output.read_bytes()
    sref = first.structure("top").elements[0]
    assert [item.record_type for item in sref.records] == [
        gds.SREF, gds.SNAME, gds.STRANS, gds.MAG, gds.ANGLE, gds.XY, gds.ENDEL,
    ]
    assert sref.first(gds.STRANS).values() == (0x8000,)
    assert sref.first(gds.MAG).values() == (1.5,)
    assert sref.first(gds.ANGLE).values() == (90.0,)

    # GDS applies X reflection before rotation and magnification.  These
    # asymmetric coordinates fail if reflection and rotation are commuted.
    placed = gds.flatten_gds(first, "top").shapes[0]
    np.testing.assert_array_equal(
        placed.points,
        [(10, 20), (10, 26), (13, 26), (13, 20), (10, 20)],
    )

    once = gds.dumps(first)
    second = gds.loads(once)
    assert gds.semantic_snapshot(second) == gds.semantic_snapshot(first)
    assert gds.dumps(second) == once == first_bytes


def test_flatten_nested_sref_aref_and_exact_unit_conversion():
    child = gds.GDSStructure("child", elements=[
        boundary([(0, 0), (10, 0), (10, 5), (0, 5), (0, 0)]),
        gds.GDSElement([rec(gds.PATH), rec(gds.LAYER, 2, b"\0\4"),
                        rec(gds.DATATYPE, 2, b"\0\1"), rec(gds.WIDTH, 3, (6).to_bytes(4, "big")),
                        xy([(0, 0), (2, 2)]), rec(gds.ENDEL)]),
    ])
    middle = gds.GDSStructure("middle", elements=[
        reference("child", [(20, 30)], strans=0x8000, angle=90),
        reference("child", [(0, 0), (20, 0), (0, 30)], kind=gds.AREF, colrow=(2, 3)),
    ])
    top = gds.GDSStructure("top", elements=[reference("middle", [(100, 200)])])
    library = gds.GDSLibrary(prefix=[units_record()], structures=[child, middle, top])
    flat = gds.flatten_gds(library)
    assert flat.top == "top"
    assert flat.dbu_per_um == 1000
    assert len(flat.shapes) == 14
    reflected = flat.shapes[0]
    np.testing.assert_array_equal(reflected.points,
        [(120, 230), (120, 240), (125, 240), (125, 230), (120, 230)])
    assert reflected.path == ("top", "middle", "child")
    assert reflected.identity == (1, 2)
    assert not reflected.points.flags.writeable
    with pytest.raises(TypeError):
        reflected.properties[1] = ("no",)
    arrays = [s for s in flat.shapes if s.kind == "boundary"][1:]
    assert len(arrays) == 6
    assert arrays[-1].path == ("top", "middle", "child[2,1]")
    np.testing.assert_array_equal(arrays[-1].points[0], (110, 220))
    paths = [s for s in flat.shapes if s.kind == "path"]
    assert len(paths) == 7 and all(s.width == 6 for s in paths)

    nm = gds.convert_to_dbu(flat, 1000)
    assert nm.dbu_per_um == 1000
    assert nm.shapes[0].points.tolist() == reflected.points.tolist()
    # Use integral odd-free input for exact scaling assertions; arbitrary odd
    # source DBU must be rejected rather than silently rounded below.
    with pytest.raises(gds.GDSError, match="fractional"):
        gds.convert_to_dbu(flat, 2000)


def test_flatten_rejects_fractional_mag_cycles_missing_and_ambiguous_top():
    child = gds.GDSStructure("child", elements=[boundary([(0, 0), (1, 0), (1, 1), (0, 0)])])
    top = gds.GDSStructure("top", elements=[reference("child", [(0, 0)], mag=0.5)])
    with pytest.raises(gds.GDSError, match="fractional"):
        gds.flatten_gds(gds.GDSLibrary(prefix=[units_record()], structures=[child, top]))
    top.elements = [reference("child", [(0, 0)])]
    child.elements.append(reference("top", [(0, 0)]))
    with pytest.raises(gds.GDSError, match="recursive"):
        gds.flatten_gds(gds.GDSLibrary(prefix=[units_record()], structures=[child, top]), "top")
    child.elements = []
    top.elements = [reference("missing", [(0, 0)])]
    with pytest.raises(gds.GDSError, match="missing"):
        gds.flatten_gds(gds.GDSLibrary(prefix=[units_record()], structures=[child, top]), "top")
    with pytest.raises(gds.GDSError, match="one unreferenced"):
        gds.flatten_gds(gds.GDSLibrary(prefix=[units_record()], structures=[child, top]))


def test_flatten_preserves_annotations_properties_and_real_library_identities():
    prop = gds.GDSElement([rec(gds.BOUNDARY), rec(gds.LAYER, 2, b"\0\7"),
                           rec(gds.DATATYPE, 2, b"\0\3"), xy([(0,0), (1,0), (1,1), (0,0)]),
                           rec(gds.PROPATTR, 2, b"\0\2"),
                           rec(gds.PROPVALUE, 6, b"one"), rec(gds.PROPATTR, 2, b"\0\2"),
                           rec(gds.PROPVALUE, 6, b"two"), rec(gds.ENDEL)])
    text = gds.GDSElement([rec(gds.TEXT), rec(gds.LAYER, 2, b"\0\7"),
                           rec(gds.TEXTTYPE, 2, b"\0\4"), xy([(3,4)]),
                           rec(gds.STRING, 6, b"label"), rec(gds.ENDEL)])
    top = gds.GDSStructure("top", elements=[prop, text])
    library = gds.GDSLibrary(prefix=[units_record()], structures=[top])
    assert len(gds.flatten_gds(library).shapes) == 1
    annotated = gds.flatten_gds(library, include_text=True)
    assert annotated.shapes[0].properties == {2: ("one", "two")}
    assert annotated.shapes[1].text == "label"
    assert annotated.shapes[1].identity == (7, 4)

    # Real PDK identity coverage: every geometry record is inventoried; no
    # datatype-only or label layer is discarded by semantic traversal.
    for path in PDK_GDS:
        if not path.is_file():
            continue
        lib = gds.read(path)
        counts = {}
        for structure in lib.structures:
            if structure.references:
                continue
            expected = sum(e.kind in (gds.BOUNDARY, gds.PATH, gds.BOX)
                           for e in structure.elements)
            flat = gds.flatten_gds(lib, structure.name)
            assert len(flat.shapes) == expected
            assert all(shape.kind in ("boundary", "path", "box") for shape in flat.shapes)
            for shape in flat.shapes:
                counts[shape.identity] = counts.get(shape.identity, 0) + 1
        assert counts


def test_flatten_array_endpoints_use_gds_count_division():
    child = gds.GDSStructure("child", elements=[boundary([(0, 0), (2, 0), (2, 2), (0, 0)])])
    # With 2 columns and 2 rows, corners (0,0), (8,0), (0,6) mean column
    # spacing 4 and row spacing 3, not endpoint-minus-origin over count-1.
    top = gds.GDSStructure("top", elements=[reference(
        "child", [(0, 0), (8, 0), (0, 6)], kind=gds.AREF, colrow=(2, 2))])
    flat = gds.flatten_gds(gds.GDSLibrary(prefix=[units_record()], structures=[child, top]))
    assert [shape.points[0].tolist() for shape in flat.shapes] == [[0, 0], [4, 0], [0, 3], [4, 3]]


def test_exact_conversion_fractional_units_and_odd_coordinate():
    even = gds.GDSStructure("top", elements=[boundary([(0, 0), (4, 0), (4, 2), (0, 0)])])
    library = gds.GDSLibrary(prefix=[units_record()], structures=[even])
    half_nm = gds.convert_to_dbu(gds.flatten_gds(library), 2000)
    assert half_nm.shapes[0].points.tolist() == [[0, 0], [2, 0], [2, 1], [0, 0]]
    assert half_nm.units == (0.0005, 5e-10)
    odd = gds.GDSStructure("top", elements=[boundary([(0, 0), (3, 0), (3, 1), (0, 0)])])
    odd_flat = gds.flatten_gds(gds.GDSLibrary(prefix=[units_record()], structures=[odd]))
    with pytest.raises(gds.GDSError, match="fractional"):
        gds.convert_to_dbu(odd_flat, 2000)
    with pytest.raises(gds.GDSError, match="positive"):
        gds.convert_to_dbu(odd_flat, 0)


def test_flatten_rejects_nonpositive_magnification_and_bad_arrays():
    child = gds.GDSStructure("child", elements=[boundary([(0, 0), (2, 0), (2, 2), (0, 0)])])
    top = gds.GDSStructure("top", elements=[reference("child", [(0, 0)], mag=0)])
    library = gds.GDSLibrary(prefix=[units_record()], structures=[child, top])
    with pytest.raises(gds.GDSError, match="invalid MAG"):
        gds.flatten_gds(library)
    top.elements = [reference("child", [(0, 0), (4, 0), (0, 4)], kind=gds.AREF, colrow=(0, 1))]
    with pytest.raises(gds.GDSError, match="positive"):
        gds.flatten_gds(library)
    with pytest.raises(gds.GDSError, match="missing GDS top"):
        gds.flatten_gds(library, "absent")


def test_gds_geometry_supports_legacy_six_argument_construction():
    """The DRC adapter's established geometry form defaults to no omissions."""
    from pijl_silicon.pdk.gds_adapter import GDSGeometry

    geometry = GDSGeometry("top", 1000, {"m1": ()}, {"m1": 2}, ((7, 4, 1),), 3)

    assert geometry.layer_counts == {"m1": 2}
    assert geometry.ignored_identities == ((7, 4, 1),)
    assert geometry.ignored_shapes == 3
    assert geometry.labels == {}
    assert geometry.area_tiles == {}
    assert geometry.as_dict()["area_tile_counts"] == {}
    assert geometry.as_dict()["ignored_shapes"] == 3
    assert geometry.as_dict()["ignored_identities"] == [
        {"layer": 7, "datatype": 4, "shapes": 1}
    ]

    # Current producers use keywords; their physical label metadata and
    # diagnostics must remain intact alongside the compatible legacy form.
    labels = {"m1.text": {"A": ((10, 20, 10, 20),)}}
    diagnosed = GDSGeometry(
        top="top", dbu_per_um=1000, polygons={}, layer_counts={},
        ignored_identities=(), ignored_shapes=4, labels=labels,
    )
    assert diagnosed.labels == labels
    assert diagnosed.ignored_shapes == 4
    assert diagnosed.as_dict()["label_counts"] == {"m1.text": 1}
    assert diagnosed.as_dict()["ignored_shapes"] == 4

    no_ignored = GDSGeometry("top", 1000, {}, {}, ())
    assert no_ignored.ignored_shapes == 0
    assert no_ignored.as_dict()["ignored_shapes"] == 0


def test_magic_wiring_contact_plane_images_are_source_driven():
    from pijl_silicon.pdk.gds_adapter import contact_plane_images, magic_wiring

    tech = """planes
  active,a
  locali,li1,li
end
types
  active ndiff
  locali li
end
wiring
  scalefactor 10
  contact ndc 170 ndiff 40 60 li 0 80
end
"""
    declaration = magic_wiring(tech).contacts[0]
    assert (declaration.contact, declaration.layer1, declaration.surround1,
            declaration.extend1, declaration.layer2, declaration.surround2,
            declaration.extend2) == ("ndc", "ndiff", 40, 60, "li", 0, 80)

    class Resolver:
        spec = type("Spec", (), {"scalefactor_nm": 10})()
        contacts = {"ndc": ("ndiff", "locali")}
        aliases = {}

        def selector(self, name):
            if name != "ndc":
                raise KeyError(name)
            return [(635, 415, 805, 585)]

    images = contact_plane_images(Resolver(), tech)
    assert images["ndc/li"] == ((635, 335, 805, 665),)
    assert images["ndc/li"] == images["ndc/locali"]
    assert images["ndc/a"] == ((595, 355, 845, 645),)


def test_magic_wiring_rejects_malformed_extended_declaration():
    from pijl_silicon.pdk.gds_adapter import magic_wiring

    tech = """wiring
  scalefactor 10
  contact ndc 170 ndiff 40 nope li 0 80
end
"""
    with pytest.raises(ValueError, match="non-integer"):
        magic_wiring(tech)


def test_sky130_xor2_magic_contact_image_and_raw_geometry():
    from pijl_silicon import pdk
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec
    from pijl_silicon.pdk.gds_adapter import gds_polygons
    from pijl_silicon.drc.sky130 import deck

    root = os.environ.get("PDK_ROOT")
    if not root:
        pytest.skip("PDK_ROOT is not installed")
    p = pdk.load("sky130", root=root)
    geometry = gds_polygons(p, p.cell_gds_path, deck(),
                            top="sky130_fd_sc_hd__xor2_1")
    assert geometry.contact_images["ndc/li"] == geometry.contact_images["ndc/locali"]
    assert (635, 335, 805, 665) in geometry.contact_images["ndc/li"]
    assert (635, 335, 805, 665) not in geometry.contact_images["ndc/a"]
    # The additive image is not unioned into the existing derived selector.
    assert (635, 335, 805, 665) not in geometry.polygons["ndc/li"]
    # Raw locali may merge into larger shapes, but never gains this image.
    assert (635, 335, 805, 665) not in geometry.polygons["*locali,rli"]
    resolver = DerivedLayerResolver(source_spec("sky130", root), {})
    assert "ndc" in resolver.contacts


@pytest.mark.parametrize("family", ["gf180mcu", "sky130", "ihp-sg13g2"])
def test_installed_magic_wiring_and_plane_declarations_parse(family):
    from pijl_silicon import pdk
    from pijl_silicon.pdk.gds_adapter import (
        magic_plane_aliases, magic_type_planes, magic_wiring,
    )

    root = os.environ.get("PDK_ROOT")
    if not root:
        pytest.skip("PDK_ROOT is not installed")
    p = pdk.load(family, root=root)
    text = p.oracle["magic_tech"].read_text(encoding="utf-8")
    wiring = magic_wiring(text)
    assert wiring.scalefactor > 0
    assert wiring.contacts
    planes = magic_plane_aliases(text)
    types = magic_type_planes(text)
    assert planes and types
    for declaration in wiring.contacts:
        assert declaration.layer1 in types
        assert declaration.layer2 in types


def test_gds_resolver_binder_runs_before_raw_identity_mapping(monkeypatch):
    from pijl_silicon.drc import parse_deck
    from pijl_silicon.pdk import gds_adapter as adapter
    from pijl_silicon.pdk import load

    events = []

    class Resolver:
        def __init__(self):
            self.raw_identities = {"m1": (34, 0)}
            self.label_sources = set()
            self.spec = type("Spec", (), {"family": "gf180mcuD", "tech": Path(__file__)})()

        def with_geometry(self, geometry, *, labels):
            events.append(("bind", dict(geometry), labels))
            return self

        def resolve_deck(self, deck, *, allow_unused):
            events.append(("resolve", allow_unused))
            return {"m1": np.asarray([[0, 0, 230, 300]], dtype=np.int64)}

    resolver = Resolver()

    def source_identities(pdk, binder=None):
        events.append(("sources", binder))
        if binder is not None:
            binder(resolver)
        # The production helper derives this inventory after binding.  This
        # assertion proves the callback had the same early opportunity.
        assert resolver.raw_identities["family_source"] == (999, 99)
        return resolver, {(34, 0): ["m1"], (999, 99): ["family_source"]}

    def binder(bound):
        assert bound is resolver
        events.append(("binder", tuple(bound.raw_identities)))
        bound.raw_identities["family_source"] = (999, 99)
        return "ignored"

    class Shape:
        def __init__(self, layer, datatype, points):
            self.layer, self.datatype = layer, datatype
            self.points = np.asarray(points, dtype=np.int64)
            self.kind, self.path = "boundary", ("top",)

    class Layout:
        top = "top"
        shapes = (
            Shape(34, 0, [(0, 0), (230, 0), (230, 300), (0, 300), (0, 0)]),
            Shape(999, 99, [(10, 0), (20, 0), (20, 10), (10, 10), (10, 0)]),
        )

    monkeypatch.setattr(adapter, "_raw_source_identities", source_identities)
    monkeypatch.setattr(adapter, "flatten_gds", lambda *args, **kwargs: Layout(), raising=False)
    monkeypatch.setattr(adapter, "convert_to_dbu", lambda layout, target: layout, raising=False)
    monkeypatch.setattr(adapter, "read", lambda source: object(), raising=False)
    monkeypatch.setattr(adapter, "contact_plane_images", lambda *args: {})

    geometry = adapter.gds_polygons(
        load("gf180mcu"), object(), parse_deck("rule M1 width m1 230\n"),
        resolver_binder=binder,
    )

    assert events[0] == ("sources", binder)
    assert events[1] == ("binder", ("m1",))
    assert events[2][0] == "bind"
    assert events[2][1]["m1"].tolist() == [[0, 0, 230, 300]]
    assert events[2][1]["family_source"].tolist() == [[10, 0, 20, 10]]
    assert events[3] == ("resolve", True)
    assert geometry.polygons == {"m1": ([0, 0, 230, 300],)}
    assert geometry.ignored_identities == ()
    assert geometry.ignored_shapes == 0


def test_gds_adapter_preserves_auxiliary_area_tiles_without_changing_polygons(monkeypatch):
    """Contact-created source tiles survive; canonical selector paint does not split."""
    from pijl_silicon.drc import parse_deck
    from pijl_silicon.pdk import gds_adapter as adapter
    from pijl_silicon.pdk import load

    canonical = np.asarray([[85, 2095, 375, 2325]], dtype=np.int64)
    source_tiles = np.asarray([
        [85, 2095, 375, 2125],
        [85, 2125, 145, 2295],
        [85, 2295, 375, 2325],
    ], dtype=np.int64)

    class Resolved(dict):
        def __init__(self, with_tiles):
            super().__init__(m1=canonical)
            if with_tiles:
                self.area_tiles = {"m1": source_tiles}

    class Resolver:
        raw_identities = {"m1": (68, 20), "CORELI": (68, 21)}
        label_sources = set()
        definitions = {}
        spec = type("Spec", (), {"family": "sky130", "tech": Path(__file__)})()

        def with_geometry(self, geometry, *, labels):
            return self

        def resolve_deck(self, deck, *, allow_unused):
            assert allow_unused is True
            return resolved

    resolved = None

    def source_identities(pdk, binder=None):
        return Resolver(), {(68, 20): ["m1"]}

    class Layout:
        top = "top"
        shapes = ()

    monkeypatch.setattr(adapter, "_raw_source_identities", source_identities)
    monkeypatch.setattr(adapter, "flatten_gds", lambda *args, **kwargs: Layout(), raising=False)
    monkeypatch.setattr(adapter, "convert_to_dbu", lambda layout, target: layout, raising=False)
    monkeypatch.setattr(adapter, "read", lambda source: object(), raising=False)
    monkeypatch.setattr(adapter, "contact_plane_images", lambda *args: {})
    deck = parse_deck("rule M1 area m1 83000\n")

    resolved = Resolved(with_tiles=True)
    geometry = adapter.gds_polygons(load("sky130"), object(), deck)
    assert geometry.polygons == {"m1": ([85, 2095, 375, 2325],)}
    assert geometry.area_tiles == {
        "m1": (
            [85, 2095, 375, 2125],
            [85, 2125, 145, 2295],
            [85, 2295, 375, 2325],
        )
    }
    assert geometry.as_dict()["area_tile_counts"] == {"m1": 3}
    # No shared mutable arrays cross the public boundary.
    assert geometry.area_tiles["m1"] is not geometry.polygons["m1"]

    resolved = Resolved(with_tiles=False)
    plain = adapter.gds_polygons(load("sky130"), object(), deck)
    assert plain.polygons == geometry.polygons
    assert plain.area_tiles == {}
    assert plain.as_dict()["area_tile_counts"] == {}


def test_gds_adapter_drops_only_empty_spacing_paint_transport(monkeypatch):
    """Family hook aliases may create empty paint members, not new diagnostics."""
    import json
    from pijl_silicon.drc import parse_deck
    from pijl_silicon.pdk import gds_adapter as adapter
    from pijl_silicon.pdk import load

    canonical = np.asarray([[85, 2095, 375, 2325]], dtype=np.int64)
    tile = np.asarray([[85, 2125, 145, 2295]], dtype=np.int64)
    area_key = "m1"
    spacing_key = "__spacing_paint_tiles__:" + json.dumps(
        ["m1", "virtual"], separators=(",", ":"))
    empty_spacing_key = "__spacing_paint_tiles__:" + json.dumps(
        ["m1", "empty"], separators=(",", ":"))

    class Resolved(dict):
        def __init__(self):
            super().__init__(m1=canonical)
            self.area_tiles = {
                area_key: tile,
                spacing_key: np.asarray([[0, 0, 10, 10]], dtype=np.int64),
                empty_spacing_key: np.asarray([], dtype=np.int64).reshape(0, 4),
            }

    class Resolver:
        raw_identities = {"m1": (68, 20)}
        label_sources = set()
        definitions = {}
        spec = type("Spec", (), {"family": "gf180mcu", "tech": Path(__file__)})()

        def with_geometry(self, geometry, *, labels):
            return self

        def resolve_deck(self, deck, *, allow_unused):
            assert allow_unused is True
            return Resolved()

    class Layout:
        top = "top"
        shapes = ()

    monkeypatch.setattr(
        adapter, "_raw_source_identities", lambda pdk, binder=None: (Resolver(), {(68, 20): ["m1"]}),
    )
    monkeypatch.setattr(adapter, "flatten_gds", lambda *args, **kwargs: Layout(), raising=False)
    monkeypatch.setattr(adapter, "convert_to_dbu", lambda layout, target: layout, raising=False)
    monkeypatch.setattr(adapter, "read", lambda source: object(), raising=False)
    monkeypatch.setattr(adapter, "contact_plane_images", lambda *args: {})
    geometry = adapter.gds_polygons(
        load("gf180mcu"), object(), parse_deck("rule M1 area m1 83000\n"),
    )

    assert geometry.polygons == {"m1": ([85, 2095, 375, 2325],)}
    assert geometry.area_tiles == {
        area_key: ([85, 2125, 145, 2295],),
        spacing_key: ([0, 0, 10, 10],),
    }
    assert empty_spacing_key not in geometry.as_dict()["area_tile_counts"]


def test_gds_deck_resolver_binder_fallback_and_explicit_override(monkeypatch):
    from pijl_silicon.pdk import gds_adapter as adapter

    class Deck:
        pass

    class StopAfterBinding(Exception):
        pass

    deck_binder = lambda resolver: None
    explicit_binder = lambda resolver: None
    received = []

    def source_identities(pdk, binder=None):
        received.append(binder)
        raise StopAfterBinding

    monkeypatch.setattr(adapter, "_raw_source_identities", source_identities)
    deck = Deck()
    deck.resolver_binder = deck_binder

    with pytest.raises(StopAfterBinding):
        adapter.gds_polygons(object(), object(), deck)
    with pytest.raises(StopAfterBinding):
        adapter.gds_polygons(
            object(), object(), deck, resolver_binder=explicit_binder,
        )
    with pytest.raises(StopAfterBinding):
        adapter.gds_polygons(object(), object(), Deck())

    assert received == [deck_binder, explicit_binder, None]


def test_gds_without_resolver_binder_preserves_real_pdk_results():
    from pijl_silicon import pdk
    from pijl_silicon.drc.gf180mcu import deck as gf_deck
    from pijl_silicon.drc.ihp_sg13g2 import deck as ihp_deck
    from pijl_silicon.drc.sky130 import deck as sky_deck
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    root = os.environ.get("PDK_ROOT")
    if not root:
        pytest.skip("PDK_ROOT is not installed")
    cells = {
        "gf180mcu": "gf180mcu_fd_sc_mcu7t5v0__nand2_1",
        "sky130": "sky130_fd_sc_hd__nand2_1",
        "ihp-sg13g2": "sg13g2_nand2_1",
    }
    decks = {"gf180mcu": gf_deck, "sky130": sky_deck, "ihp-sg13g2": ihp_deck}
    bound_families = []

    def no_op_binder(resolver):
        # A source-family hook may inspect declarations without changing them.
        assert resolver.raw_identities
        bound_families.append(resolver.spec.family)

    for family, top in cells.items():
        p = pdk.load(family, root=root)
        geometry = gds_polygons(p, p.cell_gds_path, decks[family](), top=top)
        hooked = gds_polygons(
            p, p.cell_gds_path, decks[family](), top=top,
            resolver_binder=no_op_binder,
        )
        assert geometry.polygons
        assert geometry.layer_counts == {name: len(boxes) for name, boxes in geometry.polygons.items()}
        assert geometry.as_dict()["ignored_shapes"] == geometry.ignored_shapes
        # The additive callback does not perturb any established public result.
        assert hooked.polygons == geometry.polygons
        assert hooked.labels == geometry.labels
        assert hooked.contact_images == geometry.contact_images
        assert hooked.as_dict() == geometry.as_dict()
        assert (hooked.top, hooked.dbu_per_um) == (geometry.top, geometry.dbu_per_um)
    assert bound_families == ["gf180mcuD", "sky130", "ihp-sg13g2"]


@pytest.mark.slow
def test_sky130_seed23_terminal_identity_preserves_distinct_magic_representatives(tmp_path):
    """A source PhysicalPin and Magic's DIEAREA representative are both real.

    This is an IO-boundary regression for the historical centre mismatch: the
    installed child GDS is read unchanged, the routed top label remains at the
    DIEAREA edge, and neither point is snapped to the other.
    """
    import hashlib
    import importlib
    import json
    import subprocess

    from pijl_silicon import pdk
    from pijl_silicon.drc.sky130 import deck
    from pijl_silicon.extract.magic_nodes import (
        magic_node_points, map_magic_nodes_to_routed_rc, mapping_failures)
    from pijl_silicon.extract.rc import extract_routed_rc
    from pijl_silicon.pdk.gds_adapter import gds_polygons
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as def_text
    from pijl_silicon.route import route_file
    from pijl_silicon.route.geometry import source_access_geometry
    from pijl_silicon.route import _layer_models, _macro_geometry

    process = pdk.load("sky130")
    design = json.loads(Path("designs/inverter/v2/sky130.json").read_text())
    defio = importlib.import_module("pijl_silicon.io.def")
    document = defio.parse(def_text(place(process, design, seed=23, iterations=0)))
    layers = _layer_models(process)
    witnesses = source_access_geometry(
        process, document, _macro_geometry(process), layers)
    assert witnesses == {
        ("inverter/3", "VGND", "met1"): ((1380, 5440), (920, 4960, 3680, 5920)),
        ("inverter/3", "VPWR", "met1"): ((1380, 10880), (920, 10400, 3680, 11360)),
    }

    source = tmp_path / "inverter.gds"
    routed = route_file(document, process, seed=23, gds_output=source)
    assert routed.metrics["unrouted_nets"] == 0
    assert hashlib.sha256(source.read_bytes()).hexdigest() == (
        "75947659b7267cf3c9540e7435251b0802bb5af353d480aaed83d90cf3402b19")
    assert [(pin.net, pin.point, pin.box) for pin in routed.physical_pins
            if pin.layer == "met1"] == [
        ("VGND", (1380, 5440), (920, 4960, 3680, 5920)),
        ("VPWR", (1380, 10880), (920, 10400, 3680, 11360)),
    ]
    assert extract_routed_rc(routed, source, process)["status"] == "complete"

    # Public adapter construction retains the actual wrapper port text under
    # the installed CIF raw-source spelling MET1PIN (GDS identity 68/16).
    # Its zero-area label is at Magic's independent (0,2720) nm representative,
    # not at the child PhysicalPin's (690,2720) nm source point.
    geometry = gds_polygons(process, source, deck(), top="inverter")
    assert geometry.labels["MET1PIN"]["VGND"] == ((0, 2720, 0, 2720),)
    assert geometry.labels["MET1PIN"]["VPWR"] == ((0, 5440, 0, 5440),)

    script = (
        f"gds read {{{source.resolve()}}}\n"
        "load inverter\nselect top cell\nextract do coupling\nextract all\n"
        'puts "ORACLE_EXTRACT_END"\nquit -noprompt\n')
    run = subprocess.run(
        ["magic", "-dnull", "-noconsole", "-rcfile", str(process.oracle["magic_rc"])],
        input=script, text=True, capture_output=True, cwd=tmp_path,
        env={**os.environ, "PDK_ROOT": os.environ.get("PDK_ROOT", "/opt/pdks")},
        timeout=180)
    assert run.returncode == 0 and "ORACLE_EXTRACT_END" in run.stdout, run.stdout + run.stderr
    ext = (tmp_path / "inverter.ext").read_text()
    points = magic_node_points(ext)[1]
    assert points["VGND"] == (0, 2720, "m1")
    assert points["VPWR"] == (0, 5440, "m1")
    mapped = map_magic_nodes_to_routed_rc(routed, source, process, ext)
    assert mapped["VGND"] == ("VGND", "VGND:p1")
    assert mapped["VPWR"] == ("VPWR", "VPWR:p1")
    # The well still has no exact routed terminal: retain its honest partial
    # mapping rather than treating terminal-name aliases as geometry.
    failures = mapping_failures(ext, mapped)
    assert len(failures) == 4 and all("VPB" in failure for failure in failures)
