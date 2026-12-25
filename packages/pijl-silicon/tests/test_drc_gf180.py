"""GF180 CO.2 source-selector regression against immutable cached Magic.

Evidence-only disposition on exact main e497a1f4d1999447d8dfb26961af83f1ff41d087:
a fresh no-resume comparison recomputed pijl for all 229 inventory cells using
only the preserved fail-closed Magic cache (zero Magic workers).  The 88-file
product/comparator source fingerprint was
c1b87cb97a2fec0cc883f8f9eab750a47c0dc2a38b851e85c29d258ec8f82716.
Magic valid 229, pijl valid 229, exact count-and-location agreement 229,
count agreement 229, explicit RED 0, unknown/failure 0, and violations 0/0;
the ranked mismatch ledger was empty.  Invocation wall was 459.8699106829881 s.
Thus no owned GF180 rule correction is justified.  The next live DRC gap is
the separately owned sky130 route/injected met1.2 spacing work, not GF180.
Relevant non-slow tests passed: 159 passed, 16 deselected in 49.84 s.
This records corpus evidence only, not a stage, parity, freeze or sign-off claim.
"""
from pathlib import Path
import json
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pijl_silicon import drc  # noqa: E402
from pijl_silicon.drc.sweep.core import compare_cell, context, read_json  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CELL = "gf180mcu_fd_sc_mcu7t5v0__invz_3"
LOW_LV_M1 = "ndc,nsc,pdc,psc,ndic,pdic,pc/m1"
MAGIC_REF = "89de1ac198"


def _rule():
    return next(r for r in drc.gf180mcu.deck().rules if r.name == "CO.2")


def _cached_magic():
    evidence = ROOT / "evidence/drc_sweep"
    cell_path = evidence / "cells/gf180mcu" / (CELL + ".json")
    if cell_path.is_file():
        old = read_json(cell_path)
        assert old["identity"] == read_json(evidence / "identities/gf180mcu.json")
        cache = evidence / "magic_cache/gf180mcu" / (old["cache_key"] + ".json")
        return json.loads(cache.read_text(encoding="utf-8"))["magic"]

    # An independently branched repair must also test the exact handed-off
    # evidence before the publisher has integrated that evidence.  This reads
    # the immutable commit without changing any fixture or invoking Magic.
    prefix = "packages/pijl-silicon/evidence/drc_sweep/"
    def blob(name):
        command = ["git", "show", f"{MAGIC_REF}:{prefix}{name}"]
        return json.loads(__import__("subprocess").check_output(command))
    old = blob("cells/gf180mcu/" + CELL + ".json")
    cached = blob("magic_cache/gf180mcu/" + old["cache_key"] + ".json")
    assert cached["key"] == old["cache_key"]
    identity = context(Path("/opt/pdks"), "gf180mcu")
    # The curated CO.2 repair necessarily changes the translated-deck hash;
    # the Magic-side bytes, GDS, PDK and comparison implementation must not.
    old_identity = cached["identity"]
    for key, value in identity.items():
        if key != "comparison_semantics":
            assert old_identity[key] == value
    for key, value in identity["comparison_semantics"].items():
        if key != "translated_deck_sha256":
            assert old_identity["comparison_semantics"][key] == value
    return cached["magic"]


def test_co2_matches_installed_low_voltage_metal_plane_source():
    curated = _rule()
    translated = next(r for r in drc.gf180mcu.magic_deck().rules
                      if r.name == "magic.235")
    assert curated.layers == (LOW_LV_M1, LOW_LV_M1)
    assert (curated.kind, curated.layers, curated.value, curated.qualifier,
            curated.message) == (translated.kind, translated.layers,
                                 translated.value, translated.qualifier,
                                 translated.message)
    assert curated.value == 240


def test_co2_invz_3_cached_magic_exact_count_and_locations():
    current = compare_cell(Path("/opt/pdks"), "gf180mcu", CELL,
                           context(Path("/opt/pdks"), "gf180mcu"),
                           _cached_magic())
    assert current["magic_valid"] is True
    assert current["ours_valid"] is True
    assert current["agreement"] is True
    assert current["count_agreement"] is True
    assert current["magic_violations"] == []
    assert current["ours_violations"] == []
    assert current["magic_only_locations"] == []
    assert current["ours_only_locations"] == []


def test_co2_metal_plane_spacing_positive_and_exact_boundary_controls():
    # Exact two-contact excerpt from invz_3.  Raw allcont boxes are 15 nm
    # apart; source-declared pc/m1 images overlap and merge, hence no pair.
    raw_pair = [(6745, 1835, 6975, 2295), (6750, 1600, 6970, 1820)]
    metal_pair = [(6695, 1785, 7025, 2345), (6700, 1550, 7020, 1870)]
    raw_rule = drc.Rule("raw-control", "spacing", ("allcont", "allcont"),
                        250, qualifier="touching_ok")
    raw = drc.check(drc.Deck("raw", (raw_rule,)), {"allcont": raw_pair})
    assert [(v["box"], v["value"]) for v in raw["violations"]] == [
        ([6750, 1600, 6970, 1820], 15)]
    assert drc.check(drc.Deck("CO.2", (_rule(),)),
                     {LOW_LV_M1: metal_pair})["ok"] is True

    # Exact 240 nm is legal; 230 nm produces one deterministic diagnostic.
    boxes = [(0, 0, 220, 460)]
    exact = drc.check(drc.Deck("CO.2", (_rule(),)),
                      {LOW_LV_M1: boxes + [(460, 0, 680, 460)]})
    assert exact["ok"] is True
    short = drc.check(drc.Deck("CO.2", (_rule(),)),
                      {LOW_LV_M1: boxes + [(450, 0, 670, 460)]})
    assert [(v["box"], v["value"]) for v in short["violations"]] == [
        ([450, 0, 460, 460], 230)]
