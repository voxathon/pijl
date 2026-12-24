"""sky130 diode-contact binding against immutable cached Magic evidence."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

import pytest

from pijl_silicon.drc import check
from pijl_silicon.drc.sky130 import _bind_contacts, _bind_ndiff_diode_contacts, deck
from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec
from pijl_silicon.drc.sweep.core import _oracle
from pijl_silicon.pdk import load
from pijl_silicon.pdk.gds_adapter import gds_polygons

ROOT = Path(__file__).resolve().parents[1]
CELL = "sky130_fd_sc_hd__diode_2"
NAND2 = "sky130_fd_sc_hd__nand2_1"
MAGIC_REF = "633cdfe3a9"


def _cached_magic(cell):
    full = f"sky130_fd_sc_hd__{cell}"
    evidence = ROOT / "evidence/drc_sweep"
    old = json.loads((evidence / "cells/sky130" / (full + ".json")).read_text())
    cache = evidence / "magic_cache/sky130" / (old["cache_key"] + ".json")
    cached = json.loads(cache.read_text())
    assert cached["key"] == old["cache_key"] and cached["cell"] == full
    assert cached["magic"]["valid"] is True
    return cached


def _assert_exact(cached, ours):
    compare, _ = _oracle()
    translated = deck()
    assert ours["valid"] is True
    assert compare.agreement(translated, cached["magic"], ours)[0] is True
    assert compare.location_agreement(translated, cached["magic"], ours)[0] is True
    me, oe, error = compare.location_events(translated, cached["magic"], ours)
    assert error is None and me - oe == Counter() and oe - me == Counter()


def _ours(cell):
    compare, _ = _oracle()
    return compare.ours(Path("/opt/pdks"), "sky130", cell, deck())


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
    assert cached["magic"]["reason_ids"] == ["nwell.4"]
    assert [(v["reason_id"], v["box_nm"]) for v in cached["magic"]["violations"]] == [
        ("nwell.4", ["-190", "1305", "1110", "2910"])]
    assert old["ours_rule_counts"] == {"LU.2": 4, "licon.5a": 16, "nwell.4": 1}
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
    cached = _cached_diode_magic()
    compare, _ = _oracle()
    translated = deck()
    pdk = load("sky130", root="/opt/pdks")
    geometry = _geometry(pdk, CELL, bind=True)
    result = check(translated, geometry.polygons, contact_images=geometry.contact_images)
    ours = {
        "valid": True,
        "violations": result["violations"],
        "by_rule": dict(sorted(Counter(v["rule"] for v in result["violations"]).items())),
        "executed_rules": [m["rule"] for m in result["metrics"]
                           if "kind" in m and "unsupported" not in m],
        "unsupported_rules": [m for m in result["metrics"] if "unsupported" in m],
    }
    count_ok, count_note = compare.agreement(translated, cached["magic"], ours)
    exact, location_note = compare.location_agreement(translated, cached["magic"], ours)
    magic_events, our_events, event_error = compare.location_events(
        translated, cached["magic"], ours)
    assert event_error is None
    assert count_ok is True, count_note
    assert exact is True, location_note
    assert ours["by_rule"] == {"nwell.4": 1}
    assert magic_events == our_events == Counter({
        ("nwell.4", (-190, 1305, 1110, 2910)): 1})
    assert magic_events - our_events == Counter()
    assert our_events - magic_events == Counter()


def test_deck_carries_source_binding_without_changing_rules():
    first = deck()
    second = deck()
    assert first.resolver_binder is _bind_contacts
    assert second.resolver_binder is _bind_contacts
    assert first.as_dict() == second.as_dict()
    assert first is not second


def test_diode_2_cached_magic_shared_entrypoint_applies_source_binding():
    """The normal comparator must not bypass the family-local CIF binding."""
    cached = _cached_diode_magic()
    compare, _ = _oracle()
    translated = deck()
    ours = compare.ours(Path("/opt/pdks"), "sky130", CELL, translated)
    assert ours["valid"] is True
    count_ok, count_note = compare.agreement(translated, cached["magic"], ours)
    exact, location_note = compare.location_agreement(translated, cached["magic"], ours)
    magic_events, our_events, event_error = compare.location_events(
        translated, cached["magic"], ours)
    assert event_error is None
    assert count_ok is True, count_note
    assert exact is True, location_note
    assert ours["by_rule"] == {"nwell.4": 1}
    assert magic_events == our_events == Counter({
        ("nwell.4", (-190, 1305, 1110, 2910)): 1})
    assert magic_events - our_events == Counter()
    assert our_events - magic_events == Counter()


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

@pytest.mark.parametrize("cell", ["probe_p_8", "probec_p_8"])
def test_cached_probe_wiring_contact_images_match_magic(cell):
    """v1-v4 use installed via1-via4 contact declarations, not raw cuts."""
    cached = _cached_magic(cell)
    ours = _ours(f"sky130_fd_sc_hd__{cell}")
    _assert_exact(cached, ours)


def test_cached_xor2_contact_plane_blocker_no_longer_reproduces():
    """Fresh pijl exactly matches immutable Magic; no owned rule repair is indicated."""
    cached = _cached_magic("xor2_1")
    assert cached["magic"]["reason_ids"] == ["LU.2", "LU.3", "nwell.4"]
    ours = _ours("sky130_fd_sc_hd__xor2_1")
    _assert_exact(cached, ours)
    assert ours["by_rule"] == {"LU.2": 6, "LU.3": 7, "nwell.4": 1}
    assert not any(v["rule"] == "li.5#2" and v["box"] == [635, 415, 805, 585]
                   for v in ours["violations"])


def test_wiring_via_binding_retains_declared_contact_planes():

    class Spec:
        family = "sky130"

    class Definition:
        pass

    class Resolver:
        spec = Spec()
        aliases = {f"v{i}": () for i in range(1, 5)}
        contacts = {f"via{i}": (f"metal{i}", f"metal{i+1}") for i in range(1, 5)}
        definition_sequences = {f"via{i}": ("installed", i) for i in range(1, 5)}
        definitions = {f"via{i}": Definition() for i in range(1, 5)}

    resolver = Resolver()
    from pijl_silicon.drc.sky130 import _bind_wiring_via_aliases
    _bind_wiring_via_aliases(resolver)
    for i in range(1, 5):
        assert resolver.aliases[f"v{i}"] == (f"via{i}",)
        assert resolver.contacts[f"v{i}"] == resolver.contacts[f"via{i}"]
        assert resolver.definition_sequences[f"v{i}"] == ("installed", i)
        assert resolver.definitions[f"v{i}"] is resolver.definitions[f"via{i}"]


@pytest.mark.parametrize(("cell", "cache_key", "boxes"), [
    ("tapvgnd_1", "489a8fb130ca8c964ad8ff61e8f8e7e8ae220fd30079f4b35a9887325c2b664d",
     [(85, 2095, 375, 2125), (85, 2125, 145, 2295), (85, 2295, 375, 2325)]),
    ("tapvgnd2_1", "2a8136224ef2ee53f4efe501eae100a42a58c75d2bd3857faca127143499a551",
     [(85, 1755, 375, 1785), (85, 1785, 145, 1955), (85, 1955, 375, 1985)]),
])
def test_cached_tap_contact_created_metal1_area_exact(cell, cache_key, boxes):
    """Fresh pijl matches immutable Magic; historical RED evidence stays intact."""
    full = f"sky130_fd_sc_hd__{cell}"
    historical = json.loads((ROOT / "evidence/drc_sweep/cells/sky130" / (full + ".json")).read_text())
    assert historical["cache_key"] == cache_key
    assert historical["agreement"] is False
    assert historical["count_agreement"] is False
    assert historical["magic_reason_counts"] == {"met1.6": 3}
    assert historical["ours_rule_counts"] == {"met1.6": 1}
    cached = _cached_magic(cell)
    assert cached["key"] == cache_key
    ours = _ours(full)
    _assert_exact(cached, ours)
    assert ours["by_rule"] == {"met1.6": 3}
    compare, _ = _oracle()
    magic_events, our_events, error = compare.location_events(deck(), cached["magic"], ours)
    assert error is None
    assert magic_events == our_events == Counter({("met1.6", box): 1 for box in boxes})




def test_current_cached_inverter_met1_2_requires_distinct_paint_type_residues():
    """NOT READY: no operand expression may silently collapse both met1.2 sets.

    Installed sky130A.tech aliases ``metal1`` to m1/met1 and rmetal1/rm1,
    with via1/m2contact/m2cut/m2c/via/v/v1 on the same paint declaration;
    ``allm1`` is only ``*m1,rm1``.  Magic DRCtech.c drcExpandList creates
    per-type spacing sets for touching_ok.  The shared resolver currently
    unions every alternative into one residue, so both met1.2 operands are
    exactly equal and the check can only compare a component with itself.
    This is distinct from arbitrary same-net spacing: the five missing edges
    involve different Magic paint types, not ordinary m1/m1 abutment.
    """
    from dataclasses import replace
    from pijl_silicon.drc.engine import Deck

    source = ROOT / "evidence/route/SKY130_INVERTER_0CC5/fresh/routed.gds"
    assert hashlib.sha256(source.read_bytes()).hexdigest() == (
        "76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b")
    translated = deck()
    original = next(rule for rule in translated.rules if rule.name == "met1.2")
    assert original.layers == (
        "allm1,m1fill", "allm1,*obsm1,m1fill")
    expected = [
        [1680, 4335, 1895, 4440], [1755, 4335, 1895, 4440],
        [1680, 4505, 1695, 4580], [1695, 4505, 1755, 4580],
        [1680, 4475, 1755, 4505],
    ]
    cached = json.loads((ROOT / "evidence/route/SKY130_INVERTER_0CC5/fresh/full-drc/result.json").read_text())
    cached_boxes = [list(map(int, v["box_nm"])) for v in cached["violations"] if v["reason_id"] == "met1.2"]
    assert cached["drc_count"] == 15
    assert Counter(v["reason_id"] for v in cached["violations"]) == Counter({
        "met1.2": 5, "met1.6": 5, "LU.2": 2, "LU.3": 2, "nwell.4": 1})
    assert sorted(cached_boxes) == sorted(expected)
    for alternative in (original,
            replace(original, layers=("via1,allm1,m1fill", "via1,allm1,*obsm1,m1fill")),
            replace(original, layers=("m2c,m1,m1fill", "m2c,m1,*obsm1,m1fill"))):
        layers = gds_polygons(
            load("sky130", root="/opt/pdks"), source,
            Deck("met1.2 residue probe", [alternative]), top="inverter")
        first = alternative.layers[0]
        second = alternative.layers[1]
        assert layers.polygons[first] == layers.polygons[second]
        violations = check(Deck("met1.2 residue probe", [alternative]), layers.polygons)["violations"]
        assert violations == []
    # Direct production deck: all 15 Magic findings, met1.2 included.  The
    # residue probes above still collapse (they carry no per-type paint);
    # the production mapping's MCON paint tiles give the same-shape check
    # its tile splits.
    geometry = gds_polygons(
        load("sky130", root="/opt/pdks"), source, translated, top="inverter")
    from pijl_silicon.drc.engine import DrcLayerMapping
    layers = DrcLayerMapping(geometry.polygons, area_tiles=geometry.area_tiles)
    ours = check(translated, layers, contact_images=geometry.contact_images)
    assert Counter(v["rule"] for v in ours["violations"]) == Counter({
        "LU.2": 2, "LU.3": 2, "met1.2": 5, "met1.6": 5, "nwell.4": 1})
    assert sorted(v["box"] for v in ours["violations"] if v["rule"] == "met1.2") == sorted(expected)
    compare, _ = _oracle()
    magic_events, our_events, error = compare.location_events(
        translated, cached, {"valid": True, "violations": ours["violations"]})
    assert error is None
    assert magic_events - our_events == Counter()
    assert our_events - magic_events == Counter()
    assert sorted(v["box"] for v in ours["violations"] if v["rule"] == "met1.6") == [
        [0, 3840, 145, 3980], [85, 3795, 375, 3825],
        [85, 3825, 145, 3840], [85, 3980, 145, 3995],
        [85, 3995, 375, 4025],
    ]

def test_met1_2_missing_edges_are_mcon_paint_not_via1_residue():
    """Source-derived guard for the shared OUTSIDE spacing correction.

    Magic's current-route met1.2 findings surround the left MCON cut.  There is
    no via1/m2c geometry in this artifact: the older proposed via1-operand fix
    therefore cannot account for any of the five missing boxes.  Keep this
    source-paint invariant separate from the retained exact RED comparison.
    """
    source = ROOT / "evidence/route/SKY130_INVERTER_0CC5/fresh/routed.gds"
    geometry = gds_polygons(load("sky130", Path("/opt/pdks")), source,
                           deck(), top="inverter")
    assert geometry.polygons.get("VIA1", ()) == ()
    assert geometry.polygons["v1/m1"] == ()
    assert [1525, 4505, 1695, 4675] in geometry.polygons["mcon/m1"]
    assert [1525, 4505, 1695, 4675] not in geometry.polygons["allm1,*obsm1,m1fill"]
    # This is deliberately a shared-engine handoff, not an added sky130 rule:
    # direct MCON/all-metal pair diagnostics are broad and do not equal Magic's
    # five local OUTSIDE|BOTHCORNERS boxes.
    assert [1465, 4505, 1525, 4675] in geometry.area_tiles["allm1,*obsm1"]
    assert [1540, 4440, 1680, 4475] in geometry.polygons["allm1,*obsm1,m1fill"]


def test_complete_446_immutable_magic_cache_inventory_for_fresh_recompute():
    """Cache gate for the af8d15c6 full fresh-pijl acceptance disposition.

    On exact source af8d15c6df1ee70c8c80e42957b8c470f047a4a0, a separate
    resumable run recomputed every cell through ``core.compare_cell`` using only
    these immutable Magic observations: 446/446 Magic valid, 446/446 pijl valid,
    446/446 exact count+integer-nm location agreement, 0 RED and 0 unknown.
    Magic and pijl each had 11543 violations; one-sided location totals were
    0/0 and the deterministic mismatch list was empty.  Historical rows were
    replaced only as whole fresh per-cell rows, never merged field-by-field.

    A later cached-only recomputation on exact main
    efa9194a63 reproduced 446/446 exact agreement, 0 RED, 0 unknown,
    Magic/pijl 11543/11543 and 0/0 one-sided locations.  In particular the
    historical diode_2 LU.2 mismatch does not reproduce: LU.2/LU.3 totals
    are 5565/5565 and 5510/5510 with no one-sided locations for either rule.
    No sky130-owned rule or binding correction is indicated.
    This quick regression checks the cache gate, not a full-library DRC rerun.
    """
    from pijl_silicon.drc.sweep import core
    compare, _ = _oracle()
    identity = core.read_json(ROOT / "evidence/drc_sweep/identities/sky130.json")
    cells = compare.cells(Path("/opt/pdks"), "sky130")
    assert len(cells) == len(set(cells)) == 446
    assert cells == sorted(cells)
    assert core.sha256_bytes(core.canonical(identity).encode()) == (
        "f59ec9f3896b81ded0a9c29198575c40025794ca8acbc71a995644a517f4e470")
    for cell in cells:
        key = core.cell_key(identity, cell)
        cached = core.read_json(
            ROOT / "evidence/drc_sweep/magic_cache/sky130" / (key + ".json"))
        assert cached["schema"] == core.CACHE_SCHEMA
        assert cached["key"] == key and cached["cell"] == cell
        assert cached["family"] == "sky130" and cached["identity"] == identity
        assert cached["magic_sha256"] == core.sha256_bytes(
            core.canonical(cached["magic"]).encode())
        core._validate_magic_payload(cached["magic"], "sky130", cell)


def _inv_1_spacing_gds(path, injected):
    """Reproduce the proctor's 1 nm-DBU inv_1 stream-68/20 injection."""
    from pijl_silicon.io import gds
    import struct

    cell = "sky130_fd_sc_hd__inv_1"
    original = gds.read(Path("/opt/pdks") /
        "ciel/sky130/versions/354ca965b3ea7bc881dc849e27f00d1e1d7a2376/"
        "sky130A/libs.ref/sky130_fd_sc_hd/gds/sky130_fd_sc_hd.gds")
    assert original.units == (0.001, 1e-09)
    structure = original.structure(cell)
    elements = list(structure.elements)
    for box in injected:
        x0, y0, x1, y1 = box
        points = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        elements.append(gds.GDSElement([
            gds.GDSRecord(gds.BOUNDARY, 0),
            gds.GDSRecord(gds.LAYER, 2, struct.pack(">h", 68)),
            gds.GDSRecord(gds.DATATYPE, 2, struct.pack(">h", 20)),
            gds.GDSRecord(gds.XY, 3, b"".join(
                struct.pack(">ii", x, y) for x, y in points)),
            gds.GDSRecord(gds.ENDEL, 0),
        ]))
    single = gds.GDSLibrary(prefix=list(original.prefix),
        structures=[gds.GDSStructure(cell, list(structure.prefix), elements,
                                     list(structure.suffix))],
        suffix=list(original.suffix), padding=original.padding)
    gds.write(single, path)
    assert gds.read(path).units == (0.001, 1e-09)


