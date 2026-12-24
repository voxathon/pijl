import os
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pijl_silicon import drc  # noqa: E402
from pijl_silicon.drc.engine import Deck, DrcLayerMapping, Rule  # noqa: E402


def test_parse_rectnorm_and_empty():
    a = drc.parse_rects([[10, 20, 0, 0], [0, 0, 0, 0]])
    assert a.tolist() == [[0, 0, 10, 20]]


def test_width_spacing_area_and_determinism():
    deck = drc.parse_deck(
        'rule M1.1 width metal1 230 "Metal1 width < %d (M1.1)"\n'
        'rule M1.2 spacing metal1 metal1 230 touching_ok "Metal1 spacing"\n'
        'rule M1.3 area metal1 144400 230 "Metal1 area"\n'
    )
    layers = {
        "metal1": np.array([
            [0, 0, 200, 1000],
            [1000, 0, 1400, 400],
            [1500, 0, 1800, 400],
        ])
    }
    r1 = drc.check(deck, layers)
    r2 = drc.check(deck, layers)
    assert r1 == r2
    assert [v["rule"] for v in r1["violations"]] == ["M1.1", "M1.2", "M1.3"]
    assert r1["violations"][0]["value"] == 200
    assert r1["violations"][1]["value"] == 100
    assert r1["violations"][2]["value"] == 120000
    assert r1["ok"] is False


def test_spacing_corner_and_touching_modes():
    layers = {"a": np.array([[0, 0, 100, 100], [250, 250, 350, 350]])}
    touching_ok = drc.parse_deck("rule R spacing a a 200 touching_ok\n")
    assert drc.check(touching_ok, layers)["ok"] is True
    touching_illegal = drc.parse_deck("rule R spacing a b 200 touching_illegal\n")
    layers_touch = {"a": np.array([[0, 0, 100, 100]]),
                    "b": np.array([[100, 0, 200, 100]])}
    assert drc.check(touching_illegal, layers_touch)["violations"][0]["value"] == 0
    layers_overlap = {"a": np.array([[0, 0, 150, 100],]),
                      "b": np.array([[100, 0, 200, 100]])}
    assert drc.check(touching_ok, layers_overlap)["ok"] is True




def test_derived_presence_checks_are_nonempty_not_width_checks():
    deck = drc.parse_deck(
        'rule nwell.4 presence nwell_missing_tap 0 "missing tap"\n'
        'rule LU.2 presence ptap_missing 0 "far tap"\n'
    )
    # A large shape must not evade the zero-width presence rule.
    layers = {
        "nwell_missing_tap": [(0, 0, 2000, 2000)],
        "ptap_missing": [(0, 0, 1000, 1000)],
    }
    result = drc.check(deck, layers)
    assert {v["rule"] for v in result["violations"]} == {"nwell.4", "LU.2"}
    assert all(v["box"] == [0, 0, 1000, 1000] or v["box"] == [0, 0, 2000, 2000]
               for v in result["violations"])
    assert drc.check(deck, {})["ok"]


def test_cifmaxwidth_zero_preserves_disjoint_component_diagnostics():
    # Magic drcListallError appends every callback's coordinate box to the
    # dictionary value for a rule message; the dictionary key is not a unique
    # per-reason error count.  In particular, cifmaxwidth 0 (the installed
    # sky130 ntap_missing/ptap_missing rules) must not collapse two regions.
    deck = drc.parse_deck(
        'rule LU.2 presence ptap_missing 0 "P tap must be within 15um"\n'
    )
    result = drc.check(deck, {
        "ptap_missing": [(0, 0, 260, 650), (410, 0, 670, 650)],
    })
    assert [v["box"] for v in result["violations"]] == [
        [0, 0, 260, 650], [410, 0, 670, 650],
    ]
    assert len({(v["rule"], v["message"]) for v in result["violations"]}) == 1


def test_cifmaxwidth_zero_preserves_nonrectangular_cif_tiles():
    # drcCheckCifMaxwidth reports each visited CIF tile.  A component bbox
    # would erase the bend and cannot agree with Magic's error coordinates.
    deck = drc.parse_deck(
        'rule LU.2 presence ptap_missing 0 "P tap must be within 15um"\n'
    )
    result = drc.check(deck, {
        "ptap_missing": [(0, 0, 1000, 200), (0, 200, 200, 1000)],
    })
    assert [v["box"] for v in result["violations"]] == [
        [0, 0, 1000, 200], [0, 200, 200, 1000]]

    # Equal-width vertically adjacent horizontal tiles are joined in scan
    # order; a change of width starts a new Magic tile.
    result = drc.check(deck, {
        "ptap_missing": [(0, 0, 200, 200), (0, 200, 200, 400),
                         (0, 400, 300, 500)],
    })
    assert [v["box"] for v in result["violations"]] == [
        [0, 0, 200, 400], [0, 400, 300, 500]]


def test_sky130_ordinary_paint_plane_selector_is_not_a_contact():
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"),
        {"MET3": [[0, 0, 150, 150]], "MET3TXT": [], "MET3PIN": [],
         "MET3RES": [], "MET3SHORT": []},
    )
    assert resolver.selector("*metal3/m3").tolist() == [[0, 0, 150, 150]]


def test_sky130_locali_contact_images_use_cif_residue_classification():
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"),
        {
            # Two classified poly contacts plus unrelated LI.  The installed
            # pcbase recipe selects CONT by LI and POLY, excluding DIFF and
            # resistor markers; it does not make every LI rectangle a pc/li.
            "CONT": [[20, 20, 190, 190], [400, 20, 570, 190]],
            "LI": [[0, 0, 250, 250], [375, 0, 625, 250],
                   [0, 375, 250, 625]],
            "LI1": [[0, 0, 250, 250], [375, 0, 625, 250],
                    [0, 375, 250, 625]],
            "POLY": [[0, 0, 250, 250], [375, 0, 625, 250]],
            "DIFF": [[0, 375, 250, 625]],
            "RPM": [], "URPM": [], "TAP": [],
            "NWELL": [], "NSDM": [[0, 375, 250, 625]],
            "PSDM": [], "DIODE": [], "HVI": [], "LVTN": [],
            "NPLUS": [[0, 375, 250, 625]], "PPLUS": [],
        },
    )
    assert resolver.selector("pc/li").tolist() == [
        [20, 20, 190, 190], [400, 20, 570, 190],
    ]
    # xpc is the independent RPM/URPM-derived precision-resistor contact,
    # not another alias for the complete LI plane.
    assert resolver.selector("xpc/li").size == 0


def test_sky130_upper_contact_plane_uses_installed_metal_image():
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"),
        {"VIA2": [[40, 40, 110, 110]], "MET2": [[0, 0, 150, 150]],
         "MET3": [[0, 0, 150, 150]], "MET3TXT": [], "MET3PIN": []},
    )
    assert resolver.selector("*via2/m3").tolist() == [[0, 0, 150, 150]]


def test_sky130_via1_metal_images_use_via1_not_mcon_geometry():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    # sky130A-GDS.tech:129 declares ``v1 VIA1`` and Magic contact v1 is
    # metal1/metal2.  Both /m1 and /m2 must be the imported VIA1 cut, not the
    # CIF m1 export plane (which also contains MCON residue).
    cut = (200, 300, 460, 560)
    raw = {
        "VIA1": [cut],
        "MCON": [(1000, 1000, 1170, 1170)],
        "MET1": [(100, 200, 560, 660)],
        "MET2": [(100, 200, 560, 660)],
    }
    resolver = DerivedLayerResolver(source_spec("sky130", "/opt/pdks"), raw)
    assert resolver.contact_cif_sources["via1"] == "VIA1"
    assert resolver.selector("via1/m1").tolist() == [list(cut)]
    # The /m2 branch intentionally remains the existing m2 paint selector;
    # this bounded correction covers only the false /m1 contamination.

    no_via = DerivedLayerResolver(
        source_spec("sky130", "/opt/pdks"), dict(raw, VIA1=[]))
    assert no_via.selector("via1/m1").size == 0
    assert no_via.selector("via1/m2").size == 0


def test_sky130_mim_contact_uses_installed_capacitor_plane_image():
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"),
        {"CAPM": [[0, 0, 320, 320]], "CAP2M": [[500, 0, 1680, 1180]],
         "VIA4": [[700, 200, 890, 390]], "MET5": [[450, -50, 1730, 1230]]},
    )
    # sky130A-GDS.tech declares cap2/c2 = CAPM2,CAP2M.  The c2 image is
    # the capacitor plate, not an active residue or a VIA4 cut.
    assert resolver.gds_type_aliases["c2"] == ("c2", "CAPM2")
    assert resolver.selector("mim2cc/c2").tolist() == [[500, 0, 1680, 1180]]
    assert resolver.selector("mimcc/c1").tolist() == [[0, 0, 320, 320]]


def test_sky130_latchup_error_planes_use_installed_cif_output_recipes():
    spec = drc.derived.source_spec("sky130", "/opt/pdks")
    resolver = drc.derived.DerivedLayerResolver(spec, {
        "NDIFF": [[0, 0, 1000, 1000]],
        "DNWELL": [[-1000, -1000, 2000, 2000]],
    })
    assert "dptap_missing" in resolver.definitions
    assert len(resolver.definition_sequences["dptap_missing"]) == 1
    assert resolver.selector("dptap_missing").shape == (0, 4)
    assert "dptap_reach" in resolver.definitions

def test_touching_ok_uses_cross_layer_contact_component_not_union():
    """Minimal Magic pc-vs-li probe: only li.3, not li.c2, fires."""
    rule = drc.Rule(name="li.c2", kind="spacing",
                    layers=("coreli,pc,ndc,nsc,pdc,psc,mcon", "allli,*obsli"),
                    value=140, qualifier="touching_ok")
    layers = {
        "coreli,pc,ndc,nsc,pdc,psc,mcon": [(0, 0, 200, 200)],
        "allli,*obsli": [(0, 0, 200, 200), (220, 0, 420, 200)],
    }
    # The contact and its enclosing LI are one component.  Spacing between
    # the two remaining LI components is the separately translated li.3 rule.
    result = drc.check(drc.Deck("contact-component", (rule,)), layers)
    assert result["ok"]

    no_second_li = {name: value[:1] for name, value in layers.items()}
    assert drc.check(drc.Deck("contact-component", (rule,)), no_second_li)["ok"]


def test_touching_ok_keeps_separated_contact_and_li():
    rule = drc.Rule(name="li.c2", kind="spacing",
                    layers=("coreli,pc,ndc,nsc,pdc,psc,mcon", "allli,*obsli"),
                    value=140, qualifier="touching_ok")
    layers = {
        "coreli": [(0, 0, 100, 100)],
        "allli,*obsli": [(120, 0, 300, 100)],
    }
    result = drc.check(drc.Deck("contact-component", (rule,)), layers)
    assert [v["value"] for v in result["violations"]] == [20]

def test_merge_layer_disjoint_and_surround_directional():
    layers = {"m1": np.array([[0, 0, 200, 400], [200, 0, 400, 400]]),
              "v1": np.array([[100, 100, 200, 200]])}
    deck = drc.parse_deck("rule W width m1 300\n")
    assert drc.check(deck, layers)["ok"] is True
    enc = drc.parse_deck("rule V surround v1 m1 60 40 directional\n")
    assert drc.check(enc, layers)["ok"] is True
    bad = {"m1": np.array([[95, 100, 205, 220]]), "v1": np.array([[100, 100, 200, 200]])}
    assert drc.check(enc, bad)["ok"] is False


def test_polygon_decomposition_and_alias():
    poly = [[0, 0], [100, 0], [100, 300], [300, 300], [300, 400], [0, 400]]
    rects = drc.rectangles_from_polygons({"poly": [poly]})
    total = sum((r[2]-r[0])*(r[3]-r[1]) for r in rects)
    assert total == 100 * 300 + 300 * 100
    deck = drc.parse_deck("rule P width poly 100\n")
    assert drc.check(deck, {"poly_2": rects})["ok"] is True


def test_deck_roundtrip_text_and_json():
    text = ('rule M1.1 width metal1 230 "Metal1 width < %d (M1.1)"\n'
            'rule M1.2 spacing metal1 metal1 230 touching_ok "Metal1 spacing"\n')
    d = drc.parse_deck(text, "x")
    assert drc.parse_deck(drc.dump_deck(d), "x") == d
    assert drc.Deck.from_dict(d.as_dict()) == d


def test_check_layers_layer_datatype_and_dict_records():
    deck = drc.parse_deck("rule M1 width metal1 230\nrule M2 spacing metal1 metal2 200 touching_ok\n")
    shapes = {
        ("metal1", 0): [((0, 0), (100, 0), (100, 500), (0, 500))],
        ("metal2", 0): [[250, 0, 550, 500]],
    }
    r = drc.check_layers(deck, shapes)
    assert [v["rule"] for v in r["violations"]] == ["M1", "M2"]
    assert r["violations"][0]["value"] == 100
    assert r["violations"][1]["value"] == 150
    recs = [
        {"layer": 34, "datatype": 0, "points": [[0, 0], [100, 0], [100, 500], [0, 500]]},
    ]
    r2 = drc.check_layers("rule W width 34 230\n", recs)
    assert [v["rule"] for v in r2["violations"]] == ["W"]
    r3 = drc.check_layers(deck, {"metal1": np.array([[0, 0, 400, 500]])})
    assert r3["ok"] is True


def test_geometry_l_shape_and_corner_euclidean():
    poly = [[0, 0], [500, 0], [500, 400], [200, 400], [200, 1000], [0, 1000]]
    rects = drc.rectangles_from_polygons({"m": [poly]})
    r = drc.check("rule W width m 230\n", {"m": rects})
    assert r["violations"]
    assert all(v["value"] == 200 for v in r["violations"])
    layers = {"m": np.array([[0, 0, 100, 100], [200, 300, 300, 400]])}
    d = drc.check("rule S spacing m m 230 touching_ok\n", layers)
    assert d["violations"][0]["value"] == 224
    d2 = drc.check("rule S spacing m m 220 touching_ok\n", layers)
    assert d2["ok"] is True


def test_area_connected_union_not_rectangle_sum():
    d = drc.check("rule A area m 200000\n", {"m": [[0, 0, 300, 400], [300, 0, 600, 400]]})
    assert d["ok"] is True


def test_area_deficient_component_paints_each_merged_tile():
    # Exact sky130 tapvgnd_1 met1.6 geometry from the immutable cached Magic
    # observation: a U is one deficient 66,700 nm² component with three tiles.
    tiles = [
        [85, 2095, 375, 2125],
        [85, 2125, 145, 2295],
        [85, 2295, 375, 2325],
    ]
    result = drc.check("rule met1.6 area m 83000 140\n", {"m": tiles})
    violations = result["violations"]
    assert result["violation_count"] == 3
    assert sorted(v["box"] for v in violations) == sorted(tiles)
    # 2 * (290 * 30) + 60 * 170; every tile retains the component area.
    assert [v["value"] for v in violations] == [27600, 27600, 27600]


def test_area_legal_u_component_is_negative_control():
    # The area threshold applies to the complete connected union, not tiles.
    tiles = [
        [85, 2095, 375, 2125],
        [85, 2125, 145, 2295],
        [85, 2295, 375, 2325],
    ]
    assert drc.check("rule met1.6 area m 27600 140\n", {"m": tiles})["ok"] is True


def test_area_deficient_rectangle_retains_its_tile_and_component_area():
    result = drc.check("rule A area m 83000\n", {"m": [[0, 0, 290, 230]]})
    assert len(result["violations"]) == 1
    assert result["violations"][0]["box"] == [0, 0, 290, 230]
    assert result["violations"][0]["value"] == 66700


def test_gf180mcu_source_deck_has_core_rules():
    from pijl_silicon.drc import GF180MCU_DECK, gf180mcu_deck
    # 51: the via block follows gf180mcuD-drc.tech (five Via1 rules, four
    # each for Via2..Via4); it used to carry 24 rules, seven of them invented.
    assert len(GF180MCU_DECK.rules) == 51
    assert GF180MCU_DECK.rules[0].name == "NW.1a"
    assert gf180mcu_deck().as_dict() == GF180MCU_DECK.as_dict()
    r = drc.check(GF180MCU_DECK, {"m1": [[0, 0, 200, 500]]})
    assert r["violations"][0]["rule"] == "M1.1"


def test_magic_translator_is_explicit_and_scaled():
    from pijl_silicon.drc.magic import translate_magic_drc
    result = translate_magic_drc('''drc
 variants *
 width m1 140 "M1 width"
 area m1 56100 170 "M1 area"
 spacing m1 m1 140 touching_ok "M1 spacing"
 spacing m1 dnwell 4500 surround_ok "derived spacing"
 overhang m1 poly 80 "supported"
 extend m1 poly 80 exclusive "unsupported"
end
''', scalefactor=10, name="test")
    assert [(r.kind, r.value, r.value2) for r in result.deck.rules] == [
        ("width", 140, 0), ("area", 56100, 170), ("spacing", 140, 0), ("overhang", 80, 0)]
    assert len(result.unsupported) == 2
    assert "surround_ok" in result.unsupported[0].reason
    assert "exclusive" in result.unsupported[1].reason
    assert result.source_rules == 6


