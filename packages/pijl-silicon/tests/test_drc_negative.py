"""One-rule-per-layout controls for the deliberately broken DRC fixtures.

No acceptance or parity claim is made here.  The default tests validate the
committed bytes, manifest bindings and pijl results.  Installed Magic is run
only by the explicit evidence command in evidence/drc_negative/REPRODUCE.md.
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
FIXTURES = ROOT / "designs/drc_negative"


def manifest() -> dict:
    return json.loads((FIXTURES / "MANIFEST.json").read_text(encoding="utf-8"))


def cases(family: str | None = None) -> list[dict]:
    return [row for row in manifest()["fixtures"]
            if family is None or row["family"] == family]


def test_generator_is_deterministic_and_manifest_hashes_are_exact() -> None:
    env = os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(ROOT / "src"),
               PDK_ROOT="/opt/pdks")
    command = [sys.executable, str(FIXTURES / "generate.py"), "--check"]
    subprocess.run(command, cwd=ROOT, env=env, check=True, capture_output=True)
    seen = set()
    for row in cases():
        path = FIXTURES / row["gds"]
        assert row["fixture_id"] not in seen
        seen.add(row["fixture_id"])
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["gds_sha256"]
        assert row["version"] == 1
        assert row["top"] in path.read_bytes().decode("latin1")


@pytest.mark.parametrize("row", cases(), ids=lambda row: row["fixture_id"])
def test_pijl_reports_exactly_the_single_intended_rule(row: dict) -> None:
    from pijl_silicon.drc.engine import DrcLayerMapping, check
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    family = row["family"]
    if family == "gf180mcu":
        from pijl_silicon.drc.gf180mcu import deck
    elif family == "sky130":
        from pijl_silicon.drc.sky130 import deck
    else:
        from pijl_silicon.drc.ihp_sg13g2 import deck
    pdk = load(family, root=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    geometry = gds_polygons(pdk, FIXTURES / row["gds"], deck(), top=row["top"])
    result = check(deck(), DrcLayerMapping(geometry.polygons,
                   area_tiles=geometry.area_tiles),
                   contact_images=geometry.contact_images)
    counts = Counter(v["rule"] for v in result["violations"])
    assert counts == Counter({row["rule"]: 1}), result["violations"]


@pytest.mark.parametrize("family", ("gf180mcu", "sky130", "ihp-sg13g2"))
def test_manifest_binds_each_magic_reason_to_a_pijl_deck_rule(family: str) -> None:
    if family == "gf180mcu":
        from pijl_silicon.drc.gf180mcu import deck
    elif family == "sky130":
        from pijl_silicon.drc.sky130 import deck
    else:
        from pijl_silicon.drc.ihp_sg13g2 import deck
    rules = {rule.name: rule for rule in deck().rules}
    for row in cases(family):
        assert row["rule"] in rules
        assert f"({row['source_rule']})" in rules[row["rule"]].message


@pytest.mark.parametrize("family", ("gf180mcu", "sky130", "ihp-sg13g2"))
def test_committed_magic_evidence_is_fail_closed_and_complete(family: str) -> None:
    report = ROOT / "evidence" / "drc_negative" / f"{family}-v1.json"
    assert report.is_file(), f"missing committed fail-closed Magic evidence: {report}"
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["passed"] is True
    assert data["family"] == family
    assert data["fixture_count"] == len(cases(family))
    assert data["installed_pdk"]["family"] == family
    assert data["installed_pdk"]["lock_hash"]
    assert data["installed_pdk"]["magic_drc_sha256"]
    assert data["deck"]["name"].startswith(family)
    assert data["deck"][f"{family}.py_sha256"]
    for row in data["fixtures"]:
        assert row["passed"] is True
        assert row["pijl"]["valid"] is True
        assert row["pijl"]["by_rule"] == {row["intended_pijl_rule"]: 1}
        assert row["magic"]["valid"] is True
        assert row["magic_by_rule"] == {row["intended_magic_source_rule"]: 1}
        assert row["magic"]["drc_count"] == 1
        log = ROOT / row["magic"]["log"]
        assert hashlib.sha256(log.read_bytes()).hexdigest() == row["magic"]["log_sha256"]


def v2_cases() -> list[dict]:
    return json.loads((FIXTURES / "MANIFEST_GF180MCU_V2.json").read_text(
        encoding="utf-8"))["fixtures"]


def test_gf180_v2_generator_is_deterministic_and_hashes_are_exact() -> None:
    env = os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(ROOT / "src"),
               PDK_ROOT="/opt/pdks")
    subprocess.run([sys.executable, str(FIXTURES / "generate_gf180mcu_v2.py"),
                    "--check"], cwd=ROOT, env=env, check=True, capture_output=True)
    for row in v2_cases():
        assert row["version"] == 2
        assert hashlib.sha256((FIXTURES / row["gds"]).read_bytes()).hexdigest() == row["gds_sha256"]


@pytest.mark.parametrize("row", v2_cases(), ids=lambda row: row["fixture_id"])
def test_gf180_v2_pijl_reports_exactly_the_single_intended_rule(row: dict) -> None:
    from pijl_silicon.drc.engine import DrcLayerMapping, check
    from pijl_silicon.drc.gf180mcu import deck
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    pdk = load("gf180mcu", root=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    geometry = gds_polygons(pdk, FIXTURES / row["gds"], deck(), top=row["top"])
    result = check(deck(), DrcLayerMapping(geometry.polygons,
                   area_tiles=geometry.area_tiles), contact_images=geometry.contact_images)
    assert Counter(v["rule"] for v in result["violations"]) == Counter({row["rule"]: 1})


def test_gf180_v2_committed_magic_evidence_is_fail_closed_and_complete() -> None:
    report = ROOT / "evidence/drc_negative/gf180mcu-v2.json"
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["passed"] is True and data["fixture_count"] == len(v2_cases()) == 6
    assert data["installed_pdk"]["lock_hash"]
    assert data["installed_pdk"]["magic_drc_sha256"]
    for case, row in zip(v2_cases(), data["fixtures"], strict=True):
        assert row["fixture_id"] == case["fixture_id"]
        assert row["passed"] is True and row["exact_box_match"] is True
        assert row["pijl"]["by_rule"] == {case["rule"]: 1}
        assert row["magic_by_rule"] == {case["source_rule"]: 1}
        assert row["magic"]["valid"] is True and row["magic"]["drc_count"] == 1
        log = ROOT / row["magic"]["log"]
        assert hashlib.sha256(log.read_bytes()).hexdigest() == row["magic"]["log_sha256"]
