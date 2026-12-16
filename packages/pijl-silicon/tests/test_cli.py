import json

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

    assert root_main(["silicon", "score", "inverter.json", "--pdk", "gf180mcu"]) == 0
    assert json.loads(capsys.readouterr().out)["pdk"] == "gf180mcu"


def test_score_grid_covers_every_manifest_design_and_pdk(capsys):
    from pijl_silicon.pdk import available
    from pijl_silicon.score import load_manifest

    assert main(["score-grid"]) == 0
    value = json.loads(capsys.readouterr().out)
    designs = [entry for entry in load_manifest()["designs"] if entry["status"] == "active"]
    assert len(value["scores"]) == len(designs) * len(available())
    assert {(row["design"], row["pdk"]) for row in value["scores"]} == {
        (entry["name"], pdk) for entry in designs for pdk in available()
    }
    assert all(row["drc"]["ours"] is None for row in value["scores"])


def test_score_grid_can_write_deterministic_json(tmp_path, capsys):
    output = tmp_path / "grid.json"
    assert main(["score-grid", "--output", str(output)]) == 0
    assert not capsys.readouterr().out
    assert output.read_bytes().endswith(b"\n")
    first = output.read_bytes()
    assert main(["score-grid", "--output", str(output)]) == 0
    assert output.read_bytes() == first


def test_render_cli_writes_real_gds_svg(tmp_path, capsys):
    from pijl_silicon.pdk import load
    output = tmp_path / "cell.svg"
    library = load("gf180mcu").cell_gds_path
    assert main(["render", str(library), "--pdk", "gf180mcu",
                 "--svg", str(output)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["ok"] is True
    assert output.read_text(encoding="utf-8").startswith("<?xml")
    assert "<polygon " in output.read_text(encoding="utf-8")


def test_render_cli_supports_def_macro_placements(tmp_path, capsys):
    source = tmp_path / "placed.def"
    source.write_text("VERSION 5.8 ;\nDESIGN demo ;\nUNITS DISTANCE MICRONS 1000 ;\n"
                      "COMPONENTS 1 ;\n- u0 gf180mcu_fd_sc_mcu7t5v0__inv_1 + PLACED ( 0 0 ) N ;\n"
                      "END COMPONENTS\nEND DESIGN\n", encoding="utf-8")
    output = tmp_path / "placed.svg"
    assert main(["render", str(source), "--pdk", "gf180mcu", "--svg", str(output)]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert '<polygon ' in output.read_text(encoding="utf-8")