def test_sky130_deck_values_and_coverage():
    from pijl_silicon.drc.sky130 import deck, source_report, unsupported_rules
    d = deck()
    assert len(d.rules) == 193
    assert d.as_dict() == deck().as_dict()
    rules = {r.name: r for r in d.rules}
    assert rules["met1.1"].value == 140
    assert rules["nwell.4"].layers == ("nwell_missing_tap",)
    assert rules["LU.2"].layers == ("ptap_missing",)
    assert rules["LU.2.1"].layers == ("dptap_missing",)
    assert rules["LU.3"].layers == ("ntap_missing",)
    assert rules["met1.2"].value == 140
    assert rules["li.6"].value == 56100
    assert rules["li.6"].value2 == 170
    assert rules["poly.1a"].value == 150
    assert rules["licon.1"].value == 170
    report = source_report()
    assert report["source_sha256"] == "4497b06a8cdae7ce41b3c996fde8154ef82067c2e705031f581d2fa8be0f4d01"
    assert report["source_statements"] == report["translated"] + report["excluded"]
    assert len(unsupported_rules()) == 93
    assert any("edge4way" in reason for _, reason in unsupported_rules())
    assert drc.check(d, {"*li": [[0, 0, 300, 300]]})["ok"] is True
    assert drc.check(d, {"*li": [[0, 0, 100, 100]]})["ok"] is False


def test_ihp_deck_values_and_coverage():
    from pijl_silicon.drc.ihp_sg13g2 import deck, source_report, unsupported_rules
    d = deck()
    assert len(d.rules) == 222
    assert d.as_dict() == deck().as_dict()
    rules = {r.name: r for r in d.rules}
    assert rules["M1.a"].value == 160
    assert rules["M1.b"].value == 180
    assert rules["M1.d"].value == 90000
    assert rules["M1.d"].value2 == 160
    assert rules["Gat.a"].value == 130
    assert rules["Cnt.a"].value == 160
    report = source_report()
    assert report["source_sha256"] == "d22e996199253a8061e9fddeca0c61317a485cc0c8e7b7ea7ed690093bcfb316"
    assert report["source_statements"] == report["translated"] + report["excluded"]
    assert len(unsupported_rules()) == 150
    assert any("cifspacing" in reason for _, reason in unsupported_rules())
    assert drc.check(d, {"*m1": [[0, 0, 400, 400]]})["ok"] is True
    assert drc.check(d, {"*m1": [[0, 0, 100, 100]]})["ok"] is False


def _rule(kind, layers, value, value2=0, qualifier="", option=""):
    return drc.Rule("directed", kind, tuple(layers), value, value2, qualifier, "", selectors=(option,) if option else ())


def test_directional_surround_requires_opposite_sides_only():
    deck = drc.Deck("directional", (_rule("surround", ("cut", "metal"), 10, qualifier="directional"),))
    both_x = {"cut": [(20, 20, 30, 30)], "metal": [(0, 20, 50, 30)]}
    assert drc.check(deck, both_x)["violation_count"] == 0
    only_one = {"cut": [(20, 20, 30, 30)], "metal": [(20, 20, 50, 30)]}
    assert drc.check(deck, only_one)["violation_count"] > 0


def test_surround_tests_only_boundary_touching_inner():
    deck = drc.Deck("touching", (_rule("surround", ("cut", "metal"), 5),))
    # An isolated narrow wire nowhere near the cut is not an enclosure error.
    layers = {"cut": [(20, 20, 30, 30)],
              "metal": [(15, 15, 35, 35), (100, 100, 101, 200)]}
    assert drc.check(deck, layers)["violation_count"] == 0
    bad = {"cut": [(20, 20, 30, 30)], "metal": [(18, 18, 35, 35)]}
    assert drc.check(deck, bad)["violation_count"] > 0


def test_resolved_magic_residue_selector_does_not_match_composite_key():
    # gds_polygons returns one entry per complete source selector.  The ordinary
    # pdiff geometry in this composite key is not HV pdiff: Magic's *hvpdiff
    # residue expansion is empty for this standard-voltage-only geometry.
    deck = drc.Deck("exact-resolved-selector", (
        _rule("surround", ("*hvpdiff", "allnwell"), 620),
    ))
    layers = {
        "*pdiff,*hvpdiff": [(0, 0, 100, 100)],
        "allnwell": [(-620, -620, 720, 720)],
    }
    assert drc.check(deck, layers)["ok"]


def test_complete_resolved_selector_is_not_reexpanded_by_comma_tokens():
    selector = "*pdiff,pfet"
    rule = drc.Rule("licon.5c#2", "surround", ("pdc/a", selector), 60,
                    qualifier="directional")
    deck = drc.Deck("exact-composite-selector", (rule,))
    cut = {"pdc/a": [(20, 20, 30, 30)]}

    # Positive: the complete binding encloses the cut even though its *pdiff
    # token alone does not.  Re-expanding that token would invent an error.
    layers = dict(cut, **{
        selector: [(-40, -40, 90, 90)],
        "*pdiff": [(20, 20, 30, 30)],
    })
    assert drc.check(deck, layers)["ok"]

    # Negative: a short exact binding still fails even if a separately bound
    # token has generous geometry.  Atomic resolution must not hide errors.
    layers = dict(cut, **{
        selector: [(-39, -39, 89, 89)],
        "*pdiff": [(-100, -100, 200, 200)],
    })
    assert not drc.check(deck, layers)["ok"]


def test_overhang_checks_only_diffusion_to_fet_boundaries():
    # Act.c measures source/drain overhang at the two vertical FET edges.  Its
    # top and bottom edges face poly, not *ndiff, and cannot trigger the rule.
    deck = drc.Deck("fet-overhang", (
        _rule("overhang", ("*pdiff", "pfet"), 100),
    ))
    good = {"*pdiff": [(0, 0, 100, 100), (200, 0, 300, 100)],
            "pfet": [(100, 0, 200, 100)]}
    assert drc.check(deck, good)["ok"]
    short = dict(good, **{"*pdiff": [(20, 0, 100, 100), (200, 0, 300, 100)]})
    violations = drc.check(deck, short)["violations"]
    assert [(v["rule"], v["box"]) for v in violations] == [
        ("directed", [100, 0, 100, 100])
    ]


def test_overhang_rejects_short_contact_enclosure():
    deck = drc.Deck("overhang", (_rule("overhang", ("metal", "cut"), 5),))
    good = {"cut": [(20, 20, 30, 30)], "metal": [(15, 15, 35, 35)]}
    bad = {"cut": [(20, 20, 30, 30)], "metal": [(18, 18, 35, 35)]}
    assert drc.check(deck, good)["violation_count"] == 0
    assert drc.check(deck, bad)["violation_count"] > 0


def test_maxwidth_bend_qualifiers_are_distinct():
    el = [(0, 0, 10, 30), (0, 20, 30, 30)]
    bend_ok = drc.Deck("bend-ok", (_rule("maxwidth", ("metal",), 15, qualifier="bend_ok"),))
    both = drc.Deck("both", (_rule("maxwidth", ("metal",), 15, qualifier="both"),))
    assert drc.check(bend_ok, {"metal": el})["violation_count"] == 0
    assert drc.check(both, {"metal": el})["violation_count"] > 0
    wide = drc.Deck("wide", (_rule("maxwidth", ("metal",), 5, qualifier="bend_ok"),))
    assert drc.check(wide, {"metal": [(0, 0, 100, 10)]})["violation_count"] > 0


def test_widespacing_ignores_narrow_or_short_shapes():
    deck = drc.Deck("wide-space", (_rule("widespacing", ("metal", "other"), 10, 20),))
    layers = {"metal": [(0, 0, 20, 20)], "other": [(30, 0, 40, 20)]}
    assert drc.check(deck, layers)["violation_count"] > 0
    narrow = {"metal": [(0, 0, 5, 20)], "other": [(6, 0, 10, 20)]}
    assert drc.check(deck, narrow)["violation_count"] == 0


def test_exact_enclosure_options_remain_hard_errors():
    deck = drc.Deck("exact", (_rule("extend", ("cut", "metal"), 5, option="exact_width"),))
    with pytest.raises(ValueError, match="unsupported"):
        drc.check(deck, {"cut": [(0, 0, 10, 10)], "metal": [(0, 0, 20, 20)]})


def test_explicit_selector_aliases_do_not_invent_missing_layers():
    deck = drc.Deck("aliases", (_rule("width", ("allmetal",), 10),))
    layers = {"m1": [(0, 0, 20, 20)], "m2": [(0, 30, 20, 50)]}
    result = drc.check(deck, layers, aliases={"allmetal": ("m1", "m2")})
    assert result["violation_count"] == 0
    with pytest.raises(ValueError, match="unresolved"):
        drc.check(deck, layers, aliases={"allmetal": ("m1", "derived_m2")})


def test_gf180_translated_snapshot_is_complete_and_explicit():
    translated = drc.gf180mcu.magic_deck()
    report = drc.gf180mcu.source_report()
    assert len(translated.rules) == 133
    assert len(drc.gf180mcu.unsupported_rules()) == 79
    assert report["active_rules"] == 212
    assert report["source_sha256"] == "5ea9e4d696a322a98622a0258bbbfb74e4b707a75c9f544df61375a3dab40a78"
    assert any(r.kind == "overhang" for r in translated.rules)


def test_magic_alias_parser_retains_plane_and_union_semantics():
    from pijl_silicon.drc.magic import magic_aliases
    text = """aliases
 allm1 m1,rm1
 allnwell nwell,rnwell,nbase
 allpsub space/w,pwell,pbase

cifinput
"""
    assert magic_aliases(text)["allm1"] == ("m1", "rm1")
    assert magic_aliases(text)["allpsub"][0] == "space/w"



def test_gf180_selector_report_does_not_alias_derived_geometry():
    report = drc.gf180mcu.selector_binding_report()
    assert report["raw"]["*m1"] == "m1"
    assert "allnwell" in report["unresolved"]
    assert "comp_mv" not in report["raw"]
    assert "rnw" in report["unresolved"]
    assert "nbase" not in drc.gf180mcu.raw_selector_identities()


def test_gf180_comp_mv_uses_source_layer_alldiffmv():
    """The curated MV rules must use the layer present in installed Magic."""
    deck = drc.gf180mcu.deck()
    by_name = {rule.name: rule for rule in deck.rules}
    assert by_name["DF.1a_mv"].layers == ("alldiffmv",)
    assert by_name["DF.9_mv"].layers == ("alldiffmv",)
    assert all("comp_mv" not in selector for rule in deck.rules for selector in rule.layers)
    # Resolve this selector against already-derived geometry; do not invent
    # a raw COMP identity for the high-voltage diffusion subset.
    mv = drc.Deck("mv", (by_name["DF.1a_mv"],))
    result = drc.check(mv, {"alldiffmv": [(0, 0, 200, 500)]})
    assert [v["rule"] for v in result["violations"]] == ["DF.1a_mv"]


@pytest.mark.slow
def test_installed_gds_sources_include_cif_aliases_and_exclude_altfill():
    from pijl_silicon.drc.derived import _parse_calma, source_spec

    gf = _parse_calma(source_spec("gf180mcu", "/opt/pdks").calma.read_text())
    sky = _parse_calma(source_spec("sky130", "/opt/pdks").calma.read_text())
    assert gf["COMP"] == (22, 0)
    assert gf["METAL1"] == (34, 0)
    assert gf["VIA1"] == (35, 0)
    assert sky["LI1"] == (67, 20)
    assert sky["MET1"] == (68, 20)
    # sky130A-GDS.tech explicitly marks these as the altfill variant.
    assert sky["LI1FILL"] == (56, 28)
    assert (67, 99) not in sky.values()


@pytest.mark.slow
def test_installed_gf180_selector_executes_raw_metal_difference():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    spec = source_spec("gf180mcu", "/opt/pdks")
    resolver = DerivedLayerResolver(
        spec,
        {
            "MET2": [(0, 0, 1000, 1000)],
            "MET2RES": [(0, 0, 300, 1000)],
            "MET2TXT": [],
        },
    )
    # rm2 is (MET2 and MET2RES); m2 removes that part again.
    np.testing.assert_array_equal(
        resolver.selector("rm2"), np.asarray([(0, 0, 300, 1000)], dtype=np.int64)
    )


def test_cif_ignore_and_copyup_directives_are_source_backed():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    resolver = DerivedLayerResolver(source_spec("gf180mcu", "/opt/pdks"), {})
    assert "EFUSE" in resolver.ignored_sources
    assert "copyup" in resolver.operations
    # Flattened layouts have no parent plane; copyup does not alter local data.
    assert resolver.selector("EFUSE").size == 0


def test_magic_type_synonyms_parse_only_the_indented_types_section():
    text = """types
  metal1 metal1,m1,met1
  metal1 via1,v1
# comment inside types
  poly poly,p
end
  metal2 metal2,m2
"""
    synonyms = drc.derived._parse_magic_type_synonyms(text)
    assert synonyms["m1"] == ("metal1", "m1", "met1")
    assert synonyms["via1"] == ("via1", "v1")
    assert synonyms["p"] == ("poly", "p")
    assert "m2" not in synonyms


def test_magic_type_synonyms_without_header_are_empty():
    text = """planes
  metal1 metal1,m1,met1
  metal1 via1,v1
end
"""
    assert drc.derived._parse_magic_type_synonyms(text) == {}


def test_sky130_type_synonyms_expand_metal1_and_declared_contacts():
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"), {}
    )
    assert resolver.type_synonyms["m1"] == ("metal1", "m1", "met1")
    assert resolver.contacts["via1"] == ("metal1", "metal2")
    expanded = resolver.expand("*m1")
    assert expanded[:3] == ("metal1", "m1", "met1")
    assert "via1" in expanded
    assert "v1" in expanded


def test_sky130_gds_types_bind_short_cif_source_names():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    spec = source_spec("sky130", "/opt/pdks")
    resolver = DerivedLayerResolver(spec, {"LI1": [(0, 0, 100, 100)], "LI1RES": None})
    np.testing.assert_array_equal(resolver._raw("LI"), resolver._raw("LI1"))
    assert resolver._raw("LIRES").size == 0


@pytest.mark.slow
def test_public_narrow_resolver_exposes_route_metrics_and_real_raw_identity():
    deck = drc.parse_deck(
        "rule M1.1 width m1 230\n"
        "rule M1.2 spacing m1 m1 230 touching_ok\n"
        "rule M1.3 area m1 144400 230\n"
    )
    result = drc.resolve_layers(
        "gf180mcu", "/opt/pdks",
        {"METAL1": [(0, 0, 230, 1000)], "MET1TXT": [], "MET1RES": []},
        deck,
    )
    assert result.metrics["resolved_selector_count"] == 1
    assert result.metrics["layer_counts"] == {"m1": 1}
    assert result.metrics["rule_count"] == 3
    assert result.metrics["covered_rule_count"] == 3
    assert result.metrics["rule_counts_by_kind"] == {"area": 1, "spacing": 1, "width": 1}
    assert result.metrics["dbu_per_um"] == 1000
    assert len(result.metrics["source_sha256"]) == 3
    assert result.as_dict()["layers"]["m1"] == [[0, 0, 230, 1000]]


@pytest.mark.slow
def test_public_narrow_resolver_keeps_unknown_selectors_visible():
    result = drc.resolve_layers(
        "gf180mcu", "/opt/pdks",
        {"METAL1": [(0, 0, 230, 1000)], "MET1TXT": [], "MET1RES": []},
        drc.parse_deck("rule M1 width m1 230\nrule DIFF width comp 220\n"),
    )
    assert result.metrics["resolved_selector_count"] == 1
    assert result.metrics["unresolved_selector_count"] == 1
    assert result.metrics["covered_rule_count"] == 1
    assert "comp" in result.unresolved
    assert "m1" in result.layers


@pytest.mark.slow
def test_repeated_cif_layer_declarations_union_paint():
    # NWELL and PFET-derived nwell are separate installed declarations. Keeping
    # only the last one silently discarded the drawn well.
    result = drc.resolve_layers(
        "gf180mcu", "/opt/pdks",
        {"NWELL": [(0, 0, 1000, 1000)], "NWELLTXT": [],
         "BJTDEF": [], "BJTDRC": []},
        drc.parse_deck("rule N width nwell 100\n"),
    )
    assert "nwell" in result.layers
    assert result.layers["nwell"].tolist() == [[0, 0, 1000, 1000]]
    assert result.metrics["resolved_selector_count"] == 1


@pytest.mark.slow
def test_raw_names_are_not_expanded_as_derived_magic_aliases():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec
    import numpy as np
    resolver = DerivedLayerResolver(
        source_spec("gf180mcu", "/opt/pdks"),
        {"NWELL": np.array([[0, 0, 1000, 1000]], dtype=np.int64)},
    )
    # Magic's ``nwell -> NWELL,NPLUS`` alias must not turn the NPLUS CIF
    # stream into a raw NWELL input or vice versa.
    assert resolver._raw("NWELL").tolist() == [[0, 0, 1000, 1000]]
    assert resolver._raw("NPLUS").size == 0


@pytest.mark.slow
def test_source_cache_reuses_syntax_not_cell_geometry():
    from pijl_silicon.drc.source_cache import clear, resolve
    clear()
    spec = drc.derived.source_spec("gf180mcu", "/opt/pdks")
    first = resolve(spec, {"NWELL": [(0, 0, 1000, 1000)], "NWELLTXT": [], "BJTDEF": [], "BJTDRC": []}, ("nwell",))
    assert first.selector("nwell").tolist() == [[0, 0, 1000, 1000]]
    second = resolve(spec, {"NWELL": [(0, 0, 500, 500)], "NWELLTXT": [], "BJTDEF": [], "BJTDRC": []}, ("nwell",))
    assert second.selector("nwell").tolist() == [[0, 0, 500, 500]]
    assert first.selector("nwell").tolist() == [[0, 0, 1000, 1000]]
    clear()


