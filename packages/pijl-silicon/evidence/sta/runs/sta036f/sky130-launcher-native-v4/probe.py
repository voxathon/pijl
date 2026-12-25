"""Append-only sta036f launcher with native sky130 wrapper/bin scope.

The nand2/v2 default reproduces the historical copied-bin launcher boundary.
STA_DESIGN=inverter retains the published 20/80 diagnostic companion.  Neither
mode changes product STA, thresholds, tolerances, PDK data, or old evidence.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.place.defout import text
from pijl_silicon.route import route_file
from pijl_silicon.extract import extract_file
from pijl_silicon.extract.rc import extract_routed_rc
from pijl_silicon.sta import align_routed_rc_to_design, analyze

HERE = Path(__file__).resolve().parent
THRESHOLD_PARENT = HERE.parent / "sky130-liberty-thresholds-v3"
PARENT = THRESHOLD_PARENT / ".." / "sky130-model-resolution-v2"
if len(sys.argv) < 3:
    raise SystemExit("usage: probe.py OUTPUT_ROOT SOURCE_REVISION [controls|all|build|reference|compare] sky130")
sys.path.insert(0, str(THRESHOLD_PARENT))
sys.path.insert(0, str(HERE))
from thresholds import (
    THRESHOLD_NAMES,
    declared_measurement_thresholds,
    library_measurement,
    validated_meta_measurement,
    measure_domains,
)
from pijl_silicon.sta import read_timing_library
from model_scope import PFET_SOURCE, controls as model_scope_controls

_spec = importlib.util.spec_from_file_location("sta036f_sky130_thresholds_v3", THRESHOLD_PARENT / "probe.py")
if _spec is None or _spec.loader is None:
    raise RuntimeError("cannot load the published native-model probe")
legacy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(legacy)
native = legacy.legacy
ROOT = legacy.ROOT
REV = legacy.REV
PROTECTED_ROOTS = {
    HERE.parent.resolve(), HERE.resolve(), PARENT.resolve(),
    THRESHOLD_PARENT.resolve(), (PARENT / "outputs").resolve(),
    (THRESHOLD_PARENT / "outputs").resolve(),
}
if ROOT.resolve() in PROTECTED_ROOTS:
    raise ValueError("historical and published successor output roots are read-only")
for required in (PARENT / "probe.py", PARENT / "probe_model.py",
                 THRESHOLD_PARENT / "probe.py", THRESHOLD_PARENT / "thresholds.py"):
    if not required.is_file():
        raise ValueError(f"missing inherited implementation: {required}")


def build(family, design_name="nand2", version="v2"):
    if family != "sky130":
        raise ValueError("sky130-launcher-native-v4 is scoped only to sky130")
    meta = legacy.build(family, design_name, version)
    resolution = meta["sky130_model_resolution"]
    if resolution["method"] != "installed-native-wrappers; numeric scaled l/w; no copied bins; no ng_nomodcheck":
        raise ValueError("the promoted launcher did not use the published native resolver")
    deck = (ROOT / family / "reference.cir").read_text()
    if "sky130_pfet_sta_bin_" in deck or "sky130_nfet_sta_bin_" in deck:
        raise ValueError("copied model bins are forbidden in the native launcher")
    meta["native_launcher"] = {
        "schema": "sta036f-native-launcher/4",
        "resolver": str(PARENT / "probe_model.py"),
        "resolver_sha256": native.sha(PARENT / "probe_model.py"),
        "copied_bins": False, "ng_nomodcheck": False,
        "ordinary_pfet_wrapper": "sky130_fd_pr__pfet_01v8",
        "ordinary_pfet_source_sha256": native.sha(PFET_SOURCE),
    }
    meta["liberty_measurement"] = library_measurement(pdk.load(family))
    meta["threshold_domains"] = {
        "historical_acceptance": {"slew_lower_pct": 30.0, "slew_upper_pct": 70.0},
        "declared_diagnostic": {"selection": "installed Liberty header; no default"},
    }
    native.dump(ROOT / family / "meta.json", meta)
    return meta


def reference(family):
    """Run the unchanged native-wrapper deck, then measure one wave both ways."""
    work = ROOT / family
    meta = json.loads((work / "meta.json").read_text())
    spec = native.SPECS[family]
    exe = native.shutil.which("ngspice")
    if not exe:
        raise RuntimeError("ngspice is required")
    (work / ".spiceinit").write_text("set ngbehavior=hsa\nset skywaterpdk\n")
    run = native.subprocess.run(
        [exe, "-b", str(work / "reference.cir")], cwd=work,
        text=True, capture_output=True,
    )
    (work / "ngspice.log").write_text(run.stdout + run.stderr)
    if run.returncode or not (work / "wave.dat").exists():
        raise RuntimeError(f"ngspice {run.returncode}: {(work / 'ngspice.log').read_text()[-4000:]}")
    domains = measure_domains(work, meta)
    ref = dict(
        schema="pijl-silicon-nonforbidden-extracted-ngspice-dual-thresholds/3",
        status="complete", source_revision=REV, **meta,
        command=[exe, "-b", str(work / "reference.cir")], cwd=spec["cwd"],
        returncode=run.returncode,
        references=domains["historical_30_70"],
        declared_20_80_references=domains["declared_20_80"],
        reference_inputs={
            n: native.sha(work / n)
            for n in ("routed.gds", "extracted.spice", "rc.json", "reference.cir", "wave.dat")
        },
        ngspice_log_sha256=native.sha(work / "ngspice.log"),
    )
    native.dump(work / "reference.json", ref)
    return ref


def _metric(candidate, reference):
    tolerance = max(5e-12, 0.1 * abs(reference))
    return {
        "candidate": candidate,
        "reference": reference,
        "candidate_minus_reference": candidate - reference,
        "tolerance_s": tolerance,
        "pass": abs(candidate - reference) <= tolerance,
    }


def _domain_details(sta, ref, references, slew_label):
    details = {}
    for transition in ("rise", "fall"):
        out_edge = "fall" if transition == "rise" else "rise"
        output = sta["pins"][ref["selected_output"]][out_edge]
        r = references[transition]
        cell_arcs = [
            a for a in sta["arc_delays"]
            if a.get("cell") and a.get("output_transition") == out_edge
            and not a.get("conditional", False)
            and a.get("from", "") == ref["cell_id"] + "." + ref["pin_map"]["a"]
            and a.get("to", "") == ref["cell_id"] + "." + ref["pin_map"]["out"]
        ]
        if len(cell_arcs) != 1:
            raise ValueError(f"expected one selected cell arc, got {cell_arcs}")
        arc = cell_arcs[0]
        pairs = {
            "path_delay_s": (output["arrival_s"], r["path_delay_s"]),
            "output_slew_s": (output["slew_s"], r["output_slew_s"]),
            "cell_delay_s": (arc["delay_s"], r["cell_delay_s"]),
        }
        details[transition] = {
            "output_transition": out_edge,
            "arc_extrapolated": arc.get("extrapolated"),
            "candidate_raw": arc,
            "candidate_measurement_domain": slew_label,
            "reference_measurement_thresholds_pct": r["measurement_thresholds_pct"],
            "metrics": {name: _metric(c, value) for name, (c, value) in pairs.items()},
        }
    return details


def compare(family):
    """Historical acceptance stays RED; declared domain is a separate diagnostic."""
    work = ROOT / family
    ref = json.loads((work / "reference.json").read_text())
    sta = json.loads((work / "sta.json").read_text())
    # This calls the inherited byte-for-byte comparison algorithm on inherited
    # 30/70 references. Its output remains the authoritative comparison.json.
    meta = json.loads((work / "meta.json").read_text())
    if meta["design"] == "nand2":
        # Bypass only the later inverter-specific preservation assertion.
        comp = native.compare(family)
        historical = json.loads((HERE / "historical-nand2-comparison-baseline.json").read_text())
        if comp["agree"] is not False or len(comp["errors"]) != 5:
            raise ValueError("historical five-RED disposition changed")
        for transition in ("rise", "fall"):
            for metric in ("path_delay_s", "output_slew_s", "cell_delay_s"):
                fresh = comp["details"][transition]["metrics"][metric]
                prior = historical["details"][transition]["metrics"][metric]
                for key in ("candidate", "reference", "candidate_minus_reference", "pass", "tolerance_s"):
                    if fresh[key] != prior[key]:
                        raise ValueError(f"historical nand2 {transition}/{metric}/{key} changed")
        native.dump(work / "comparison.json", comp)
        diagnostic = {
            "schema": "sta036f-declared-diagnostic-context/4",
            "classification": "diagnostic_only_not_acceptance",
            "design": "inverter",
            "reason": "Separate inverter companion; nand2 acceptance remains 30/70.",
            "published_companion_sha256": native.sha(THRESHOLD_PARENT / "outputs" / "sky130" / "declared-20-80-diagnostic.json"),
            "details": json.loads((THRESHOLD_PARENT / "outputs" / "sky130" / "declared-20-80-diagnostic.json").read_text())["details"],
        }
        native.dump(work / "declared-20-80-diagnostic-context.json", diagnostic)
        print(json.dumps({"family": family, "comparison": comp}, indent=2))
        return comp, diagnostic
    comp = legacy.compare(family)
    if comp["tolerance"] != {"relative": 0.1, "absolute_s": 5e-12}:
        raise ValueError("comparison tolerance changed")
    expected_errors = {
        "fall.output_slew_s", "rise.output_slew_s",
    }
    actual_errors = {message.split(":", 1)[0] for message in comp["errors"]}
    if actual_errors != expected_errors or comp["agree"]:
        raise ValueError(f"historical RED disposition changed: {comp['errors']}")
    comp["historical_measurement_domain"] = "30/70 slew; 50% delay"
    comp["diagnostic_companion"] = "declared-20-80-diagnostic.json (non-acceptance)"
    native.dump(work / "comparison.json", comp)

    diagnostic_details = _domain_details(sta, ref, ref["declared_20_80_references"], "historical STA 30/70")
    diagnostic = {
        "schema": "pijl-silicon-nonforbidden-extracted-sta-ngspice-declared-threshold-diagnostic/3",
        "source_revision": REV, "family": family, "design": ref["design"],
        "version": ref["version"], "cell": ref["cell"],
        "classification": "diagnostic_only_not_acceptance",
        "historical_acceptance_agree": comp["agree"],
        "historical_acceptance_errors": comp["errors"],
        "tolerance": {"relative": 0.1, "absolute_s": 5e-12},
        "tolerance_application": "diagnostic residual scale only; no relabeling of historical RED",
        "liberty_measurement": ref["liberty_measurement"],
        "reference_inputs": ref["reference_inputs"],
        "details": diagnostic_details,
        "physical_semantics_note": (
            "Same fresh waveform, crossing interpolation and delay windows. The candidate remains "
            "the STA 30/70 slew because no product semantics were changed; a 20/80 reference is "
            "therefore not an identical-semantics acceptance comparison."
        ),
    }
    native.dump(work / "declared-20-80-diagnostic.json", diagnostic)
    same_wave = {
        "schema": "pijl-silicon-sta036f-same-wave-dual-domain/3",
        "wave_sha256": ref["reference_inputs"]["wave.dat"],
        "historical_30_70": ref["references"],
        "declared_20_80": ref["declared_20_80_references"],
        "delay_measurements_unchanged": all(
            ref["references"][edge][metric] == ref["declared_20_80_references"][edge][metric]
            for edge in ("rise", "fall")
            for metric in ("path_delay_s", "cell_delay_s", "input_rc_delay_s", "output_rc_delay_s")
        ),
    }
    if not same_wave["delay_measurements_unchanged"]:
        raise ValueError("declared slew thresholds changed a delay measurement")
    native.dump(work / "same-wave-threshold-control.json", same_wave)
    return comp, diagnostic


def _library_text(overrides=None, omit=(), extra=""):
    values = {
        "input_threshold_pct_rise": 50, "input_threshold_pct_fall": 50,
        "output_threshold_pct_rise": 50, "output_threshold_pct_fall": 50,
        "slew_lower_threshold_pct_rise": 20, "slew_upper_threshold_pct_rise": 80,
        "slew_lower_threshold_pct_fall": 20, "slew_upper_threshold_pct_fall": 80,
        "slew_derate_from_library": 1,
    }
    values.update(overrides or {})
    declarations = "\n".join(f"  {name} : {value};" for name, value in values.items() if name not in omit)
    return ('library (threshold_control) {\n  time_unit : "1ns";\n'
            '  capacitive_load_unit : "1ff";\n' + declarations + "\n" + extra + "\n}\n")


def _parse_control(source):
    with tempfile.TemporaryDirectory(prefix="sta036f-sky130-threshold-") as tmp:
        path = Path(tmp) / "control.lib"
        path.write_text(source)
        return declared_measurement_thresholds(read_timing_library(path), path)


def _load_native():
    spec = importlib.util.spec_from_file_location("sta036f_sky130_native_v2", PARENT / "probe.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load published native resolver controls")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def threshold_controls():
    installed = library_measurement(pdk.load("sky130"))
    expected = {
        "input_threshold_pct_rise": 50.0, "input_threshold_pct_fall": 50.0,
        "output_threshold_pct_rise": 50.0, "output_threshold_pct_fall": 50.0,
        "slew_lower_threshold_pct_rise": 20.0, "slew_upper_threshold_pct_rise": 80.0,
        "slew_lower_threshold_pct_fall": 20.0, "slew_upper_threshold_pct_fall": 80.0,
        "slew_derate_from_library": 1.0,
    }
    if installed["thresholds"] != expected or _parse_control(_library_text()) != expected:
        raise AssertionError("installed or synthetic declarations do not select 50%,20/80")
    records = [{"name": "installed_and_synthetic_select_50_and_20_80", "pass": True,
                "installed_liberty": installed}]
    negatives = [("missing_" + name, {}, (name,), "") for name in THRESHOLD_NAMES + ("slew_derate_from_library",)]
    negatives += [
        ("inconsistent_lower_edges", {"slew_lower_threshold_pct_fall": 30}, (), ""),
        ("inconsistent_upper_edges", {"slew_upper_threshold_pct_fall": 70}, (), ""),
        ("reordered_bounds", {"slew_lower_threshold_pct_rise": 80,
                              "slew_upper_threshold_pct_rise": 20,
                              "slew_lower_threshold_pct_fall": 80,
                              "slew_upper_threshold_pct_fall": 20}, (), ""),
        ("nonfinite_nan", {"slew_upper_threshold_pct_rise": "nan",
                           "slew_upper_threshold_pct_fall": "nan"}, (), ""),
        ("nonfinite_infinity", {"slew_upper_threshold_pct_rise": "inf",
                                "slew_upper_threshold_pct_fall": "inf"}, (), ""),
        ("nonnumeric", {"slew_upper_threshold_pct_rise": "eighty",
                        "slew_upper_threshold_pct_fall": "eighty"}, (), ""),
        ("zero_lower", {"slew_lower_threshold_pct_rise": 0,
                        "slew_lower_threshold_pct_fall": 0}, (), ""),
        ("hundred_upper", {"slew_upper_threshold_pct_rise": 100,
                           "slew_upper_threshold_pct_fall": 100}, (), ""),
        ("negative_delay", {"input_threshold_pct_rise": -50}, (), ""),
        ("zero_delay", {"output_threshold_pct_fall": 0}, (), ""),
        ("duplicate_declaration", {}, (), "  slew_lower_threshold_pct_rise : 30;"),
    ]
    for name, overrides, omit, extra in negatives:
        try:
            _parse_control(_library_text(overrides, omit, extra))
        except (ValueError, TypeError) as exc:
            records.append({"name": name, "pass": True, "rejected": str(exc)})
        else:
            records.append({"name": name, "pass": False, "error": "declaration was not rejected"})
    rows = [(t * 1e-12, t * 1e-12, 0.12 * t, 0.12 * t, 0.12 * t) for t in range(11)]
    t20 = native.cross(rows, 4, 0.24, -1e-12, 20e-12)
    t80 = native.cross(rows, 4, 0.96, -1e-12, 20e-12)
    t30 = native.cross(rows, 4, 0.36, -1e-12, 20e-12)
    t70 = native.cross(rows, 4, 0.84, -1e-12, 20e-12)
    ramp = {"name": "synthetic_ramp_distinguishes_domains", "pass": t80-t20 == 6e-12 and t70-t30 == 4e-12,
            "declared_20_80_slew_s": t80-t20, "historical_30_70_slew_s": t70-t30}
    records.append(ramp)
    try:
        native.cross([(t * 1e-12, t * 1e-12, 0.12*t, 0.12*t, 0.0) for t in range(11)], 4, 0.96, -1e-12, 20e-12)
    except ValueError as exc:
        records.append({"name": "missing_output_crossing_rejected", "pass": True, "rejected": str(exc)})
    else:
        records.append({"name": "missing_output_crossing_rejected", "pass": False})
    result = {"schema": "pijl-silicon-sta036f-sky130-threshold-controls/3",
              "source_revision": REV, "pass": all(r["pass"] for r in records), "controls": records}
    native.dump(ROOT / "controls.json", result)
    if not result["pass"]:
        raise AssertionError("one or more controls failed")
    return result


def controls():
    """Run all inherited controls and add explicit wrapper/bin scope controls."""
    threshold = threshold_controls()
    (ROOT / "controls.json").replace(ROOT / "threshold-controls.json")
    native.run_controls(ROOT)
    (ROOT / "controls.json").replace(ROOT / "native-resolver-controls.json")
    scope = model_scope_controls(ROOT)
    result = {
        "schema": "sta036f-native-launcher-controls/4",
        "source_revision": REV,
        "pass": threshold["pass"] and scope["pass"],
        "counts": {
            "threshold_declaration": len(threshold["controls"]),
            "published_native_resolver": len(json.loads((ROOT / "native-resolver-controls.json").read_text())["negative_controls"]),
            "wrapper_bin_scope": len(scope["controls"]),
        },
        "artifacts": {
            "threshold": "threshold-controls.json",
            "published_native_resolver": "native-resolver-controls.json",
            "wrapper_bin_scope": "model-scope-controls.json",
        },
        "acceptance_policy": "controls validate construction only; physical REDs remain unchanged",
    }
    native.dump(ROOT / "controls.json", result)
    print(json.dumps(result, indent=2), flush=True)
    return result


if __name__ == "__main__":
    action = sys.argv[3] if len(sys.argv) > 3 else "all"
    if action == "controls":
        print(json.dumps(controls(), indent=2), flush=True)
        raise SystemExit(0)
    families = sys.argv[4:] or ["sky130"]
    failures = []
    for family in families:
        try:
            if action in ("all", "build"):
                build(family, os.environ.get("STA_DESIGN", "nand2"), os.environ.get("STA_VERSION", "v2"))
            if action in ("all", "reference"):
                reference(family)
            if action in ("all", "compare"):
                comparison, diagnostic = compare(family)
                print(json.dumps({"family": family, "historical_agree": comparison["agree"],
                                  "historical_errors": comparison["errors"],
                                  "declared_diagnostic": diagnostic["details"]}, indent=2), flush=True)
        except Exception as exc:
            failures.append(family)
            native.dump(ROOT / f"{family}-error.json", {
                "family": family, "action": action, "error": str(exc),
                "traceback": traceback.format_exc(),
            })
            print(family, "ERROR", exc, flush=True)
            traceback.print_exc()
    if failures:
        raise SystemExit(1)
