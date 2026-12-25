"""IHP imported-via binding against immutable cached Magic evidence.

Wake611 evidence-only disposition on main dbb22a983779683f79c11b468c9963d07f7b8f6a:
the complete 84-cell cached inventory was recomputed through the production
oracle entrypoint.  All 84 Magic and pijl results were valid; all 84 source-rule
count and integer-nm location comparisons agreed, with Magic 0 / pijl 0 total
violations and no RED or unknown cells.  Every cache schema, identity, key,
payload digest and Magic payload validated.  The preserved identity's comparator
hash b9cad59475249d5dde14486c3c4a32d17d719033f4a87b638e000e2ff5ed9423
differs from current 5e02445be9cf45853ca58739cec8e1356c997a3318b04123fedfbb3d1124a022;
the installed PDK/GDS/Magic sources, translated deck and sweep core still match.
No Magic was launched and no cache, historical result or IHP product bytes were
changed.  This is evidence only, not a stage, parity, freeze or sign-off claim.

Wake734 evidence-only disposition on main 7301973e97ddba359d1417139bba6f819854c586:
a fresh production-core recomputation of all 84 cells again found 84 valid Magic
and pijl results, exact source-rule counts and integer-nm locations for every
cell, Magic 0 / pijl 0 violations, and no RED, unknown or one-sided events.  All
84 cache schemas, identities, recomputed keys, payload digests and payloads
validated; the installed lock, GDS and all Magic sources matched.  Cache identity
is efedb3252432321fa893cab84f1ea24dec53dd056a9f0aa179c18cb80509c114; the
comparator, deck and sweep core identities are unchanged from Wake611.  The
temporary summary SHA256 is 4dcd9f70389a35fdcde504751690ba98aa4958d36db6e62ceeeb11f247140be4.
Shared+IHP+sweep tests: 145 passed.  No product correction was indicated and no
Magic, cache, evidence or PDK mutation occurred.  Evidence only; no protected claim.
"""
from collections import Counter
import copy
import json
from pathlib import Path

from pijl_silicon.drc import check
from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec
from pijl_silicon.drc.ihp_sg13g2 import _bind_via1_contact, deck
from pijl_silicon.drc.sweep.core import _oracle
from pijl_silicon.io import gds
from pijl_silicon.pdk import load
from pijl_silicon.pdk.gds_adapter import gds_polygons

ROOT = Path(__file__).resolve().parents[1]
CELL = "sg13g2_sdfbbp_1"
CACHE_KEY = "03515eeccf56ff3dd000384ba769d6963fb76c29e3f3724f371e6f87261fc70e"
CUTS = ([1790, 1645, 1980, 1835], [8685, 1520, 8875, 1710],
        [13090, 1595, 13280, 1785])


def _geometry(pdk, cell, *, bind=False):
    return gds_polygons(
        pdk, pdk.cell_gds_path, deck(), top=cell,
        resolver_binder=_bind_via1_contact if bind else None,
    )


def _ours_from_check(translated, geometry):
    result = check(
        translated, geometry.polygons, contact_images=geometry.contact_images)
    return {
        "valid": True,
        "violations": result["violations"],
        "by_rule": dict(sorted(Counter(
            v["rule"] for v in result["violations"]).items())),
        "executed_rules": [m["rule"] for m in result["metrics"]
                           if "kind" in m and "unsupported" not in m],
        "unsupported_rules": [m for m in result["metrics"] if "unsupported" in m],
    }


def _cached_magic():
    evidence = ROOT / "evidence/drc_sweep"
    old = json.loads((evidence / "cells/ihp-sg13g2" / (CELL + ".json")).read_text())
    cached = json.loads((evidence / "magic_cache/ihp-sg13g2" /
                         (CACHE_KEY + ".json")).read_text())
    assert cached["key"] == old["cache_key"] == CACHE_KEY
    assert cached["cell"] == CELL
    assert cached["magic"]["valid"] is True
    assert cached["magic"]["drc_count"] == 0
    assert cached["magic"]["violations"] == []
    assert old["ours_rule_counts"] == {
        "magic.465": 6, "magic.471": 1,
    }
    return cached