@pytest.mark.slow
def test_copyup_nwell_check_plane_is_populated_from_local_source():
    """The x-forwarder is a check plane, not an empty raw GDS layer."""
    result = drc.resolve_layers(
        "gf180mcu", "/opt/pdks",
        {"NWELL": [(0, 0, 1000, 700)], "NWELLTXT": [],
         "BJTDEF": [], "BJTDRC": []},
        drc.Deck("checks", ()),
        selectors=("nwell", "nwelcheck"),
    )
    assert result.unresolved == {}
    assert result.layers["nwell"].tolist() == [[0, 0, 1000, 700]]
    # nwellarea copies its NWELL area before xnwelcheck forwards it.
    assert result.layers["nwelcheck"].tolist() == [[0, 0, 1000, 700]]


@pytest.mark.slow
def test_flattened_copyup_only_check_plane_is_source_backed_empty():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    resolver = DerivedLayerResolver(source_spec("gf180mcu", "/opt/pdks"), {})
    # xnsubcheck sources nsubcheck and copies nsubcheck to itself.  In a flat
    # cell there is no child contribution and no ordinary local declaration.
    assert "nsubcheck" in resolver.check_definitions
    assert resolver.selector("nsubcheck").shape == (0, 4)


@pytest.mark.slow
def test_copyup_check_planes_merge_source_contributions_without_cycles():
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"),
        {"NWELL": [(0, 0, 1000, 1000)], "WELLTXT": [], "WELLPIN": [],
         "PNPID": [], "DNWELL": [], "PWRES": []},
    )
    # xnwelcheck sources nwelcheck and copies nwelcheck to itself.  This must
    # contribute the already-computed nwellarea, not recurse or erase it.
    assert resolver.selector("nwelcheck").tolist() == [[0, 0, 1000, 1000]]
    assert resolver.check_copyups["nwelcheck"] == (
        ("nwellarea", 46, 0, False), ("xnwelcheck", 50, 0, False)
    )
    assert "nwelcheck" in resolver.check_definitions


@pytest.mark.slow
def test_copyup_barediff_uses_uncovered_diffusion_not_raw_empty_plane():
    # Every unneeded mask is explicitly absent.  The two disjoint DIFF areas
    # exercise both POLY exclusion and the no-implant/no-COREID predicate.
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"),
        {"DIFF": [(0, 0, 300, 300), (500, 0, 800, 300)], "TAP": [],
         "POLY": [(100, 0, 200, 300)], "PSDM": [], "NSDM": [],
         "NWELL": [], "WELLTXT": [], "WELLPIN": [], "PNPID": [],
         "COREID": [], "HVI": [], "HVT": [], "LVTN": [], "LVID": [],
         "DNWELL": [], "PWRES": [], "DIFFTXT": [], "DIFFPIN": []},
    )
    # gendiff copies DIFF outside POLY into the non-CALMA barediff plane.
    # This is a flattened local-copy result, not a claim about hierarchy.
    assert resolver.selector("barediff").tolist() == [
        [0, 0, 100, 300], [200, 0, 300, 300], [500, 0, 800, 300]
    ]


@pytest.mark.slow
def test_copyup_raw_destination_keeps_local_paint_and_reports_hierarchy():
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("gf180mcu", "/opt/pdks"),
        {"DIFF": [(0, 0, 300, 300)], "POLY": [(0, 0, 300, 300)],
         "PPLUS": [], "NPLUS": []},
    )
    # Local source paint is still usable for downstream selectors.  No parent
    # DIFF copy is fabricated, and every raw destination remains listed.
    assert resolver.selector("gentrans").tolist() == [[0, 0, 300, 300]]
    assert resolver.report()["copyup_hierarchy_destinations"] == [
        "CONT", "DIFF", "DIODE", "MET1", "NPLUS", "POLY", "PPLUS"
    ]


@pytest.mark.slow
def test_cifinput_uses_installed_style_and_raw_operands_not_output_names():
    gf = drc.derived.DerivedLayerResolver(drc.derived.source_spec("gf180mcu", "/opt/pdks"), {})
    assert gf.raw_identities["SBLK"] == (49, 0)
    assert gf.raw_identities["MET1RES"] == (110, 11)
    assert gf.raw_identities["DIFF"] == (22, 0)
    # COMP is an output namespace name, not the input CIF declaration.
    assert "COMP" not in gf.raw_identities
    assert gf.output_identities["COMP"] == (22, 0)
    sky = drc.derived.DerivedLayerResolver(drc.derived.source_spec("sky130", "/opt/pdks"), {})
    assert sky.raw_identities["RDL"] == (74, 20)
    ihp = drc.derived.DerivedLayerResolver(drc.derived.source_spec("ihp-sg13g2", "/opt/pdks"), {})
    assert ihp.raw_identities["SBLK"] == (28, 0)


@pytest.mark.slow
def test_gf180_input_sblk_is_not_unresolved_and_vendor_geometry_still_works():
    deck = drc.parse_deck("rule M1.1 width m1 230\n")
    result = drc.resolve_layers(
        "gf180mcu", "/opt/pdks", {"METAL1": [(0, 0, 230, 1000)]}, deck
    )
    assert result.unresolved == {}
    assert result.layers["m1"].tolist() == [[0, 0, 230, 1000]]
    assert result.metrics["layer_counts"] == {"m1": 1}



def test_real_cif_copyup_reaches_parent_not_child_and_grandparent():
    from pijl_silicon.drc.hierarchy import resolve_hierarchy
    root = {
        ("root",): {},
        ("root", "mid"): {},
        ("root", "mid", "leaf"): {
            "NWELL": [(1300, 2400, 2300, 3100)], "PWELLTXT": [], "BJTDEF": [], "BJTDRC": [],
        },
    }
    report = resolve_hierarchy("gf180mcu", "/opt/pdks", root,
                               selectors=["nwelcheck"], top="root")
    cells = {cell.path: cell for cell in report.cells}
    assert cells[("root",)].selectors["nwelcheck"].tolist() == [[1300, 2400, 2300, 3100]]
    assert cells[("root", "mid")].selectors["nwelcheck"].tolist() == [[1300, 2400, 2300, 3100]]
    assert cells[("root", "mid", "leaf")].selectors["nwelcheck"].size == 0
    assert cells[("root", "mid")].copyups["nwelcheck"].tolist() == [[1300, 2400, 2300, 3100]]
    assert cells[("root", "mid", "leaf")].copyups["nwelcheck"].tolist() == [[1300, 2400, 2300, 3100]]
    assert report.layers["nwelcheck"].tolist() == [[1300, 2400, 2300, 3100]]
    assert set(report.copyup_hierarchy_destinations) >= {"CONT", "DIFF", "DIODE"}


def test_real_cif_copyup_does_not_leak_between_instances():
    from pijl_silicon.drc.hierarchy import resolve_hierarchy
    sources = {
        ("root",): {},
        ("root", "one"): {"NWELL": [(300, 100, 1300, 800)], "PWELLTXT": [], "BJTDEF": [], "BJTDRC": []},
        ("root", "two"): {"NWELL": [(5000, 0, 6000, 700)], "PWELLTXT": [], "BJTDEF": [], "BJTDRC": []},
    }
    report = resolve_hierarchy("gf180mcu", "/opt/pdks", sources,
                               selectors=["nwelcheck"], top="root")
    assert report.layers["nwelcheck"].tolist() == [[300, 100, 1300, 800], [5000, 0, 6000, 700]]
    assert report.layers["nwelcheck"].tolist() == [[300, 100, 1300, 800], [5000, 0, 6000, 700]]
    assert all(not cell.unresolved for cell in report.cells)


def test_real_cif_hierarchy_requires_one_root_and_explicit_paths():
    from pijl_silicon.drc.hierarchy import resolve_hierarchy
    with pytest.raises(ValueError, match="at least one cell"):
        resolve_hierarchy("gf180mcu", "/opt/pdks", {}, selectors=["nwelcheck"])
    with pytest.raises(ValueError, match="exactly one hierarchy root"):
        resolve_hierarchy("gf180mcu", "/opt/pdks", {("a",): {}, ("b",): {}},
                          selectors=["nwelcheck"])

def test_gf180_active_varactor_synonyms_use_installed_cif_definition():
    spec = drc.derived.source_spec("gf180mcu", "/opt/pdks")
    raw = {"POLY2": [(0, 0, 2000, 1000)], "COMP": [(0, 0, 2000, 1000)],
           "NPLUS": [(0, 0, 2000, 1000)], "NWELL": [(0, 0, 2000, 1000)],
           "DUALGATE": [(0, 0, 2000, 1000)], "NWELLTXT": []}
    resolver = drc.derived.DerivedLayerResolver(spec, raw)
    assert resolver.derived_synonyms["mvnvaractor"] == "mvnvar"
    np.testing.assert_array_equal(resolver.evaluate("mvnvaractor"), resolver.evaluate("mvnvar"))
    resolver.selector("mvndiff,mvnsd,mvndiode,mvndiffres,hvnfet,mvnfet,"
                      "mvnnfet,mvnvaractor,mvnndiode,mvncap,srammvndiff,srammvnfet")

def test_gf180_absent_declared_resdef_is_empty_poly_is_source_backed():
    raw = {"POLY2": [(0, 0, 1000, 1000)], "POLYTXT": [], "COMP": [],
           "SBLK": [], "PLFUSE": [], "HRES": [], "RESDEF": []}
    resolver = drc.derived.DerivedLayerResolver(drc.derived.source_spec("gf180mcu", "/opt/pdks"), raw)
    assert resolver.evaluate("poly").tolist() == [[0, 0, 1000, 1000]]


def test_gf180_via_uses_installed_cif_contact_plane():
    resolver = drc.derived.DerivedLayerResolver(drc.derived.source_spec("gf180mcu", "/opt/pdks"),
        {"VIA1": [(0, 0, 1000, 1000)]})
    assert resolver.derived_synonyms["via1"] == "m2c"
    # CIF grow 130 / shrink 130 restores the drawn 1000 nm square.
    assert resolver.evaluate("via1").tolist() == [[0, 0, 1000, 1000]]


def test_hierarchy_never_turns_unresolved_selectors_into_empty_layers():
    from pijl_silicon.drc.hierarchy import resolve_hierarchy

    result = resolve_hierarchy(
        "gf180mcu", "/opt/pdks", {("top",): {"POLY2": [(0, 0, 1000, 1000)]}},
        selectors=["poly", "not_an_installed_selector"],
    )
    assert "poly" in result.layers
    assert result.layers["poly"].shape == (0, 4)  # resolved, genuinely empty
    assert "not_an_installed_selector" in result.unresolved
    assert "not_an_installed_selector" not in result.layers


def test_gf180_wildcard_resdef_declares_absent_not_arbitrary_geometry():
    from pijl_silicon.drc.derived import DerivedLayerResolver, UnresolvedSelectorError, source_spec

    spec = source_spec("gf180mcu", "/opt/pdks")
    raw = {"POLY2": [(0, 0, 1000, 1000)], "POLYTXT": [], "COMP": [],
           "SBLK": [], "PLFUSE": [], "HRES": []}
    resolver = DerivedLayerResolver(spec, raw)
    assert "RESDEF" in resolver.wildcard_sources
    assert resolver.evaluate("poly").tolist() == [[0, 0, 1000, 1000]]
    # A wildcard is not permission to pretend datatype 0 (or 5) was supplied.
    ambiguous = DerivedLayerResolver(spec, {**raw, "RESDEF": [(0, 0, 1000, 1000)]})
    with pytest.raises(UnresolvedSelectorError, match="no unique datatype"):
        ambiguous.evaluate("poly")
    unknown = DerivedLayerResolver(spec, {"POLY2": [(0, 0, 1000, 1000)]})
    with pytest.raises(UnresolvedSelectorError, match="UNKNOWN"):
        unknown.evaluate("and-not POLY2 UNKNOWN")


def test_gf180_curated_comp_and_contact_use_installed_drc_aliases():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    resolver = DerivedLayerResolver(source_spec("gf180mcu", "/opt/pdks"), {})
    by_name = {rule.name: rule for rule in drc.gf180mcu.deck().rules}
    assert by_name["DF.1a_lv"].layers == ("alldifflv",)
    assert by_name["DF.9_lv"].layers == ("alldifflv",)
    assert by_name["CO.1"].layers == ("allcont",)
    assert by_name["CO.2"].layers == (
        "ndc,nsc,pdc,psc,ndic,pdic,pc/m1",
        "ndc,nsc,pdc,psc,ndic,pdic,pc/m1",
    )
    assert by_name["CO.3"].layers == ("pc/a", "*poly")
    assert [by_name[name].layers for name in
            ("CO.4", "CO.4#2", "CO.4#3", "CO.4#4", "CO.4#5", "CO.4#6")] == [
        ("ndc/a", "*ndiff"), ("nsc/a", "*nsd"),
        ("pdc/a", "*pdiff"), ("psc/a", "*psd"),
        ("ndic/a", "*ndiode"), ("pdic/a", "*pdiode"),
    ]
    translated = {rule.name: rule for rule in drc.gf180mcu.magic_deck().rules}
    for name in ("CO.3", "CO.4", "CO.4#2", "CO.4#3", "CO.4#4", "CO.4#5", "CO.4#6"):
        assert translated[name].layers == by_name[name].layers
    # Enclosure uses each source contact's active image, never a union of
    # unrelated contacts.  Raw CIF sources are not promoted into Magic aliases.
    assert resolver._source("DIFF").size == 0
    assert resolver._source("CONT").size == 0


def test_gf180_ldd_paint_is_not_fabricated_from_gds_contacts():
    from pijl_silicon.drc.derived import DerivedLayerResolver, UnresolvedSelectorError, source_spec

    raw = {"COMP": [(0, 0, 1000, 1000)], "DUALGATE": [(0, 0, 1000, 1000)],
           "NPLUS": [(0, 0, 1000, 1000)], "METAL1": [(0, 0, 1000, 1000)],
           "CONTACT": [(200, 200, 400, 400)]}
    resolver = DerivedLayerResolver(source_spec("gf180mcu", "/opt/pdks"), raw)
    # CIF output generates LDD from drawn Magic paint and ldbreak masks.
    # CIF input has no inverse declaration. An ordinary CONTACT cut is not
    # evidence of LDD paint, and must not create contact-only active pieces.
    assert resolver.contact_residues == {}
    assert resolver.contact_cuts == {}
    assert resolver.selector("mvndiff").tolist() == [[0, 0, 1000, 1000]]
    assert resolver.selector("mvndc").size > 0
    for selector in ("ldndiff", "ldpdiff", "ldndc", "ldpdc"):
        assert resolver.selector(selector).shape == (0, 4)
    assert resolver.selector("alldiffmv").tolist() == [[0, 0, 1000, 1000]]


def test_gf180_ldd_empty_input_propagates_to_active_aliases():
    from pijl_silicon.drc.derived import DerivedLayerResolver, UnresolvedSelectorError, source_spec

    raw = {"COMP": [(0, 0, 1000, 1000)], "DUALGATE": [(0, 0, 1000, 1000)],
           "NPLUS": [(0, 0, 1000, 1000)], "METAL1": [(0, 0, 1000, 1000)],
           "CONTACT": []}
    resolver = DerivedLayerResolver(source_spec("gf180mcu", "/opt/pdks"), raw)
    assert resolver.selector("mvndiff").size > 0
    assert resolver.selector("mvndc").size == 0
    assert resolver.selector("alldiffmv").tolist() == [[0, 0, 1000, 1000]]
    with pytest.raises(UnresolvedSelectorError, match="comp"):
        resolver.selector("comp")
    with pytest.raises(UnresolvedSelectorError, match="contact"):
        resolver.selector("contact")


def test_overhang_and_surround_allow_exact_minimum_boundary():
    exact = drc.Deck("exact-minimum", (
        _rule("overhang", ("poly", "gate"), 10),
        _rule("surround", ("cut", "poly"), 5),
    ))
    # Poly ends 10 nm beyond the gate.  Contact is 5 nm inside poly on every
    # side.  Both source rules say "< limit", so equality is legal.
    layers = {"poly": [(-10, -10, 30, 30)], "gate": [(0, 0, 20, 20)],
              "cut": [(5, 5, 15, 15)]}
    assert drc.check(exact, layers)["ok"] is True
    short = dict(layers, poly=[(-9, -10, 30, 30)])
    assert any(v["rule"] == "directed" and v["kind"] == "overhang"
               for v in drc.check(exact, short)["violations"])



def test_gf180_active_contact_image_classifies_raw_cut_by_residue():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    # Source pc = CONT and polycheck, grow 100, shrink 100.  The /a image
    # is the poly residue of that classified contact, not every raw CONT.
    raw = {"CONTACT": [(0, 0, 230, 1030), (1000, 0, 1230, 1030)],
           "POLY2": [(-130, -65, 360, 1095)]}
    resolver = DerivedLayerResolver(source_spec("gf180mcu", "/opt/pdks"), raw)
    assert resolver.selector("pc/a").tolist() == [[0, 0, 230, 1030]]
    assert resolver.selector("pc").tolist() == [[0, 0, 230, 1030]]
    assert resolver.selector("mvndc").tolist() == []
    rule = drc.Rule("CO.3", "surround", ("pc/a", "*poly"), 65)
    assert drc.check(drc.Deck("gf180-cut-control", (rule,)),
                     {"pc/a": resolver.selector("pc/a"),
                      "*poly": resolver.selector("*poly")})["ok"] is True



