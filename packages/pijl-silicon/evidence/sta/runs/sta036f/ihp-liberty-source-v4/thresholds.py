"""Fail-closed Liberty threshold selection for append-only sta036f evidence.

This module is evidence-only.  It supplies no defaults and never edits product
code, PDK data, historical measurements, or acceptance tolerances.
"""
from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path

from pijl_silicon.sta import read_timing_library


THRESHOLD_NAMES = (
    "input_threshold_pct_rise", "input_threshold_pct_fall",
    "output_threshold_pct_rise", "output_threshold_pct_fall",
    "slew_lower_threshold_pct_rise", "slew_upper_threshold_pct_rise",
    "slew_lower_threshold_pct_fall", "slew_upper_threshold_pct_fall",
)
DERATE_NAME = "slew_derate_from_library"


def declaration_values(path):
    """Require one unambiguous source declaration for every selected field."""
    text = Path(path).read_text()
    counts = {}
    for name in THRESHOLD_NAMES + (DERATE_NAME,):
        matches = re.findall(r"(?m)^\s*" + re.escape(name) + r"\s*:\s*([^;]+);", text)
        if len(matches) != 1:
            raise ValueError(f"{name} must have exactly one declaration; found {len(matches)}")
        counts[name] = matches[0].strip()
    return counts


def declared_measurement_thresholds(library, source_path=None, require_unit_derate=False):
    """Return validated declarations; never substitute a PDK-independent default."""
    values = library.thresholds
    missing = [name for name in THRESHOLD_NAMES if name not in values]
    if missing:
        raise ValueError("missing Liberty measurement declarations: " + ", ".join(missing))
    if values.get("source") != "liberty_library_header":
        raise ValueError("measurement thresholds must come from the Liberty library header")
    if source_path is not None:
        declaration_values(source_path)
    result = {}
    for name in THRESHOLD_NAMES + (DERATE_NAME,):
        if name not in values:
            raise ValueError(f"missing Liberty declaration: {name}")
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
        if not 0.0 < lower < upper < 100.0:
            raise ValueError(f"invalid {transition} Liberty slew thresholds: {lower}, {upper}")
        for kind in ("input", "output"):
            delay = result[f"{kind}_threshold_pct_{transition}"]
            if not 0.0 < delay < 100.0:
                raise ValueError(f"invalid {kind} {transition} delay threshold: {delay}")
    # One physical slew domain per output edge; refuse an ambiguous choice.
    for bound in ("lower", "upper"):
        rise = result[f"slew_{bound}_threshold_pct_rise"]
        fall = result[f"slew_{bound}_threshold_pct_fall"]
        if rise != fall:
            raise ValueError(f"inconsistent rise/fall slew_{bound} thresholds: {rise}, {fall}")
    if not 0.0 < result[DERATE_NAME] <= 1.0:
        raise ValueError("slew_derate_from_library must be in (0, 1]")
    if require_unit_derate and result[DERATE_NAME] != 1.0:
        raise ValueError("this successor preserves only unit Liberty slew derate")
    return result


def library_measurement(process):
    path = process.cell_lib_path
    library = read_timing_library(path)
    thresholds = declared_measurement_thresholds(library, path)
    # Delays are intentionally unchanged in both domains in this successor.
    for transition in ("rise", "fall"):
        for kind in ("input", "output"):
            if thresholds[f"{kind}_threshold_pct_{transition}"] != 50.0:
                raise ValueError("this dual-domain probe requires declared 50% delay thresholds")
    pair = (thresholds["slew_lower_threshold_pct_rise"],
            thresholds["slew_upper_threshold_pct_rise"])
    if process.name != "ihp-sg13g2" or pair != (20.0, 80.0):
        raise ValueError(f"this IHP successor requires installed declared 20/80 slew, got {pair}")
    if thresholds[DERATE_NAME] != 1.0:
        raise ValueError("this successor preserves only unit Liberty slew derate")
    return {
        "path": str(path),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "pdk_ciel_hash": process.ciel_hash,
        "thresholds": thresholds,
        "delay_pair_pct": {"input": 50.0, "output": 50.0},
        "slew_pair_pct": {"lower": pair[0], "upper": pair[1]},
        "selection": "installed_liberty_header_exactly_once_no_defaults",
    }


def validated_meta_measurement(meta):
    declaration = meta.get("liberty_measurement")
    if not isinstance(declaration, dict):
        raise ValueError("missing liberty_measurement provenance")
    path = Path(declaration["path"])
    if hashlib.sha256(path.read_bytes()).hexdigest() != declaration["sha256"]:
        raise ValueError("installed Liberty bytes differ from the build declaration")
    current = declared_measurement_thresholds(read_timing_library(path), path)
    if current != declaration["thresholds"]:
        raise ValueError("serialized and installed Liberty thresholds differ")
    return current


def measure_domains(work, meta):
    """Measure one waveform with both explicit conventions; no selected passing domain."""
    thresholds = validated_meta_measurement(meta)
    rows = []
    for line in (Path(work) / "wave.dat").read_text().splitlines():
        try:
            values = tuple(float(x) for x in line.split())
        except ValueError:
            continue
        if len(values) == 5 and all(math.isfinite(x) for x in values):
            rows.append(values)
    if len(rows) < 100:
        raise ValueError(f"short wave {len(rows)}")

    def crossing(rows, col, level, lo, hi):
        for previous, current in zip(rows, rows[1:]):
            a, b = previous[col], current[col]
            if a != b and min(a, b) <= level <= max(a, b):
                time = previous[0] + (level - a) / (b - a) * (current[0] - previous[0])
                if lo <= time <= hi:
                    return time
        raise ValueError(f"no crossing col={col} level={level} window={lo},{hi}")

    domains = {}
    for domain in ("historical_30_70", "liberty_declared"):
        result = {}
        for transition, start in (("rise", meta["rise_s"][0]), ("fall", meta["fall_s"][0])):
            output_transition = "fall" if transition == "rise" else "rise"
            if domain == "historical_30_70":
                lower, upper = 30.0, 70.0
                input_delay = output_delay = 50.0
            else:
                lower = thresholds[f"slew_lower_threshold_pct_{output_transition}"]
                upper = thresholds[f"slew_upper_threshold_pct_{output_transition}"]
                input_delay = thresholds[f"input_threshold_pct_{transition}"]
                output_delay = thresholds[f"output_threshold_pct_{output_transition}"]
            lo, hi = start - 20e-12, start + 800e-12
            percentages = sorted({30.0, 50.0, 70.0, lower, upper, input_delay, output_delay})
            vals = {
                name: {
                    pct: crossing(rows, col, meta["vdd"] * pct / 100,
                                  lo if name in ("a", "i") else lo + 1e-12, hi)
                    for pct in percentages
                }
                for name, col in (("a", 1), ("i", 2), ("zn", 3), ("y", 4))
            }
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
                    "input_delay": input_delay, "output_delay": output_delay,
                    "output_slew_lower": lower, "output_slew_upper": upper,
                },
            }
        domains[domain] = result
    # Installed 50% declarations must make delays numerically identical, not
    # merely similar.  Slew remains explicitly different physical measurement.
    for transition in ("rise", "fall"):
        for metric in ("path_delay_s", "cell_delay_s", "input_rc_delay_s", "output_rc_delay_s"):
            if domains["historical_30_70"][transition][metric] != domains["liberty_declared"][transition][metric]:
                raise ValueError(f"50% delay semantics differ: {transition}.{metric}")
    return domains
