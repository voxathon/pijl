"""Headless deterministic SVG rendering tests."""
import os
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from pijl_silicon.io import gds
from pijl_silicon import render

PDK_ROOT = Path(os.environ.get("PDK_ROOT", "/opt/pdks"))
PDK_GDS = [
    ("gf180mcu", PDK_ROOT / "gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0/gds/gf180mcu_fd_sc_mcu7t5v0.gds"),
    ("sky130", PDK_ROOT / "sky130A/libs.ref/sky130_fd_sc_hd/gds/sky130_fd_sc_hd.gds"),
    ("ihp-sg13g2", PDK_ROOT / "ihp-sg13g2/libs.ref/sg13g2_stdcell/gds/sg13g2_stdcell.gds"),
]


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


@pytest.mark.parametrize("family,path", PDK_GDS, ids=[family for family, _ in PDK_GDS])
def test_every_installed_cell_writes_nonempty_deterministic_svg(family, path, tmp_path):
    """Render every structure, not a representative sample of a library.

    Each result is written as UTF-8, parsed as XML and checked for actual
    drawn geometry. Re-rendering every cell also guards deterministic output
    without relying on a single aggregate document or a text-only SVG.
    """
    if not path.is_file():
        pytest.fail(f"required installed {family} cell GDS is absent: {path}")
    library = gds.read(path)
    assert library.structures
    output_dir = tmp_path / family
    output_dir.mkdir()
    rendered = 0
    for structure in library.structures:
        document = render.svg(library, structure.name, width=160, height=120,
                              title=structure.name)
        assert document == render.svg(library, structure.name, width=160,
                                      height=120, title=structure.name)
        output = output_dir / f"{rendered:04d}.svg"
        output.write_text(document, encoding="utf-8", newline="\n")
        root = ET.parse(output).getroot()
        assert root.tag == "{http://www.w3.org/2000/svg}svg"
        title = root.find("{http://www.w3.org/2000/svg}title")
        assert title is not None and title.text == structure.name
        geometry = [node for node in root.iter()
                    if node.tag in {
                        "{http://www.w3.org/2000/svg}polygon",
                        "{http://www.w3.org/2000/svg}polyline",
                    }]
        assert geometry, f"{family} {structure.name} emitted no geometry"
        assert all(node.attrib.get("points") for node in geometry)
        rendered += 1
    assert rendered == len(library.structures)
