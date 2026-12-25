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
    assert data["fixture_count"] == 22 == len(cases())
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

# Append-only M1.b successor batch.  This reuses the established outside-proctor
# observation recorded in swarm/chatter 193079ad9c; it never launches Magic.
def _m1b_run(path: Path, *args: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE="1", PDK_ROOT="/opt/pdks",
               PYTHONPATH=f"{ROOT / 'src'}{os.pathsep}{ROOT / 'oracle'}")
    return subprocess.run([sys.executable, str(path), *args], cwd=ROOT, env=env,
                          check=True, capture_output=True, text=True)


M1B_DIR = V2 / "m1b"
M1B_MANIFEST = M1B_DIR / "MANIFEST_IHP_SG13G2_V2_M1B.json"
M1B_GENERATOR = M1B_DIR / "generate_ihp_sg13g2_v2_m1b.py"
M1B_VERIFIER = M1B_DIR / "verify_ihp_sg13g2_v2_m1b.py"
M1B_EVIDENCE = EVIDENCE / "m1b" / "magic_observation_193079ad9c.json"
M1B_BOXES = [[1300, 1670, 1600, 1750], [1300, 1850, 1600, 1930]]


def _load_m1b() -> tuple[dict[str, object], dict[str, object]]:
    manifest = json.loads(M1B_MANIFEST.read_text())
    assert manifest["schema"] == "pijl-silicon-drc-negative-manifest/1"
    assert manifest["batch"] == "ihp-sg13g2-v2-m1b"
    assert manifest["append_only_of"] == "ihp-sg13g2-v2"
    assert manifest["fixture_count"] == 1
    assert manifest["family_counts"] == {"ihp-sg13g2": 1}
    assert manifest["policy"]["magic_observation"] == (
        "reused established outside-proctor observation; no Magic launch")
    fixture = manifest["fixtures"][0]
    assert fixture["fixture_id"] == "IHP_M1_B_SPACING_V2_M1B"
    assert fixture["source_rule"] == fixture["rule"] == "M1.b"
    assert fixture["magic_observation_id"] == "proctor-bite-a-ihp-spacing-193079ad9c"
    assert hashlib.sha256((M1B_DIR / fixture["gds"]).read_bytes()).hexdigest() == (
        fixture["gds_sha256"])
    return manifest, fixture


def test_ihp_v2_m1b_generator_is_deterministic_and_check_only():
    _load_m1b()
    run = _m1b_run(M1B_GENERATOR, "--check")
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-m1b", "check": True, "fixtures": 1}


def test_ihp_v2_m1b_pinned_gds_matches_established_control():
    _manifest, fixture = _load_m1b()
    assert fixture["source_control"] == (
        "tests/test_drc_ihp.py::test_injected_metal1_spacing_matches_proctor_exact_boxes")
    assert fixture["rectangles"] == [
        {"layer": "m1", "box_nm": [1300, 1400, 1600, 1750]},
        {"layer": "m1", "box_nm": [1300, 1850, 1600, 2200]},
    ]
    assert fixture["gds_identities"] == [[8, 0], [8, 0]]
    from pijl_silicon.io import gds

    library = gds.read(M1B_DIR / fixture["gds"])
    assert [s.name for s in library.structures] == ["sg13g2_inv_1"]
    structure = library.structure(fixture["top"])
    assert len(structure.elements) == fixture["source_structure_element_count"] + 2
    rectangles = structure.elements[-2:]
    assert all(e.kind == gds.BOUNDARY and e.layer == 8 and e.datatype == 0
               for e in rectangles)
    assert len(rectangles) == 2
    for record, expected in zip(rectangles, fixture["rectangles"], strict=True):
        assert [int(v) for point in record.xy for v in point] == [
            expected["box_nm"][0], expected["box_nm"][1],
            expected["box_nm"][2], expected["box_nm"][1],
            expected["box_nm"][2], expected["box_nm"][3],
            expected["box_nm"][0], expected["box_nm"][3],
            expected["box_nm"][0], expected["box_nm"][1]]


