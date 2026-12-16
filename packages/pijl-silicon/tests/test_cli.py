import json
import sys
from unittest.mock import patch

from pijl_silicon.cli import main


def test_score_has_all_null_stage_fields(capsys):
    assert main(["score", "inverter.json", "--pdk", "gf180mcu"]) == 0
    value = json.loads(capsys.readouterr().out)
    assert value["design"] == "inverter"
    assert value["pdk"] == "gf180mcu"
    assert value["seed"] == 0
    assert value["cells"] is None
    assert value["drc"] == {"ours": None, "oracle": None, "agree": None}
    assert value["lvs"] == {"pass": None}
    assert set(value["runtime_s"]) == {"place", "route", "drc", "extract"}
    assert all(item is None for item in value["runtime_s"].values())


def test_unknown_pdk_is_rejected(capsys):
    try:
        main(["score", "x", "--pdk", "pijlium"])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("unknown PDK accepted")


def test_unimplemented_command_is_honest(capsys):
    assert main(["drc", "x.gds", "--pdk", "sky130"]) == 1
    assert "not implemented" in capsys.readouterr().err


def test_cells_emits_stable_json(capsys):
    assert main(["cells", "--pdk", "gf180mcu"]) == 0
    value = json.loads(capsys.readouterr().out)
    assert isinstance(value, list) and value
    assert len({part["family"] for part in value}) == len(value)
    nand = next(part for part in value if part["family"] == "nand2")
    assert nand["kind"] == "comb:nand2"


def test_cells_rejects_an_unrelated_design_argument(capsys):
    try:
        main(["cells", "inverter.json", "--pdk", "gf180mcu"])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("cells accepted an unrelated design argument")
    assert "unrecognized arguments" in capsys.readouterr().err
def test_root_command_delegates_without_opening_a_project(capsys):
    from pijl.cli import main as root_main

    with patch.dict(sys.modules):
        assert root_main(["silicon", "score", "inverter.json", "--pdk", "gf180mcu"]) == 0
    assert json.loads(capsys.readouterr().out)["pdk"] == "gf180mcu"