def test_via1_binding_uses_raw_cuts_and_preserves_edge_seal_exclusion():
    resolver = DerivedLayerResolver(source_spec("ihp-sg13g2", "/opt/pdks"), {})
    original = resolver.definitions["m2c"]
    original_sequence = resolver.definition_sequences["m2c"]
    _bind_via1_contact(resolver)
    definition = resolver.definitions["v1"]
    assert resolver.definition_sequences["v1"] == (definition,)
    assert definition.name == "v1"
    assert definition.lineno == original.lineno
    assert definition.sources == ("VIA1",)
    assert definition.operations == (("and-not", ("EDGESEAL",)),)
    assert resolver.definitions["m2c"] == original
    assert resolver.definition_sequences["m2c"] == original_sequence
    bound = resolver.with_geometry({
        "VIA1": [(0, 0, 190, 190), (1000, 0, 1190, 190)],
        "EDGESEAL": [(1000, 0, 1190, 190)],
    }, labels={})
    assert bound.selector("v1/m1").tolist() == [[0, 0, 190, 190]]
    assert bound.selector("v1/m2").tolist() == [[0, 0, 190, 190]]


def test_sdfbbp_1_cached_magic_exact_count_and_locations():
    cached = _cached_magic()
    compare, _ = _oracle()
    translated = deck()
    assert translated.resolver_binder is _bind_via1_contact
    pdk = load("ihp-sg13g2", root="/opt/pdks")
    geometry = _geometry(pdk, CELL)
    assert geometry.polygons["v1"] == CUTS
    assert geometry.polygons["v1/m1"] == CUTS
    assert geometry.polygons["v1/m2"] == CUTS
    assert geometry.contact_images["v1/m1"] == (
        (1780, 1595, 1990, 1885), (8675, 1470, 8885, 1760),
        (13080, 1545, 13290, 1835),
    )
    assert geometry.contact_images["v1/m2"] == (
        (1790, 1595, 1980, 1885), (8685, 1470, 8875, 1760),
        (13090, 1545, 13280, 1835),
    )
    ours = _ours_from_check(translated, geometry)
    count_ok, count_note = compare.agreement(translated, cached["magic"], ours)
    exact, location_note = compare.location_agreement(translated, cached["magic"], ours)
    magic_events, our_events, event_error = compare.location_events(
        translated, cached["magic"], ours)
    assert event_error is None
    assert count_ok is True, count_note
    assert exact is True, location_note
    assert ours["by_rule"] == {}
    assert ours["violations"] == []
    assert magic_events == our_events == Counter()


def test_sdfbbp_1_cached_magic_exact_through_production_oracle_entrypoint():
    cached = _cached_magic()
    compare, _ = _oracle()
    translated = compare.deck_for("ihp-sg13g2")
    ours = compare.ours(Path("/opt/pdks"), "ihp-sg13g2", CELL, translated)
    count_ok, count_note = compare.agreement(translated, cached["magic"], ours)
    exact, location_note = compare.location_agreement(translated, cached["magic"], ours)
    magic_events, our_events, event_error = compare.location_events(
        translated, cached["magic"], ours)
    assert event_error is None
    assert count_ok is True, count_note
    assert exact is True, location_note
    assert ours["valid"] is True
    assert ours["by_rule"] == {}
    assert ours["violations"] == []
    assert magic_events == our_events == Counter()


def test_via1_binding_does_not_change_inv_1_geometry_or_drc():
    pdk = load("ihp-sg13g2", root="/opt/pdks")
    baseline = _geometry(pdk, "sg13g2_inv_1")
    bound = _geometry(pdk, "sg13g2_inv_1", bind=True)
    assert bound.polygons == baseline.polygons
    assert bound.labels == baseline.labels
    assert bound.contact_images == baseline.contact_images
    assert bound.as_dict() == baseline.as_dict()
    translated = deck()
    before = check(translated, baseline.polygons, contact_images=baseline.contact_images)
    after = check(translated, bound.polygons, contact_images=bound.contact_images)
    assert after == before


