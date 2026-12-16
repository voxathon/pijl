"""GDS stream tests, including all three installed PDK cell libraries."""
import os
from pathlib import Path
import struct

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