def test_ihp_v2_m1b_fresh_pijl_exactly_matches_cached_magic():
    _manifest, fixture = _load_m1b()
    from compare_cell_drc import deck_for, ours

    magic = json.loads(M1B_EVIDENCE.read_text())
    assert magic["observation_id"] == fixture["magic_observation_id"]
    assert magic["source"]["commit"] == "193079ad9cbfd0c13552afd14621d9539d90fc4a"
    assert magic["source"]["control"] == fixture["source_control"]
    assert magic["valid"] and magic["returncode"] == 0
    assert magic["drc_count"] == magic["magic_reason_total"] == 2
    assert magic["reason_ids"] == ["M1.b", "M1.b"]
    assert [v["box_nm"] for v in magic["violations"]] == M1B_BOXES
    fresh = ours(Path("/opt/pdks"), "ihp-sg13g2", fixture["top"],
                 deck_for("ihp-sg13g2"), gds=M1B_DIR / fixture["gds"])
    assert fresh["valid"]
    assert fresh["by_rule"] == {"M1.b": 2}
    assert len(fresh["violations"]) == len(magic["violations"]) == 2
    assert [(v["rule"], v["box"]) for v in fresh["violations"]] == [
        (v["reason_id"], v["box_nm"]) for v in magic["violations"]]
    assert [v["box"] for v in fresh["violations"]] == M1B_BOXES


def test_ihp_v2_m1b_verifier_is_read_only_and_exact():
    _load_m1b()
    run = _m1b_run(M1B_VERIFIER)
    result = json.loads(run.stdout)
    assert result["passed"] == 1
    assert result["source_rule"] == "M1.b"
    assert result["pijl_by_rule"] == {"M1.b": 2}
    assert result["exact_rule_and_integer_nm_box_match"] is True
    assert result["no_new_magic_launch"] is True

def _load_successor(directory: str, manifest_name: str, evidence_name: str,
                    batch: str, parent: str, count: int):
    design_dir = V2 / directory
    data = json.loads((design_dir / manifest_name).read_text())
    report = json.loads((EVIDENCE / directory / evidence_name).read_text())
    assert data["schema"] == "pijl-silicon-drc-negative-manifest/1"
    assert data["batch"] == batch
    assert data["append_only_of"] == parent
    assert data["fixture_count"] == data["family_counts"]["ihp-sg13g2"] == count
    assert data["policy"]["one_intended_rule_per_fixture"] is True
    assert data["policy"]["geometry_changes_require_new_version"] is True
    assert data["policy"]["magic_observation"] == "fresh sequential bounded Magic slot 2"
    assert report["batch"] == batch
    assert report["fixture_count"] == count
    assert report["passed"] is True
    assert report["evidence_only"] is True
    assert report["proctor_signoff"] is False
    assert report["installed_pdk"]["lock_hash"] == "e73adb4045731ddec21634146d536380057f6a26"
    assert report["installed_pdk"]["magic_drc_sha256"] == \
        "d22e996199253a8061e9fddeca0c61317a485cc0c8e7b7ea7ed690093bcfb316"
    assert [row["fixture_id"] for row in report["fixtures"]] == [
        row["fixture_id"] for row in data["fixtures"]]
    return design_dir, data, report


# Append-only metal2_4 successor batch.  Magic evidence is immutable once
# committed; cached verification reruns pijl only, while --fresh independently
# reruns the bounded one-at-a-time Magic worker.
METAL24_DIR = V2 / "metal2_4"
METAL24_MANIFEST = METAL24_DIR / "MANIFEST_IHP_SG13G2_V2_METAL2_4.json"
METAL24_GENERATOR = METAL24_DIR / "generate_ihp_sg13g2_v2_metal2_4.py"
METAL24_VERIFIER = METAL24_DIR / "verify_ihp_sg13g2_v2_metal2_4.py"
METAL24_EVIDENCE = EVIDENCE / "metal2_4" / "evidence.json"


