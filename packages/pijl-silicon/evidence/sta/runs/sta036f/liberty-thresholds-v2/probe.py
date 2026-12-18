"""Append-only sta036f successor: measure IHP slew at Liberty thresholds.

The historical ../probe.py remains the sole deck/build/binding implementation.
This version changes only waveform measurement threshold selection and adds
explicit declaration controls.  It never rewrites the historical 30/70 output.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import traceback

from pijl_silicon import pdk
from pijl_silicon.sta import read_timing_library


HERE = Path(__file__).resolve().parent
HISTORICAL = HERE.parent / "probe.py"
if len(sys.argv) < 3:
    raise SystemExit("usage: probe.py OUTPUT_ROOT SOURCE_REVISION [controls|all|build|reference|compare] [ihp-sg13g2]")
# The historical module creates only the explicitly supplied new output root.
_spec = importlib.util.spec_from_file_location("sta036f_historical_probe", HISTORICAL)
if _spec is None or _spec.loader is None:
    raise RuntimeError(f"cannot load historical probe: {HISTORICAL}")
legacy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(legacy)
ROOT = legacy.ROOT
REV = legacy.REV
if ROOT.resolve() == HERE.parent.resolve():
    raise ValueError("the historical sta036f output root is read-only for this successor")

THRESHOLD_NAMES = (
    "input_threshold_pct_rise", "input_threshold_pct_fall",
    "output_threshold_pct_rise", "output_threshold_pct_fall",
    "slew_lower_threshold_pct_rise", "slew_upper_threshold_pct_rise",
    "slew_lower_threshold_pct_fall", "slew_upper_threshold_pct_fall",
)


def declared_measurement_thresholds(library):
    """Return validated declarations; never substitute a PDK-independent default."""
    values = library.thresholds
    missing = [name for name in THRESHOLD_NAMES if name not in values]
    if missing:
        raise ValueError("missing Liberty measurement declarations: " + ", ".join(missing))
    if values.get("source") != "liberty_library_header":
        raise ValueError("measurement thresholds must come from the Liberty library header")
    result = {}
    for name in THRESHOLD_NAMES:
        value = values[name]
        if isinstance(value, bool):
            raise ValueError(f"{name} must be a finite number")
        try:
            value = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be a finite number") from exc
        if not math.isfinite(value):
            raise ValueError(f"{name} must be a finite number")
        result[name] = value
    for transition in ("rise", "fall"):
        lower = result[f"slew_lower_threshold_pct_{transition}"]
        upper = result[f"slew_upper_threshold_pct_{transition}"]
        if not 0.0 <= lower < upper < 100.0:
            raise ValueError(f"invalid {transition} Liberty slew thresholds: {lower}, {upper}")
        for kind in ("input", "output"):
            delay = result[f"{kind}_threshold_pct_{transition}"]
            if not 0.0 < delay < 100.0:
                raise ValueError(f"invalid {kind} {transition} delay threshold: {delay}")
    # This successor emits one source slew domain per measurement.  Refuse an
    # ambiguous rise/fall declaration rather than silently choosing one edge.
    for bound in ("lower", "upper"):
        rise = result[f"slew_{bound}_threshold_pct_rise"]
        fall = result[f"slew_{bound}_threshold_pct_fall"]
        if rise != fall:
            raise ValueError(f"inconsistent rise/fall slew_{bound} thresholds: {rise}, {fall}")
    return result


def library_measurement(process):
    path = process.cell_lib_path
    library = read_timing_library(path)
    thresholds = declared_measurement_thresholds(library)
    return {
        "path": str(path),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "pdk_ciel_hash": process.ciel_hash,
        "thresholds": thresholds,
        "slew_pair_pct": {
            "lower": thresholds["slew_lower_threshold_pct_rise"],
            "upper": thresholds["slew_upper_threshold_pct_rise"],
        },
        "selection": "installed_liberty_header_no_defaults",
    }


def build(family, design_name="nand2", version=None):
    if family != "ihp-sg13g2":
        raise ValueError("liberty-thresholds-v2 is scoped only to ihp-sg13g2")
    # This invokes the published builder, including its balanced-subcircuit
    # validator, exact stimulus and physical/logical wrapper-port bindings.
    meta = legacy.build(family, design_name, version)
    process = pdk.load(family)
    meta["liberty_measurement"] = library_measurement(process)
    legacy.dump(ROOT / family / "meta.json", meta)
    return meta


def _validated_meta_measurement(meta):
    declaration = meta.get("liberty_measurement")
    if not isinstance(declaration, dict):
        raise ValueError("missing liberty_measurement provenance")
    path = Path(declaration["path"])
    if hashlib.sha256(path.read_bytes()).hexdigest() != declaration["sha256"]:
        raise ValueError("installed Liberty bytes differ from the build declaration")
    # Re-read and revalidate instead of trusting serialized threshold values.
    current = declared_measurement_thresholds(read_timing_library(path))
    if current != declaration["thresholds"]:
        raise ValueError("serialized and installed Liberty thresholds differ")
    return current


def measure(work, meta):
    """Historical crossing/windows/delay semantics with declared thresholds."""
    thresholds = _validated_meta_measurement(meta)
    rows = []
    for line in (work / "wave.dat").read_text().splitlines():
        try:
            values = tuple(float(x) for x in line.split())
        except ValueError:
            continue
        if len(values) == 5 and all(math.isfinite(x) for x in values):
            rows.append(values)
    if len(rows) < 100:
        raise ValueError(f"short wave {len(rows)}")
    result = {}
    for transition, start in (("rise", meta["rise_s"][0]), ("fall", meta["fall_s"][0])):
        # Output is inverted: input rise -> output fall, and conversely.
        output_transition = "fall" if transition == "rise" else "rise"
        lo, hi = start - 20e-12, start + 800e-12
        lower = thresholds[f"slew_lower_threshold_pct_{output_transition}"]
        upper = thresholds[f"slew_upper_threshold_pct_{output_transition}"]
        input_delay = thresholds[f"input_threshold_pct_{transition}"]
        output_delay = thresholds[f"output_threshold_pct_{output_transition}"]
        percentages = sorted({lower, upper, input_delay, output_delay})
        vals = {
            name: {
                pct: legacy.cross(
                    rows, col, meta["vdd"] * pct / 100,
                    lo if name in ("a", "i") else lo + 1e-12, hi)
                for pct in percentages
            }
            for name, col in (("a", 1), ("i", 2), ("zn", 3), ("y", 4))
        }
        # Retain the historical field names: installed delay declarations are
        # exactly 50%, and all 50% delays/windows are consequently unchanged.
        result[transition] = {
            "input50_s": vals["a"][input_delay],
            "cell_input50_s": vals["i"][input_delay],
            "cell_output50_s": vals["zn"][output_delay],
            "port_output50_s": vals["y"][output_delay],
            "path_delay_s": vals["y"][output_delay] - vals["a"][input_delay],
            "cell_delay_s": vals["zn"][output_delay] - vals["i"][input_delay],
            "input_rc_delay_s": vals["i"][input_delay] - vals["a"][input_delay],
            "output_rc_delay_s": vals["y"][output_delay] - vals["zn"][output_delay],
            "output_slew_s": abs(vals["y"][upper] - vals["y"][lower]),
            "crossings_s": vals,
            "measurement_thresholds_pct": {
                "input_delay": input_delay,
                "output_delay": output_delay,
                "output_slew_lower": lower,
                "output_slew_upper": upper,
            },
        }
    return result


# The historical reference/compare functions call this module-global measure.
legacy.measure = measure


def reference(family):
    ref = legacy.reference(family)
    ref["schema"] = "pijl-silicon-nonforbidden-extracted-ngspice-liberty-thresholds/2"
    ref["measurement_contract"] = "declared Liberty delay crossings and declared 20/80 slew for the pinned IHP typical library"
    legacy.dump(ROOT / family / "reference.json", ref)
    return ref


def compare(family):
    comp = legacy.compare(family)
    ref = json.loads((ROOT / family / "reference.json").read_text())
    comp["schema"] = "pijl-silicon-nonforbidden-extracted-sta-ngspice-comparison-liberty-thresholds/2"
    comp["historical_comparison_retained"] = "../ihp-sg13g2/comparison.json (historical 30/70 RED retained)"
    comp["liberty_measurement"] = ref["liberty_measurement"]
    comp["reference_protocol"]["measurement_thresholds"] = {
        transition: values["measurement_thresholds_pct"]
        for transition, values in ref["references"].items()
    }
    # The original max(5 ps, 10% of reference) rule is intentionally untouched.
    assert comp["tolerance"] == {"relative": 0.1, "absolute_s": 5e-12}
    legacy.dump(ROOT / family / "comparison.json", comp)
    return comp


def _library_text(overrides=None, omit=()):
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
            '  capacitive_load_unit : "1ff";\n' + declarations + "\n}\n")


def _parse_control(source):
    with tempfile.TemporaryDirectory(prefix="sta036f-liberty-control-") as tmp:
        path = Path(tmp) / "control.lib"
        path.write_text(source)
        return declared_measurement_thresholds(read_timing_library(path))


def controls():
    """Deterministic positive parser/selector and fail-closed negative controls."""
    process = pdk.load("ihp-sg13g2")
    installed = library_measurement(process)
    expected = {
        "slew_lower_threshold_pct_rise": 20.0,
        "slew_upper_threshold_pct_rise": 80.0,
        "slew_lower_threshold_pct_fall": 20.0,
        "slew_upper_threshold_pct_fall": 80.0,
        "input_threshold_pct_rise": 50.0,
        "input_threshold_pct_fall": 50.0,
        "output_threshold_pct_rise": 50.0,
        "output_threshold_pct_fall": 50.0,
    }
    for name, value in expected.items():
        assert installed["thresholds"][name] == value, (name, installed["thresholds"][name])
    synthetic = _parse_control(_library_text())
    assert synthetic == expected
    records = [{
        "name": "installed_and_synthetic_declarations_select_20_80",
        "pass": True,
        "selected_slew_pair_pct": [20.0, 80.0],
        "installed_liberty": installed,
    }]
    negatives = [("missing_" + name, {}, (name,)) for name in THRESHOLD_NAMES]
    negatives += [
        ("inconsistent_lower_rise_fall", {"slew_lower_threshold_pct_fall": 30}, ()),
        ("inconsistent_upper_rise_fall", {"slew_upper_threshold_pct_fall": 70}, ()),
        ("reordered_lower_upper", {"slew_lower_threshold_pct_rise": 80,
                                  "slew_upper_threshold_pct_rise": 20,
                                  "slew_lower_threshold_pct_fall": 80,
                                  "slew_upper_threshold_pct_fall": 20}, ()),
        ("nonfinite_declaration", {"slew_upper_threshold_pct_rise": "nan",
                                  "slew_upper_threshold_pct_fall": "nan"}, ()),
    ]
    for name, overrides, omit in negatives:
        try:
            _parse_control(_library_text(overrides, omit))
        except (ValueError, TypeError) as exc:
            records.append({"name": name, "pass": True, "rejected": str(exc)})
        else:
            records.append({"name": name, "pass": False, "error": "declaration was not rejected"})
    selector_controls = []
    # One deterministic ramp distinguishes the selected source domain from the
    # retained historical measurement without relying on an external tool.
    rows = [(t * 1e-12, t * 1e-12, 0.12 * t, 0.12 * t, 0.12 * t)
            for t in range(11)]
    t20 = legacy.cross(rows, 4, 0.24, -1e-12, 20e-12)
    t80 = legacy.cross(rows, 4, 0.96, -1e-12, 20e-12)
    selected_slew = t80 - t20
    assert selected_slew == 6e-12
    selector_controls.append({"name": "synthetic_ramp_20_80_crossing", "pass": True,
                              "lower_crossing_s": t20, "upper_crossing_s": t80,
                              "selected_slew_s": selected_slew})
    negative_rows = [(t * 1e-12, t * 1e-12, 0.12 * t, 0.12 * t, 0.0)
                     for t in range(11)]
    try:
        legacy.cross(negative_rows, 4, 0.96, -1e-12, 20e-12)
    except ValueError as exc:
        selector_controls.append({"name": "missing_output_crossing_rejected", "pass": True,
                                  "rejected": str(exc)})
    else:
        selector_controls.append({"name": "missing_output_crossing_rejected", "pass": False,
                                  "error": "missing crossing was not rejected"})
    result = {
        "schema": "pijl-silicon-sta036f-liberty-threshold-controls/2",
        "source_revision": REV,
        "pass": all(record["pass"] for record in records + selector_controls),
        "controls": records + selector_controls,
    }
    legacy.dump(ROOT / "controls.json", result)
    if not result["pass"]:
        raise AssertionError("one or more threshold controls failed")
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
            if action in ("all", "build"):
                build(family, os.environ.get("STA_DESIGN", "nand2"), os.environ.get("STA_VERSION", "v2"))
            if action in ("all", "reference"):
                reference(family)
            if action in ("all", "compare"):
                comparison = compare(family)
                print(json.dumps({"family": family, "agree": comparison["agree"],
                                  "errors": comparison["errors"],
                                  "details": comparison["details"]}, indent=2), flush=True)
        except Exception as exc:
            # Same action/error location as the historical probe, isolated in
            # this successor root rather than overwriting an old error file.
            failures.append(family)
            legacy.dump(ROOT / f"{family}-error.json", {
                "family": family, "action": action, "error": str(exc),
                "traceback": traceback.format_exc(),
            })
            print(family, "ERROR", exc, flush=True)
            traceback.print_exc()
    if failures:
        raise SystemExit(1)
