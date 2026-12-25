#!/usr/bin/env python3
"""Generate four append-only IHP SG13G2 v2 fill-spacing negative controls.

This successor never reads or writes an earlier manifest, GDS, or evidence file.
Coordinates are integer nanometres.  Each standalone GDS contains only the
minimum geometry for one previously uncovered translated source rule.

Run from packages/pijl-silicon:
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
    python designs/drc_negative/ihp_sg13g2_v2/fillspacing/generate_ihp_sg13g2_v2_fillspacing.py --check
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

BATCH = "ihp-sg13g2-v2-fill-spacing"
MANIFEST_NAME = "MANIFEST_IHP_SG13G2_V2_FILLSPACING.json"
LAYERS = {
    "m2": (10, 0), "m2fill": (10, 22),
    "difffill": (1, 22), "poly": (5, 0), "polyfill": (5, 22),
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
        Fixture("IHP_AFIL_C_POLY_SPACING_V2_FILLSPACING", "AFil.c", "AFil.c",
                "Legal diffusion fill is 1000 nm from legal poly; minimum spacing is 1100 nm",
                (rect("difffill", 0, 0, 1000, 1000), rect("poly", 2000, 0, 3000, 1000))),
        Fixture("IHP_GFIL_D_POLY_SPACING_V2_FILLSPACING", "GFil.d", "GFil.d",
                "Legal poly fill is 1000 nm from legal poly; minimum spacing is 1100 nm",
                (rect("polyfill", 0, 0, 1000, 1000), rect("poly", 2000, 0, 3000, 1000))),
        Fixture("IHP_M2FIL_A1_WIDTH_V2_FILLSPACING", "MFil.a1#2", "MFil.a1",
                "Metal2 fill is 800 nm wide; minimum width is 1000 nm",
                (rect("m2fill", 0, 0, 800, 2000),)),
        Fixture("IHP_M2FIL_B_SPACING_V2_FILLSPACING", "MFil.b#2", "MFil.b",
                "Two legal Metal2 fill rectangles are 300 nm apart; minimum spacing is 420 nm",
                (rect("m2fill", 0, 0, 1000, 1000), rect("m2fill", 1300, 0, 2300, 1000))),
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
        record(gds.LIBNAME, 6, b"pijl_ihp_v2_fillspacing.lib"),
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
        "generator": "designs/drc_negative/ihp_sg13g2_v2/fillspacing/generate_ihp_sg13g2_v2_fillspacing.py",
        "batch": BATCH, "append_only_of": "ihp-sg13g2-v2-metal2-4",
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
