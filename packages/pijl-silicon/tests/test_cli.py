import json
from pathlib import Path
import subprocess
import sys

import pytest

from pijl_silicon.cli import main


def test_top_level_help_lists_real_subcommands(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "silicon_args ..." not in captured.out
    for command in ("drc", "place", "route", "extract", "sta", "sim", "score"):
        assert command in captured.out


def test_routed_oracle_long_workdir_uses_short_deterministic_cache(
        tmp_path, monkeypatch, capsys):
    requested = tmp_path.joinpath(*(("long-requested-path-" + "x" * 24,) * 12)) / "work"
    assert len(str(requested)) > 400
    design = Path(__file__).parents[1] / "designs/inverter/v2/ihp-sg13g2.json"
    report = tmp_path / "user-report.json"
    seen = {}

    def fake_run(command, **kwargs):
        seen["command"] = command
        seen["kwargs"] = kwargs
        actual = Path(command[command.index("--work-dir") + 1])
        assert len(str(actual)) <= 120
        assert actual != requested.resolve()
        actual.mkdir(parents=True)
        report.write_text('{"valid": true}\n', encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, '{"valid": true}\n', "")

    monkeypatch.setattr("pijl_silicon.cli.subprocess.run", fake_run)
    argv = ["oracle-routed-connectivity", "ihp-sg13g2", "--design", str(design),
            "--work-dir", str(requested), "--json", str(report)]
    assert main(argv) == 0
    assert capsys.readouterr().out == '{"valid": true}\n'
    command = seen["command"]
    assert command[1].endswith("oracle/routed_connectivity.py")
    assert Path(command[command.index("--json") + 1]) == report.resolve()
    assert seen["kwargs"]["check"] is False


def test_routed_oracle_refuses_existing_requested_and_cache_paths(tmp_path, monkeypatch):
    from pijl_silicon.cli import _oracle_workdir

    existing = tmp_path / "existing"
    existing.mkdir()
    with pytest.raises(FileExistsError, match="already exists"):
        _oracle_workdir(existing)

    requested = tmp_path.joinpath(*(("cache-key-" + "y" * 30,) * 12)) / "work"
    cache = Path("/tmp")
    monkeypatch.setattr("pijl_silicon.cli.tempfile.gettempdir", lambda: str(cache))
    _, first = _oracle_workdir(requested)
    _, second = _oracle_workdir(requested)
    assert first == second
    first.mkdir(parents=True)
    with pytest.raises(FileExistsError, match="cache workdir already exists"):
        _oracle_workdir(requested)


def test_routed_oracle_propagates_frozen_failure(tmp_path, monkeypatch, capsys):
    design = Path(__file__).parents[1] / "designs/inverter/v2/ihp-sg13g2.json"
    monkeypatch.setattr("pijl_silicon.cli.subprocess.run",
                        lambda command, **kwargs: subprocess.CompletedProcess(
                            command, 1, '{"valid": false}\n', "netgen failed\n"))
    assert main(["oracle-routed-connectivity", "ihp-sg13g2", "--design", str(design),
                 "--work-dir", str(tmp_path / "new-work")]) == 1
    captured = capsys.readouterr()
    assert captured.out == '{"valid": false}\n'
    assert captured.err == "netgen failed\n"


@pytest.mark.slow
def test_real_ihp_routed_oracle_long_requested_workdir(tmp_path):
    """The frozen positive and removed-device controls must both remain valid."""
    requested = tmp_path.joinpath(*(("ihp-long-workdir-" + "z" * 24,) * 12)) / "work"
    assert len(str(requested)) > 400
    package_root = Path(__file__).parents[1]
    design = package_root / "designs/inverter/v2/ihp-sg13g2.json"
    report = tmp_path / "ihp-long-workdir-report.json"
    command = [sys.executable, "-m", "pijl_silicon.cli",
               "oracle-routed-connectivity", "ihp-sg13g2",
               "--design", str(design), "--seed", "0",
               "--work-dir", str(requested), "--json", str(report),
               "--pdk-root", "/opt/pdks", "--netgen", "netgen-lvs"]
    completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, check=False, timeout=900)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    result = json.loads(report.read_text(encoding="utf-8"))
    assert result["valid"] is True
    assert result["connectivity_match"] is True
    assert result["negative_control_detected"] is True
    assert result["comparison"]["positive"]["valid"] is True
    assert result["comparison"]["removed_device"]["mismatch_valid"] is True
    actual = Path(result["artifacts"]["routed_gds"]["path"]).parent
    assert actual != requested.resolve()
    assert len(str(actual)) <= 120
    assert actual.is_dir()


