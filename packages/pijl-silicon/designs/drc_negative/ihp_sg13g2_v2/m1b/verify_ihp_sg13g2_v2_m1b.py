#!/usr/bin/env python3
"""Verify the IHP v2 M1.b fixture against the established Magic observation.

No Magic process is launched.  The observation is verbatim in swarm/chatter
commit 193079ad9cbfd0c13552afd14621d9539d90fc4a and the passing injected
control.  Fresh pijl DRC must have the same rule and integer-nm boxes and no
other rule class.

Run from packages/pijl-silicon:
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle PDK_ROOT=/opt/pdks \
    python designs/drc_negative/ihp_sg13g2_v2/m1b/verify_ihp_sg13g2_v2_m1b.py
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "oracle"))
from compare_cell_drc import deck_for, ours  # noqa: E402
from environment import INSTALLED, variant_root  # noqa: E402
from pijl_silicon.io import gds  # noqa: E402
from pijl_silicon.pdk import load  # noqa: E402

EXPECTED_BOXES = [[1300, 1670, 1600, 1750], [1300, 1850, 1600, 1930]]
DECK_SHA256 = "d22e996199253a8061e9fddeca0c61317a485cc0c8e7b7ea7ed690093bcfb316"
SOURCE_SHA256 = "ab9f2802c78935d4463093c24860f9d3f244057a839179fb19fc0243a18cf3f4"


def main() -> int:
    manifest = json.loads((HERE / "MANIFEST_IHP_SG13G2_V2_M1B.json").read_text())
    assert manifest["schema"] == "pijl-silicon-drc-negative-manifest/1"
    assert manifest["fixture_count"] == 1 == len(manifest["fixtures"])
    assert manifest["family_counts"] == {"ihp-sg13g2": 1}
    assert manifest["policy"]["evidence_only"] is True
    assert manifest["policy"]["magic_observation"] == (
        "reused established outside-proctor observation; no Magic launch")
    assert manifest["policy"]["proctor_signoff"] is False
    assert len({f["source_rule"] for f in manifest["fixtures"]}) == 1
    fixture = manifest["fixtures"][0]
    assert fixture["fixture_id"] == "IHP_M1_B_SPACING_V2_M1B"
    assert fixture["source_rule"] == fixture["rule"] == "M1.b"
    assert fixture["rectangles"] == [
        {"layer": "m1", "box_nm": [1300, 1400, 1600, 1750]},
        {"layer": "m1", "box_nm": [1300, 1850, 1600, 2200]},
    ]
    assert fixture["gds_identities"] == [[8, 0], [8, 0]]
    assert fixture["source_cell_gds_sha256"] == SOURCE_SHA256
    payload = (HERE / fixture["gds"]).read_bytes()
    assert hashlib.sha256(payload).hexdigest() == fixture["gds_sha256"]

    pdk = load("ihp-sg13g2", root=Path("/opt/pdks"))
    assert hashlib.sha256(pdk.cell_gds_path.read_bytes()).hexdigest() == SOURCE_SHA256
    library = gds.loads(payload)
    assert [s.name for s in library.structures] == [fixture["top"]]
    structure = library.structure(fixture["top"])
    assert len(structure.elements) == fixture["source_structure_element_count"] + 2
    rectangles = structure.elements[-2:]
    assert all(e.kind == gds.BOUNDARY and e.layer == 8 and e.datatype == 0
               for e in rectangles)
    for record, expected in zip(rectangles, fixture["rectangles"], strict=True):
        assert [int(v) for point in record.xy for v in point] == [
            expected["box_nm"][0], expected["box_nm"][1],
            expected["box_nm"][2], expected["box_nm"][1],
            expected["box_nm"][2], expected["box_nm"][3],
            expected["box_nm"][0], expected["box_nm"][3],
            expected["box_nm"][0], expected["box_nm"][1]]
    assert len(rectangles) == len(fixture["rectangles"])

    observation_path = (ROOT / "evidence/drc_negative/ihp_sg13g2_v2/m1b/"
                        "magic_observation_193079ad9c.json")
    magic = json.loads(observation_path.read_text())
    assert magic["observation_id"] == fixture["magic_observation_id"]
    assert magic["source"]["commit"] == "193079ad9cbfd0c13552afd14621d9539d90fc4a"
    assert magic["source"]["control"] == fixture["source_control"]
    assert magic["loaded_cell"] == fixture["top"]
    assert magic["drc_style"] == manifest["policy"]["magic_style"]
    assert magic["valid"] and magic["returncode"] == 0
    assert magic["drc_count"] == magic["magic_reason_total"] == 2
    assert magic["reason_ids"] == ["M1.b", "M1.b"]
    assert [v["reason_id"] for v in magic["violations"]] == ["M1.b", "M1.b"]
    assert [v["box_nm"] for v in magic["violations"]] == EXPECTED_BOXES

    deck_path = deck_for("ihp-sg13g2")
    deck_source = variant_root(Path("/opt/pdks"), "ihp-sg13g2") / "libs.tech/magic/ihp-sg13g2-drc.tech"
    assert hashlib.sha256(deck_source.read_bytes()).hexdigest() == DECK_SHA256
    fresh = ours(Path("/opt/pdks"), "ihp-sg13g2", fixture["top"], deck_path,
                 gds=HERE / fixture["gds"])
    assert fresh["valid"]
    assert fresh["by_rule"] == {"M1.b": 2}
    assert len(fresh["violations"]) == len(magic["violations"]) == 2
    assert [(v["rule"], v["box"]) for v in fresh["violations"]] == [
        (v["reason_id"], v["box_nm"]) for v in magic["violations"]]
    result = {
        "fixture_id": fixture["fixture_id"],
        "source_rule": "M1.b",
        "fixture_sha256": fixture["gds_sha256"],
        "deck_sha256": DECK_SHA256,
        "pijl_by_rule": fresh["by_rule"],
        "pijl": fresh["violations"],
        "magic_observation_id": magic["observation_id"],
        "magic": magic["violations"],
        "exact_rule_and_integer_nm_box_match": True,
        "no_new_magic_launch": True,
        "passed": 1,
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
