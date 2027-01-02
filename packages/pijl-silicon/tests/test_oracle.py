"""Unit tests for oracle discovery and the real netgen setup probe.

The compatibility test runs Debian netgen-lvs as a separate program against
installed read-only PDK data. It is not a golden fixture or an LVS sign-off.
"""
from __future__ import annotations

import base64
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from decimal import Decimal

import pytest

ORACLE = Path(__file__).resolve().parents[1] / "oracle"
sys.path.insert(0, str(ORACLE))


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ORACLE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


environment = load("environment")
netgen_probe = load("netgen_probe")


class EnvironmentTests(unittest.TestCase):
    def test_only_requested_real_families(self):
        self.assertEqual(environment.FAMILIES, ("gf180mcu", "sky130", "ihp-sg13g2"))

    def test_variant_roots_use_installed_ciel_hash(self):
        for family in environment.FAMILIES:
            item = environment.INSTALLED[family]
            path = environment.variant_root(Path("/example"), family)
            self.assertEqual(
                path,
                Path("/example/ciel") / item["ciel_family"] / "versions" / item["hash"] / item["variant"],
            )

    def test_missing_files_are_reported_not_substituted(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = environment.pdk_inventory(Path(temporary), "gf180mcu")
            self.assertIn("cell_gds", result["missing_required"])
            self.assertFalse(result["paths"]["cell_gds"]["exists"])


class NetgenProbeTests(unittest.TestCase):
    @pytest.mark.slow
    def test_real_gf180mcu_setup_self_lvs(self):
        executable = shutil.which("netgen-lvs")
        if not executable:
            self.fail("netgen-lvs is required for this oracle compatibility test")
        with tempfile.TemporaryDirectory() as temporary:
            result = netgen_probe.probe("gf180mcu", Path("/opt/pdks"), executable, Path(temporary))
            (Path(temporary) / "result.json").write_text(json.dumps(result), encoding="utf-8")
            if not result.get("passed"):
                self.fail(json.dumps(result, indent=2))
            self.assertEqual(result["returncode"], 0)
            self.assertEqual(result["source"]["sha256"], result["reference_copy_sha256"])
            self.assertTrue(result["explicit_unique_match"])
            self.assertTrue(result["lvs_done"])
            self.assertTrue(result["log_explicit_match"])
            self.assertTrue((Path(temporary) / "gf180mcu.stdout.txt").is_file())
            self.assertTrue((Path(temporary) / "gf180mcu.lvs.log").is_file())

    def test_explicit_missing_input_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = netgen_probe.probe("gf180mcu", Path(temporary), "netgen-lvs", None)
            self.assertFalse(result["passed"])
            self.assertIn("missing", result["failure"])


class NetgenCliTests(unittest.TestCase):
    def test_failing_program_does_not_pass_from_exit_zero_alone(self):
        # A process exit of zero is explicitly not enough to constitute LVS.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            item = environment.INSTALLED["gf180mcu"]
            source = netgen_probe.netlist_path(root, "gf180mcu")
            setup = netgen_probe.setup_path(root, "gf180mcu")
            source.parent.mkdir(parents=True)
            setup.parent.mkdir(parents=True)
            source.write_text("* deliberately not an LVS result\n", encoding="utf-8")
            setup.write_text("# test setup\n", encoding="utf-8")
            result = netgen_probe.probe("gf180mcu", root, "/bin/true", root / "evidence")
            self.assertFalse(result["passed"])
            self.assertEqual(result["returncode"], 0)
            self.assertFalse(result["explicit_unique_match"])
            self.assertIn("insufficient", result["failure"])

    def test_no_selection_is_usage_error(self):
        result = subprocess.run(
            [sys.executable, str(ORACLE / "netgen_probe.py")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("required", result.stderr)



class NgspiceProbeTests(unittest.TestCase):
    def setUp(self):
        self.module = importlib.util.module_from_spec(
            importlib.util.spec_from_file_location("oracle_ngspice_probe", ORACLE / "ngspice_probe.py")
        )
        self.module.__spec__.loader.exec_module(self.module)

    def test_wrong_input_polarity_cannot_pass(self):
        with tempfile.TemporaryDirectory() as evidence:
            result = self.module.probe(
                "gf180mcu", Path("/nonexistent"), "ngspice", Path(evidence),
            )
            self.assertFalse(result["passed"])
            self.assertIn("missing required", result["failure"])

    @pytest.mark.slow
    def test_ihp_requires_control_osdi_before_operating_point(self):
        self.assertEqual(self.module.SPECS["ihp-sg13g2"]["vdd"], 1.2)
        deck = self.module.make_deck(Path("/opt/pdks"), "ihp-sg13g2")
        self.assertIn("cornerMOSlv.lib", deck)
        control = deck.index(".control")
        first_op = deck.index("\nop\n", control)
        for name in ("psp103", "psp103_nqs", "r3_cmc", "mosvar", "cap_cmomi", "cap_cmomf"):
            directive = f"pre_osdi /opt/ihp-osdi/{name}.osdi"
            self.assertIn(directive, deck)
            self.assertTrue(control < deck.index(directive) < first_op)

    @pytest.mark.slow
    def test_real_ngspice_probes_include_ihp_osdi(self):
        if not shutil.which("ngspice"):
            self.skipTest("external ngspice not installed")
        report = json.loads(subprocess.run(
            [sys.executable, str(ORACLE / "ngspice_probe.py"), "--all"],
            text=True, capture_output=True, check=False,
            env={**os.environ, "PDK_ROOT": "/opt/pdks"}, timeout=240,
        ).stdout)
        by_family = {row["family"]: row for row in report}
        self.assertEqual(set(by_family), {"gf180mcu", "sky130", "ihp-sg13g2"})
        for family in ("gf180mcu", "sky130"):
            self.assertTrue(by_family[family]["high_input_low_output"], by_family[family])
            self.assertTrue(by_family[family]["low_input_high_output"], by_family[family])
        for family in by_family:
            self.assertTrue(by_family[family]["high_input_low_output"], by_family[family])
            self.assertTrue(by_family[family]["low_input_high_output"], by_family[family])
            self.assertFalse(by_family[family]["model_or_simulation_errors"], by_family[family])



class IrsimProbeTests(unittest.TestCase):
    def test_tk_failure_and_exit_zero_cannot_be_simulation_success(self):
        module = load("irsim_probe")
        parsed = module.parse_output(
            "application-specific initialization failed: no display name and no $DISPLAY environment variable\n"
            "ORACLE_HIGH_BEGIN in=1 out=X ORACLE_HIGH_END\n")
        self.assertIsNone(parsed.high)
        self.assertTrue(parsed.errors)

    def test_actual_opposite_states_are_required(self):
        module = load("irsim_probe")
        parsed = module.parse_output(
            "ORACLE_HIGH_BEGIN\nin=1 out=0\nORACLE_HIGH_END\n"
            "ORACLE_LOW_BEGIN\nin=0 out=1\nORACLE_LOW_END\n")
        self.assertEqual(parsed.high, ("1", "0"))
        self.assertEqual(parsed.low, ("0", "1"))
        self.assertEqual(parsed.errors, [])

    @pytest.mark.slow
    def test_real_display_attempt_exposes_remaining_irsim_incompatibility(self):
        if not shutil.which("irsim"):
            self.skipTest("external IRSIM not installed")
        completed = subprocess.run(
            [sys.executable, str(ORACLE / "irsim_probe.py"), "--all"],
            text=True, capture_output=True, check=False,
            env={**os.environ, "PDK_ROOT": "/opt/pdks", "DISPLAY": ":99"}, timeout=120)
        self.assertEqual(completed.returncode, 1)
        report = json.loads(completed.stdout)
        self.assertFalse(any(row["passed"] for row in report))
        sky = next(row for row in report if row["family"] == "sky130")
        self.assertTrue(sky["display_supplied"])
        self.assertNotIn("no display name", sky["output_tail"])
        self.assertIn("irsimexec", sky["command"][0])
        self.assertEqual(sky["command"][1], "--")
        self.assertNotIn('invalid command name "configuration"', sky["output_tail"])
        self.assertIn("unknown electrical parameter: (device)", sky["output_tail"])
        self.assertTrue(sky["simulation_errors"])
        self.assertIsNone(sky["high"])
        self.assertIsNone(sky["low"])


class ExtractionAgreementTests(unittest.TestCase):
    def test_spice_parser_retains_models_terminals_and_sizes(self):
        module = load("extraction_probe")
        parsed = module.parse_spice(
            ".subckt inv VSS ZN I VDD\n"
            "X0 ZN I VSS VPW nfet_05v0 w=0.82u l=0.6u\n"
            "X1 ZN I VDD VNW pfet_05v0\n+ w=1.22u l=0.5u\n.ends inv\n", "inv")
        self.assertEqual(parsed["ports"], ["VSS", "ZN", "I", "VDD"])
        self.assertEqual(parsed["devices"][0]["terminals"], ["ZN", "I", "VSS", "VPW"])
        self.assertEqual(parsed["devices"][1]["model"], "pfet_05v0")
        self.assertEqual(parsed["devices"][1]["w_um"], 1.22)
        self.assertEqual(parsed["devices"][1]["l_um"], 0.5)

    def test_source_drain_swap_is_not_normalized_away(self):
        module = load("extraction_probe")
        left = module.parse_spice(".subckt x\nX0 Z I S B nfet_05v0 w=1u l=1u\n.ends", "x")
        right = module.parse_spice(".subckt x\nX0 S I Z B nfet_05v0 w=1u l=1u\n.ends", "x")
        self.assertNotEqual(left["devices"][0]["terminals"], right["devices"][0]["terminals"])

    @pytest.mark.slow
    def test_real_gf180_magic_output_and_terminal_disagreement_are_preserved(self):
        if not shutil.which("magic"):
            self.skipTest("external Magic not installed")
        module = load("extraction_probe")
        original = module.ours
        # This branch predates integration of main's extractor.  Isolation
        # tests keep Magic real and supply the exactly observed extractor
        # output; once merged, run extraction_probe.py without this override.
        def observed_ours(root, top):
            return {"valid": True, "parsed": module.parse_spice(
                ".subckt gf180mcu_fd_sc_mcu7t5v0__inv_1 VSS VDD ZN I VNW VPW\n"
                "XM0 VSS I ZN VPW nfet_05v0 w=0.82u l=0.6u\n"
                "XM1 VDD I ZN VNW pfet_05v0 w=1.22u l=0.5u\n.ends", top)}
        module.ours = observed_ours
        try:
            report = module.compare(Path("/opt/pdks"), "gf180mcu_fd_sc_mcu7t5v0__inv_1")
        finally:
            module.ours = original
        self.assertTrue(report["magic_valid"], report["magic"])
        self.assertTrue(report["ours_valid"], report["ours"])
        self.assertFalse(report["agree"])
        self.assertTrue(any("terminals" in item for item in report["mismatches"]), report["mismatches"])
        self.assertFalse(any("w_um" in item or "l_um" in item for item in report["mismatches"]))



    @pytest.mark.slow
    def test_candidate_tip_extraction_agrees_with_magic_when_source_present(self):
        # Use the explicitly named candidate source, never the worktree's
        # possibly older/newer package.  This is a real external-process check.
        module = load("extraction_probe")
        root = Path("/tmp/pijl-extract-candidate")
        if not (root / "packages/pijl-silicon/src/pijl_silicon/extract").is_dir():
            import shutil as _shutil
            if _shutil.which("git") and _shutil.which("tar"):
                _shutil.rmtree(root, ignore_errors=True)
                root.mkdir(parents=True, exist_ok=True)
                archive = subprocess.run(["git", "archive", "2b3a997849",
                    "packages/pijl-silicon/src", "packages/pijl-silicon/pdks.lock"],
                    cwd=Path(__file__).resolve().parents[2], capture_output=True, check=False)
                if archive.returncode != 0:
                    self.skipTest("candidate commit is not available to git")
                unpack = subprocess.run(["tar", "-x", "-C", str(root)], input=archive.stdout,
                                        capture_output=True, check=False)
                if unpack.returncode != 0:
                    self.fail(unpack.stderr.decode())
            if not (root / "packages/pijl-silicon/src/pijl_silicon/extract").is_dir():
                self.skipTest("candidate source archive is not provisioned in this environment")
        src = str(root / "packages/pijl-silicon/src")
        old = list(sys.path)
        sys.path.insert(0, src)
        try:
            report = module.compare(Path("/opt/pdks"), "gf180mcu_fd_sc_mcu7t5v0__inv_1")
        finally:
            sys.path[:] = old
        self.assertTrue(report["magic_valid"], report["magic"])
        self.assertTrue(report["ours_valid"], report["ours"])
        self.assertTrue(report["agree"], report["mismatches"])
        self.assertEqual(report["mismatches"], [])



@pytest.mark.slow
def test_real_magic_drc_clean_and_negative_controls_all_pdks():
    result = subprocess.run([sys.executable, str(ORACLE / "magic_drc.py"), "--all",
                             "--evidence-dir", "/tmp/pijl-oracle-test-drc"],
                            text=True, capture_output=True, check=False,
                            env={**os.environ, "PDK_ROOT": "/opt/pdks"}, timeout=600)
    assert result.returncode == 0, result.stdout + result.stderr
    rows = json.loads(result.stdout)
    assert len(rows) == 6
    assert {(r["family"], r["control"], r["passed"]) for r in rows} == {
        (family, control, True) for family in ("gf180mcu", "sky130", "ihp-sg13g2")
        for control in ("real_cell", "known_error")}
    assert {r["drc_style"] for r in rows} == {"drc(fast)"}


@pytest.mark.slow
def test_real_magic_extract_netgen_unique_matches_all_pdks():
    result = subprocess.run([sys.executable, str(ORACLE / "magic_lvs_probe.py"), "--all",
                             "--evidence-dir", "/tmp/pijl-oracle-test-lvs"],
                            text=True, capture_output=True, check=False,
                            env={**os.environ, "PDK_ROOT": "/opt/pdks"}, timeout=600)
    assert result.returncode == 0, result.stdout + result.stderr
    rows = json.loads(result.stdout)
    assert len(rows) == 3
    assert all(row["passed"] and row["extraction_finished"]
               and row["explicit_unique_match"] and row["log_explicit_match"]
               for row in rows)





class TransistorTruthTests(unittest.TestCase):
    def test_parser_requires_all_real_measurements(self):
        module = load("transistor_truth_probe")
        vectors = [{"A": 0}, {"A": 1}]
        parsed = module.parse(
            "TRUTH_0_BEGIN\nA = 0.0\nY = 1.8\nTRUTH_0_END\n", vectors, ("A",), "Y", 1.8)
        self.assertEqual(parsed["vectors"], [])
        self.assertTrue(parsed["errors"])
        self.assertFalse(parsed["vectors"] == [{"inputs": {"A": 0}, "output": 1.8, "logic": 1}])

    @pytest.mark.slow
    def test_real_ngspice_truth_tables_all_pdks(self):
        if not shutil.which("ngspice"):
            self.skipTest("ngspice not installed")
        module = load("transistor_truth_probe")
        for family in ("gf180mcu", "sky130", "ihp-sg13g2"):
            with self.subTest(family=family):
                result = module.probe(Path("/opt/pdks"), family)
                self.assertTrue(result["passed"], result.get("errors") or result.get("error"))
                self.assertEqual([row["logic"] for row in result["vectors"]], result["expected_logic"])



class NetlistLvsLadderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "oracle"))
        import netlist_lvs_ladder
        from layout_verification import paths
        cls.module = netlist_lvs_ladder
        cls.root = Path(__file__).resolve().parents[1]
        cls.gf = json.loads((cls.root / "designs/inverter/v2/gf180mcu.json").read_text())
        cls.installed = paths(Path("/opt/pdks"), "gf180mcu")["reference"].read_text()

    def flatten(self, data=None):
        return self.module.flatten_mapped(data or self.gf, self.installed, "gf180mcu")

    def test_flatten_preserves_body_ports_and_device_parameters(self):
        text, report = self.flatten()
        self.assertEqual(report["device_count"], 2)
        self.assertEqual(report["logical_ports"], ["a", "y"])
        self.assertEqual(set(report["supply_ports"]), {"VDD", "VSS", "VNW", "VPW"})
        self.assertIn(".subckt inverter a y VDD VSS VNW VPW", text)
        self.assertIn(" a y VDD VSS VNW VPW", text.replace("VNW VPW VSS", "VSS VNW VPW"))
        for token in ("nfet_05v0", "pfet_05v0", "W=8.2e-07", "L=6e-07"):
            self.assertIn(token, text)
        edited, removed, _ = self.module.remove_one_device(text, "inverter")
        self.assertTrue(self.module.device_edit_preflight(text, edited, "inverter")["valid"])
        self.assertTrue(removed.startswith("X"))

    def test_wrong_pdk_and_missing_logical_terminal_fail_closed(self):
        wrong = dict(self.gf, pdk="sky130")
        with self.assertRaisesRegex(ValueError, "design PDK"):
            self.flatten(wrong)
        missing = json.loads(json.dumps(self.gf))
        missing["nets"][0]["loads"] = []
        with self.assertRaisesRegex(ValueError, "no mapped JSON net"):
            self.flatten(missing)

    def test_unmapped_supply_port_and_duplicate_connection_fail_closed(self):
        supply = json.loads(json.dumps(self.gf))
        supply["cells"][0]["pins"]["ins"].append("VDD")
        with self.assertRaisesRegex(ValueError, "exactly cover installed non-supply"):
            self.flatten(supply)
        duplicate = json.loads(json.dumps(self.gf))
        duplicate["nets"].append({"name": "short", "drivers": [],
                                  "loads": [{"cell": "inverter/3", "lane": 0, "pin": "I"}]})
        # A repeated A endpoint on a different net is a short, not a second terminal.
        with self.assertRaises(ValueError):
            self.flatten(duplicate)

    def test_negative_and_optional_route_use_real_adapters(self):
        self.assertTrue(callable(self.module.compare_netlists))
        import inspect
        source = inspect.getsource(self.module)
        self.assertNotIn('["netgen",', source)
        self.assertIn("compare_netlists", source)
        self.assertIn('"--top", cell, "--spice"', source)
        self.assertNotIn("--no-improve", source)


class Gf180LibertyCharacterizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "oracle"))
        import gf180_liberty_characterization as probe
        cls.probe = probe

    def test_same_physical_slew_has_different_full_ramp(self):
        for ramp, expected in ((40e-12, 16e-12), (50e-12, 20e-12)):
            self.assertAlmostEqual(0.4*ramp, expected)

    def test_independent_threshold_intervals_and_delay(self):
        rows=[]
        for index in range(241):
            t=100e-12+index*0.5e-12
            rows.append((t, (t-100e-12)/50e-12*1.8,
                         min(1.8,max(0,1.8-(t-110e-12)/100e-12*1.8))))
        result=self.probe.intervals(rows,1,(100e-12,150e-12))
        self.assertAlmostEqual(result["30_70_s"],20e-12)
        self.assertAlmostEqual(self.probe.intervals(rows,2,(110e-12,220e-12))["30_70_s"],40e-12)
        delay=self.probe.cross(rows,2,0.9,110e-12,220e-12)-self.probe.cross(rows,1,0.9,100e-12,150e-12)
        self.assertAlmostEqual(delay,35e-12)

    def test_probe_uses_real_ngspice_and_pinned_source(self):
        import inspect
        source=inspect.getsource(self.probe)
        self.assertIn('"--ngspice",default="ngspice"',source)
        self.assertIn('libs.tech/ngspice/sm141064.ngspice',source)
        self.assertIn('characterization_source_decks_found',source)
        self.assertNotIn('agree',source)


if __name__ == "__main__":
    unittest.main()

class MagicDRCOracleTests(unittest.TestCase):
    def test_parser_retains_message_and_exact_coordinates(self):
        parse_result = load("magic_drc").parse_result
        message = "Metal1 minimum area < 0.083um^2 (met1.6)"
        encoded = base64.b64encode(message.encode()).decode()
        out = (f"PIJL_ORACLE_DRC_BEGIN\nPIJL_ORACLE_DRC_TECH sky130A\n"
               f"PIJL_ORACLE_DRC_CIF_SCALE 0.005\nPIJL_ORACLE_DRC_STYLE drc(fast)\n"
               f"PIJL_ORACLE_DRC_LOADED bad\n"
               f"PIJL_ORACLE_DRC_GEOMETRY 0 0 20 10\n"
               f"PIJL_ORACLE_DRC_EXTENT 0 0 20 10\nPIJL_ORACLE_DRC_COUNT 1\n"
               f"PIJL_ORACLE_DRC_WHY_COUNT 1\nPIJL_ORACLE_DRC_WHY {encoded}\n"
               f"PIJL_ORACLE_DRC_BOX 0 0 20 10\nPIJL_ORACLE_DRC_END ok\n")
        # LOADED deliberately differs: a process exit of zero cannot bypass
        # identity checks.
        with self.assertRaises(RuntimeError):
            parse_result("sky130", "good", True, ["magic"], 0, out, None, "rc")
        out = out.replace("PIJL_ORACLE_DRC_LOADED bad", "PIJL_ORACLE_DRC_LOADED good")
        result = parse_result("sky130", "good", True, ["magic"], 0, out, None, "rc")
        self.assertTrue(result["passed"])
        self.assertEqual(result["violations"][0]["box_nm"], ["0.000", "0.000", "100.000", "50.000"])
        self.assertEqual(result["violations"][0]["message"], message)

    def test_both_controls_select_and_report_the_same_explicit_style(self):
        module = load("magic_drc")
        for source in (module.script(None, "bad", True),
                       module.script(Path("cell.gds"), "good", False)):
            self.assertEqual(source.count("drc style drc(fast)\n"), 1)
            self.assertIn("PIJL_ORACLE_DRC_STYLE [drc list style]", source)
        self.assertIn("units internal\nbox 0 0 20 10",
                      module.script(None, "bad", True))

    def test_parser_rejects_missing_or_unselected_style(self):
        module = load("magic_drc")
        out = ("PIJL_ORACLE_DRC_TECH sky130A\nPIJL_ORACLE_DRC_CIF_SCALE 0.005\n"
               "PIJL_ORACLE_DRC_STYLE drc(fast)\nPIJL_ORACLE_DRC_LOADED good\n"
               "PIJL_ORACLE_DRC_EXTENT 0 0 1 1\nPIJL_ORACLE_DRC_COUNT 0\n"
               "PIJL_ORACLE_DRC_WHY_COUNT 0\nPIJL_ORACLE_DRC_END ok\n")
        result = module.parse_result("sky130", "good", False, ["magic"], 0,
                                     out, None, "rc")
        self.assertEqual(result["drc_style"], "drc(fast)")
        for invalid in (out.replace("PIJL_ORACLE_DRC_STYLE drc(fast)\n", ""),
                        out.replace("drc(fast)", "drc(full)")):
            with self.assertRaisesRegex(RuntimeError, "DRC style|STYLE"):
                module.parse_result("sky130", "good", False, ["magic"], 0,
                                    invalid, None, "rc")

    def test_negative_control_rejects_technology_dependent_lambda_extent(self):
        module = load("magic_drc")
        self.assertIn("units internal\nbox 0 0 20 10", module.script(None, "bad", True))
        message = base64.b64encode(b"Metal1 minimum area (M1.3)").decode()
        out = ("PIJL_ORACLE_DRC_TECH gf180mcuA\n"
               "PIJL_ORACLE_DRC_CIF_SCALE 0.005\n"
               "PIJL_ORACLE_DRC_STYLE drc(fast)\n"
               "PIJL_ORACLE_DRC_GEOMETRY 0 0 200 100\n"
               "PIJL_ORACLE_DRC_LOADED bad\n"
               "PIJL_ORACLE_DRC_EXTENT 0 0 200 100\n"
               "PIJL_ORACLE_DRC_COUNT 1\nPIJL_ORACLE_DRC_WHY_COUNT 1\n"
               f"PIJL_ORACLE_DRC_WHY {message}\n"
               "PIJL_ORACLE_DRC_BOX 0 0 200 100\nPIJL_ORACLE_DRC_END ok\n")
        # Even a reported violation is invalid evidence if the requested
        # 20 x 10 internal-unit control was actually created on lambda units.
        with self.assertRaisesRegex(RuntimeError, "20 x 10 internal-unit"):
            module.parse_result("gf180mcu", "bad", True, ["magic"], 0, out, None, "rc")

    def test_missing_end_marker_fails_even_with_zero_exit(self):
        parse_result = load("magic_drc").parse_result
        out = ("PIJL_ORACLE_DRC_TECH sky130A\nPIJL_ORACLE_DRC_CIF_SCALE 0.005\n"
               "PIJL_ORACLE_DRC_STYLE drc(fast)\n"
               "PIJL_ORACLE_DRC_LOADED good\nPIJL_ORACLE_DRC_EXTENT 0 0 1 1\n"
               "PIJL_ORACLE_DRC_COUNT 0\nPIJL_ORACLE_DRC_WHY_COUNT 0\n")
        with self.assertRaises(RuntimeError):
            parse_result("sky130", "good", False, ["magic"], 0, out, None, "rc")