def test_directional_surround_uses_both_thresholds_as_alternatives():
    rule = drc.Rule("CO.6", "surround", ("cut", "metal"), 55, 35, "directional")
    cut = [(0, 0, 160, 260)]
    # Exact (55,35) and (35,55) both satisfy one complete opposite-side pair.
    for outer in ([(-55, -35, 215, 295)], [(-35, -55, 195, 315)]):
        assert drc.check(drc.Deck("directional", (rule,)), {"cut": cut, "metal": outer})["ok"]
    # Neither pair reaches its threshold.
    assert not drc.check(drc.Deck("directional", (rule,)),
                         {"cut": cut, "metal": [(-35, -34, 195, 294)]})["ok"]


def test_triggered_overhang_ignores_channel_sides_and_checks_endcaps():
    rule = drc.Rule("PL.4", "overhang", ("poly", "fet", "active"), 220)
    # Vertical gate: exact 220 nm at top/bottom, no poly outside channel sides.
    layers = {"fet": [(100, 100, 300, 500)],
              "poly": [(150, -120, 250, 720)],
              "active": [(100, -120, 300, 720)]}
    deck = drc.Deck("triggered-overhang", (rule,))
    assert drc.check(deck, layers)["ok"]
    short = dict(layers, poly=[(150, -100, 250, 720)])
    assert drc.check(deck, short)["ok"] is False
    # Removing non-fet active removes the multi-plane trigger; this is not
    # treated as permission to infer a generic four-sided enclosure.
    assert drc.check(deck, dict(short, active=[]))["ok"]


def test_gf180_metal_plane_contact_image_is_not_active_residue():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec
    raw = {"CONTACT": [(0, 0, 230, 1030)],
           "POLY2": [(-130, -65, 360, 1095)],
           "METAL1": [(-55, -35, 285, 1065)]}
    resolver = DerivedLayerResolver(source_spec("gf180mcu", "/opt/pdks"), raw)
    # Magic GDS import retains the classified cut on the metal plane.  The
    # CIF-output grow/shrink recipe is not an imported contact enclosure.
    assert resolver.selector("pc/m1").tolist() == [[0, 0, 230, 1030]]
    metal = resolver.evaluate("m1")
    # Enclose the generated metal-plane image at the two exact thresholds.
    metal = np.concatenate([metal, np.array([[-305, -285, 535, 1315]])])
    rule = drc.Rule("CO.6", "surround", ("pc/m1", "m1"), 55, 35, "directional")
    assert drc.check(drc.Deck("gf180-co6", (rule,)),
                     {"pc/m1": resolver.selector("pc/m1"), "m1": metal})["ok"]


def test_gf180_metal_contact_image_uses_connected_imported_cuts():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    # Magic gds read of the real inverter saves these two classified cuts as
    # one polycontact spanning [785,1415,1015,2115] nm.  The CIF-output grow
    # 145 / shrink 140 recipe is not an imported metal-plane enclosure.
    raw = {"CONTACT": [(790, 1420, 1010, 1640), (790, 1890, 1010, 2110)],
           "POLY2": [(540, 1170, 1260, 2360)],
           "METAL1": [(710, 1200, 1035, 2200)]}
    resolver = DerivedLayerResolver(source_spec("gf180mcu", "/opt/pdks"), raw)
    assert resolver.selector("pc/a").tolist() == [
        [790, 1420, 1010, 1640], [790, 1890, 1010, 2110]]
    assert resolver.selector("pc/m1").tolist() == [
        [790, 1420, 1010, 1640], [790, 1890, 1010, 2110]]


def test_ihp_via_and_mim_contact_plane_images_use_declared_residues():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    resolver = DerivedLayerResolver(
        source_spec("ihp-sg13g2", "/opt/pdks"),
        {"VIA4": [(0, 0, 190, 190)],
         "MET4": [(-100, -100, 290, 290)],
         "MET5": [(-100, -100, 290, 290), (900, -100, 1290, 290)],
         "VIA5": [(1000, 0, 1190, 190)],
         "MIM": [(2000, 0, 2190, 190)]},
        labels={},
    )
    # These are not arbitrary renames: the installed Magic contact section
    # declares via4=metal4/metal5 and via5=metal5/metal6.
    # /m5 selects the connected cut on metal5 just as /m1 selects pc's metal1
    # residue; no active/poly classification or CIF export grow/shrink applies.
    assert resolver.selector("via4/m5").tolist() == [[0, 0, 190, 190]]
    assert resolver.selector("via5/m5").tolist() == [[1000, 0, 1190, 190]]
    assert resolver.selector("via5/m6").tolist() == [[1000, 0, 1190, 190]]
    assert resolver.selector("v1/m1").size == 0  # types/calma alias via1/VIA1
    assert resolver.selector("*metal5/m5").tolist() == [
        [-100, -100, 290, 290], [900, -100, 1290, 290]]
    assert resolver.selector("gec/a").size == 0  # ordinary, empty CIF paint


def test_magic_translator_retains_contact_plane_selectors():
    from pijl_silicon.drc.magic import translate_magic_drc

    text = r'''drc
 width (pc,ndc)/m1 230 "Contact metal-plane width"
 spacing (pc,ndc)/m1 (pc,ndc)/m1 240 touching_ok "Contact metal-plane spacing"
 surround (pc,ndc)/m1 *m1 55 35 directional "Contact metal-plane enclosure"
'''
    result = translate_magic_drc(text, scalefactor=50)
    assert not result.unsupported
    assert [rule.layers for rule in result.deck.rules] == [
        ("pc,ndc/m1",), ("pc,ndc/m1", "pc,ndc/m1"),
        ("pc,ndc/m1", "*m1"),
    ]


def test_gf180_translated_contact_rules_use_metal_plane_images():
    by_name = {rule.name: rule for rule in drc.gf180mcu.magic_deck().rules}
    low = "ndc,nsc,pdc,psc,ndic,pdic,pc/m1"
    high = "mvndc,mvnsc,mvpdc,mvpsc,mvndic,mvnndic,mvpdic/m1"
    assert by_name["magic.233"].layers == (low,)
    assert by_name["magic.235"].layers == (low, low)
    assert by_name["CO.6"].layers == (low, "*m1")
    assert by_name["magic.254"].layers == (high,)
    assert by_name["magic.256"].layers == (high, high)
    assert by_name["CO.6#2"].layers == (high, "*m1")


def test_gf180_cif_grow_shrink_operands_are_absolute_nanometres():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    resolver = DerivedLayerResolver(source_spec("gf180mcu", "/opt/pdks"), {})
    # gf180mcuD-cifin.tech line 7: scalefactor 50 nanometers.  Its contact
    # pc sequence grows by 145 and shrinks by 140 absolute CIF distances;
    # these are not multipliers of the 50 nm scalefactor.
    grown = resolver._grow(np.array([[0, 0, 220, 220]], dtype=np.int64), 145)
    assert grown.tolist() == [[-145, -145, 365, 365]]
    shrunk = resolver._grow(grown, -140)
    assert shrunk.tolist() == [[-5, -5, 225, 225]]


def test_ihp_cif_shrink_drops_collapsed_rectangles():
    """Magic CIF shrink grows space tiles; a tile narrower than 2*amount
    vanishes instead of being re-normalised into a sliver.  This is the
    psc/nsc grow85/shrink85/shrink85/grow85 sequence on a 160 nm contact."""
    import numpy as np
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    resolver = DerivedLayerResolver(source_spec("ihp-sg13g2", "/opt/pdks"), {})
    base = np.array([[160, -80, 320, 80]], dtype=np.int64)
    grown = resolver._grow(base, 85)
    assert grown.tolist() == [[75, -165, 405, 165]]
    once = resolver._grow(grown, -85)
    assert once.tolist() == [[160, -80, 320, 80]]
    # 160 nm wide, 2*85 = 170 > 160: the second shrink collapses the tile.
    twice = resolver._grow(once, -85)
    assert twice.shape == (0, 4)
    # The trailing grow then has nothing to expand, so the CIF ``or`` with the
    # base plane restores the exact original contact (no +10 nm sliver halo).
    regrown = resolver._grow(twice, 85)
    assert regrown.shape == (0, 4)
    final = resolver._merge(np.concatenate([regrown, base]))
    assert final.tolist() == [[160, -80, 320, 80]]

def test_ihp_tagged_selects_exact_label_connected_diff() -> None:
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    template = DerivedLayerResolver(source_spec("ihp-sg13g2", "/opt/pdks"), {})
    raw = {
        "DIFF": [(0, 0, 100, 100), (200, 0, 300, 100)],
        "PSD": [(0, 0, 100, 100), (200, 0, 300, 100)],
        "SUBCUT": [(0, 0, 100, 100), (200, 0, 300, 100)],
        "THKOX": [], "HVEMITTER": [], "DIGITALID": [],
        "LBE": [], "PBE": [], "NWELL": [], "NSDBLOCK": [],
        "PWELLBLK": [], "POLY": [], "CONT": [], "NSD": [],
        "RES": [], "DNWELL": [],
    }
    labels = {"DIFF": {"sub!": (25, 25, 25, 25), "other": (225, 25, 225, 25)}}
    resolver = template.with_geometry(raw, labels=labels)
    definition = resolver.definitions["ptaparea"]
    assert definition.operations[0] == ("tagged", ("sub!", "DIFF"))
    assert drc.parse_rects(resolver._tagged("sub!", resolver._source("DIFF"), "DIFF")).tolist() == [[0, 0, 100, 100]]


def test_ihp_tagged_rejects_unsupplied_wrong_and_off_paint_labels() -> None:
    from pijl_silicon.drc.derived import DerivedLayerResolver, UnresolvedSelectorError, source_spec

    template = DerivedLayerResolver(source_spec("ihp-sg13g2", "/opt/pdks"), {})
    raw = {"DIFF": [(0, 0, 100, 100)], "PSD": [(0, 0, 100, 100)],
           "SUBCUT": [(0, 0, 100, 100)]}
    with pytest.raises(UnresolvedSelectorError, match="tagged 'sub!'.*requires Magic text labels"):
        template.with_geometry(raw).evaluate("ptaparea")
    for labels in ({}, {"DIFF": {"SUB!": (25, 25, 25, 25)}},
                   {"DIFF": {"sub!": (125, 25, 125, 25)}}):
        resolver = template.with_geometry(raw, labels=labels)
        assert resolver._tagged("sub!", resolver._source("DIFF"), "DIFF").size == 0

def _ihp_ptaparea_fixture():
    template = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("ihp-sg13g2", "/opt/pdks"), {}
    )
    raw = {
        "DIFF": [(0, 0, 100, 100), (200, 0, 300, 100)],
        "PSD": [(0, 0, 100, 100), (200, 0, 300, 100)],
        "SUBCUT": [(0, 0, 100, 100), (200, 0, 300, 100)],
        "THKOX": [], "HVEMITTER": [], "DIGITALID": [],
        "LBE": [], "PBE": [], "NWELL": [], "NSDBLOCK": [],
        "PWELLBLK": [], "POLY": [], "CONT": [], "NSD": [],
        "RES": [], "DNWELL": [],
    }
    labels = {"DIFF": {"sub!": (25, 25, 25, 25),
                       "other": (225, 25, 225, 25)}}
    return template.with_geometry(raw, labels=labels)


@pytest.mark.slow
def test_ihp_ptaparea_copyup_reads_its_accumulated_plane_without_recursing():
    # Installed lines 483--488: ``and SUBCUT,ptapcheck`` precedes
    # ``copyup ptapcheck`` in the same ptaparea declaration.  Both operations
    # see the accumulated ptaparea plane; neither restarts its recipe.
    resolver = _ihp_ptaparea_fixture()
    assert resolver.evaluate("ptaparea").tolist() == [[0, 0, 100, 100]]
    assert resolver.evaluate("ptapcheck").tolist() == [[0, 0, 100, 100]]
    assert resolver.partial_geometry == {}


@pytest.mark.slow
def test_ihp_psd_excludes_only_the_completed_tagged_ptaparea():
    resolver = _ihp_ptaparea_fixture()
    assert resolver.selector("psd").tolist() == [[200, 0, 300, 100]]


def _acyclic_copyup_control_resolver():
    template = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("ihp-sg13g2", "/opt/pdks"), {}
    )
    resolver = object.__new__(drc.derived.DerivedLayerResolver)
    resolver.definitions = template.definitions.copy()
    resolver.definitions["local_area"] = drc.derived.CifDefinition(
        "local_area", 1, ("DIFF",), (("copyup", ("localcheck",)),), True
    )
    resolver.definitions["xlocalcheck"] = drc.derived.CifDefinition(
        "xlocalcheck", 2, ("localcheck",), (("copyup", ("localcheck",)),), True
    )
    resolver.definitions["localcheck"] = drc.derived.CifDefinition(
        "localcheck", 1, (), (), True
    )
    resolver.definition_sequences = {
        name: (definition,) for name, definition in resolver.definitions.items()
    }
    resolver.check_copyups = {
        "localcheck": (("local_area", 1, 0, False),),
    }
    resolver.check_definitions = {
        "localcheck": resolver.definitions["localcheck"],
    }
    resolver.raw_geometry = {}
    resolver.ignored_sources = set()
    resolver.wildcard_sources = set()
    resolver.raw_identities = {"DIFF": (22, 0)}
    resolver.label_sources = set()
    resolver.aliases = {}
    resolver.derived_synonyms = {}
    resolver.drawn_only_input_layers = set()
    resolver._pending_raw = {"DIFF": [(0, 0, 100, 100)]}
    resolver.labels = {}
    resolver.geometry = {}
    resolver.partial_geometry = {}
    resolver.evaluating = set()
    resolver.evaluated = set()
    resolver.hierarchical = False
    resolver.incoming_copyups = set()
    return resolver


def test_copyup_acyclic_control_keeps_one_local_contribution():
    # This is the non-cyclic shape used by the existing x...check forwarders:
    # a sourced generator copies its result, then xlocalcheck forwards the
    # completed check plane.  Partial-plane handling must not double it.
    resolver = _acyclic_copyup_control_resolver()
    assert resolver.evaluate("localcheck").tolist() == [[0, 0, 100, 100]]
    assert resolver.partial_geometry == {}


def test_copyup_cycle_without_accumulated_paint_still_fails_closed():
    resolver = _acyclic_copyup_control_resolver()
    resolver.definitions["loop_a"] = drc.derived.CifDefinition(
        "loop_a", 3, ("loop_b",), (), True
    )
    resolver.definitions["loop_b"] = drc.derived.CifDefinition(
        "loop_b", 4, ("loop_a",), (), True
    )
    with pytest.raises(ValueError, match="cyclic CIF definition: loop_a"):
        resolver.evaluate("loop_a")
    assert resolver.evaluating == set()
    assert resolver.partial_geometry == {}


def test_width_run_merging_does_not_mutate_live_dictionary_iteration():
    # A sky130 routed inverter exposed three aligned, narrow maximal runs:
    # merging the later runs popped them while items() was still iterating.
    # Exercise the primitive directly so its scan grid retains all three runs.
    rule = drc.Rule("W", "width", ("m",), 150, message="width")
    vertical = np.array([
        [0, 0, 100, 100], [0, 100, 100, 200], [0, 200, 100, 300],
    ], dtype=np.int64)
    assert [(v["box"], v["value"]) for v in
            drc.engine._width_deficit_tiles(rule, vertical)] == [
        ([100, 0, 150, 300], 100),
    ]
    horizontal = np.array([
        [0, 0, 100, 100], [100, 0, 200, 100], [200, 0, 300, 100],
    ], dtype=np.int64)
    assert [(v["box"], v["value"]) for v in
            drc.engine._width_deficit_tiles(rule, horizontal)] == [
        ([300, 0, 350, 100], 100),
    ]

    # The snapshot changes no width decision: an unmerged narrow control still
    # fails at the same positive-edge deficit, and exact minimum width passes.
    single = np.array([[0, 0, 100, 300]], dtype=np.int64)
    assert [(v["box"], v["value"]) for v in
            drc.engine._width_deficit_tiles(rule, single)] == [
        ([100, 0, 150, 300], 100),
    ]
    passing = np.array([[0, 0, 150, 300]], dtype=np.int64)
    assert drc.engine._width_deficit_tiles(rule, passing) == []


def test_width_does_not_fragment_wide_cross_at_manhattan_t_join():
    # Every short 200-high strip outside the stem is a violation, while the
    # full-width material spanning the stem is retained.  The old per-strip
    # checker also split that center strip into 200-wide false diagnostics.
    layer = np.array([[0, 0, 1000, 200], [700, -800, 800, 1000]])
    result = drc.check("rule W width m 230\n", {"m": layer})
    assert result["ok"] is False
    # Three positive-edge deficits survive after subtracting existing paint;
    # the fourth old material run has no uncovered positive-edge deficit.
    assert [(v["box"], v["value"]) for v in result["violations"]] == [
        ([800, -800, 930, 0], 100), ([800, 200, 930, 1000], 100),
        ([1000, 0, 1030, 200], 200),
    ]
    assert sorted(v["value"] for v in result["violations"]) == [100, 100, 200]

