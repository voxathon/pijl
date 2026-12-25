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
    # Zero padding after ENDLIB is common (notably IHP); it is not a
    # zero-length record.  loads() retains these bytes on the library.
    # ``any(data[offset:])`` per record rescanned the remaining stream and is
    # quadratic on a multi-megabyte PDK library.  The all-zero suffix starts
    # just after the final non-zero byte, so ``offset >= zero_suffix_start``
    # is exactly equivalent at every record boundary.
    zero_suffix_start = len(data.rstrip(b"\0"))
    unpack_from = struct.unpack_from
    while offset < size:
        if offset >= zero_suffix_start:
            break
        if size - offset < 4:
            raise GDSError(f"truncated GDS header at byte {offset}")
        length, record_type, data_type = unpack_from(">HBB", data, offset)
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
    "encode_real8", "semantic_snapshot", "FlattenedShape",
    "FlattenedLayout", "flatten_gds", "convert_to_dbu",
]

# ---------------------------------------------------------------------------
# Hierarchical semantic traversal.  The lossless stream model above is the
# source of truth; these immutable records are placed views over it.

from fractions import Fraction
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True, slots=True)
class FlattenedShape:
    """One placed geometry element, in the source library's integer DBU.

    ``path`` names structures from the requested top through the leaf.  Array
    members have deterministic ``[row,column]`` suffixes on the reference.
    ``properties`` is immutable and retains repeated PROPATTR values.
    """

    layer: int
    datatype: int
    points: np.ndarray
    path: tuple[str, ...]
    properties: Mapping[int, tuple[str, ...]]
    kind: str
    width: int | None = None
    text: str | None = None

    def __post_init__(self) -> None:
        points = np.array(self.points, dtype=np.int64, copy=True)
        if points.ndim != 2 or points.shape[1] != 2:
            raise GDSError("flattened points must have shape (N, 2)")
        points.setflags(write=False)
        object.__setattr__(self, "points", points)
        object.__setattr__(self, "properties", MappingProxyType({
            int(key): tuple(values) for key, values in self.properties.items()
        }))

    @property
    def identity(self) -> tuple[int, int]:
        return self.layer, self.datatype


@dataclass(frozen=True, slots=True)
class FlattenedLayout:
    """Deterministic traversal result; coordinates remain in source DBU."""

    shapes: tuple[FlattenedShape, ...]
    units: tuple[float, float]
    dbu_per_um: Fraction
    top: str


def _element_real(element: GDSElement, record_type: int, default: float) -> float:
    rec = element.first(record_type)
    return float(rec.values()[0]) if rec is not None else default


def _ref_matrix(element: GDSElement) -> np.ndarray:
    angle = math.radians(_element_real(element, ANGLE, 0.0))
    mag = _element_real(element, MAG, 1.0)
    if not math.isfinite(angle) or not math.isfinite(mag) or mag <= 0:
        raise GDSError(f"{element.kind_name} has invalid MAG/ANGLE")
    c, s = math.cos(angle) * mag, math.sin(angle) * mag
    matrix = np.array([[c, -s], [s, c]], dtype=float)
    trans = element.first(STRANS)
    if trans is not None and int(trans.values()[0]) & 0x8000:
        matrix = matrix @ np.array([[1.0, 0.0], [0.0, -1.0]])
    return matrix


def _exact_points(values: np.ndarray) -> np.ndarray:
    if not np.all(np.isfinite(values)):
        raise GDSError("non-finite transformed GDS coordinate")
    rounded = np.rint(values)
    if not np.allclose(values, rounded, rtol=0.0, atol=1e-7):
        raise GDSError("GDS transform produces fractional database coordinates")
    limit = np.iinfo(np.int64)
    if np.any(rounded < limit.min) or np.any(rounded > limit.max):
        raise GDSError("transformed GDS coordinate exceeds int64")
    return rounded.astype(np.int64)


def _top_structure(library: GDSLibrary) -> str:
    referenced = {element.sname for structure in library.structures
                  for element in structure.elements if element.sname is not None}
    candidates = [structure.name for structure in library.structures
                  if structure.name not in referenced]
    if len(candidates) != 1:
        raise GDSError(f"expected one unreferenced GDS top structure, found {len(candidates)}")
    return candidates[0]


