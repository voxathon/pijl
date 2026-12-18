"""sky130 diode-contact binding against immutable cached Magic evidence."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

from pijl_silicon.drc import check
from pijl_silicon.drc.sky130 import _bind_ndiff_diode_contacts, deck
from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec
from pijl_silicon.drc.sweep.core import _oracle
from pijl_silicon.pdk import load
from pijl_silicon.pdk.gds_adapter import gds_polygons

ROOT = Path(__file__).resolve().parents[1]
CELL = "sky130_fd_sc_hd__diode_2"
NAND2 = "sky130_fd_sc_hd__nand2_1"
MAGIC_REF = "633cdfe3a9"


def _cached_diode_magic():
    evidence = ROOT / "evidence/drc_sweep"
    cell_path = evidence / "cells/sky130" / (CELL + ".json")
    if cell_path.is_file():
        old = json.loads(cell_path.read_text(encoding="utf-8"))
        cache = evidence / "magic_cache/sky130" / (old["cache_key"] + ".json")
        cached = json.loads(cache.read_text(encoding="utf-8"))
    else:
        # Read the handed-off immutable commit without changing evidence or
        # invoking Magic.  Independent repair branches predate integration.
        prefix = "packages/pijl-silicon/evidence/drc_sweep/"
        def blob(name):
            return json.loads(subprocess.check_output(
                ["git", "show", f"{MAGIC_REF}:{prefix}{name}"]))
        old = blob("cells/sky130/" + CELL + ".json")
        cached = blob("magic_cache/sky130/" + old["cache_key"] + ".json")
    assert cached["key"] == old["cache_key"]
    assert cached["cell"] == CELL
    assert cached["magic"]["valid"] is True
    assert cached["magic"]["drc_count"] == 1
    assert cached["magic"]["reason_ids"] == {"nwell.4": 1}
    assert cached["magic"]["violations"] == []
    assert old["ours_rule_counts"] == {"LU.2": 4, "licon.5a": 16}
    return cached


def _geometry(pdk, cell, *, bind=False):
    return gds_polygons(
        pdk, pdk.cell_gds_path, deck(), top=cell,
        resolver_binder=_bind_ndiff_diode_contacts if bind else None,
    )


def test_ndcbase_binding_preserves_source_sequence_and_excludes_only_ndicbase():
    resolver = DerivedLayerResolver(source_spec("sky130", "/opt/pdks"), {})
    original_ndic = resolver.definition_sequences["ndicbase"]
    original_ndc = resolver.definition_sequences["ndcbase"]
    _bind_ndiff_diode_contacts(resolver)
    revised = resolver.definition_sequences["ndcbase"]
    assert len(revised) == len(original_ndc) == 1
    assert revised[0].sources == original_ndc[0].sources
    assert revised[0].operations[:-1] == original_ndc[0].operations
    assert revised[0].operations[-1] == ("and-not", ("ndicbase",))
    assert resolver.definitions["ndcbase"] == revised[0]
    assert resolver.definition_sequences["ndicbase"] == original_ndic


def test_diode_2_cached_magic_exact_count_and_locations():
    current = compare_cell(Path("/opt/pdks"), "sky130", CELL,
                           context(Path("/opt/pdks"), "sky130"),
                           _cached_diode_magic(),
                           resolver_binder=_bind_ndiff_diode_contacts)
    assert current["magic_valid"] is True
    assert current["ours_valid"] is True
    assert current["agreement"] is True
    assert current["count_agreement"] is True
    assert current["ours_reason_counts"] == {"nwell.4": 1}
    assert current["magic_reason_counts"] == {"nwell.4": 1}
    assert current["ours_only_locations"] == []
    assert current["magic_only_locations"] == []
    assert [(v["reason_id"], v["box_nm"]) for v in current["ours_violations"]] == [
        ("nwell.4", ["-190", "1305", "1110", "2910"])]
    assert current["magic_violations"][0]["reason_id"] == "nwell.4"


def test_diode_binding_does_not_change_nand2_geometry_or_drc():
    pdk = load("sky130", root="/opt/pdks")
    baseline = _geometry(pdk, NAND2)
    bound = _geometry(pdk, NAND2, bind=True)
    assert bound.polygons == baseline.polygons
    assert bound.labels == baseline.labels
    assert bound.contact_images == baseline.contact_images
    assert bound.as_dict() == baseline.as_dict()
    translated = deck()
    before = check(translated, baseline.polygons, contact_images=baseline.contact_images)
    after = check(translated, bound.polygons, contact_images=bound.contact_images)
    assert after == before