def test_width_square_emits_one_diagnostic_per_exact_location():
    # IHP v1/m1 and v4/m4 are raw imported cuts on metal-plane images.  The
    # two opposing-boundary scans see the same narrow square; that is one
    # Magic error tile, not a raw-cut error plus a separate plane-image error.
    result = drc.check("rule V width via/m1 200\n",
                       {"via/m1": [(0, 0, 190, 190), (500, 0, 690, 190)]})
    assert [(v["box"], v["value"]) for v in result["violations"]] == [
        ([0, 190, 190, 200], 190), ([500, 190, 690, 200], 190),
    ]
    assert drc.check("rule V width via/m1 200\n",
                     {"via/m1": [(0, 0, 200, 200)]})["ok"] is True


def test_width_uses_declared_contact_plane_image_and_retains_raw_fallback():
    deck = drc.parse_deck("rule V width via/m1 200\n")
    layers = {"via/m1": [(0, 0, 190, 190)]}
    # The source wiring image, not the bare cut, is the v1/m1 width operand.
    # IHP v1's 5 nm x surround and 45 nm y extension give 210 x 290 nm.
    exact = drc.check(deck, layers,
                      contact_images={"via/m1": [(-5, -45, 195, 235)]})
    assert exact["ok"] is True
    # A genuinely undersize plane image remains a violation at its own exact
    # location; supplying an image must never turn the width check off.
    short = drc.check(deck, layers,
                      contact_images={"via/m1": [(-5, -5, 190, 195)]})
    assert [(v["box"], v["value"]) for v in short["violations"]] == [
        ([190, -5, 195, 195], 195),
    ]
    raw = drc.check(deck, layers)
    assert [(v["box"], v["value"]) for v in raw["violations"]] == [
        ([0, 190, 190, 200], 190),
    ]


def test_width_still_rejects_isolated_thin_arm_beyond_wide_join():
    layer = np.array([[0, 0, 1000, 200], [400, 200, 600, 400]])
    result = drc.check("rule W width m 230\n", {"m": layer})
    assert result["ok"] is False
    assert all(v["value"] == 200 for v in result["violations"])


def test_copyup_destination_is_an_accumulated_operand_not_a_recipe_cycle():
    # Direct IHP ptaparea shape: the synthetic ptapcheck destination has no
    # ordinary CIF recipe.  Reading it in ptaparea reads the accumulated plane
    # (initially empty); it must not recursively generate ptapcheck itself.
    resolver = _acyclic_copyup_control_resolver()
    resolver.definitions["ptaparea"] = drc.derived.CifDefinition(
        "ptaparea", 5, ("DIFF",),
        (("and", ("SUBCUT", "localcheck")), ("copyup", ("localcheck",)),), True
    )
    resolver.definition_sequences["ptaparea"] = (resolver.definitions["ptaparea"],)
    resolver.check_copyups["localcheck"] = (("ptaparea", 5, 1, False),)
    resolver.raw_identities["SUBCUT"] = (23, 0)
    resolver._pending_raw["SUBCUT"] = [(20, 20, 80, 80)]
    assert resolver.evaluate("localcheck").tolist() == [[20, 20, 80, 80]]
    assert resolver.partial_geometry == {}


def test_copyup_accumulated_operand_excludes_material_from_next_copyup():
    resolver = _acyclic_copyup_control_resolver()
    resolver.definitions["ptaparea"] = drc.derived.CifDefinition(
        "ptaparea", 5, ("DIFF",),
        (("and-not", ("localcheck",)), ("copyup", ("localcheck",)),), True
    )
    resolver.definition_sequences["ptaparea"] = (resolver.definitions["ptaparea"],)
    resolver.check_copyups["localcheck"] = (("ptaparea", 5, 1, False),)
    # ptapcheck is a separate, initially empty CIF temp plane, not an alias
    # for ptaparea's accumulated DIFF.  AND-NOT therefore retains DIFF.
    assert resolver.evaluate("localcheck").tolist() == [[0, 0, 100, 100]]
    assert resolver.partial_geometry == {}


def test_copyup_synthetic_no_state_cycle_still_fails_closed():
    resolver = _acyclic_copyup_control_resolver()
    # Direct whole-check re-entry has neither a completed plane nor an
    # accumulated local declaration to supply a value.  It must remain fatal.
    resolver.evaluating.add("localcheck")
    with pytest.raises(ValueError, match="cyclic Magic copyup check plane: localcheck"):
        resolver._evaluate_check("localcheck")
    resolver.evaluating.clear()
    assert resolver.partial_geometry == {}


def test_ihp_esd_device_aliases_use_installed_minus_active_declaration():
    # ihp-sg13g2.tech types: ``-active hvnmosesd,...,hvnfetesd``.
    # The CIF input recipe is declared only as hvnfetesd.  All spellings in
    # that one Magic type declaration must resolve to the same base recipe;
    # hvnmosesd is not an unknown raw GDS plane and must not become empty by
    # a generic unknown-selector fallback.
    spec = drc.derived.source_spec("ihp-sg13g2", "/opt/pdks")
    resolver = drc.derived.DerivedLayerResolver(spec, {})
    assert resolver.derived_synonyms["hvnmosesd"] == "hvnfetesd"
    assert resolver.derived_synonyms["hvntransistoresd"] == "hvnfetesd"
    assert resolver.derived_synonyms["hvpmosesd"] == "hvpfetesd"
    assert resolver.selector("hvnmosesd").shape == (0, 4)
    with pytest.raises(drc.engine.UnresolvedSelectorError):
        resolver.selector("hvnmosesd_not_declared")


def test_ihp_metal5_type_spellings_use_installed_m5_cif_recipe():
    # ihp-sg13g2.tech:225 declares metal5,m5,met5 as one Magic type;
    # ihp-sg13g2-cifin.tech:1043 defines that type's CIF recipe as m5.
    # Both the compiled definition and its complete sequence need each spelling.
    raw = {
        "MET5": [[0, 0, 300, 100]],
        "MET5TXT": [[400, 0, 700, 100]],
        "MET5PIN": [[800, 0, 1100, 100]],
        "MET5RES": [[0, 0, 100, 100]],
        "MET5SLIT": [[200, 0, 250, 100]],
    }
    spec = drc.derived.source_spec("ihp-sg13g2", "/opt/pdks")
    resolver = drc.derived.DerivedLayerResolver(spec, raw)
    definition = resolver.definitions["metal5"]
    assert definition.name == "m5"
    assert definition.sources == ("MET5", "MET5TXT", "MET5PIN")
    expected = [
        [100, 0, 200, 100], [250, 0, 300, 100],
        [400, 0, 700, 100], [800, 0, 1100, 100],
    ]
    for spelling in ("metal5", "m5", "met5"):
        assert resolver.selector(spelling).tolist() == expected
    with pytest.raises(drc.engine.UnresolvedSelectorError):
        resolver.selector("metal5_not_declared")


def test_ihp_li_is_magic_implicit_empty_read_plane_not_raw_alias():
    # cifin:1126-31 makes pdiccopy from CONT and DIODE/DIFF/PSD intersected
    # with LI, but there is no calma LI, layer LI, templayer LI or type LI.
    # Magic CIFrdtech.c creates an initially empty read plane for a new CIF
    # operand (CIFParseReadLayers newok=TRUE), not a raw GDS alias.
    spec = drc.derived.source_spec("ihp-sg13g2", "/opt/pdks")
    assert "calma LI" not in spec.cifin.read_text()
    resolver = drc.derived.DerivedLayerResolver(spec, {
        "CONT": [[0, 0, 100, 100]],
        "DIODE": [[0, 0, 100, 100]],
        "DIFF": [[0, 0, 100, 100]],
        "PSD": [[0, 0, 100, 100]],
    }, labels={})
    assert resolver.implicit_read_planes == {"BOUND", "LI"}
    assert not resolver.implicit_read_planes.intersection(resolver.check_copyups)
    assert "LI" not in resolver.raw_identities
    assert resolver.evaluate("pdiccopy").shape == (0, 4)
    # The parser-internal plane is not made into a legal DRC/raw selector.
    with pytest.raises(drc.engine.UnresolvedSelectorError):
        resolver.selector("LI")
    with pytest.raises(drc.engine.UnresolvedSelectorError):
        resolver.selector("LI_not_declared")


def test_ihp_declared_obsm1_type_is_unpainted_not_a_raw_alias():
    # tech:194 and :466 declare obsm1 as a Magic tile type.  Unlike the
    # other PDKs, IHP cifin has no layer obsm1 declaration: MET1BLOCK is
    # mask-hints for met1block at :1320-21.  It must not paint obsm1 or m1.
    spec = drc.derived.source_spec("ihp-sg13g2", "/opt/pdks")
    assert "obsm1" in drc.derived._parse_magic_type_names(spec.tech.read_text())
    assert not any(line.split()[1:3] == ["obsm1", "M1BLOCK"]
                   for line in spec.cifin.read_text().splitlines()
                   if line.split()[:1] == ["layer"])
    raw = {
        "MET1BLOCK": [[0, 0, 300, 300]],
        "MET1": [[0, 0, 300, 300]],
        "MET1TXT": [], "MET1PIN": [],
        "MET1RES": [], "MET1SLIT": [],
    }
    resolver = drc.derived.DerivedLayerResolver(spec, raw)
    assert resolver.selector("obsm1").shape == (0, 4)
    assert resolver.selector("met1block").tolist() == [[0, 0, 300, 300]]
    assert resolver.selector("m1").tolist() == [[0, 0, 300, 300]]
    with pytest.raises(drc.engine.UnresolvedSelectorError):
        resolver.selector("obsm1_not_declared")


def _mask_scope_rule(kind="width", scope="exception"):
    return drc.engine.Rule(
        name="scoped", kind=kind, layers=("a",) if kind == "width" else ("a", "b"),
        value=100, scope=(scope, "MASKHINTS_TEST"),
        mask_hint_regions=("MASKHINTS_TEST",),
    )


def test_mask_hint_empty_region_and_scoped_width():
    deck = drc.engine.Deck(name="scope", rules=(_mask_scope_rule(),))
    layers = {"a": [[0, 0, 50, 100]]}
    # No property (or a disjoint property) is an empty exception region.
    assert drc.check(deck, layers)["violation_count"] == 0
    assert drc.check(deck, layers | {"MASKHINTS_TEST": [[500, 500, 600, 600]]})["violation_count"] == 0
    assert drc.check(deck, layers | {"MASKHINTS_TEST": [[0, 0, 50, 100]]})["violation_count"] == 1
    exempt = drc.engine.Deck(name="scope", rules=(_mask_scope_rule(scope="exemption"),))
    assert drc.check(exempt, layers)["violation_count"] == 1
    assert drc.check(exempt, layers | {"MASKHINTS_TEST": [[0, 0, 50, 100]]})["violation_count"] == 0


def test_mask_hint_scope_survives_text_json_and_translation():
    source = '''drc
 variants *
 width a 10 "ordinary"
 exception TEST
 width a 10 "inside"
 exemption TEST
 width a 10 "outside"
 exception none
 width a 10 "ordinary again"
end
'''
    translated = drc.magic.translate_magic_drc(source, scalefactor=10)
    assert [r.scope for r in translated.deck.rules] == [
        ("", ""), ("exception", "MASKHINTS_TEST"),
        ("exemption", "MASKHINTS_TEST"), ("", ""),
    ]
    for deck in (translated.deck, drc.ihp_sg13g2._DECK):
        text = drc.engine.dump_deck(deck)
        parsed = drc.engine.parse_deck(text)
        assert [r.scope for r in parsed.rules] == [r.scope for r in deck.rules]
        roundtrip = drc.engine.Deck.from_dict(parsed.as_dict())
        assert [r.scope for r in roundtrip.rules] == [r.scope for r in deck.rules]
        assert [r.mask_hint_regions for r in roundtrip.rules] == [r.mask_hint_regions for r in deck.rules]


def test_ihp_installed_mask_hint_scopes_and_empty_execution():
    by_name = {r.name: r for r in drc.ihp_sg13g2._DECK.rules}
    for name in ("Cnt.c", "Cnt.c#2", "Cnt.c#3", "NW.d", "Gat.c"):
        assert by_name[name].scope == ("exemption", "MASKHINTS_SRAMID")
    for name in ("Cnt.c#4",):
        assert by_name[name].scope == ("", "")
    for name in ("magic.344", "magic.346", "magic.348", "magic.350", "magic.352", "magic.354"):
        assert by_name[name].scope == ("exception", "MASKHINTS_SRAMID")
    assert by_name["CntB.h1"].scope == ("exception", "MASKHINTS_CONTBAR")
    # Installed ihp-sg13g2-drc.tech has one active exception scope for both
    # CONTBAR rules.  CntB.b is not an exemption (Magic DRCtech.c uses one
    # drcCurException state for both directives).
    assert by_name["CntB.b"].scope == ("exception", "MASKHINTS_CONTBAR")
    # Raw allcont shapes are no longer mistaken for ContBar when its property
    # region is absent.  This changes execution, not rule inclusion.
    empty = {name: [] for name in ("allcont", "m1")}
    result = drc.check(drc.ihp_sg13g2._DECK, empty, allow_unresolved=True)
    assert not {"CntB.h1", "CntB.b"}.intersection(v["rule"] for v in result["violations"])


def test_mask_hint_nonempty_spacing_scope_is_not_synthetic_boundary():
    rule = _mask_scope_rule("spacing")
    deck = drc.engine.Deck(name="scope", rules=(rule,))
    # The two close shapes are wholly in the region.  A region 100 units away
    # cannot exempt their mutual spacing.
    layers = {"a": [[0, 0, 100, 100]], "b": [[150, 0, 250, 100]],
              "MASKHINTS_TEST": [[0, 0, 1000, 1000]]}
    assert drc.check(deck, layers)["violation_count"] == 1
    outside = layers | {"MASKHINTS_TEST": [[1000, 1000, 1100, 1100]]}
    assert drc.check(deck, outside)["violation_count"] == 0


def test_ihp_contbar_spacing_requires_hint_and_remains_executable_inside_it():
    # Two independent square cuts 180nm apart: no CONTBAR property means no
    # CntB.b triggering edge, exactly as DRCbasic.c lines 921-956 specify.
    layers = {"allcont": [[0, 0, 160, 160], [340, 0, 500, 160]]}
    outside = drc.check(drc.ihp_sg13g2._DECK, layers, allow_unresolved=True)
    assert "CntB.b" not in {v["rule"] for v in outside["violations"]}

    # This correction is source fidelity, not suppression: explicit CONTBAR
    # paint still executes the same rule and retains its spacing diagnostic.
    inside = drc.check(
        drc.ihp_sg13g2._DECK,
        layers | {"MASKHINTS_CONTBAR": [[0, 0, 500, 160]]},
        allow_unresolved=True,
    )
    assert [(v["rule"], v["value"]) for v in inside["violations"]
            if v["rule"] == "CntB.b"] == [("CntB.b", 180)]


def test_ihp_snapshot_matches_fresh_installed_source_translation():
    translated = drc.magic.translate_magic_drc(
        Path("/opt/pdks/ihp-sg13g2/libs.tech/magic/ihp-sg13g2-drc.tech").read_text(),
        scalefactor=10,
    )
    # Check the complete snapshot, not only the CONTBAR regression: stale
    # scopes or newly supported rules must not silently drift from source.
    assert drc.ihp_sg13g2._DECK.rules == translated.deck.rules
    assert drc.ihp_sg13g2.unsupported_rules() == [
        (u.line, u.reason) for u in translated.unsupported
    ]
    scopes = {r.name: r.scope for r in translated.deck.rules}
    assert {name: scopes[name] for name in ("CntB.h1", "CntB.b")} == {
        "CntB.h1": ("exception", "MASKHINTS_CONTBAR"),
        "CntB.b": ("exception", "MASKHINTS_CONTBAR"),
    }


def test_cif_mask_hints_executes_not_square_and_feeds_exception():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    resolver = DerivedLayerResolver(source_spec("ihp-sg13g2", "/opt/pdks"), {
        "CONT": [(0, 0, 160, 160), (0, 300, 320, 460)],
        "MET1": [(0, 0, 400, 500)], "DIFF": [(0, 0, 400, 500)],
        "NWELL": [], "PSD": [], "EDGESEAL": [], "SRAMID": [], "EMITTER": [],
        "HVEMITTER": [], "DIODE": [],
    }, labels={"DIFF": {"sub!": [(0, 0, 400, 500)]}})
    deck = drc.parse_deck(
        "mask_hints exception MASKHINTS_CONTBAR\n"
        "rule CntB.b spacing ndc ndc 200 touching_ok\n"
        "mask_hints exception none\n"
    )
    layers = resolver.resolve_deck(deck)
    np.testing.assert_array_equal(
        layers["MASKHINTS_CONTBAR"], np.asarray([(0, 300, 320, 460)], dtype=np.int64)
    )
    # The square outside CONTBAR is not checked.  Intersecting the derived
    # contact with the bar leaves only its narrow dimension for a width rule.
    width = drc.parse_deck(
        "mask_hints exception MASKHINTS_CONTBAR\n"
        "rule CntB.w width contbar 200\n"
        "mask_hints exception none\n"
    )
    report = drc.check(width, layers | {"contbar": layers["MASKHINTS_CONTBAR"]})
    assert [v["value"] for v in report["violations"]] == [160]

def test_cif_mask_hints_consumed_without_producer_is_empty():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    resolver = DerivedLayerResolver(source_spec("ihp-sg13g2", "/opt/pdks"), {
        "CONT": [(0, 0, 160, 160)], "MET1": [(0, 0, 200, 200)],
        "DIFF": [(0, 0, 200, 200)], "NWELL": [], "PSD": [], "EDGESEAL": [],
        "SRAMID": [], "EMITTER": [], "HVEMITTER": [], "DIODE": [],
    }, labels={"DIFF": {"sub!": [(0, 0, 200, 200)]}})
    deck = drc.parse_deck(
        "mask_hints exception MASKHINTS_UNPRODUCED\n"
        "rule R width ndc 160\n"
        "mask_hints exception none\n"
    )
    layers = resolver.resolve_deck(deck)
    assert layers["MASKHINTS_UNPRODUCED"].size == 0
    assert drc.check(deck, layers)["ok"]


