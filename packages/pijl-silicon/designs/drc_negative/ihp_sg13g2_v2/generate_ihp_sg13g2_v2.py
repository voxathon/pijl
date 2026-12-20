#!/usr/bin/env python3
"""Generate the append-only IHP SG13G2 version-two one-rule negative batch.

The immutable v1 bytes under designs/drc_negative/ and their MANIFEST.json are
never read or written here.  Coordinates are integer nanometres on a 1000
DBU/um grid.  Each fixture contains only the minimum context needed for its one
intended translated rule; no rule, engine, PDK or oracle setting is changed.

Run from packages/pijl-silicon:
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
    uv run --no-project --with numpy \
    python designs/drc_negative/ihp_sg13g2_v2/generate_ihp_sg13g2_v2.py --check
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
from pijl_silicon.io import gds  # noqa: E402
from pijl_silicon.pdk.layers import named_layers  # noqa: E402

SCHEMA = "pijl-silicon-drc-negative-manifest/1"
BATCH = "ihp-sg13g2-v2"
OUTPUTS = ("MANIFEST_IHP_SG13G2_V2.json", "IHP_SG13G2_V2.gds")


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
    """Version-two isolated controls; every rule is absent from v1."""
    return [
        Fixture("IHP_NBL_A_WIDTH_V2", "NBL.a", "NBL.a",
                "Deep N-well is 800 nm wide; minimum is 1000 nm; legal nwell encloses dnwell to avoid nmosi.d",
                (rect("dnwell", 0, 0, 800, 2000), rect("nwell", -620, -620, 1420, 2620))),
        Fixture("IHP_GAT_E_AREA_V2", "Gat.e", "Gat.e",
                "Poly is 200 x 300 nm (60000 nm^2); minimum area is 90000 nm^2; width-legal",
                (rect("poly", 0, 0, 200, 300),)),
        Fixture("IHP_M1_D_AREA_V2", "M1.d", "M1.d",
                "Metal1 is 300 x 290 nm (87000 nm^2); minimum area is 90000 nm^2; width-legal",
                (rect("m1", 0, 0, 300, 290),)),
        Fixture("IHP_M2_D_AREA_V2", "M2.d", "M2.d",
                "Metal2 is 300 x 400 nm (120000 nm^2); minimum area is 144000 nm^2; width-legal",
                (rect("m2", 0, 0, 300, 400),)),
        Fixture("IHP_M3_A_WIDTH_V2", "M3.a", "M3.a",
                "Metal3 is 180 nm wide; minimum is 200 nm",
                (rect("m3", 0, 0, 180, 2000),)),
        Fixture("IHP_M4_A_WIDTH_V2", "M4.a", "M4.a",
                "Metal4 is 180 nm wide; minimum is 200 nm",
                (rect("m4", 0, 0, 180, 2000),)),
        Fixture("IHP_NBL_B_SPACING_V2", "NBL.b", "NBL.b",
                "Legal deep N-wells are 1400 nm apart; minimum is 1500 nm; enclosing nwell avoids nmosi.d",
                (rect("dnwell", 0, 0, 2000, 2000), rect("dnwell", 3400, 0, 5400, 2000),
                 rect("nwell", -700, -700, 6100, 2700))),
        Fixture("IHP_M5_A_WIDTH_V2", "M5.a", "M5.a",
                "Metal5 is 180 nm wide; minimum is 200 nm",
                (rect("m5", 0, 0, 180, 2000),)),
        Fixture("IHP_M3_D_AREA_V2", "M3.d", "M3.d",
                "Metal3 is 300 x 400 nm (120000 nm^2); minimum area is 144000 nm^2; width-legal",
                (rect("m3", 0, 0, 300, 400),)),
        Fixture("IHP_M4_D_AREA_V2", "M4.d", "M4.d",
                "Metal4 is 300 x 400 nm (120000 nm^2); minimum area is 144000 nm^2; width-legal",
                (rect("m4", 0, 0, 300, 400),)),
        Fixture("IHP_M5_D_AREA_V2", "M5.d", "M5.d",
                "Metal5 is 300 x 400 nm (120000 nm^2); minimum area is 144000 nm^2; width-legal",
                (rect("m5", 0, 0, 300, 400),)),
        Fixture("IHP_TM1_A_WIDTH_V2", "TM1.a", "TM1.a",
                "Top metal1 is 1600 nm wide; minimum is 1640 nm",
                (rect("m6", 0, 0, 1600, 5000),)),
        Fixture("IHP_TM2_A_WIDTH_V2", "TM2.a", "TM2.a",
                "Top metal2 is 1600 nm wide; minimum is 2000 nm",
                (rect("m7", 0, 0, 1600, 5000),)),
        # Batch 3: PWell block source rules (GDS PWELLBLK 46/21).
        Fixture("IHP_PWB_A_WIDTH_V2", "PWB.a", "PWB.a",
                "PWell block is 500 nm wide; minimum is 620 nm",
                (rect("pblock", 0, 0, 500, 5000),)),
        Fixture("IHP_PWB_A_SPACING_V2", "PWB.a#2", "PWB.a",
                "Two legal PWell blocks are 500 nm apart; minimum spacing is 620 nm",
                (rect("pblock", 0, 0, 1000, 1000), rect("pblock", 1500, 0, 2500, 1000))),
        # Batch 4: Metal1 fill, source MET1FILL GDS 8/22.
        Fixture("IHP_MFIL_A1_WIDTH_V2", "MFil.a1", "MFil.a1",
                "Metal1 fill is 800 nm wide; minimum is 1000 nm",
                (rect("m1fill", 0, 0, 800, 3000),)),
        Fixture("IHP_MFIL_B_SPACING_V2", "MFil.b", "MFil.b",
                "Two legal Metal1 fill rectangles are 300 nm apart; minimum spacing is 420 nm",
                (rect("m1fill", 0, 0, 1000, 1000), rect("m1fill", 1300, 0, 2300, 1000))),
        Fixture("IHP_MFIL_C_SPACING_V2", "MFil.c", "MFil.c",
                "Metal1 fill is 300 nm from Metal1; minimum spacing is 420 nm",
                (rect("m1fill", 0, 0, 1000, 1000), rect("m1", 1300, 0, 3000, 1000))),
        # Batch 5: poly and diffusion fill, source POLYFILL 5/22 and DIFFFILL 1/22.
        Fixture("IHP_GFIL_B_WIDTH_V2", "GFil.b", "GFil.b",
                "Poly fill is 500 nm wide; minimum is 700 nm",
                (rect("polyfill", 0, 0, 500, 3000),)),
        Fixture("IHP_GFIL_C_SPACING_V2", "GFil.c", "GFil.c",
                "Two legal poly fill rectangles are 600 nm apart; minimum spacing is 800 nm",
                (rect("polyfill", 0, 0, 1000, 1000), rect("polyfill", 1600, 0, 2600, 1000))),
        Fixture("IHP_AFIL_A1_WIDTH_V2", "AFil.a1", "AFil.a1",
                "Diffusion fill is 800 nm wide; minimum is 1000 nm",
                (rect("difffill", 0, 0, 800, 3000),)),
        Fixture("IHP_AFIL_B_SPACING_V2", "AFil.b", "AFil.b",
                "Two legal diffusion fill rectangles are 300 nm apart; minimum spacing is 420 nm",
                (rect("difffill", 0, 0, 1000, 1000), rect("difffill", 1300, 0, 2300, 1000))),
    ]


def _record(kind: int, dtype: int = 0, payload: bytes = b"") -> gds.GDSRecord:
    return gds.GDSRecord(kind, dtype, payload)


def _i16(value: int) -> bytes:
    return struct.pack(">h", value)


def _i32_points(points) -> bytes:
    return b"".join(struct.pack(">ii", x, y) for x, y in points)


def render() -> dict[str, bytes]:
    rows = fixtures()
    ids = [row.fixture_id for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate fixture ID")
    layer_map = dict(named_layers("ihp-sg13g2"))
    # Fixture-local source layer; production PDK mappings are unchanged.
    layer_map["pblock"] = (46, 21)  # Magic calma PWELLBLK
    for name, layer in (("difffill", 1), ("polyfill", 5),
                        ("m1fill", 8), ("m2fill", 10), ("m3fill", 30),
                        ("m4fill", 50), ("m5fill", 67)):
        layer_map[name] = (layer, 22)
    structures = []
    identities: dict[str, list[tuple[int, int]]] = {}
    for row in rows:
        elements = []
        identities[row.fixture_id] = []
        for shape in row.rectangles:
            try:
                layer, datatype = layer_map[shape.layer]
            except KeyError as exc:
                raise ValueError(f"{row.fixture_id}: unmapped source layer {shape.layer}") from exc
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
        _record(gds.LIBNAME, 6, b"pijl_drc_negative_ihp_sg13g2_v2.lib"),
        _record(gds.UNITS, 5, gds.encode_real8(0.001) + gds.encode_real8(1e-9)),
    ]
    lib = gds.GDSLibrary(prefix=prefix, structures=structures, suffix=[_record(gds.ENDLIB)])
    payloads: dict[str, bytes] = {}
    for row, structure in zip(rows, lib.structures):
        single = gds.GDSLibrary(prefix=list(prefix), structures=[structure],
                                suffix=[_record(gds.ENDLIB)])
        payloads[row.gds] = gds.dumps(single)
    manifest = {
        "schema": SCHEMA,
        "generator": "designs/drc_negative/ihp_sg13g2_v2/generate_ihp_sg13g2_v2.py",
        "batch": BATCH,
        "append_only_of": "ihp-sg13g2-v1",
        "grid": {"dbu_per_um": 1000, "coordinate_unit": "nm", "integer_coordinates": True},
        "policy": {
            "one_intended_rule_per_fixture": True,
            "geometry_changes_require_new_version": True,
            "magic_style": "drc(full)",
            "magic_variant": "ihp-sg13g2",
            "acceptance": "pijl has exactly one violation of the named deck statement; Magic has exactly one violation of the named source reason; exact boxes agree",
            "evidence_only": True,
            "proctor_signoff": False,
        },
        "fixture_count": len(rows),
        "family_counts": {"ihp-sg13g2": len(rows)},
        "fixtures": [{
            "fixture_id": row.fixture_id,
            "version": 2,
            "family": "ihp-sg13g2",
            "top": row.top,
            "gds": row.gds,
            "gds_sha256": hashlib.sha256(payloads[row.gds]).hexdigest(),
            "rule": row.rule,
            "source_rule": row.source_rule,
            "description": row.description,
            "rectangles": [asdict(shape) for shape in row.rectangles],
            "gds_identities": identities[row.fixture_id],
        } for row in rows],
    }
    payloads["MANIFEST_IHP_SG13G2_V2.json"] = (
        json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    payloads["IHP_SG13G2_V2.gds"] = gds.dumps(lib)
    return payloads


def main(argv: list[str] | None = None) -> int:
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
        print("stale or missing deterministic outputs: " + ", ".join(failed), file=sys.stderr)
        return 1
    print(json.dumps({"batch": BATCH, "fixtures": len(fixtures()), "check": args.check},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
