#!/usr/bin/env python3
"""Generate the append-only IHP SG13G2 M1.b negative successor batch.

This preserves the exact geometry of the passing injected-M1.b control in
``tests/test_drc_ihp.py``.  The installed, read-only PDK GDS is the source;
only the two established Metal1 rectangles are appended to sg13g2_inv_1.
No existing manifest, fixture, or evidence file is read or written.

Run from packages/pijl-silicon:
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
    python designs/drc_negative/ihp_sg13g2_v2/m1b/generate_ihp_sg13g2_v2_m1b.py --check
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "src"))
from pijl_silicon.io import gds  # noqa: E402
from pijl_silicon.pdk import load  # noqa: E402

SCHEMA = "pijl-silicon-drc-negative-manifest/1"
BATCH = "ihp-sg13g2-v2-m1b"
FIXTURE_ID = "IHP_M1_B_SPACING_V2_M1B"
TOP = "sg13g2_inv_1"
GDS_NAME = "ihp_m1_b_spacing_v2_m1b.gds"
MANIFEST_NAME = "MANIFEST_IHP_SG13G2_V2_M1B.json"
INJECTED = (
    (1300, 1400, 1600, 1750),
    (1300, 1850, 1600, 2200),
)


def _boundary(layer: int, datatype: int, box: tuple[int, int, int, int]) -> gds.GDSElement:
    x0, y0, x1, y1 = box
    points = ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))
    return gds.GDSElement([
        gds.GDSRecord(gds.BOUNDARY, 0),
        gds.GDSRecord(gds.LAYER, 2, int(layer).to_bytes(2, "big")),
        gds.GDSRecord(gds.DATATYPE, 2, int(datatype).to_bytes(2, "big")),
        gds.GDSRecord(gds.XY, 3, b"".join(
            int(value).to_bytes(4, "big", signed=True)
            for point in points for value in point)),
        gds.GDSRecord(gds.ENDEL, 0),
    ])


def render() -> dict[str, bytes]:
    pdk = load("ihp-sg13g2", root=Path("/opt/pdks"))
    source = gds.read(pdk.cell_gds_path)
    if source.units != (0.001, 1e-09):
        raise ValueError("the established control requires one-nanometre database units")
    structure = copy.deepcopy(source.structure(TOP))
    original_elements = len(structure.elements)
    structure.elements.extend(_boundary(8, 0, box) for box in INJECTED)
    injected = gds.GDSLibrary(
        prefix=copy.deepcopy(source.prefix), structures=[structure],
        suffix=copy.deepcopy(source.suffix), padding=source.padding)
    payload = gds.dumps(injected)
    manifest = {
        "schema": SCHEMA,
        "generator": "designs/drc_negative/ihp_sg13g2_v2/m1b/generate_ihp_sg13g2_v2_m1b.py",
        "batch": BATCH,
        "append_only_of": "ihp-sg13g2-v2",
        "grid": {"dbu_per_um": 1000, "coordinate_unit": "nm", "integer_coordinates": True},
        "policy": {
            "one_intended_rule_per_fixture": True,
            "geometry_changes_require_new_version": True,
            "magic_style": "drc(full)",
            "magic_variant": "ihp-sg13g2",
            "acceptance": "fresh pijl has exactly two M1.b records and no other rule class; the immutable established Magic observation has exactly the same two source-rule records and integer-nm boxes",
            "magic_observation": "reused established outside-proctor observation; no Magic launch",
            "evidence_only": True,
            "proctor_signoff": False,
        },
        "fixture_count": 1,
        "family_counts": {"ihp-sg13g2": 1},
        "fixtures": [{
            "fixture_id": FIXTURE_ID,
            "version": 2,
            "family": "ihp-sg13g2",
            "top": TOP,
            "gds": GDS_NAME,
            "gds_sha256": hashlib.sha256(payload).hexdigest(),
            "rule": "M1.b",
            "source_rule": "M1.b",
            "description": "Established inv_1 control with two legal 300 x 350 nm Metal1 rectangles at a 100 nm gap; minimum spacing is 180 nm; exactly two edge-region M1.b records",
            "rectangles": [{"layer": "m1", "box_nm": list(box)} for box in INJECTED],
            "gds_identities": [[8, 0], [8, 0]],
            "source_control": "tests/test_drc_ihp.py::test_injected_metal1_spacing_matches_proctor_exact_boxes",
            "source_cell_gds": "libs.ref/sg13g2_stdcell/gds/sg13g2_stdcell.gds",
            "source_cell_gds_sha256": hashlib.sha256(pdk.cell_gds_path.read_bytes()).hexdigest(),
            "source_structure_element_count": original_elements,
            "magic_observation_id": "proctor-bite-a-ihp-spacing-193079ad9c",
        }],
    }
    return {
        GDS_NAME: payload,
        MANIFEST_NAME: (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    }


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
    print(json.dumps({"batch": BATCH, "fixtures": 1, "check": args.check}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
