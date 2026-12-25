#!/usr/bin/env python3
"""Deterministically generate one-rule Stage-1 negative GDS fixtures.

Every version is append-only.  Coordinates are integer nanometres and are
written on a 1000 DBU/um GDS grid.  A fixture deliberately contains only the
minimum context needed for its one intended rule.  No rule, engine, PDK, or
oracle setting is changed by this generator.

Run from packages/pijl-silicon:
  PYTHONPATH=src python designs/drc_negative/generate.py --check
  PYTHONPATH=src python designs/drc_negative/generate.py
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import struct
import sys
from typing import Iterable

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parents[1]
sys.path.insert(0, str(PACKAGE / "src"))

from pijl_silicon.io import gds  # noqa: E402
from pijl_silicon.pdk.layers import named_layers  # noqa: E402

SCHEMA = "pijl-silicon-drc-negative-manifest/1"


@dataclass(frozen=True)
class Rectangle:
    layer: str
    box_nm: tuple[int, int, int, int]


@dataclass(frozen=True)
class Fixture:
    fixture_id: str
    version: int
    family: str
    rule: str
    source_rule: str
    description: str
    rectangles: tuple[Rectangle, ...]

    @property
    def top(self) -> str:
        return self.fixture_id.lower()

    @property
    def filename(self) -> str:
        return self.top + ".gds"


def rect(layer: str, x0: int, y0: int, x1: int, y1: int) -> Rectangle:
    if not (x1 > x0 and y1 > y0):
        raise ValueError(f"empty rectangle: {layer} {(x0, y0, x1, y1)}")
    return Rectangle(layer, (x0, y0, x1, y1))


def _gf180mcu() -> list[Fixture]:
    """Version-one isolated core-layer controls, dimensions in integer nm."""
    rows = [
        ("GF180_NW_1A_WIDTH_V1", "NW.1a", "NW.1a", "N-well is 800 nm wide; minimum is 860 nm",
         (rect("nwell", 0, 0, 800, 2000),)),
        ("GF180_NW_2A_SPACING_V1", "NW.2a", "NW.2a", "Two legal N-wells have 500 nm edge spacing; minimum is 600 nm",
         (rect("nwell", 0, 0, 1000, 2000), rect("nwell", 1500, 0, 2500, 2000))),
        ("GF180_PL_1_WIDTH_V1", "PL.1", "PL.1", "Poly is 160 nm wide; minimum is 180 nm",
         (rect("poly", 0, 0, 160, 2000),)),
        ("GF180_PL_3A_SPACING_V1", "PL.3a", "PL.3a", "Two legal poly shapes have 200 nm spacing; minimum is 240 nm",
         (rect("poly", 0, 0, 300, 2000), rect("poly", 500, 0, 800, 2000))),
        ("GF180_M1_1_WIDTH_V1", "M1.1", "M1.1", "Metal1 is 200 nm wide but retains legal minimum area",
         (rect("m1", 0, 0, 200, 1000),)),
        ("GF180_M1_2A_SPACING_V1", "M1.2", "M1.2a", "Two area-legal Metal1 shapes have 200 nm spacing; minimum is 230 nm",
         (rect("m1", 0, 0, 500, 500), rect("m1", 700, 0, 1200, 500))),
        ("GF180_M2_1_WIDTH_V1", "M2.1", "M2.1", "Metal2 is 240 nm wide but retains legal minimum area",
         (rect("m2", 0, 0, 240, 1000),)),
        ("GF180_M2_2A_SPACING_V1", "M2.2", "M2.2a", "Two area-legal Metal2 shapes have 240 nm spacing; minimum is 280 nm",
         (rect("m2", 0, 0, 500, 500), rect("m2", 740, 0, 1240, 500))),
    ]
    return [Fixture(fid, 1, "gf180mcu", rule, source, description, shapes)
            for fid, rule, source, description, shapes in rows]


def _sky130() -> list[Fixture]:
    rows = [
        ("SKY130_POLY_1A_WIDTH_V1", "poly.1a", "poly.1a", "Poly is 130 nm wide; minimum is 150 nm",
         (rect("poly", 0, 0, 130, 2000),)),
        ("SKY130_POLY_2_SPACING_V1", "poly.2", "poly.2", "Two legal poly shapes have 180 nm spacing; minimum is 210 nm",
         (rect("poly", 0, 0, 300, 2000), rect("poly", 480, 0, 780, 2000))),
        ("SKY130_LI_1_WIDTH_V1", "li.1", "li.1", "Local interconnect is 150 nm wide but area-legal",
         (rect("li1", 0, 0, 150, 1000),)),
        ("SKY130_MET1_1_WIDTH_V1", "met1.1", "met1.1", "Metal1 is 120 nm wide but area-legal",
         (rect("m1", 0, 0, 120, 1000),)),
        ("SKY130_MET2_1_WIDTH_V1", "met2.1", "met2.1", "Metal2 is 120 nm wide but area-legal",
         (rect("m2", 0, 0, 120, 1000),)),
    ]
    return [Fixture(fid, 1, "sky130", rule, source, description, shapes)
            for fid, rule, source, description, shapes in rows]


def _ihp_sg13g2() -> list[Fixture]:
    rows = [
        ("IHP_NW_A_WIDTH_V1", "NW.a", "NW.a", "N-well is 600 nm wide; minimum is 620 nm",
         (rect("nwell", 0, 0, 600, 2000),)),
        ("IHP_NW_B_SPACING_V1", "NW.b", "NW.b", "Two legal N-wells have 600 nm spacing; minimum is 620 nm",
         (rect("nwell", 0, 0, 1000, 2000), rect("nwell", 1600, 0, 2600, 2000))),
        ("IHP_GAT_A_WIDTH_V1", "Gat.a", "Gat.a", "Poly is 110 nm wide; minimum is 130 nm",
         (rect("poly", 0, 0, 110, 2000),)),
        ("IHP_GAT_B_SPACING_V1", "Gat.b", "Gat.b", "Two legal poly shapes have 160 nm spacing; minimum is 180 nm",
         (rect("poly", 0, 0, 300, 2000), rect("poly", 460, 0, 760, 2000))),
        ("IHP_M1_A_WIDTH_V1", "M1.a", "M1.a", "Metal1 is 140 nm wide but area-legal",
         (rect("m1", 0, 0, 140, 1000),)),
        ("IHP_M2_A_WIDTH_V1", "M2.a", "M2.a", "Metal2 is 180 nm wide but area-legal",
         (rect("m2", 0, 0, 180, 1000),)),
    ]
    return [Fixture(fid, 1, "ihp-sg13g2", rule, source, description, shapes)
            for fid, rule, source, description, shapes in rows]


def fixtures() -> list[Fixture]:
    result = [*_gf180mcu(), *_sky130(), *_ihp_sg13g2()]
    ids = [row.fixture_id for row in result]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate fixture ID")
    return result


def _record(kind: int, data_type: int = 0, payload: bytes = b"") -> gds.GDSRecord:
    return gds.GDSRecord(kind, data_type, payload)


def _i16(value: int) -> bytes:
    return struct.pack(">h", value)


def _i32_points(points: Iterable[tuple[int, int]]) -> bytes:
    return b"".join(struct.pack(">ii", x, y) for x, y in points)


def library(rows: list[Fixture]) -> tuple[gds.GDSLibrary, dict[str, list[tuple[int, int]]]]:
    """Return one GDS library with one unreferenced top per fixture."""
    structures = []
    identities: dict[str, list[tuple[int, int]]] = {}
    for row in rows:
        mapping = named_layers(row.family)
        elements = []
        identities[row.fixture_id] = []
        for shape in row.rectangles:
            try:
                layer, datatype = mapping[shape.layer]
            except KeyError as exc:
                raise ValueError(f"{row.fixture_id}: unmapped source layer {shape.layer}") from exc
            x0, y0, x1, y1 = shape.box_nm
            points = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
            elements.append(gds.GDSElement([
                _record(gds.BOUNDARY), _record(gds.LAYER, 2, _i16(layer)),
                _record(gds.DATATYPE, 2, _i16(datatype)),
                _record(gds.XY, 3, _i32_points(points)), _record(gds.ENDEL),
            ]))
            identities[row.fixture_id].append((layer, datatype))
        structures.append(gds.GDSStructure(
            row.top,
            prefix=[_record(gds.BGNSTR, 1, b"\0" * 24),
                    _record(gds.STRNAME, 6, row.top.encode("ascii") + (b"\0" if len(row.top) % 2 else b""))],
            elements=elements,
            suffix=[_record(gds.ENDSTR)],
        ))
    prefix = [
        _record(gds.HEADER, 2, _i16(600)),
        _record(gds.BGNLIB, 1, b"\0" * 24),
        _record(gds.LIBNAME, 6, b"pijl_drc_negative_v1.lib"),
        _record(gds.UNITS, 5, gds.encode_real8(0.001) + gds.encode_real8(1e-9)),
    ]
    return gds.GDSLibrary(prefix=prefix, structures=structures, suffix=[_record(gds.ENDLIB)]), identities


def canonical(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def manifest(rows: list[Fixture], payloads: dict[str, bytes],
             identities: dict[str, list[tuple[int, int]]]) -> dict:
    return {
        "schema": SCHEMA,
        "generator": "designs/drc_negative/generate.py",
        "grid": {"dbu_per_um": 1000, "coordinate_unit": "nm", "integer_coordinates": True},
        "policy": {
            "one_intended_rule_per_fixture": True,
            "geometry_changes_require_new_version": True,
            "magic_style": "drc(full)",
            "acceptance": "pijl has exactly one violation of the named deck statement; Magic has exactly one violation of the named source reason",
            "evidence_only": True,
            "proctor_signoff": False,
        },
        "fixture_count": len(rows),
        "family_counts": {family: sum(row.family == family for row in rows)
                          for family in sorted({row.family for row in rows})},
        "fixtures": [{
            "fixture_id": row.fixture_id,
            "version": row.version,
            "family": row.family,
            "top": row.top,
            "gds": row.filename,
            "gds_sha256": hashlib.sha256(payloads[row.fixture_id]).hexdigest(),
            "rule": row.rule,
            "source_rule": row.source_rule,
            "description": row.description,
            "rectangles": [asdict(shape) for shape in row.rectangles],
            "gds_identities": identities[row.fixture_id],
        } for row in rows],
    }


def render(rows: list[Fixture]) -> dict[str, bytes]:
    lib, identities = library(rows)
    all_bytes = gds.dumps(lib)
    # A one-structure library is the actual oracle input; retaining all fixture
    # structures in one file would make GDS root selection ambiguous.
    payloads: dict[str, bytes] = {}
    for row, structure in zip(rows, lib.structures):
        single = gds.GDSLibrary(prefix=list(lib.prefix), structures=[structure], suffix=list(lib.suffix))
        payloads[row.fixture_id] = gds.dumps(single)
    payloads["MANIFEST.json"] = canonical(manifest(rows, payloads, identities))
    payloads["all_fixtures.gds"] = all_bytes
    return payloads


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if committed bytes differ; never write")
    parser.add_argument("--family", choices=("gf180mcu", "sky130", "ihp-sg13g2"))
    args = parser.parse_args(argv)
    rows = [row for row in fixtures() if args.family is None or row.family == args.family]
    payloads = render(rows)
    if args.family is not None:
        # Family generation is a development convenience; never replace the
        # complete manifest with a partial one.
        payloads.pop("MANIFEST.json")
        payloads.pop("all_fixtures.gds")
    failed = []
    for name, data in sorted(payloads.items()):
        path = HERE / name
        if not name.endswith((".json", ".gds")):
            name = next(row.top + ".gds" for row in rows if row.fixture_id == name)
            path = HERE / name
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                failed.append(name)
        else:
            path.write_bytes(data)
    if failed:
        print("stale or missing deterministic outputs: " + ", ".join(failed), file=sys.stderr)
        return 1
    print(json.dumps({"fixtures": len(rows), "bytes": len(payloads), "check": args.check}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