def _load_metal24() -> tuple[dict[str, object], dict[str, object]]:
    manifest = json.loads(METAL24_MANIFEST.read_text())
    report = json.loads(METAL24_EVIDENCE.read_text())
    assert manifest["schema"] == "pijl-silicon-drc-negative-manifest/1"
    assert manifest["batch"] == "ihp-sg13g2-v2-metal2-4"
    assert manifest["append_only_of"] == "ihp-sg13g2-v2-m1b"
    assert manifest["fixture_count"] == 4
    assert manifest["family_counts"] == {"ihp-sg13g2": 4}
    assert manifest["policy"]["magic_observation"] == "fresh sequential bounded Magic slot 2"
    assert report["fixture_count"] == 4
    assert report["batch"] == manifest["batch"]
    assert report["passed"] is True
    assert report["evidence_only"] is True
    assert report["proctor_signoff"] is False
    assert report["installed_pdk"]["lock_hash"] == "e73adb4045731ddec21634146d536380057f6a26"
    assert report["installed_pdk"]["magic_drc_sha256"] == \
        "d22e996199253a8061e9fddeca0c61317a485cc0c8e7b7ea7ed690093bcfb316"
    assert [row["fixture_id"] for row in report["fixtures"]] == [
        row["fixture_id"] for row in manifest["fixtures"]]
    return manifest, report


def test_ihp_v2_metal24_generator_is_deterministic_and_check_only():
    _load_metal24()
    run = _m1b_run(METAL24_GENERATOR, "--check")
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-metal2-4", "check": True, "fixtures": 4}


def test_ihp_v2_metal24_fresh_pijl_exactly_matches_immutable_magic():
    manifest, report = _load_metal24()
    v1 = json.loads((ROOT / "designs/drc_negative/MANIFEST.json").read_text())
    v1_rules = {row["source_rule"] for row in v1["fixtures"]
                if row["family"] == "ihp-sg13g2"}
    historical = {row["source_rule"] for row in cases() if row["fixture_id"] != "IHP_M2_A_WIDTH_V2"} | {"M1.b"}
    from compare_cell_drc import deck_for, ours
    for case, observed in zip(manifest["fixtures"], report["fixtures"], strict=True):
        assert case["source_rule"] not in v1_rules | historical
        assert case["source_rule"] == case["rule"]
        assert hashlib.sha256(
            (METAL24_DIR / case["gds"]).read_bytes()).hexdigest() == case["gds_sha256"]
        assert observed["gds_sha256"] == case["gds_sha256"]
        assert observed["passed"] is True
        assert observed["exact_box_match"] is True
        assert observed["magic"]["valid"] is True
        assert observed["magic"]["cache"] == "reused immutable-geometry Magic observation"
        assert set(observed["magic_by_rule"]) == {case["source_rule"]}
        log = ROOT / observed["magic"]["log"]
        assert hashlib.sha256(log.read_bytes()).hexdigest() == observed["magic"]["log_sha256"]
        fresh = ours(Path("/opt/pdks"), "ihp-sg13g2", case["top"],
                     deck_for("ihp-sg13g2"), gds=METAL24_DIR / case["gds"])
        assert fresh["valid"]
        assert set(fresh["by_rule"]) == {case["rule"]}
        expected = sorted((v["reason_id"], [int(x) for x in v["box_nm"]])
                          for v in observed["magic"]["violations"])
        assert sorted((v["rule"], v["box"]) for v in fresh["violations"]) == expected
        assert observed["magic"]["drc_count"] == len(expected)


def test_ihp_v2_metal24_cached_verifier_is_read_only_and_exact():
    _load_metal24()
    run = _m1b_run(METAL24_VERIFIER)
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-metal2-4", "fixtures": 4,
        "fresh_magic": 0, "reused_magic": 4, "passed": True}