def flatten_gds(library: GDSLibrary, top: str | None = None, *,
                include_text: bool = False) -> FlattenedLayout:
    """Place all geometry under ``top`` without changing its database units.

    Missing references, recursion, malformed arrays and transforms which do
    not land on the source database grid are errors.  No layer or datatype is
    filtered, defaulted or combined.  Text and nodes are annotations and are
    excluded unless explicitly requested.
    """
    if top is None:
        top = _top_structure(library)
    names = [structure.name for structure in library.structures]
    if len(names) != len(set(names)):
        raise GDSError("duplicate GDS structure name")
    user_unit, db_unit = library.units
    if not (math.isfinite(user_unit) and math.isfinite(db_unit)
            and user_unit > 0 and db_unit > 0):
        raise GDSError("GDS UNITS must be finite and positive")
    structures = {structure.name: structure for structure in library.structures}
    shapes: list[FlattenedShape] = []

    def walk(structure: GDSStructure, matrix: np.ndarray, offset: np.ndarray,
             path: tuple[str, ...], ancestors: tuple[str, ...]) -> None:
        if structure.name in ancestors:
            raise GDSError("recursive GDS structure reference: " +
                           " -> ".join(ancestors + (structure.name,)))
        next_ancestors = ancestors + (structure.name,)
        for element in structure.elements:
            if element.kind in (SREF, AREF):
                child_name = element.sname
                if child_name is None:
                    raise GDSError(f"{element.kind_name} without SNAME")
                try:
                    child = structures[child_name]
                except KeyError as exc:
                    raise GDSError(f"missing GDS structure {child_name!r}") from exc
                xy = element.xy
                if len(xy) != (1 if element.kind == SREF else 3):
                    raise GDSError(f"{element.kind_name} has wrong XY count")
                combined = matrix @ _ref_matrix(element)
                if element.kind == SREF:
                    placements = ((xy[0].astype(float), child_name),)
                else:
                    colrow = element.first(COLROW)
                    if colrow is None or len(colrow.values()) != 2:
                        raise GDSError("AREF without two COLROW values")
                    columns, rows = (int(value) for value in colrow.values())
                    if columns <= 0 or rows <= 0:
                        raise GDSError("AREF COLROW values must be positive")
                    origin = xy[0].astype(float)
                    # GDS AREF endpoint deltas are divided by the count (not
                    # count-1), before the reference transform is applied.
                    column_step = (xy[1] - origin) / columns
                    row_step = (xy[2] - origin) / rows
                    placements = tuple(
                        (origin + col * column_step + row * row_step,
                         f"{child_name}[{row},{col}]")
                        for row in range(rows) for col in range(columns)
                    )
                for origin, instance_path in placements:
                    placed_origin = _exact_points(offset + matrix @ origin)
                    walk(child, combined, placed_origin,
                         path + (instance_path,), next_ancestors)
                continue
            if element.kind not in (BOUNDARY, PATH, BOX, TEXT, NODE):
                continue
            if element.kind in (TEXT, NODE) and not include_text:
                continue
            if element.layer is None or element.datatype is None:
                raise GDSError(f"{element.kind_name} lacks LAYER/DATATYPE")
            points = _exact_points(element.xy.astype(float) @ matrix.T + offset)
            properties = {key: tuple(values) for key, values in element.properties.items()}
            text_record = element.first(STRING) if element.kind == TEXT else None
            shapes.append(FlattenedShape(
                element.layer, element.datatype, points, path, properties,
                element.kind_name.lower(), element.width,
                None if text_record is None else text_record.text(),
            ))

    try:
        root = structures[top]
    except KeyError as exc:
        raise GDSError(f"missing GDS top structure {top!r}") from exc
    walk(root, np.eye(2), np.zeros(2), (top,), ())
    # Decimal representations of GDS UNITS retain their intended decimal
    # values instead of introducing a binary-float factor into exact scaling.
    dbu_per_um = Fraction(1, 1_000_000) / Fraction(str(db_unit))
    return FlattenedLayout(tuple(shapes), (user_unit, db_unit), dbu_per_um, top)

def convert_to_dbu(layout: FlattenedLayout,
                   target_dbu_per_um: int | float | Fraction) -> FlattenedLayout:
    """Exactly rescale a flattened layout, rejecting fractional output DBU."""
    target = (Fraction(str(target_dbu_per_um))
              if isinstance(target_dbu_per_um, float) else Fraction(target_dbu_per_um))
    if target <= 0:
        raise GDSError("target DBU per micrometre must be positive")
    scale = layout.dbu_per_um / target
    converted: list[FlattenedShape] = []
    for shape in layout.shapes:
        values = [[Fraction(int(x)) * scale, Fraction(int(y)) * scale]
                  for x, y in shape.points]
        if any(value.denominator != 1 for point in values for value in point):
            raise GDSError("unit conversion produces fractional database coordinates")
        points = np.asarray([[int(value) for value in point] for point in values],
                            dtype=np.int64).reshape((-1, 2))
        width = None
        if shape.width is not None:
            scaled_width = Fraction(shape.width) * scale
            if scaled_width.denominator != 1:
                raise GDSError("unit conversion produces fractional path width")
            width = int(scaled_width)
        converted.append(FlattenedShape(shape.layer, shape.datatype, points,
                                        shape.path, shape.properties,
                                        shape.kind, width, shape.text))
    return FlattenedLayout(tuple(converted),
                           (float(1 / target), float(Fraction(1, 1_000_000) / target)),
                           target, layout.top)
