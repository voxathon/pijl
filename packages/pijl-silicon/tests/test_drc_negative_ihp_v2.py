"""Append-only IHP SG13G2 version-two negative controls (one rule per fixture).

Historical v1 fixtures and evidence are neither read nor modified.  These tests
validate committed v2 bytes, deterministic generator output, exact single-rule
pijl results, and fail-closed committed Magic evidence with exact boxes.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "designs/drc_negative/ihp_sg13g2_v2"
EVIDENCE = ROOT / "evidence/drc_negative/ihp_sg13g2_v2"
sys.path.insert(0, str(ROOT / "src"))


def manifest() -> dict:
    return json.loads((V2 / "MANIFEST_IHP_SG13G2_V2.json").read_text(encoding="utf-8"))


def cases() -> list[dict]:
    return manifest()["fixtures"]


def test_v2_generator_is_deterministic_and_manifest_hashes_are_exact() -> None:
    env = os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(ROOT / "src"),
               PDK_ROOT="/opt/pdks")
    command = [sys.executable, str(V2 / "generate_ihp_sg13g2_v2.py"), "--check"]
    subprocess.run(command, cwd=ROOT, env=env, check=True, capture_output=True)
    data = manifest()
    assert data["batch"] == "ihp-sg13g2-v2"
    assert data["append_only_of"] == "ihp-sg13g2-v1"
    assert data["fixture_count"] == 18 == len(cases())
    seen = set()
    v1 = json.loads((ROOT / "designs/drc_negative/MANIFEST.json").read_text(encoding="utf-8"))
    v1_rules = {row["source_rule"] for row in v1["fixtures"] if row["family"] == "ihp-sg13g2"}
    for row in cases():
        path = V2 / row["gds"]
        assert row["fixture_id"] not in seen
        seen.add(row["fixture_id"])
        assert row["version"] == 2
        assert row["family"] == "ihp-sg13g2"
        assert row["source_rule"] not in v1_rules
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["gds_sha256"]
        assert row["top"] in path.read_bytes().decode("latin1")


@pytest.mark.parametrize("row", cases(), ids=lambda row: row["fixture_id"])
def test_v2_pijl_reports_exactly_one_intended_rule(row: dict) -> None:
    from pijl_silicon.drc.engine import DrcLayerMapping, check
    from pijl_silicon.drc.ihp_sg13g2 import deck
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    pdk = load("ihp-sg13g2", root=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    geometry = gds_polygons(pdk, V2 / row["gds"], deck(), top=row["top"])
    result = check(deck(), DrcLayerMapping(geometry.polygons,
                   area_tiles=geometry.area_tiles),
                   contact_images=geometry.contact_images)
    counts = Counter(v["rule"] for v in result["violations"])
    assert counts == Counter({row["rule"]: 1}), result["violations"]


def test_v2_manifest_binds_magic_reason_to_same_deck_rule() -> None:
    from pijl_silicon.drc.ihp_sg13g2 import deck
    rules = {rule.name: rule for rule in deck().rules}
    for row in cases():
        assert row["rule"] in rules
        # Duplicated source statements get deterministic #N deck names.
        assert row["source_rule"] == row["rule"].split("#", 1)[0]
        assert f"({row['source_rule']})" in rules[row["rule"]].message


def test_v2_committed_magic_evidence_is_fail_closed_and_exact_boxes() -> None:
    report_path = EVIDENCE / "ihp-sg13g2-v2.json"
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["passed"] is True
    assert data["evidence_only"] is True
    assert data["proctor_signoff"] is False
    assert data["family"] == "ihp-sg13g2"
    assert data["fixture_count"] == len(cases())
    assert data["installed_pdk"]["lock_hash"] == "e73adb4045731ddec21634146d536380057f6a26"
    assert data["installed_pdk"]["magic_drc_sha256"] == \
        "d22e996199253a8061e9fddeca0c61317a485cc0c8e7b7ea7ed690093bcfb316"
    assert data["deck"]["name"].startswith("ihp-sg13g2")
    assert data["deck"]["ihp-sg13g2.py_sha256"]
    assert [r["fixture_id"] for r in data["fixtures"]] == [r["fixture_id"] for r in cases()]
    for row, case in zip(data["fixtures"], cases()):
        assert row["gds_sha256"] == case["gds_sha256"]
        assert row["passed"] is True
        assert row["exact_box_match"] is True
        assert row["intended_pijl_rule"] == case["rule"]
        assert row["intended_magic_source_rule"] == case["source_rule"]
        assert row["pijl"]["valid"] is True
        assert row["pijl"]["by_rule"] == {row["intended_pijl_rule"]: 1}
        assert row["magic"]["valid"] is True
        assert row["magic_by_rule"] == {row["intended_magic_source_rule"]: 1}
        assert row["magic"]["drc_count"] == 1
        pijl_boxes = [v["box"] for v in row["pijl"]["violations"]]
        magic_boxes = [[int(x) for x in v["box_nm"]] for v in row["magic"]["violations"]]
        assert pijl_boxes == magic_boxes
        log = ROOT / row["magic"]["log"]
        assert hashlib.sha256(log.read_bytes()).hexdigest() == row["magic"]["log_sha256"]