# Append-only fill-spacing successor.  The first two are new source rules;
# Metal2 fill uses distinct #2 deck statements bound to repeated MFil messages.
FILLSPACING_DIR = V2 / "fillspacing"
FILLSPACING_GENERATOR = FILLSPACING_DIR / "generate_ihp_sg13g2_v2_fillspacing.py"
FILLSPACING_VERIFIER = FILLSPACING_DIR / "verify_ihp_sg13g2_v2_fillspacing.py"


def _load_fillspacing():
    return _load_successor(
        "fillspacing", "MANIFEST_IHP_SG13G2_V2_FILLSPACING.json",
        "evidence.json", "ihp-sg13g2-v2-fill-spacing",
        "ihp-sg13g2-v2-metal2-4", 4)


def test_ihp_v2_fillspacing_generator_is_deterministic_and_check_only():
    _load_fillspacing()
    run = _m1b_run(FILLSPACING_GENERATOR, "--check")
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-fill-spacing", "check": True, "fixtures": 4}


def test_ihp_v2_fillspacing_fresh_pijl_exactly_matches_immutable_magic():
    directory, data, report = _load_fillspacing()
    from pijl_silicon.drc.ihp_sg13g2 import deck
    from compare_cell_drc import deck_for, ours
    rules = {rule.name: rule for rule in deck().rules}
    covered = {row["source_rule"] for row in cases()} | {
        "NW.a", "NW.b", "Gat.a", "Gat.b", "M1.a", "M2.a", "M1.b",
        "M2.b", "M3.b", "M4.b", "M5.b"}
    for case, observed in zip(data["fixtures"], report["fixtures"], strict=True):
        assert case["source_rule"] == case["rule"].split("#", 1)[0]
        assert case["rule"] in rules
        assert f"({case['source_rule']})" in rules[case["rule"]].message
        if case["rule"] in {"AFil.c", "GFil.d"}:
            assert case["source_rule"] not in covered
        assert hashlib.sha256(
            (directory / case["gds"]).read_bytes()).hexdigest() == case["gds_sha256"]
        assert observed["gds_sha256"] == case["gds_sha256"]
        assert observed["passed"] is True and observed["exact_box_match"] is True
        assert observed["magic"]["valid"] is True
        assert observed["magic"]["cache"] == "reused immutable-geometry Magic observation"
        assert set(observed["magic_by_rule"]) == {case["source_rule"]}
        log = ROOT / observed["magic"]["log"]
        assert hashlib.sha256(log.read_bytes()).hexdigest() == observed["magic"]["log_sha256"]
        fresh = ours(Path("/opt/pdks"), "ihp-sg13g2", case["top"],
                     deck_for("ihp-sg13g2"), gds=directory / case["gds"])
        assert fresh["valid"]
        assert set(fresh["by_rule"]) == {case["rule"]}
        expected = sorted((v["reason_id"], [int(x) for x in v["box_nm"]])
                          for v in observed["magic"]["violations"])
        assert all(reason == case["source_rule"] for reason, _box in expected)
        translated = [(case["rule"], box) for _reason, box in expected]
        assert sorted((v["rule"], v["box"]) for v in fresh["violations"]) == translated
        assert observed["magic"]["drc_count"] == len(expected)


def test_ihp_v2_fillspacing_cached_verifier_is_read_only_and_exact():
    _load_fillspacing()
    run = _m1b_run(FILLSPACING_VERIFIER)
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-fill-spacing", "fixtures": 4,
        "fresh_magic": 0, "reused_magic": 4, "passed": True}


# Append-only Metal3--Metal5 fill successor, exactly eight deterministic cases.
METAL3_5FILL_DIR = V2 / "metal3_5fill"
METAL3_5FILL_GENERATOR = METAL3_5FILL_DIR / "generate_ihp_sg13g2_v2_metal3_5fill.py"
METAL3_5FILL_VERIFIER = METAL3_5FILL_DIR / "verify_ihp_sg13g2_v2_metal3_5fill.py"


def _load_metal3_5fill():
    return _load_successor(
        "metal3_5fill", "MANIFEST_IHP_SG13G2_V2_METAL3_5FILL.json",
        "evidence.json", "ihp-sg13g2-v2-metal3-5-fill",
        "ihp-sg13g2-v2-fill-spacing", 8)