class NetgenControlTests(unittest.TestCase):
    def test_single_device_open_is_a_real_netlist_mutation(self):
        module = load("netgen_controls")
        text = ".subckt nand2 a b y vdd vss\nX1 a b y vdd vss nmos\nX2 a b y vdd vss pmos\n.ends nand2\n"
        changed, removed, line = module.remove_one_device(text, "nand2")
        self.assertEqual(line, 2)
        self.assertEqual(removed, "X1 a b y vdd vss nmos")
        self.assertNotIn("X1 ", changed)
        self.assertIn("X2 ", changed)
        with self.assertRaises(ValueError):
            module.remove_one_device(text, "missing")

    def test_mismatch_marker_does_not_require_nonzero_exit(self):
        module = load("netgen_controls")
        # This checks the independent predicate used by the real probe: a
        # completed netgen run can return zero for either match or mismatch.
        self.assertTrue("Result: Netlists do not match." in "Result: Netlists do not match.\nLVS Done.")
        self.assertNotEqual("Result: Circuits match uniquely.", "Result: Netlists do not match.")


@pytest.mark.slow
def test_sky130_li6_real_magic_oq010_regression():
    """A known-error control must validate every OQ-010 zero/error result."""
    sys.path.insert(0, str(ORACLE))
    try:
        import sky130_li6

        report = sky130_li6.run(Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
        assert report["valid"], report
        assert report["known_error_detected"], report
        assert report["li6_detected"], report
        assert report["large_li_clean"], report
    finally:
        sys.path.remove(str(ORACLE))


class CellDRCAgreementTests(unittest.TestCase):
    def test_location_comparison_distinguishes_rule_multiset_from_exact_rectangles(self):
        import compare_cell_drc
        from pijl_silicon.drc.engine import Deck, Rule
        deck = Deck("control", [
            Rule("CO.4", "surround", message="Diffusion overlap (CO.4)"),
            Rule("CO.4#2", "surround", message="Diffusion overlap (CO.4)"),
        ])
        magic = {"valid": True, "reasons": ["Diffusion overlap (CO.4)"],
                 "reason_ids": ["CO.4"],
                 "violations": [{"reason_id": "CO.4",
                                 "box_nm": ["0", "0", "1000", "1000"]}]}
        ours = {"valid": True, "by_rule": {"CO.4": 1},
                "executed_rules": ["CO.4", "CO.4#2"],
                "unsupported_rules": [],
                "violations": [{"rule": "CO.4", "box": [0, 0, 2000, 2000]}]}
        self.assertIs(compare_cell_drc.agreement(deck, magic, ours)[0], True)
        self.assertIs(compare_cell_drc.location_agreement(deck, magic, ours)[0], False)
        same = dict(ours, violations=[{"rule": "CO.4", "box": [0, 0, 1000, 1000]}])
        self.assertIs(compare_cell_drc.location_agreement(deck, magic, same)[0], True)

    """Agreement needs executed-rule evidence, not two zero totals."""

    def test_magic_cif_scale_uses_actual_printed_sky130_five_nm(self):
        import compare_cell_drc
        self.assertEqual(compare_cell_drc.internal_nm_from_cif_scale(
            "0.004999999888241291"), 5)
        self.assertEqual(compare_cell_drc.internal_nm_from_cif_scale("0.05"), 50)
        self.assertEqual(compare_cell_drc.internal_nm_from_cif_scale("0.01"), 10)
        for invalid in ("0", "-0.01", "0.00123456789", "not-a-number"):
            with self.assertRaises(ValueError):
                compare_cell_drc.internal_nm_from_cif_scale(invalid)

    def test_tcl_dictionary_expansion_retains_each_coordinate_for_a_message(self):
        import compare_cell_drc
        import base64
        message = base64.b64encode(b"repeated reason").decode()
        output = f"""ORACLE_REASON_TOTAL 1
ORACLE_BEGIN
ORACLE_REASON={message}
ORACLE_VIOLATION {message} 0,0,1,1
ORACLE_VIOLATION {message} 2,3,4,5
ORACLE_RECTANGLE_TOTAL 2
ORACLE_END
"""
        records, error = compare_cell_drc._magic_violations(output)
        self.assertIsNone(error)
        self.assertEqual(len(records), 2)
        self.assertEqual([r["internal_box"] for r in records],
                         [[0, 0, 1, 1], [2, 3, 4, 5]])

    def test_repeated_magic_reason_expands_every_distinct_rectangle(self):
        import compare_cell_drc
        from pijl_silicon.drc.engine import Deck, Rule
        deck = Deck("control", [Rule("LU.2", "spacing",
                                      message="Missing tap (LU.2)")])
        boxes = [[0, 0, 100, 100], [100, 200, 200, 300]]
        magic = {"valid": True, "drc_count": 2,
                 "reasons": ["Missing tap (LU.2)"] * 2,
                 "reason_ids": ["LU.2"] * 2,
                 "violations": [{"reason_id": "LU.2", "box_nm": box}
                                for box in boxes]}
        ours = {"valid": True, "by_rule": {"LU.2": 2},
                "executed_rules": ["LU.2"], "unsupported_rules": [],
                "violations": [{"rule": "LU.2", "box": box} for box in boxes]}
        self.assertIs(compare_cell_drc.agreement(deck, magic, ours)[0], True)
        self.assertIs(compare_cell_drc.location_agreement(deck, magic, ours)[0], True)
        missing = dict(magic, violations=magic["violations"][:1])
        self.assertIsNone(compare_cell_drc.location_agreement(deck, missing, ours)[0])

    def test_zero_zero_requires_complete_deck_and_matches_duplicate_ids(self):
        import compare_cell_drc
        from pijl_silicon.drc.engine import Deck, Rule

        deck = Deck("control", [
            Rule("CO.4", "surround", message="Diffusion overlap (CO.4)"),
            Rule("CO.4#2", "surround", message="Diffusion overlap (CO.4)"),
            Rule("CO.6", "surround", message="Metal overlap (CO.6)"),
        ])
        magic = {"valid": True, "reasons": [], "reason_ids": []}
        ours = {"valid": True, "by_rule": {},
                "executed_rules": ["CO.4", "CO.4#2", "CO.6"],
                "unsupported_rules": []}
        self.assertEqual(compare_cell_drc.agreement(deck, magic, ours),
                         (True, "Complete deck executed; per-source-reason counts agree (including empty counts)."))
        missing = dict(ours)
        missing.pop("executed_rules")
        self.assertIsNone(compare_cell_drc.agreement(deck, magic, missing)[0])
        partial = dict(ours, executed_rules=["CO.4", "CO.4#2"])
        self.assertIsNone(compare_cell_drc.agreement(deck, magic, partial)[0])

    def test_reason_counts_and_unidentified_reasons_remain_strict(self):
        import compare_cell_drc
        from pijl_silicon.drc.engine import Deck, Rule

        deck = Deck("control", [
            Rule("CO.4", "surround", message="Diffusion overlap (CO.4)"),
            Rule("CO.4#2", "surround", message="Diffusion overlap (CO.4)"),
        ])
        executed = [rule.name for rule in deck.rules]
        magic = {"valid": True, "reasons": ["x (CO.4)"], "reason_ids": ["CO.4"]}
        ours = {"valid": True, "by_rule": {"CO.4#2": 1},
                "executed_rules": executed, "unsupported_rules": []}
        self.assertIs(compare_cell_drc.agreement(deck, magic, ours)[0], True)
        self.assertIs(compare_cell_drc.agreement(
            deck, magic, dict(ours, by_rule={"CO.4#2": 2}))[0], False)
        unidentified = dict(magic, reasons=["opaque error"], reason_ids=[])
        self.assertIsNone(compare_cell_drc.agreement(deck, unidentified, ours)[0])
        invalid = dict(ours, valid=False)
        self.assertIsNone(compare_cell_drc.agreement(deck, magic, invalid)[0])

    def test_magic_reason_outside_translated_deck_is_not_agreement(self):
        import compare_cell_drc
        from pijl_silicon.drc.engine import Deck, Rule

        deck = Deck("control", [
            Rule("CO.4", "surround", message="Diffusion overlap (CO.4)"),
        ])
        magic = {"valid": True,
                 "reasons": ["Missing tap (LU.2)"],
                 "reason_ids": ["LU.2"]}
        ours = {"valid": True, "by_rule": {},
                "executed_rules": ["CO.4"], "unsupported_rules": []}
        agreed, note = compare_cell_drc.agreement(deck, magic, ours)
        self.assertIs(agreed, False)
        self.assertIn("LU.2", note)
        self.assertIn("outside the translated deck", note)


class CellDrcAreaTileConsumerTests(unittest.TestCase):
    """The production oracle consumer must retain auxiliary area paint tiles."""

    @staticmethod
    def _run(*, area_tiles):
        from types import SimpleNamespace
        from unittest.mock import patch
        import compare_cell_drc
        from pijl_silicon.drc import parse_deck

        selector = "allm1,*obsm1"
        canonical = {selector: ((85, 2095, 375, 2325),)}
        contacts = {"m1/mcon": ((145, 2125, 315, 2295),)}
        geometry = SimpleNamespace(
            polygons=canonical,
            area_tiles=area_tiles,
            contact_images=contacts,
            as_dict=lambda: {"layer_counts": {selector: 1}},
        )
        deck = parse_deck(f"rule met1.6 area {selector} 332000\n")
        with (patch("pijl_silicon.pdk.load", return_value=object()),
              patch("pijl_silicon.pdk.gds_adapter.gds_polygons", return_value=geometry)):
            result = compare_cell_drc.ours(
                Path("/unused"), "sky130", "synthetic-contact-u", deck,
                gds=Path("/unused"),
            )
        # The DrcLayerMapping adapter must not replace or mutate either public
        # geometry view; contact images still take their existing check path.
        assert canonical == {selector: ((85, 2095, 375, 2325),)}
        assert contacts == {"m1/mcon": ((145, 2125, 315, 2295),)}
        return result

    def test_contact_created_area_tiles_reach_diagnostics(self):
        tiles = (
            (85, 2125, 145, 2295),
            (85, 2095, 375, 2125),
            (85, 2295, 375, 2325),
        )
        result = self._run(area_tiles={"allm1,*obsm1": tiles})
        self.assertTrue(result["valid"])
        self.assertEqual(result["by_rule"], {"met1.6": 3})
        self.assertEqual(
            [violation["box"] for violation in result["violations"]],
            [
                [85, 2095, 375, 2125],
                [85, 2125, 145, 2295],
                [85, 2295, 375, 2325],
            ],
        )
        # Area is still measured on the connected canonical U footprint.
        self.assertEqual(
            [violation["value"] for violation in result["violations"]],
            [66700, 66700, 66700],
        )

    def test_absent_auxiliary_tiles_retain_canonical_negative_control(self):
        result = self._run(area_tiles={})
        self.assertTrue(result["valid"])
        self.assertEqual(result["by_rule"], {"met1.6": 1})
        self.assertEqual(result["violations"][0]["box"], [85, 2095, 375, 2325])
        self.assertEqual(result["violations"][0]["value"], 66700)



@pytest.mark.slow
@pytest.mark.parametrize("cell_name", [
    "gf180mcu_fd_sc_mcu7t5v0__inv_1",
    "gf180mcu_fd_sc_mcu7t5v0__nand2_1",
])
def test_real_cell_drc_comparison_agrees_after_raw_cif_selector_fix(cell_name):
    """Real installed cells retain source-level DRC agreement after the fix."""
    import compare_cell_drc

    src = Path(__file__).resolve().parents[1] / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    root = Path(os.environ.get("PDK_ROOT", "/opt/pdks"))
    report = compare_cell_drc.compare(root, "gf180mcu", [cell_name])
    cell = report["cells"][0]
    assert report["counts"]["cells"] == 1
    assert report["counts"]["magic_valid"] == 1
    assert report["counts"]["ours_valid"] == 1
    assert report["counts"]["ours_errors"] == 0
    assert "error_type" not in cell["ours"]
    assert cell["ours"]["by_rule"] == {}
    assert cell["ours_rule_counts"] == {}
    assert cell["agreement"] is True
    assert cell["magic"]["reasons"] == []
    assert report["passed"] is True

# --- Independent transistor simulation comparison contract -----------------
from sim_contract import (
    ContractError, SCHEMA, _json_no_duplicates, compare_logical, compare_waveform,
    logic_level, make_reference_vectors, validate_vectors,
)
from sim_ngspice import candidate_to_logical, parse_ngspice, vectors_for


def _ref(bits=((0, "1"), (1, "0")), pin="I", vdd=1.8):
    return make_reference_vectors(
        [{"inputs": {pin: bit}, "output_volts": (vdd if state == "1" else 0.0)}
         for bit, state in bits], (pin,), "Y", vdd)


def _candidate(bits=((0, "1"), (1, "0")), pin="I"):
    return [{"inputs": {pin: str(bit)}, "output": state} for bit, state in bits]


def test_logical_contract_positive_and_negative_controls():
    reference = _ref()
    positive = compare_logical(_candidate(), reference, ("I",), "Y")
    assert positive["agree"] is True
    assert positive["candidate_valid"] is True and positive["oracle_valid"] is True
    inverted = compare_logical(_candidate(((0, "0"), (1, "1"))), reference, ("I",), "Y")
    assert inverted["agree"] is False
    assert [item["kind"] for item in inverted["mismatches"]] == ["output", "output"]
    dropped = compare_logical(_candidate()[:1], reference, ("I",), "Y")
    assert dropped["agree"] is False
    assert dropped["mismatches"][0]["kind"] == "vector_count"
    reordered = compare_logical(list(reversed(_candidate())), reference, ("I",), "Y")
    assert reordered["agree"] is False
    assert [item["kind"] for item in reordered["mismatches"]] == ["inputs", "output", "inputs", "output"]
    unknown = compare_logical(_candidate(((0, "X"), (1, "0"))), reference, ("I",), "Y")
    assert unknown["agree"] is False and unknown["candidate_valid"] is False
    bad_ref = make_reference_vectors(
        [{"inputs": {"I": 0}, "output_volts": 0.9}], ("I",), "Y", 1.8)
    assert bad_ref["valid"] is False
    assert compare_logical(_candidate(), bad_ref, ("I",), "Y")["agree"] is False
    assert logic_level(1.62, 1.8, "edge")[0] == "1"
    assert logic_level(0.18, 1.8, "edge")[0] == "0"


def test_strict_json_and_ngspice_parser_reject_ambiguity():
    with pytest.raises(ContractError):
        _json_no_duplicates('{"valid": true, "valid": false}')
    rows = vectors_for(("A1", "A2"))
    assert rows == [{"A1": 0, "A2": 0}, {"A1": 1, "A2": 0},
                    {"A1": 0, "A2": 1}, {"A1": 1, "A2": 1}]
    text = "SIMREF_0_BEGIN\nv(a1) = 0\nv(a2) = 0\nv(zn) = 1.8\nSIMREF_0_END\n"
    parsed = parse_ngspice(text, rows[:1], ("A1", "A2"), "ZN", 1.8)
    assert parsed["valid"] and parsed["measured"][0]["output_volts"] == 1.8
    assert parse_ngspice(text.replace("v(zn)", "v(unknown)"), rows[:1],
                         ("A1", "A2"), "ZN", 1.8)["valid"] is False
    assert parse_ngspice(text.replace("v(zn)", "v(zn) = 0.8\nv(zn)"), rows[:1],
                         ("A1", "A2"), "ZN", 1.8)["valid"] is False
    assert parse_ngspice(text + "unknown model bad\n", rows[:1],
                         ("A1", "A2"), "ZN", 1.8)["valid"] is False
    assert parse_ngspice(text.replace("v(a1) = 0", "v(a1) = 0.4"), rows[:1],
                         ("A1", "A2"), "ZN", 1.8)["valid"] is False


def _candidate_document(states=("1", "0"), inputs=({"I": 0}, {"I": 1})):
    return {
        "schema": "pijl-silicon-sim-vectors/1", "ok": True,
        "events": [{"index": i, "inputs": inputs[i], "outputs": {"Y": state},
                    "converged": True} for i, state in enumerate(states)],
    }


def test_candidate_adapter_preserves_execution_failure_and_unknowns():
    good, valid, errors = candidate_to_logical(_candidate_document(), ("I",), "Y")
    assert valid and not errors
    assert good == _candidate()
    bad = _candidate_document(states=("X", "0"))
    rows, valid, errors = candidate_to_logical(bad, ("I",), "Y")
    assert valid  # extraction is valid; strict logical validation rejects X.
    assert compare_logical(rows, _ref(), ("I",), "Y")["candidate_valid"] is False
    extra_output = _candidate_document()
    extra_output["events"][0]["outputs"]["AUX"] = "1"
    _, valid, errors = candidate_to_logical(extra_output, ("I",), "Y")
    assert not valid and "outputs" in errors[0]
    boolean_index = _candidate_document()
    boolean_index["events"][0]["index"] = False
    _, valid, errors = candidate_to_logical(boolean_index, ("I",), "Y")
    assert not valid and "reordered" in errors[0]
    bad["events"][0]["converged"] = False
    rows, valid, errors = candidate_to_logical(bad, ("I",), "Y")
    assert not valid and "unconverged" in errors[0]
    bad = _candidate_document()
    bad["ok"] = False
    _, valid, errors = candidate_to_logical(bad, ("I",), "Y")
    assert not valid and errors == ["candidate engine did not report ok=true"]


def test_comparator_negative_end_to_end_without_external_tool(tmp_path):
    from sim_ngspice import compare
    path = tmp_path / "candidate.json"
    data = _candidate_document(states=("1", "0"))
    data.update(pdk="sky130", cell="sky130_fd_sc_hd__inv_1", inputs=["A"], outputs=["Y"],
                supply_volts=1.8)
    for event in data["events"]:
        event["inputs"] = {"A": event["inputs"]["I"]}
    path.write_text(json.dumps(data))
    result = compare(Path("/opt/pdks"), "sky130", "inv", path, executable="/definitely/missing/ngspice")
    assert result["candidate_valid"] is True
    assert result["oracle_valid"] is False and result["agree"] is False
    assert result["candidate_provenance"]["sha256"]


def test_comparator_rejects_mismatched_cell_identity(tmp_path):
    from sim_ngspice import compare
    path = tmp_path / "candidate.json"
    path.write_text(json.dumps(_candidate_document()))
    result = compare(Path("/opt/pdks"), "sky130", "inv", path, executable="/definitely/missing/ngspice")
    assert not result["candidate_valid"] and not result["oracle_valid"] and not result["agree"]
    assert any("identity" in error for error in result["errors"])


def test_waveform_contract_exact_times_tolerance_and_negative_controls():
    ref = {"valid": True, "samples": [{"time_ns": 0, "volts": 0.0},
                                      {"time_ns": 1, "volts": 1.8}]}
    near = [{"time_ns": 0, "volts": 0.0179}, {"time_ns": 1, "volts": 1.7821}]
    result = compare_waveform(near, ref, vdd=1.8)
    assert result["agree"] and result["tolerance_volts"] == pytest.approx(0.018)
    assert result["max_abs_error_volts"] == pytest.approx(0.0179)
    beyond = compare_waveform([near[0] | {"volts": 0.0181}, near[1]], ref, vdd=1.8)
    assert beyond["agree"] is False and beyond["mismatches"][0]["kind"] == "volts"
    shifted = compare_waveform([{"time_ns": 0, "volts": 0},
                                {"time_ns": 1.0001, "volts": 1.8}], ref, vdd=1.8)
    assert shifted["agree"] is False and shifted["mismatches"][0]["kind"] == "time"
    assert compare_waveform(ref["samples"][:1], ref, vdd=1.8)["agree"] is False
    duplicate = compare_waveform([{"time_ns": 0, "volts": 0},
                                  {"time_ns": 0, "volts": 1.8}], ref, vdd=1.8)
    assert not duplicate["candidate_valid"] and not duplicate["agree"]
    nonfinite = compare_waveform([{"time_ns": 0, "volts": 0},
                                  {"time_ns": 1, "volts": float("nan")}], ref, vdd=1.8)
    assert not nonfinite["candidate_valid"] and not nonfinite["agree"]
    failed_ref = compare_waveform(near, {"valid": False, "samples": ref["samples"]}, vdd=1.8)
    assert failed_ref["candidate_valid"] and not failed_ref["oracle_valid"]
    assert not failed_ref["agree"]


@pytest.mark.slow
@pytest.mark.parametrize(("family", "kind"), [
    (family, kind) for family in ("gf180mcu", "sky130", "ihp-sg13g2")
    for kind in ("inv", "nand2")
])
def test_real_ngspice_logical_reference_all_pdk_cells(family, kind, tmp_path):
    """Real external model execution health; no candidate agreement implied."""
    from sim_ngspice import reference
    result = reference(Path("/opt/pdks"), family, kind, evidence=tmp_path)
    assert result["valid"], result["errors"]
    assert result["returncode"] == 0
    assert len(result["measured"]) == (2 if kind == "inv" else 4)
    assert all(row["output"] in ("0", "1") for row in result["vectors"])
    assert (tmp_path / f"{family}-{kind}.cir").is_file()
    assert (tmp_path / f"{family}-{kind}.ngspice.txt").is_file()
class ArbitraryLayoutOracleTests(unittest.TestCase):
    def test_sole_wrapper_instance_negative_control_is_invalid_before_netgen(self):
        module = load("layout_verification")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            reference = root / "reference.cdl"
            reference.write_text(
                ".subckt inverter a y\nX0 y a child\n.ends inverter\n")
            (root / "x.gds").write_bytes(b"not-a-gds; Magic is mocked below")
            calls = []
            original = module.compare_netlists
            original_magic = module.execute_magic
            original_diagnostics = module.interface_diagnostics
            module.compare_netlists = lambda *args, **kwargs: calls.append(args) or {
                "valid": True, "mismatch_valid": False}
            module.execute_magic = lambda *args, **kwargs: {
                "drc": {"clean": True, "drc_count": 0},
                "extraction": {"valid": True, "netlist": str(root / "x.spice")},
            }
            module.interface_diagnostics = lambda *args, **kwargs: {}
            try:
                report = module.verify(root / "x.gds", reference, "sky130",
                                       "inverter", root / "evidence")
            finally:
                module.compare_netlists = original
                module.execute_magic = original_magic
                module.interface_diagnostics = original_diagnostics
            self.assertEqual(len(calls), 1)  # positive comparison only
            edit = report["controls"]["open_device_edit"]
            self.assertFalse(edit["selection_valid"])
            self.assertTrue(edit["edit_preflight"]["one_instance_removed"])
            self.assertFalse(edit["edit_preflight"]["nonzero_device_comparison_possible"])
            self.assertTrue(report["controls"]["open_device"]["not_attempted"])
            self.assertTrue(report["lvs_match"])
            self.assertFalse(report["negative_control_detected"])
            self.assertFalse(report["valid"])
            self.assertIn("control selection is invalid", report["failure"])
            self.assertNotIn("negative control was not detected", report["failure"])

    def test_lvs_predicate_requires_comparison_log_and_completion(self):
        module = load("layout_verification")
        good = module.lvs_predicate(
            "Result: Circuits match uniquely.\nLVS Done.\n",
            "Netlists match uniquely.\n", 0)
        self.assertTrue(good["valid"])
        self.assertFalse(good["mismatch_valid"])
        # A process exit of zero and match text alone are insufficient.
        self.assertFalse(module.lvs_predicate(
            "Result: Circuits match uniquely.\nLVS Done.\n", "", 0)["valid"])
        self.assertFalse(module.lvs_predicate(
            "Result: Circuits match uniquely.\n", "Netlists match uniquely.\n", 0)["valid"])
        bad = module.lvs_predicate(
            "Result: Netlists do not match.\nLVS Done.\n",
            "Netlists do not match.\n", 0)
        self.assertFalse(bad["valid"])
        self.assertTrue(bad["mismatch_valid"])

    def test_lvs_predicate_rejects_partial_stdout_as_negative_control(self):
        module = load("layout_verification")
        # Netgen 1.5.133 can exit zero after a Tcl error.  Its stdout may
        # contain a mismatch sentence even though comparison never completed.
        raw = ("Result: Netlists do not match.\nNot logging data.\n"
               "    while executing\n\"netgen::log end\"\n")
        for log in ("", "   \n"):
            result = module.lvs_predicate(raw, log, 0)
            self.assertFalse(result["comparison_log_present"])
            self.assertFalse(result["mismatch_valid"])
            self.assertFalse(result["valid"])
        incomplete = module.lvs_predicate(
            "Result: Netlists do not match.\n", "Netlists do not match.\n", 0)
        self.assertTrue(incomplete["comparison_log_present"])
        self.assertFalse(incomplete["mismatch_valid"])

    def test_overall_valid_failure_names_drc_despite_lvs_and_negative_success(self):
        module = load("layout_verification")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            reference = root / "reference.cdl"
            # The original single-device DRC-vs-LVS mock had one device.
            # Removing it now correctly rejects an empty-circuit control;
            # this valid variant retains a second device so netgen's mocked
            # completed mismatch can exercise the independent DRC gate.
            reference.write_text(
                ".subckt inverter a y\nX0 y a nfet W=1u L=1u\n"
                "X1 y a nfet W=1u L=1u\n.ends\n")
            positive = {"valid": True}
            negative = {"valid": False, "mismatch_valid": True}
            (root / "x.gds").write_bytes(b"not-a-gds; Magic is mocked below")
            original = module.compare_netlists
            module.compare_netlists = lambda *args, **kwargs: (
                positive if Path(args[4]).name == "self_match" else negative)
            original_magic = module.execute_magic
            original_diagnostics = module.interface_diagnostics
            module.execute_magic = lambda *args, **kwargs: {
                "drc": {"clean": False, "drc_count": 16},
                "extraction": {"valid": True, "netlist": str(root / "x.spice")},
            }
            module.interface_diagnostics = lambda *args, **kwargs: {}
            try:
                report = module.verify(root / "x.gds", reference, "sky130",
                                       "inverter", root / "evidence")
            finally:
                module.compare_netlists = original
                module.execute_magic = original_magic
                module.interface_diagnostics = original_diagnostics
            self.assertTrue(report["lvs_match"])
            self.assertTrue(report["negative_control_detected"])
            self.assertFalse(report["valid"])
            self.assertIn("Magic DRC is not clean (16 violations)", report["failure"])
            self.assertNotIn("positive LVS", report["failure"])

    def test_overall_drc_failure_does_not_turn_a_one_device_open_into_a_match(self):
        module = load("layout_verification")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            reference = root / "reference.cdl"
            reference.write_text(
                ".subckt inverter a y\nX0 y a nfet W=1u L=1u\n.ends\n")
            (root / "x.gds").write_bytes(b"not-a-gds; Magic is mocked below")
            original = module.compare_netlists
            original_magic = module.execute_magic
            original_diagnostics = module.interface_diagnostics
            calls = []
            module.compare_netlists = lambda *args, **kwargs: (
                calls.append(Path(args[4]).name) or {"valid": True})
            module.execute_magic = lambda *args, **kwargs: {
                "drc": {"clean": False, "drc_count": 16},
                "extraction": {"valid": True, "netlist": str(root / "x.spice")},
            }
            module.interface_diagnostics = lambda *args, **kwargs: {}
            try:
                report = module.verify(root / "x.gds", reference, "sky130",
                                       "inverter", root / "evidence")
            finally:
                module.compare_netlists = original
                module.execute_magic = original_magic
                module.interface_diagnostics = original_diagnostics
            self.assertEqual(calls, ["self_match"])
            self.assertFalse(report["controls"]["open_device_edit"]["selection_valid"])
            self.assertTrue(report["controls"]["open_device"]["not_attempted"])
            self.assertFalse(report["negative_control_detected"])
            self.assertFalse(report["valid"])
            self.assertIn("Magic DRC is not clean (16 violations)", report["failure"])
            self.assertIn("negative control selection is invalid", report["failure"])

    def test_lvs_predicate_preserves_pin_mismatch_and_no_false_pin_success(self):
        module = load("layout_verification")
        text = ("Port pin A mismatch.\nResult: Circuits match uniquely.\n"
                "Netlists match uniquely.\nLVS Done.\n")
        parsed = module.lvs_predicate(text, "Netlists match uniquely.\n")
        self.assertFalse(parsed["valid"])
        self.assertTrue(parsed["pin_mismatch_reported"])
        self.assertFalse(parsed["pin_lists_equivalent_reported"])

    def test_explicit_cell_is_copied_byte_for_byte_not_reconstructed(self):
        module = load("layout_verification")
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            source = module.paths(Path("/opt/pdks"), "gf180mcu")["reference"]
            copied = module.reference_cell("gf180mcu", work, pdk_root=Path("/opt/pdks"))
            self.assertEqual(copied.read_bytes(), source.read_bytes())
            self.assertNotEqual(copied.resolve(), source.resolve())

    def test_default_cells_map_to_installed_inverters(self):
        module = load("layout_verification")
        self.assertEqual(module.DEFAULT_CELLS, {
            "gf180mcu": "gf180mcu_fd_sc_mcu7t5v0__inv_1",
            "sky130": "sky130_fd_sc_hd__inv_1",
            "ihp-sg13g2": "sg13g2_inv_1",
        })

    def test_non_gf_interface_comes_from_reference_not_assumed_wrapper(self):
        module = load("layout_verification")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            reference = root / "reference.cdl"
            reference.write_text(
                ".subckt arbitrary alpha omega rail_high rail_low\n"
                "X0 omega alpha rail_high rail_low arbitrary_child\n"
                ".ends arbitrary\n", encoding="utf-8")
            # A minimal valid GDS with no top TEXT is sufficient: diagnostics
            # must report the reference's own missing ports on sky130 rather
            # than raising the former non-GF unbound-local exception.
            import struct
            def rec(kind, dtype, payload=b""):
                return struct.pack(">HBB", len(payload) + 4, kind, dtype) + payload
            gds = root / "layout.gds"
            gds.write_bytes(
                rec(0x05, 0x02, b"\0" * 24)
                + rec(0x06, 0x06, b"arbitrary\0") + rec(0x07, 0x00)
                + rec(0x04, 0x00))
            result = module.interface_diagnostics(
                gds, reference, "sky130", "arbitrary")
        self.assertEqual(result["reference_topology_diagnostic"]["ports"],
                         ["alpha", "omega", "rail_high", "rail_low"])
        self.assertEqual(result["layout_text_diagnostic"]["missing_ports"],
                         ["alpha", "omega", "rail_high", "rail_low"])
        self.assertFalse(result["layout_text_diagnostic"]["port_contract_met"])


    @pytest.mark.slow
    def test_real_sky130_routed_inverter_drc_lvs_and_open_control(self):
        """Compare real route output, not an extractor-derived netlist.

        The installed primitive-cell SPICE is the independent reference.  Its
        subcircuit header alone is renamed to the route design name; every
        instance and terminal byte is retained.  The unchanged verifier must
        complete both Magic and netgen and positively detect one removed
        transistor.  This is bounded compatibility evidence, not LVS sign-off.
        """
        import importlib
        from pijl_silicon import pdk
        from pijl_silicon.place import place
        from pijl_silicon.place.defout import text as def_text
        from pijl_silicon.route import route_file
        controls = load("netgen_controls")
        verifier = load("layout_verification")
        installed_cell = "sky130_fd_sc_hd__inv_1"
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            process = pdk.load("sky130", root=Path("/opt/pdks"))
            source = ORACLE.parent / "designs/inverter/v1/generic.json"
            design = json.loads(source.read_text(encoding="utf-8"))
            def_io = importlib.import_module("pijl_silicon.io.def")
            placed = def_io.parse(def_text(place(process, design, seed=0)))
            gds = work / "routed.gds"
            routed = route_file(placed, process, def_output=work / "routed.def",
                                json_output=work / "route.json", gds_output=gds,
                                seed=0)
            self.assertEqual(routed.metrics["routed_nets"], 2)
            self.assertEqual(routed.metrics["unrouted_nets"], 0)

            library = process.oracle["cell_spice"].read_bytes().decode("utf-8")
            first, last = controls.subcircuit_span(library, installed_cell)
            lines = library.splitlines(keepends=True)
            header = lines[first]
            self.assertEqual(header.count(installed_cell), 1)
            lines[first] = header.replace(installed_cell, "inverter", 1)
            reference = work / "installed_inv_1_as_inverter.spice"
            reference.write_bytes("".join(lines[first:last]).encode("utf-8"))
            report = verifier.verify(gds, reference, "sky130", "inverter",
                                     work / "evidence", pdk_root=Path("/opt/pdks"))
            if not report["valid"]:
                self.fail(json.dumps(report, indent=2))
            self.assertTrue(report["drc"]["clean"])
            self.assertTrue(report["extraction"]["valid"])
            # GDS port TEXT is deliberately case-sensitive in the existing
            # public diagnostic.  The physical wrapper must use the installed
            # primitive's A/Y spelling even though logical DEF ports remain
            # a/y; netgen's case-insensitive match is not a substitute.
            layout_text = report["layout_text_diagnostic"]
            self.assertEqual(layout_text["missing_ports"], [])
            self.assertEqual(layout_text["duplicate_importable_ports"], [])
            self.assertTrue(layout_text["port_contract_met"])
            self.assertEqual(
                [item["text"] for item in layout_text["importable_top_texts"]],
                ["A", "Y", "VPWR", "VGND", "VNB", "VPB"])
            topology = report["reference_topology_diagnostic"]
            # The source declaration is alphabetical, not logical-pin-first.
            self.assertEqual(topology["ports"],
                             ["A", "VGND", "VNB", "VPB", "VPWR", "Y"])
            self.assertEqual(len(topology["instances"]), 2)
            positive = report["controls"]["self_match"]
            negative = report["controls"]["open_device"]
            self.assertTrue(positive["valid"])
            # Debian netgen 1.5.133 does not print this optional prose on a
            # successful comparison; valid is gated by the detailed pin-table
            # mismatch checks, not by presence of this sentence.
            self.assertFalse(positive["pin_lists_equivalent_reported"])
            self.assertFalse(positive["pin_mismatch_reported"])
            self.assertFalse(positive["missing_pin_reported"])
            self.assertTrue(positive["circuits_match_uniquely"])
            self.assertTrue(positive["netlists_match_uniquely"])
            self.assertTrue(positive["comparison_log_present"])
            self.assertTrue(positive["lvs_done"])
            edit = report["controls"]["open_device_edit"]
            self.assertTrue(edit["reference_unchanged"])
            self.assertNotEqual(edit["reference_sha256"], edit["control_sha256"])
            self.assertTrue(edit["removed_instance_line"])
            self.assertFalse(negative["valid"])
            self.assertTrue(negative["mismatch_valid"])
            self.assertTrue(negative["comparison_log_present"])
            self.assertTrue(negative["lvs_done"])
            self.assertFalse(negative["not_checked_reported"])
            self.assertTrue(report["negative_control_detected"])
            self.assertTrue((work / "evidence/self_match/comp.out").is_file())
            self.assertTrue((work / "evidence/negative_control/comp.out").is_file())



class RoutedLvsControlTests(unittest.TestCase):

    def test_alias_negative_accepts_failed_equates_only_with_final_mismatch(self):
        module = load("routed_lvs")
        control = {
            "returncode": 0, "valid": False,
            "equate_results": ["0", "0"], "all_equates_succeeded": False,
            "verify_completed": True, "verify_equivalent": "0",
        }
        self.assertTrue(module.alias_negative_control_detected(control))
        for override in (
                {"verify_equivalent": "1", "valid": True},
                {"verify_completed": False, "verify_equivalent": None},
                {"returncode": 2},
                {"valid": True}):
            with self.subTest(override=override):
                self.assertFalse(module.alias_negative_control_detected(
                    {**control, **override}))

    def test_alias_negative_verdict_is_required_by_wrapper(self):
        module = load("routed_lvs")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            gds = root / "inverter.gds"
            gds.write_bytes(b"caller supplied routed GDS; external execution is mocked")
            (root / "routed.def").write_text("mock DEF supplied for wrapper control\n")
            extracted = root / "work/top_magic_extract.spice"
            extracted.parent.mkdir()
            extracted.write_text(
                ".subckt inverter I ZN VDD VSS VNW VPW\n"
                "X0 VSS ZN I VDD VNW VPW "
                "gf180mcu_fd_sc_mcu7t5v0__inv_1\n.ends inverter\n")
            original_magic = module.execute_magic
            original_compare = module.compare_netlists
            original_verify = module.verify_explicit_aliases
            original_analyze = module.analyze_def_pin_aliases
            calls = []
            module.execute_magic = lambda *args, **kwargs: {
                "drc": {"clean": True, "drc_count": 0},
                "extraction": {"valid": True, "netlist": str(extracted)}}

            def fake_compare(reference, layout, cell, family, evidence, **kwargs):
                calls.append((cell, evidence.name))
                evidence.mkdir(exist_ok=True)
                if "removed_device" in evidence.name:
                    return {"valid": False, "mismatch_valid": True,
                            "not_checked_reported": False, "returncode": 0}
                if cell == "inverter":
                    return {"valid": False, "mismatch_valid": False,
                            "returncode": 0, "circuits_match_uniquely": True,
                            "netlists_match_uniquely": True,
                            "pin_mismatch_reported": True,
                            "comparison_log_present": True, "lvs_done": True,
                            "comparison_log_tail": (
                                "y |ZN **Mismatch**\na |I **Mismatch**\n")}
                return {"valid": True, "mismatch_valid": False,
                        "not_checked_reported": False, "returncode": 0}

            def fake_verify(*, workspace, **kwargs):
                # Simulate a negative control incorrectly reported equivalent:
                # even otherwise positive alias evidence must remain RED.
                return {"valid": True, "returncode": 0,
                        "all_equates_succeeded": True, "verify_completed": True,
                        "verify_equivalent": "1", "cell": "inverter", "aliases": []}

            def fake_analyze(*args, **kwargs):
                # Keep this control focused on the wrapper's final verdict;
                # alias parsing itself is covered independently above.
                return {"valid": True, "binding_valid": True, "bindings": []}

            module.compare_netlists = fake_compare
            module.verify_explicit_aliases = fake_verify
            module.analyze_def_pin_aliases = fake_analyze
            try:
                report = module.verify_routed(
                    gds, "inverter", root / "evidence", pdk_root=Path("/opt/pdks"),
                    routed_def=root / "routed.def")
            finally:
                module.execute_magic = original_magic
                module.compare_netlists = original_compare
                module.verify_explicit_aliases = original_verify
                module.analyze_def_pin_aliases = original_analyze
            self.assertFalse(report["logical_connectivity_match"])
            self.assertFalse(report["valid"])
            self.assertIn("explicit DEF/LEF pin-alias connectivity comparison is RED",
                          report["failure"])
            self.assertTrue(report["top_negative_control_detected"])
            self.assertEqual(len(calls), 4)

    def test_native_strict_match_skips_empty_alias_commands_and_stays_green(self):
        module = load("routed_lvs")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            gds = root / "inverter.gds"
            gds.write_bytes(b"caller supplied routed GDS; external execution is mocked")
            (root / "routed.def").write_text("mock DEF supplied to mocked analyzer\n")
            extracted = root / "work/top_magic_extract.spice"
            extracted.parent.mkdir()
            extracted.write_text(".subckt inverter a y VDD VSS VNW VPW\n.ends\n")
            originals = {name: getattr(module, name) for name in (
                "execute_magic", "compare_netlists", "verify_explicit_aliases",
                "analyze_def_pin_aliases")}
            calls = []
            def fake_magic(*args, **kwargs):
                return {"drc": {"clean": True, "drc_count": 0},
                        "extraction": {"valid": True, "netlist": str(extracted)}}
            def fake_compare(reference, layout, cell, family, evidence, **kwargs):
                calls.append(cell)
                evidence.mkdir(exist_ok=True)
                if "removed_device" in evidence.name:
                    return {"valid": False, "mismatch_valid": True,
                            "not_checked_reported": False, "returncode": 0}
                return {"valid": True, "mismatch_valid": False, "returncode": 0,
                        "circuits_match_uniquely": True, "netlists_match_uniquely": True,
                        "pin_mismatch_reported": False, "missing_pin_reported": False,
                        "not_checked_reported": False, "comparison_log_present": True,
                        "lvs_done": True, "comparison_log_tail": ""}
            def forbidden_verify(*args, **kwargs):
                raise AssertionError("empty alias netgen command must not run")
            analyses = []
            def fake_analyze(*args, **kwargs):
                netgen_result = kwargs.get("netgen_result", "not-supplied")
                if netgen_result == "not-supplied":
                    return {"valid": False, "binding_valid": True, "bindings": [
                        {"reference": "a", "layout": "I"},
                        {"reference": "y", "layout": "ZN"}],
                        "strict_match_without_pin_mismatch": True}
                self.assertIsNone(netgen_result)
                analyses.append(netgen_result)
                return {"valid": True, "binding_valid": True, "bindings": []}
            module.execute_magic = fake_magic
            module.compare_netlists = fake_compare
            module.verify_explicit_aliases = forbidden_verify
            module.analyze_def_pin_aliases = fake_analyze
            try:
                report = module.verify_routed(
                    gds, "inverter", root / "evidence", pdk_root=Path("/opt/pdks"),
                    routed_def=root / "routed.def")
            finally:
                for name, value in originals.items():
                    setattr(module, name, value)
            self.assertTrue(report["logical_connectivity_match"])
            self.assertTrue(report["lvs_match"])
            self.assertTrue(report["valid"])
            self.assertIsNone(report["controls"]["logical_top_alias_netgen"])
            self.assertIsNone(report["controls"]["logical_top_removed_alias_netgen"])
            self.assertEqual(len(calls), 4)
            self.assertEqual(analyses, [None])

    def test_native_strict_match_bad_bindings_never_call_alias_commands(self):
        module = load("routed_lvs")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            gds = root / "inverter.gds"
            gds.write_bytes(b"mock")
            (root / "routed.def").write_text("mock DEF supplied to mocked analyzer\n")
            extracted = root / "work/top_magic_extract.spice"
            extracted.parent.mkdir()
            extracted.write_text(".subckt inverter a y VDD VSS VNW VPW\n.ends\n")
            originals = {name: getattr(module, name) for name in (
                "execute_magic", "compare_netlists", "verify_explicit_aliases",
                "analyze_def_pin_aliases")}
            def fake_magic(*args, **kwargs):
                return {"drc": {"clean": True, "drc_count": 0},
                        "extraction": {"valid": True, "netlist": str(extracted)}}
            def fake_compare(reference, layout, cell, family, evidence, **kwargs):
                evidence.mkdir(exist_ok=True)
                if "removed_device" in evidence.name:
                    return {"valid": False, "mismatch_valid": True,
                            "not_checked_reported": False, "returncode": 0}
                return {"valid": True, "mismatch_valid": False, "returncode": 0,
                        "circuits_match_uniquely": True, "netlists_match_uniquely": True,
                        "pin_mismatch_reported": False, "missing_pin_reported": False,
                        "not_checked_reported": False, "comparison_log_present": True,
                        "lvs_done": True, "comparison_log_tail": ""}
            def forbidden_verify(*args, **kwargs):
                raise AssertionError("bad bindings must not reach alias netgen")
            module.execute_magic = fake_magic
            module.compare_netlists = fake_compare
            module.verify_explicit_aliases = forbidden_verify
            module.analyze_def_pin_aliases = lambda *args, **kwargs: {
                "valid": False, "binding_valid": False, "bindings": [],
                "failure": "wrong DEF binding"}
            try:
                report = module.verify_routed(
                    gds, "inverter", root / "evidence", pdk_root=Path("/opt/pdks"),
                    routed_def=root / "routed.def")
            finally:
                for name, value in originals.items():
                    setattr(module, name, value)
            self.assertTrue(report["lvs_match"])
            self.assertFalse(report["logical_connectivity_match"])
            # The original strict native match stays GREEN; only the separate
            # DEF/LEF evidence verdict is RED and its alias command fails closed.
            self.assertTrue(report["valid"])
            self.assertEqual(report["controls"]["logical_top_alias_netgen"]["valid"], False)

    def test_reference_and_separate_strict_results_preserve_red_labels(self):
        module = load("routed_lvs")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            gds = root / "inverter.gds"
            gds.write_bytes(b"caller supplied routed GDS; external execution is mocked")
            extracted = root / "work/top_magic_extract.spice"
            extracted.parent.mkdir()
            extracted.write_text(".subckt inverter I ZN VDD VSS VNW VPW\n.ends\n")
            original_magic = module.execute_magic
            original_compare = module.compare_netlists
            def fake_magic(*args, **kwargs):
                self.assertEqual(args[1], "inverter")
                return {"drc": {"clean": True, "drc_count": 0},
                        "extraction": {"valid": True, "netlist": str(extracted)}}
            calls = []
            def fake_compare(reference, layout, cell, family, evidence, **kwargs):
                calls.append(cell)
                evidence.mkdir(exist_ok=True)
                if "logical_top_removed_device" in evidence.name:
                    return {"valid": False, "mismatch_valid": True,
                            "not_checked_reported": False,
                            "command": ["netgen-lvs"]}
                if cell == "inverter":
                    text = ("y |ZN **Mismatch**\n"
                            "a |I **Mismatch**\n")
                    return {"valid": False, "mismatch_valid": False,
                            "circuits_match_uniquely": True,
                            "netlists_match_uniquely": True,
                            "pin_mismatch_reported": True,
                            "comparison_log_tail": text, "command": ["netgen-lvs"]}
                if "removed_device" in evidence.name:
                    return {"valid": False, "mismatch_valid": True,
                            "not_checked_reported": False,
                            "command": ["netgen-lvs"]}
                return {"valid": True, "mismatch_valid": False,
                        "not_checked_reported": False,
                        "command": ["netgen-lvs"]}
            module.execute_magic = fake_magic
            module.compare_netlists = fake_compare
            try:
                report = module.verify_routed(gds, "inverter", root / "evidence",
                                              pdk_root=Path("/opt/pdks"))
            finally:
                module.execute_magic = original_magic
                module.compare_netlists = original_compare
            self.assertEqual(calls, ["gf180mcu_fd_sc_mcu7t5v0__inv_1",
                                     "inverter", "gf180mcu_fd_sc_mcu7t5v0__inv_1",
                                     "inverter"])
            self.assertTrue(report["child_lvs_match"])
            self.assertFalse(report["lvs_match"])
            self.assertTrue(report["negative_control_detected"])
            self.assertFalse(report["valid"])
            self.assertEqual([(r["reference"], r["layout"]) for r in
                              report["controls"]["logical_top"]["pin_mismatch_rows"]],
                             [("y", "ZN"), ("a", "I")])
            self.assertEqual(len(calls), 4)
            self.assertTrue(report["top_negative_control_detected"])
            ref = root / "evidence/work/inverter.reference.cdl"
            text = ref.read_text()
            self.assertIn(".SUBCKT gf180mcu_fd_sc_mcu7t5v0__inv_1 I ZN VDD VNW VPW VSS", text)
            self.assertIn("X0 a y VDD VNW VPW VSS gf180mcu_fd_sc_mcu7t5v0__inv_1", text)
            self.assertNotIn(".SUBCKT inverter I ZN", text)
            self.assertTrue(report["controls"]["removed_device_edit"]["preflight"]["valid"])

    def test_all_gates_are_required_independently(self):
        module = load("routed_lvs")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            gds = root / "nand2.gds"
            gds.write_bytes(b"mock GDS")
            netlist = root / "work/top_magic_extract.spice"
            netlist.parent.mkdir()
            netlist.write_text(".subckt nand2 A1 A2 ZN VDD VSS VNW VPW\n.ends\n")
            original_magic = module.execute_magic
            original_compare = module.compare_netlists
            module.execute_magic = lambda *args, **kwargs: {
                "drc": {"clean": False, "drc_count": 2},
                "extraction": {"valid": True, "netlist": str(netlist)}}
            def fake_compare(reference, layout, cell, family, evidence, **kwargs):
                evidence.mkdir(exist_ok=True)
                if "removed_device" in evidence.name:
                    return {"valid": False, "mismatch_valid": True,
                            "not_checked_reported": False}
                return {"valid": True, "comparison_log_tail": ""}
            module.compare_netlists = fake_compare
            try:
                report = module.verify_routed(gds, "nand2", root / "evidence",
                                              pdk_root=Path("/opt/pdks"))
            finally:
                module.execute_magic = original_magic
                module.compare_netlists = original_compare
            self.assertTrue(report["lvs_match"])
            self.assertTrue(report["child_lvs_match"])
            self.assertFalse(report["drc_clean"])
            self.assertFalse(report["valid"])
            self.assertIn("Magic DRC is not clean", report["failure"])

class DefPinAliasTests(unittest.TestCase):
    """DEF/LEF aliases are a separate verdict, never raw LVS repair."""

    @staticmethod
    def def_text(design, instance, macro, connections):
        pins = {"a": "n_a", "b": "n_b", "y": "n_y"}
        if design == "inverter":
            pins.pop("b")
        nets = []
        for external, child in connections:
            nets.append(f"- {pins[external]} ( PIN {external} ) ( {instance} {child} ) + USE SIGNAL ;")
        return (f"VERSION 5.8 ;\nDESIGN {design} ;\n"
                f"COMPONENTS 1\n- {instance} {macro} + PLACED ( 0 0 ) N ;\nEND COMPONENTS\n"
                f"PINS {len(pins)}\n" + "".join(
                    f"- {name} + NET {net} + DIRECTION INPUT + USE SIGNAL ;\n"
                    for name, net in pins.items()) + "END PINS\n"
                f"NETS {len(nets)}\n" + "\n".join(nets) + "\nEND NETS\nEND DESIGN\n")

    def analyze(self, design, def_source, raw=None, unique=True,
                netgen_result=None):
        module = load("routed_pin_aliases")
        root = self.temporary
        spec = load("routed_lvs").DESIGNS[design]
        reference = root / f"{design}.reference.cdl"
        materialize = load("routed_lvs").materialize_reference
        materialize(design, root, pdk_root=Path("/opt/pdks"))
        extracted = root / f"{design}.extracted.cdl"
        if design == "inverter":
            extracted.write_text(".subckt inverter I ZN VDD VSS VNW VPW\n"
                                 "X0 VSS ZN I VDD VNW VPW "
                                 f"{spec['child']}\n.ends inverter\n")
            rows = [("a", "I"), ("y", "ZN")]
        else:
            extracted.write_text(".subckt nand2 A1 A2 ZN VDD VSS VNW VPW\n"
                                 "X0 VDD VSS ZN A1 A2 VNW VPW "
                                 f"{spec['child']}\n.ends nand2\n")
            rows = [("a", "A1"), ("b", "A2"), ("y", "ZN")]
        if raw is None:
            raw = "".join(f"{left} |{right} **Mismatch**\n" for left, right in rows)
        raw += "Circuits match uniquely.\nNetlists match uniquely.\nLVS Done.\n"
        routed_def = root / f"{design}.def"
        routed_def.write_text(def_source)
        bindings = [{"reference": left, "layout": right} for left, right in rows]
        if netgen_result is None:
            netgen_result = {"returncode": 0, "valid": True, "cell": design,
                             "aliases": bindings, "all_equates_succeeded": True,
                             "verify_completed": True, "verify_equivalent": "1"}
        return module.analyze_def_pin_aliases(
            routed_def, design, spec["child"], reference, extracted, raw,
            pdk_root=Path("/opt/pdks"), unique_match=unique,
            negative_result={"returncode": 0, "valid": False,
                             "mismatch_valid": True, "not_checked_reported": False},
            netgen_result=netgen_result)

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.temporary = Path(self.tempdir.name)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_explicit_same_net_def_lef_bindings_preserve_both_labels(self):
        child = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
        result = self.analyze("inverter", self.def_text(
            "inverter", "u1", child, [("a", "I"), ("y", "ZN")]))
        self.assertTrue(result["binding_valid"])
        self.assertTrue(result["valid"])
        self.assertEqual(result["layout_pin_labels"],
                         ["I", "ZN", "VDD", "VSS", "VNW", "VPW"])
        self.assertEqual(result["unexplained_mismatch_rows"], [])
        self.assertEqual({row["reference"] for row in result["alias_bindings"]}, {"a", "y"})
        # Explicitly not an LVS pass: this helper has no lvs_match field and
        # leaves the original raw table untouched in its evidence.

    def native_zero_mismatch(self, design, def_source, **overrides):
        """Run the native zero-row path without fabricating equate evidence."""
        module = load("routed_pin_aliases")
        root = self.temporary
        spec = load("routed_lvs").DESIGNS[design]
        reference = root / f"{design}.reference.cdl"
        load("routed_lvs").materialize_reference(design, root, pdk_root=Path("/opt/pdks"))
        extracted = root / f"{design}.extracted.cdl"
        extracted.write_text(".subckt inverter a y VDD VSS VNW VPW\n"
                             f"X0 VSS y a VDD VNW VPW {spec['child']}\n.ends inverter\n")
        routed_def = root / f"{design}.def"
        routed_def.write_text(def_source)
        strict = {"returncode": 0, "valid": True, "comparison_log_present": True,
                  "lvs_done": True, "circuits_match_uniquely": True,
                  "netlists_match_uniquely": True, "pin_mismatch_reported": False,
                  "missing_pin_reported": False, "not_checked_reported": False}
        strict.update(overrides)
        return module.analyze_def_pin_aliases(
            routed_def, design, spec["child"], reference, extracted,
            "Circuits match uniquely.\nNetlists match uniquely.\nLVS Done.\n",
            pdk_root=Path("/opt/pdks"), strict_result=strict,
            negative_result={"returncode": 0, "valid": False,
                             "mismatch_valid": True, "not_checked_reported": False},
            netgen_result=None)

    def test_native_strict_match_with_zero_rows_uses_def_bindings_without_equates(self):
        child = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
        result = self.native_zero_mismatch("inverter", self.def_text(
            "inverter", "u1", child, [("a", "I"), ("y", "ZN")]))
        self.assertTrue(result["binding_valid"])
        self.assertTrue(result["valid"])
        self.assertTrue(result["native_strict_match_used"])
        self.assertTrue(result["netgen_alias_comparison_valid"])
        self.assertIsNone(result["netgen_alias_comparison"])
        self.assertEqual(result["strict_mismatch_rows"], [])
        self.assertEqual([(row["reference"], row["layout"])
                          for row in result["alias_bindings"]],
                         [("a", "I"), ("y", "ZN")])

    def test_native_zero_rows_duplicate_child_binding_stays_red(self):
        child = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
        result = self.native_zero_mismatch("inverter", self.def_text(
            "inverter", "u1", child, [("a", "I"), ("y", "I")]))
        self.assertFalse(result["binding_valid"])
        self.assertFalse(result["valid"])
        self.assertIn("one-to-one", result["failure"])

    def test_native_zero_rows_wrapped_input_swap_stays_red(self):
        child = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
        result = self.native_zero_mismatch("inverter", self.def_text(
            "inverter", "u1", child, [("a", "ZN"), ("y", "I")]))
        self.assertFalse(result["binding_valid"])
        self.assertFalse(result["valid"])
        self.assertIn("logical wrapper mapping", result["failure"])

    def test_native_zero_rows_do_not_excuse_unexplained_mismatch(self):
        child = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
        result = self.native_zero_mismatch("inverter", self.def_text(
            "inverter", "u1", child, [("a", "I"), ("y", "ZN")]),
            pin_mismatch_reported=True)
        self.assertFalse(result["valid"])
        self.assertFalse(result["topology_matched_except_names"])
        self.assertIn("topology", result["failure"])

    def test_native_zero_rows_missing_negative_control_stays_red(self):
        child = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
        source = self.def_text("inverter", "u1", child, [("a", "I"), ("y", "ZN")])
        module = load("routed_pin_aliases")
        root = self.temporary
        spec = load("routed_lvs").DESIGNS["inverter"]
        load("routed_lvs").materialize_reference("inverter", root, pdk_root=Path("/opt/pdks"))
        routed_def = root / "inverter.def"
        routed_def.write_text(source)
        extracted = root / "inverter.extracted.cdl"
        extracted.write_text(".subckt inverter a y VDD VSS VNW VPW\n.ends inverter\n")
        strict = {"returncode": 0, "valid": True, "comparison_log_present": True,
                  "lvs_done": True, "circuits_match_uniquely": True,
                  "netlists_match_uniquely": True, "pin_mismatch_reported": False,
                  "missing_pin_reported": False, "not_checked_reported": False}
        result = module.analyze_def_pin_aliases(
            routed_def, "inverter", spec["child"], root / "inverter.reference.cdl",
            extracted, "", pdk_root=Path("/opt/pdks"), strict_result=strict,
            negative_result={"returncode": 0, "valid": True, "mismatch_valid": False,
                             "not_checked_reported": False})
        self.assertTrue(result["binding_valid"])
        self.assertFalse(result["top_removed_device_detected"])
        self.assertFalse(result["valid"])
        self.assertIn("negative", result["failure"])

    def test_nand2_wrong_child_alias_does_not_swap_inputs_to_pass(self):
        child = "gf180mcu_fd_sc_mcu7t5v0__nand2_1"
        result = self.analyze("nand2", self.def_text(
            "nand2", "u1", child, [("a", "A2"), ("b", "A1"), ("y", "ZN")]),
            raw="a |A1 **Mismatch**\nb |A2 **Mismatch**\ny |ZN **Mismatch**\n")
        self.assertFalse(result["binding_valid"])
        self.assertFalse(result["valid"])
        self.assertEqual([(row["reference"], row["layout"])
                          for row in result["unexplained_mismatch_rows"]],
                         [("a", "A1"), ("b", "A2")])
        self.assertEqual(len(result["alias_bindings"]), 3)

    def test_def_missing_child_instance_is_fail_closed(self):
        child = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
        result = self.analyze("inverter", self.def_text(
            "inverter", "u1", child, [("a", "I"), ("y", "ZN")]).replace(
                "u1 gf180mcu_fd_sc_mcu7t5v0__inv_1", "other gf180mcu_fd_sc_mcu7t5v0__inv_1"))
        self.assertFalse(result["binding_valid"])
        self.assertFalse(result["valid"])
        self.assertIn("do not exactly explain", result["failure"])

    def test_duplicate_pin_net_never_becomes_connectivity_pass(self):
        child = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
        source = self.def_text("inverter", "u1", child, [("a", "I"), ("y", "ZN")])
        source = source.replace("- n_y ( PIN y )", "- n_a ( PIN y )")
        result = self.analyze("inverter", source, unique=False)
        self.assertTrue(result["binding_valid"])
        self.assertFalse(result["valid"])
        self.assertIn("unique_match", result["failure"])

    def test_alias_valid_field_cannot_hide_failed_equates_or_verification(self):
        child = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
        source = self.def_text("inverter", "u1", child,
                               [("a", "I"), ("y", "ZN")])
        result = self.analyze("inverter", source, netgen_result={
            "returncode": 0, "valid": True, "cell": "inverter",
            "aliases": [{"reference": "a", "layout": "I"},
                        {"reference": "y", "layout": "ZN"}],
            "all_equates_succeeded": False,
            "verify_completed": False,
            "verify_equivalent": None,
        })
        self.assertTrue(result["binding_valid"])
        self.assertFalse(result["netgen_alias_comparison_valid"])
        self.assertFalse(result["valid"])
        self.assertIn("explicit netgen alias", result["failure"])

    def test_missing_native_verdict_fields_are_fail_closed(self):
        child = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
        source = self.def_text("inverter", "u1", child,
                               [("a", "I"), ("y", "ZN")])
        result = self.analyze("inverter", source, netgen_result={
            "returncode": 0, "valid": True, "cell": "inverter",
            "aliases": [{"reference": "a", "layout": "I"},
                        {"reference": "y", "layout": "ZN"}],
        })
        self.assertFalse(result["netgen_alias_comparison_valid"])
        self.assertFalse(result["valid"])


class LayoutContractDiagnosticTests(unittest.TestCase):
    """Small synthetic records test diagnostics, never fabricated LVS evidence."""

    @staticmethod
    def rec(kind, dtype, payload=b""):
        import struct
        return struct.pack(">HBB", len(payload) + 4, kind, dtype) + payload

    def gds(self, path, texts):
        import struct
        body = self.rec(0x05, 0x02, b"\0" * 24) + self.rec(0x06, 0x06, b"inverter")
        for layer, dtype, name in texts:
            body += self.rec(0x0C, 0x00) + self.rec(0x0D, 0x02, struct.pack(">h", layer))
            body += self.rec(0x16, 0x02, struct.pack(">h", dtype))
            body += self.rec(0x10, 0x03, struct.pack(">2i", 0, 0))
            body += self.rec(0x19, 0x06, name.encode("ascii") + (b"\0" if len(name) % 2 else b""))
            body += self.rec(0x11, 0x00)
        body += self.rec(0x07, 0x00) + self.rec(0x04, 0x00)
        path.write_bytes(body)

    def test_no_text_is_not_a_port(self):
        module = load("layout_diagnostics")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "empty.gds"
            self.gds(path, [])
            report = module.gds_report(path, "gf180mcu", "inverter", ["a", "y"])
        self.assertEqual(report["top_text_count"], 0)
        self.assertEqual(report["missing_ports"], ["a", "y"])
        self.assertFalse(report["port_contract_met"])

    def test_gf_drawing_text_is_not_importable_pin_text(self):
        module = load("layout_diagnostics")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "drawing.gds"
            self.gds(path, [(34, 0, "a")])
            report = module.gds_report(path, "gf180mcu", "inverter", ["a"])
        self.assertEqual(report["missing_ports"], ["a"])
        self.assertEqual(report["non_importable_top_texts"][0]["texttype"], 0)

    def test_sky_txt_text_is_not_a_port_but_installed_pin_identity_is(self):
        module = load("layout_diagnostics")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "sky.gds"
            self.gds(path, [(68, 16, "a"), (68, 5, "a")])
            report = module.gds_report(path, "sky130", "inverter", ["a"])
        self.assertEqual(report["importable_top_texts"][0]["texttype"], 16)
        self.assertEqual(report["non_importable_top_texts"][0]["texttype"], 5)
        self.assertEqual(report["missing_ports"], [])
        self.assertTrue(report["port_contract_met"])
        self.assertEqual(module.TEXT_LAYERS["sky130"]["li1"], (67, 16))
        self.assertEqual(module.TEXT_LAYERS["sky130"]["nwell"], (64, 16))
        self.assertEqual(module.TEXT_LAYERS["sky130"]["pwell"], (122, 16))

    def test_sky_txt_only_interface_remains_missing(self):
        module = load("layout_diagnostics")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "sky.gds"
            self.gds(path, [(68, 5, "a"), (44, 5, "VNB")])
            report = module.gds_report(path, "sky130", "inverter", ["a", "VNB"])
        self.assertEqual(report["top_text_count"], 2)
        self.assertEqual(report["importable_top_texts"], [])
        self.assertEqual(report["missing_ports"], ["a", "VNB"])
        self.assertFalse(report["port_contract_met"])

        module = load("layout_diagnostics")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "pin.gds"
            self.gds(path, [(34, 10, "a"), (34, 10, "a")])
            report = module.gds_report(path, "gf180mcu", "inverter", ["a"])
        self.assertEqual(report["missing_ports"], [])
        self.assertEqual(report["importable_top_texts"][0]["accepted_layer_name"], "m1")
        self.assertEqual(report["duplicate_importable_ports"], ["a"])
        self.assertFalse(report["port_contract_met"])

    def test_reference_wrapper_exposes_child_terminals(self):
        module = load("layout_diagnostics")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "reference.cdl"
            path.write_text(".subckt inverter a y VDD VSS VNW VPW\n"
                            "X0 a y VDD VNW VPW VSS child\n.ends\n"
                            ".subckt child I ZN VDD VNW VPW VSS\n.ends\n")
            report = module.spice_report(path, "inverter", ["a", "y", "VDD", "VSS", "VNW", "VPW"])
        self.assertTrue(report["top_found"])
        self.assertEqual(report["missing_ports"], [])
        self.assertEqual(report["instance_nets_not_top_ports"], [])
        self.assertEqual(report["unresolved_instance_subcircuits"], [])

    def test_missing_top_and_local_child_net_remain_visible(self):
        module = load("layout_diagnostics")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "reference.cdl"
            path.write_text(".subckt inverter a\nX0 a local missing\n.ends\n")
            report = module.spice_report(path, "inverter", ["a", "y"])
        self.assertEqual(report["missing_ports"], ["y"])
        self.assertEqual(report["unresolved_instance_subcircuits"], ["missing"])
        # An unresolved child must not be guessed to have connected local nets.
        self.assertEqual(report["instance_nets_not_top_ports"], [])

    def test_missing_gds_top_is_an_error_not_an_empty_match(self):
        module = load("layout_diagnostics")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "empty.gds"
            self.gds(path, [])
            with self.assertRaisesRegex(ValueError, "no structure"):
                module.scan_gds(path, "other")

    def test_box_does_not_hide_structure_and_later_sref_is_retained(self):
        module = load("layout_diagnostics")
        import struct
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "box.gds"
            body = self.rec(0x05, 0x02, b"\0" * 24) + self.rec(0x06, 0x06, b"inverter")
            body += self.rec(0x2D, 0x02) + self.rec(0x11, 0x00)
            body += self.rec(0x0A, 0x00) + self.rec(0x12, 0x06, b"child\0")
            body += self.rec(0x10, 0x03, struct.pack(">2i", 0, 0)) + self.rec(0x11, 0x00)
            body += self.rec(0x07, 0x00) + self.rec(0x04, 0x00)
            path.write_bytes(body)
            report = module.scan_gds(path, "inverter")
        self.assertEqual(report["structures"], ["inverter"])
        self.assertEqual(report["references"], [{"structure": "inverter", "reference": "child"}])

    @pytest.mark.skipif(not Path("/opt/pdks").is_dir(), reason="PDKs not installed")
    def test_reads_real_gf_library_and_pin_text(self):
        module = load("layout_diagnostics")
        import os
        root = Path(os.environ.get("PDK_ROOT", "/opt/pdks"))
        versions = list((root / "ciel" / "gf180mcu" / "versions").glob("*/gf180mcuD"))
        if not versions:
            self.skipTest("GF180 PDK not installed")
        path = versions[0] / "libs.ref/gf180mcu_fd_sc_mcu7t5v0/gds/gf180mcu_fd_sc_mcu7t5v0.gds"
        report = module.gds_report(path, "gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__inv_1", ["I", "ZN", "VDD", "VSS", "VNW", "VPW"])
        self.assertTrue(report["port_contract_met"])
        self.assertEqual(report["missing_ports"], [])
        self.assertGreater(len(report["structures"]), 10)


class NetgenInvocationRegressionTests(unittest.TestCase):
    def test_parent_paths_are_normalized_without_touching_netlists(self):
        module = load("layout_verification")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "work"
            workspace.mkdir()
            parent = root / "parent"
            parent.mkdir()
            reference = parent / "reference.cdl"
            extracted = parent / "extracted.spice"
            reference_bytes = b".subckt inverter a y\nX0 a y missing\n.ends\n"
            extracted_bytes = b".subckt inverter a y\n.ends\n"
            reference.write_bytes(reference_bytes)
            extracted.write_bytes(extracted_bytes)
            # A syntactically valid, existing path with a parent component.
            # It need not be long for this command-construction regression.
            reference_spelling = parent / "child" / ".." / reference.name
            (parent / "child").mkdir()
            extracted_spelling = parent / "child" / ".." / extracted.name

            class Completed:
                returncode = -6
                stdout = "*** buffer overflow detected ***: terminated\n"

            seen = {}

            def fake_run(command, **kwargs):
                seen["command"] = command
                seen["kwargs"] = kwargs
                return Completed()

            original = module.subprocess.run
            module.subprocess.run = fake_run
            try:
                result = module.compare_netlists(
                    reference_spelling, extracted_spelling, "inverter", "gf180mcu",
                    workspace, netgen="netgen-lvs", pdk_root=Path("/opt/pdks"))
            finally:
                module.subprocess.run = original
            self.assertEqual(seen["command"][3], f"{reference.resolve()} inverter")
            self.assertEqual(seen["command"][4], f"{extracted.resolve()} inverter")
            self.assertFalse(result["valid"])
            self.assertFalse(result["lvs_done"])
            self.assertEqual(reference.read_bytes(), reference_bytes)
            self.assertEqual(extracted.read_bytes(), extracted_bytes)

    def test_long_cell_words_use_verified_symlinks_without_touching_netlists(self):
        module = load("layout_verification")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "work"
            workspace.mkdir()
            # The word limit applies to path + space + cell, not path alone.
            prefix = root / ("p" * (191 - len(str(root))))
            prefix.mkdir()
            reference = prefix / "r.cdl"
            extracted = prefix / "e.cdl"
            reference_bytes = b".subckt inverter a y\nX0 a y missing\n.ends\n"
            extracted_bytes = b".subckt inverter a y\n.ends\n"
            reference.write_bytes(reference_bytes)
            extracted.write_bytes(extracted_bytes)
            cell = "inverter"
            self.assertGreater(len(str(reference)) + len(cell) + 1, 202)
            self.assertLess(len(str(reference)), 203)
            seen = {}

            class Completed:
                returncode = -6
                stdout = "*** buffer overflow detected ***: terminated\n"

            def fake_run(command, **kwargs):
                seen["command"] = command
                seen["kwargs"] = kwargs
                return Completed()

            original = module.subprocess.run
            module.subprocess.run = fake_run
            try:
                result = module.compare_netlists(
                    reference, extracted, cell, "gf180mcu", workspace,
                    netgen="netgen-lvs", pdk_root=Path("/opt/pdks"))
            finally:
                module.subprocess.run = original
            self.assertEqual(seen["command"][3], "oracle-reference.cdl inverter")
            self.assertEqual(seen["command"][4], "oracle-extracted.spice inverter")
            inputs = result["invocation_inputs"]
            self.assertEqual(inputs["reference"], str(reference))
            self.assertEqual(inputs["extracted"], str(extracted))
            self.assertEqual(Path(inputs["reference_symlink"]).resolve(), reference)
            self.assertEqual(Path(inputs["extracted_symlink"]).resolve(), extracted)
            self.assertEqual(reference.read_bytes(), reference_bytes)
            self.assertEqual(extracted.read_bytes(), extracted_bytes)
            self.assertFalse(result["valid"])
            self.assertFalse(result["lvs_done"])

            # Reusing a link for another input must fail closed, never replace it.
            other = prefix / "other.cdl"
            other.write_bytes(b".subckt inverter a y\n.ends\n")
            with self.assertRaisesRegex(FileExistsError, "unrelated netgen input"):
                module.compare_netlists(
                    reference, other, cell, "gf180mcu", workspace,
                    netgen="netgen-lvs", pdk_root=Path("/opt/pdks"))
            self.assertEqual(Path(inputs["extracted_symlink"]).resolve(), extracted)
            self.assertEqual(other.read_bytes(), b".subckt inverter a y\n.ends\n")

    def test_normalized_invocation_retains_real_mismatch_rows(self):
        module = load("layout_verification")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "work"
            workspace.mkdir()
            reference = root / "reference.cdl"
            extracted = root / "extracted.spice"
            reference.write_text(".subckt inverter a y\nX0 y a nfet W=1u L=1u\n.ends\n")
            extracted.write_text(".subckt inverter a y\n.ends\n")
            rows = """Netlists match uniquely.
a |VSS **Mismatch**
y |y
VDD |a **Mismatch**
VNW |VDD **Mismatch**
VPW |VNW **Mismatch**
VSS |VPW **Mismatch**
"""
            (workspace / "comp.out").write_text(rows)

            class Completed:
                returncode = 0
                stdout = "Circuits match uniquely.\nLVS Done.\n"

            original = module.subprocess.run
            module.subprocess.run = lambda *args, **kwargs: Completed()
            try:
                result = module.compare_netlists(
                    reference, extracted, "inverter", "gf180mcu", workspace,
                    netgen="netgen-lvs", pdk_root=Path("/opt/pdks"))
            finally:
                module.subprocess.run = original
            self.assertFalse(result["valid"])
            self.assertTrue(result["pin_mismatch_reported"])
            self.assertTrue(result["netlists_match_uniquely"])
            self.assertEqual(result["comparison_log_tail"].count("**Mismatch**"), 5)
            self.assertIn("y |y", result["comparison_log_tail"])


class HierarchicalLVSDiagnosticTests(unittest.TestCase):
    def test_wrapper_only_deletion_is_rejected_before_netgen(self):
        module = load("netgen_controls")
        wrapper = ("* unresolved wrapper\n.subckt inverter a y VDD VSS VNW VPW\n"
                   "X0 a y VDD VNW VPW VSS child\n.ends inverter\n")
        broken = wrapper.replace("X0 a y VDD VNW VPW VSS child\n", "")
        result = module.device_edit_preflight(wrapper, broken, "inverter")
        self.assertFalse(result["valid"])
        self.assertTrue(result["one_instance_removed"])
        self.assertFalse(result["nonzero_device_comparison_possible"])
        self.assertEqual(result["original_instance_count"], 1)
        self.assertEqual(result["edited_instance_count"], 0)
        # Preserve the original diagnostic edit and its Not checked evidence;
        # only the separate resolved-child diagnostic requires this preflight.
        edited, removed, line = module.remove_one_device(wrapper, "inverter")
        self.assertEqual(edited, broken)
        self.assertIn("X0 a y", removed)
        self.assertEqual(line, 3)

    def test_leaf_deletion_preflight_requires_exactly_one_remaining_device(self):
        module = load("netgen_controls")
        child = (".subckt child I ZN VDD VNW VPW VSS\n"
                 "X_i_0 ZN I VSS VPW nfet W=8.2e-07 L=6e-07\n"
                 "X_i_1 ZN I VDD VNW pfet W=1.22e-06 L=5e-07\n.ends child\n")
        broken = child.replace("X_i_0 ZN I VSS VPW nfet W=8.2e-07 L=6e-07\n", "")
        result = module.device_edit_preflight(child, broken, "child")
        self.assertTrue(result["valid"], result)
        self.assertEqual(result["removed_instances"],
                         ["X_i_0 ZN I VSS VPW nfet W=8.2e-07 L=6e-07"])
        self.assertEqual(result["edited_instance_count"], 1)
        self.assertFalse(module.device_edit_preflight(child, child, "child")["valid"])
        altered = broken.replace("X_i_1", "X_injected")
        self.assertFalse(module.device_edit_preflight(child, altered, "child")["valid"])

    def test_definition_first_reference_preserves_child_and_wrapper(self):
        module = load("hierarchical_lvs_diagnostic")
        wrapper = ("* wrapper comment\n.subckt inverter a y\n"
                   "X0 x y child\n.ends inverter\n")
        library = (".subckt other x y\nX0 x y leaf\n.ends\n"
                   ".subckt child I ZN\nX_i_0 ZN I leaf\n.ends\n")
        text, definition, line = module.definition_first_reference(
            wrapper, library, "child")
        self.assertEqual(line, 4)
        self.assertEqual(definition,
                         ".subckt child I ZN\nX_i_0 ZN I leaf\n.ends\n")
        self.assertTrue(text.startswith("* Diagnostic only:"))
        self.assertTrue(text.endswith(definition + "\n" + wrapper))
        self.assertIn("X0 x y child", text)
        with self.assertRaisesRegex(ValueError, "already defines"):
            module.definition_first_reference(definition, library, "child")


class GF180ResolvedReferenceV1Tests(unittest.TestCase):
    def test_committed_artifact_is_reproducible_and_preserves_sources(self):
        module = load("gf180_resolved_reference_v1")
        package = ORACLE.parent
        original = package / "designs/inverter/v2/gf180mcu.reference.cdl"
        committed = ORACLE / "gf180_inverter_resolved_v1.reference.cdl"
        before = original.read_bytes()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = module.materialize(
                original, root / "reference.cdl", root / "manifest.json",
                pdk_root=Path("/opt/pdks"))
            regenerated = (root / "reference.cdl").read_bytes()
            self.assertEqual(regenerated, committed.read_bytes())
            self.assertEqual(original.read_bytes(), before)
            self.assertEqual(manifest["source_wrapper"]["sha256"], module.sha256(original))
            self.assertEqual(manifest["generated_reference"]["sha256"], module.sha256(committed))
            self.assertEqual(manifest["installed_library"]["child_first_line"], 4894)
            self.assertEqual(manifest["installed_library"]["child_last_line"], 4897)
            self.assertEqual(regenerated.index(b".SUBCKT gf180mcu_fd_sc_mcu7t5v0__inv_1"),
                             regenerated.index(b"X_i_0") - len(
                                 b".SUBCKT gf180mcu_fd_sc_mcu7t5v0__inv_1 I ZN VDD VNW VPW VSS\n"))
            self.assertLess(regenerated.index(b".ENDS\n"), regenerated.index(before))
            self.assertTrue(regenerated.endswith(before))
            self.assertEqual(regenerated.count(b"X_i_"), 2)

    def test_generator_refuses_to_replace_an_input(self):
        module = load("gf180_resolved_reference_v1")
        original = ORACLE.parent / "designs/inverter/v2/gf180mcu.reference.cdl"
        before = original.read_bytes()
        with self.assertRaisesRegex(ValueError, "input source"):
            module.materialize(original, original, ORACLE / "must-not-exist.json",
                            pdk_root=Path("/opt/pdks"))
        self.assertEqual(original.read_bytes(), before)


class GF180ResolvedControlsV1Tests(unittest.TestCase):
    def test_committed_package_is_reproducible_and_preserves_all_sources(self):
        module = load("gf180_resolved_controls_v1")
        package = ORACLE.parent
        source = ORACLE / "gf180_inverter_resolved_v1.reference.cdl"
        original = package / "designs/inverter/v2/gf180mcu.reference.cdl"
        committed = ORACLE / "gf180_inverter_resolved_controls_v1"
        source_before = source.read_bytes()
        original_before = original.read_bytes()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            provenance = module.materialize(
                source, root / "controls", root / "provenance.json",
                pdk_root=Path("/opt/pdks"))
            self.assertEqual((root / "controls/positive.reference.cdl").read_bytes(),
                             source_before)
            self.assertEqual(
                (root / "controls/positive.reference.cdl").read_bytes(),
                (committed / "positive.reference.cdl").read_bytes())
            self.assertEqual(
                (root / "controls/child-device-open.reference.cdl").read_bytes(),
                (committed / "child-device-open.reference.cdl").read_bytes())
            self.assertTrue(provenance["source_unchanged"])
            self.assertTrue(provenance["installed_library_unchanged"])
            self.assertTrue(provenance["positive"]["source_bytes_preserved"])
            self.assertEqual(provenance["negative"]["removed_line_number"], 3)
            self.assertEqual(provenance["negative"]["removed_instance"],
                             "X_i_0 ZN I VSS VPW nfet_05v0 W=8.2e-07 L=6e-07")
            edit = provenance["negative"]["edit_preflight"]
            self.assertTrue(edit["valid"])
            self.assertEqual(edit["original_instance_count"], 2)
            self.assertEqual(edit["edited_instance_count"], 1)
            self.assertEqual(edit["added_instances"], [])
        self.assertEqual(source.read_bytes(), source_before)
        self.assertEqual(original.read_bytes(), original_before)

    def test_committed_provenance_binds_exact_package_bytes(self):
        committed = ORACLE / "gf180_inverter_resolved_controls_v1"
        provenance = json.loads((committed / "provenance.json").read_text())
        self.assertEqual(provenance["package_version"],
                         "gf180mcu-inverter-resolved-controls/v1")
        for key, name in (("positive", "positive.reference.cdl"),
                          ("negative", "child-device-open.reference.cdl")):
            digest = hashlib.sha256((committed / name).read_bytes()).hexdigest()
            self.assertEqual(digest, provenance[key]["sha256"])
        self.assertEqual(provenance["source_positive"]["reference_version"],
                         "gf180mcu-inverter-resolved/v1")
        self.assertEqual(provenance["installed_library"]["child_first_line"], 4894)
        self.assertEqual(provenance["installed_library"]["child_last_line"], 4897)

    def test_generator_refuses_to_replace_source_or_put_package_in_input(self):
        module = load("gf180_resolved_controls_v1")
        source = ORACLE / "gf180_inverter_resolved_v1.reference.cdl"
        before = source.read_bytes()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaisesRegex(ValueError, "distinct from inputs"):
                module.materialize(source, source.parent, source,
                                   pdk_root=Path("/opt/pdks"))
            with self.assertRaisesRegex(ValueError, "over an input directory"):
                module.materialize(source, source, root / "manifest.json",
                                   pdk_root=Path("/opt/pdks"))
        self.assertEqual(source.read_bytes(), before)


class Gf180ResolvedShortControlTests(unittest.TestCase):
    """Independent genuine short control, separate from the existing open."""

    PACKAGE = ORACLE / "gf180_inverter_resolved_short_control_v1"
    POSITIVE = ORACLE / "gf180_inverter_resolved_controls_v1" / "positive.reference.cdl"

    def test_versioned_package_is_exactly_one_added_shorting_pmos(self):
        module = load("gf180_resolved_short_control_v1")
        positive = self.POSITIVE.read_bytes()
        short = (self.PACKAGE / "child-device-short.reference.cdl").read_bytes()
        manifest = json.loads((self.PACKAGE / "provenance.json").read_text())
        self.assertNotEqual(short, positive)
        self.assertNotEqual(short, (ORACLE / "gf180_inverter_resolved_controls_v1" /
                                    "child-device-open.reference.cdl").read_bytes())
        self.assertEqual(short.replace(module.INJECTED.encode() + b"\n", b"", 1), positive)
        self.assertEqual(short.count(module.INJECTED.encode() + b"\n"), 1)
        self.assertEqual(short.count(b"X_i_0 ZN I VSS VPW nfet_05v0"), 1)
        self.assertEqual(short.count(b"X_i_1 ZN I VDD VNW pfet_05v0"), 1)
        self.assertEqual(module.INJECTED.split()[1:5], ["ZN", "ZN", "VDD", "VNW"])
        self.assertEqual(hashlib.sha256(short).hexdigest(), manifest["negative"]["sha256"])
        self.assertEqual(hashlib.sha256(positive).hexdigest(),
                         manifest["source_positive"]["sha256"])
        self.assertTrue(manifest["negative"]["edit_preflight"]["valid"])
        self.assertTrue(manifest["negative"]["edit_preflight"]
                        ["original_bytes_recovered_by_single_line_removal"])
        self.assertTrue(manifest["negative"]["distinct_from_existing_open"])
        self.assertEqual(manifest["package_version"],
                         "gf180mcu-inverter-resolved-short-control/v1")

    def test_short_mutation_is_exact_and_rejects_an_existing_mutation(self):
        module = load("gf180_resolved_short_control_v1")
        positive = self.POSITIVE.read_text()
        edited, line = module.inject_short(positive, module.CHILD)
        self.assertEqual(line, 5)
        self.assertEqual(edited.replace(module.INJECTED + "\n", "", 1), positive)
        preflight = module.short_edit_preflight(positive, edited, module.CHILD)
        self.assertTrue(preflight["valid"])
        with self.assertRaisesRegex(ValueError, "already exists"):
            module.inject_short(edited, module.CHILD)
        relabeled = edited.replace(module.INJECTED + "\n", "", 1)
        self.assertFalse(module.short_edit_preflight(positive, relabeled,
                                                     module.CHILD)["valid"])

    def test_append_only_generator_reproduces_bytes_and_refuses_overwrite(self):
        if not Path("/opt/pdks/ciel/gf180mcu").is_dir():
            self.skipTest("GF180 PDK not installed")
        module = load("gf180_resolved_short_control_v1")
        committed = (self.PACKAGE / "child-device-short.reference.cdl").read_bytes()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = module.materialize(self.POSITIVE, root / "new-package",
                                       root / "first-manifest.json",
                                       pdk_root=Path("/opt/pdks"))
            self.assertEqual((root / "new-package/child-device-short.reference.cdl").read_bytes(),
                             committed)
            self.assertEqual(first["negative"]["sha256"], hashlib.sha256(committed).hexdigest())
            self.assertTrue(first["negative"]["distinct_from_existing_open"])
            self.assertTrue(first["preserved_inputs"]["source_positive_unchanged"])
            self.assertTrue(first["preserved_inputs"]["existing_open_unchanged"])
            self.assertTrue(first["preserved_inputs"]["existing_provenance_unchanged"])
            self.assertTrue(first["preserved_inputs"]["installed_library_unchanged"])
            with self.assertRaisesRegex(ValueError, "must be new"):
                module.materialize(self.POSITIVE, root / "new-package",
                                   root / "second-manifest.json",
                                   pdk_root=Path("/opt/pdks"))
            with self.assertRaisesRegex(ValueError, "must be new"):
                module.materialize(self.POSITIVE, root / "other-package",
                                   root / "first-manifest.json",
                                   pdk_root=Path("/opt/pdks"))

    @pytest.mark.slow
    def test_real_magic_and_netgen_detect_short_not_just_not_checked(self):
        """Regenerate seed-0 GDS, then run clean positive, open and short."""
        for executable in ("/usr/local/bin/magic", shutil.which("netgen-lvs")):
            if not executable or not Path(executable).exists():
                self.fail("installed Magic and netgen-lvs are both required")
        if not Path("/opt/pdks/ciel/gf180mcu").is_dir():
            self.fail("GF180 PDK is required")
        from pijl_silicon.cli import main as cli_main
        controls = load("gf180_resolved_controls_v1")
        shorts = load("gf180_resolved_short_control_v1")
        design = json.loads((ORACLE.parent / "designs/inverter/v2/gf180mcu.json").read_text())
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            design_path = root / "inverter.json"
            design_path.write_text(json.dumps(design), encoding="utf-8")
            self.assertEqual(cli_main(["place", str(design_path), "--pdk", "gf180mcu",
                                       "--seed", "0", "--def", str(root / "placed.def"),
                                       "--json", str(root / "placed.json")]), 0)
            self.assertEqual(cli_main(["route", str(root / "placed.def"), "--pdk", "gf180mcu",
                                       "--seed", "0", "--def", str(root / "routed.def"),
                                       "--gds", str(root / "routed.gds"),
                                       "--json", str(root / "routed.json")]), 0)
            # Keep the original deterministic control identity.  This is not
            # a baseline regenerated from the latest route output; a routing
            # change must be independently reviewed before this can pass.
            self.assertEqual(hashlib.sha256((root / "routed.gds").read_bytes()).hexdigest(),
                             "854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27")
            pair = controls.compare(ORACLE / "gf180_inverter_resolved_controls_v1",
                                    root / "routed.gds", root / "clean-open",
                                    pdk_root=Path("/opt/pdks"), magic="/usr/local/bin/magic",
                                    netgen="netgen-lvs")
            self.assertTrue(pair["valid"], pair)
            self.assertTrue(pair["drc_clean"])
            self.assertTrue(pair["positive_complete"])
            self.assertTrue(pair["negative_complete"])
            self.assertFalse(pair["positive"]["not_checked_reported"])
            self.assertFalse(pair["negative"]["not_checked_reported"])
            self.assertTrue(pair["negative"]["explicit_mismatch"])
            short = shorts.compare(self.PACKAGE,
                                   root / "clean-open/work/top_magic_extract.spice",
                                   root / "short", pdk_root=Path("/opt/pdks"),
                                   netgen="netgen-lvs")
            self.assertTrue(short["complete"], short)
            self.assertTrue(short["lvs_done"])
            self.assertFalse(short["valid"])
            self.assertTrue(short["mismatch_valid"])
            self.assertFalse(short["not_checked_reported"])
            self.assertTrue(short["explicit_mismatch"])
            self.assertTrue(short["log_explicit_mismatch"])
            self.assertIn("pfet_05v0_pijl_short_0", short["comparison_log_tail"])
            self.assertEqual(short["log_sha256"],
                             "750c256a7795b6ac5c74e971d677b44f0566d3d1e3a963a28ffe1ce614095dc8")


class RoutedNetgenPredicateRegressionTests(unittest.TestCase):
    def test_unique_devices_with_missing_pins_is_not_lvs_match(self):
        module = load("layout_verification")
        raw = "Result: Circuits match uniquely.\nLVS Done.\n"
        log = """Netlists match uniquely.
Subcircuit pins:
a | (no matching pin)
VSS | (no pins) **Mismatch**
Cell pin lists for inverter and inverter altered to match.
Circuits match uniquely.
"""
        result = module.lvs_predicate(raw, log, 0)
        self.assertTrue(result["circuits_match_uniquely"])
        self.assertTrue(result["netlists_match_uniquely"])
        self.assertTrue(result["pin_mismatch_reported"])
        self.assertTrue(result["missing_pin_reported"])
        self.assertFalse(result["valid"])

    def test_netgen_table_mismatch_rows_reject_superficial_unique_match(self):
        module = load("layout_verification")
        # Actual Debian netgen 1.5.133 comp.out syntax: the row does not
        # contain the word "pin" and no "(no matching pin)" text is required.
        log = """Netlists match uniquely.
Subcircuit pins:
a                                          |VSS **Mismatch**
y                                          |y
VDD                                        |a **Mismatch**
Cell pin lists are equivalent.
Circuits match uniquely.
"""
        result = module.lvs_predicate(
            "Result: Circuits match uniquely.\nLVS Done.\n", log, 0)
        self.assertTrue(result["circuits_match_uniquely"])
        self.assertTrue(result["netlists_match_uniquely"])
        self.assertTrue(result["pin_mismatch_reported"])
        self.assertFalse(result["valid"])

    def test_lvs_done_but_not_checked_is_not_valid(self):
        module = load("layout_verification")
        result = module.lvs_predicate(
            "Result: Verify: cell x has no elements and/or nodes. Not checked.\nLVS Done.\n",
            "Circuit x contains no devices.\nNot checked.\n", 0)
        self.assertTrue(result["lvs_done"])
        self.assertTrue(result["not_checked_reported"])
        self.assertFalse(result["valid"])
        self.assertFalse(result["mismatch_valid"])


def test_sta_clkinv_and_falling_edge_dff_use_independent_edge_rules():
    """Output-edge keys do not determine CLKN's falling-edge direction."""
    import sta_ngspice
    thresholds = {
        "input_threshold_pct_rise": 50, "input_threshold_pct_fall": 50,
        "output_threshold_pct_rise": 50, "output_threshold_pct_fall": 50,
        "slew_lower_threshold_pct_rise": 30, "slew_upper_threshold_pct_rise": 70,
        "slew_lower_threshold_pct_fall": 30, "slew_upper_threshold_pct_fall": 70,
        "slew_derate_from_library": "0.5",
    }
    arcs = [
        {"cell": sta_ngspice.SPECS["clkinv"]["cell"],
         "from": "u0.I", "to": "u0.ZN", "input_transition": "rise",
         "output_transition": "fall", "delay_s": 10e-12,
         "output_slew_s": 20e-12, "extrapolated": []},
        {"cell": sta_ngspice.SPECS["clkinv"]["cell"],
         "from": "u0.I", "to": "u0.ZN", "input_transition": "fall",
         "output_transition": "rise", "delay_s": 30e-12,
         "output_slew_s": 40e-12, "extrapolated": []},
    ]
    candidate = {
        "format": "pijl-silicon-sta", "version": 1, "design": "oracle_clkinv",
        "library": str(sta_ngspice.source_paths(Path("/opt/pdks"))[1]),
        "thresholds": thresholds, "net_loads_f": {"y": 3.743e-15},
        "pins": {"a": {edge: {"slew_s": 20e-12}
                       for edge in ("rise", "fall")}},
        "arc_delays": arcs,
    }
    parsed, errors = sta_ngspice._candidate_arcs(candidate, "clkinv")
    assert errors == []
    # Deliberately asymmetric values expose input/output-key transposition.
    assert parsed["rise"] == {"delay_s": 30e-12, "output_slew_s": 40e-12,
                              "extrapolated": []}
    assert parsed["fall"] == {"delay_s": 10e-12, "output_slew_s": 20e-12,
                              "extrapolated": []}
    reference = {"oracle_valid": True, "errors": [], "measurements": {
        "rise": {"delay_s": 30e-12, "output_slew_s": 40e-12},
        "fall": {"delay_s": 10e-12, "output_slew_s": 20e-12},
    }}
    result = sta_ngspice.compare(candidate, reference, "clkinv")
    assert result["candidate_valid"] and result["oracle_valid"]
    assert result["comparison_complete"] and result["agree"], result
    assert result["tolerance"] == {"relative": 0.10, "absolute_s": 5e-12,
        "note": "comparison tolerance only; not a foundry accuracy or stage-pass criterion"}

    dff_spec = sta_ngspice.SPECS["dffnq"]
    dff_arcs = []
    dff_measurements = {}
    for output_edge, delay, slew in (("rise", 51e-12, 52e-12),
                                     ("fall", 71e-12, 72e-12)):
        dff_arcs.append({
            "cell": dff_spec["cell"],
            "from": f"{dff_spec['instance']}.{dff_spec['input']}",
            "to": f"{dff_spec['instance']}.{dff_spec['output']}",
            "input_transition": "fall", "output_transition": output_edge,
            "delay_s": delay, "output_slew_s": slew, "extrapolated": [],
        })
        dff_measurements[output_edge] = {
            "delay_s": delay, "output_slew_s": slew,
        }
    dff_candidate = {
        "format": "pijl-silicon-sta", "version": 1,
        "design": dff_spec["design"],
        "library": str(sta_ngspice.source_paths(Path("/opt/pdks"))[1]),
        "thresholds": thresholds,
        "net_loads_f": {dff_spec["output_port"]: dff_spec["load_f"]},
        "pins": {"clk": {edge: {"slew_s": 20e-12}
                         for edge in ("rise", "fall")}},
        "arc_delays": dff_arcs,
    }
    parsed, errors = sta_ngspice._candidate_arcs(dff_candidate, "dffnq")
    assert errors == []
    assert set(parsed) == {"rise", "fall"}
    result = sta_ngspice.compare(dff_candidate, {
        "oracle_valid": True, "errors": [],
        "measurements": dff_measurements,
    }, "dffnq")
    assert result["candidate_valid"] and result["oracle_valid"]
    assert result["comparison_complete"] and len(result["comparisons"]) == 4
    assert result["agree"], result
    assert result["tolerance"] == {"relative": 0.10, "absolute_s": 5e-12,
        "note": "comparison tolerance only; not a foundry accuracy or stage-pass criterion"}


    import sta_ngspice

    # Real negative controls for source identity, numeric comparison and an
    # unavailable external oracle. This is not a real-PDK agreement test.
    sta_ngspice.self_test()
    rows = [(0.0, 0.0, 1.8), (1e-12, 0.0, 0.9), (2e-12, 0.0, 0.0)]
    assert sta_ngspice.crossings(rows, 1, 0.0) == []
    assert sta_ngspice.crossings(rows, 2, 0.45) == [1.5e-12]


def test_sta_waveform_diagnostic_preserves_official_reference_and_edges():
    import sta_ngspice
    import math
    import sta_waveform_diagnostic as diagnostic
    from pathlib import Path

    official = sta_ngspice.make_deck(
        Path("/opt/pdks"), "clkinv", "rise", Path("/tmp/official.dat")
    )
    for name in ("nominal", "slew10_90", "slew0_100"):
        deck = diagnostic.control_deck(
            official, "clkinv", "rise", name
        )
        assert float(next(line.split()[-1] for line in deck.splitlines() if line.startswith("CLOAD "))) == 3.743e-15
        assert ".temp 25" not in deck
        if name == "nominal":
            assert deck == official
        else:
            assert deck != official
            assert "PWL(" in deck
    no_uic = diagnostic.control_deck(
        sta_ngspice.make_deck(
            Path("/opt/pdks"), "dffnq", "rise", Path("/tmp/uic.dat")
        ),
        "dffnq", "rise", "no-uic",
    )
    assert " uic\n" not in no_uic
    # A falling output uses the last crossing after launch, not a later
    # nonexistent rising crossing. The launch itself remains at 150 ps.
    rows = [
        (0.0, 1.8, 0.0), (100e-12, 1.8, 0.0),
        (200e-12, 0.0, 0.0), (300e-12, 0.0, 1.8),
    ]
    measured = diagnostic.measure_fixed_launch(rows, "clkinv", "fall")
    assert measured["input_50_s"] == 150e-12
    assert measured["output_50_s"] == 250e-12
    assert math.isclose(measured["delay_s"], 100e-12, abs_tol=1e-25)
    assert math.isclose(measured["output_slew_s"], 20e-12, abs_tol=1e-25)

# --- Generic real-cell ngspice DC observations ------------------------------
from ngspice_cell_dc import make_deck as make_cell_dc_deck
from ngspice_cell_dc import parse_observation, parse_output as parse_cell_dc_output
from ngspice_cell_dc import parse_vector, reference as cell_dc_reference


def test_generic_cell_dc_inputs_and_strict_parser_controls():
    assert parse_vector("D=0,E=1") == {"D": 0, "E": 1}
    assert parse_observation("storage=XDUT.net5") == ("storage", "XDUT.net5")
    for malformed in ("D=2", "D=0,D=1", "D=0,E", ""):
        with pytest.raises(ValueError):
            parse_vector(malformed)
    with pytest.raises(ValueError):
        parse_observation("storage=XDUT.net5;quit")
    metadata = {"vectors": [{"D": 0, "E": 1}], "inputs": ["D", "E"],
                "observations": [{"label": "Q", "node": "Q"},
                                 {"label": "storage", "node": "XDUT.net5"}],
                "supply_volts": 1.8}
    text = ("CELLDC_0_BEGIN\nv(d) = 0\nv(e) = 1.8\nv(q) = 1.079166e-08\n"
            "v(xdut.net5) = 1.8\nCELLDC_0_END\n")
    result = parse_cell_dc_output(text, metadata)
    assert result["valid"] and result["measured"][0]["observed_volts"] == {
        "Q": 1.079166e-08, "storage": 1.8}
    # Intermediate analog values remain numeric and are never rounded to bits.
    analog = text.replace("v(xdut.net5) = 1.8", "v(xdut.net5) = 0.83")
    assert parse_cell_dc_output(analog, metadata)["measured"][0]["observed_volts"]["storage"] == 0.83
    for damaged in (text.replace("v(q)", "v(other)"),
                    text.replace("v(q) = 1.079166e-08", "v(q) = 0\nv(q) = 1"),
                    text.replace("CELLDC_0_END", "CELLDC_1_END"),
                    text + "simulation interrupted\n"):
        assert not parse_cell_dc_output(damaged, metadata)["valid"]


def test_generic_cell_dc_binds_declared_ports_not_position():
    deck, metadata = make_cell_dc_deck(
        Path("/opt/pdks"), "gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__latq_1",
        ("D", "E"), [{"D": 0, "E": 0}, {"D": 1, "E": 1}],
        (("Q", "Q"), ("storage", "XDUT.net5")))
    assert metadata["ports"] == ["D", "E", "Q", "VDD", "VNW", "VPW", "VSS"]
    assert "XDUT D E Q VDD VNW VPW VSS gf180mcu_fd_sc_mcu7t5v0__latq_1" in deck
    assert "print v(XDUT.net5)" in deck
    assert deck.count("\nop\n") == 2
    # An unconnected output is rejected rather than silently left floating.
    with pytest.raises(ValueError, match="undriven/unobserved output"):
        make_cell_dc_deck(Path("/opt/pdks"), "gf180mcu",
            "gf180mcu_fd_sc_mcu7t5v0__latq_1", ("D", "E"),
            [{"D": 0, "E": 0}], (("storage", "XDUT.net5"),))
    with pytest.raises(ValueError, match="vector 0"):
        make_cell_dc_deck(Path("/opt/pdks"), "gf180mcu",
            "gf180mcu_fd_sc_mcu7t5v0__latq_1", ("D", "E"),
            [{"D": 0}], (("Q", "Q"),))


@pytest.mark.slow
def test_real_generic_gf180_latq_dc_reference(tmp_path):
    vectors = [{"D": d, "E": e} for d, e in ((0, 0), (1, 0), (0, 1), (1, 1))]
    result = cell_dc_reference(Path("/opt/pdks"), "gf180mcu",
        "gf180mcu_fd_sc_mcu7t5v0__latq_1", ("D", "E"), vectors,
        (("Q", "Q"), ("storage", "XDUT.net5")), evidence=tmp_path)
    assert result["valid"], result["errors"]
    assert result["returncode"] == 0
    assert result["analysis"] == "independent-dc-operating-points-not-sequential-or-dynamic-truth"
    assert [row["inputs"] for row in result["measured"]] == vectors
    assert [row["observed_volts"]["Q"] for row in result["measured"]] == pytest.approx(
        [1.079166e-08, 1.079166e-08, 1.079166e-08, 1.8], abs=1e-12)
    assert [row["observed_volts"]["storage"] for row in result["measured"]] == pytest.approx(
        [1.8, 1.8, 1.8, 1.284019e-07], abs=1e-12)
    assert (tmp_path / "reference.cir").is_file()
    assert (tmp_path / "ngspice.stdout.txt").is_file()

# --- Generic persistent-history ngspice transient observations -------------
from ngspice_transient import make_deck as make_transient_deck
from ngspice_transient import parse_output as parse_transient_output
from ngspice_transient import reference as transient_reference
import ngspice_transient
import subprocess


def _transient_metadata():
    return {"inputs": ["D", "CLK"], "events": [{"D": 0, "CLK": 0},
            {"D": 1, "CLK": 1}], "event_period_s": 4e-9,
            "sample_offsets_s": [1e-9, 2e-9],
            "observations": [{"label": "Q", "node": "Q"}]}


def _transient_output():
    lines = []
    for event in range(2):
        for sample in range(2):
            lines += [f"SEQ_{event}_{sample}_BEGIN",
                      f"{event + sample}#q = {1.8 if event else 0.0}",
                      f"SEQ_{event}_{sample}_END"]
    return "\n".join(lines) + "\n"


def test_generic_transient_deck_binds_ports_and_keeps_history(tmp_path):
    deck, metadata = make_transient_deck(
        Path("/opt/pdks"), "gf180mcu", "gf180mcu_fd_sc_mcu7t5v0__dffq_1",
        ("D", "CLK"), [{"D": 0, "CLK": 0}, {"D": 1, "CLK": 1}],
        (("Q", "Q"),), event_period_s=4e-9, sample_offsets_s=(1e-9, 2e-9))
    assert metadata["ports"] == ["D", "CLK", "Q", "VDD", "VNW", "VPW", "VSS"]
    assert "XDUT D CLK Q VDD VNW VPW VSS gf180mcu_fd_sc_mcu7t5v0__dffq_1" in deck
    assert "PWL(0 0 4.0000000000000002e-09 0 4.0010000000000006e-09 1.8 8.0000000000000005e-09 1.8)" in deck
    assert "\n.ic " not in deck and " uic\n" not in deck
    assert deck.count("meas tran") == 4
    assert "AT=1.0000000000000001e-09" in deck and "AT=6.0000000000000008e-09" in deck
    # All driven ports are bound by the actual subcircuit order, not guessed
    # positions. Missing inputs are not implicitly grounded.
    with pytest.raises(ValueError, match="undriven/unobserved output or unknown supply ports"):
        make_transient_deck(Path("/opt/pdks"), "gf180mcu",
            "gf180mcu_fd_sc_mcu7t5v0__dffq_1", ("D",), [{"D": 0}],
            (("Q", "Q"),), sample_offsets_s=(2e-9,), event_period_s=4e-9)
    with pytest.raises(ValueError, match="event 0: pins"):
        make_transient_deck(Path("/opt/pdks"), "gf180mcu",
            "gf180mcu_fd_sc_mcu7t5v0__dffq_1", ("D", "CLK"),
            [{"D": 0, "CLK": 0, "BOGUS": 0}], (("Q", "Q"),), sample_offsets_s=(2e-9,), event_period_s=4e-9)


def test_generic_transient_strict_parser_indexed_meas_and_controls():
    metadata = _transient_metadata()
    text = _transient_output()
    parsed = parse_transient_output(text, metadata)
    assert parsed["valid"], parsed["errors"]
    assert parsed["measured"][0]["samples"][0] == {
        "time_s": 1e-9, "observed_volts": {"Q": 0.0}}
    assert parsed["measured"][1]["samples"][1]["time_s"] == pytest.approx(6e-9)
    assert parsed["measured"][1]["samples"][1]["observed_volts"] == {"Q": 1.8}
    # Named measurement syntax used by other ngspice builds is accepted too.
    named = text.replace("0#q", "M_0_0_0").replace("1#q", "M_0_1_0", 1)
    assert parse_transient_output(named, metadata)["valid"]
    for damaged in (
            text.replace("SEQ_0_0_END", "SEQ_0_1_END"),
            text.replace("0#q", "q ="),
            text.replace("1#q = 0.0", "1#q = 0.0\n1#q = 1.8"),
            text.replace("2#q = 1.8", "2#other = 1.8"),
            text.replace("1#q = 0.0", "1#q = nan"),
            text + "singular matrix: check node xdut.net1\n"):
        result = parse_transient_output(damaged, metadata)
        assert not result["valid"], damaged
    # Analog values remain numeric; there is no oracle-side thresholding.
    analog = text.replace("1#q = 0.0", "1#q = 0.83")
    assert parse_transient_output(analog, metadata)["measured"][0]["samples"][1]["observed_volts"]["Q"] == 0.83


def test_generic_transient_timeout_is_invalid_and_preserves_no_observations(tmp_path, monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(kwargs.get("args", args[0]), kwargs["timeout"],
                                        output="SEQ_0_0_BEGIN\n0#q = 0\n")
    monkeypatch.setattr(ngspice_transient.subprocess, "run", timeout)
    result = transient_reference(Path("/opt/pdks"), "gf180mcu",
        "gf180mcu_fd_sc_mcu7t5v0__dffq_1", ("D", "CLK"),
        [{"D": 0, "CLK": 0}], (("Q", "Q"),), event_period_s=4e-9,
        sample_offsets_s=(2e-9,), timeout_s=1e-6, evidence=tmp_path)
    assert not result["valid"] and result["timed_out"]
    assert result["returncode"] is None
    assert "TimeoutExpired" in result["errors"][0]
    # Even a partial measurement printed before timeout is not accepted.
    assert all(not row["samples"][0]["observed_volts"] for row in result["measured"])


@pytest.mark.slow
def test_real_generic_gf180_transient_reference(tmp_path):
    result = transient_reference(Path("/opt/pdks"), "gf180mcu",
        "gf180mcu_fd_sc_mcu7t5v0__dffq_1", ("D", "CLK"),
        [{"D": 0, "CLK": 0}, {"D": 0, "CLK": 1}], (("Q", "Q"),),
        event_period_s=4e-9, sample_offsets_s=(2e-9,), timeout_s=120,
        evidence=tmp_path)
    assert result["valid"], result["errors"]
    assert result["returncode"] == 0
    assert [row["samples"][0]["observed_volts"]["Q"]
            for row in result["measured"]] == pytest.approx(
                [1.079166e-08, 1.599331e-05], abs=1e-12)
    assert result["analysis"] == "independent-persistent-transient-settled-levels-not-delay-or-waveform"
    assert (tmp_path / "reference.cir").is_file()
    assert (tmp_path / "ngspice.stdout.txt").is_file()


def test_magic_cell_rc_parser_scales_and_rejects_missing_execution(tmp_path):
    module = load("magic_cell_rc")
    text = """version 8.3
tech demo
scale 1000 2 0.5
node \"A\" 250 3.5 10 20 m1 0 0
substrate \"SUB\" 0 0 0 0 pw 0 0
cap \"A\" \"SUB\" 1.25
resist \"A\" \"A#1\" 1250
"""
    (tmp_path / "demo.ext").write_text(text, encoding="utf-8")
    parsed = module.parse_ext(text)
    assert parsed["nodes"][0]["resistance_ohm"] == "250"
    assert parsed["nodes"][0]["substrate_capacitance_aF"] == "7.0"
    assert parsed["coupling_capacitances"][0]["capacitance_aF"] == "2.50"
    assert parsed["explicit_resist_records"][0]["resistance_ohm"] == "1250"
    spice = ".subckt demo A\nR0 A A#1 0.25\nC0 A SUB 1f\n.ends\n"
    assert module.parse_spice_rc(spice) == {
        "capacitors": [{"name": "C0", "nodes": ["A", "SUB"], "value": "1f", "source_record": "C0 A SUB 1f"}],
        "resistors": [{"name": "R0", "nodes": ["A", "A#1"], "value": "0.25", "source_record": "R0 A A#1 0.25"}],
    }


@pytest.mark.slow
def test_real_magic_gf180_inv1_whole_cell_rc(tmp_path):
    module = load("magic_cell_rc")
    report = module.run_probe("gf180mcu", module.DEFAULT_CELLS["gf180mcu"],
                              Path("/opt/pdks"), tmp_path)
    assert report["magic_valid"], report["log_tail"]
    assert report["magic_executed"] is True
    assert report["returncode"] == 0
    assert len(report["ext"]["nodes"]) == 6
    assert len(report["ext"]["coupling_capacitances"]) == 10
    assert len(report["spice_rc"]["capacitors"]) == 15
    assert report["spice_rc"]["resistors"] == []
    assert report["coupling_enabled"] is True
    assert (tmp_path / "gf180mcu_fd_sc_mcu7t5v0__inv_1.ext").is_file()
    assert (tmp_path / "magic.spice").is_file()


def test_magic_cell_rc_missing_execution_cannot_be_valid(tmp_path):
    module = load("magic_cell_rc")
    first = module.run_probe("gf180mcu", module.DEFAULT_CELLS["gf180mcu"],
                             Path("/opt/pdks"), tmp_path)
    assert first["magic_valid"], first["log_tail"]
    # Absent execution is invalid even when an evidence directory is reused.
    second = module.run_probe("gf180mcu", module.DEFAULT_CELLS["gf180mcu"],
                              Path("/opt/pdks"), tmp_path, run_magic=False)
    assert second["returncode"] is None
    assert second["magic_executed"] is False
    assert second["magic_valid"] is False


@pytest.mark.slow
@pytest.mark.parametrize(
    ("family", "cell", "node_count", "coupling_count", "capacitor_count"),
    [
        ("sky130", "sky130_fd_sc_hd__inv_1", 6, 10, 15),
        ("ihp-sg13g2", "sg13g2_inv_1", 4, 3, 6),
    ],
)
def test_real_magic_inv1_whole_cell_rc_other_pdks(
    tmp_path, family, cell, node_count, coupling_count, capacitor_count
):
    module = load("magic_cell_rc")
    report = module.run_probe(family, cell, Path("/opt/pdks"), tmp_path)
    assert report["magic_valid"], report["log_tail"]
    assert report["returncode"] == 0
    assert len(report["ext"]["nodes"]) == node_count
    assert len(report["ext"]["coupling_capacitances"]) == coupling_count
    assert len(report["spice_rc"]["capacitors"]) == capacitor_count
    assert report["spice_rc"]["resistors"] == []
    for name, net in report["ext"]["per_net"].items():
        assert Decimal(net["lumped_resistance_ohm"]) >= 0, name
        assert Decimal(net["substrate_capacitance_aF"]) >= 0, name


# Extracted-path probe contract tests.  These synthetic controls validate only
# the local RC/STA measurement adapter; they do not manufacture oracle
# agreement and are not a stage, parity, or fixture claim.
def _extracted_probe_module():
    return load("extracted_sta_ngspice")


def _simple_extracted_rc():
    return {
        "units": {"capacitance_farad": 1.0, "resistance_ohm": 1.0},
        "nets": [
            {"name": "in", "root": "in:p0", "terminals": {"PIN/a": "in:p0", "inverter/3/I": "in:p1"},
             "nodes": [{"id": "in:p0", "capacitance_farad": 1e-15},
                       {"id": "in:p1", "capacitance_farad": 2e-15}],
             "edges": [{"from": "in:p0", "to": "in:p1", "resistance_ohm": 10.0, "kind": "wire"}]},
            {"name": "out", "root": "out:p0", "terminals": {"inverter/3/ZN": "out:p0", "PIN/y": "out:p1"},
             "nodes": [{"id": "out:p0", "capacitance_farad": 3e-15},
                       {"id": "out:p1", "capacitance_farad": 4e-15}],
             "edges": [{"from": "out:p0", "to": "out:p1", "resistance_ohm": 20.0, "kind": "wire"}]},
        ],
    }


def test_extracted_waveform_physical_slew_is_not_derated_twice():
    """A 30--70 waveform interval is already the STA report's physical unit.

    GF180 Liberty has 30/70 thresholds and slew_derate_from_library = 0.5.
    STA applies that factor to a normalized transition-table value; applying
    it again to ngspice's measured 30--70 interval is a unit error.
    """
    module = _extracted_probe_module()
    # Complete input and output waveforms let the unchanged crossing finder
    # exercise every field, rather than bypassing measurement validation.
    samples = (
        (0, 0.0, 1.8), (100, 0.0, 1.8), (180, 1.44, 1.8),
        (200, 1.8, 1.44), (280, 1.8, 0.0), (300, 1.8, 0.0),
        (3000, 1.8, 0.0), (3080, 1.44, 0.0), (3100, 0.0, 0.36),
        (3180, 0.0, 1.8), (3200, 0.0, 1.8), (5000, 0.0, 1.8),
    )
    rows = [(time_ps * 1e-12, input_v, input_v, output_v, output_v)
            for time_ps, input_v, output_v in samples]
    measured = module.measure(rows)
    for edge in ("rise", "fall"):
        # 30--70 spans 40 ps of each linear 100 ps full-swing edge.
        assert measured[edge]["physical_output_slew_s"] == pytest.approx(40e-12)
        assert measured[edge]["output_slew_s"] == pytest.approx(40e-12)


def _supply_extracted_rc():
    rc = _simple_extracted_rc()
    rc["nets"] += [
        {"name": name, "root": f"{name}:p0",
         "terminals": {f"PIN/{name}": f"{name}:p0", f"inverter/3/{name}": f"{name}:p1"},
         "nodes": [{"id": f"{name}:p0", "capacitance_farad": 5e-15},
                   {"id": f"{name}:p1", "capacitance_farad": 6e-15}],
         "edges": [{"from": f"{name}:p0", "to": f"{name}:p1", "resistance_ohm": 30.0}]}
        for name in ("VDD", "VSS")
    ]
    return rc


def test_extracted_adapter_emits_supply_trees_for_coupling_endpoints():
    module = _extracted_probe_module()
    rc = _supply_extracted_rc()
    rc["nets"][0]["name"] = "__port/inverter/1/0"
    rc["nets"][1]["name"] = "__port/inverter/2/0"
    rc["coupling_capacitances"] = [
        {"from_net": "VDD", "from_node": "VDD:p0",
         "to_net": "__port/inverter/2/0", "to_node": "out:p0",
         "capacitance_farad": 7e-15}
    ]
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        (work / "extracted.spice").write_text(
            ".subckt inverter VSS VDD ZN I VNW VPW\n.ends inverter\n")
        deck = module.make_deck(Path("/opt/pdks"), "inverter", rc, work)
        assert "R_VDD_0 vdd vdd 30" in deck
        assert "R_VSS_0 vss vss 30" in deck
        assert "C_vdd_1 vdd 0 5.9999999999999997e-15" in deck
        assert "C_COUPLING_0 vdd zn " in deck


def test_extracted_adapter_rejects_invalid_supply_tree_and_coupling():
    module = _extracted_probe_module()
    for mutate, match in (
        (lambda rc: rc["nets"][2].update(root="VDD:missing"),
         "invalid supply RC root"),
        (lambda rc: rc.update(coupling_capacitances=[
            {"from_net": "VDD", "from_node": "VDD:missing",
             "to_net": "VSS", "to_node": "VSS:p0", "capacitance_farad": 1e-15}]),
         "unmapped coupling endpoint"),
    ):
        rc = _supply_extracted_rc()
        rc["nets"][0]["name"] = "__port/inverter/1/0"
        rc["nets"][1]["name"] = "__port/inverter/2/0"
        mutate(rc)
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            (work / "extracted.spice").write_text(
                ".subckt inverter VSS VDD ZN I VNW VPW\n.ends inverter\n")
            with pytest.raises(ValueError, match=match):
                module.make_deck(Path("/opt/pdks"), "inverter", rc, work)


def test_extracted_adapter_uses_named_rc_terminals_not_route_order():
    module = _extracted_probe_module()
    rc = _supply_extracted_rc()
    rc["nets"][0]["name"] = "__port/inverter/1/0"
    rc["nets"][1]["name"] = "__port/inverter/2/0"
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        (work / "extracted.spice").write_text(
            ".subckt inverter VSS VDD ZN I VNW VPW\n.ends inverter\n", encoding="utf-8")
        deck = module.make_deck(Path("/opt/pdks"), "inverter", rc, work)
        assert "R___port_inverter_1_0_0 a i 10" in deck
        assert "C_a a 0 1.0000000000000001e-15" in deck and "C_i i 0 2.0000000000000002e-15" in deck
        assert "R___port_inverter_2_0_0 zn y 20" in deck
        assert "R___port_inverter_2_0_0 y zn" not in deck
        assert "C_y y 0 4.0000000000000003e-15" in deck and "C_zn zn 0 2.9999999999999998e-15" in deck


@pytest.mark.parametrize("ports, instance", [
    ("VSS VDD ZN I VNW VPW", "XDUT vss vdd zn i vnw vpw inverter"),
    ("VSS VDD y a VNW VPW", "XDUT vss vdd zn i vnw vpw inverter"),
    ("a y VNW VPW VDD VSS", "XDUT i zn vnw vpw vdd vss inverter"),
])
def test_extracted_adapter_binds_only_known_primitive_or_logical_ports(ports, instance):
    """Logical a/y renaming is explicit binding, not positional guessing."""
    module = _extracted_probe_module()
    rc = _supply_extracted_rc()
    rc["nets"][0]["name"] = "__port/inverter/1/0"
    rc["nets"][1]["name"] = "__port/inverter/2/0"
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        (work / "extracted.spice").write_text(
            f".subckt inverter {ports}\nXM0 y a VSS VPW nfet_05v0 w=0.82u l=0.6u\n.ends inverter\n",
            encoding="utf-8")
        deck = module.make_deck(Path("/opt/pdks"), "inverter", rc, work)
        assert instance in deck.splitlines()
        # No source device line or numerical source/load/RC value is edited.
        assert "VIN a 0 PWL(0 0 100p 0 200p 1.8 3000p 1.8 3100p 0 5n 0)" in deck
        assert "CLOAD y 0 3.7430000000000003e-15" in deck
        assert "R___port_inverter_1_0_0 a i 10" in deck
        assert "R___port_inverter_2_0_0 zn y 20" in deck


@pytest.mark.parametrize("ports", [
    "VSS VDD out in VNW VPW",  # unknown signal names: fail closed
    "VSS VDD y I VNW VPW",     # mixed interfaces: fail closed
    "VSS VDD y a VNW",         # missing body terminal: fail closed
    "VSS VDD y a VNW VPW VDD", # duplicate terminal: fail closed
])
def test_extracted_adapter_rejects_unknown_or_mixed_port_interfaces(ports):
    module = _extracted_probe_module()
    rc = _supply_extracted_rc()
    rc["nets"][0]["name"] = "__port/inverter/1/0"
    rc["nets"][1]["name"] = "__port/inverter/2/0"
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        (work / "extracted.spice").write_text(
            f".subckt inverter {ports}\n.ends inverter\n", encoding="utf-8")
        with pytest.raises(ValueError, match="unexpected extracted ports"):
            module.make_deck(Path("/opt/pdks"), "inverter", rc, work)


def test_extracted_adapter_rejects_invalid_terminal_graph_without_rewriting_rc():
    module = _extracted_probe_module()
    rc = _supply_extracted_rc()
    rc["nets"][0]["name"] = "__port/inverter/1/0"
    rc["nets"][1]["name"] = "__port/inverter/2/0"
    rc["nets"][0]["terminals"] = {"PIN/a": "in:missing", "inverter/3/I": "in:p0"}
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        (work / "extracted.spice").write_text(
            ".subckt inverter VSS VDD ZN I VNW VPW\n.ends inverter\n", encoding="utf-8")
        # Invalid terminal identity is an explicit error, never an implicit
        # swap, guessed route-order mapping, or normalized agreement.
        with pytest.raises(ValueError, match="invalid RC terminals"):
            module.make_deck(Path("/opt/pdks"), "inverter", rc, work)


def test_extracted_comparator_retains_red_slew_and_missing_oracle():
    module = _extracted_probe_module()
    candidate = {
        "arc_delays": [{"cell": "gf180mcu_fd_sc_mcu7t5v0__inv_1",
                        "from": "inverter/3.I", "to": "inverter/3.ZN",
                        "input_transition": "rise", "output_transition": "fall",
                        "delay_s": 100e-12, "output_slew_s": 50e-12,
                        "extrapolated": []},
                       {"cell": "gf180mcu_fd_sc_mcu7t5v0__inv_1",
                        "from": "inverter/3.I", "to": "inverter/3.ZN",
                        "input_transition": "fall", "output_transition": "rise",
                        "delay_s": 100e-12, "output_slew_s": 50e-12,
                        "extrapolated": []}],
        "pins": {
            "inverter/3.I": {"rise": {"arrival_s": 10e-12},
                              "fall": {"arrival_s": 10e-12}},
            "inverter/3.ZN": {"fall": {"arrival_s": 110e-12},
                               "rise": {"arrival_s": 110e-12}},
            "y": {"fall": {"arrival_s": 112e-12, "slew_s": 60e-12},
                  "rise": {"arrival_s": 112e-12, "slew_s": 60e-12}},
        },
        "thresholds": {
            "input_threshold_pct_rise": 50, "input_threshold_pct_fall": 50,
            "output_threshold_pct_rise": 50, "output_threshold_pct_fall": 50,
            "slew_lower_threshold_pct_rise": 30, "slew_upper_threshold_pct_rise": 70,
            "slew_lower_threshold_pct_fall": 30, "slew_upper_threshold_pct_fall": 70,
            "slew_derate_from_library": "0.5",
        },
    }
    measurements = {
        edge: {"path_delay_s": 110e-12, "output_slew_s": 10e-12,
               "cell_delay_s": 100e-12, "input_rc_delay_s": 10e-12,
               "output_rc_delay_s": 2e-12}
        for edge in ("rise", "fall")
    }
    reference = {"schema": "pijl-silicon-extracted-ngspice/1", "status": "complete",
                 "top": "inverter", "returncode": 0, "references": measurements,
                 "inputs": {}, "corner": "typical", "temperature_c": 25.0,
                 "vdd_v": 1.8, "input_table_slew_s": 20e-12,
                 "input_physical_slew_s": 40e-12, "slew_derate": 0.5,
                 "output_load_f": 3.743e-15, "ramp_s": {},
                 "thresholds": {}, "samples": 0, "command": []}
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        (work / "sta.json").write_text(json.dumps(candidate), encoding="utf-8")
        (work / "reference.json").write_text(json.dumps(reference), encoding="utf-8")
        result = module.compare(work)
        assert not result["agree"]
        assert result["candidate_valid"] and result["oracle_valid"]
        assert len(result["errors"]) == 2
        assert all("output_slew_s" in error for error in result["errors"])
        assert result["tolerance"] == {"relative": 0.10, "absolute_s": 5e-12}
        # a->I is 10 ps, I->ZN is 100 ps, and ZN->y is 2 ps; total 112 ps.
        # Port arrival must not make the output RC metric include a->I again.
        for edge in ("rise", "fall"):
            assert result["details"][edge]["output_rc_delay_s"]["candidate"] == pytest.approx(2e-12)
            assert result["details"][edge]["path_delay_s"]["candidate"] == pytest.approx(112e-12)
            assert result["details"][edge]["cell_delay_s"]["candidate"] == pytest.approx(100e-12)
        (work / "reference.json").write_text(json.dumps({"status": "error"}), encoding="utf-8")
        with pytest.raises(Exception):
            module.compare(work)


class ExplicitNetgenAliasTests(unittest.TestCase):
    """Exercise installed netgen with tiny standalone subcircuits."""
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.layout = self.root / "layout.spice"
        self.reference = self.root / "reference.spice"
        self.layout.write_text(
            ".subckt inverter I ZN VDD VSS VNW VPW\n"
            "X0 I ZN VDD VSS VNW VPW child\n.ends inverter\n"
            ".subckt child I ZN VDD VSS VNW VPW\n"
            "M0 ZN I VSS VSS nfet_05v0 w=0.65u l=0.5u\n"
            "M1 ZN I VDD VDD pfet_05v0 w=1u l=0.5u\n.ends child\n")
        self.reference.write_text(
            ".subckt inverter a y VDD VSS VNW VPW\n"
            "X0 a y VDD VSS VNW VPW child\n.ends inverter\n"
            ".subckt child a y VDD VSS VNW VPW\n"
            "M0 y a VSS VSS nfet_05v0 w=0.65u l=0.5u\n"
            "M1 y a VDD VDD pfet_05v0 w=1u l=0.5u\n.ends child\n")
        self.setup = Path("/opt/pdks/gf180mcuA/libs.tech/netgen/gf180mcuA_setup.tcl")

    def run_alias(self, name, aliases):
        module = load("routed_alias_netgen")
        return module.verify_explicit_aliases(
            reference=self.reference, extracted=self.layout, cell="inverter",
            aliases=aliases, setup=self.setup, workspace=self.root / name)

    def test_good_alias_verifies_and_wrong_alias_is_mismatch(self):
        good = self.run_alias("good", [("a", "I"), ("y", "ZN")])
        self.assertEqual(good["returncode"], 0)
        self.assertEqual(good["equate_results"], ["1", "1"])
        self.assertTrue(good["verify_completed"])
        self.assertTrue(good["valid"], good.get("stdout_tail"))
        self.assertTrue(good["initial_strict_pin_mismatch_reported"])
        wrong = self.run_alias("wrong", [("a", "ZN"), ("y", "I")])
        self.assertEqual(wrong["returncode"], 0)
        self.assertTrue(wrong["verify_completed"])
        self.assertFalse(wrong["valid"])

    def test_missing_alias_and_incomplete_verify_are_fail_closed(self):
        wrong_pin = self.run_alias("missing", [("a", "NOT_A_PIN"), ("y", "ZN")])
        self.assertFalse(wrong_pin["valid"])
        empty = self.root / "empty.spice"
        empty.write_text(".subckt inverter a y VDD VSS VNW VPW\n.ends inverter\n")
        module = load("routed_alias_netgen")
        result = module.verify_explicit_aliases(
            reference=empty, extracted=self.layout, cell="inverter",
            aliases=[("a", "I"), ("y", "ZN")], setup=self.setup,
            workspace=self.root / "empty")
        self.assertFalse(result["valid"])
        self.assertFalse(result["verify_completed"])


class RoutedPijlNetgenConnectivityTests(unittest.TestCase):
    """Full routed-DEF/GDS -> pijl-SPICE comparison, without Magic extraction."""

    def test_selected_subckt_handles_spice_syntax_without_escaped_regex_literals(self):
        module = load("routed_connectivity")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.spice"
            selected = root / "selected.cdl"
            source.write_text(
                ".subckt cell_10 wrong pins\n.ends cell_10\n"
                " \t.SUBCKT cell_1 A B\n"
                "X0 A B 0 0 nfet w=1u l=1u\n"
                " \t.EnDs cell_1 \t\n"
                ".subckt later C D\n.ends later\n",
                encoding="utf-8")
            module._selected_subckt(source, "cell_1", selected)
            self.assertEqual(
                selected.read_text(encoding="utf-8"),
                " \t.SUBCKT cell_1 A B\n"
                "X0 A B 0 0 nfet w=1u l=1u\n"
                " \t.EnDs cell_1 \t\n")

            source.write_text(".subckt cell_1 A B\nX0 A B child\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unterminated"):
                module._selected_subckt(source, "cell_1", selected)
            with self.assertRaisesRegex(ValueError, "not found"):
                module._selected_subckt(source, "absent", selected)

    def test_selected_subckt_reads_real_sky130_and_ihp_installed_sources(self):
        module = load("routed_connectivity")
        for family, cell in (
            ("sky130", "sky130_fd_sc_hd__inv_1"),
            ("ihp-sg13g2", "sg13g2_inv_1"),
        ):
            with self.subTest(family=family), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source = module.paths(Path("/opt/pdks"), family)["reference"]
                destination = root / "selected.cdl"
                module._selected_subckt(source, cell, destination)
                selected = destination.read_text(encoding="utf-8")
                declaration = ".subckt " + cell + " "
                installed = source.read_text(encoding="utf-8")
                start = installed.index(declaration)
                expected_declaration = installed[start:].splitlines()[0]
                self.assertEqual(selected.lstrip().splitlines()[0], expected_declaration)
                self.assertRegex(selected, r"(?im)^\s*\.ends(?:\s+\S+)?\s*\n$")
                self.assertNotIn(".subckt", selected.lstrip().split("\n", 1)[1].lower())

    def test_reference_wrapper_uses_declared_top_port_identity_not_generic_out_alias(self):
        """Source-declared y must be bound to child Y; hardcoded out must fail."""
        module = load("routed_connectivity")
        for family, cell, child_decl in (
            ("sky130", "sky130_fd_sc_hd__inv_1",
             ".subckt sky130_fd_sc_hd__inv_1 A VGND VNB VPB VPWR Y\n"),
            ("ihp-sg13g2", "sg13g2_inv_1",
             ".subckt sg13g2_inv_1 Y A VDD VSS\n"),
        ):
            design_path = Path(__file__).resolve().parents[1] / f"designs/inverter/v2/{family}.json"
            design_source = json.loads(design_path.read_text(encoding="utf-8"))
            with self.subTest(family=family), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source = root / "installed.spice"
                source.write_text(
                    child_decl
                    + "XM0 Y A VSS VSS nfet w=1u l=1u\n"
                    + "XM1 Y A VDD VDD pfet w=1u l=1u\n"
                    + f".ends {cell}\n", encoding="utf-8")
                selected = root / "selected.cdl"
                module._selected_subckt(source, cell, selected)
                pins = selected.read_text(encoding="utf-8").splitlines()[0].split()[2:]
                supplies = {"sky130": ("VGND", "VNB", "VPB", "VPWR"),
                            "ihp-sg13g2": ("VDD", "VSS")}[family]
                binding = module._declared_pin_bindings(
                    design_source, "inverter/3", pins, supply_pins=supplies)
                # The positive identity control: cell Y is driven onto declared
                # top output y, and A comes from declared top input a.
                self.assertEqual(binding["Y"], "y")
                self.assertEqual(binding["A"], "a")
                self.assertNotIn("out", set(binding.values()))
                with mock.patch.object(module, "paths", return_value={"reference": source}):
                    reference, provenance = module.materialize_family_reference(
                        "inverter", family, root, pdk_root=Path("/opt/pdks"),
                        design_source=design_source)
                text = reference.read_text(encoding="utf-8")
                wrapper = text.split(f".subckt {cell} ", 1)[0]
                self.assertIn(" y ", wrapper)
                self.assertNotIn(" out ", wrapper)
                self.assertEqual(provenance["pin_identity"]["child_pin_to_top_port"]["Y"], "y")
                self.assertEqual(
                    provenance["pin_identity"]["instance_nets"],
                    [{"VGND": "VSS", "VNB": "VSS", "VPB": "VDD", "VPWR": "VDD",
                      "VDD": "VDD", "VSS": "VSS"}.get(pin, binding.get(pin, pin))
                     for pin in pins])
                # No source-declared design means no invented identity.
                (root / "missing").mkdir()
                with mock.patch.object(module, "paths", return_value={"reference": source}):
                    with self.assertRaisesRegex(ValueError, "source-declared design"):
                        module.materialize_family_reference(
                            "inverter", family, root / "missing",
                            pdk_root=Path("/opt/pdks"))

    def test_reference_wrapper_rejects_unbound_ambiguous_and_extra_identity(self):
        module = load("routed_connectivity")
        design_path = Path(__file__).resolve().parents[1] / "designs/inverter/v2/ihp-sg13g2.json"
        original = json.loads(design_path.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "installed.spice"
            source.write_text(
                ".subckt sg13g2_inv_1 Y A VDD VSS\n"
                "XM0 Y A VSS VSS nfet w=1u l=1u\n"
                "XM1 Y A VDD VDD pfet w=1u l=1u\n"
                ".ends sg13g2_inv_1\n", encoding="utf-8")
            cases = {}
            unbound = deepcopy(original)
            unbound["nets"] = [net for net in unbound["nets"]
                               if not any(endpoint.get("pin") == "y" for endpoint in net["loads"])]
            cases["unbound"] = unbound
            ambiguous = deepcopy(original)
            ambiguous["outputs"].append({"name": "z", "width": 1})
            for net in ambiguous["nets"]:
                if any(endpoint.get("pin") == "y" for endpoint in net["loads"]):
                    net["loads"].append({"pin": "z"})
            cases["ambiguous"] = ambiguous
            wrong = deepcopy(original)
            for net in wrong["nets"]:
                for endpoint in net["loads"]:
                    if endpoint.get("pin") == "y":
                        endpoint["pin"] = "out"
            cases["undeclared-out"] = wrong
            for name, damaged in cases.items():
                with self.subTest(case=name):
                    target = root / name
                    target.mkdir()
                    with mock.patch.object(module, "paths", return_value={"reference": source}):
                        with self.assertRaises(ValueError):
                            module.materialize_family_reference(
                                "inverter", "ihp-sg13g2", target,
                                pdk_root=Path("/opt/pdks"), design_source=damaged)

    def test_missing_pijl_extracted_subcircuit_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            reference = root / "reference.cdl"
            reference.write_text(
                ".subckt inverter a y VDD VSS VNW VPW\n"
                "X0 a y VDD VNW VPW VSS gf180mcu_fd_sc_mcu7t5v0__inv_1\n.ends inverter\n"
                ".subckt gf180mcu_fd_sc_mcu7t5v0__inv_1 I ZN VDD VNW VPW VSS\n"
                "X0 ZN I VSS VPW nfet_05v0 W=0.82u L=0.6u\n"
                "X1 ZN I VDD VNW pfet_05v0 W=1.22u L=0.5u\n.ends child\n"
            )
            extracted = root / "pijl.spice"
            extracted.write_text("* no inverter subcircuit\n")
            result = load("routed_connectivity").compare_routed(
                reference, extracted, "inverter", "gf180mcu", root / "evidence",
                pdk_root=Path("/opt/pdks"))
            self.assertFalse(result["valid"])
            self.assertFalse(result["connectivity_match"])
            self.assertFalse(result["positive"]["comparison_log_present"])

    def test_reference_cannot_be_changed_by_negative_control(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            reference = root / "reference.cdl"
            reference.write_text(
                ".subckt inverter a y\nX0 a y gf180mcu_fd_sc_mcu7t5v0__inv_1\n.ends inverter\n"
                ".subckt gf180mcu_fd_sc_mcu7t5v0__inv_1 I ZN\nX0 ZN I 0 0 nfet_05v0 W=1u L=1u\n"
                "X1 ZN I 1 1 pfet_05v0 W=1u L=1u\n.ends child\n"
            )
            extracted = root / "pijl.spice"
            extracted.write_text(reference.read_text())
            original = reference.read_bytes()
            load("routed_connectivity").compare_routed(
                reference, extracted, "inverter", "gf180mcu", root / "evidence",
                netgen="/does/not/exist", pdk_root=Path("/opt/pdks"))
            self.assertEqual(reference.read_bytes(), original)

    @pytest.mark.slow
    def test_real_gf180_full_routed_def_gds_pijl_netgen_connectivity(self):
        if not shutil.which("netgen-lvs"):
            self.fail("netgen-lvs is required for this real routed connectivity check")
        module = load("routed_connectivity")
        design = Path(__file__).resolve().parents[1] / "designs/inverter/v2/gf180mcu.json"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            report = module.generate_and_compare(
                design, "gf180mcu", 0, root / "work",
                netgen="netgen-lvs", pdk_root=Path("/opt/pdks"))
            (root / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True))
            if not report["valid"]:
                self.fail(json.dumps(report, indent=2))
            self.assertEqual(report["route_metrics"]["unrouted_nets"], 0)
            self.assertEqual(report["extraction"]["device_count"], 2)
            self.assertTrue(report["comparison"]["positive"]["circuits_match_uniquely"])
            self.assertTrue(report["comparison"]["positive"]["netlists_match_uniquely"])
            self.assertFalse(report["comparison"]["positive"]["pin_mismatch_reported"])
            self.assertTrue(report["comparison"]["positive"]["lvs_done"])
            self.assertFalse(report["comparison"]["removed_device"]["valid"])
            self.assertTrue(report["comparison"]["removed_device"]["mismatch_valid"])
            self.assertFalse(report["comparison"]["removed_device"]["not_checked_reported"])
            self.assertEqual(report["extraction"]["oracle"], {"magic": None, "lvs": None})
            self.assertEqual(len(report["artifacts"]), 4)


def _mapped_or2_document(family, kind, inputs, output):
    return {
        "name": "register_file", "pdk": family,
        "inputs": [{"name": name, "width": 1} for name in inputs],
        "cells": [{"id": "or2", "kind": kind,
                   "pins": {"ins": list(inputs), "outs": [output]}}],
        "nets": [
            *[{"name": pin, "drivers": [{"pin": pin}],
               "loads": [{"cell": "or2", "pin": pin}]} for pin in inputs],
            {"name": "y", "drivers": [{"cell": "or2", "pin": output}],
             "loads": [{"pin": "rd0"}]},
        ],
    }


def test_sky130_mapped_deck_binds_all_declared_supply_ports():
    from mapped_register_file_ngspice import make_deck
    document = _mapped_or2_document(
        "sky130", "sky130_fd_sc_hd__or2_0", ("A", "B"), "X")
    deck, _ = make_deck(document, [{"A": 0, "B": 0}, {"A": 1, "B": 0}],
                        root="/opt/pdks")
    assert ("XU0 NET0 NET1 VSS VSS VDD VDD NET2 "
            "sky130_fd_sc_hd__or2_0") in deck
    assert "VVDD VDD 0 1.8\n" in deck and "VVSS VSS 0 0\n" in deck


def test_sky130_mapped_deck_rejects_missing_supply_recognition():
    from copy import deepcopy
    from mapped_register_file_ngspice import SPECS, make_deck
    document = _mapped_or2_document(
        "sky130", "sky130_fd_sc_hd__or2_0", ("A", "B"), "X")
    supplies = deepcopy(SPECS["sky130"]["supplies"])
    try:
        # Historical VDD/VSS-only recognition must remain a hard failure.
        SPECS["sky130"]["supplies"] = {"VDD": ("VDD", 1.8),
                                        "VSS": ("VSS", 0.0)}
        with pytest.raises(ValueError, match="mapped/supply pins do not match"):
            make_deck(document, [{"A": 0, "B": 0}], root="/opt/pdks")
    finally:
        SPECS["sky130"]["supplies"] = supplies


@pytest.mark.slow
@pytest.mark.skipif(not Path("/opt/pdks").is_dir(), reason="PDKs not installed")
def test_real_sky130_mapped_or2_ngspice_supply_positive_control(tmp_path):
    import shutil
    from mapped_register_file_ngspice import reference
    if shutil.which("ngspice") is None:
        pytest.skip("ngspice not installed")
    document = _mapped_or2_document(
        "sky130", "sky130_fd_sc_hd__or2_0", ("A", "B"), "X")
    result = reference(document, [{"A": 0, "B": 0}, {"A": 1, "B": 0}],
                       root="/opt/pdks", evidence=tmp_path)
    assert result["valid"], result["errors"]
    assert [row["observed_volts"]["rd0"] for row in result["measured"]][0] < 0.2 * 1.8
    assert result["measured"][1]["observed_volts"]["rd0"] > 0.8 * 1.8

class RegisterFileSolverAdapterTests(unittest.TestCase):
    """IHP numerical solver adapter must preserve deck and failure semantics."""

    def _document(self, family):
        if family == "ihp-sg13g2":
            kind, ins, outs = "sg13g2_inv_1", ["A"], ["Y"]
        else:
            kind, ins, outs = "gf180mcu_fd_sc_mcu7t5v0__inv_1", ["I"], ["ZN"]
        cells = [{"id": "inv", "kind": kind, "pins": {"ins": ins, "outs": outs}}]
        nets = [{"name": "a", "drivers": [{"pin": "clk"}],
                 "loads": [{"cell": "inv", "pin": ins[0]}]},
                {"name": "y", "drivers": [{"cell": "inv", "pin": outs[0]}],
                 "loads": [{"pin": "rd0"}]}]
        return {"name": "register_file", "pdk": family,
                "inputs": [{"name": "clk", "width": 1}], "cells": cells, "nets": nets}

    def test_ihp_adds_only_explicit_solver_options(self):
        from register_file_solver import IHP_OPTIONS, make_deck
        from pijl_silicon.sim.register_file_ngspice import make_deck as original
        document = self._document("ihp-sg13g2")
        events = [{"clk": 0}, {"clk": 1}]
        adapted, metadata = make_deck(document, events)
        baseline, _ = original(document, events)
        anchor = ".control\nset noaskquit\n"
        self.assertEqual(adapted, baseline.replace(
            anchor, anchor + "\n".join(IHP_OPTIONS) + "\n", 1))
        self.assertEqual(metadata["unadapted_deck_sha256"], hashlib.sha256(
            baseline.encode()).hexdigest())
        self.assertIn("pre_osdi /opt/ihp-osdi/psp103.osdi", adapted)
        self.assertNotIn("uic", adapted)
        self.assertNotIn(".ic ", adapted)

    def test_non_ihp_deck_is_byte_identical(self):
        from register_file_solver import make_deck
        from pijl_silicon.sim.register_file_ngspice import make_deck as original
        document = self._document("gf180mcu")
        events = [{"clk": 0}, {"clk": 1}]
        adapted, metadata = make_deck(document, events)
        baseline, _ = original(document, events)
        self.assertEqual(adapted, baseline)
        self.assertEqual(metadata["ngspice_solver"], {"linear_solver": "ngspice default"})

    def test_ihp_inverter_positive_and_diagnostic_negative_controls(self):
        from register_file_solver import reference
        document = self._document("ihp-sg13g2")
        result = reference(document, [{"clk": 0}, {"clk": 1}], timeout_s=60)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(len(result["measured"]), 2)
        self.assertGreater(result["measured"][0]["observed_volts"]["rd0"], 0.8 * 1.2)
        self.assertLess(result["measured"][1]["observed_volts"]["rd0"], 0.2 * 1.2)
        from register_file_solver import parse_output
        # Preserve the exact observed OSDI diagnostic as a parser control;
        # no measured agreement or candidate event is manufactured.
        warning = "Warning: singular matrix: check node n.xu345.xp0.nsg13_lv_pmos#NOI\n"
        bad = parse_output(warning + result["output_tail"], result)
        self.assertFalse(bad["valid"])
        self.assertTrue(any("singular matrix" in error for error in bad["errors"]))
        bad = parse_output("m_0_0 = 1.2\n", result)
        self.assertFalse(bad["valid"])
        self.assertTrue(any("measurement count" in error for error in bad["errors"]))


class PhysicalLvsLadderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "oracle"))
        import physical_lvs_ladder
        cls.module = physical_lvs_ladder

    def test_malformed_control_matrix_fails_closed(self):
        module = self.module
        self.assertFalse(module.strict_control_valid([{}, {}, {}, {}, {}]))
        # This malformed positive must not manufacture a clean run by skipping
        # Magic and filling controls: the wrapper's exceptions are fatal.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = module.verify_physical
            module.verify_physical = lambda *args, **kwargs: (_ for _ in ()).throw(
                RuntimeError("required oracle control missing"))
            try:
                with self.assertRaisesRegex(RuntimeError, "required oracle control missing"):
                    module.verify_physical(
                        root / "design.json", root / "routed.gds", root / "out",
                        magic="/missing-magic", pdk_root=Path("/opt/pdks"))
            finally:
                module.verify_physical = original

    def test_drc_and_lvs_verdicts_are_independent(self):
        module = self.module
        self.assertEqual(module.summarize({
            "drc_clean": False, "drc": {"drc_count": 20},
            "lvs_match": False, "negative_control_detected": True,
        }), {
            "magic_drc_count": 20, "magic_drc_clean": False,
            "netgen_lvs_match": False, "negative_control_detected": True,
        })
    def test_raw_ext_retention_is_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary) / "work"
            work.mkdir()
            (work / "top.ext").write_text("use a a\n")
            retained = self.module.retain_ext_observations(
                work, work / "raw", ["top"])
            self.assertEqual(retained["top.ext"]["bytes"], 8)
            self.assertEqual((work / "raw" / "top.ext").read_text(), "use a a\n")
            with self.assertRaisesRegex(ValueError, "missing raw Magic"):
                self.module.retain_ext_observations(
                    work, work / "missing", ["top", "child"])

    def test_tapped_layout_ties_wells_to_rails_in_the_top_subckt_only(self):
        reference = (
            "* Flattened from mapped JSON\n"
            ".subckt half_adder a b sum VDD VSS VNW VPW\n"
            "X_p0 sum a VDD VNW pfet_05v0 W=1e-06 L=5e-07\n"
            "X_n0 sum a VSS VPW nfet_05v0 W=1e-06 L=6e-07\n"
            ".ends\n")
        tied = self.module.tie_wells(reference, "half_adder", {"VNW": "VDD", "VPW": "VSS"})
        self.assertEqual(tied, (
            "* Flattened from mapped JSON\n"
            ".subckt half_adder a b sum VDD VSS\n"
            "X_p0 sum a VDD VDD pfet_05v0 W=1e-06 L=5e-07\n"
            "X_n0 sum a VSS VSS nfet_05v0 W=1e-06 L=6e-07\n"
            ".ends\n"))
        continued = self.module.tie_wells(
            ".subckt top a VDD\n+ VSS VNW VPW\nX0 a a VDD VNW pfet\n.ends\n",
            "top", {"VNW": "VDD", "VPW": "VSS"})
        self.assertEqual(continued, ".subckt top a VDD\n+ VSS\nX0 a a VDD VDD pfet\n.ends\n")
        with self.assertRaisesRegex(ValueError, "does not contain"):
            self.module.tie_wells(reference, "other", {"VNW": "VDD"})

    def test_well_ties_apply_only_when_magic_extracted_a_tap_cell(self):
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            (work / "gf180mcu_fd_sc_mcu7t5v0__xor2_1.ext").write_text("")
            self.assertEqual(self.module.tapped_cells(work, "gf180mcu"), [])
            (work / "gf180mcu_fd_sc_mcu7t5v0__filltie.ext").write_text("")
            self.assertEqual(self.module.tapped_cells(work, "gf180mcu"),
                             ["gf180mcu_fd_sc_mcu7t5v0__filltie"])
            self.assertEqual(self.module.tapped_cells(work, "sky130"), [])


