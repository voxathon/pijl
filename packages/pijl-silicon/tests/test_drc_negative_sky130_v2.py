"""Append-only sky130 v2 one-rule negative fixtures.

Cached installed-Magic observations are checked against fresh pijl DRC.
This test never launches Magic. No stage, parity, freeze, or sign-off claim.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
FIXTURES = ROOT / "designs/drc_negative/sky130_v2"


def cases() -> list[dict]:
    return json.loads((FIXTURES / "MANIFEST_SKY130_V2.json").read_text(
        encoding="utf-8"))["fixtures"]


def evidence() -> dict:
    return json.loads((ROOT / "evidence/drc_negative/sky130_v2/sky130-v2.json").read_text(
        encoding="utf-8"))


def test_sky130_v2_generator_is_deterministic_and_hashes_are_exact() -> None:
    env = os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(ROOT / "src"),
               PDK_ROOT="/opt/pdks")
    subprocess.run([sys.executable, str(FIXTURES / "generate_sky130_v2.py"),
                    "--check"], cwd=ROOT, env=env, check=True, capture_output=True)
    seen = set()
    for row in cases():
        assert row["version"] == 2 and row["family"] == "sky130"
        assert row["fixture_id"] not in seen
        seen.add(row["fixture_id"])
        assert hashlib.sha256((FIXTURES / row["gds"]).read_bytes()).hexdigest() == row["gds_sha256"]
        assert row["top"] in (FIXTURES / row["gds"]).read_bytes().decode("latin1")


def test_sky130_v2_has_twenty_four_previously_uncovered_rules() -> None:
    historical = json.loads((ROOT / "designs/drc_negative/MANIFEST.json").read_text())
    old = {row["rule"] for row in historical["fixtures"] if row["family"] == "sky130"}
    current = {row["rule"] for row in cases()}
    assert current == {"met1.2", "met1.6", "met2.2", "met2.6",
                       "met3.1", "met3.2", "met3.6", "met4.1",
                       "met4.2", "met4.4a", "met5.1", "met5.2",
                       "met5.4", "li.3", "dnwell.2", "dnwell.3",
                       "nwell.1", "nwell.2a", "capm.1", "rdl.1", "rdl.2", "diff/tap.3",
                       "nsd.10b", "psd.10b"}
    assert len(cases()) == 24 and not current & old


@pytest.mark.parametrize("row", cases(), ids=lambda row: row["fixture_id"])
def test_sky130_v2_pijl_reports_only_the_single_intended_rule(row: dict) -> None:
    from pijl_silicon.drc.engine import DrcLayerMapping, check
    from pijl_silicon.drc.sky130 import deck
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    pdk = load("sky130", root=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    geometry = gds_polygons(pdk, FIXTURES / row["gds"], deck(), top=row["top"])
    result = check(deck(), DrcLayerMapping(geometry.polygons,
                   area_tiles=geometry.area_tiles), contact_images=geometry.contact_images)
    counts = Counter(v["rule"] for v in result["violations"])
    assert set(counts) == {row["rule"]}, result["violations"]
    assert sum(counts.values()) >= 1


def test_sky130_v2_committed_magic_evidence_is_fail_closed_and_complete() -> None:
    data = evidence()
    assert data["passed"] is True and data["fixture_count"] == len(cases()) == 24
    assert data["installed_pdk"]["lock_hash"]
    assert data["installed_pdk"]["magic_drc_sha256"]
    for case, row in zip(cases(), data["fixtures"], strict=True):
        assert row["fixture_id"] == case["fixture_id"]
        assert row["passed"] is True and row["exact_box_match"] is True
        assert row["pijl"]["valid"] is True
        assert row["pijl"]["by_rule"] == {case["rule"]: sum(row["pijl"]["by_rule"].values())}
        assert set(row["pijl"]["by_rule"]) == {case["rule"]}
        assert row["magic_by_rule"] == {case["source_rule"]: sum(row["magic_by_rule"].values())}
        assert set(row["magic_by_rule"]) == {case["source_rule"]}
        assert row["magic"]["valid"] is True
        assert row["magic"]["drc_count"] == len(row["magic"]["violations"])
        assert sum(row["magic_by_rule"].values()) == sum(row["pijl"]["by_rule"].values())
        log = ROOT / row["magic"]["log"]
        assert hashlib.sha256(log.read_bytes()).hexdigest() == row["magic"]["log_sha256"]


def test_sky130_v2_verifier_reuses_immutable_cached_magic() -> None:
    env = os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(ROOT / "src"),
               PDK_ROOT="/opt/pdks")
    spec = importlib.util.spec_from_file_location(
        "sky130_v2_verify", FIXTURES / "verify_sky130_v2.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    report = json.loads((ROOT / "evidence/drc_negative/sky130_v2/sky130-v2.json").read_text())
    manifest = json.loads((FIXTURES / "MANIFEST_SKY130_V2.json").read_text())
    module.verify(manifest, report)