def test_ihp_v2_metal3_5fill_generator_is_deterministic_and_check_only():
    _load_metal3_5fill()
    run = _m1b_run(METAL3_5FILL_GENERATOR, "--check")
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-metal3-5-fill", "check": True, "fixtures": 8}


def test_ihp_v2_metal3_5fill_fresh_pijl_exactly_matches_immutable_magic():
    directory, data, report = _load_metal3_5fill()
    from pijl_silicon.drc.ihp_sg13g2 import deck
    from compare_cell_drc import deck_for, ours
    rules = {rule.name: rule for rule in deck().rules}
    expected_names = {
        "MFil.a1#3", "MFil.b#3", "MFil.c#3",
        "MFil.a1#4", "MFil.b#4", "MFil.c#4",
        "MFil.a1#5", "MFil.b#5",
    }
    assert {row["rule"] for row in data["fixtures"]} == expected_names
    for case, observed in zip(data["fixtures"], report["fixtures"], strict=True):
        assert case["source_rule"] == case["rule"].split("#", 1)[0]
        assert case["rule"] in rules
        assert f"({case['source_rule']})" in rules[case["rule"]].message
        assert hashlib.sha256(
            (directory / case["gds"]).read_bytes()).hexdigest() == case["gds_sha256"]
        assert observed["gds_sha256"] == case["gds_sha256"]
        assert observed["passed"] is True and observed["exact_box_match"] is True
        assert observed["magic"]["valid"] is True
        assert observed["magic"]["cache"] == "reused immutable-geometry Magic observation"
        assert set(observed["magic_by_rule"]) == {case["source_rule"]}
        log = ROOT / observed["magic"]["log"]
        assert hashlib.sha256(log.read_bytes()).hexdigest() == observed["magic"]["log_sha256"]
        fresh = ours(Path("/opt/pdks"), "ihp-sg13g2", case["top"],
                     deck_for("ihp-sg13g2"), gds=directory / case["gds"])
        assert fresh["valid"]
        assert set(fresh["by_rule"]) == {case["rule"]}
        expected = sorted((v["reason_id"], [int(x) for x in v["box_nm"]])
                          for v in observed["magic"]["violations"])
        assert all(reason == case["source_rule"] for reason, _box in expected)
        translated = [(case["rule"], box) for _reason, box in expected]
        assert sorted((v["rule"], v["box"]) for v in fresh["violations"]) == translated
        assert observed["magic"]["drc_count"] == len(expected)


def test_ihp_v2_metal3_5fill_cached_verifier_is_read_only_and_exact():
    _load_metal3_5fill()
    run = _m1b_run(METAL3_5FILL_VERIFIER)
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-metal3-5-fill", "fixtures": 8,
        "fresh_magic": 0, "reused_magic": 8, "passed": True}


# Append-only TopMetal successor; rejected via probes never enter this batch.
TOPMETAL_DIR = V2 / "topmetal"
TOPMETAL_GENERATOR = TOPMETAL_DIR / "generate_ihp_sg13g2_v2_topmetal.py"
TOPMETAL_VERIFIER = TOPMETAL_DIR / "verify_ihp_sg13g2_v2_topmetal.py"


def _load_topmetal():
    return _load_successor(
        "topmetal", "MANIFEST_IHP_SG13G2_V2_TOPMETAL.json",
        "evidence.json", "ihp-sg13g2-v2-topmetal",
        "ihp-sg13g2-v2-metal3-5-fill", 4)


def test_ihp_v2_topmetal_generator_is_deterministic_and_check_only():
    _load_topmetal()
    run = _m1b_run(TOPMETAL_GENERATOR, "--check")
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-topmetal", "check": True, "fixtures": 4}


