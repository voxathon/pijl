#!/usr/bin/env python3
"""Generate the append-only GF180 version-four batch-three one-rule negative controls.

The immutable v1/v2 bytes and manifests are never read or written here.
Coordinates are integer nanometres on a 1000 DBU/um grid.  This script adds
the installed NPLUS/DUALGATE raw-GDS identities only for writing its own fixtures.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pijl_silicon.io import gds
from pijl_silicon.pdk.layers import named_layers

SCHEMA = "pijl-silicon-drc-negative-manifest/1"
OUTPUTS = ("MANIFEST_GF180MCU_V4_B3.json", "GF180MCU_V4_B3.gds")


@dataclass(frozen=True)
class Rectangle:
    layer: str
    box_nm: tuple[int, int, int, int]


@dataclass(frozen=True)
class Fixture:
    fixture_id: str
    rule: str
    source_rule: str
    description: str
    rectangles: tuple[Rectangle, ...]

    @property
    def top(self):
        return self.fixture_id.lower()

    @property
    def gds(self):
        return self.top + ".gds"


def rect(layer, x0, y0, x1, y1):
    if not (x1 > x0 and y1 > y0):
        raise ValueError("empty rectangle")
    return Rectangle(layer, (x0, y0, x1, y1))


def fixtures():
    return [
        Fixture("GF180_CO_1_WIDTH_V4_B3", "CO.1", "CO.1",
                "Poly contact is 200 nm square; minimum is 220 nm; poly and M1 enclosures are legal",
                (rect("poly", -100, -100, 300, 300),
                 rect("contact", 0, 0, 200, 200),
                 rect("m1", -300, -300, 500, 500))),
        Fixture("GF180_CO_2_SPACING_V4_B3", "CO.2", "CO.2",
                "Two legal poly contacts are 200 nm apart; minimum spacing is 240 nm; poly, enclosure and metal area are legal",
                (rect("poly", -100, -100, 740, 320),
                 rect("contact", 0, 0, 220, 220),
                 rect("contact", 420, 0, 640, 220),
                 rect("m1", -300, -300, 1000, 600))),
    ]


def _record(kind, dtype=0, payload=b""):
    return gds.GDSRecord(kind, dtype, payload)


def _i16(v):
    return struct.pack(">h", v)


def _i32_points(points):
    return b"".join(struct.pack(">ii", x, y) for x, y in points)


def render():
    rows = fixtures()
    layer_map = dict(named_layers("gf180mcu"))
    layer_map["NPLUS"] = (32, 0)
    layer_map["DUALGATE"] = (55, 0)
    structures = []
    identities = {}
    for row in rows:
        elements = []
        identities[row.fixture_id] = []
        for shape in row.rectangles:
            layer, datatype = layer_map[shape.layer]
            x0, y0, x1, y1 = shape.box_nm
            pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
            elements.append(gds.GDSElement([
                _record(gds.BOUNDARY),
                _record(gds.LAYER, 2, _i16(layer)),
                _record(gds.DATATYPE, 2, _i16(datatype)),
                _record(gds.XY, 3, _i32_points(pts)),
                _record(gds.ENDEL),
            ]))
            identities[row.fixture_id].append((layer, datatype))
        structures.append(gds.GDSStructure(
            row.top,
            prefix=[_record(gds.BGNSTR, 1, b"\0" * 24),
                    _record(gds.STRNAME, 6, row.top.encode("ascii") + (b"\0" if len(row.top) % 2 else b""))],
            elements=elements, suffix=[_record(gds.ENDSTR)]))
    prefix = [
        _record(gds.HEADER, 2, _i16(600)),
        _record(gds.BGNLIB, 1, b"\0" * 24),
        _record(gds.LIBNAME, 6, b"pijl_drc_negative_gf180mcu_v4_b3.lib"),
        _record(gds.UNITS, 5, gds.encode_real8(0.001) + gds.encode_real8(1e-9)),
    ]
    lib = gds.GDSLibrary(prefix=prefix, structures=structures, suffix=[_record(gds.ENDLIB)])
    payloads = {}
    for row, structure in zip(rows, lib.structures):
        single = gds.GDSLibrary(prefix=prefix, structures=[structure],
                                suffix=[_record(gds.ENDLIB)])
        payloads[row.gds] = gds.dumps(single)
    manifest = {
        "schema": SCHEMA,
        "generator": "designs/drc_negative/gf180mcu_v4/generate_gf180mcu_v4_b3.py",
        "batch": "gf180mcu-v4",
        "append_only_of": "gf180mcu-v1+v2 (immutable)",
        "grid": {"dbu_per_um": 1000, "coordinate_unit": "nm", "integer_coordinates": True},
        "policy": {
            "one_intended_rule_per_fixture": True,
            "geometry_changes_require_new_version": True,
            "magic_style": "drc(full)",
            "magic_variant": "gf180mcuA",
            "acceptance": "pijl has exactly one violation of the named deck statement; Magic has exactly one violation of the named source reason",
            "evidence_only": True, "proctor_signoff": False,
        },
        "fixture_count": len(rows),
        "family_counts": {"gf180mcu": len(rows)},
        "fixtures": [{
            "fixture_id": row.fixture_id, "version": 4, "family": "gf180mcu",
            "top": row.top, "gds": row.gds,
            "gds_sha256": hashlib.sha256(payloads[row.gds]).hexdigest(),
            "rule": row.rule, "source_rule": row.source_rule,
            "description": row.description,
            "rectangles": [asdict(shape) for shape in row.rectangles],
            "gds_identities": identities[row.fixture_id],
        } for row in rows],
    }
    payloads["MANIFEST_GF180MCU_V4_B3.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    payloads["GF180MCU_V4_B3.gds"] = gds.dumps(lib)
    return payloads


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    failed = []
    for name, data in sorted(render().items()):
        path = HERE / name
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                failed.append(name)
        else:
            path.write_bytes(data)
    if failed:
        print("stale or missing: " + ", ".join(failed), file=sys.stderr)
        return 1
    print(json.dumps({"fixtures": len(fixtures()), "check": args.check}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
