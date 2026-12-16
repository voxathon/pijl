import importlib
import json
from pathlib import Path

import pytest

from pijl_silicon.pdk import load
from pijl_silicon.place import place, validity
from pijl_silicon.place.defout import text


ROOT = Path(__file__).parents[1]
defio = importlib.import_module("pijl_silicon.io.def")


def ladder(name="inverter"):
    return json.loads((ROOT / "designs" / name / "v1/generic.json").read_text())


def test_gf180mcu_inverter_is_legal_and_seeded():
    pdk = load("gf180mcu")
    first = place(pdk, ladder(), seed=17, iterations=100)
    again = place(pdk, ladder(), seed=17, iterations=100)
    assert first.dumps_def() == again.dumps_def()
    assert first.dumps_json() == again.dumps_json()
    assert first.cells[0].macro == "gf180mcu_fd_sc_mcu7t5v0__inv_1"
    assert first.cells[0].width == 1120 * 6
    assert first.cells[0].height == 7840
    assert validity(first) == {"valid": True, "errors": [], "overlaps": 0,
        "off_site": 0, "outside_die": 0, "utilization": 70/121}
    assert "gf180mcu_fd_sc_mcu7t5v0__inv_1 + PLACED ( 0 0 ) N ;" in first.dumps_def()
    assert first.metrics["hpwl_2x_dbu"] > 0


def test_real_gf180mcu_def_round_trip_and_views():
    result = place(load("gf180mcu"), ladder("ripple_adder_4"), seed=3, iterations=10)
    document = defio.parse(result.dumps_def())
    assert len(document.components) == 20
    assert len(document.pins) == 14
    assert len(document.nets) == 29
    assert defio.dumps(document) == result.dumps_def()
    assert defio.parse(text(result)).statements


def test_all_three_real_pdks_have_real_rows_and_macros():
    for name in ("gf180mcu", "sky130", "ihp-sg13g2"):
        result = place(load(name), ladder("full_adder"), seed=9, iterations=10)
        assert validity(result)["valid"], name
        assert all(c.x % result.site_width == 0 and c.y % result.site_height == 0
                   for c in result.cells)
        assert all(c.macro.startswith({"gf180mcu": "gf180mcu_", "sky130": "sky130_",
                                       "ihp-sg13g2": "sg13g2_"}[name]) for c in result.cells)
        assert result.dumps_def().startswith("VERSION 5.8 ;\n")
        assert result.dumps_json().endswith("\n")


def test_different_seed_is_deterministic_not_hardcoded():
    pdk = load("gf180mcu")
    a = place(pdk, ladder("full_adder"), seed=1, iterations=0)
    b = place(pdk, ladder("full_adder"), seed=2, iterations=0)
    assert a.dumps_def() != b.dumps_def()
    assert a.dumps_def() == place(pdk, ladder("full_adder"), seed=1, iterations=0).dumps_def()


def test_overlap_and_offsite_checks():
    result = place(load("gf180mcu"), ladder("full_adder"), iterations=0)
    mutable = list(result.cells)
    mutable[1].x = mutable[0].x
    mutable[1].y = mutable[0].y
    result.cells = tuple(mutable)
    assert not validity(result)["valid"]
    assert any(e["code"] == "overlap" for e in validity(result)["errors"])
    result.cells[0].x = 1
    assert any(e["code"] == "off_site" for e in validity(result)["errors"])


def test_unknown_kind_is_an_error_not_a_placeholder():
    design = ladder()
    design["cells"][0]["kind"] = "NOT_A_REAL_CELL"
    with pytest.raises(ValueError, match="no physical mapping"):
        place(load("gf180mcu"), design)


def test_no_fake_ihp_dff_mapping():
    with pytest.raises(ValueError, match="REG"):
        place(load("ihp-sg13g2"), ladder("register_file"))
