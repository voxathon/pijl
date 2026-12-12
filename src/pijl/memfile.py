"""Memory contents: how ROM / RAM words are kept in a board, and the files they're
read from and written to. No pyglet, no numpy-free pretence: words are uint64 arrays.

In a board: props["data"] is "z1:" + base64(zlib(words)), each word as
ceil(bits / 8) bytes, little-endian, trailing zero words dropped. A board stays
self-contained, so sharing it shares its programs.

Files (read_words picks by content, then by name):
  - Intel HEX (lines starting with ':'): a byte stream, words little-endian.
  - Logisim ("v2.0 raw" first line): hex words, with N*word runs.
  - Plain hex ($readmemh style): hex words separated by space or newlines;
    @addr moves to a word address; // and ; start comments; 0x prefixes are fine.
  - Anything else, or a .bin / .rom file: raw binary, words little-endian.
"""

from __future__ import annotations

import base64
import re
import zlib
from pathlib import Path

import numpy as np

PREFIX = "z1:"
MAX_WORDS = 1 << 16  # the largest memory: 16 address bits


def word_bytes(bits: int) -> int:
    return max(1, -(-bits // 8))


def mask(bits: int) -> np.uint64:
    return np.uint64((1 << bits) - 1) if bits < 64 else np.uint64(0xFFFF_FFFF_FFFF_FFFF)


def encode(words, bits: int) -> str:
    """Words -> the string a prop keeps ("" for all zeros)."""
    w = np.asarray(words, np.uint64) & mask(bits)
    nz = np.flatnonzero(w)
    if not nz.size:
        return ""
    w = w[: nz[-1] + 1]
    nb = word_bytes(bits)
    raw = w.astype("<u8").view(np.uint8).reshape(-1, 8)[:, :nb].tobytes()
    return PREFIX + base64.b64encode(zlib.compress(raw, 9)).decode("ascii")


def decode(text: str, size: int, bits: int) -> np.ndarray:
    """A prop's string -> `size` words (missing ones 0; extra ones dropped). ValueError
    if it isn't one of ours."""
    out = np.zeros(size, np.uint64)
    if not text:
        return out
    if not text.startswith(PREFIX):
        raise ValueError("not memory contents")
    try:
        raw = zlib.decompress(base64.b64decode(text[len(PREFIX) :]))
    except (ValueError, zlib.error) as e:
        raise ValueError(f"broken memory contents: {e}") from None
    nb = word_bytes(bits)
    n = min(len(raw) // nb, size)
    if n:
        b = np.frombuffer(raw[: n * nb], np.uint8).reshape(n, nb)
        pad = np.zeros((n, 8), np.uint8)
        pad[:, :nb] = b
        out[:n] = pad.reshape(-1).view("<u8")
    return out & mask(bits)


# ---- files ------------------------------------------------------------------------------

_HEXWORD = re.compile(r"^(?:0[xX])?[0-9a-fA-F_]+$")


def _from_bytes(data: bytes, bits: int) -> np.ndarray:
    nb = word_bytes(bits)
    n = -(-len(data) // nb)
    padded = data + b"\0" * (n * nb - len(data))
    b = np.frombuffer(padded, np.uint8).reshape(n, nb)
    pad = np.zeros((n, 8), np.uint8)
    pad[:, :nb] = b
    return pad.reshape(-1).view("<u8") & mask(bits)


def _intel_hex(text: str, bits: int) -> np.ndarray:
    mem: dict[int, int] = {}
    base = 0
    for no, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if not line.startswith(":"):
            raise ValueError(f"line {no}: Intel HEX lines start with ':'")
        try:
            rec = bytes.fromhex(line[1:])
        except ValueError:
            raise ValueError(f"line {no}: not hex") from None
        if len(rec) < 5 or len(rec) != rec[0] + 5:
            raise ValueError(f"line {no}: the length is wrong")
        if sum(rec) & 0xFF:
            raise ValueError(f"line {no}: bad checksum")
        count, addr, kind, payload = rec[0], (rec[1] << 8) | rec[2], rec[3], rec[4 : 4 + rec[0]]
        if kind == 0:
            for i, b in enumerate(payload):
                mem[base + addr + i] = b
        elif kind == 1:
            break
        elif kind == 2:
            base = int.from_bytes(payload, "big") << 4
        elif kind == 4:
            base = int.from_bytes(payload, "big") << 16
        del count
    if not mem:
        return np.zeros(0, np.uint64)
    top = max(mem) + 1
    if top > MAX_WORDS * 8:
        raise ValueError("bigger than any memory pijl has")
    data = bytearray(top)
    for a, b in mem.items():
        data[a] = b
    return _from_bytes(bytes(data), bits)


def _hex_words(text: str, bits: int, logisim: bool) -> np.ndarray:
    words: dict[int, int] = {}
    at = 0
    lines = text.splitlines()
    if logisim:
        lines = lines[1:]
    for no, line in enumerate(lines, 2 if logisim else 1):
        line = re.split(r"//|;|#", line, maxsplit=1)[0]
        for tok in line.split():
            if tok.startswith("@"):
                try:
                    at = int(tok[1:], 16)
                except ValueError:
                    raise ValueError(f"line {no}: {tok!r} isn't an address") from None
                continue
            count = 1
            if logisim and "*" in tok:
                n, _, tok = tok.partition("*")
                try:
                    count = int(n)
                except ValueError:
                    raise ValueError(f"line {no}: {n!r} isn't a count") from None
            if not _HEXWORD.match(tok):
                raise ValueError(f"line {no}: {tok!r} isn't a hex number")
            v = int(tok.replace("_", "").removeprefix("0x").removeprefix("0X"), 16)
            if v >> bits:
                raise ValueError(f"line {no}: {tok} is wider than {bits} bits")
            for _ in range(count):
                if at >= MAX_WORDS:
                    raise ValueError(f"line {no}: past address {MAX_WORDS - 1:#x}")
                words[at] = v
                at += 1
    out = np.zeros(max(words) + 1 if words else 0, np.uint64)
    for a, v in words.items():
        out[a] = v
    return out


def parse(data: bytes, bits: int, name: str = "") -> tuple[np.ndarray, str]:
    """File bytes -> (words, the format's name). ValueError if it's broken."""
    suffix = Path(name).suffix.lower()
    if suffix not in (".bin", ".rom", ".img"):
        try:
            text = data.decode("ascii")
        except UnicodeDecodeError:
            text = None
        if text is not None:
            stripped = text.lstrip()
            if stripped.startswith(":"):
                return _intel_hex(text, bits), "Intel HEX"
            if stripped.startswith("v2.0 raw"):
                return _hex_words(stripped, bits, logisim=True), "Logisim"
            try:
                return _hex_words(text, bits, logisim=False), "hex"
            except ValueError:
                if suffix in (".hex", ".txt", ".mem"):
                    raise
    return _from_bytes(data, bits), "binary"


def read_words(path: str | Path, bits: int) -> tuple[np.ndarray, str]:
    p = Path(path)
    return parse(p.read_bytes(), bits, p.name)


def write_words(path: str | Path, words, bits: int, trim: bool = True) -> str:
    """Write words to `path`: raw binary for .bin / .rom, else plain hex. `trim`: leave
    off the zero words at the end. Returns the format's name."""
    p = Path(path)
    w = np.asarray(words, np.uint64) & mask(bits)
    if trim:
        nz = np.flatnonzero(w)
        w = w[: nz[-1] + 1] if nz.size else w[:0]
    if p.suffix.lower() in (".bin", ".rom", ".img"):
        nb = word_bytes(bits)
        p.write_bytes(w.astype("<u8").view(np.uint8).reshape(-1, 8)[:, :nb].tobytes())
        return "binary"
    from .asm import hex_text

    p.write_text(f"// {len(w)} words of {bits} bits (pijl)\n" + hex_text(w.tolist(), bits))
    return "hex"
