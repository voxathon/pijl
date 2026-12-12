"""Memory contents (pijl.memfile): what a board keeps, and the files it reads and writes."""

import numpy as np
import pytest

from pijl import memfile


def test_contents_round_trip_and_stay_small():
    w = np.arange(256, dtype=np.uint64)
    text = memfile.encode(w, 8)
    assert text.startswith("z1:") and len(text) < 400
    assert (memfile.decode(text, 256, 8) == w).all()
    assert memfile.encode(np.zeros(4096, np.uint64), 16) == ""  # (nothing to keep)
    assert (memfile.decode("", 16, 8) == 0).all()


def test_contents_follow_size_changes():
    text = memfile.encode([1, 2, 3, 0xABCD], 16)
    assert memfile.decode(text, 2, 16).tolist() == [1, 2]  # (fewer words: cut)
    assert memfile.decode(text, 6, 16).tolist() == [1, 2, 3, 0xABCD, 0, 0]  # (more: zeros)
    assert memfile.decode(text, 4, 8).tolist() == [1, 0, 2, 0]  # (as bytes, reread)
    big = memfile.encode([2**64 - 1, 5], 64)
    assert memfile.decode(big, 2, 64).tolist() == [2**64 - 1, 5]
    with pytest.raises(ValueError):
        memfile.decode("hello", 4, 8)


def test_plain_hex_with_addresses_and_comments():
    words, fmt = memfile.parse(b"// a comment\n01 02 0x03 ; three\n@10\nff\n", 8)
    assert fmt == "hex" and words[:4].tolist() == [1, 2, 3, 0] and words[16] == 255
    with pytest.raises(ValueError, match="wider"):
        memfile.parse(b"1ff", 8, "x.hex")


def test_logisim_runs():
    words, fmt = memfile.parse(b"v2.0 raw\n3*7 1\n2*0 a\n", 8)
    assert fmt == "Logisim" and words.tolist() == [7, 7, 7, 1, 0, 0, 10]


def test_intel_hex():
    # 3 bytes at 0x0010, then end of file
    words, fmt = memfile.parse(b":03001000AABBCCBC\n:00000001FF\n", 8)
    assert fmt == "Intel HEX" and words[16:19].tolist() == [0xAA, 0xBB, 0xCC]
    sixteen, _ = memfile.parse(b":0400000001020304F2\n:00000001FF\n", 16)
    assert sixteen.tolist() == [0x0201, 0x0403]  # (little-endian words)
    with pytest.raises(ValueError, match="checksum"):
        memfile.parse(b":03001000AABBCC00\n", 8)


def test_binary():
    words, fmt = memfile.parse(bytes([1, 2, 3]), 16, "x.bin")
    assert fmt == "binary" and words.tolist() == [0x0201, 0x0003]
    words, fmt = memfile.parse(bytes([0xFF, 0xFE, 0x00]), 8)  # (not text: binary)
    assert fmt == "binary" and words.tolist() == [255, 254, 0]


def test_writing_files(tmp_path):
    w = [0x12, 0x34, 0, 0]
    assert memfile.write_words(tmp_path / "a.hex", w, 8) == "hex"
    assert memfile.read_words(tmp_path / "a.hex", 8)[0].tolist() == [0x12, 0x34]
    assert memfile.write_words(tmp_path / "a.bin", w, 8, trim=False) == "binary"
    assert (tmp_path / "a.bin").read_bytes() == bytes(w)
