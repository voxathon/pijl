"""GF180 v4 one-rule negative controls; no stage or parity claim."""
from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest
ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / "BRIEF.md").is_file())
V4 = ROOT / "designs/drc_negative/gf180mcu_v4"
REPORT = ROOT / "evidence/drc_negative/gf180mcu_v4/gf180mcu-v4.json"
sys.path.insert(0, str(ROOT / "src"))

def manifest():
    return json.loads((V4 / "MANIFEST_GF180MCU_V4.json").read_text())

def cases():
    return manifest()["fixtures"]

def test_generator_check_and_hashes():
    env = os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(ROOT / "src"), PDK_ROOT="/opt/pdks")
    subprocess.run([sys.executable, str(V4 / "generate_gf180mcu_v4.py"), "--check"], cwd=ROOT, env=env, check=True, capture_output=True)
    assert manifest()["fixture_count"] == len(cases()) == 2
    assert {r["rule"] for r in cases()} == {"DF.1a_mv", "DF.9_mv"}
    for row in cases():
        assert row["version"] == 4
        assert hashlib.sha256((V4 / row["gds"]).read_bytes()).hexdigest() == row["gds_sha256"]

@pytest.mark.parametrize("row", cases(), ids=lambda row: row["fixture_id"])
def test_pijl_exactly_one_intended_rule(row):
    from pijl_silicon.drc.engine import DrcLayerMapping, check
    from pijl_silicon.drc.gf180mcu import deck
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons
    pdk = load("gf180mcu", root=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    g = gds_polygons(pdk, V4 / row["gds"], deck(), top=row["top"])
    result = check(deck(), DrcLayerMapping(g.polygons, area_tiles=g.area_tiles), contact_images=g.contact_images)
    assert Counter(v["rule"] for v in result["violations"]) == Counter({row["rule"]: 1})

def test_fresh_sequential_magic_evidence_exact_rules_and_boxes():
    data = json.loads(REPORT.read_text())
    assert data["passed"] is True and data["fixture_count"] == len(cases())
    assert data["evidence_only"] is True and data["proctor_signoff"] is False
    assert data["installed_pdk"]["lock_hash"]
    for case, row in zip(cases(), data["fixtures"], strict=True):
        assert row["fixture_id"] == case["fixture_id"]
        assert row["gds_sha256"] == case["gds_sha256"]
        assert row["passed"] is True and row["exact_box_match"] is True
        assert row["pijl"]["by_rule"] == {case["rule"]: 1}
        assert row["magic_by_rule"] == {case["source_rule"]: 1}
        assert row["magic"]["valid"] is True and row["magic"]["drc_count"] == 1
        assert [v["box"] for v in row["pijl"]["violations"]] == [[int(x) for x in v["box_nm"]] for v in row["magic"]["violations"]]
        assert hashlib.sha256((ROOT / row["magic"]["log"]).read_bytes()).hexdigest() == row["magic"]["log_sha256"]

def test_cached_verifier_is_fail_closed():
    spec = importlib.util.spec_from_file_location("gf_v4_verify", V4 / "verify_gf180mcu_v4.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.verify(manifest(), json.loads(REPORT.read_text()))