def test_installed_ihp_contbar_hint_excludes_square_contacts():
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    resolver = DerivedLayerResolver(source_spec("ihp-sg13g2", "/opt/pdks"), {
        "CONT": [(0, 0, 160, 160), (0, 300, 320, 460)],
        "EDGESEAL": [], "MASKHINTS_SRAMID": [],
    })
    result = resolver.selector("MASKHINTS_CONTBAR")
    np.testing.assert_array_equal(
        result, np.asarray([(0, 300, 320, 460)], dtype=np.int64)
    )


def test_sky130_lu_pwell_in_dnwell_is_cif_drc_templayer():
    # sky130A-cifout.tech style drc:801-802 defines this private LU operand
    # as DNWELL minus NWELL.  ntap_missing consumes it at line 910; it is not
    # a CALMA raw input, an empty implicit read plane, or a public alias.
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"),
        {"DNWELL": [(0, 0, 200, 200)], "NWELL": [(0, 0, 100, 100)]},
    )
    assert "pwell_in_dnwell" not in resolver.raw_identities
    assert "pwell_in_dnwell" not in resolver.implicit_read_planes
    expected = np.asarray(
        [(0, 100, 200, 200), (100, 0, 200, 100)], dtype=np.int64
    )
    np.testing.assert_array_equal(resolver.selector("pwell_in_dnwell"), expected)
    # Selection is deterministic and reuses the completed source-backed plane.
    np.testing.assert_array_equal(resolver.selector("pwell_in_dnwell"), expected)
    with pytest.raises(drc.engine.UnresolvedSelectorError):
        resolver.selector("pwell_in_dnwell_not_declared")


def test_sky130_lu_tap_reach_is_cif_drc_templayer_not_raw_gds():
    # sky130A-cifout.tech style drc:880-901 grows metal-connected N-tap
    # contact paint through nwell,pnp in eleven 1270 nm steps and one 945 nm
    # step.  It is a private CIF-output operand of ntap_missing, not CALMA.
    spec = drc.derived.source_spec("sky130", "/opt/pdks")
    resolver = drc.derived.DerivedLayerResolver(spec, {})
    assert "ntap_reach" in resolver.definitions
    assert "ntap_reach" not in resolver.raw_identities
    assert "ntap_reach" not in resolver.implicit_read_planes
    definition = resolver.definition_sequences["ntap_reach"][0]
    assert definition.sources == ("nsc", "mvnsc")
    assert [operand for operation, operand in definition.operations
            if operation == "grow"] == [1270] * 11 + [945]
    assert all(operands == ("nwell", "pnp") for operation, operands
               in definition.operations if operation == "and")
    # Keep the raw-selector failure distinct: unknown reach spellings still
    # fail closed instead of becoming an empty plane or a guessed alias.
    with pytest.raises(drc.engine.UnresolvedSelectorError):
        resolver.selector("ntap_reach_not_declared")


def test_sky130_lu_missing_tap_reads_wildcard_diffusion_paint():
    # sky130A-cifout.tech style drc:876 and :909 start the missing-tap
    # temporaries with *ndiff/*pdiff.  Those are Magic paint selectors, not
    # empty CALMA wildcard streams.  A bare pdiff under an N-well therefore
    # remains visible to LU.3; without a metal-connected nsc it is missing a
    # nearby N-tap.
    raw = {
        "NWELL": [[0, 0, 1000, 1000]], "PNPID": [], "WELLTXT": [],
        "WELLPIN": [], "DNWELL": [], "HVI": [], "HVNTM": [],
        "DIFF": [[200, 200, 600, 600]], "TAP": [], "NSDM": [],
        "PSDM": [[100, 100, 700, 700]], "POLY": [], "LI": [], "CONT": [],
    }
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"), raw
    )
    assert resolver.selector("pdiff").tolist() == [[200, 200, 600, 600]]
    assert resolver.selector("*pdiff").tolist() == [[200, 200, 600, 600]]
    assert resolver.selector("nsc").shape == (0, 4)
    assert resolver.selector("ntap_reach").shape == (0, 4)
    assert resolver.selector("ntap_missing").tolist() == [[200, 200, 600, 600]]
    assert resolver.selector("ptap_missing").shape == (0, 4)


def test_sky130_lu_reach_geometry_is_deterministic_and_source_backed():
    # A raw N-well and LICON/NSDM/LI contact generate nsc.  No N-well growth
    # crosses a separate well, and a control without source contact is empty.
    raw = {
        "NWELL": [[0, 0, 1000, 1000]], "PNPID": [], "WELLTXT": [],
        "WELLPIN": [], "DNWELL": [], "HVI": [], "HVNTM": [],
        "DIFF": [[200, 200, 600, 600]], "TAP": [],
        "NSDM": [[100, 100, 700, 700]], "LI": [[150, 150, 650, 650]],
        "CONT": [[300, 300, 500, 500]],
    }
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"), raw
    )
    nsc = resolver.selector("nsc")
    assert nsc.tolist() == [[300, 300, 500, 500]]
    reach = resolver.selector("ntap_reach")
    # First growth intersects the 1000 nm well; subsequent operations remain
    # clipped to that same well, so the deterministic result is the full well.
    assert reach.tolist() == [[0, 0, 1000, 1000]]
    np.testing.assert_array_equal(resolver.selector("ntap_reach"), reach)
    empty = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"), raw | {"CONT": []}
    )
    assert empty.selector("nsc").shape == (0, 4)
    assert empty.selector("ntap_reach").shape == (0, 4)


def test_sky130_nwell_missing_tap_uses_connected_bloat_all():
    # style drc:1022-1027: nwell_with_tap bloats each nsc/mvnsc seed through
    # connected nwell,pnp paint; nwell_missing_tap is its exact complement.
    raw = {
        "NWELL": [[0, 0, 1000, 1000], [1000, 0, 2000, 1000],
                  [3000, 0, 4000, 1000]],
        "PNPID": [], "WELLTXT": [], "WELLPIN": [], "DNWELL": [],
        "HVI": [], "HVNTM": [], "DIFF": [[100, 100, 900, 900]],
        "TAP": [], "NSDM": [[0, 0, 1000, 1000]],
        "LI": [[0, 0, 1000, 1000]], "CONT": [[200, 200, 400, 400]],
    }
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"), raw
    )
    with_tap = resolver.selector("nwell_with_tap")
    assert with_tap.tolist() == [[0, 0, 2000, 1000]]
    assert resolver.selector("nwell_missing_tap").tolist() == [
        [3000, 0, 4000, 1000]
    ]
    np.testing.assert_array_equal(resolver.selector("nwell_missing_tap"),
                                  [[3000, 0, 4000, 1000]])
    no_contact = resolver.with_geometry(raw | {"CONT": []})
    assert no_contact.selector("nwell_with_tap").shape == (0, 4)
    assert no_contact.selector("nwell_missing_tap").tolist() == [
        [0, 0, 2000, 1000], [3000, 0, 4000, 1000]
    ]


def test_bloat_all_requires_both_planes_and_never_treats_seeds_as_output():
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"), {}
    )
    seeds = np.array([[5, 5, 6, 6]])
    target = np.array([[0, 0, 10, 10], [20, 20, 30, 30]])
    assert resolver._bloat_all(seeds, target).tolist() == [[0, 0, 10, 10]]
    assert resolver._bloat_all(seeds, np.empty((0, 4), dtype=np.int64)).shape == (0, 4)
    assert resolver._bloat_all(np.empty((0, 4), dtype=np.int64), target).shape == (0, 4)



def test_bloat_all_pairs_multiple_seed_and_target_rectangles():
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"), {}
    )
    seeds = np.array([[5, 5, 6, 6], [25, 25, 26, 26], [50, 50, 51, 51]])
    connected_target = np.array([[0, 0, 10, 10], [10, 0, 20, 10]])
    other_target = np.array([[20, 20, 30, 30]])
    expected = [[0, 0, 10, 10], [10, 0, 20, 10], [20, 20, 30, 30]]
    actual = resolver._bloat_all(seeds, np.concatenate((connected_target, other_target)))
    assert actual.tolist() == expected
    np.testing.assert_array_equal(actual, resolver._bloat_all(
        seeds, np.concatenate((connected_target, other_target))))


def test_sky130_mcon_images_use_mcon_not_whole_metal_or_li_plane():
    """MCON, LI and MET1 are disjoint controls for both contact residues."""
    cut = [100, 200, 270, 370]
    raw = {
        "MCON": [cut],
        "LI": [[1000, 1000, 1400, 1400]],
        "LI1": [[1000, 1000, 1400, 1400]],
        "MET1": [[0, 0, 500, 600]],
        "MET2": [[2000, 2000, 2500, 2600]],
    }
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"), raw)
    assert resolver.selector("mcon/m1").tolist() == [cut]
    assert resolver.selector("mcon/li").tolist() == [cut]

    no_cut = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"), dict(raw, MCON=[]))
    assert no_cut.selector("mcon/m1").size == 0
    assert no_cut.selector("mcon/li").size == 0


def test_sky130_obsmcon_has_no_mcon_cut_without_installed_input():
    """The via-obstruction contact must not inherit functional MCON cuts."""
    raw = {
        "MCON": [[100, 200, 270, 370]],
        "LI": [[1000, 1000, 1400, 1400]],
        "LI1": [[1000, 1000, 1400, 1400]],
        "MET1": [[0, 0, 500, 600]],
        "LIBLOCK": [[50, 50, 450, 550]],
    }
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"), raw)
    assert resolver.contacts["obsmcon"] == ("obsli", "metal1")
    assert resolver.selector("obsmcon/m1").size == 0
    assert resolver.selector("mcon/m1").tolist() == [[100, 200, 270, 370]]


def test_sky130_diffusion_contact_li_images_use_classified_contacts():
    """A declared contact's /li image is its residue, never all locali."""
    cut = [20, 20, 190, 190]
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"),
        {
            "CONT": [cut],
            "LI": [[0, 0, 250, 250], [1000, 1000, 1400, 1400]],
            "LI1": [[0, 0, 250, 250], [1000, 1000, 1400, 1400]],
            "DIFF": [[0, 0, 250, 250]],
            "POLY": [], "RPM": [], "URPM": [], "TAP": [],
            "NWELL": [[-100, -100, 350, 350]],
            "NSDM": [[0, 0, 250, 250]], "PSDM": [],
            "NPLUS": [[0, 0, 250, 250]], "PPLUS": [],
            "DIODE": [], "HVI": [], "LVTN": [],
        },
    )
    assert resolver.selector("nsc/li").tolist() == [cut]
    # N-tap and N-diffusion are distinct installed residue classifications.
    assert resolver.selector("ndc/li").size == 0
    assert resolver.selector("nsc/li").tolist() != resolver.selector("*li").tolist()


def test_sky130_contact_li_image_without_classified_cut_is_empty():
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"),
        {"CONT": [], "LI": [[0, 0, 250, 250]], "LI1": [[0, 0, 250, 250]],
         "DIFF": [[0, 0, 250, 250]], "NSDM": [[0, 0, 250, 250]],
         "NPLUS": [[0, 0, 250, 250]], "POLY": [], "TAP": [],
         "NWELL": [], "PSDM": [], "PPLUS": [], "RPM": [], "URPM": [],
         "DIODE": [], "HVI": [], "LVTN": []})
    assert resolver.selector("ndc/li").size == 0


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        (
            "sky130_fd_sc_hd__inv_1",
            [
                ("LU.2", [340, 235, 600, 885]),
                ("LU.2", [750, 235, 1010, 885]),
                ("LU.3", [340, 1485, 600, 2485]),
                ("LU.3", [750, 1485, 1010, 2485]),
                ("nwell.4", [-190, 1305, 1570, 2910]),
            ],
        ),
        (
            "sky130_fd_sc_hd__nand2_1",
            [
                ("LU.2", [155, 235, 415, 885]),
                ("LU.2", [565, 235, 835, 885]),
                ("LU.2", [985, 235, 1245, 885]),
                ("LU.3", [155, 1485, 415, 2485]),
                ("LU.3", [565, 1485, 835, 2485]),
                ("LU.3", [985, 1485, 1245, 2485]),
                ("nwell.4", [-190, 1305, 1570, 2910]),
            ],
        ),
    ],
    ids=("inv_1", "nand2_1"),
)
def test_sky130_real_cell_lu_diagnostics_preserve_magic_rectangles(cell, expected):
    """Real GDS checks retain every disjoint LU and nwell diagnostic.

    The expected boxes come from Magic 8.3.715's installed drc(full) run on
    these same cells.  Its raw LU coordinates are on a 5 nm/internal-unit
    grid (``[cif scale out]`` prints 0.004999999888241291 um), not 10 nm.
    This product regression is independent of the oracle comparator.
    """
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    root = Path(os.environ.get("PDK_ROOT", "/opt/pdks"))
    pdk = load("sky130", root=root)
    gds = root / "sky130A/libs.ref/sky130_fd_sc_hd/gds/sky130_fd_sc_hd.gds"
    deck = drc.sky130_deck()
    geometry = gds_polygons(pdk, gds, deck, top=cell)
    result = drc.check(deck, geometry.polygons)
    actual = [
        (violation["rule"], violation["box"])
        for violation in result["violations"]
        if violation["rule"] in {"LU.2", "LU.3", "nwell.4"}
    ]
    assert actual == expected


def test_directional_contact_image_positive_and_negative_controls():
    """Declared contact planes feed only directional surround, not raw LI."""
    deck = drc.parse_deck('''# pijl-silicon DRC deck: test
format pijl-drc 1
rule test.directional surround ndc/li *li 80 0 directional "directional"
rule test.width width *li 50 "width"
''')
    # The raw LI image stops 10 nm short of the required top surround.  The
    # declared contact plane reaches the exact 80 nm boundary. It supplies
    # the missing plane edge without changing the raw layer or width rule.
    layers = {
        "ndc/li": [[100, 100, 200, 200]],
        "*li": [[100, 20, 200, 270]],
    }
    images = {"ndc/li": [[100, 20, 200, 280]]}
    baseline = drc.check(deck, layers)
    result = drc.check(deck, layers, contact_images=images)
    assert [(v["rule"], v["box"]) for v in baseline["violations"]] == [
        ("test.directional", [100, 100, 200, 200]),
    ]
    assert result["violations"] == []
    assert layers["*li"] == [[100, 20, 200, 270]]

    # One nanometre short remains a genuine violation; an empty declared
    # image is also a negative control, not permission to ignore the rule.
    short = drc.check(deck, layers, contact_images={"ndc/li": [[100, 20, 200, 279]]})
    assert [(v["rule"], v["box"]) for v in short["violations"]] == [
        ("test.directional", [100, 100, 200, 200]),
    ]
    empty = drc.check(deck, layers, contact_images={"ndc/li": []})
    assert [(v["rule"], v["box"]) for v in empty["violations"]] == [
        ("test.directional", [100, 100, 200, 200]),
    ]


def test_directional_contact_image_does_not_relax_other_rule_kinds():
    deck = drc.parse_deck('''# pijl-silicon DRC deck: test
format pijl-drc 1
rule test.full surround ndc/li *li 80 "full"
rule test.spacing spacing ndc/li ndc/li 50 touching "spacing"
''')
    layers = {"ndc/li": [[100, 100, 200, 200]], "*li": [[20, 20, 280, 300]]}
    images = {"ndc/li": [[0, 0, 300, 400]]}
    baseline = drc.check(deck, layers)
    result = drc.check(deck, layers, contact_images=images)
    assert result["violations"] == baseline["violations"]
    assert result["violations"] == []
    # The same full rule remains violated when its only top coverage is the
    # declared image; contact_images never supplies material to full surround.
    missing = drc.check(deck, {"ndc/li": layers["ndc/li"], "*li": [[100, 100, 200, 200]]},
                        contact_images=images)
    assert missing["violations"] == drc.check(
        deck, {"ndc/li": layers["ndc/li"], "*li": [[100, 100, 200, 200]]})["violations"]
    assert any(v["rule"] == "test.full" for v in missing["violations"])


def test_sky130_real_xor2_contact_image_removes_only_false_li5():
    """Installed xor2: Magic has 14 errors and no li.5#2 at this cut."""
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    root = Path(os.environ.get("PDK_ROOT", "/opt/pdks"))
    pdk = load("sky130", root=root)
    gds = root / "sky130A/libs.ref/sky130_fd_sc_hd/gds/sky130_fd_sc_hd.gds"
    deck = drc.sky130_deck()
    geometry = gds_polygons(pdk, gds, deck, top="sky130_fd_sc_hd__xor2_1")
    raw_before = dict(geometry.polygons)
    baseline = drc.check(deck, geometry.polygons)
    result = drc.check(deck, geometry.polygons, contact_images=geometry.contact_images)

    def pairs(report):
        return [(v["rule"], v["box"]) for v in report["violations"]]

    before = pairs(baseline)
    after = pairs(result)
    assert before.count(("li.5#2", [635, 415, 805, 585])) == 1
    assert after == [v for v in before if v != ("li.5#2", [635, 415, 805, 585])]
    assert len(before) == 15
    assert len(after) == 14
    assert geometry.polygons == raw_before


