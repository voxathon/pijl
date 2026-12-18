"""Append-only current-main IHP threshold evidence; no acceptance relabeling.

The inherited sta036f build/deck and comparison stay byte-for-byte historical.
A fresh waveform is measured in both the frozen 30/70 protocol and the single
Liberty-declared protocol.  No product model is fitted or changed here.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent
if len(sys.argv) < 3:
    raise SystemExit("usage: probe.py OUTPUT_ROOT SOURCE_REVISION [controls|all|build|reference|compare] ihp-sg13g2")
ROOT = Path(sys.argv[1]).resolve()
REV = sys.argv[2]
sys.path.insert(0, str(HERE))
from thresholds import (
    THRESHOLD_NAMES, DERATE_NAME, declared_measurement_thresholds,
    library_measurement, measure_domains, validated_meta_measurement,
)
from pijl_silicon.sta import read_timing_library

spec = importlib.util.spec_from_file_location("sta036f_historical_v4", PARENT / "probe.py")
if spec is None or spec.loader is None:
    raise RuntimeError("cannot load historical sta036f probe")
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)
if ROOT in {PARENT.resolve(), (PARENT / "liberty-thresholds-v2").resolve()}:
    raise ValueError("historical and earlier-successor output roots are read-only")


def build(family, design_name="nand2", version="v2"):
    if family != "ihp-sg13g2":
        raise ValueError("ihp-liberty-source-v4 is scoped only to ihp-sg13g2")
    meta = legacy.build(family, design_name, version)
    meta["liberty_measurement"] = library_measurement(legacy.pdk.load(family))
    meta["protocols"] = {
        "historical_30_70": {"status": "preserved_RED_evidence", "slew_pct": [30, 70]},
        "liberty_declared": {"status": "diagnostic_only_not_acceptance", "selection": "source_library_header"},
    }
    legacy.dump(ROOT / family / "meta.json", meta)
    return meta


def reference(family):
    """Run the unchanged real-ngspice deck and measure one wave both ways."""
    work = ROOT / family
    meta = json.loads((work / "meta.json").read_text())
    source = library_measurement(legacy.pdk.load(family))
    if source != meta["liberty_measurement"]:
        raise ValueError("installed Liberty declaration differs from build provenance")
    exe = legacy.shutil.which("ngspice")
    if not exe:
        raise RuntimeError("ngspice is required")
    run = legacy.subprocess.run([exe, "-b", str(work / "reference.cir")], cwd=work,
                                text=True, capture_output=True)
    (work / "ngspice.log").write_text(run.stdout + run.stderr)
    if run.returncode or not (work / "wave.dat").exists():
        raise RuntimeError(f"ngspice {run.returncode}: {(work / 'ngspice.log').read_text()[-4000:]}")
    domains = measure_domains(work, meta)
    inputs = {
        name: legacy.sha(work / name)
        for name in ("reference.cir", "wave.dat", "meta.json", "extract.json",
                     "aligned-rc.json", "routed.gds")
    }
    ref = {
        "schema": "pijl-silicon-nonforbidden-extracted-ngspice-dual-source-protocols/4",
        "status": "complete", "source_revision": REV, **meta,
        "command": [exe, "-b", str(work / "reference.cir")],
        "cwd": str(work), "returncode": run.returncode,
        "reference_inputs": inputs,
        "references": domains["historical_30_70"],
        "liberty_declared_references": domains["liberty_declared"],
    }
    legacy.dump(work / "reference.json", ref)
    return ref


def metric(candidate, reference):
    tolerance = max(5e-12, 0.1 * abs(reference))
    return {
        "candidate": candidate, "reference": reference,
        "candidate_minus_reference": candidate - reference,
        "tolerance_s": tolerance,
        "pass": abs(candidate - reference) <= tolerance,
    }


def domain_details(sta, ref, references):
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
            "reference_measurement_thresholds_pct": r["measurement_thresholds_pct"],
            "metrics": {name: metric(c, value) for name, (c, value) in pairs.items()},
        }
    return details


def comparison(ref, sta, domain, classification):
    references = ref["historical_30_70_references" if domain == "historical_30_70"
                     else "liberty_declared_references"]
    details = domain_details(sta, ref, references)
    errors = []
    for edge in sorted(details):
        for name in sorted(details[edge]["metrics"]):
            row = details[edge]["metrics"][name]
            if not row["pass"]:
                errors.append(f"{edge}.{name}: |{row['candidate']}-{row['reference']}|>{row['tolerance_s']}")
    return {
        "schema": "pijl-silicon-sta036f-current-main-dual-source-comparison/4",
        "family": ref["family"], "source_revision": REV,
        "candidate_valid": True, "reference_valid": True,
        "all_metrics_within_unchanged_tolerance": not errors,
        "cell": ref["cell"], "design": ref["design"],
        "measurement_domain": domain,
        "classification": classification,
        "agree": not errors, "errors": errors,
        "tolerance": {"relative": 0.1, "absolute_s": 5e-12},
        "details": details,
    }


def compare(family):
    work = ROOT / family
    ref = json.loads((work / "reference.json").read_text())
    sta = json.loads((work / "sta.json").read_text())
    # Re-run inherited historical comparison too, to bind the preserved algorithm
    # to this fresh candidate. Do not write into its historical output directory.
    legacy.ROOT = ROOT
    old = legacy.compare(family)
    if old["tolerance"] != {"relative": 0.1, "absolute_s": 5e-12}:
        raise ValueError("comparison tolerance changed")
    actual_errors = {message.split(":", 1)[0] for message in old["errors"]}
    if actual_errors != {"fall.output_slew_s", "rise.output_slew_s"} or old["agree"]:
        raise ValueError(f"historical RED disposition changed: {old['errors']}")
    legacy.dump(work / "historical-30-70-comparison.json", old)
    declared = comparison(ref, sta, "liberty_declared", "diagnostic_only_not_acceptance")
    # No per-metric domain selection: both entire metric sets are retained.
    if set(declared["details"]) != set(old["details"]):
        raise ValueError("domain transition sets differ")
    for edge in ("rise", "fall"):
        if set(declared["details"][edge]["metrics"]) != set(old["details"][edge]["metrics"]):
            raise ValueError("domain metric sets differ")
    legacy.dump(work / "liberty-declared-diagnostic.json", declared)
    if declared["all_metrics_within_unchanged_tolerance"] is not True:
        raise ValueError("unexpected source-domain residual; investigate rather than relabel")
    if declared["all_metrics_within_unchanged_tolerance"] is not True:
        raise ValueError("unexpected source-domain residual; investigate rather than relabel")
    same_wave = {
        "schema": "pijl-silicon-sta036f-current-main-same-wave/4",
        "wave_sha256": ref["reference_inputs"]["wave.dat"],
        "historical_30_70": ref["references"],
        "liberty_declared": ref["liberty_declared_references"],
        "delay_measurements_unchanged": all(
            ref["references"][edge][metric] == ref["liberty_declared_references"][edge][metric]
            for edge in ("rise", "fall")
            for metric in ("path_delay_s", "cell_delay_s", "input_rc_delay_s", "output_rc_delay_s")
        ),
    }
    if not same_wave["delay_measurements_unchanged"]:
        raise ValueError("source threshold protocol changed delay measurements")
    legacy.dump(work / "same-wave-threshold-control.json", same_wave)
    summary = {
        "schema": "pijl-silicon-sta036f-current-main-evidence-summary/4",
        "source_revision": REV, "family": family,
        "candidate_valid": True, "reference_valid": True,
        "historical_30_70": {"agree": old["agree"], "errors": old["errors"]},
        "liberty_declared": {"agree": declared["agree"], "errors": declared["errors"]},
        "historical_red_relabelled": False,
        "physical_acceptance_claimed": False,
        "tolerance": {"relative": 0.1, "absolute_s": 5e-12},
        "reference_inputs": ref["reference_inputs"],
        "liberty_measurement": ref["liberty_measurement"],
    }
    legacy.dump(work / "summary.json", summary)
    return old, declared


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
    with tempfile.TemporaryDirectory(prefix="sta036f-ihp-source-v4-") as tmp:
        path = Path(tmp) / "control.lib"
        path.write_text(source)
        return declared_measurement_thresholds(read_timing_library(path), path, require_unit_derate=True)


def controls():
    installed = library_measurement(legacy.pdk.load("ihp-sg13g2"))
    expected = {
        "input_threshold_pct_rise": 50.0, "input_threshold_pct_fall": 50.0,
        "output_threshold_pct_rise": 50.0, "output_threshold_pct_fall": 50.0,
        "slew_lower_threshold_pct_rise": 20.0, "slew_upper_threshold_pct_rise": 80.0,
        "slew_lower_threshold_pct_fall": 20.0, "slew_upper_threshold_pct_fall": 80.0,
        "slew_derate_from_library": 1.0,
    }
    if installed["thresholds"] != expected or _parse_control(_library_text()) != expected:
        raise AssertionError("installed or synthetic declarations do not select 50%,20/80,derate1")
    records = [{"name": "installed_and_synthetic_select_50_20_80_derate1", "pass": True,
                "installed_liberty": installed}]
    negatives = [("missing_" + name, {}, (name,), "") for name in THRESHOLD_NAMES + (DERATE_NAME,)]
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
        ("nonunit_derate_rejected", {"slew_derate_from_library": 0.5}, (), ""),
        ("zero_derate_rejected", {"slew_derate_from_library": 0}, (), ""),
    ]
    for name, overrides, omit, extra in negatives:
        try:
            _parse_control(_library_text(overrides, omit, extra))
        except (ValueError, TypeError) as exc:
            records.append({"name": name, "pass": True, "rejected": str(exc)})
        else:
            records.append({"name": name, "pass": False, "error": "declaration was not rejected"})
    rows = [(t * 1e-12, t * 1e-12, 0.12*t, 0.12*t, 0.12*t) for t in range(11)]
    t20 = legacy.cross(rows, 4, 0.24, -1e-12, 20e-12)
    t80 = legacy.cross(rows, 4, 0.96, -1e-12, 20e-12)
    t30 = legacy.cross(rows, 4, 0.36, -1e-12, 20e-12)
    t70 = legacy.cross(rows, 4, 0.84, -1e-12, 20e-12)
    records.append({"name": "synthetic_ramp_distinguishes_domains", "pass": t80-t20 == 6e-12 and t70-t30 == 4e-12,
                    "liberty_declared_slew_s": t80-t20, "historical_30_70_slew_s": t70-t30})
    try:
        legacy.cross([(t * 1e-12, t * 1e-12, 0.12*t, 0.12*t, 0.0) for t in range(11)], 4, 0.96, -1e-12, 20e-12)
    except ValueError as exc:
        records.append({"name": "missing_output_crossing_rejected", "pass": True, "rejected": str(exc)})
    else:
        records.append({"name": "missing_output_crossing_rejected", "pass": False})
    result = {"schema": "pijl-silicon-sta036f-ihp-current-main-source-controls/4",
              "source_revision": REV, "pass": all(r["pass"] for r in records), "controls": records}
    legacy.dump(ROOT / "controls.json", result)
    if not result["pass"]:
        raise AssertionError("one or more controls failed")
    return result


if __name__ == "__main__":
    action = sys.argv[3] if len(sys.argv) > 3 else "all"
    if action == "controls":
        print(json.dumps(controls(), indent=2), flush=True)
        raise SystemExit(0)
    families = sys.argv[4:] or ["ihp-sg13g2"]
    failures = []
    for family in families:
        try:
            if action in {"all", "build"}:
                print(json.dumps(build(family), indent=2), flush=True)
            if action in {"all", "reference"}:
                print(json.dumps(reference(family), indent=2), flush=True)
            if action in {"all", "compare"}:
                old, declared = compare(family)
                print(json.dumps({"family": family, "historical": old,
                                  "liberty_declared": declared}, indent=2), flush=True)
        except Exception as exc:
            failures.append({"family": family, "error": str(exc), "traceback": traceback.format_exc()})
            print(json.dumps(failures[-1], indent=2), flush=True)
    if failures:
        raise SystemExit(1)
