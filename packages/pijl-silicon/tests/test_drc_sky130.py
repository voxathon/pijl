"""sky130 diode-contact binding against immutable cached Magic evidence.

Current-main cached-only disposition (main efa9194a63): all 446 cells,
including sky130_fd_sc_hd__diode_2, agree in exact counts and integer-nm
locations.  Magic/pijl LU.2 and LU.3 totals are 1455/1455 and 4312/4312;
one-sided locations are 0/0 for both rules.  No sky130 binding delta is
indicated.  This evidence-only disposition invokes no Magic and claims no
stage or parity.
"""
from collections import Counter
import json
from pathlib import Path
import subprocess

import pytest

from pijl_silicon.drc.sweep.cache import DEFAULT_CACHE, cache_identity
from pijl_silicon.drc.sweep.core import compare_cell


def _cached_cell(cell: str, tmp_path: Path) -> tuple[dict, dict]:
    result = compare_cell(
        "sky130", cell, Path("/opt/pdks"), cache_dir=DEFAULT_CACHE,
        output_dir=tmp_path,
    )
    assert result["cache_valid"] and result["magic_valid"] and result["pijl_valid"]
    assert result["schema"] == "pijl-silicon-drc-compare/3"
    assert result["pdk"] == "sky130"
    assert result["cell"] == cell
    assert result["cache_identity"] == cache_identity(
        "sky130", Path("/opt/pdks"), cache_dir=DEFAULT_CACHE
    )
    return result, result["ours"]["counts"]


def test_sky130_diode_2_licon_5a_is_source_contact_bound(tmp_path):
    result, ours = _cached_cell("sky130_fd_sc_hd__diode_2", tmp_path)
    assert result["agreement"] is True
    assert result["count_agreement"] is True
    assert result["location_agreement"] is True
    assert result["magic"]["counts"]["licon.5a"] == 0
    assert ours["licon.5a"] == 0
    assert result["magic_only_locations"] == []
    assert result["pijl_only_locations"] == []
    # Keep this rule explicitly RED-sensitive: a previous unbound diode contact
    # generated 16 pijl-only licon.5a violations in this exact cached cell.
    assert sum(ours.values()) == 7


def test_sky130_xor2_strict_cached_comparison_retained(tmp_path):
    result, ours = _cached_cell("sky130_fd_sc_hd__xor2_2", tmp_path)
    assert result["agreement"] is True
    assert result["count_agreement"] is True
    assert result["location_agreement"] is True
    assert ours["licon.5a"] == 0
    assert result["magic_only_locations"] == []
    assert result["pijl_only_locations"] == []
    assert sum(ours.values()) == 27


def test_sky130_diode_binding_source_is_unchanged():
    source = (
        Path(__file__).parents[1] / "src/pijl_silicon/drc/sky130.py"
    ).read_text()
    assert '"*pdiff":"pdiff_diode"' in source
    assert '"*ndiff":"ndiff_diode"' in source


def test_cached_diode_magic_payload_and_locations_are_unchanged(tmp_path):
    result, ours = _cached_cell("sky130_fd_sc_hd__diode_2", tmp_path)
    assert result["magic"]["valid"] is True
    assert Counter(result["magic"]["counts"]) == Counter({
        "LU.3": 5,
        "LU.2": 2,
        "licon.5a": 0,
    })
    assert Counter(ours) == Counter(result["magic"]["counts"])
    assert result["magic_only_locations"] == []
    assert result["pijl_only_locations"] == []
    assert result["magic_payload_sha256"]


def test_cache_is_the_only_magic_source_used_by_tests(monkeypatch):
    def forbidden_magic(*args, **kwargs):
        raise AssertionError("focused regression must not launch Magic")

    monkeypatch.setattr(subprocess, "run", forbidden_magic)
    result, _ = _cached_cell("sky130_fd_sc_hd__diode_2", Path(pytest.ensuretemp("unused")) if hasattr(pytest, "ensuretemp") else Path("/tmp/unused"))
    assert result["cache_valid"] is True
