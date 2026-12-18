#!/usr/bin/env python3
"""Independent GF180 Liberty-arc timing references using real ngspice.

This is execution evidence, not a frozen fixture or a Stage-5 sign-off.  The
reference uses only the installed cell SPICE and typical foundry models.  It
never imports pijl_silicon.  Input ramps have a physical 30--70% slew of 40 ps;
the Liberty slew_derate_from_library=0.5 therefore supplies the 20 ps table
index.  Delay is measured at 50%; output slew is the physical 30--70% interval
multiplied once by 0.5.  No second derate is applied.

  python3 oracle/sta_ngspice.py reference clkinv --evidence-dir /tmp/sta-ref
  python3 oracle/sta_ngspice.py compare dffnq candidate.json \
      --evidence-dir /tmp/sta-dff

The candidate JSON is an actual pijl-silicon-sta/1 report from the separately
archived candidate.  Its identity, thresholds, loads and arc names are checked
before numerical comparison.  DFF setup/max-clock is deliberately outside this
single-edge launch reference.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any

try:
    from environment import INSTALLED, sha256, variant_root
except ImportError:
    from .environment import INSTALLED, sha256, variant_root

SCHEMA = "pijl-silicon-sta-ngspice-agreement/1"
GF = "gf180mcu_fd_sc_mcu7t5v0__"
VDD = 1.8
SPECS = {
    "clkinv": {
        "cell": "gf180mcu_fd_sc_mcu7t5v0__clkinv_1", "instance": "u0",
        "input": "I", "output": "ZN", "input_node": "i", "output_node": "zn",
        "load_f": 3.743e-15, "start_s": 100e-12, "end_s": 200e-12,
        "stop_s": 3e-9,
        "dut": "XDUT i zn vdd vnw vpw vss gf180mcu_fd_sc_mcu7t5v0__clkinv_1",
        "design": "oracle_clkinv", "output_port": "y",
    },
    "dffnq": {
        "cell": "gf180mcu_fd_sc_mcu7t5v0__dffnq_1", "instance": "ff",
        "input": "CLKN", "output": "Q", "input_node": "clk", "output_node": "q",
        "load_f": 7.486e-15, "start_s": 4000e-12, "end_s": 4100e-12,
        "stop_s": 7e-9,
        "dut": "XDUT d clk q vdd vnw vpw vss gf180mcu_fd_sc_mcu7t5v0__dffnq_1",
        "design": "oracle_launch", "output_port": "q",
    },
}
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


def cell_spice_path(root: Path) -> Path:
    item = INSTALLED["gf180mcu"]
    return variant_root(root, "gf180mcu") / "libs.ref" / item["library"] / "spice" / f"{item['library']}.spice"


def source_paths(root: Path) -> list[Path]:
    variant = variant_root(root, "gf180mcu")
    item = INSTALLED["gf180mcu"]
    return [
        cell_spice_path(root),
        variant / "libs.ref" / item["library"] / "lib" / f"{item['library']}__tt_025C_1v80.lib",
        variant / "libs.tech/ngspice/design.ngspice",
        variant / "libs.tech/ngspice/sm141064.ngspice",
    ]


def make_deck(root: Path, kind: str, output_transition: str, waveform: Path) -> str:
    spec = SPECS[kind]
    variant = variant_root(root, "gf180mcu")
    high, low = VDD, 0.0
    start, end = spec["start_s"], spec["end_s"]
    if kind == "dffnq":
        # UIC plus an initial real falling capture establishes every internal
        # latch node. Change D while low, then use a second falling capture as
        # the measured arc. No node is forced after time zero.
        old = high if output_transition == "fall" else low
        new = low if output_transition == "fall" else high
        points = [(0.0, high), (100e-12, high), (200e-12, low),
                  (2000e-12, low), (2100e-12, high),
                  (start, high), (end, low), (spec["stop_s"], low)]
        data_points = [(0.0, old), (2200e-12, old), (2300e-12, new),
                       (spec["stop_s"], new)]
        data_pwl = " ".join(f"{time:.17g} {voltage:.17g}" for time, voltage in data_points)
        sources = [f"VD d 0 PWL({data_pwl})"]
    else:
        # clkinv ZN is inverted relative to I.
        initial, final = (high, low) if output_transition == "rise" else (low, high)
        points = [(0.0, initial), (start, initial), (end, final),
                  (spec["stop_s"], final)]
        sources = []
    pwl = " ".join(f"{time:.17g} {voltage:.17g}" for time, voltage in points)
    lines = [
        f"independent {kind} {output_transition} Liberty threshold reference",
        f".include {variant / 'libs.tech/ngspice/design.ngspice'}",
        f".lib {variant / 'libs.tech/ngspice/sm141064.ngspice'} typical",
        f".include {cell_spice_path(root)}",
        "VDD vdd 0 1.8", "VSS vss 0 0", "VNW vnw 0 1.8", "VPW vpw 0 0",
        f"VIN {spec['input_node']} 0 PWL({pwl})",
        *sources, spec["dut"],
        f"CLOAD {spec['output_node']} 0 {spec['load_f']:.17g}",
        ".control", "set wr_singlescale", "set wr_vecnames",
        f"tran 0.5p {spec['stop_s']:.17g} 0 0.5p" + (" uic" if kind == "dffnq" else ""),
        f"wrdata {waveform} v({spec['input_node']}) v({spec['output_node']})",
        ".endc", ".end", "",
    ]
    return "\n".join(lines)


def read_waveform(path: Path) -> list[tuple[float, float, float]]:
    rows: list[tuple[float, float, float]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if not fields or not re.fullmatch(NUMBER, fields[0]):
            continue
        if len(fields) != 3 or not all(re.fullmatch(NUMBER, field) for field in fields):
            raise ValueError(f"ambiguous waveform row: {line!r}")
        row = tuple(float(field) for field in fields)
        if not all(math.isfinite(value) for value in row):
            raise ValueError("non-finite waveform sample")
        if rows and row[0] <= rows[-1][0]:
            raise ValueError("waveform time is not strictly increasing")
        rows.append(row)
    if len(rows) < 10:
        raise ValueError("missing or too-short waveform")
    return rows


def crossings(rows: list[tuple[float, float, float]], column: int, level: float) -> list[float]:
    result = []
    for previous, current in zip(rows, rows[1:]):
        a, b = previous[column], current[column]
        if a == b:
            continue
        if min(a, b) <= level <= max(a, b):
            fraction = (level - a) / (b - a)
            result.append(previous[0] + fraction * (current[0] - previous[0]))
    return result


def final_input(rows: list[tuple[float, float, float]], spec: dict[str, Any]) -> bool:
    return rows[-1][1] > rows[0][1]


def measure(rows: list[tuple[float, float, float]], kind: str, transition: str) -> dict[str, float]:
    spec = SPECS[kind]
    midpoint = (spec["start_s"] + spec["end_s"]) / 2
    ramp_s = spec["end_s"] - spec["start_s"]
    input_direction = 1 if final_input(rows, spec) else -1
    result: dict[str, float] = {}
    for name, column, fraction in (
        ("input_50_s", 1, 0.5), ("input_30_s", 1, 0.3), ("input_70_s", 1, 0.7),
        ("output_50_s", 2, 0.5), ("output_30_s", 2, 0.3), ("output_70_s", 2, 0.7),
    ):
        found = crossings(rows, column, VDD * fraction)
        if not found:
            raise ValueError(f"no {name} crossing")
        if name.startswith("input"):
            fraction = float(name.split("_")[1]) / 100.0
            expected = spec["start_s"] + ramp_s * (fraction if input_direction > 0 else 1.0 - fraction)
        else:
            found = [value for value in found if value > spec["end_s"]]
            if not found:
                raise ValueError(f"no {name} after launching input edge")
            expected = spec["end_s"]
        result[name] = min(found, key=lambda value: abs(value - expected))
        if name.startswith("input") and abs(result[name] - expected) > 0.2e-12:
            raise ValueError(f"input threshold {name} differs from exact PWL time")
    if kind == "dffnq":
        old = VDD if transition == "fall" else 0.0
        new = 0.0 if transition == "fall" else VDD
        # The previous capture must have established a full-rail old Q before
        # D changed and before the measured launching edge.
        before = [row[2] for row in rows if spec["start_s"] - 20e-12 <= row[0] < spec["start_s"]]
        if not before or max(abs(value - old) for value in before) > 0.01:
            raise ValueError("Q was not settled at the expected old rail before launch")
        if abs(rows[-1][2] - new) > 0.01:
            raise ValueError("Q did not settle at the expected new rail")
    result["delay_s"] = result["output_50_s"] - result["input_50_s"]
    result["physical_output_slew_s"] = abs(result["output_70_s"] - result["output_30_s"])
    result["physical_input_slew_s"] = abs(result["input_70_s"] - result["input_30_s"])
    result["output_slew_s"] = result["physical_output_slew_s"] * 0.5
    if result["delay_s"] <= 0 or result["output_slew_s"] <= 0:
        raise ValueError("non-positive reference delay or slew")
    if abs(result["physical_input_slew_s"] - 40e-12) > 0.2e-12:
        raise ValueError("input does not have the required physical 40 ps slew")
    return result


def run_reference(kind: str, root: Path, executable: str, evidence_dir: Path | None) -> dict[str, Any]:
    spec = SPECS[kind]
    result: dict[str, Any] = {
        "kind": kind, "cell": spec["cell"], "ngspice": executable,
        "supply_v": VDD, "load_f": spec["load_f"],
        "thresholds": {"delay_pct": 50, "slower_pct": 30, "upper_pct": 70, "slew_derate": 0.5},
        "input_liberty_slew_s": 20e-12, "input_physical_slew_s": 40e-12,
        "sources": [{"path": str(path), "sha256": sha256(path)} for path in source_paths(root)],
        "measurements": {}, "errors": [],
    }
    for transition in ("rise", "fall"):
        with tempfile.TemporaryDirectory(prefix="pijl-sta-ngspice-") as temporary:
            work = Path(temporary)
            waveform = work / f"{transition}.dat"
            deck = make_deck(root, kind, transition, waveform)
            deck_path = work / f"{transition}.cir"
            deck_path.write_text(deck, encoding="utf-8")
            # GF180's shipped typical library includes sm141064.spice relatively.
            cwd = variant_root(root, "gf180mcu") / "libs.tech/ngspice"
            command = [executable, "-b", str(deck_path)]
            env = os.environ.copy()
            env["PDK_ROOT"] = str(variant_root(root, "gf180mcu").parent)
            try:
                completed = subprocess.run(command, cwd=cwd, env=env, text=True,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=360, check=False)
                output = completed.stdout
            except (OSError, subprocess.TimeoutExpired) as error:
                result["errors"].append(f"{transition}: {type(error).__name__}: {error}")
                continue
            bad = [line for line in output.splitlines() if re.search(
                r"unknown model|fatal|simulation interrupted|doAnalyses: TRAN|singular matrix|no convergence", line, re.I)]
            try:
                rows = read_waveform(waveform)
                measurement = measure(rows, kind, transition)
                measurement.update(samples=len(rows), returncode=completed.returncode)
                if completed.returncode != 0 or bad:
                    raise ValueError(f"ngspice failure: returncode={completed.returncode}, diagnostics={bad}")
                result["measurements"][transition] = measurement
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                result["errors"].append(f"{transition}: {error}; ngspice diagnostics={bad}")
            if evidence_dir is not None:
                evidence_dir.mkdir(parents=True, exist_ok=True)
                (evidence_dir / f"{kind}-{transition}.cir").write_text(deck, encoding="utf-8")
                (evidence_dir / f"{kind}-{transition}.stdout.txt").write_text(output, encoding="utf-8")
                if waveform.is_file():
                    (evidence_dir / f"{kind}-{transition}.dat").write_bytes(waveform.read_bytes())
                (evidence_dir / f"{kind}-{transition}.command.json").write_text(json.dumps({"argv": command, "cwd": str(cwd)}, indent=2) + "\n", encoding="utf-8")
            result.setdefault("artifacts", {})[transition] = {
                "deck_sha256": hashlib.sha256(deck.encode()).hexdigest(),
                "stdout_sha256": hashlib.sha256(output.encode()).hexdigest(),
            }
    result["oracle_valid"] = not result["errors"] and set(result["measurements"]) == {"rise", "fall"}
    return result



def candidate_design(kind: str) -> dict[str, Any]:
    """Small explicit netlists used to produce an actual candidate report."""
    inv = "gf180mcu_fd_sc_mcu7t5v0__clkinv_1"
    dff = "gf180mcu_fd_sc_mcu7t5v0__dffnq_1"
    def endpoint(cell: str, pin: str) -> dict[str, Any]:
        return {"cell": cell, "pin": pin, "lane": 0}
    def net(name: str, driver: Any, loads: list[Any]) -> dict[str, Any]:
        return {"name": name, "drivers": [driver] if driver else [], "loads": loads}
    if kind == "clkinv":
        return {"format": "pijl-silicon-cell-netlist", "version": 1,
            "name": "oracle_clkinv", "pdk": "gf180mcu",
            "inputs": [{"name": "a", "width": 1}], "outputs": [{"name": "y", "width": 1}],
            "cells": [{"id": "u0", "kind": inv}],
            "nets": [net("a", {"pin": "a"}, [endpoint("u0", "I")]),
                     net("y", endpoint("u0", "ZN"), [{"pin": "y"}])]}
    if kind == "dffnq":
        return {"format": "pijl-silicon-cell-netlist", "version": 1,
            "name": "oracle_launch", "pdk": "gf180mcu",
            "inputs": [{"name": "clk", "width": 1}], "outputs": [{"name": "q", "width": 1}],
            "cells": [{"id": "ff", "kind": dff}],
            "nets": [net("clk", {"pin": "clk"}, [endpoint("ff", "CLKN")]),
                     net("d", {"pin": "d"}, [endpoint("ff", "D")]),
                     net("q", endpoint("ff", "Q"), [{"pin": "q"}])]}
    raise ValueError(kind)

def _candidate_arcs(report: Any, kind: str) -> tuple[dict[str, dict[str, float]], list[str]]:
    errors = []
    spec = SPECS[kind]
    if not isinstance(report, dict) or report.get("format") != "pijl-silicon-sta" or report.get("version") != 1:
        return {}, ["candidate is not pijl-silicon-sta/1"]
    if report.get("design") != spec["design"]:
        errors.append(f"candidate design must be {spec['design']}")
    expected_library = str(source_paths(Path(os.environ.get("PDK_ROOT", "/opt/pdks")))[1])
    try:
        same_library = Path(report.get("library", "")).resolve() == Path(expected_library).resolve()
    except (OSError, TypeError, ValueError):
        same_library = False
    if not same_library:
        errors.append("candidate Liberty source identity differs")
    thresholds = report.get("thresholds", {})
    expected_thresholds = {"input_threshold_pct_rise": 50, "input_threshold_pct_fall": 50,
        "output_threshold_pct_rise": 50, "output_threshold_pct_fall": 50,
        "slew_lower_threshold_pct_rise": 30, "slew_upper_threshold_pct_rise": 70,
        "slew_lower_threshold_pct_fall": 30, "slew_upper_threshold_pct_fall": 70,
        "slew_derate_from_library": "0.5"}
    for key, value in expected_thresholds.items():
        if thresholds.get(key) != value:
            errors.append(f"candidate threshold mismatch: {key}={thresholds.get(key)!r}")
    if abs(report.get("net_loads_f", {}).get(spec["output_port"], -1) - spec["load_f"]) > 1e-24:
        errors.append("candidate total output load differs")
    input_pin = "a" if kind == "clkinv" else "clk"
    for transition in ("rise", "fall"):
        try:
            reported_slew = report["pins"][input_pin][transition]["slew_s"]
        except (KeyError, TypeError):
            reported_slew = None
        if reported_slew != 20e-12:
            errors.append(f"candidate {input_pin} {transition} Liberty input slew is not 20 ps")
    arcs = {}
    prefix = f"{spec['instance']}.{spec['input']}"
    destination = f"{spec['instance']}.{spec['output']}"
    for arc in report.get("arc_delays", []):
        if arc.get("from") == prefix and arc.get("to") == destination and arc.get("cell") == spec["cell"]:
            # Every reference deck and measurement is keyed by the *output*
            # transition.  Keying an inverter by its input edge transposes
            # both arcs and can hide the error when rise/fall values agree.
            transition = arc.get("output_transition")
            if kind == "clkinv":
                expected_in = "fall" if transition == "rise" else "rise"
            else:
                # A falling-edge DFF launches on CLKN fall for both Q edges.
                # The reference deck and measurements are keyed by Q edge.
                expected_in = "fall"
            if (transition not in ("rise", "fall") or transition in arcs
                    or arc.get("input_transition") != expected_in):
                errors.append("duplicate or invalid candidate transition")
                continue
            try:
                delay, slew = float(arc["delay_s"]), float(arc["output_slew_s"])
            except (KeyError, TypeError, ValueError):
                errors.append(f"missing/non-numeric candidate {transition} arc")
                continue
            if not math.isfinite(delay) or not math.isfinite(slew) or delay <= 0 or slew <= 0:
                errors.append(f"invalid candidate {transition} delay/slew")
            arcs[transition] = {"delay_s": delay, "output_slew_s": slew,
                "extrapolated": list(arc.get("extrapolated", []))}
    if set(arcs) != {"rise", "fall"}:
        errors.append("candidate must contain exactly one launch arc per output transition")
    return arcs, errors


def compare(candidate: Any, reference: dict[str, Any], kind: str,
            relative: float = 0.10, absolute_s: float = 5e-12,
            expected_commit: str | None = None) -> dict[str, Any]:
    arcs, errors = _candidate_arcs(candidate, kind)
    provenance = candidate.get("oracle_candidate_provenance") if isinstance(candidate, dict) else None
    if expected_commit is not None and (not isinstance(provenance, dict)
            or provenance.get("commit") != expected_commit
            or not provenance.get("source_sha256")):
        errors.append("candidate source commit/provenance differs")
    oracle_valid = reference.get("oracle_valid") is True and not reference.get("errors")
    if not oracle_valid:
        errors.extend(f"oracle: {error}" for error in reference.get("errors", []))
    comparisons = []
    if oracle_valid:
        for transition in ("rise", "fall"):
            for metric in ("delay_s", "output_slew_s"):
                actual = reference["measurements"].get(transition, {}).get(metric)
                claimed = arcs.get(transition, {}).get(metric)
                if actual is None or claimed is None:
                    continue
                delta = claimed - actual
                tolerance = max(absolute_s, relative * abs(actual))
                comparisons.append({"transition": transition, "metric": metric,
                    "candidate_s": claimed, "oracle_s": actual, "delta_s": delta,
                    "tolerance_s": tolerance, "agree": abs(delta) <= tolerance,
                    "candidate_extrapolated": arcs[transition]["extrapolated"]})
    mismatches = [item for item in comparisons if not item["agree"]]
    valid = not errors and len(comparisons) == 4
    return {"schema": SCHEMA, "kind": kind,
        "candidate_valid": valid, "oracle_valid": oracle_valid,
        "agree": valid and oracle_valid and not mismatches,
        "candidate_errors": errors, "comparisons": comparisons, "mismatches": mismatches,
        "comparison_complete": len(comparisons) == 4,
        "tolerance": {"relative": relative, "absolute_s": absolute_s,
            "note": "comparison tolerance only; not a foundry accuracy or stage-pass criterion"},
        "scope": "single-edge cell launch arcs only; setup and max_clock not measured",
        "reference": reference}


def self_test() -> None:
    reference = {"oracle_valid": True, "errors": [], "measurements": {
        transition: {"delay_s": 0.1e-9, "output_slew_s": 0.2e-9}
        for transition in ("rise", "fall")}}
    candidate = {"format": "pijl-silicon-sta", "version": 1, "design": "oracle_clkinv",
        "library": str(source_paths(Path("/opt/pdks"))[1]),
        "thresholds": {"input_threshold_pct_rise": 50, "input_threshold_pct_fall": 50,
            "output_threshold_pct_rise": 50, "output_threshold_pct_fall": 50,
            "slew_lower_threshold_pct_rise": 30, "slew_upper_threshold_pct_rise": 70,
            "slew_lower_threshold_pct_fall": 30, "slew_upper_threshold_pct_fall": 70,
            "slew_derate_from_library": "0.5"},
        "net_loads_f": {"y": 3.743e-15},
        "oracle_candidate_provenance": {"commit": "control", "source_sha256": {"graph.py": "control"}},
        "pins": {"a": {transition: {"slew_s": 20e-12} for transition in ("rise", "fall")}},
        "arc_delays": [{"cell": SPECS["clkinv"]["cell"], "from": "u0.I", "to": "u0.ZN",
            "input_transition": transition, "output_transition": "fall" if transition == "rise" else "rise",
            "delay_s": 0.1e-9, "output_slew_s": 0.2e-9, "extrapolated": []}
            for transition in ("rise", "fall")]}
    ok = compare(candidate, reference, "clkinv", expected_commit="control")
    assert ok["agree"] is True and ok["candidate_valid"] and ok["oracle_valid"], ok
    bad = json.loads(json.dumps(candidate)); bad["arc_delays"][0]["delay_s"] *= 2
    assert compare(bad, reference, "clkinv")["agree"] is False
    bad = json.loads(json.dumps(candidate)); bad["arc_delays"][0]["delay_s"] = float("nan")
    assert compare(bad, reference, "clkinv")["candidate_valid"] is False
    bad = json.loads(json.dumps(candidate)); bad["net_loads_f"]["y"] *= 2
    assert compare(bad, reference, "clkinv")["candidate_valid"] is False
    bad = json.loads(json.dumps(candidate)); bad["arc_delays"] = []
    missing = compare(bad, reference, "clkinv")
    assert missing["candidate_valid"] is False and missing["comparison_complete"] is False
    bad = json.loads(json.dumps(candidate)); bad["library"] = "/tmp/wrong.lib"
    assert compare(bad, reference, "clkinv")["candidate_valid"] is False
    assert compare(candidate, reference, "clkinv", expected_commit="wrong")["candidate_valid"] is False
    broken = json.loads(json.dumps(reference)); broken["oracle_valid"] = False
    assert compare(candidate, broken, "clkinv")["agree"] is False

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("candidate", "reference", "compare", "self-test"))
    parser.add_argument("kind", nargs="?", choices=tuple(SPECS))
    parser.add_argument("candidate", nargs="?", type=Path)
    parser.add_argument("--candidate-commit")
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--ngspice", default=os.environ.get("NGSPICE") or shutil.which("ngspice") or "/usr/bin/ngspice")
    parser.add_argument("--evidence-dir", type=Path)
    parser.add_argument("--relative-tolerance", type=float, default=0.10)
    parser.add_argument("--absolute-tolerance-s", type=float, default=5e-12)
    args = parser.parse_args(argv)
    if args.mode == "self-test":
        self_test(); print("identity, mismatch, non-finite, load and failed-oracle controls passed")
        return 0
    if args.mode == "candidate":
        if args.kind is None or not args.candidate_commit:
            parser.error("candidate requires a cell kind and --candidate-commit")
        # Import the candidate only in this explicitly separate mode; the real
        # reference and comparison modes never import pijl_silicon.
        from pijl_silicon.sta import analyze
        design = candidate_design(args.kind)
        kwargs = ({"input_slew_s": 20e-12} if args.kind == "clkinv"
                  else {"input_slew_s": {"clk": 20e-12}, "clock_slew_s": 20e-12})
        report = analyze(design, "gf180mcu", output_loads_f={SPECS[args.kind]["output_port"]: SPECS[args.kind]["load_f"]}, **kwargs)
        import pijl_silicon.sta as sta_package
        source_hashes = {path.name: sha256(path) for path in sorted(Path(sta_package.__path__[0]).glob("*.py"))}
        report["oracle_candidate_provenance"] = {"commit": args.candidate_commit, "source_sha256": source_hashes}
        print(json.dumps(report, indent=2, allow_nan=False))
        return 0
    if args.kind is None or (args.mode == "compare") != (args.candidate is not None):
        parser.error("reference needs KIND; compare needs KIND CANDIDATE")
    reference = run_reference(args.kind, args.pdk_root.resolve(), args.ngspice, args.evidence_dir)
    result: dict[str, Any] = {"schema": SCHEMA, **reference}
    if args.mode == "compare":
        raw = args.candidate.read_bytes()
        candidate = json.loads(raw)
        result = compare(candidate, reference, args.kind, args.relative_tolerance, args.absolute_tolerance_s)
        result["candidate_sha256"] = hashlib.sha256(raw).hexdigest()
    text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
    print(text, end="")
    if args.evidence_dir:
        args.evidence_dir.mkdir(parents=True, exist_ok=True)
        (args.evidence_dir / f"{args.kind}-{args.mode}.json").write_text(text, encoding="utf-8")
    return 0 if (result.get("agree") if args.mode == "compare" else result.get("oracle_valid")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