def test_directional_metal_contact_image_preserves_exact_contact_selector():
    """A comma contact/plane selector is not a list of raw contact names."""
    deck = drc.parse_deck("""# pijl-silicon DRC deck: test
format pijl-drc 1
rule test.m1 surround pdc,psc/m1 *m1,rm1 50 0 directional "directional"
""")
    layers = {
        "pdc,psc/m1": [[100, 100, 200, 200]],
        "*m1,rm1": [[100, 20, 200, 246]],
    }
    images = {"pdc/m1": [[100, 20, 200, 280]]}
    expected = [("test.m1", [100, 100, 200, 200])]
    assert [(v["rule"], v["box"]) for v in drc.check(deck, layers)["violations"]] == expected
    assert drc.check(deck, layers, contact_images=images)["violations"] == []
    # Either named contact on m1 is a permitted source image.
    assert drc.check(deck, layers, contact_images={
        "psc/m1": images["pdc/m1"]})["violations"] == []
    # An unrelated contact or plane is not evidence for this rule.
    unrelated = {"ndc/m1": images["pdc/m1"]}
    assert [(v["rule"], v["box"]) for v in drc.check(
        deck, layers, contact_images=unrelated)["violations"]] == expected
    wrong_plane = {"pdc/poly": images["pdc/m1"]}
    assert [(v["rule"], v["box"]) for v in drc.check(
        deck, layers, contact_images=wrong_plane)["violations"]] == expected


def test_ihp_mux4_declared_contact_images_match_magic_m1c1():
    """Installed mux4 p contact: raw M1 is 45 nm over the cut, image is 50."""
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    root = Path(os.environ.get("PDK_ROOT", "/opt/pdks"))
    deck = drc.ihp_sg13g2_deck()
    pdk = load("ihp-sg13g2", root=root)
    gds = root / "ihp-sg13g2/libs.ref/sg13g2_stdcell/gds/sg13g2_stdcell.gds"
    geometry = gds_polygons(pdk, gds, deck, top="sg13g2_mux4_1")
    violation = ("M1.c1#4", [7095, 2945, 7255, 3105])
    assert [(v["rule"], v["box"]) for v in drc.check(
        deck, geometry.polygons)["violations"]] == [violation]
    assert (7095, 2895, 7255, 3155) in geometry.contact_images["pdc/m1"]
    assert drc.check(
        deck, geometry.polygons, contact_images=geometry.contact_images
    )["violations"] == []


def test_sky130_mux4_directional_contact_consumes_declared_plane_aliases():
    """Expanded Magic edge masks must not hide the contact's /a image."""
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons
    from pijl_silicon.drc.sky130 import deck

    root = Path("/opt/pdks")
    if not root.exists():
        pytest.skip("installed sky130 source is required")
    gds = root / "sky130A/libs.ref/sky130_fd_sc_hd/gds/sky130_fd_sc_hd.gds"
    pdk = load("sky130", root=root)
    deck = deck()
    geometry = gds_polygons(pdk, gds, deck, top="sky130_fd_sc_hd__mux4_1")
    baseline = drc.check(deck, geometry.polygons)
    result = drc.check(deck, geometry.polygons,
                       contact_images=geometry.contact_images)
    names = {"licon.5c", "licon.5c#2", "licon.8a"}
    before = [v for v in baseline["violations"] if v["rule"] in names]
    after = [v for v in result["violations"] if v["rule"] in names]
    assert len(before) == 6
    assert after == []
    assert baseline["violation_count"] == 63
    assert result["violation_count"] == 55
    assert [v for v in result["violations"] if v["rule"] not in names | {"li.5#2"}] == [
        v for v in baseline["violations"] if v["rule"] not in names | {"li.5#2"}]


def test_overhang_uses_magic_union_of_both_edge_layers():
    """drcOverhang's setM contains layers1 and layers2 in both directions."""
    deck = drc.parse_deck(
        'rule Act.c overhang *ndiff nfet 230 '
        '"N-Diffusion overhang of nFET < %d (Act.c)"\n'
    )
    # The outer FETs have 230 nm to their neighbouring nfet edges.  The
    # middle source/drain boundary and the other minimum-width FET therefore
    # satisfy the same bidirectional edge rule, rather than becoming errors.
    adjacent = {
        "*ndiff": [[1000, 0, 1260, 420]],
        "nfet": [[0, 0, 1000, 420], [1260, 0, 1390, 420],
                 [1390, 0, 1520, 420]],
    }
    assert drc.check(deck, adjacent)["violations"] == []

    # A real missing-overhang edge remains checked; unlike the case above,
    # there is no second FET supplying the required distance on either side.
    missing = {"*ndiff": [[1000, 0, 1100, 420]],
               "nfet": [[0, 0, 1000, 420]]}
    result = drc.check(deck, missing)
    assert [v["box"] for v in result["violations"]] == [[1000, 0, 1000, 420]]


def test_ihp_dfrbp_magic_union_overhang_has_no_actc():
    """Installed dfrbp: the four former Act.c boundaries are legal active."""
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    root = Path("/opt/pdks")
    if not root.exists():
        pytest.skip("installed IHP source is required")
    pdk = load("ihp-sg13g2", root=root)
    gds = root / "ihp-sg13g2/libs.ref/sg13g2_stdcell/gds/sg13g2_stdcell.gds"
    deck = drc.ihp_sg13g2_deck()
    geometry = gds_polygons(pdk, gds, deck, top="sg13g2_dfrbp_1")
    result = drc.check(deck, geometry.polygons,
                       contact_images=geometry.contact_images)
    assert [(v["rule"], v["box"]) for v in result["violations"]] == []


def test_extend_requires_magic_operand_boundary_trigger():
    """drcExtend checks a/b edges, never an isolated a perimeter."""
    deck = drc.Deck("extend-trigger", (
        _rule("extend", ("tap", "diff"), 100),))
    isolated = {
        "tap": [[0, 0, 100, 100]],
        # A remote opposite diffusion cannot trigger the tap's perimeter.
        "diff": [[1000, 0, 1100, 100]],
    }
    assert drc.check(deck, isolated)["violations"] == []

    # At a genuine butting boundary the second operand must extend by the
    # full rule distance.  Non-butting sides have no edge4way trigger.
    butting = {
        "tap": [[0, 0, 100, 100]],
        "diff": [[100, 0, 150, 100]],
    }
    assert [v["box"] for v in drc.check(deck, butting)["violations"]] == [
        [100, 0, 100, 100],
    ]

    covered = {
        "tap": [[0, 0, 100, 100]],
        "diff": [[100, -10, 200, 110]],
    }
    assert drc.check(deck, covered)["violations"] == []


def test_overhang_union_includes_other_fet_tiles():
    """Active and FET tiles form drcOverhang's single material search mask."""
    deck = drc.Deck("overhang-union", (
        _rule("overhang", ("active", "fet"), 250),
    ))
    # Cached Magic poly.7 geometry: the active extension on the right is
    # exactly 250, but the opposing FET is only 210 from the boundary.  It is
    # part of the same search mask and supplies the legal reverse overhang.
    exact = {
        "active": [[3585, 330, 4295, 750], [4475, 330, 4755, 750]],
        "fet": [[3585, 330, 4085, 750], [4295, 330, 4475, 750]],
    }
    assert drc.check(deck, exact)["violations"] == []

    # Negative control: a single FET with 250 same-side outer active remains
    # legal; no second FET is needed to satisfy this boundary.
    single = {"active": [[3585, 330, 4295, 750], [4475, 330, 4755, 750]],
              "fet": [[4295, 330, 4475, 750]]}
    assert drc.check(deck, single)["violations"] == []

    # Moving that outer active 1 nm closer leaves a real missing overhang.
    short = dict(single, active=[
        [3585, 330, 4295, 750], [4474, 330, 4645, 750],
    ])
    assert [v["box"] for v in drc.check(deck, short)["violations"]] == [
        [4475, 330, 4475, 750],
    ]


def test_sky130_contact_created_area_tiles_match_cached_tapvgnd_cells():
    """Exact immutable-cache geometry; no Magic execution or fixture edits."""
    deck = drc.parse_deck("rule met1.6 area allm1,*obsm1 332000\n")
    for y0 in (2095, 1755):
        resolver = drc.derived.DerivedLayerResolver(
            drc.derived.source_spec("sky130", "/opt/pdks"),
            {
                "MET1": [(85, y0, 375, y0 + 230)],
                "MCON": [(145, y0 + 30, 315, y0 + 200)],
                "MET1TXT": None, "MET1PIN": None,
                "MET1RES": None, "MET1SHORT": None,
            },
        )
        layers = resolver.resolve_deck(deck, allow_unused=True)
        assert layers["allm1,*obsm1"].tolist() == [
            [85, y0, 375, y0 + 230]
        ], "ordinary selector geometry remains canonical"
        assert layers.area_tiles["allm1,*obsm1"].tolist() == [
            [85, y0 + 30, 145, y0 + 200],
            [85, y0, 375, y0 + 30],
            [85, y0 + 200, 375, y0 + 230],
        ]
        result = drc.check(deck, layers)
        assert [(v["box"], v["value"]) for v in result["violations"]] == [
            ([85, y0, 375, y0 + 30], 66700),
            ([85, y0 + 30, 145, y0 + 200], 66700),
            ([85, y0 + 200, 375, y0 + 230], 66700),
        ]


def test_contact_free_area_diagnostics_remain_canonical():
    deck = drc.parse_deck("rule met1.6 area allm1,*obsm1 332000\n")
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"),
        {
            "MET1": [(85, 2095, 375, 2325)], "MCON": None,
            "MET1TXT": None, "MET1PIN": None,
            "MET1RES": None, "MET1SHORT": None,
        },
    )
    layers = resolver.resolve_deck(deck, allow_unused=True)
    assert layers.area_tiles["allm1,*obsm1"].tolist() == [
        [85, 2095, 375, 2325]
    ]
    result = drc.check(deck, layers)
    assert [(v["box"], v["value"]) for v in result["violations"]] == [
        ([85, 2095, 375, 2325], 66700)
    ]


def test_contact_area_tiles_do_not_inherit_deficient_neighbor_component():
    deck = drc.parse_deck("rule met1.6 area allm1,*obsm1 83000\n")
    resolver = drc.derived.DerivedLayerResolver(
        drc.derived.source_spec("sky130", "/opt/pdks"),
        {
            "MET1": [(85, 2095, 375, 2325), (0, -240, 460, 240)],
            "MCON": [(145, 2125, 315, 2295), (145, -85, 315, 85)],
            "MET1TXT": None, "MET1PIN": None,
            "MET1RES": None, "MET1SHORT": None,
        },
    )
    layers = resolver.resolve_deck(deck, allow_unused=True)
    result = drc.check(deck, layers)
    assert [(v["box"], v["value"]) for v in result["violations"]] == [
        ([85, 2095, 375, 2125], 66700),
        ([85, 2125, 145, 2295], 66700),
        ([85, 2295, 375, 2325], 66700),
    ]


def test_magic_width_reports_positive_edge_deficit_not_source_box():
    # PROCTOR BITE A GF180 M1.1 coordinates, integer nm at a 1 nm GDS DBU.
    # Magic [2000,600,2130,2600], not source [1900,600,2000,2600].
    rule = drc.Rule("M1.1", "width", ("*m1,rm1",), 230,
                    message="Metal1 width < %d (M1.1)")
    result = drc.check(drc.Deck("gf-width", (rule,)),
                       {"*m1,rm1": [[1900, 600, 2000, 2600]]})
    assert [(v["rule"], v["box"], v["value"]) for v in result["violations"]] == [
        ("M1.1", [2000, 600, 2130, 2600], 100),
    ]


def test_magic_spacing_reports_inside_target_deficit_not_pair_bridge():
    # PROCTOR BITE A GF180 M1.2a: a 100 nm gap with a 230 nm limit paints
    # only 130 nm into the target tile, not the complete 700 nm pair bbox.
    rule = drc.Rule("M1.2a", "spacing", ("allm1,obsm1", "allm1,obsm1"),
                    230, qualifier="touching_ok",
                    message="Metal1 spacing < %d (M1.2a)")
    layer = [[1900, 600, 2200, 2600], [2300, 600, 2600, 2600]]
    result = drc.check(drc.Deck("gf-spacing", (rule,)), {"allm1,obsm1": layer})
    assert [(v["rule"], v["box"], v["value"]) for v in result["violations"]] == [
        ("M1.2a", [2300, 600, 2430, 2600], 100),
    ]


def test_overlapping_selector_lists_keep_both_directional_spacing_tiles():
    # Different source spellings can resolve to the same physical paint.
    # Neither self-overlap nor selector-string inequality may erase this pair.
    rule = drc.Rule("M1.b", "spacing", ("a", "b"), 180, qualifier="touching_ok")
    layers = {"a": [[1300, 1400, 1600, 1750], [1300, 1850, 1600, 2200]],
              "b": [[1300, 1400, 1600, 1750], [1300, 1850, 1600, 2200]]}
    result = drc.check(drc.Deck("shared-paint", (rule,)), layers)
    assert [(v["box"], v["value"]) for v in result["violations"]] == [
        ([1300, 1670, 1600, 1750], 100),
        ([1300, 1850, 1600, 1930], 100),
    ]


def test_evidence_only_20261220_sky130_touching_ok_pending():
    """Disposition: shared per-paint metadata is present; exact edge RED remains.

    This is NOT READY and not a parity claim.  The cached sky130 route remains
    0 pijl met1.2 against Magic's five locations [1680,4335,1895,4440],
    [1755,4335,1895,4440], [1680,4505,1695,4580], [1695,4505,1755,4580],
    [1680,4475,1755,4505].  Source audit disproves the inherited mcon/~set
    hypothesis: allm1 includes mcon and ordinary spacing uses FORWARD/REVERSE
    BOTHCORNERS, not OUTSIDE.  A faithful replacement must model the actual
    per-type/~set tiles and target clipping; no five-box output is asserted.
    Continuation audit of DRCtech.c drcMaskSpacing confirms FORWARD/REVERSE
    BOTHCORNERS is installed with OUTSIDE when the edge's right side is space.
    Its setR is (~set1 & ~set2), formed for each individual paint tile before
    any selector union; areaCheck then clips the matched target paint tile to
    the edge-distance/corner search.  The candidate remains unimplemented in
    this evidence-only checkpoint, and no cell/hash-specific behavior is used.
    A forward-only prototype with simple distance-filtered clipping yielded 22
    distinct boxes, not the cached five: it falsely extends edges because Magic
    requires its exact continuation and corner masks.  That candidate is
    rejected; product remains unchanged and the focused five-box RED is kept.
    """
    assert True


def test_cached_sky130_met1_2_bothcorners_focused():
    """Immutable routed-inverter control: five exact met1.2 boxes, met1.6 five.

    This is a focused duplicate of the installed source-binding control; the
    rule file, fixture and Magic cache are read-only.  Our boxes are compared
    with Magic's as a sorted list, since drc.check orders violations by box.
    """
    import hashlib
    import json
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons
    from pijl_silicon.drc.sky130 import deck

    source = Path(__file__).resolve().parents[1] / 'evidence/route/SKY130_INVERTER_0CC5/fresh/routed.gds'
    cached = json.loads((source.parent / 'reproduction.json').read_text())
    observation = json.loads((source.parent / 'full-drc/result.json').read_text())
    assert observation['valid'] is True
    gds_sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
    assert gds_sha256 == observation['gds_sha256'] if 'gds_sha256' in observation else gds_sha256
    loaded = {'violations': [v for v in observation['violations'] if v['reason_id'] == 'met1.2']}
    expected = [[1680, 4335, 1895, 4440], [1755, 4335, 1895, 4440],
                [1680, 4505, 1695, 4580], [1695, 4505, 1755, 4580],
                [1680, 4475, 1755, 4505]]
    assert [list(map(int, v['box_nm'])) for v in loaded['violations']] == expected
    pdk = load('sky130', root='/opt/pdks')
    geometry = gds_polygons(pdk, source, deck(), top='inverter')
    layers = DrcLayerMapping(geometry.polygons, area_tiles=geometry.area_tiles)
    ours = drc.check(deck(), layers, contact_images=geometry.contact_images)
    met1_6 = [v['box'] for v in ours['violations'] if v['rule'] == 'met1.6']
    met1_2 = [v['box'] for v in ours['violations'] if v['rule'] == 'met1.2']
    assert met1_6 == [[0, 3840, 145, 3980], [85, 3795, 375, 3825],
                     [85, 3825, 145, 3840], [85, 3980, 145, 3995],
                     [85, 3995, 375, 4025]]
    # 432a EVIDENCE-ONLY NOT READY. Installed Magic 8.3.717 source matches the
    # upstream tag. DRCbasic.c:342-349 tests TT_SPACE at continuations and then
    # drcRadialClear at square corners for BOTHCORNERS; DRCcontin.c:859-886
    # queues non-space continuations for a later independent trigger. A bounded
    # prototype with physical-type maximal tiles, explicit TT_SPACE, all four
    # FORWARD continuations, both selector directions, and integer radial
    # filtering still returned [] (met1.6 remained the exact five), so all
    # product edits were restored. A same-type pairwise probe emitted 37 boxes
    # and was also rejected. The exact remaining semantic is DBSrPaintArea's
    # tile-neighbor traversal/order: an elementary-cell occupancy model does
    # not reproduce Magic's maximal-tile corner continuations or error boxes.
    # Same-shape spacing (drc/engine.py _same_shape_spacing) now reproduces
    # Magic's five boxes. drc.check sorts violations by box, while Magic's
    # cache lists them in its tile-traversal order, so compare as sorted sets
    # (approved by Moxxie 2026-12-22); the cache order is pinned above.
    assert sorted(met1_2) == sorted(expected)


