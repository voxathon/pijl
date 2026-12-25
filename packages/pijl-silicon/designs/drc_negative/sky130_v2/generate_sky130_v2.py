#!/usr/bin/env python3
"""Deterministic append-only sky130 version-two one-rule negative fixtures.

Existing v1 fixtures and MANIFEST.json are never read or written here.  Every
fixture is an integer-nanometre GDS on a 1000 DBU/um grid.  The committed
manifest binds each fixture to exactly one translated pijl rule and its one
Magic source reason.  Geometry changes require a new versioned path.

Run from packages/pijl-silicon:
  PYTHONPATH=src python designs/drc_negative/sky130_v2/generate_sky130_v2.py --check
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
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
from pijl_silicon.io import gds
from pijl_silicon.pdk.layers import named_layers

SCHEMA = "pijl-silicon-drc-negative-manifest/1"
BATCH = "sky130-v2"
OUTPUTS = ("MANIFEST_SKY130_V2.json", "SKY130_V2.gds")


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


# GDS identities absent from the core named_layers subset but present in the
# installed sky130A GDS input deck.  These are used only for the new rules that
# require MiM-cap or diffusion-implant source layers.
EXTRA_IDENTITIES = {
    "capm": (89, 44),    # CAPM / MiM capacitor marker
    "nsdm": (93, 44),    # N+ implant
    "psdm": (94, 20),    # P+ implant
    "rdl": (74, 20),     # RDL metal
}


def rect(layer: str, x0: int, y0: int, x1: int, y1: int) -> Rectangle:
    if not (x1 > x0 and y1 > y0):
        raise ValueError("empty rectangle")
    return Rectangle(layer, (x0, y0, x1, y1))


def _ntap(x: int, y: int, w: int = 420, h: int = 420) -> tuple[Rectangle, ...]:
    """Metal-connected N+ tap, DRC-clean except for the surrounding N-well."""
    cx = x + (w - 170) // 2
    cy = y + (h - 170) // 2
    return (
        rect("diff", x, y, x + w, y + h),
        rect("nsdm", x, y, x + w, y + h),
        rect("licon", cx, cy, cx + 170, cy + 170),
        rect("li1", x, y, x + w, y + h),
        rect("mcon", cx, cy, cx + 170, cy + 170),
        rect("m1", x, y, x + w, y + h),
    )


def _ptap(x: int, y: int) -> tuple[Rectangle, ...]:
    """Legal metal-connected substrate P-tap (TAP, not P-active DIFF)."""
    return (
        rect("tap", x, y, x + 420, y + 420),
        rect("psdm", x, y, x + 420, y + 420),
        rect("licon", x + 125, y + 125, x + 295, y + 295),
        rect("li1", x, y, x + 420, y + 420),
        rect("mcon", x + 125, y + 125, x + 295, y + 295),
        rect("m1", x, y, x + 420, y + 420),
    )


def fixtures() -> list[Fixture]:
    """Previously uncovered isolated core-layer controls."""
    return [
        Fixture("SKY130_MET1_2_SPACING_V2", "met1.2", "met1.2",
                "Two area-legal Metal1 shapes have 120 nm spacing; minimum is 140 nm",
                (rect("m1", 0, 0, 300, 1000), rect("m1", 420, 0, 720, 1000))),
        Fixture("SKY130_MET1_6_AREA_V2", "met1.6", "met1.6",
                "Metal1 shape is 200 x 200 nm and width-legal; minimum area is 83000 nm^2",
                (rect("m1", 0, 0, 200, 200),)),
        Fixture("SKY130_MET2_2_SPACING_V2", "met2.2", "met2.2",
                "Two area-legal Metal2 shapes have 120 nm spacing; minimum is 140 nm",
                (rect("m2", 0, 0, 300, 1000), rect("m2", 420, 0, 720, 1000))),
        Fixture("SKY130_MET2_6_AREA_V2", "met2.6", "met2.6",
                "Metal2 shape is 200 x 200 nm and width-legal; minimum area is 67600 nm^2",
                (rect("m2", 0, 0, 200, 200),)),
        Fixture("SKY130_MET3_1_WIDTH_V2", "met3.1", "met3.1",
                "Metal3 is 280 nm wide and area-legal; minimum width is 300 nm",
                (rect("m3", 0, 0, 280, 2000),)),
        Fixture("SKY130_MET3_2_SPACING_V2", "met3.2", "met3.2",
                "Two area-legal Metal3 shapes have 280 nm spacing; minimum is 300 nm",
                (rect("m3", 0, 0, 600, 1000), rect("m3", 880, 0, 1480, 1000))),
        Fixture("SKY130_MET3_6_AREA_V2", "met3.6", "met3.6",
                "Metal3 shape is 300 x 300 nm and width-legal; minimum area is 240000 nm^2",
                (rect("m3", 0, 0, 300, 300),)),
        Fixture("SKY130_MET4_1_WIDTH_V2", "met4.1", "met4.1",
                "Metal4 is 280 nm wide and area-legal; minimum width is 300 nm",
                (rect("m4", 0, 0, 280, 2000),)),
        Fixture("SKY130_MET4_2_SPACING_V2", "met4.2", "met4.2",
                "Two area-legal Metal4 shapes have 280 nm spacing; minimum is 300 nm",
                (rect("m4", 0, 0, 600, 1000), rect("m4", 880, 0, 1480, 1000))),
        Fixture("SKY130_MET4_4A_AREA_V2", "met4.4a", "met4.4a",
                "Metal4 shape is 300 x 300 nm and width-legal; minimum area is 240000 nm^2",
                (rect("m4", 0, 0, 300, 300),)),
        Fixture("SKY130_MET5_1_WIDTH_V2", "met5.1", "met5.1",
                "Metal5 is 1500 nm wide and area-legal; minimum width is 1600 nm",
                (rect("m5", 0, 0, 1500, 5000),)),
        Fixture("SKY130_MET5_2_SPACING_V2", "met5.2", "met5.2",
                "Two area-legal Metal5 shapes have 1500 nm spacing; minimum is 1600 nm",
                (rect("m5", 0, 0, 3000, 5000), rect("m5", 4500, 0, 7500, 5000))),
        Fixture("SKY130_MET5_4_AREA_V2", "met5.4", "met5.4",
                "Metal5 is 1800 x 1800 nm and width-legal; minimum area is 4000000 nm^2",
                (rect("m5", 0, 0, 1800, 1800),)),
        Fixture("SKY130_LI_3_SPACING_V2", "li.3", "li.3",
                "Two local interconnect shapes have 150 nm spacing; minimum is 170 nm",
                (rect("li1", 0, 0, 500, 200), rect("li1", 650, 0, 1150, 200))),
        Fixture("SKY130_DNWELL_2_WIDTH_V2", "dnwell.2", "dnwell.2",
                "Deep N-well with N-well overlap and tap is 2000 nm wide; minimum is 3000 nm",
                (rect("dnwell", 400, 400, 2400, 4400),
                 rect("nwell", 0, 0, 2800, 4800)) + _ntap(1190, 2200)),
        Fixture("SKY130_DNWELL_3_SPACING_V2", "dnwell.3", "dnwell.3",
                "Two tapped Deep N-wells have 5500 nm spacing; minimum is 6300 nm",
                (rect("dnwell", 400, 400, 4400, 4400),
                 rect("nwell", 0, 0, 4800, 4800)) + _ntap(1990, 2200)
                + (rect("dnwell", 9900, 400, 13900, 4400),
                   rect("nwell", 9500, 0, 14300, 4800)) + _ntap(11490, 2200)),
        Fixture("SKY130_NWELL_1_WIDTH_V2", "nwell.1", "nwell.1",
                "N-well with a metal-connected N+ tap is 800 nm wide; minimum is 840 nm",
                (rect("nwell", 0, 0, 800, 3000),) + _ntap(200, 500)),
        Fixture("SKY130_NWELL_2A_SPACING_V2", "nwell.2a", "nwell.2a",
                "Two N-wells with metal-connected N+ taps have 1000 nm spacing; minimum is 1270 nm",
                (rect("nwell", 0, 0, 2000, 3000),) + _ntap(300, 500)
                + (rect("nwell", 3000, 0, 5000, 3000),) + _ntap(3300, 500)),
        Fixture("SKY130_CAPM_1_WIDTH_V2", "capm.1", "capm.1",
                "MiM capacitor marker is 900 nm wide with legal Metal3 surround; minimum width is 1000 nm",
                (rect("m3", 0, 0, 1180, 4280),
                 rect("capm", 140, 140, 1040, 4140))),
        Fixture("SKY130_RDL_1_WIDTH_V2", "rdl.1", "rdl.1",
                "RDL metal is 9000 nm wide; minimum width is 10000 nm",
                (rect("rdl", 0, 0, 9000, 20000),)),
        Fixture("SKY130_RDL_2_SPACING_V2", "rdl.2", "rdl.2",
                "Two RDL metal shapes have 9000 nm spacing; minimum is 10000 nm",
                (rect("rdl", 0, 0, 10000, 20000),
                 rect("rdl", 19000, 0, 29000, 20000))),
        Fixture("SKY130_DIFF_TAP_3_SPACING_V2", "diff/tap.3", "diff/tap.3",
                "Two LV N-diffusion shapes have 200 nm spacing; minimum is 270 nm",
                (rect("diff", 0, 0, 1000, 1000), rect("nsdm", 0, 0, 1000, 1000),
                 rect("diff", 1200, 0, 2200, 1000), rect("nsdm", 1200, 0, 2200, 1000))
                + _ptap(3000, 0)),
        Fixture("SKY130_NSD_10B_AREA_V2", "nsd.10b", "nsd.10b",
                "N-tap is 350 x 200 nm and width-legal; minimum area is 70110 nm^2",
                (rect("nwell", 0, 0, 3000, 3000),
                 rect("tap", 200, 200, 550, 400), rect("nsdm", 200, 200, 550, 400))
                + _ntap(2000, 2000)),
        Fixture("SKY130_PSD_10B_AREA_V2", "psd.10b", "psd.10b",
                "P-tap is 350 x 200 nm and width-legal; minimum area is 70110 nm^2",
                (rect("tap", 0, 0, 350, 200), rect("psdm", 0, 0, 350, 200))),
    ]


def _record(kind: int, dtype: int = 0, payload: bytes = b"") -> gds.GDSRecord:
    return gds.GDSRecord(kind, dtype, payload)


def _i16(value: int) -> bytes:
    return struct.pack(">h", value)


def _i32_points(points) -> bytes:
    return b"".join(struct.pack(">ii", x, y) for x, y in points)


def render() -> dict[str, bytes]:
    rows = fixtures()
    if len(rows) != len({row.fixture_id for row in rows}):
        raise ValueError("duplicate fixture ID")
    layer_map = named_layers("sky130")
    structures = []
    identities = {}
    for row in rows:
        elements = []
        identities[row.fixture_id] = []
        for shape in row.rectangles:
            try:
                layer, datatype = layer_map[shape.layer]
            except KeyError:
                try:
                    layer, datatype = EXTRA_IDENTITIES[shape.layer]
                except KeyError as exc:
                    raise ValueError(f"unmapped source layer {shape.layer}") from exc
            x0, y0, x1, y1 = shape.box_nm
            points = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
            elements.append(gds.GDSElement([
                _record(gds.BOUNDARY),
                _record(gds.LAYER, 2, _i16(layer)),
                _record(gds.DATATYPE, 2, _i16(datatype)),
                _record(gds.XY, 3, _i32_points(points)),
                _record(gds.ENDEL),
            ]))
            identities[row.fixture_id].append((layer, datatype))
        structures.append(gds.GDSStructure(
            row.top,
            prefix=[_record(gds.BGNSTR, 1, b"\0" * 24),
                    _record(gds.STRNAME, 6, row.top.encode("ascii") +
                            (b"\0" if len(row.top) % 2 else b""))],
            elements=elements, suffix=[_record(gds.ENDSTR)]))
    prefix = [
        _record(gds.HEADER, 2, _i16(600)),
        _record(gds.BGNLIB, 1, b"\0" * 24),
        _record(gds.LIBNAME, 6, b"pijl_drc_negative_sky130_v2.lib"),
        _record(gds.UNITS, 5, gds.encode_real8(0.001) + gds.encode_real8(1e-9)),
    ]
    lib = gds.GDSLibrary(prefix=prefix, structures=structures,
                         suffix=[_record(gds.ENDLIB)])
    payloads: dict[str, bytes] = {}
    for row, structure in zip(rows, lib.structures):
        single = gds.GDSLibrary(prefix=prefix, structures=[structure],
                                suffix=[_record(gds.ENDLIB)])
        payloads[row.gds] = gds.dumps(single)
    manifest = {
        "schema": SCHEMA,
        "generator": "designs/drc_negative/sky130_v2/generate_sky130_v2.py",
        "batch": BATCH,
        "append_only_of": "sky130-v1",
        "grid": {"dbu_per_um": 1000, "coordinate_unit": "nm",
                 "integer_coordinates": True},
        "policy": {
            "one_intended_rule_per_fixture": True,
            "geometry_changes_require_new_version": True,
            "magic_style": "drc(full)",
            "magic_variant": "sky130A",
            "acceptance": "pijl has exactly one violation of the named deck statement; Magic has exactly one violation of the named source reason with the same box",
            "evidence_only": True,
            "proctor_signoff": False,
        },
        "fixture_count": len(rows),
        "family_counts": {"sky130": len(rows)},
        "fixtures": [{
            "fixture_id": row.fixture_id, "version": 2, "family": "sky130",
            "top": row.top, "gds": row.gds,
            "gds_sha256": hashlib.sha256(payloads[row.gds]).hexdigest(),
            "rule": row.rule, "source_rule": row.source_rule,
            "description": row.description,
            "rectangles": [asdict(shape) for shape in row.rectangles],
            "gds_identities": identities[row.fixture_id],
        } for row in rows],
    }
    payloads["MANIFEST_SKY130_V2.json"] = (
        json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    payloads["SKY130_V2.gds"] = gds.dumps(lib)
    return payloads


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="fail if committed bytes differ; never write")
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
    print(json.dumps({"batch": BATCH, "fixtures": len(fixtures()),
                      "check": args.check}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