def test_root_adapter_delegates_top_level_help(capsys):
    from pijl.cli import main as root_main

    assert root_main(["silicon", "--help"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "silicon_args ..." not in captured.out
    assert "score-grid" in captured.out


def test_score_resolves_identity_and_counts_but_keeps_stage_fields_null(capsys):
    design = Path(__file__).parents[1] / "designs/inverter/v2/gf180mcu.json"
    assert main(["score", str(design), "--pdk", "gf180mcu"]) == 0
    value = json.loads(capsys.readouterr().out)
    assert value["design"] == "inverter"
    assert value["pdk"] == "gf180mcu"
    assert value["seed"] == 0
    assert value["cells"] == 1
    assert value["cartoon_parts"] == 0
    assert value["drc"] == {"ours": None, "oracle": None, "agree": None}
    assert value["lvs"] == {"pass": None}
    assert value["wirelength_um"] is None
    assert value["vias"] is None
    assert value["max_track_util"] is None
    assert value["runtime_s"] == {"place": None, "route": None, "drc": None,
                                  "extract": None}
    assert set(value) == {"design", "pdk", "seed", "cells", "cartoon_parts", "drc",
                          "lvs", "wirelength_um", "vias", "max_track_util", "runtime_s"}


def test_score_generic_design_counts_only_cartoon_parts(capsys):
    design = Path(__file__).parents[1] / "designs/full_adder/v1/generic.json"
    assert main(["score", str(design), "--pdk", "sky130"]) == 0
    value = json.loads(capsys.readouterr().out)
    assert value["design"] == "full_adder"
    assert value["cells"] == 0
    assert value["cartoon_parts"] == 5


def test_score_missing_and_unresolved_inputs_fail_closed(tmp_path, capsys):
    missing = tmp_path / "missing.json"
    assert main(["score", str(missing), "--pdk", "gf180mcu"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("pijl silicon: score: ")

    unresolved = tmp_path / "unresolved.json"
    unresolved.write_text('{"format":"pijl-silicon-cell-netlist","version":1,'
                          '"name":"demo","pdk":"generic","cells":[{"kind":"UNKNOWN"}]}')
    assert main(["score", str(unresolved), "--pdk", "gf180mcu"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "cannot classify cell kind" in captured.err


def test_score_real_reviewed_rv32e_v3_keeps_all_unrun_stage_fields_null(capsys):
    design = Path(__file__).parents[1] / "designs/rv32e/v3/generic.json"
    assert main(["score", str(design), "--pdk", "gf180mcu", "--seed", "23"]) == 0
    value = json.loads(capsys.readouterr().out)
    assert (value["design"], value["pdk"], value["seed"]) == ("rv32e", "gf180mcu", 23)
    assert (value["cells"], value["cartoon_parts"]) == (0, 17934)
    assert value["drc"] == {"ours": None, "oracle": None, "agree": None}
    assert value["lvs"] == {"pass": None}
    assert value["wirelength_um"] is None
    assert value["vias"] is None
    assert value["max_track_util"] is None
    assert all(item is None for item in value["runtime_s"].values())


def test_score_rejects_design_pdk_mismatch(capsys):
    design = Path(__file__).parents[1] / "designs/inverter/v2/gf180mcu.json"
    assert main(["score", str(design), "--pdk", "sky130"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "does not match requested PDK" in captured.err


def test_score_output_is_deterministic(capsys):
    design = Path(__file__).parents[1] / "designs/ripple_adder_4/v2/gf180mcu.json"
    argv = ["score", str(design), "--pdk", "gf180mcu", "--seed", "17"]
    assert main(argv) == 0
    first = capsys.readouterr().out
    assert main(argv) == 0
    assert capsys.readouterr().out == first
    assert first.endswith("\n")
    value = json.loads(first)
    assert (value["design"], value["seed"], value["cells"], value["cartoon_parts"]) == (
        "ripple_adder_4", 17, 20, 0)


def test_score_admits_rv32e_v3_schema_without_inventing_stage_results(tmp_path, capsys):
    folder = tmp_path / "rv32e" / "v3"
    folder.mkdir(parents=True)
    design = folder / "generic.json"
    design.write_text(
        '{"format":"pijl-silicon-cell-netlist","version":1,"name":"rv32e",'
        '"pdk":"generic","cells":[{"id":"u0","kind":"AND"},'
        '{"id":"u1","kind":"CONST","value":0}]}',
        encoding="utf-8",
    )
    assert main(["score", str(design), "--pdk", "gf180mcu", "--seed", "23"]) == 0
    value = json.loads(capsys.readouterr().out)
    assert (value["design"], value["pdk"], value["seed"]) == ("rv32e", "gf180mcu", 23)
    assert (value["cells"], value["cartoon_parts"]) == (0, 2)
    assert value["drc"] == {"ours": None, "oracle": None, "agree": None}
    assert value["lvs"] == {"pass": None}
    assert value["wirelength_um"] is None
    assert value["vias"] is None
    assert value["max_track_util"] is None
    assert all(item is None for item in value["runtime_s"].values())


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_score_still_excludes_historical_rv32e_versions(tmp_path, version, capsys):
    folder = tmp_path / "rv32e" / version
    folder.mkdir(parents=True)
    design = folder / "generic.json"
    design.write_text(
        '{"format":"pijl-silicon-cell-netlist","version":1,"name":"rv32e",'
        '"pdk":"generic","cells":[{"id":"u0","kind":"AND"}]}', encoding="utf-8")
    assert main(["score", str(design), "--pdk", "gf180mcu"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "only reviewed RV32E v3 may be scored" in captured.err


@pytest.mark.parametrize("entry_version", [None, 1, 2])
def test_score_grid_rejects_rv32e_other_than_explicit_v3(tmp_path, entry_version):
    from pijl_silicon.score import score_grid

    artifact = tmp_path / "generic.json"
    artifact.write_text("{}", encoding="utf-8")
    entry = {"name": "rv32e", "status": "active",
             "artifacts": {"generic_netlist": "generic.json"}}
    if entry_version is not None:
        entry["version"] = entry_version
    manifest = {"format": "pijl-silicon-design-manifest", "version": 1,
                "designs": [entry]}
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="only explicitly versioned RV32E v3"):
        score_grid(manifest_path)


def test_score_grid_admits_only_explicit_rv32e_v3_with_null_stages(tmp_path):
    from pijl_silicon.score import score_grid

    (tmp_path / "generic.json").write_text("{}", encoding="utf-8")
    manifest = {"format": "pijl-silicon-design-manifest", "version": 1,
                "designs": [{"name": "rv32e", "status": "active", "version": 3,
                             "artifacts": {"generic_netlist": "generic.json"}}]}
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    grid = score_grid(manifest_path, ("gf180mcu", "sky130", "ihp-sg13g2"), seed=23)
    assert [(row["design"], row["pdk"]) for row in grid["scores"]] == [
        ("rv32e", pdk) for pdk in ("gf180mcu", "sky130", "ihp-sg13g2")]
    assert all(row["seed"] == 23 for row in grid["scores"])
    assert all(row["cells"] is None and row["cartoon_parts"] is None
               for row in grid["scores"])
    assert all(row["drc"] == {"ours": None, "oracle": None, "agree": None}
               and row["lvs"] == {"pass": None} for row in grid["scores"])
    assert all(row["wirelength_um"] is None and row["vias"] is None
               and row["max_track_util"] is None for row in grid["scores"])
    assert all(all(item is None for item in row["runtime_s"].values())
               for row in grid["scores"])


def test_unknown_pdk_is_rejected(capsys):
    try:
        main(["score", "x", "--pdk", "pijlium"])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("unknown PDK accepted")


def test_place_missing_input_is_honest(capsys):
    assert main(["place", "x.json", "--pdk", "sky130"]) == 1
    assert "pijl silicon: place:" in capsys.readouterr().err


def test_route_missing_input_is_honest(capsys):
    assert main(["route", "missing.def", "--pdk", "gf180mcu"]) == 1
    assert "pijl silicon: route:" in capsys.readouterr().err


def test_sim_missing_input_is_honest(capsys):
    assert main(["sim", "missing.spice", "--pdk", "gf180mcu"]) == 1
    assert "pijl silicon: sim:" in capsys.readouterr().err


def test_extract_missing_input_is_honest(capsys):
    assert main(["extract", "missing.gds", "--pdk", "gf180mcu"]) == 1
    assert "pijl silicon: extract:" in capsys.readouterr().err


def test_place_cli_writes_def_and_json(tmp_path, capsys):
    design = Path(__file__).parents[1] / "designs/inverter/v1/generic.json"
    output = tmp_path / "placed.def"
    report = tmp_path / "place.json"
    argv = ["place", str(design), "--pdk", "gf180mcu", "--def", str(output),
            "--json", str(report)]
    assert main(argv) == 0
    assert capsys.readouterr().out == ""
    assert output.read_text().startswith("VERSION 5.8 ;\n")
    assert json.loads(report.read_text())["pdk"] == "gf180mcu"
    assert main(argv) == 0
    assert output.read_bytes() and report.read_bytes().endswith(b"\n")


def test_sim_cli_runs_inline_spice_and_events(tmp_path, capsys):
    source = tmp_path / "inv.spice"
    source.write_text(""".subckt inv a y vdd vss
xn y a vss vss nfet_05v0 w=1u l=0.5u
xp y a vdd vdd pfet_05v0 w=1u l=0.5u
.ends
""")
    events = tmp_path / "events.json"
    events.write_text('[{"a": 0}, {"a": 1}]')
    report = tmp_path / "sim.json"
    argv = ["sim", str(source), "--pdk", "gf180mcu", "--cell", "inv",
            "--inputs", str(tmp_path / "inputs.json"), "--events", str(events),
            "--json", str(report)]
    (tmp_path / "inputs.json").write_text('{"supplies": {"vdd": 1, "vss": 0}}')
    assert main(argv) == 0
    value = json.loads(report.read_text())
    assert value["ok"] is True
    assert [s["y"] for s in value["samples"]] == ["1", "0"]
    assert capsys.readouterr().out == ""


@pytest.mark.slow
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

    design = Path(__file__).parents[1] / "designs/inverter/v2/gf180mcu.json"
    assert root_main(["silicon", "score", str(design), "--pdk", "gf180mcu"]) == 0
    value = json.loads(capsys.readouterr().out)
    assert (value["design"], value["pdk"], value["cells"]) == ("inverter", "gf180mcu", 1)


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


@pytest.mark.slow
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


def test_drc_cli_emits_engine_json_and_honours_top(tmp_path, capsys, monkeypatch):
    from pijl_silicon.pdk.gds_adapter import GDSGeometry

    seen = {}
    geometry = GDSGeometry("chosen", 1000, {"m1": ((0, 0, 100, 200),)},
                           {"m1": 1}, (), 0)

    def fake_polygons(pdk, source, deck, *, top=None):
        seen.update(pdk=pdk.name, source=source, top=top, deck=deck)
        return geometry

    def fake_check(deck, polygons, *, contact_images):
        assert contact_images is geometry.contact_images
        assert deck is seen["deck"]
        assert polygons == geometry.polygons
        return {"format": "pijl-silicon-drc", "version": 1, "deck": deck.name,
                "ok": False, "violation_count": 1,
                "violations": [{"rule": "M1.1", "layers": ["m1"],
                                "box": [0, 0, 100, 200], "value": 100,
                                "message": "width"}], "metrics": []}

    monkeypatch.setattr("pijl_silicon.pdk.gds_adapter.gds_polygons", fake_polygons)
    monkeypatch.setattr("pijl_silicon.drc.engine.check", fake_check)
    source = tmp_path / "layout.gds"
    assert main(["drc", str(source), "--pdk", "gf180mcu", "--top", "chosen", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert {key: value for key, value in seen.items() if key != "deck"} == {
        "pdk": "gf180mcu", "source": str(source), "top": "chosen"}
    assert seen["deck"].name == "gf180mcuD.magic.core"
    assert result["top"] == "chosen"
    assert result["pdk"] == "gf180mcu"
    assert result["violation_count"] == 1
    assert result["violations"][0]["box"] == [0, 0, 100, 200]
    assert result["geometry"]["grid"] == "integer nanometres"
    assert "agree" not in result


def test_drc_cli_forwards_contact_images_and_preserves_raw_polygons(tmp_path, capsys, monkeypatch):
    from pijl_silicon.pdk.gds_adapter import GDSGeometry

    raw_polygons = {"locali": ((0, 0, 100, 200),)}
    contact_images = {"ndc/li": ((635, 335, 805, 665),)}
    geometry = GDSGeometry("chosen", 1000, raw_polygons, {"locali": 1}, (), 0,
                           contact_images=contact_images)
    monkeypatch.setattr("pijl_silicon.pdk.gds_adapter.gds_polygons",
                        lambda *args, **kwargs: geometry)
    seen = {}

    def fake_check(deck, polygons, *, contact_images):
        from pijl_silicon.drc.engine import DrcLayerMapping

        seen.update(polygons=polygons, contact_images=contact_images)
        assert isinstance(polygons, DrcLayerMapping)
        assert polygons.data == raw_polygons
        assert polygons.area_tiles == {}
        assert contact_images is geometry.contact_images
        return {"ok": True, "violations": []}

    monkeypatch.setattr("pijl_silicon.drc.engine.check", fake_check)
    assert main(["drc", str(tmp_path / "cell.gds"), "--pdk", "sky130"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert seen == {"polygons": raw_polygons, "contact_images": contact_images}
    assert geometry.polygons is raw_polygons
    assert geometry.polygons == raw_polygons
    assert result["geometry"]["contact_image_counts"] == {"ndc/li": 1}


def test_drc_cli_preserves_source_area_tiles_without_merging_unrelated_metal(
        tmp_path, capsys, monkeypatch):
    from pijl_silicon.drc.engine import DrcLayerMapping, check as real_engine_check
    from pijl_silicon.pdk.gds_adapter import GDSGeometry

    selector = "allm1,*obsm1"
    # The U is canonically connected but deficient.  Contact creation leaves
    # three source residue tiles; unrelated sufficient metal must not alter it.
    canonical_u = (85, 2095, 375, 2325)
    unrelated_metal = (500, 2095, 840, 2325)
    raw_polygons = {selector: (canonical_u, unrelated_metal)}
    area_tiles = {
        selector: (
            (85, 2095, 375, 2125),
            (85, 2125, 145, 2295),
            (85, 2295, 375, 2325),
        )
    }
    geometry = GDSGeometry(
        "chosen", 1000, raw_polygons, {selector: 2}, (), 0,
        contact_images={"m1/mcon": ((145, 2125, 315, 2295),)},
        area_tiles=area_tiles,
    )
    seen = {}

    def real_check(deck, layers, *, contact_images):
        seen["layers"] = layers
        seen["contact_images"] = contact_images
        area_only = type(deck)(deck.name, tuple(
            rule for rule in deck.rules if rule.name == "met1.6"))
        return real_engine_check(area_only, layers, contact_images=contact_images)

    monkeypatch.setattr("pijl_silicon.pdk.gds_adapter.gds_polygons",
                        lambda *args, **kwargs: geometry)
    monkeypatch.setattr("pijl_silicon.drc.engine.check", real_check)
    assert main(["drc", str(tmp_path / "cell.gds"), "--pdk", "sky130"]) == 0
    result = json.loads(capsys.readouterr().out)

    assert isinstance(seen["layers"], DrcLayerMapping)
    assert seen["layers"] == raw_polygons
    assert seen["layers"].area_tiles == area_tiles
    assert seen["contact_images"] is geometry.contact_images
    assert raw_polygons == {selector: (canonical_u, unrelated_metal)}
    assert result["violation_count"] == 3
    assert [violation["rule"] for violation in result["violations"]] == ["met1.6"] * 3
    assert [violation["box"] for violation in result["violations"]] == [
        [85, 2095, 375, 2125],
        [85, 2125, 145, 2295],
        [85, 2295, 375, 2325],
    ]
    assert [violation["value"] for violation in result["violations"]] == [66700] * 3


def test_drc_output_is_deterministic_and_suppresses_stdout(tmp_path, capsys, monkeypatch):
    from pijl_silicon.pdk.gds_adapter import GDSGeometry

    geometry = GDSGeometry("top", 1000, {}, {}, (), 0)
    monkeypatch.setattr("pijl_silicon.pdk.gds_adapter.gds_polygons",
                        lambda *args, **kwargs: geometry)
    monkeypatch.setattr("pijl_silicon.drc.engine.check",
                        lambda deck, polygons, *, contact_images: {"format": "pijl-silicon-drc", "version": 1,
                                                "deck": deck.name, "ok": True,
                                                "violation_count": 0, "violations": [],
                                                "metrics": []})
    output = tmp_path / "drc.json"
    argv = ["drc", "layout.gds", "--pdk", "sky130", "--output", str(output)]
    assert main(argv) == 0
    assert capsys.readouterr().out == ""
    first = output.read_bytes()
    assert first.endswith(b"\n") and b"\r" not in first
    assert main(argv) == 0
    assert output.read_bytes() == first


def test_drc_unresolved_selectors_are_errors_not_clean_results(capsys, monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("deck layers lack source-backed GDS mappings: derived")

    monkeypatch.setattr("pijl_silicon.pdk.gds_adapter.gds_polygons", fail)
    assert main(["drc", "cell.gds", "--pdk", "ihp-sg13g2"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ("pijl silicon: drc: deck layers lack source-backed "
                            "GDS mappings: derived\n")


def test_drc_input_and_output_failures_have_stable_nonzero_status(tmp_path, capsys, monkeypatch):
    assert main(["drc", "missing.gds", "--pdk", "gf180mcu"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "pijl silicon: drc:" in captured.err
    assert "Traceback" not in captured.err

    geometry = __import__("pijl_silicon.pdk.gds_adapter", fromlist=["GDSGeometry"]).GDSGeometry(
        "top", 1000, {}, {}, (), 0)
    monkeypatch.setattr("pijl_silicon.pdk.gds_adapter.gds_polygons",
                        lambda *args, **kwargs: geometry)
    monkeypatch.setattr("pijl_silicon.drc.engine.check",
                        lambda deck, polygons, *, contact_images: {"ok": True, "violations": []})
    assert main(["drc", "cell.gds", "--pdk", "gf180mcu",
                 "--output", str(tmp_path)]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and "pijl silicon: drc:" in captured.err


def test_sta_missing_input_is_honest(capsys):
    assert main(["sta", "missing.json", "--pdk", "gf180mcu"]) == 1
    assert "pijl silicon: sta:" in capsys.readouterr().err


def test_sta_output_creates_missing_parent(tmp_path, monkeypatch, capsys):
    design = tmp_path / "design.json"
    design.write_text('{"cells":[],"nets":[]}', encoding="utf-8")
    output = tmp_path / "new" / "nested" / "sta.json"
    assert main(["sta", str(design), "--pdk", "gf180mcu", "--output", str(output)]) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["format"] == "pijl-silicon-sta"
    assert capsys.readouterr().out == ""


def test_route_cli_forwards_every_output_to_the_backend(tmp_path, capsys, monkeypatch):
    """The CLI is a thin adapter; route owns DEF/GDS/JSON serialization."""
    seen = {}

    class Result:
        def json(self):
            raise AssertionError("stdout serialization must not duplicate --json output")

    def fake_route_file(source, silicon_pdk, *, seed, def_output, json_output, gds_output):
        seen.update(source=source, pdk=silicon_pdk.name, seed=seed,
                    def_output=def_output, json_output=json_output, gds_output=gds_output)
        for output in (def_output, json_output, gds_output):
            Path(output).write_bytes(b"backend output\n")
        return Result()

    monkeypatch.setattr("pijl_silicon.route.route_file", fake_route_file)
    outputs = {kind: tmp_path / f"routed.{kind}" for kind in ("def", "json", "gds")}
    assert main(["route", "placed.def", "--pdk", "gf180mcu", "--seed", "17",
                 "--def", str(outputs["def"]), "--json", str(outputs["json"]),
                 "--gds", str(outputs["gds"])]) == 0
    assert capsys.readouterr().out == ""
    assert seen == {"source": "placed.def", "pdk": "gf180mcu", "seed": 17,
                    "def_output": outputs["def"], "json_output": outputs["json"],
                    "gds_output": outputs["gds"]}
    assert all(path.read_bytes() == b"backend output\n" for path in outputs.values())


def test_extract_cli_forwards_top_and_both_outputs(tmp_path, capsys, monkeypatch):
    seen = {}

    class Result:
        def json(self):
            raise AssertionError("stdout serialization must not duplicate --json output")

    def fake_extract_file(source, silicon_pdk, top=None, *, spice_output, json_output):
        seen.update(source=source, pdk=silicon_pdk.name, top=top,
                    spice_output=spice_output, json_output=json_output)
        Path(spice_output).write_text("* backend SPICE\n", encoding="utf-8")
        Path(json_output).write_text('{"oracle":{"magic":null,"lvs":null}}\n', encoding="utf-8")
        return Result()

    monkeypatch.setattr("pijl_silicon.extract.extract_file", fake_extract_file)
    spice = tmp_path / "extracted.spice"
    report = tmp_path / "extract.json"
    assert main(["extract", "routed.gds", "--pdk", "sky130", "--top", "inverter",
                 "--spice", str(spice), "--json", str(report)]) == 0
    assert capsys.readouterr().out == ""
    assert seen == {"source": "routed.gds", "pdk": "sky130", "top": "inverter",
                    "spice_output": spice, "json_output": report}
    assert spice.read_text(encoding="utf-8") == "* backend SPICE\n"
    assert json.loads(report.read_text(encoding="utf-8"))["oracle"] == {
        "magic": None, "lvs": None}


def test_route_cli_composes_cell_netlist_json_without_def_parser(tmp_path, capsys):
    """A mapped design reaches route as DEFDocument, not raw JSON bytes."""
    seen = {}

    class Result:
        def json(self):
            return '{"ok":true}\n'

    def fake_route_file(source, silicon_pdk, *, seed, def_output, json_output, gds_output):
        seen.update(source=source, pdk=silicon_pdk.name, seed=seed)
        return Result()

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr("pijl_silicon.route.route_file", fake_route_file)
    try:
        design = Path(__file__).parents[1] / "designs/inverter/v2/gf180mcu.json"
        assert main(["route", str(design), "--pdk", "gf180mcu", "--seed", "7"]) == 0
        assert capsys.readouterr().out == '{"ok":true}\n'
        assert seen["pdk"] == "gf180mcu" and seen["seed"] == 7
        assert seen["source"].design == "inverter"
        assert len(seen["source"].components) == 1
        assert len(seen["source"].nets) == 2

        malformed = tmp_path / "malformed.json"
        malformed.write_text('{"format":"pijl-silicon-cell-netlist"', encoding="utf-8")
        assert main(["route", str(malformed), "--pdk", "gf180mcu"]) == 1
        captured = capsys.readouterr()
        assert captured.out == "" and captured.err.startswith("pijl silicon: route: ")
        assert "unterminated statement starting '{'" not in captured.err

        wrong_format = tmp_path / "wrong-format.json"
        wrong_format.write_text('{"format":"pijl-silicon-placement"}', encoding="utf-8")
        assert main(["route", str(wrong_format), "--pdk", "gf180mcu"]) == 1
        captured = capsys.readouterr()
        assert captured.out == "" and "must have format" in captured.err

        mismatch = tmp_path / "mismatch.json"
        mismatch.write_text(json.dumps({"format": "pijl-silicon-cell-netlist",
                                        "pdk": "sky130", "cells": [], "nets": []}),
                            encoding="utf-8")
        assert main(["route", str(mismatch), "--pdk", "gf180mcu"]) == 1
        captured = capsys.readouterr()
        assert captured.out == "" and "does not match requested PDK" in captured.err
    finally:
        monkeypatch.undo()


@pytest.mark.slow
@pytest.mark.parametrize("family", ["gf180mcu", "sky130"])
def test_route_cli_real_inverter_json_and_placed_def_agree(tmp_path, capsys, family):
    """Public JSON composition is source-faithful to explicit place -> DEF -> route."""
    design = Path(__file__).parents[1] / f"designs/inverter/v2/{family}.json"
    json_def = tmp_path / f"{family}-json.def"
    json_report = tmp_path / f"{family}-json.json"
    argv = ["route", str(design), "--pdk", family, "--seed", "0",
            "--def", str(json_def), "--json", str(json_report)]
    assert main(argv) == 0
    assert capsys.readouterr().out == ""
    report = json.loads(json_report.read_text(encoding="utf-8"))
    assert report["metrics"]["unrouted_nets"] == 0
    assert report["metrics"]["routed_nets"] == 2

    placed = tmp_path / f"{family}-placed.def"
    assert main(["place", str(design), "--pdk", family, "--seed", "0",
                 "--def", str(placed), "--json", str(tmp_path / "place.json")]) == 0
    capsys.readouterr()
    def_report = tmp_path / f"{family}-def.json"
    assert main(["route", str(placed), "--pdk", family, "--seed", "0",
                 "--def", str(tmp_path / f"{family}-def-routed.def"),
                 "--json", str(def_report)]) == 0
    assert capsys.readouterr().out == ""
    assert def_report.read_bytes() == json_report.read_bytes()
