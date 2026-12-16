import os
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pijl_silicon import drc  # noqa: E402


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
            [0, 0, 200, 1000],          # width 200 violation
            [1000, 0, 1400, 400],       # width 400, area 160000 clean
            [1500, 0, 1800, 400],       # 100 nm spacing violation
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
    layers_overlap = {"a": np.array([[0, 0, 150, 100]]),
                      "b": np.array([[100, 0, 200, 100]])}
    assert drc.check(touching_ok, layers_overlap)["ok"] is True


def test_merge_layer_disjoint_and_surround_directional():
    # Two abutting rectangles become one 400x400 shape, satisfying width.
    layers = {"m1": np.array([[0, 0, 200, 400], [200, 0, 400, 400]]),
              "v1": np.array([[100, 100, 200, 200]])}
    deck = drc.parse_deck("rule W width m1 300\n")
    assert drc.check(deck, layers)["ok"] is True
    enc = drc.parse_deck("rule V surround v1 m1 60 40 directional\n")
    assert drc.check(enc, layers)["ok"] is True
    bad = {"m1": np.array([[95, 100, 205, 220]]), "v1": np.array([[100, 100, 200, 200]])}
    assert drc.check(enc, bad)["ok"] is False


def test_polygon_decomposition_and_alias():
    # L shape: vertical 100x300 + horizontal 300x100, merged/exact strips.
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
    # GDS numbers need a deck using those names; check adapter shape handling.
    r2 = drc.check_layers("rule W width 34 230\n", recs)
    assert [v["rule"] for v in r2["violations"]] == ["W"]
    r3 = drc.check_layers(deck, {"metal1": np.array([[0, 0, 400, 500]])})
    assert r3["ok"] is True


def test_geometry_l_shape_and_corner_euclidean():
    # L: 200 nm vertical stem with 500 nm foot. The stem is a real narrow
    # run, but the wide horizontal foot is not split into false violations.
    poly = [[0, 0], [500, 0], [500, 400], [200, 400], [200, 1000], [0, 1000]]
    rects = drc.rectangles_from_polygons({"m": [poly]})
    r = drc.check("rule W width m 230\n", {"m": rects})
    assert r["violations"]
    assert all(v["value"] == 200 for v in r["violations"])
    # Two rectangles separated by 100 in x and 200 in y are 223.607 apart.
    layers = {"m": np.array([[0, 0, 100, 100], [200, 300, 300, 400]])}
    d = drc.check("rule S spacing m m 230 touching_ok\n", layers)
    assert d["violations"][0]["value"] == 224
    d2 = drc.check("rule S spacing m m 220 touching_ok\n", layers)
    assert d2["ok"] is True


def test_area_connected_union_not_rectangle_sum():
    # Two touching 300x400 rectangles are one legal 240000 area shape,
    # despite each individually being below a 200000 limit.
    d = drc.check("rule A area m 200000\n", {"m": [[0, 0, 300, 400], [300, 0, 600, 400]]})
    assert d["ok"] is True


def test_gf180mcu_source_deck_has_core_rules():
    from pijl_silicon.drc import GF180MCU_DECK, gf180mcu_deck
    assert len(GF180MCU_DECK.rules) == 53
    assert GF180MCU_DECK.rules[0].name == "NW.1a"
    assert gf180mcu_deck().as_dict() == GF180MCU_DECK.as_dict()
    r = drc.check(GF180MCU_DECK, {"m1": [[0, 0, 200, 500]]})
    assert r["violations"][0]["rule"] == "M1.1"
