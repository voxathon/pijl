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
