#!/usr/bin/env python3
"""Generate four append-only IHP SG13G2 v2 metal3-5-fill negative controls.

This successor never reads or writes an earlier manifest, GDS, or evidence file.
Coordinates are integer nanometres.  Each standalone GDS contains only the
minimum geometry for one previously uncovered translated source rule.

Run from packages/pijl-silicon:
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
    python designs/drc_negative/ihp_sg13g2_v2/metal3_5fill/generate_ihp_sg13g2_v2_metal3_5fill.py --check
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
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "src"))
from pijl_silicon.io import gds  # noqa: E402

BATCH = "ihp-sg13g2-v2-metal3-5-fill"
MANIFEST_NAME = "MANIFEST_IHP_SG13G2_V2_METAL3_5FILL.json"
LAYERS = {
    "m3": (30, 0), "m3fill": (30, 22),
    "m4": (50, 0), "m4fill": (50, 22),
    "m5": (67, 0), "m5fill": (67, 22),
}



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
    def top(self) -> str:
        return self.fixture_id.lower()

    @property
    def gds(self) -> str:
        return self.top + ".gds"



def rect(layer: str, x0: int, y0: int, x1: int, y1: int) -> Rectangle:
    if not (x1 > x0 and y1 > y0):
        raise ValueError(f"empty rectangle: {layer} {(x0, y0, x1, y1)}")
    return Rectangle(layer, (x0, y0, x1, y1))


def fixtures() -> list[Fixture]:
    return [
        Fixture("IHP_M3FIL_A1_WIDTH_V2_METAL3_5FILL", "MFil.a1#3", "MFil.a1",
                "Metal3 fill is 800 nm wide; minimum width is 1000 nm",
                (rect("m3fill", 0, 0, 800, 2000),)),
        Fixture("IHP_M3FIL_B_SPACING_V2_METAL3_5FILL", "MFil.b#3", "MFil.b",
                "Two legal Metal3 fill rectangles are 300 nm apart; minimum spacing is 420 nm",
                (rect("m3fill", 0, 0, 1000, 1000), rect("m3fill", 1300, 0, 2300, 1000))),
        Fixture("IHP_M3FIL_C_SPACING_V2_METAL3_5FILL", "MFil.c#3", "MFil.c",
                "Legal Metal3 fill is 300 nm from legal Metal3; minimum spacing is 420 nm",
                (rect("m3fill", 0, 0, 1000, 1000), rect("m3", 1300, 0, 3000, 1000))),
        Fixture("IHP_M4FIL_A1_WIDTH_V2_METAL3_5FILL", "MFil.a1#4", "MFil.a1",
                "Metal4 fill is 800 nm wide; minimum width is 1000 nm",
                (rect("m4fill", 0, 0, 800, 2000),)),
        Fixture("IHP_M4FIL_B_SPACING_V2_METAL3_5FILL", "MFil.b#4", "MFil.b",
                "Two legal Metal4 fill rectangles are 300 nm apart; minimum spacing is 420 nm",
                (rect("m4fill", 0, 0, 1000, 1000), rect("m4fill", 1300, 0, 2300, 1000))),
        Fixture("IHP_M4FIL_C_SPACING_V2_METAL3_5FILL", "MFil.c#4", "MFil.c",
                "Legal Metal4 fill is 300 nm from legal Metal4; minimum spacing is 420 nm",
                (rect("m4fill", 0, 0, 1000, 1000), rect("m4", 1300, 0, 3000, 1000))),
        Fixture("IHP_M5FIL_A1_WIDTH_V2_METAL3_5FILL", "MFil.a1#5", "MFil.a1",
                "Metal5 fill is 800 nm wide; minimum width is 1000 nm",
                (rect("m5fill", 0, 0, 800, 2000),)),
        Fixture("IHP_M5FIL_B_SPACING_V2_METAL3_5FILL", "MFil.b#5", "MFil.b",
                "Two legal Metal5 fill rectangles are 300 nm apart; minimum spacing is 420 nm",
                (rect("m5fill", 0, 0, 1000, 1000), rect("m5fill", 1300, 0, 2300, 1000))),
    ]


def record(kind: int, dtype: int = 0, payload: bytes = b"") -> gds.GDSRecord:
    return gds.GDSRecord(kind, dtype, payload)


def i16(value: int) -> bytes:
    return struct.pack(">h", value)


def points(shape: Rectangle) -> bytes:
    x0, y0, x1, y1 = shape.box_nm
    return b"".join(struct.pack(">ii", x, y) for x, y in
                    ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)))


def render() -> dict[str, bytes]:
    rows = fixtures()
    if len({row.fixture_id for row in rows}) != len(rows):
        raise ValueError("duplicate fixture ID")
    if len({row.rule for row in rows}) != len(rows):
        raise ValueError("successor controls must cover distinct source rules")
    prefix = [
        record(gds.HEADER, 2, i16(600)),
        record(gds.BGNLIB, 1, b"\0" * 24),
        record(gds.LIBNAME, 6, b"pijl_ihp_v2_metal3_5fill.lib"),
        record(gds.UNITS, 5, gds.encode_real8(0.001) + gds.encode_real8(1e-9)),
    ]
    payloads: dict[str, bytes] = {}
    manifest_rows = []
    for row in rows:
        elements = []
        identities = []
        for shape in row.rectangles:
            layer, datatype = LAYERS[shape.layer]
            elements.append(gds.GDSElement([
                record(gds.BOUNDARY), record(gds.LAYER, 2, i16(layer)),
                record(gds.DATATYPE, 2, i16(datatype)), record(gds.XY, 3, points(shape)),
                record(gds.ENDEL),
            ]))
            identities.append([layer, datatype])
        structure = gds.GDSStructure(
            row.top,
            prefix=[record(gds.BGNSTR, 1, b"\0" * 24),
                    record(gds.STRNAME, 6, row.top.encode("ascii") + (b"\0" if len(row.top) % 2 else b""))],
            elements=elements, suffix=[record(gds.ENDSTR)])
        payload = gds.dumps(gds.GDSLibrary(prefix=list(prefix), structures=[structure],
                                          suffix=[record(gds.ENDLIB)]))
        payloads[row.gds] = payload
        manifest_rows.append({
            "fixture_id": row.fixture_id, "version": 2, "family": "ihp-sg13g2",
            "top": row.top, "gds": row.gds,
            "gds_sha256": hashlib.sha256(payload).hexdigest(),
            "rule": row.rule, "source_rule": row.source_rule,
            "description": row.description,
            "rectangles": [asdict(shape) for shape in row.rectangles],
            "gds_identities": identities,
        })
    manifest = {
        "schema": "pijl-silicon-drc-negative-manifest/1",
        "generator": "designs/drc_negative/ihp_sg13g2_v2/metal3_5fill/generate_ihp_sg13g2_v2_metal3_5fill.py",
        "batch": BATCH, "append_only_of": "ihp-sg13g2-v2-fill-spacing",
        "grid": {"dbu_per_um": 1000, "coordinate_unit": "nm", "integer_coordinates": True},
        "policy": {
            "one_intended_rule_per_fixture": True,
            "geometry_changes_require_new_version": True,
            "magic_style": "drc(full)", "magic_variant": "ihp-sg13g2",
            "acceptance": "fresh pijl and fresh Magic have exactly the same nonzero source-rule records and integer-nm boxes, and no other rule class",
            "magic_observation": "fresh sequential bounded Magic slot 2",
            "evidence_only": True, "proctor_signoff": False,
        },
        "fixture_count": len(rows), "family_counts": {"ihp-sg13g2": len(rows)},
        "fixtures": manifest_rows,
    }
    payloads[MANIFEST_NAME] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    return payloads


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify bytes without writing")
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
        print("stale or missing deterministic outputs: " + ", ".join(failed), file=sys.stderr)
        return 1
    print(json.dumps({"batch": BATCH, "fixtures": len(fixtures()), "check": args.check}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
