#!/usr/bin/env python3
"""Generate the append-only GF180 version-two one-rule negative batch.

The immutable v1 bytes and MANIFEST.json are never read or written here.
Coordinates are integer nanometres on a 1000 DBU/um grid.  This script adds
the installed NPLUS raw-GDS identity (32,0) only for writing its own fixtures.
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
OUTPUTS = ("MANIFEST_GF180MCU_V2.json", "GF180MCU_V2.gds")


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
        Fixture("GF180_DF_1A_LV_WIDTH_V2", "DF.1a_lv", "DF.1a",
                "Low-voltage N-plus diffusion is 200 nm wide; minimum is 220 nm; area-legal",
                (rect("comp", 0, 0, 200, 1200), rect("NPLUS", 0, 0, 200, 1200))),
        Fixture("GF180_DF_9_LV_AREA_V2", "DF.9_lv", "DF.9",
                "Low-voltage N-plus diffusion area is 180000 nm^2; minimum is 202500 nm^2; width-legal",
                (rect("comp", 0, 0, 300, 600), rect("NPLUS", 0, 0, 300, 600))),
        Fixture("GF180_DN_1_WIDTH_V2", "DN.1", "DN.1",
                "Deep N-well is 1600 nm wide; minimum is 1700 nm; area-legal",
                (rect("dnwell", 0, 0, 1600, 3000),)),
        Fixture("GF180_DN_2A_SPACING_V2", "DN.2a", "DN.2a",
                "Two legal deep N-wells have 2400 nm spacing; minimum is 2500 nm",
                (rect("dnwell", 0, 0, 3000, 3000), rect("dnwell", 5400, 0, 8400, 3000))),
        Fixture("GF180_M1_3_AREA_V2", "M1.4", "M1.3",
                "Metal1 shape is 300 x 300 nm; minimum area is 144400 nm^2; width-legal",
                (rect("m1", 0, 0, 300, 300),)),
        Fixture("GF180_M2_3_AREA_V2", "M2.4", "M2.3",
                "Metal2 shape is 300 x 300 nm; minimum area is 144400 nm^2; width-legal",
                (rect("m2", 0, 0, 300, 300),)),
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
        _record(gds.LIBNAME, 6, b"pijl_drc_negative_gf180mcu_v2.lib"),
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
        "generator": "designs/drc_negative/generate_gf180mcu_v2.py",
        "batch": "gf180mcu-v2",
        "append_only_of": "gf180mcu-v1",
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
            "fixture_id": row.fixture_id, "version": 2, "family": "gf180mcu",
            "top": row.top, "gds": row.gds,
            "gds_sha256": hashlib.sha256(payloads[row.gds]).hexdigest(),
            "rule": row.rule, "source_rule": row.source_rule,
            "description": row.description,
            "rectangles": [asdict(shape) for shape in row.rectangles],
            "gds_identities": identities[row.fixture_id],
        } for row in rows],
    }
    payloads["MANIFEST_GF180MCU_V2.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    payloads["GF180MCU_V2.gds"] = gds.dumps(lib)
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