def test_ihp_v2_topmetal_fresh_pijl_exactly_matches_immutable_magic():
    directory, data, report = _load_topmetal()
    from pijl_silicon.drc.ihp_sg13g2 import deck
    from compare_cell_drc import deck_for, ours
    rules = {rule.name: rule for rule in deck().rules}
    assert {row["rule"] for row in data["fixtures"]} == {
        "TM1.a", "TM1.b", "TM2.a", "TM2.b"}
    for case, observed in zip(data["fixtures"], report["fixtures"], strict=True):
        assert case["source_rule"] == case["rule"]
        assert case["rule"] in rules
        assert f"({case['source_rule']})" in rules[case["rule"]].message
        assert hashlib.sha256(
            (directory / case["gds"]).read_bytes()).hexdigest() == case["gds_sha256"]
        assert observed["gds_sha256"] == case["gds_sha256"]
        assert observed["passed"] is True and observed["exact_box_match"] is True
        assert observed["magic"]["valid"] is True
        assert observed["magic"]["cache"] == "reused immutable-geometry Magic observation"
        assert set(observed["magic_by_rule"]) == {case["source_rule"]}
        log = ROOT / observed["magic"]["log"]
        assert hashlib.sha256(log.read_bytes()).hexdigest() == observed["magic"]["log_sha256"]
        fresh = ours(Path("/opt/pdks"), "ihp-sg13g2", case["top"],
                     deck_for("ihp-sg13g2"), gds=directory / case["gds"])
        assert fresh["valid"]
        assert set(fresh["by_rule"]) == {case["rule"]}
        expected = sorted((v["reason_id"], [int(x) for x in v["box_nm"]])
                          for v in observed["magic"]["violations"])
        assert sorted((v["rule"], v["box"]) for v in fresh["violations"]) == expected
        assert observed["magic"]["drc_count"] == len(expected)


def test_ihp_v2_topmetal_cached_verifier_is_read_only_and_exact():
    _load_topmetal()
    run = _m1b_run(TOPMETAL_VERIFIER)
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-topmetal", "fixtures": 4,
        "fresh_magic": 0, "reused_magic": 4, "passed": True}


# Append-only TopMetal fill successor: six direct source rules.
TOPMETALFILL_DIR = V2 / "topmetalfill"
TOPMETALFILL_GENERATOR = TOPMETALFILL_DIR / "generate_ihp_sg13g2_v2_topmetalfill.py"
TOPMETALFILL_VERIFIER = TOPMETALFILL_DIR / "verify_ihp_sg13g2_v2_topmetalfill.py"


def _load_topmetalfill():
    return _load_successor(
        "topmetalfill", "MANIFEST_IHP_SG13G2_V2_TOPMETALFILL.json",
        "evidence.json", "ihp-sg13g2-v2-top-metal-fill",
        "ihp-sg13g2-v2-topmetal", 6)


def test_ihp_v2_topmetalfill_generator_is_deterministic_and_check_only():
    _load_topmetalfill()
    run = _m1b_run(TOPMETALFILL_GENERATOR, "--check")
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-top-metal-fill", "check": True, "fixtures": 6}


def test_ihp_v2_topmetalfill_fresh_pijl_exactly_matches_immutable_magic():
    directory, data, report = _load_topmetalfill()
    from pijl_silicon.drc.ihp_sg13g2 import deck
    from compare_cell_drc import deck_for, ours
    rules = {rule.name: rule for rule in deck().rules}
    assert {row["rule"] for row in data["fixtures"]} == {
        f"TM{n}Fil.{kind}" for n in (1, 2) for kind in ("a", "b", "c")}
    for case, observed in zip(data["fixtures"], report["fixtures"], strict=True):
        assert case["source_rule"] == case["rule"]
        assert case["rule"] in rules
        assert f"({case['source_rule']})" in rules[case["rule"]].message
        assert hashlib.sha256(
            (directory / case["gds"]).read_bytes()).hexdigest() == case["gds_sha256"]
        assert observed["gds_sha256"] == case["gds_sha256"]
        assert observed["passed"] is True and observed["exact_box_match"] is True
        assert observed["magic"]["valid"] is True
        assert observed["magic"]["cache"] == "reused immutable-geometry Magic observation"
        assert set(observed["magic_by_rule"]) == {case["source_rule"]}
        log = ROOT / observed["magic"]["log"]
        assert hashlib.sha256(log.read_bytes()).hexdigest() == observed["magic"]["log_sha256"]
        fresh = ours(Path("/opt/pdks"), "ihp-sg13g2", case["top"],
                     deck_for("ihp-sg13g2"), gds=directory / case["gds"])
        assert fresh["valid"]
        assert set(fresh["by_rule"]) == {case["rule"]}
        expected = sorted((v["reason_id"], [int(x) for x in v["box_nm"]])
                          for v in observed["magic"]["violations"])
        assert sorted((v["rule"], v["box"]) for v in fresh["violations"]) == expected
        assert observed["magic"]["drc_count"] == len(expected)