def test_via2_binding_uses_raw_via2_not_preceding_via1_recipe():
    """Positive: Via1 cannot leak into *m3 through the Via2 short alias."""
    resolver = DerivedLayerResolver(source_spec("ihp-sg13g2", "/opt/pdks"), {})
    _bind_via1_contact(resolver)
    for alias in ("v2", "via2"):
        definition = resolver.definitions[alias]
        assert definition.sources == ("VIA2",)
        assert definition.operations == (("and-not", ("EDGESEAL",)),)
        assert resolver.definition_sequences[alias] == (definition,)
    bound = resolver.with_geometry({
        "VIA1": [(1000, 0, 1190, 190)],
        "VIA2": [(0, 0, 190, 190), (2000, 0, 2190, 190)],
        "EDGESEAL": [(2000, 0, 2190, 190)],
    }, labels={})
    assert bound.selector("v2").tolist() == [[0, 0, 190, 190]]
    assert bound.selector("*m3").tolist() == [[0, 0, 190, 190]]
    assert bound.selector("*m2").tolist() == [
        [0, 0, 190, 190], [1000, 0, 1190, 190],
    ]


def test_via2_binding_keeps_export_recipe_and_via5_mim_negative_controls():
    """Negative: output paint and source exclusions are not weakened."""
    resolver = DerivedLayerResolver(source_spec("ihp-sg13g2", "/opt/pdks"), {})
    original = resolver.definitions["m3c"]
    original_sequence = resolver.definition_sequences["m3c"]
    _bind_via1_contact(resolver)
    assert resolver.definitions["m3c"] == original
    assert resolver.definition_sequences["m3c"] == original_sequence
    assert any(operation[0] == "grow" for operation in original.operations)
    bound = resolver.with_geometry({
        "VIA5": [(0, 0, 190, 190), (1000, 0, 1190, 190)],
        "MIM": [(0, 0, 190, 190)],
        "EDGESEAL": [(1000, 0, 1190, 190)],
    }, labels={})
    assert bound.selector("v5").size == 0
    assert bound.selector("via5").size == 0


def _boundary(layer, datatype, box):
    x0, y0, x1, y1 = box
    points = ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))
    return gds.GDSElement([
        gds.GDSRecord(gds.BOUNDARY, 0),
        gds.GDSRecord(gds.LAYER, 2, int(layer).to_bytes(2, "big")),
        gds.GDSRecord(gds.DATATYPE, 2, int(datatype).to_bytes(2, "big")),
        gds.GDSRecord(gds.XY, 3, b"".join(
            int(value).to_bytes(4, "big", signed=True)
            for point in points for value in point)),
        gds.GDSRecord(gds.ENDEL, 0),
    ])


def test_injected_metal1_spacing_matches_proctor_exact_boxes(tmp_path):
    """PROCTOR BITE A: IHP M1.b, two records at the injected 100 nm gap."""
    cell = "sg13g2_inv_1"
    source = gds.read(load("ihp-sg13g2", Path("/opt/pdks")).cell_gds_path)
    structure = copy.deepcopy(source.structure(cell))
    assert source.units == (0.001, 1e-09)  # one database unit is one nm
    structure.elements.extend([
        _boundary(8, 0, (1300, 1400, 1600, 1750)),
        _boundary(8, 0, (1300, 1850, 1600, 2200)),
    ])
    injected = gds.GDSLibrary(
        prefix=copy.deepcopy(source.prefix), structures=[structure],
        suffix=copy.deepcopy(source.suffix), padding=source.padding)
    path = tmp_path / "ihp-m1b-spacing.gds"
    gds.write(injected, path)

    compare, _ = _oracle()
    translated = deck()
    clean = compare.ours(Path("/opt/pdks"), "ihp-sg13g2", cell, translated)
    assert clean["valid"] is True and clean["by_rule"] == {}
    ours = compare.ours(Path("/opt/pdks"), "ihp-sg13g2", cell, translated, gds=path)
    assert ours["valid"] is True
    assert ours["by_rule"] == {"M1.b": 2}
    assert [(v["rule"], v["box"]) for v in ours["violations"]] == [
        ("M1.b", [1300, 1670, 1600, 1750]),
        ("M1.b", [1300, 1850, 1600, 1930]),
    ]
    # Verbatim outside-proctor Magic observations (chatter 193079ad9c).
    magic = {
        "valid": True,
        "drc_count": 2,
        "reason_ids": ["M1.b", "M1.b"],
        "reasons": ["Metal1 spacing < 36 (M1.b)"] * 2,
        "violations": [
            {"reason_id": "M1.b", "box_nm": [1300, 1670, 1600, 1750]},
            {"reason_id": "M1.b", "box_nm": [1300, 1850, 1600, 1930]},
        ],
    }
    assert compare.agreement(translated, magic, ours)[0] is True
    assert compare.location_agreement(translated, magic, ours)[0] is True
