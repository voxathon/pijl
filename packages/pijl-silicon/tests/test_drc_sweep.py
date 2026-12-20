"""Negative and exact-count/location controls for evidence-only DRC sweep."""
from pathlib import Path
import json

import pytest

from pijl_silicon.drc.sweep import core


ROOT = Path(__file__).parents[1]


def test_inventory_is_exact_229_446_84_total_759():
    cells = core.inventory(Path("/opt/pdks"))
    assert {family: len(value) for family, value in cells.items()} == {
        "gf180mcu": 229, "sky130": 446, "ihp-sg13g2": 84}
    assert sum(map(len, cells.values())) == 759


def test_cache_key_includes_lock_cell_and_all_magic_sources():
    identity = {"schema": core.CACHE_SCHEMA, "family": "gf180mcu",
                "variant": "gf180mcuA", "library": "x", "pdk_lock_hash": "lock",
                "gds_sha256": "gds", "magicrc_sha256": "rc",
                "magic_sources_sha256": {"deck": "deck"}, "magic_version": "v",
                "comparison_semantics": {"sweep_core_sha256": "core"}}
    key = core.cell_key(identity, "a")
    assert key != core.cell_key(identity, "b")
    for field in ("pdk_lock_hash", "gds_sha256", "magicrc_sha256"):
        changed = dict(identity); changed[field] = "changed"
        assert core.cell_key(changed, "a") != key
    changed = dict(identity)
    changed["magic_sources_sha256"] = {"deck": "changed"}
    assert core.cell_key(changed, "a") != key


def test_magic_payload_rejects_coordinate_or_reason_tampering():
    payload = {"valid": True, "tech": "gf180mcuA", "loaded_cell": "a",
               "record_error": None, "drc_count": 1, "internal_nm_per_unit": 5,
               "reason_ids": ["R.1"], "violations": [{"message": "x (R.1)",
               "reason_id": "R.1", "internal_box": [0, 1, 2, 3],
               "box_nm": ["0", "5", "10", "15"]}]}
    core._validate_magic_payload(payload, "gf180mcu", "a")
    bad = json.loads(json.dumps(payload)); bad["violations"][0]["box_nm"][0] = "1"
    with pytest.raises(ValueError): core._validate_magic_payload(bad, "gf180mcu", "a")
    bad = json.loads(json.dumps(payload)); bad["violations"][0]["reason_id"] = "R.2"
    with pytest.raises(ValueError): core._validate_magic_payload(bad, "gf180mcu", "a")


def test_stale_checkpoint_identity_is_fatal():
    with pytest.raises(ValueError, match="stale cell identity"):
        core._checkpoint_identity({"identity": {"old": 1}}, {"new": 2})


def test_cli_rejects_more_than_two_workers():
    with pytest.raises(ValueError, match="aggregate Magic concurrency cap"):
        core.run_sweep(Path("/opt/pdks"), Path("/tmp/unused"), jobs=3)


def test_cached_magic_absence_is_fatal_and_never_calls_magic(tmp_path, monkeypatch):
    from pijl_silicon.drc.sweep import cached
    identity = {"schema": core.CACHE_SCHEMA, "family": "gf180mcu",
                "variant": "gf180mcuA", "library": "x", "pdk_lock_hash": "lock",
                "gds_sha256": "gds", "magicrc_sha256": "rc",
                "magic_sources_sha256": {"deck": "deck"}, "magic_version": "v",
                "comparison_semantics": {
                    "sweep_core_sha256": core.sha256_file(Path(core.__file__).resolve())}}
    core.atomic_json(tmp_path / "identities/gf180mcu.json", identity)
    def forbidden(*args, **kwargs):
        raise AssertionError("Magic fallback is forbidden")
    compare, _ = core._oracle()
    monkeypatch.setattr(compare, "magic", forbidden)
    with pytest.raises(FileNotFoundError):
        cached.load_magic(tmp_path, "gf180mcu", "missing", identity)