def test_ihp_v2_topmetalfill_cached_verifier_is_read_only_and_exact():
    _load_topmetalfill()
    run = _m1b_run(TOPMETALFILL_VERIFIER)
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-top-metal-fill", "fixtures": 6,
        "fresh_magic": 0, "reused_magic": 6, "passed": True}


# One-fixture append-only completion of the layer-qualified metal fill set.
M5FILL_DIR = V2 / "m5fill"
M5FILL_GENERATOR = M5FILL_DIR / "generate_ihp_sg13g2_v2_m5fill.py"
M5FILL_VERIFIER = M5FILL_DIR / "verify_ihp_sg13g2_v2_m5fill.py"


def _load_m5fill():
    return _load_successor(
        "m5fill", "MANIFEST_IHP_SG13G2_V2_M5FILL.json",
        "evidence.json", "ihp-sg13g2-v2-m5fill",
        "ihp-sg13g2-v2-top-metal-fill", 1)


def test_ihp_v2_m5fill_generator_is_deterministic_and_check_only():
    _load_m5fill()
    run = _m1b_run(M5FILL_GENERATOR, "--check")
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-m5fill", "check": True, "fixtures": 1}


def test_ihp_v2_m5fill_fresh_pijl_exactly_matches_immutable_magic():
    directory, data, report = _load_m5fill()
    from compare_cell_drc import deck_for, ours
    case, observed = data["fixtures"][0], report["fixtures"][0]
    assert case["rule"] == "MFil.c#5" and case["source_rule"] == "MFil.c"
    assert hashlib.sha256(
        (directory / case["gds"]).read_bytes()).hexdigest() == case["gds_sha256"]
    assert observed["gds_sha256"] == case["gds_sha256"]
    assert observed["passed"] is True and observed["exact_box_match"] is True
    assert observed["magic"]["valid"] is True
    assert observed["magic"]["cache"] == "reused immutable-geometry Magic observation"
    assert set(observed["magic_by_rule"]) == {"MFil.c"}
    log = ROOT / observed["magic"]["log"]
    assert hashlib.sha256(log.read_bytes()).hexdigest() == observed["magic"]["log_sha256"]
    fresh = ours(Path("/opt/pdks"), "ihp-sg13g2", case["top"],
                 deck_for("ihp-sg13g2"), gds=directory / case["gds"])
    assert fresh["valid"] and set(fresh["by_rule"]) == {"MFil.c#5"}
    expected = sorted((v["reason_id"], [int(x) for x in v["box_nm"]])
                      for v in observed["magic"]["violations"])
    assert expected == [("MFil.c", [1300, 0, 1420, 1000])]
    assert sorted((v["rule"], v["box"]) for v in fresh["violations"]) == [
        ("MFil.c#5", [1300, 0, 1420, 1000])]
    assert observed["magic"]["drc_count"] == 1


def test_ihp_v2_m5fill_cached_verifier_is_read_only_and_exact():
    _load_m5fill()
    run = _m1b_run(M5FILL_VERIFIER)
    assert json.loads(run.stdout) == {
        "batch": "ihp-sg13g2-v2-m5fill", "fixtures": 1,
        "fresh_magic": 0, "reused_magic": 1, "passed": True}