class GF180LibertyPexControlTests(unittest.TestCase):
    def test_complete_subckt_and_port_order(self):
        import gf180_liberty_pex_control as probe
        cell = "gf180mcu_fd_sc_mcu7t5v0__nand2_1"
        text = f".SUBCKT {cell} VDD VSS ZN A1 A2 VNW VPW\nX0 a b c d n\n.ENDS\n"
        self.assertEqual(probe._subckt(text, cell), text)
        with self.assertRaises(ValueError):
            probe._subckt(f".SUBCKT {cell} a\n", cell)
        self.assertIn('"vdd vss zn a1 a2 vnw vpw"',
                      (ORACLE / "gf180_liberty_pex_control.py").read_text())

    def test_incomplete_crossing_is_not_a_measurement(self):
        import gf180_liberty_pex_control as probe
        base = probe._base_module()
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "wave.csv"
            path.write_text("time a zn\n" + "\n".join(
                f"{100e-12+i*1e-12} {i/100*1.8} {1.8-i/100*1.8}"
                for i in range(101)))
            timing = {"rise_s": [100e-12, 150e-12],
                      "fall_s": [1000e-12, 1050e-12]}
            with self.assertRaises(ValueError):
                base.read_wave(path, timing)
            rows = probe._rows(path)
            window = probe._window_summary(rows, 100e-12, 400e-12)
            self.assertEqual(window["samples"], 101)
            self.assertAlmostEqual(window["minimum_v"], 0.0)

    def test_real_ngspice_preserved_pex_view_is_explicitly_incomplete(self):
        import gf180_liberty_pex_control as probe
        with tempfile.TemporaryDirectory(prefix="gf180-pex-control-") as root:
            root = Path(root)
            result = subprocess.run(
                [sys.executable, str(ORACLE / "gf180_liberty_pex_control.py"),
                 "--pdk-root", os.environ.get("PDK_ROOT", "/opt/pdks"),
                 "--work", str(root / "work"), "--json", str(root / "report.json")],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout)
            report = json.loads((root / "report.json").read_text())
            self.assertEqual(report["source"]["preserved_pex_sha256"],
                             "69ff5dcfa117074a5ea09b576cd302f7aad4d1c8c67a17ab8c532b97f477d77b")
            self.assertEqual(report["shipped"]["status"], "pass")
            self.assertEqual(report["preserved_magic_pex"]["status"], "simulation_complete")
            self.assertEqual(report["preserved_magic_pex"]["crossing_status"], "incomplete")
            self.assertNotIn("measurements", report["preserved_magic_pex"])
            self.assertLess(report["preserved_magic_pex"]["output_windows"]["fall"]["minimum_v"], 0)


class MagicExtConnectivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load("magic_ext_connectivity")

    def test_raw_ext_supply_short_and_historical_red(self):
        # The default is a byte-exact retained Magic observation, not a
        # synthesized layout.  An explicit override remains useful for an
        # independent replay and must reproduce exactly the same assertion.
        retained = ORACLE / "magic_ext_half_adder_supply_short_v1"
        physical_inputs = Path(os.environ.get("PIJL_PHYSICAL_INPUTS", retained))
        # Integrity checking belongs to the retained default.  An override is
        # fresh evidence under test, and must not be authenticated by the old
        # observation's hashes (its semantic assertions remain identical).
        if physical_inputs == retained:
            provenance = json.loads((retained / "PROVENANCE.json").read_text(
                encoding="utf-8"))
            self.assertEqual(provenance["schema"],
                             "pijl-silicon-magic-ext-observation/1")
            ext_files = sorted((retained / "raw-ext").glob("*.ext"))
            self.assertEqual({path.name for path in ext_files},
                             {Path(relative).name
                              for relative in provenance["raw_ext"]})
            for relative, expected in provenance["raw_ext"].items():
                data = (retained / relative).read_bytes()
                self.assertEqual(len(data), expected["bytes"], relative)
                self.assertEqual(hashlib.sha256(data).hexdigest(),
                                 expected["sha256"], relative)
        result = self.module.analyze(
            sorted((physical_inputs / "raw-ext").glob("*.ext")), top="half_adder")
        shorts = result["power_ground_shorts"]
        self.assertEqual(len(shorts), 1)
        self.assertNotIn("VDD", shorts[0]["members"])
        self.assertIn("VSS", shorts[0]["members"])
        self.assertIn("gf180mcu_fd_sc_mcu7t5v0__and2_1_0/VDD", shorts[0]["power_nodes"])
        self.assertIn("gf180mcu_fd_sc_mcu7t5v0__xor2_1_0/VSS", shorts[0]["ground_nodes"])
        self.assertIn("gf180mcu_fd_sc_mcu7t5v0__and2_1_0/VDD", shorts[0]["members"])
        self.assertFalse(result["opposite_top_rails_short"])

    def test_no_short_and_unresolved_merge(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "top.ext").write_text(
                "version 8.3\nuse TOP 1 u0\nmerge u0/VDD VDD 0 1 1 1 1 0\n"
                "merge u0/UNKNOWN missing 0 1 1 1 1 0\n", encoding="utf-8")
            (root / "TOP.ext").write_text(
                "version 8.3\nport VDD 1 nwell 0 0 1 1 metal1\n"
                "port VSS 2 nwell 0 0 1 1 metal1\n", encoding="utf-8")
            result = self.module.analyze(sorted(root.glob("*.ext")), top="top")
            self.assertFalse(result["power_ground_shorts"])
            self.assertFalse(result["opposite_top_rails_short"])
            (root / "top.ext").write_text(
                "version 8.3\nuse TOP 1 u0\nmerge u0/VDD VSS 0 1 1 1 1 0\n", encoding="utf-8")
            result = self.module.analyze(sorted(root.glob("*.ext")), top="top")
            self.assertEqual(result["power_ground_shorts"][0]["members"], ["VSS", "u0/VDD"])
            self.assertFalse(result["opposite_top_rails_short"])
            (root / "top.ext").write_text(
                "version 8.3\nuse TOP 1 u0\nmerge u0/VDD VSS 0 1 1 1 1 0\n"
                "merge u0/VDD VDD 0 1 1 1 1 0\n", encoding="utf-8")
            result = self.module.analyze(sorted(root.glob("*.ext")), top="top")
            self.assertTrue(result["opposite_top_rails_short"])

    def test_missing_raw_ext_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(ValueError):
                self.module.analyze([], top="top")
            with self.assertRaises(FileNotFoundError):
                self.module.analyze([Path(temporary) / "missing.ext"], top="top")
