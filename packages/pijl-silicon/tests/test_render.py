"""Headless deterministic SVG rendering tests."""
import os
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from pijl_silicon.io import gds
from pijl_silicon import render

PDK_GDS = Path(os.environ.get("PDK_ROOT", "/opt/pdks")) / "gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0/gds/gf180mcu_fd_sc_mcu7t5v0.gds"


def rect(element_type, layer, points, datatype=0):
    return gds.GDSElement([gds.GDSRecord(element_type, 0), gds.GDSRecord(gds.LAYER, 2, int(layer).to_bytes(2, "big")), gds.GDSRecord(gds.DATATYPE, 2, int(datatype).to_bytes(2, "big")), gds.GDSRecord(gds.XY, 3, b"".join(int(v).to_bytes(4, "big", signed=True) for point in points for v in point)), gds.GDSRecord(gds.ENDEL, 0)])


def library():
    child = gds.GDSStructure("child", elements=[
        rect(gds.BOUNDARY, 1, [(0, 0), (10, 0), (10, 5), (0, 5), (0, 0)]),
        gds.GDSElement(records=[gds.GDSRecord(gds.TEXT, 0), gds.GDSRecord(gds.LAYER, 2, b"\0\2"), gds.GDSRecord(gds.TEXTTYPE, 2, b"\0\0"), gds.GDSRecord(gds.XY, 3, b"\0\0\0\2\0\0\0\3"), gds.GDSRecord(gds.STRING, 6, b"A&B<"), gds.GDSRecord(gds.ENDEL, 0)]),
    ])
    ref = gds.GDSElement(records=[gds.GDSRecord(gds.SREF, 0), gds.GDSRecord(gds.SNAME, 6, b"child"), gds.GDSRecord(gds.STRANS, 1, b"\x80\x00"),
                                  gds.GDSRecord(gds.ANGLE, 5, gds.encode_real8(90.0)), gds.GDSRecord(gds.XY, 3, b"\0\0\0\24\0\0\0\36"), gds.GDSRecord(gds.ENDEL, 0)])
    top = gds.GDSStructure("top & <cell>", elements=[
        ref, rect(gds.BOUNDARY, 3, [(0, 0), (5, 0), (5, 5), (0, 5), (0, 0)], 2)])
    return gds.GDSLibrary(structures=[child, top])


def test_transforms_escaping_layers_and_determinism():
    document = render.svg(library(), "top & <cell>", width=640, height=480)
    root = ET.fromstring(document)
    assert root.attrib["width"] == "640"
    assert "A&amp;B&lt;" in document
    assert "top &amp; &lt;cell&gt;" in document
    polygons = [e for e in root.iter() if e.tag.endswith("polygon")]
    assert {p.attrib["data-layer"] for p in polygons} == {"1", "3"}
    child_polygon = next(p for p in polygons if p.attrib["data-layer"] == "1")
    coords = [[float(n) for n in pair.split(",")] for pair in child_polygon.attrib["points"].split()]
    # Reflection then +90 degree rotation: (x,y)->(-y,x), translated to 20,30.
    np.testing.assert_allclose(coords, [(20, -30), (20, -40), (25, -40), (25, -30), (20, -30)])
    assert render.svg(library(), "top & <cell>", width=640, height=480) == document


def test_aref_centerlines_and_layer_palette():
    child = gds.GDSStructure("via", elements=[rect(gds.BOUNDARY, 5, [(0, 0), (1, 0), (1, 1), (0, 1)])])
    array = gds.GDSElement(records=[gds.GDSRecord(gds.AREF, 0), gds.GDSRecord(gds.SNAME, 6, b"via"), gds.GDSRecord(gds.COLROW, 2, b"\x00\x02\x00\x03"), gds.GDSRecord(gds.XY, 3, b"".join(int(v).to_bytes(4, "big", signed=True) for v in [0,0,20,0,0,30])), gds.GDSRecord(gds.ENDEL, 0)])
    top = gds.GDSStructure("top", elements=[array, rect(gds.PATH, 8, [(0, 0), (5, 5)])])
    doc = render.svg(gds.GDSLibrary(structures=[child, top]), "top")
    assert doc.count("<polygon ") == 6
    assert "<polyline " in doc
    assert render.default_layer_style(22, 5) == render.default_layer_style(22, 5)
    assert render.default_layer_style(22, 5) != render.default_layer_style(22, 6)


def test_write_real_cell_svg(tmp_path):
    if not PDK_GDS.is_file():
        pytest.skip("gf180mcu GDS is not installed")
    library = gds.read(PDK_GDS)
    name = library.structures[0].name
    output = tmp_path / "cell.svg"
    render.render_gds(PDK_GDS, output, name)
    document = output.read_text(encoding="utf-8")
    assert ET.fromstring(document).tag.endswith("svg")
    assert "<polygon " in document
