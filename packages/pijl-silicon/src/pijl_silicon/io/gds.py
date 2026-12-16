"""GDSII stream reader/writer with a lossless record model.

The PDK files are deliberately *not* normalised into a smaller geometry model:
every stream record (including unknown records, properties and padding) is kept
in :class:`GDSRecord`.  Geometry accessors are views over those records.  Thus
serialising a parsed library preserves all information, while the accessors
provide the semantic model used by rendering and later stages.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import os
import struct
from typing import Iterable, Iterator, Sequence

import numpy as np

# GDS record types.  The names are public to make the model useful to callers.
HEADER = 0x00
BGNLIB = 0x01
LIBNAME = 0x02
UNITS = 0x03
ENDLIB = 0x04
BGNSTR = 0x05
STRNAME = 0x06
ENDSTR = 0x07
BOUNDARY = 0x08
PATH = 0x09
SREF = 0x0A
AREF = 0x0B
TEXT = 0x0C
LAYER = 0x0D
DATATYPE = 0x0E
WIDTH = 0x0F
XY = 0x10
ENDEL = 0x11
SNAME = 0x12
COLROW = 0x13
TEXTTYPE = 0x16
TEXTNODE = 0x14
NODE = 0x15
PRESENTATION = 0x17
STRING = 0x19
STRANS = 0x1A
MAG = 0x1B
ANGLE = 0x1C
PATHTYPE = 0x21
GENERATIONS = 0x22
ATTRTABLE = 0x23
ELFLAGS = 0x26
NODETYPE = 0x2A
PROPATTR = 0x2B
PROPVALUE = 0x2C
BOX = 0x2D
BOXTYPE = 0x2E
PLEX = 0x2F
BGNEXTN = 0x30
ENDEXTN = 0x31
TAPENUM = 0x32
TAPECODE = 0x33
FORMAT = 0x36
MASK = 0x37
ENDMASKS = 0x38
LIBDIRSIZE = 0x39
SRFNAME = 0x3A
LIBSECUR = 0x3B

ELEMENT_TYPES = frozenset((BOUNDARY, PATH, SREF, AREF, TEXT, NODE, BOX))


class GDSError(ValueError):
    """Malformed or unsupported GDS stream."""


@dataclass(frozen=True, slots=True)
class GDSRecord:
    """One GDS record, retaining its exact payload."""

    record_type: int
    data_type: int
    payload: bytes = b""

    @property
    def raw(self) -> bytes:
        return struct.pack(">HBB", len(self.payload) + 4, self.record_type, self.data_type) + self.payload

    def values(self) -> tuple[int | float | str, ...]:
        return decode_values(self.data_type, self.payload)

    def text(self) -> str:
        if self.data_type != 6:
            raise GDSError(f"record 0x{self.record_type:02x} is not ASCII")
        return self.payload.rstrip(b"\0").decode("ascii")


@dataclass(slots=True)
class GDSElement:
    """An element and its complete record sequence, including ENDEL."""

    records: list[GDSRecord]

    @property
    def kind(self) -> int:
        return self.records[0].record_type

    @property
    def kind_name(self) -> str:
        return {BOUNDARY: "BOUNDARY", PATH: "PATH", SREF: "SREF", AREF: "AREF",
                TEXT: "TEXT", NODE: "NODE", BOX: "BOX"}.get(self.kind, hex(self.kind))

    def first(self, record_type: int) -> GDSRecord | None:
        for rec in self.records:
            if rec.record_type == record_type:
                return rec
        return None

    @property
    def layer(self) -> int | None:
        rec = self.first(LAYER)
        return None if rec is None else int(rec.values()[0])

    @property
    def datatype(self) -> int | None:
        rec = self.first(DATATYPE)
        if rec is not None:
            return int(rec.values()[0])
        rec = self.first(TEXTTYPE)
        return None if rec is None else int(rec.values()[0])

    @property
    def xy(self) -> np.ndarray:
        rec = self.first(XY)
        if rec is None:
            return np.empty((0, 2), dtype=np.int64)
        vals = rec.values()
        return np.asarray(vals, dtype=np.int64).reshape((-1, 2))

    @property
    def properties(self) -> dict[int, list[str]]:
        """All property values, retaining duplicate attributes."""
        result: dict[int, list[str]] = {}
        attr: int | None = None
        for rec in self.records:
            if rec.record_type == PROPATTR:
                attr = int(rec.values()[0])
            elif rec.record_type == PROPVALUE and attr is not None:
                result.setdefault(attr, []).append(rec.text())
                attr = None
        return result

    @property
    def sname(self) -> str | None:
        rec = self.first(SNAME)
        return None if rec is None else rec.text()

    @property
    def width(self) -> int | None:
        rec = self.first(WIDTH)
        return None if rec is None else int(rec.values()[0])


@dataclass(slots=True)
class GDSStructure:
    """A structure (cell) with lossless header/trailer and elements."""

    name: str
    prefix: list[GDSRecord] = field(default_factory=list)  # BGNSTR..STRNAME and any options
    elements: list[GDSElement] = field(default_factory=list)
    suffix: list[GDSRecord] = field(default_factory=list)

    def records(self) -> Iterator[GDSRecord]:
        yield from self.prefix
        for element in self.elements:
            yield from element.records
        yield from self.suffix

    @property
    def references(self) -> list[str]:
        return [e.sname for e in self.elements if e.sname is not None]


@dataclass(slots=True)
class GDSLibrary:
    """Complete GDS stream, including records outside structures."""

    prefix: list[GDSRecord] = field(default_factory=list)
    structures: list[GDSStructure] = field(default_factory=list)
    suffix: list[GDSRecord] = field(default_factory=list)
    # Some writers pad the final block with zero bytes.  It is not a record,
    # but retaining it makes even the first write lossless at the byte level.
    padding: bytes = b""

    def records(self) -> Iterator[GDSRecord]:
        yield from self.prefix
        for structure in self.structures:
            yield from structure.records()
        yield from self.suffix

    @property
    def name(self) -> str | None:
        for rec in self.prefix:
            if rec.record_type == LIBNAME:
                return rec.text()
        return None

    @property
    def units(self) -> tuple[float, float]:
        for rec in self.prefix:
            if rec.record_type == UNITS:
                vals = rec.values()
                if len(vals) == 2:
                    return float(vals[0]), float(vals[1])
        raise GDSError("GDS stream has no UNITS record")

    def structure(self, name: str) -> GDSStructure:
        for structure in self.structures:
            if structure.name == name:
                return structure
        raise KeyError(name)

    def to_bytes(self) -> bytes:
        return b"".join(rec.raw for rec in self.records()) + self.padding


def decode_values(data_type: int, payload: bytes) -> tuple[int | float | str, ...]:
    """Decode a record payload according to its GDS data type."""
    if data_type == 0:
        if payload:
            # Zero-data records occasionally carry a pad byte; retain it, but
            # there is no semantic value to return.
            return ()
        return ()
    if data_type == 1:
        if len(payload) % 2:
            raise GDSError("odd bit-array payload")
        return tuple(int.from_bytes(payload[i:i + 2], "big") for i in range(0, len(payload), 2))
    if data_type in (2, 3):
        size = 2 if data_type == 2 else 4
        if len(payload) % size:
            raise GDSError("misaligned integer payload")
        return tuple(int.from_bytes(payload[i:i + size], "big", signed=True)
                     for i in range(0, len(payload), size))
    if data_type == 4:
        if len(payload) % 4:
            raise GDSError("misaligned real4 payload")
        return tuple(_decode_real4(payload[i:i + 4]) for i in range(0, len(payload), 4))
    if data_type == 5:
        if len(payload) % 8:
            raise GDSError("misaligned real8 payload")
        return tuple(decode_real8(payload[i:i + 8]) for i in range(0, len(payload), 8))
    if data_type == 6:
        return (payload.rstrip(b"\0").decode("ascii"),)
    raise GDSError(f"unknown GDS data type {data_type}")


def decode_real8(raw: bytes) -> float:
    """Decode IBM excess-64 base-16 floating point used by GDSII."""
    if len(raw) != 8:
        raise GDSError("real8 requires eight bytes")
    first = raw[0]
    sign = -1.0 if first & 0x80 else 1.0
    exponent = (first & 0x7F) - 64
    mantissa = int.from_bytes(raw[1:], "big") / float(1 << 56)
    if mantissa == 0:
        return 0.0
    return sign * math.ldexp(mantissa, 4 * exponent)


def encode_real8(value: float) -> bytes:
    """Encode a Python float as a deterministic GDS real8 value."""
    value = float(value)
    if value == 0.0 or not math.isfinite(value):
        if not math.isfinite(value):
            raise GDSError("non-finite GDS real")
        return b"\0" * 8
    sign = 0x80 if value < 0 else 0
    mantissa = abs(value)
    exponent = 0
    while mantissa >= 1.0:
        mantissa /= 16.0
        exponent += 1
    while mantissa < 1.0 / 16.0:
        mantissa *= 16.0
        exponent -= 1
    fraction = int(round(mantissa * (1 << 56)))
    if fraction >= (1 << 56):
        fraction >>= 4
        exponent += 1
    if not -64 <= exponent <= 63:
        raise GDSError("GDS real8 exponent out of range")
    return bytes((sign | (exponent + 64),)) + fraction.to_bytes(7, "big")


def _decode_real4(raw: bytes) -> float:
    # GDS real4 uses the same representation with a 24-bit mantissa.
    first = raw[0]
    sign = -1.0 if first & 0x80 else 1.0
    exponent = (first & 0x7F) - 64
    mantissa = int.from_bytes(raw[1:], "big") / float(1 << 24)
    return 0.0 if mantissa == 0 else sign * math.ldexp(mantissa, 4 * exponent)


def iter_records(data: bytes) -> Iterator[GDSRecord]:
    offset = 0
    size = len(data)
    while offset < size:
        # Zero padding after ENDLIB is common (notably IHP); it is not a
        # zero-length record.  loads() retains these bytes on the library.
        if not any(data[offset:]):
            break
        if size - offset < 4:
            raise GDSError(f"truncated GDS header at byte {offset}")
        length, record_type, data_type = struct.unpack_from(">HBB", data, offset)
        if length < 4 or offset + length > size:
            raise GDSError(f"invalid GDS record length {length} at byte {offset}")
        yield GDSRecord(record_type, data_type, data[offset + 4:offset + length])
        offset += length


def loads(data: bytes) -> GDSLibrary:
    records = list(iter_records(data))
    consumed = sum(len(rec.payload) + 4 for rec in records)
    library = GDSLibrary(padding=data[consumed:])
    current: GDSStructure | None = None
    element: GDSElement | None = None
    for rec in records:
        if current is None:
            if rec.record_type == BGNSTR:
                current = GDSStructure(name="", prefix=[rec])
            else:
                (library.prefix if not library.structures else library.suffix).append(rec)
            continue
        if rec.record_type == ENDSTR:
            if element is not None:
                raise GDSError("ENDSTR inside an element")
            current.suffix.append(rec)
            library.structures.append(current)
            current = None
            continue
        if element is not None:
            element.records.append(rec)
            if rec.record_type == ENDEL:
                current.elements.append(element)
                element = None
            continue
        if rec.record_type in ELEMENT_TYPES:
            element = GDSElement([rec])
        else:
            current.prefix.append(rec)
            if rec.record_type == STRNAME:
                current.name = rec.text()
    if current is not None or element is not None:
        raise GDSError("unterminated GDS structure/element")
    return library


def read(path: os.PathLike[str] | str) -> GDSLibrary:
    with open(os.fspath(path), "rb") as stream:
        return loads(stream.read())


def dumps(library: GDSLibrary) -> bytes:
    return library.to_bytes()


def write(library: GDSLibrary, path: os.PathLike[str] | str) -> None:
    with open(os.fspath(path), "wb") as stream:
        stream.write(dumps(library))


def semantic_snapshot(library: GDSLibrary) -> dict:
    """A deterministic, JSON-compatible semantic inventory for no-loss tests."""
    structures = []
    for structure in library.structures:
        elements = []
        for element in structure.elements:
            elements.append({
                "kind": element.kind_name,
                "layer": element.layer,
                "datatype": element.datatype,
                "xy": element.xy.tolist(),
                "properties": {str(k): v for k, v in sorted(element.properties.items())},
                "sname": element.sname,
                "records": [(r.record_type, r.data_type, r.payload.hex()) for r in element.records],
            })
        structures.append({"name": structure.name, "elements": elements})
    return {"name": library.name, "units": library.units, "structures": structures}


__all__ = [
    "GDSError", "GDSRecord", "GDSElement", "GDSStructure", "GDSLibrary",
    "read", "write", "loads", "dumps", "iter_records", "decode_real8",
    "encode_real8", "semantic_snapshot",
]