def test_current_checkpoint_binds_exact_product_cache_and_result(tmp_path):
    from pijl_silicon.drc.sweep import cached
    identity = {"family": "gf180mcu", "identity": 1}
    # Use a complete identity for the real key derivation.
    identity = {"schema": core.CACHE_SCHEMA, "family": "gf180mcu",
                "variant": "gf180mcuA", "library": "x", "pdk_lock_hash": "lock",
                "gds_sha256": "gds", "magicrc_sha256": "rc",
                "magic_sources_sha256": {"deck": "deck"}, "magic_version": "v",
                "comparison_semantics": {"sweep_core_sha256": "core"}}
    source = {"main_sha256": "a" * 40, "sha256": "b" * 64}
    result = {"schema": core.CELL_SCHEMA, "family": "gf180mcu", "cell": "a",
              "cache_key": core.cell_key(identity, "a"), "magic_valid": True,
              "ours_valid": True, "agreement": True}
    row = cached.write_cell(tmp_path, "gf180mcu", "a", source, identity, result)
    cached.validate_checkpoint(row, "gf180mcu", "a", source, identity)
    with pytest.raises(ValueError, match="stale or invalid"):
        cached.validate_checkpoint(row, "gf180mcu", "a", dict(source, sha256="c" * 64), identity)
    bad = json.loads(json.dumps(row)); bad["result"]["agreement"] = False
    with pytest.raises(ValueError, match="result digest"):
        cached.validate_checkpoint(bad, "gf180mcu", "a", source, identity)


def test_product_fingerprint_covers_all_non_sweep_sources():
    from pijl_silicon.drc.sweep import cached
    value = cached.product_fingerprint(ROOT)
    assert value["file_count"] == len(value["files_sha256"])
    assert "oracle/compare_cell_drc.py" in value["files_sha256"]
    assert "src/pijl_silicon/drc/engine.py" in value["files_sha256"]
    assert all("/drc/sweep/" not in name for name in value["files_sha256"])
    assert len(value["sha256"]) == 64


def test_versioned_stream_is_isolated_and_bound_to_exact_main_prefix():
    from pijl_silicon.drc.sweep import cached
    evidence = Path("/tmp/evidence-placeholder")
    assert cached.stream_directory(evidence, "current_main", "a" * 40) == evidence / "current_main"
    assert cached.stream_directory(evidence, "main_0123456789", "0123456789" + "b" * 30) == evidence / "main_0123456789"
    for bad in ("main_0123456789", "../current_main", "main_012345678", "main_0123456789/x"):
        with pytest.raises(ValueError):
            cached.stream_directory(evidence, bad, "f" * 40)


def test_checkpoint_validation_fails_closed_on_source_or_identity_change(tmp_path):
    from pijl_silicon.drc.sweep import cached
    identity = {"schema": core.CACHE_SCHEMA, "family": "gf180mcu",
                "variant": "gf180mcuA", "library": "x", "pdk_lock_hash": "lock",
                "gds_sha256": "gds", "magicrc_sha256": "rc",
                "magic_sources_sha256": {"deck": "deck"}, "magic_version": "v",
                "comparison_semantics": {"sweep_core_sha256": "core"}}
    source = {"main_sha256": "a" * 40, "sha256": "b" * 64}
    result = {"schema": core.CELL_SCHEMA, "family": "gf180mcu", "cell": "a",
              "cache_key": core.cell_key(identity, "a"), "magic_valid": True,
              "ours_valid": True, "agreement": True}
    row = cached.write_cell(tmp_path, "gf180mcu", "a", source, identity, result)
    with pytest.raises(ValueError, match="stale or invalid"):
        cached.validate_checkpoint(row, "gf180mcu", "a", dict(source, main_sha256="c" * 40), identity)
    with pytest.raises(ValueError, match="stale or invalid"):
        cached.validate_checkpoint(row, "gf180mcu", "a", source, dict(identity, gds_sha256="changed"))
    with pytest.raises(ValueError, match="stale or invalid"):
        cached.validate_checkpoint(row, "gf180mcu", "b", source, identity)