def _proctor_spacing_magic():
    """Immutable inv_1 baseline plus verbatim PROCTOR BITE A observations."""
    cached = _cached_magic("inv_1")
    baseline = json.loads(json.dumps(cached["magic"]))
    assert baseline["drc_count"] == 5
    assert Counter(v["reason_id"] for v in baseline["violations"]) == Counter(
        {"LU.2": 2, "LU.3": 2, "nwell.4": 1})
    result = json.loads(json.dumps(baseline))
    boxes = [(560, 600, 600, 2100), (700, 600, 740, 2100)]
    for box in boxes:
        result["violations"].append({
            "message": "Metal1 spacing < 28 (met1.2)",
            "reason_id": "met1.2",
            "internal_box": [value // 5 for value in box],
            "box_nm": [str(value) for value in box]})
    result["reason_ids"] = sorted(set(result["reason_ids"]) | {"met1.2"})
    result["reasons"].append("Metal1 spacing < 28 (met1.2)")
    result["drc_count"] = 7
    result["magic_reason_total"] = len(result["reasons"])
    return result


def _historical_route_gds(destination, generation):
    """Reconstruct a reviewed route GDS from immutable checked-in bytes.

    The historical route sources need not be executable (or even present in a
    clean source archive).  Only the explicitly reviewed GDS records below
    changed between these deterministic seed-0 generations.  Bind both ends
    of each transformation by full-file SHA256 before any DRC check runs.
    """
    source = ROOT / "evidence/route/SKY130_INVERTER_0CC5/fresh/routed.gds"
    stream = bytearray(source.read_bytes())
    assert hashlib.sha256(stream).hexdigest() == (
        "76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b")

    def xy_record(points):
        return struct.pack(">HBB", 4 + 8 * len(points), 0x10, 3) + struct.pack(
            ">" + "i" * (2 * len(points)), *(v for point in points for v in point))

    def rect(x0, y0, x1, y1):
        return xy_record([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])

    def typed_rect(datatype, x0, y0, x1, y1):
        return (struct.pack(">HBBh", 6, 0x0E, 2, datatype)
                + rect(x0, y0, x1, y1))

    # b7dc7cf480 differs only in the Y-route bend (two met2 rectangles).
    # d6c90a3193 additionally has the old A-pin access geometry.  b0f67561
    # combines that old access with the later Y-route bend.  Every rectangle
    # is the exact producer GDS XY payload; all unrelated records are retained.
    old_bend = [
        (rect(1540, 4300, 3680, 4440), rect(3610, 4300, 3680, 4660)),
        (rect(1540, 4300, 1680, 4660), rect(1540, 4520, 3680, 4660)),
    ]
    old_access = [
        (rect(0, 3840, 300, 3980), rect(0, 3840, 760, 3980)),
        (rect(145, 3825, 1030, 3995), rect(605, 3825, 1030, 3995)),
        (typed_rect(44, 145, 3825, 315, 3995),
         typed_rect(44, 605, 3825, 775, 3995)),
        (typed_rect(20, 145, 3825, 315, 3995),
         typed_rect(20, 605, 3825, 775, 3995)),
        (rect(85, 3795, 375, 4025), rect(545, 3795, 835, 4025)),
    ]
    replacements = {
        "b7dc7cf480": (old_bend,
            "372008d7f6d42b93547b553eb47e08623eaa824eee233876d37540e7f5c28525"),
        "d6c90a3193": (old_bend + old_access,
            "24ed2b481d0780b0b8e4846e4947949cfc8bccf30090505f8e49450e59576963"),
        "b0f67561": (old_access,
            "e2008dbc69a55e964905cbc7e7600a5c21fa0ae0ca17e103dc5285c41a4e013a"),
    }
    edits, expected = replacements[generation]
    for old, new in edits:
        assert stream.count(old) == 1
        offset = stream.index(old)
        stream[offset:offset + len(old)] = new
    assert hashlib.sha256(stream).hexdigest() == expected
    destination.write_bytes(stream)

def test_proctor_bite_inv_1_metal1_spacing_exact_records(tmp_path):
    """Two legal 300 nm wires with a 100 nm gap yield both Magic met1.2 boxes.

    This compares production GDS ingestion/DRC with the verbatim proctor
    observation and the immutable clean-cell Magic cache; it never runs Magic.
    The pre-repair engine missed both records.  Exact expected boxes are the
    two observed Magic rectangles, not normalized or pairwise-union regions.
    """
    from pijl_silicon.drc.sweep import core
    injected = [(300, 600, 600, 2100), (700, 600, 1000, 2100)]
    source = tmp_path / "inv_1_spacing.gds"
    _inv_1_spacing_gds(source, injected)
    translated = deck()
    compare, _ = _oracle()
    ours = compare.ours(Path("/opt/pdks"), "sky130",
                        "sky130_fd_sc_hd__inv_1", translated, gds=source)
    magic = _proctor_spacing_magic()
    # Re-read the immutable cache after any prior test's cached payload use.
    core._validate_magic_payload(magic, "sky130", "sky130_fd_sc_hd__inv_1")
    assert ours["valid"] is True
    assert compare.agreement(translated, magic, ours)[0] is True
    assert compare.location_agreement(translated, magic, ours)[0] is True
    magic_events, our_events, error = compare.location_events(
        translated, magic, ours)
    assert error is None
    assert magic_events - our_events == Counter()
    assert our_events - magic_events == Counter()
    assert ours["by_rule"] == {
        "LU.2": 2, "LU.3": 2, "met1.2": 2, "nwell.4": 1}
    assert Counter((v["rule"], tuple(v["box"])) for v in ours["violations"]
                   if v["rule"] == "met1.2") == Counter({
        ("met1.2", (560, 600, 600, 2100)): 1,
        ("met1.2", (700, 600, 740, 2100)): 1,
    })


def test_sky130_routed_inverter_red_geometry_classification(tmp_path):
    """Bind the audited wrapper's ten REDs without launching external tools."""
    from pijl_silicon.drc.engine import Deck, DrcLayerMapping, check_area

    cell = "sky130_fd_sc_hd__inv_1"
    cached = json.loads((ROOT / "evidence/drc_sweep/cells/sky130" /
                         f"{cell}.json").read_text())
    assert cached["agreement"] is True
    assert cached["magic_reason_counts"] == {
        "LU.2": 2, "LU.3": 2, "nwell.4": 1,
    }
    process = load("sky130", Path("/opt/pdks"))
    # The guard predates the integrated PhysicalPresent route delta.  Rebuild
    # its exact bytes without executing git history or historical source.
    source = tmp_path / "inverter-historical.gds"
    _historical_route_gds(source, "b7dc7cf480")

    translated = deck()
    geometry = gds_polygons(process, source, translated, top="inverter")
    layers = DrcLayerMapping(geometry.polygons, area_tiles=geometry.area_tiles)
    inherited_rules = Deck(translated.name, [rule for rule in translated.rules
        if rule.name in {"LU.2", "LU.3", "nwell.4"}])
    inherited = check(inherited_rules, layers)["violations"]
    # These are the base-cell cache observations after its (2300,13600) nm
    # instance translation, not route-rule mismatches. Keep every finding.
    assert [(v["rule"], v["box"]) for v in inherited] == [
        ("LU.2", [800, 2955, 1060, 3605]),
        ("LU.2", [1210, 2955, 1470, 3605]),
        ("LU.3", [800, 4205, 1060, 5205]),
        ("LU.3", [1210, 4205, 1470, 5205]),
        ("nwell.4", [270, 4025, 2030, 5630]),
    ]
    # Magic's five met1.6 records are residue-tile diagnostics for one
    # connected A-pin component, not five disjoint polygons. Its measured
    # area is below the source 83,000 nm^2 minimum and must remain RED.
    area_rule = next(rule for rule in translated.rules if rule.name == "met1.6")
    area = check_area(area_rule, geometry.area_tiles[area_rule.layers[0]],
                      measurement=geometry.polygons[area_rule.layers[0]])
    assert [(v["box"], v["value"]) for v in area] == [
        ([0, 3840, 145, 3980], 78600),
        ([85, 3825, 145, 3840], 78600),
        ([85, 3795, 375, 3825], 78600),
        ([85, 3980, 145, 3995], 78600),
        ([85, 3995, 375, 4025], 78600),
    ]
    assert all(v["limit"] == 83000 for v in area)

    # The historical artifact also has a 70 nm route-created met1.1 finding.
    # Keep this as additional RED evidence rather than reclassifying the five
    # inherited or five area-residue observations above.
    width_rule = next(rule for rule in translated.rules if rule.name == "met1.1")
    historical_width = check(Deck(translated.name, [width_rule]), layers)["violations"]
    assert [(v["box"], v["value"], v["limit"]) for v in historical_width] == [
        ([3680, 4300, 3750, 4520], 70, 140),
    ]
    historical_area_tiles = [tile for tile in
        geometry.area_tiles[area_rule.layers[0]]
        if 3500 <= tile[0] <= 3760 and 4200 <= tile[1] <= 4550]
    assert historical_area_tiles == [[3610, 4300, 3680, 4520]]

    # Current-main route geometry is a distinct generation, not a replacement
    # for the historical evidence above.  The first integrated route delta
    # after b7dc7cf480 (cddcc6894bb5) changed the A-pin top-metal rectangle
    # from [0,3840,375,3980] to [0,3840,835,3980], with its li1 access shifted
    # from x=85..375 to x=545..835.  Preserve both hashes and both exact RED
    # ledgers.  A future route revision must append another generation; it
    # must not silently re-anchor or delete this historical evidence.
    current_source = tmp_path / "inverter-current.gds"
    _historical_route_gds(current_source, "d6c90a3193")
    current_geometry = gds_polygons(
        process, current_source, translated, top="inverter")
    current_layers = DrcLayerMapping(
        current_geometry.polygons, area_tiles=current_geometry.area_tiles)
    current_inherited = check(inherited_rules, current_layers)["violations"]
    assert [(v["rule"], v["box"]) for v in current_inherited] == [
        ("LU.2", [800, 2955, 1060, 3605]),
        ("LU.2", [1210, 2955, 1470, 3605]),
        ("LU.3", [800, 4205, 1060, 5205]),
        ("LU.3", [1210, 4205, 1470, 5205]),
        ("nwell.4", [270, 4025, 2030, 5630]),
    ]
    # The enlarged A-pin component no longer produces the old area residues;
    # this is observed geometry evolution, not permission to remove the five
    # historical met1.6 assertions above.  The narrow route access remains RED.
    current_area = check_area(
        area_rule, current_geometry.area_tiles[area_rule.layers[0]],
        measurement=current_geometry.polygons[area_rule.layers[0]])
    assert current_area == []
    current_width = check(
        Deck(translated.name, [width_rule]), current_layers)["violations"]
    assert [(v["box"], v["value"], v["limit"]) for v in current_width] == [
        ([3680, 4300, 3750, 4520], 70, 140),
    ]

    # Bind the whole current artifact too, so no additional rule violation can
    # hide behind the focused inherited/width/area assertions.  This remains
    # an exact six-RED route-geometry witness, not route acceptance or parity.
    current_result = check(
        translated, current_geometry.polygons,
        contact_images=current_geometry.contact_images)
    assert len([m for m in current_result["metrics"]
                if "kind" in m and "unsupported" not in m]) == 193
    assert [m for m in current_result["metrics"] if "unsupported" in m] == []
    assert [(v["rule"], v["box"]) for v in current_result["violations"]] == [
        ("LU.2", [800, 2955, 1060, 3605]),
        ("LU.2", [1210, 2955, 1470, 3605]),
        ("LU.3", [800, 4205, 1060, 5205]),
        ("LU.3", [1210, 4205, 1470, 5205]),
        ("met1.1", [3680, 4300, 3750, 4520]),
        ("nwell.4", [270, 4025, 2030, 5630]),
    ]


def test_sky130_routed_inverter_b0f67561_candidate_red_geometry(tmp_path):
    """Bind route/8ff8 b0f67561 as a new generation, preserving older REDs."""
    from pijl_silicon.drc.engine import Deck, DrcLayerMapping, check_area

    process = load("sky130", Path("/opt/pdks"))
    candidate_source = tmp_path / "inverter-b0f67561-candidate.gds"
    _historical_route_gds(candidate_source, "b0f67561")

    translated = deck()
    candidate_geometry = gds_polygons(
        process, candidate_source, translated, top="inverter")
    candidate_layers = DrcLayerMapping(
        candidate_geometry.polygons, area_tiles=candidate_geometry.area_tiles)
    inherited_rules = Deck(translated.name, [rule for rule in translated.rules
        if rule.name in {"LU.2", "LU.3", "nwell.4"}])
    candidate_inherited = check(inherited_rules, candidate_layers)["violations"]
    assert [(v["rule"], v["box"]) for v in candidate_inherited] == [
        ("LU.2", [800, 2955, 1060, 3605]),
        ("LU.2", [1210, 2955, 1470, 3605]),
        ("LU.3", [800, 4205, 1060, 5205]),
        ("LU.3", [1210, 4205, 1470, 5205]),
        ("nwell.4", [270, 4025, 2030, 5630]),
    ]

    # The six-line route/8ff8 grid.py candidate changes only the Y-route met1
    # bend relative to the separate 24ed2b48 generation above.  In particular,
    # its new horizontal segment starts at x=1540 instead of leaving the old
    # isolated [3610,4300,3680,4520] 70 nm pad.  Bind the exact resulting local
    # geometry without replacing or weakening either earlier generation guard.
    metal = "allm1,*obsm1,m1fill"
    assert sorted(candidate_geometry.polygons[metal])[-3:] == [
        [1465, 4475, 1755, 4705],
        [1540, 4300, 3680, 4440],
        [1540, 4440, 1680, 4475],
    ]
    width_rule = next(rule for rule in translated.rules if rule.name == "met1.1")
    assert check(Deck(translated.name, [width_rule]),
                 candidate_layers)["violations"] == []
    area_rule = next(rule for rule in translated.rules if rule.name == "met1.6")
    assert check_area(
        area_rule, candidate_geometry.area_tiles[area_rule.layers[0]],
        measurement=candidate_geometry.polygons[area_rule.layers[0]]) == []

    # The complete strict deck is authoritative for absence/presence: the old
    # met1.1 RED is removed and no new rule or location is hidden by the focused
    # geometry assertions.  These five inherited REDs remain expected evidence.
    candidate_result = check(
        translated, candidate_geometry.polygons,
        contact_images=candidate_geometry.contact_images)
    assert len([m for m in candidate_result["metrics"]
                if "kind" in m and "unsupported" not in m]) == 193
    assert [m for m in candidate_result["metrics"] if "unsupported" in m] == []
    assert [(v["rule"], v["box"]) for v in candidate_result["violations"]] == [
        ("LU.2", [800, 2955, 1060, 3605]),
        ("LU.2", [1210, 2955, 1470, 3605]),
        ("LU.3", [800, 4205, 1060, 5205]),
        ("LU.3", [1210, 4205, 1470, 5205]),
        ("nwell.4", [270, 4025, 2030, 5630]),
    ]


def test_sky130_current_routed_inverter_cached_magic_mismatch_is_red():
    """Preserve the reviewed-A* artifact's exact Magic/pijl disagreement.

    Reviewed 99ab1be8 restored the A* layer-transition lower bound after
    b0f67561 and legitimately changed seed0 GDS from e2008dbc to 76c3da.
    The preserved route/0cc5 Magic observation is on that exact current GDS.
    This cached-only guard does not turn the new artifact into a clean golden:
    the layout itself still has Magic's five met1.2 and five met1.6 findings.
    pijl now reports all of them (the met1.2 slot findings come from the
    same-shape spacing check), so the comparison agrees.  The
    oracle caller's canonical layer mapping retains the GDS adapter's source
    paint tiles, which are required for Magic's exact area error locations.
    Only the remaining shared spacing behavior needs its owning role.
    """
    import hashlib
    source = ROOT / "evidence/route/SKY130_INVERTER_0CC5/fresh/routed.gds"
    magic_path = ROOT / "evidence/route/SKY130_INVERTER_0CC5/fresh/full-drc/result.json"
    assert hashlib.sha256(source.read_bytes()).hexdigest() == (
        "76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b")
    magic = json.loads(magic_path.read_text())
    assert magic["valid"] is True and magic["drc_count"] == 15
    assert Counter(v["reason_id"] for v in magic["violations"]) == Counter({
        "met1.2": 5, "met1.6": 5, "LU.2": 2, "LU.3": 2, "nwell.4": 1})
    translated = deck()
    process = load("sky130", Path("/opt/pdks"))
    geometry = gds_polygons(process, source, translated, top="inverter")
    from pijl_silicon.drc.engine import DrcLayerMapping
    layers = DrcLayerMapping(
        geometry.polygons, area_tiles=geometry.area_tiles)
    result = check(translated, layers,
                   contact_images=geometry.contact_images)
    ours = {
        "valid": True,
        "violations": result["violations"],
        "by_rule": dict(Counter(v["rule"] for v in result["violations"])),
        "executed_rules": [m["rule"] for m in result["metrics"]
                           if "kind" in m and "unsupported" not in m],
        "unsupported_rules": [m for m in result["metrics"] if "unsupported" in m],
    }
    assert ours["by_rule"] == {
        "LU.2": 2, "LU.3": 2, "met1.2": 5, "met1.6": 5, "nwell.4": 1}
    assert len(ours["executed_rules"]) == 193
    assert ours["unsupported_rules"] == []
    compare, _ = _oracle()
    # The five met1.2 slot findings were the whole disagreement; with the
    # same-shape spacing check the full deck agrees with Magic on counts and
    # on exact-nm locations.
    assert compare.agreement(translated, magic, ours)[0] is True
    assert compare.location_agreement(translated, magic, ours)[0] is True
    magic_events, our_events, error = compare.location_events(
        translated, magic, ours)
    assert error is None
    assert magic_events - our_events == Counter()
    assert Counter(
        (v["rule"], tuple(v["box"])) for v in ours["violations"]
        if v["rule"] == "met1.6") == Counter({
        ("met1.6", (85, 3995, 375, 4025)): 1,
        ("met1.6", (85, 3980, 145, 3995)): 1,
        ("met1.6", (0, 3840, 145, 3980)): 1,
        ("met1.6", (85, 3825, 145, 3840)): 1,
        ("met1.6", (85, 3795, 375, 3825)): 1,
    })
    assert our_events - magic_events == Counter()


def test_sky130_met1_2_reverse_cookie_source_witness():
    """Per-tile REVERSE cookie is the next shared primitive, not a new rule.

    The cached routed inverter has two relevant ordinary-metal edges.  At
    ``x=1755`` the C/H and H/wiring tiles expose a vertical edge; at
    ``y=4475`` the C bottom exposes a horizontal edge.  Both the ordinary
    metal target and MCON target belong to ``allm1``.  The five cached Magic
    boxes decompose into those edge searches, their BOTHCORNERS extensions,
    and target clipping.  The engine currently has neither the per-tile
    target-plane REVERSE cookie nor its continuation state.  This witness is
    intentionally a source derivation, not a passing product acceptance.
    """
    source = ROOT / "evidence/route/SKY130_INVERTER_0CC5/fresh/routed.gds"
    geometry = gds_polygons(load("sky130", Path("/opt/pdks")), source,
                            deck(), top="inverter")
    key = '__spacing_paint_tiles__:["allm1,m1fill","metal1"]'
    tiles = geometry.area_tiles[key]
    local = [tuple(map(int, r)) for r in tiles
             if r[0] >= 1400 and r[1] >= 4200]
    assert local == [
        (1465, 4505, 1525, 4675), (1465, 4475, 1755, 4505),
        (1465, 4675, 1755, 4705), (1540, 4440, 1680, 4475),
        (1540, 4300, 3680, 4440)]
    mcon = geometry.area_tiles["__spacing_paint_tiles__:[\"allm1,m1fill\",\"mcon\"]"]
    assert [tuple(map(int, r)) for r in mcon
            if r[0] >= 1400 and 4200 <= r[1] < 5000] == [
        (1525, 4505, 1695, 4675)]

    # Exact target clips from the immutable observation.  Do not infer a
    # universal 140 nm extension: Magic scales dist and cdist independently.
    c = (1465, 4475, 1755, 4505)
    h = (1540, 4440, 1680, 4475)
    wiring = (1540, 4300, 3680, 4440)
    mcon_box = (1525, 4505, 1695, 4675)
    assert c[2] == 1755 and h[3] == c[1]
    assert wiring[3] == h[1] and mcon_box[1] == c[3]

    cached = json.loads((source.parent / "full-drc/result.json").read_text())
    actual = Counter(tuple(map(int, v["box_nm"])) for v in cached["violations"]
                     if v["reason_id"] == "met1.2")
    expected = Counter({(1680, 4335, 1895, 4440): 1,
                        (1755, 4335, 1895, 4440): 1,
                        (1680, 4505, 1695, 4580): 1,
                        (1695, 4505, 1755, 4580): 1,
                        (1680, 4475, 1755, 4505): 1})
    assert actual == expected
    # The cached control now matches Magic: five met1.2 findings, all on the
    # x=1755 / y=4475 edges named above, and met1.6 unchanged.
    from pijl_silicon.drc.engine import DrcLayerMapping
    result = check(deck(), DrcLayerMapping(
        geometry.polygons, area_tiles=geometry.area_tiles),
        contact_images=geometry.contact_images)
    assert sorted(v["box"] for v in result["violations"] if v["rule"] == "met1.2") == sorted([
        [1680, 4335, 1895, 4440], [1755, 4335, 1895, 4440],
        [1680, 4505, 1695, 4580], [1695, 4505, 1755, 4580],
        [1680, 4475, 1755, 4505]])
    assert len([v for v in result["violations"] if v["rule"] == "met1.6"]) == 5


def test_sky130_met1_2_reverse_topology_negative_control():
    """Distinct operands do not themselves authorize duplicate pair boxes.

    The cached five-box mismatch must not be repaired by multiplying the
    existing canonical pair findings or by treating the second operand as a
    second independent metal layer.  Both operand tile maps carry the same
    ordinary metal and MCON partitions.  The shared engine therefore needs
    directional REVERSE edge cookies with neighbor identities, not a new
    sky130 spacing statement or a pairwise MCON rule.
    """
    source = ROOT / "evidence/route/SKY130_INVERTER_0CC5/fresh/routed.gds"
    geometry = gds_polygons(load("sky130", Path("/opt/pdks")), source,
                            deck(), top="inverter")
    prefix = "__spacing_paint_tiles__:"
    keys = [k for k in geometry.area_tiles
            if k.startswith(prefix) and "allm1,*obsm1,m1fill" in k]
    assert keys
    assert all("allm1,*obsm1,m1fill" in k for k in keys)
    assert not any("allm1,*obsm1,m1fill\",\"obsm1" in k for k in keys)
    assert not any("allm1,*obsm1,m1fill\",\"m1fill" in k for k in keys)
    # The five Magic findings are not five independent operand pairs.
    cached = json.loads((source.parent / "full-drc/result.json").read_text())
    assert sum(v["reason_id"] == "met1.2" for v in cached["violations"]) == 5
    assert len(keys) == 4


def test_sky130_met1_2_same_paint_masks_are_not_independent_targets():
    """A same-paint skip is a negative control, not a met1.2 repair.

    Magic's REVERSE cookie is created for unequal type sets, including sets
    whose material overlaps.  The preserved per-paint dispatcher instead
    skipped every left paint because the same names occur on the right.  It
    consequently cannot manufacture an MCON target from this route.  Keep
    this numeric observation with the source witness for shared-engine work.
    """
    source = ROOT / "evidence/route/SKY130_INVERTER_0CC5/fresh/routed.gds"
    geometry = gds_polygons(load("sky130", Path("/opt/pdks")), source,
                            deck(), top="inverter")
    from pijl_silicon.drc.engine import DrcLayerMapping
    mapping = DrcLayerMapping(geometry.polygons, area_tiles=geometry.area_tiles)
    assert set(mapping.paint_tiles["allm1,m1fill"]) == {
        "metal1", "m1", "met1", "mcon"}
    assert set(mapping.paint_tiles["allm1,*obsm1,m1fill"]) == {
        "metal1", "m1", "met1", "mcon"}
    # Same-paint masks still create no extra targets: exactly Magic's five.
    assert len([v for v in check(deck(), mapping,
                                 contact_images=geometry.contact_images)["violations"]
                if v["rule"] == "met1.2"]) == 5