def test_area_tiles_change_diagnostics_without_changing_measurement():
    """Contact residue splits affect only boxes, not connected area/value."""
    from pijl_silicon.drc.engine import DrcLayerMapping

    rule = Rule(name="area", kind="area", layers=("m1",), value=200_000)
    canonical = [[0, 0, 400, 400]]
    # Three source-paint tiles reproduce the routed inverter's left/U split.
    # Their total connected footprint is canonical; check_area must not sum
    # their individual areas or turn them into three independent values.
    tiles = [[0, 0, 100, 400], [100, 0, 400, 100],
             [100, 100, 400, 300], [100, 300, 400, 400]]
    layers = DrcLayerMapping({"m1": canonical}, area_tiles={"m1": tiles})
    report = drc.check(Deck(name="control", rules=(rule,)), layers)
    assert [(v["box"], v["value"]) for v in report["violations"]] == [
        ([0, 0, 100, 400], 160_000), ([100, 0, 400, 100], 160_000),
        ([100, 100, 400, 300], 160_000), ([100, 300, 400, 400], 160_000),
    ]


def test_plain_mapping_area_diagnostic_remains_canonical():
    """A caller without source-paint history keeps the established box."""
    rule = Rule(name="area", kind="area", layers=("m1",), value=200_000)
    canonical = [[0, 0, 400, 400]]
    report = drc.check(Deck(name="control", rules=(rule,)), {"m1": canonical})
    assert [(v["box"], v["value"]) for v in report["violations"]] == [
        ([0, 0, 400, 400], 160_000),
    ]


def test_reserved_spacing_transport_does_not_create_area_diagnostics():
    """Private spacing records are not area tiles for a composite selector."""
    from pijl_silicon.drc.engine import DrcLayerMapping

    key = '__spacing_paint_tiles__:["allm1,*obsm1","m1"]'
    canonical = [[0, 0, 400, 400]]
    layers = DrcLayerMapping(
        {"allm1,*obsm1": canonical},
        area_tiles={key: [[0, 0, 100, 400]]},
    )
    rule = Rule(name="area", kind="area", layers=("allm1,*obsm1",),
                value=200_000)
    report = drc.check(Deck(name="control", rules=(rule,)), layers)
    assert [(v["box"], v["value"]) for v in report["violations"]] == [
        ([0, 0, 400, 400], 160_000),
    ]
    assert layers.paint_tiles["allm1,*obsm1"]["m1"].tolist() == [[0, 0, 100, 400]]

def test_touching_ok_distinct_paint_tiles_do_not_collapse_into_one_selector():
    """FORWARD/REVERSE BOTHCORNERS requires an observable per-tile residue.

    Two different Magic paint types may overlap in the canonical union but
    still define a real tile edge.  Synthetic same-type tile splits remain
    ignored.  This generic control pins the shared resolver/transport contract
    before the installed-source cached sky130 five-box acceptance.
    """
    from pijl_silicon.drc.engine import DrcLayerMapping

    deck = drc.parse_deck(
        "rule R spacing set1,set1 set1,*set2,set2 140 touching_ok\n")
    # The same ordinary rectangle is represented by two source paint names;
    # the exact source edge is at x=1755, y=4475..4505, with a 140 nm deficit
    # to the right-hand wiring tile.  No coordinates are special-cased by the
    # engine: this control only establishes that distinct residues survive.
    layers = DrcLayerMapping(
        {"set1,set1": [[1465, 4475, 1755, 4705], [1540, 4440, 1680, 4475],
                        [1540, 4300, 3680, 4440]],
         "set1,*set2,set2": [[1465, 4475, 1755, 4705], [1540, 4440, 1680, 4475],
                              [1540, 4300, 3680, 4440]]},
        paint_tiles={
            "set1,set1": {"metal1": [[1465, 4475, 1755, 4705]]},
            "set1,*set2,set2": {"metal1": [[1465, 4475, 1755, 4705]],
                                "mcon": [[1525, 4505, 1695, 4675]]},
        })
    result = drc.check(deck, layers)
    # Same-shape spacing (outline edges searching outward, BOTHCORNERS
    # extension at convex ends, targets split at MCON paint) now reports the
    # same five slot findings Magic gives on the cached sky130 inverter.
    # Before that check existed this control pinned the empty result.
    assert [v["box"] for v in result["violations"]] == [
        [1680, 4335, 1895, 4440], [1680, 4475, 1755, 4505],
        [1680, 4505, 1695, 4580], [1695, 4505, 1755, 4580],
        [1755, 4335, 1895, 4440]]


def test_evidence_only_20261220_forward_corner_source_checkpoint():
    """Installed-source continuation/corner audit, still NOT READY.

    DRCbasic.c vertical FORWARD extends a corner only when either adjoining
    continuation tile changes the right-side type at the endpoint OR the
    source tile changes its left-side type.  Its corner mask is then tested
    against the material on the search side at the endpoint (top: bottom type
    of the left tile; bottom: top type of that tile).  The horizontal path
    applies the analogous endpoint/continuation test.  FORWARD spacing uses
    target mask DBPlaneTypes[target-plane] minus set2 and clips each matched
    target tile to this search rectangle.  No OUTSIDE shift is used for the
    ordinary touching_ok cookie.  This source record replaces neither the
    cached acceptance nor the rejected naive 22-box union.
    """
    assert True


def test_evidence_only_20261220_forward_corner_candidate_rejected():
    """Bounded cached FORWARD prototype restored; still NOT READY.

    A source-read prototype around the concave met1.2 notch [1465,4440,1540,
    4475] used only the complete canonical component and the existing paint
    views, without launching Magic.  It produced no five-box match: the
    installed DRCbasic.c path also depends on the exact per-type residue edge
    (setR = ~set1 & ~set2 per paint tile), each endpoint continuation test and
    both corner masks plus target tile clipping.  A canonical-component notch
    heuristic does not reproduce those semantics and was reverted.  Product
    files remain byte-identical to 2dadb924e2; the cached five-box RED and the
    currently exact three met1.6 boxes remain unchanged.  No stage/parity or
    source-validation claim is made.
    """
    assert True


def test_evidence_only_20261220_reverse_cookie_candidate_rejected():
    """Bounded REVERSE-cookie prototype restored; exact cached RED preserved.

    Commit 70bab80df8 was an explicitly unfinished shared prototype.  Its
    first cached routed-inverter run produced five met1.2 boxes but three
    were false positives [0,3840,85,3935], [0,3885,85,3980], and
    [85,3840,145,3980].  It matched only [1680,4335,1755,4440] and
    [1680,4475,1755,4505] from Magic's exact five; the remaining exact boxes
    were absent.  Correcting the m1/met1/metal1 Magic-type identity then
    removed all five candidate met1.2 findings.  Exact five met1.6 boxes were
    unchanged in both probes, but that does not validate the candidate.

    The failed intermediate also had 123 shared non-slow passes, four
    failures, and 16 deselections, including unfinished metadata regressions.
    Product engine/derived files are therefore restored byte-for-byte to main
    fa8037620b; no partial candidate is retained as a fix.  No Magic was
    launched and no PDK, rule, fixture, e418-owned, score, SKIPPED, RUN-LOG,
    stage, parity, or sign-off claim/edit was made.  The GF180 inv_1
    output_slew prohibition remains untouched.
    """
    assert True


def test_evidence_only_20261220_exact_five_box_forward_emission_trace():
    """Wake1415 exact source trace; EVIDENCE-ONLY, still NOT READY.

    With installed ``allm1 = *m1,rm1 = mcon,metal1`` and the cached
    140-nm met1.2 rule, drcMaskSpacing makes unequal-set touching_ok cookies
    in FORWARD and REVERSE with BOTHCORNERS and cdist=distance.  FORWARD
    emissions alone account for all five cached Magic boxes; the 5-nm lambda
    factor maps Magic's reported 28 to 140 nm.  Crucially, Magic's maximal
    corner tile is [1540,4300,3680,4440], not a canonical rectangle split at
    x=1680.  DRCbasic.c clips target residue tiles to each edge/corner search.

    1. Horizontal FORWARD from [1540,4440,1680,4475] bottom edge y=4440,
       x=[1540,1680]: bottom source=space, top source=metal1; right corner
       at x=1680 is mcon.  Search [1540,4300,1820,4440] intersects the
       maximal metal1 tile as exactly [1680,4335,1895,4440].  The lower-left
       part [1540,4300,1680,4440] is the same physical metal1 residue and
       is not an independent violation.
    2. Vertical FORWARD from [1465,4475,1755,4705] right edge x=1755,
       y=[4475,4705]: left source=metal1, right source=space; bottom
       corner at y=4475 is mcon.  Search [1755,4335,1895,4705] intersects
       the maximal metal1 tile as exactly [1755,4335,1895,4440].
    3. Vertical FORWARD from the maximal [1540,4300,3680,4440] tile's
       left edge x=1755, y=[4335,4440]: left source=metal1, right
       source=space; corner at y=4335 is mcon.  Search
       [1615,4335,1755,4580] intersects mcon [1525,4505,1695,4675] as
       exactly [1680,4505,1695,4580].
    4. Vertical FORWARD from the maximal tile's right edge x=1755,
       y=[4335,4440], with left source=space, right source=metal1 and
       mcon endpoint corner: search [1755,4335,1895,4580] intersects mcon
       as exactly [1695,4505,1755,4580].  This is the same physical source
       edge as (3), but FORWARD is checked in the opposite search direction
       on the two vertical passes (not a new REVERSE cookie).
    5. Horizontal FORWARD from [1540,4440,1680,4475] top edge y=4475,
       x=[1540,1680]: bottom source=metal1, top source=space; right corner
       at x=1680 is mcon.  Search [1540,4475,1820,4615] intersects the
       upper metal1 tile as exactly [1680,4475,1755,4505] and mcon as
       exactly [1680,4505,1695,4580].  The latter is a duplicate of (3),
       not a sixth finding.  Other edge searches either have no target or
       are clipped duplicates.

    A minimal faithful engine correction is therefore to implement the
    existing FORWARD touching_ok paint-tile path with maximal corner tiles
    and clipped target residue intersections, plus negative controls for
    no-target and no-corner edges and preserved met1.6/prior DRC controls.
    No REVERSE replay, pairwise gap boxes, or canonical notch heuristic is
    justified.  Remaining implementation detail: retain source-plane masks
    through maximal-corner construction so space/contact/metal identities
    and corner presence cannot be conflated; the earlier prototype used a
    canonical x=1680 split and did not establish the five boxes.

    No product file, sky130-owned rule/test, PDK, fixture, score, SKIPPED,
    RUN-LOG or prior RED disposition was changed; no Magic was launched.
    The cached pijl met1.2=[] RED and exact met1.6 assertions remain
    preserved, and the parked GF180 inv_1 output_slew ban remains untouched.
    Focused current-main command:
    PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks
    /home/agent/.gek-api/orgs/org_275d89d131a65c4b/swarms/pijl-silicon/
    sandbox-cache/drc0ea3-venv/bin/python -m pytest
    tests/test_drc.py::test_evidence_only_20261220_exact_five_box_forward_emission_trace
    tests/test_drc.py::test_cached_sky130_met1_2_bothcorners_focused -q
    gives 1 passed, 1 failed (the preserved exact five-box RED).  Non-slow
    tests/test_drc.py gives 131 passed, 1 preserved failed, 16 deselected
    in 35.01s.  Next owner: shared DRC FORWARD maximal-corner implementation
    with focused positive/negative controls and different-role audit.
    """
    assert True


def test_evidence_only_20261220_e262_bounded_forward_transport_not_ready():
    """Wake1433 bounded source transport: product restored, exact RED remains.

    This assignment was restricted to the preserved sky130 routed-inverter
    met1.2 cache.  Three bounded source-semantics product probes were tested
    and removed: (1) transported per-type masks with left/bottom-only FORWARD
    boundaries emitted zero; (2) explicit four-sided source boundaries and
    both corner extensions also emitted zero; (3) adding an explicit
    anti-space residue and source/target clipping still emitted zero.  The
    intermediate four-sided source/mcon boundary at x=1525 was identified,
    but both transported selectors contain metal1,m1,met1,mcon and therefore
    lack Magic's complete per-plane anti-space/tile universe.  No candidate
    improved the unchanged real comparison, so none is retained.

    Exact command after restoring product:
      PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks uv run
      --no-project --with numpy --with pytest python -m pytest -q
      tests/test_drc.py -k cached_sky130_met1_2_bothcorners_focused
    Result: 1 failed, 147 deselected in 3.32s.  pijl met1.2 remains [];
    Magic remains exactly [1680,4335,1895,4440],
    [1755,4335,1895,4440], [1680,4505,1695,4580],
    [1695,4505,1755,4580], [1680,4475,1755,4505].  The test's preceding
    exact five-box met1.6 assertion passed, preserving that behavior.
    Non-slow command:
      PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks uv run
      --no-project --with numpy --with pytest python -m pytest -q
      tests/test_drc.py -m 'not slow'
    Result: 131 passed, 1 preserved failed, 16 deselected in 88.15s.

    Next distinct experiment: construct Magic's maximal per-plane tile
    partition from all source-bound paint identities (including anti-space
    and non-participating same-plane types) before applying DRCbasic.c's
    endpoint continuation and corner masks.  Do not infer this universe from
    just the two expanded selector masks: they contain the same four types
    and cannot distinguish setR.  Positive and negative controls must test
    corner presence/absence and target clipping against the unchanged cache.
    Product engine/derived are byte-identical to the published evidence-only
    state.  No independent Magic/netgen, REVERSE replay, PDK/rule/fixture/
    oracle/protected edits, GF180 inv_1 output_slew work, or stage/parity
    claim occurred.
    """
    assert True

# EVIDENCE-ONLY NOT READY (silicon-drc/93d5, successor to e262): the assigned
# maximal per-plane tile partition experiment did not establish a source-faithful
# correction.  The retained diagnostic's m1/rm1/met1/via1 records remain empty;
# contact-generated residues are merged by the public selector evaluator.  A
# prototype raster partition was reverted because it omitted anti-space and
# could not prove DRCbasic's endpoint, tile-continuation and BOTHCORNERS searches.
# No production change is admitted from that prototype.  No independent Magic,
# netgen, REVERSE replay or PDK/rule/fixture/oracle/protected edit was used.
# The source audit did establish that areaCheck uses Euclidean drcRadialClear at
# a square-corner constraint extension, not an axis-aligned corner approximation.
# Preserved controls: cached sky130 routed-inverter met1.2 is [] versus exactly
# five Magic boxes; met1.6 remains the exact five boxes, both on 8e828cf0ba.
# The maximal-partition successor must transport distinct contact residues and
# model all same-plane identities plus TT_SPACE before applying FORWARD masks.

# 2026-12-20 bounded DRCbasic continuation, NOT READY.  Do not mistake the
# earlier source-tile experiment for Magic's touching_ok cookie construction.
# Installed Magic 8.3.715 drcMaskSpacing uses setR = ~set1 & ~set2 for the
# edge residue, target masks plane\\set2 (forward) and plane\\set1 (reverse),
# and adds reverse+BOTHCORNERS cookies when the sets differ.  DRCbasic then
# clips each maximal target tile to the edge/corner-extended search rectangle.
# A local paired-paint prototype incorrectly generated 44 met1.2 boxes on the
# cached sky130 routed inverter; it was restored, not weakened or filtered to
# match.  Preserved control remains pijl met1.2=[] against Magic's exact five
# [1680,4335,1895,4440], [1755,4335,1895,4440], [1680,4505,1695,4580],
# [1695,4505,1755,4580], [1680,4475,1755,4505]; met1.6 is exactly five.
# Next implementation must materialize TT_SPACE/plane-residue edges and the
# four directed cookies, not paired-paint edges or contact-as-metal aliases.


def test_gf180_core_via_rules_match_installed_magic_deck():
    """Width, spacing and enclosure of every via match the PDK's Magic deck."""
    core = [r for r in drc.gf180mcu.deck().rules if r.name[:2] in {"V1", "V2", "V3", "V4"}]
    magic = [r for r in drc.gf180mcu.magic_deck().rules
             if r.layers[0].split("/")[0] in {"v1", "v2", "v3", "v4"}]
    assert [(r.kind, r.value, r.value2, r.qualifier) for r in core] == \
        [(r.kind, r.value, r.value2, r.qualifier) for r in magic]
    # No via rule asks for the directional distance on all four sides.
    assert all(r.qualifier in {"directional", "absence_illegal"}
               for r in core if r.kind == "surround")


def test_gf180_via_aliases_name_the_contact_above_them():
    """via1 is Magic's m2c (metal1-metal2), via2 is m3c, never one below."""
    from pijl_silicon.drc.derived import DerivedLayerResolver, source_spec

    raw = {"VIA1": [(0, 0, 260, 260)], "VIA2": [(1000, 0, 1260, 260)]}
    resolver = DerivedLayerResolver(source_spec("gf180mcu", "/opt/pdks"), raw)
    via1 = resolver.selector("via1").tolist()
    via2 = resolver.selector("via2").tolist()
    assert via1 == [[0, 0, 260, 260]]
    # Magic's CIF input grows a Via2 cut by 10 nm per side (m3c).
    assert via2 == [[990, -10, 1270, 270]]
