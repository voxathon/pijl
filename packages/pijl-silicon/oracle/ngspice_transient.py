#!/usr/bin/env python3
"""Independent persistent-history ngspice observations of real PDK cells.

The reference process reads no candidate simulator code.  It instantiates an
installed cell subcircuit by declared port name, drives explicit input events
with PWL sources, runs one ordinary transient analysis (no ``uic`` or invented
initial conditions), and measures every requested observation at every exact
sample time.  This is settled-level evidence, not delay/waveform agreement.

``observe`` accepts all stimulus explicitly.  ``compare`` takes the ordered
stimulus and observation requests from a candidate sequential-events report,
produces the independent observations, then invokes the candidate's strict
level comparator.  A failed or timed-out reference is invalid and never an
agreement.  Raw decks/stdout belong in an external evidence directory.

Example:
  python3 ngspice_transient.py observe --family gf180mcu \
    --cell gf180mcu_fd_sc_mcu7t5v0__dffq_1 --input D --input CLK \
    --event D=0,CLK=0 --event D=0,CLK=1 --observe Q \
    --event-period 10e-9 --sample-offset 8e-9 --evidence /tmp/dff-ref

  PYTHONPATH=/exact/candidate/src python3 ngspice_transient.py compare \
    candidate.json --evidence /tmp/dff-compare --report comparison.json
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
import time
from typing import Any, Mapping, Sequence

try:
    from environment import INSTALLED, variant_root
    from ngspice_cell_dc import (
        IDENTIFIER, NUMBER, OBSERVATION, parse_observation, parse_vector,
    )
    from ngspice_probe import SPECS
    from sim_ngspice import OSDI, _subckt_pins
except ImportError:
    from .environment import INSTALLED, variant_root
    from .ngspice_cell_dc import (
        IDENTIFIER, NUMBER, OBSERVATION, parse_observation, parse_vector,
    )
    from .ngspice_probe import SPECS
    from .sim_ngspice import OSDI, _subckt_pins

SCHEMA = "pijl-silicon-independent-transient-observations/1"
CANDIDATE_SCHEMA = "pijl-silicon-sequential-events/1"
COMPARISON_ENVELOPE = "pijl-silicon-independent-transient-comparison/1"
DIAGNOSTIC = re.compile(
    r"unknown model|simulation interrupted|fatal error|could not find|"
    r"doAnalyses:|error on line|singular matrix|no convergence|"
    r"iteration limit|gmin stepping failed|source stepping failed|"
    r"transient analysis failed|measure .* failed", re.I)


def _validate_timing(events: Sequence[Mapping[str, int]], offsets: Sequence[float],
                     period: float) -> tuple[list[float], float]:
    if not events:
        raise ValueError("at least one persistent input event is required")
    period = float(period)
    if not math.isfinite(period) or period <= 0:
        raise ValueError("event period must be finite and positive")
    samples = [float(value) for value in offsets]
    if not samples or any(not math.isfinite(value) or value <= 0 or value >= period
                          for value in samples):
        raise ValueError("sample offsets must be finite and strictly inside each event period")
    if any(left >= right for left, right in zip(samples, samples[1:])):
        raise ValueError("sample offsets must be strictly increasing")
    return samples, period


def _supplies(family: str, vdd: float) -> dict[str, tuple[str, float]]:
    if family == "gf180mcu":
        return {"VDD": ("VDD", vdd), "VNW": ("VNW", vdd),
                "VPW": ("VPW", 0.0), "VSS": ("VSS", 0.0)}
    if family == "sky130":
        return {"VPWR": ("VDD", vdd), "VPB": ("VDD", vdd),
                "VGND": ("VSS", 0.0), "VNB": ("VSS", 0.0)}
    return {"VDD": ("VDD", vdd), "VSS": ("VSS", 0.0)}


def make_deck(root: Path, family: str, cell: str, inputs: tuple[str, ...],
              events: Sequence[Mapping[str, int]],
              observations: tuple[tuple[str, str], ...], *,
              sample_offsets_s: Sequence[float], event_period_s: float,
              vdd: float | None = None, edge_s: float = 1e-12,
              osdi_root: Path = Path("/opt/ihp-osdi")) -> tuple[str, dict[str, Any]]:
    """Build one persistent real-cell transient deck and strict metadata."""
    if family not in INSTALLED:
        raise ValueError(f"unsupported family {family!r}")
    if not IDENTIFIER.fullmatch(cell):
        raise ValueError(f"invalid cell name {cell!r}")
    if not inputs or len(set(inputs)) != len(inputs):
        raise ValueError("at least one unique input pin is required")
    if any(not IDENTIFIER.fullmatch(pin) for pin in inputs):
        raise ValueError("input pins must be simple SPICE identifiers")
    if not observations or len({label for label, _ in observations}) != len(observations):
        raise ValueError("observations require unique labels")
    for label, node in observations:
        if not IDENTIFIER.fullmatch(label) or not OBSERVATION.fullmatch(node):
            raise ValueError(f"invalid observation {label}={node}")
    offsets, period = _validate_timing(events, sample_offsets_s, event_period_s)
    supply = SPECS[family]["vdd"] if vdd is None else float(vdd)
    if not math.isfinite(supply) or supply <= 0:
        raise ValueError("supply must be a positive finite voltage")
    if not math.isfinite(edge_s) or not 0 < edge_s < min(offsets):
        raise ValueError("PWL edge must be positive and shorter than every sample offset")

    item = INSTALLED[family]
    variant = variant_root(root, family)
    spec = SPECS[family]
    spice = (variant / "libs.ref" / item["library"] / "spice" /
             f"{item['library']}.spice")
    required = [spice] + [variant / rel for rel in spec["models"]]
    required += [variant / rel for rel, _ in spec["libs"]]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing real cell/model files: {missing}")
    ports = _subckt_pins(spice, cell)
    lookup = {pin.lower(): pin for pin in ports}
    driven: list[str] = []
    for pin in inputs:
        if pin.lower() not in lookup:
            raise ValueError(f"{cell}: driven input {pin!r} is not a declared port: {ports}")
        driven.append(lookup[pin.lower()])
    for index, event in enumerate(events):
        if set(event) != set(inputs):
            raise ValueError(f"event {index}: pins {sorted(event)} != requested {list(inputs)}")
        if any(type(value) is not int or value not in (0, 1) for value in event.values()):
            raise ValueError(f"event {index}: input states must be integer 0 or 1")

    supplies = _supplies(family, supply)
    binding = {pin: pin for pin in driven}
    binding.update({pin: node for pin, (node, _) in supplies.items()})
    observed_ports = {node.split(".", 1)[0].lower() for _, node in observations
                      if "." not in node}
    binding.update({pin: pin for pin in ports
                    if pin not in binding and pin.lower() in observed_ports})
    undriven = [pin for pin in ports if pin not in binding]
    if undriven:
        raise ValueError(f"{cell}: undriven/unobserved output or unknown supply ports: {undriven}; "
                         "drive every input and observe every output by declared name")

    lines = [f"* independent ngspice {family} {cell} persistent transient observations",
             "* ordinary operating-point initialization; no uic or supplied .ic",
             "* settled logic samples only, not delay or waveform agreement",
             *[f".include {variant / rel}" for rel in spec["models"]],
             *[f".lib {variant / rel} {section}" for rel, section in spec["libs"]],
             f".include {spice}",
             f"XDUT {' '.join(binding[pin] for pin in ports)} {cell}"]
    unique_supplies = {node: volts for node, volts in supplies.values()}
    lines += [f"V{node} {node} 0 {volts:.17g}"
              for node, volts in sorted(unique_supplies.items())]
    for pin in driven:
        points: list[tuple[float, float]] = []
        previous: int | None = None
        for index, event in enumerate(events):
            value = event[pin]
            start = index * period
            if previous is None:
                points.append((0.0, value * supply))
            elif value != previous:
                # Finite edges avoid an artificial zero-time discontinuity;
                # all edges end long before the first requested observation.
                points.append((start, previous * supply))
                points.append((start + edge_s, value * supply))
            previous = value
        stop = len(events) * period
        points.append((stop, previous * supply))
        pwl = " ".join(f"{time:.17g} {volts:.17g}" for time, volts in points)
        lines.append(f"V{pin} {pin} 0 PWL({pwl})")

    # Bound integration work without retiming or discarding any observation.
    # This is a settled-level check only, so a 1/20-period maximum step is
    # sufficient; it is not a delay or analog waveform accuracy claim.
    max_step = min(period / 20.0, min(offsets) / 10.0)
    stop = len(events) * period
    lines += [f".tran {max_step:.17g} {stop:.17g} 0 {max_step:.17g}",
              ".control", "set noaskquit"]
    if family == "ihp-sg13g2":
        paths = [osdi_root / f"{name}.osdi" for name in OSDI]
        absent = [str(path) for path in paths if not path.is_file()]
        if absent:
            raise FileNotFoundError(f"missing IHP OSDI libraries: {absent}")
        lines += [f"pre_osdi {path}" for path in paths]
    lines.append("run")
    for index in range(len(events)):
        for sample_index, offset in enumerate(offsets):
            at = index * period + offset
            lines.append(f"echo SEQ_{index}_{sample_index}_BEGIN")
            for observation_index, (_, node) in enumerate(observations):
                lines.append(f"meas tran M_{index}_{sample_index}_{observation_index} "
                             f"FIND v({node}) AT={at:.17g}")
            lines.append(f"echo SEQ_{index}_{sample_index}_END")
    lines += ["quit", ".endc", ".end", ""]
    metadata = {
        "family": family, "cell": cell, "ports": list(ports), "inputs": driven,
        "observations": [{"label": label, "node": node} for label, node in observations],
        "events": [dict(event) for event in events],
        "event_period_s": period, "sample_offsets_s": offsets,
        "supply_volts": supply, "edge_s": edge_s, "max_step_s": max_step,
        "cell_spice": str(spice),
        "cell_spice_sha256": hashlib.sha256(spice.read_bytes()).hexdigest(),
        "model_paths": [str(path) for path in required[1:]],
    }
    return "\n".join(lines), metadata


def parse_output(text: str, metadata: Mapping[str, Any]) -> dict[str, Any]:
    """Require one complete numeric measurement block per event/sample."""
    errors: list[str] = []
    events = metadata["events"]
    offsets = metadata["sample_offsets_s"]
    period = metadata["event_period_s"]
    observations = metadata["observations"]
    expected_markers = [(str(event), str(sample), edge)
                        for event in range(len(events))
                        for sample in range(len(offsets)) for edge in ("BEGIN", "END")]
    markers = re.findall(r"^SEQ_(\d+)_(\d+)_(BEGIN|END)\s*$", text, re.M)
    if markers != expected_markers:
        errors.append(f"result markers differ from requested sequence: {markers!r}")
    blocks = re.findall(
        r"^SEQ_(\d+)_(\d+)_BEGIN\s*$\n(.*?)^SEQ_\1_\2_END\s*$", text, re.M | re.S)
    expected_blocks = len(events) * len(offsets)
    if len(blocks) != expected_blocks:
        errors.append(f"complete result count {len(blocks)} != {expected_blocks}")
    samples: dict[tuple[int, int], dict[str, float]] = {}
    for position, (event_text, sample_text, block) in enumerate(blocks):
        event, sample = int(event_text), int(sample_text)
        expected_position = event * len(offsets) + sample
        if expected_position != position or event >= len(events) or sample >= len(offsets):
            errors.append(f"unexpected result block {event}/{sample} at position {position}")
            continue
        values: dict[str, float] = {}
        seen: set[int] = set()
        for line in block.splitlines():
            # Interactive `.meas ... FIND v(node)` emits `0#node = value`
            # when the measurement name is omitted from its output vector.
            match = re.fullmatch(
                rf"\s*M_(\d+)_(\d+)_(\d+)\s*=\s*({NUMBER})\s*", line, re.I)
            indexed = re.fullmatch(rf"\s*\d+#(\S+)\s*=\s*({NUMBER})\s*", line, re.I)
            if match:
                found_event, found_sample, observation = map(int, match.groups()[:3])
                number = match.group(4)
            elif indexed:
                found_event, found_sample = event, sample
                observation = next((i for i, item in enumerate(observations)
                                    if item["node"].lower() == indexed.group(1).lower()), -1)
                number = indexed.group(2)
            else:
                continue
            if (found_event, found_sample) != (event, sample) \
                    or not 0 <= observation < len(observations) or observation in seen:
                errors.append(f"block {event}/{sample}: unexpected or duplicate measurement {line.strip()}")
                continue
            value = float(number)
            if not math.isfinite(value):
                errors.append(f"block {event}/{sample}: nonfinite observation {observation}")
                continue
            seen.add(observation)
            values[observations[observation]["label"]] = value
        missing = [item["label"] for index, item in enumerate(observations) if index not in seen]
        if missing:
            errors.append(f"block {event}/{sample}: missing observations {missing}")
        samples[(event, sample)] = values
    for line in text.splitlines():
        if DIAGNOSTIC.search(line):
            errors.append(f"ngspice diagnostic: {line.strip()}")
    measured = []
    for index, event in enumerate(events):
        rows = []
        for sample_index, offset in enumerate(offsets):
            rows.append({"time_s": index * period + offset,
                         "observed_volts": samples.get((index, sample_index), {})})
        measured.append({"index": index,
                         "inputs": {pin: str(event[pin]) for pin in metadata["inputs"]},
                         "samples": rows})
    complete = all(set(sample["observed_volts"]) == {item["label"] for item in observations}
                   for row in measured for sample in row["samples"])
    return {"valid": not errors and len(blocks) == expected_blocks and complete,
            "errors": errors, "measured": measured}


def _base_invalid(metadata: Mapping[str, Any] | None, family: str | None = None,
                  cell: str | None = None) -> dict[str, Any]:
    metadata = metadata or {}
    return {"schema": SCHEMA, "valid": False, "family": family or metadata.get("family"),
            "cell": cell or metadata.get("cell"), "inputs": metadata.get("inputs", []),
            "observations": metadata.get("observations", []),
            "event_period_s": metadata.get("event_period_s"),
            "sample_offsets_s": metadata.get("sample_offsets_s", []),
            "measured": []}


def reference(root: Path, family: str, cell: str, inputs: tuple[str, ...],
              events: Sequence[Mapping[str, int]],
              observations: tuple[tuple[str, str], ...], *,
              sample_offsets_s: Sequence[float], event_period_s: float,
              executable: str = "ngspice", evidence: Path | None = None,
              timeout_s: float = 240.0, vdd: float | None = None,
              edge_s: float = 1e-12,
              osdi_root: Path = Path("/opt/ihp-osdi")) -> dict[str, Any]:
    """Execute ngspice once; preserve timeout, process and parser failures."""
    deck, metadata = make_deck(
        root, family, cell, inputs, events, observations,
        sample_offsets_s=sample_offsets_s, event_period_s=event_period_s,
        vdd=vdd, edge_s=edge_s, osdi_root=osdi_root)
    if not math.isfinite(timeout_s) or timeout_s <= 0:
        raise ValueError("timeout must be finite and positive")
    started = time.monotonic()
    spec = SPECS[family]
    run_dir = variant_root(root, family) / "libs.tech/ngspice" if spec["cwd_relative"] else None
    command = [executable, "-b", "reference.cir"]
    result: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="pijl-transient-") as temporary:
        work = Path(temporary)
        path = work / "reference.cir"
        path.write_text(deck, encoding="utf-8")
        cwd = run_dir or work
        command = [executable, "-b", str(path)]
        environment = os.environ.copy()
        environment["PDK_ROOT"] = str(variant_root(root, family).parent)
        environment["PDK"] = INSTALLED[family]["variant"]
        text = ""
        returncode: int | None = None
        timed_out = False
        try:
            completed = subprocess.run(
                command, cwd=cwd, env=environment, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=timeout_s, check=False)
            text = completed.stdout
            returncode = completed.returncode
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            output = exc.stdout or ""
            text = output.decode(errors="replace") if isinstance(output, bytes) else output
            errors = [f"TimeoutExpired: ngspice exceeded {timeout_s:.17g} s; no observations are valid"]
        except OSError as exc:
            errors = [f"{type(exc).__name__}: {exc}"]
        parsed: dict[str, Any] = {"valid": False, "measured": []}
        if not timed_out and returncode is not None:
            parsed = parse_output(text, metadata)
            errors = list(parsed["errors"])
            if returncode != 0:
                errors.append(f"ngspice exit status {returncode}")
        result.update(_base_invalid(metadata))
        result.update({"valid": bool(parsed["valid"] and returncode == 0 and not timed_out),
                       "errors": errors, "measured": parsed["measured"]})
        result.update(metadata)
        result.update({
            "schema": SCHEMA, "command": command, "cwd": str(cwd),
            "returncode": returncode, "timed_out": timed_out,
            "timeout_s": timeout_s, "elapsed_s": time.monotonic() - started,
            "analysis": "independent-persistent-transient-settled-levels-not-delay-or-waveform",
            "initialization": "ordinary-ngspice-operating-point-no-uic-no-user-ic",
            "deck_sha256": hashlib.sha256(deck.encode()).hexdigest(),
            "output_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "output_tail": text[-50000:],
        })
        if evidence:
            evidence.mkdir(parents=True, exist_ok=True)
            (evidence / "reference.cir").write_text(deck, encoding="utf-8")
            (evidence / "ngspice.stdout.txt").write_text(text, encoding="utf-8")
            (evidence / "command.json").write_text(json.dumps(
                {"command": command, "cwd": str(cwd), "timeout_s": timeout_s}, indent=2) + "\n",
                encoding="utf-8")
    return result


def _candidate_request(candidate: Mapping[str, Any]) -> dict[str, Any]:
    if candidate.get("schema") != CANDIDATE_SCHEMA:
        raise ValueError(f"candidate schema is not {CANDIDATE_SCHEMA}")
    inputs = candidate.get("inputs")
    observations = candidate.get("observations")
    rows = candidate.get("measured")
    if not isinstance(inputs, list) or not all(isinstance(pin, str) for pin in inputs):
        raise ValueError("candidate inputs must be a string array")
    if not isinstance(observations, list) or not observations:
        raise ValueError("candidate observations must be a nonempty array")
    if not isinstance(rows, list) or not rows:
        raise ValueError("candidate measured rows must be a nonempty array")
    events = []
    for index, row in enumerate(rows):
        if row.get("index") != index or not isinstance(row.get("inputs"), dict):
            raise ValueError(f"candidate event {index}: malformed index/inputs")
        event = {}
        for pin in inputs:
            value = row["inputs"].get(pin)
            if value not in ("0", "1") or set(row["inputs"]) != set(inputs):
                raise ValueError(f"candidate event {index}: inputs must be exact binary strings")
            event[pin] = int(value)
        events.append(event)
    observe = []
    for item in observations:
        if not isinstance(item, dict) or set(item) != {"label", "node"}:
            raise ValueError("candidate observations must contain exactly label/node")
        observe.append((item["label"], item["node"]))
    return {"family": candidate.get("family"), "cell": candidate.get("cell"),
            "inputs": tuple(inputs), "events": events, "observations": tuple(observe),
            "event_period_s": candidate.get("event_period_s"),
            "sample_offsets_s": candidate.get("sample_offsets_s")}


def compare(root: Path, candidate: Mapping[str, Any], *, executable: str = "ngspice",
            evidence: Path | None = None, timeout_s: float = 240.0,
            vdd: float | None = None, edge_s: float = 1e-12,
            osdi_root: Path = Path("/opt/ihp-osdi")) -> dict[str, Any]:
    """Generate independent observations, then use the strict candidate comparator."""
    request = _candidate_request(candidate)
    reference_report = reference(
        root, request["family"], request["cell"], request["inputs"],
        request["events"], request["observations"],
        sample_offsets_s=request["sample_offsets_s"],
        event_period_s=request["event_period_s"], executable=executable,
        evidence=evidence, timeout_s=timeout_s, vdd=vdd, edge_s=edge_s,
        osdi_root=osdi_root)
    comparison: dict[str, Any] | None = None
    comparison_error: str | None = None
    if reference_report["valid"]:
        try:
            from pijl_silicon.sim.transient import compare_transient_levels
            supply = reference_report["supply_volts"]
            comparison = compare_transient_levels(
                candidate, reference_report,
                low_volts=0.2 * supply, high_volts=0.8 * supply)
        except Exception as exc:
            comparison_error = f"{type(exc).__name__}: {exc}"
    else:
        comparison_error = "independent reference invalid; strict comparison unavailable"
    return {"schema": COMPARISON_ENVELOPE,
            "analysis": "settled-levels-only-not-delay-waveform-or-analog-power-up-agreement",
            "candidate_schema": candidate.get("schema"),
            "reference_valid": reference_report["valid"],
            "agree": bool(comparison and comparison["all_levels_match"]),
            "comparison_error": comparison_error,
            "comparison": comparison, "reference": reference_report}


def _write_report(path: Path | None, text: str) -> None:
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = parser.add_subparsers(dest="mode", required=True)

    def common(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--pdk-root", type=Path,
                         default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
        sub.add_argument("--ngspice", default=shutil.which("ngspice") or "ngspice")
        sub.add_argument("--osdi-root", type=Path, default=Path("/opt/ihp-osdi"))
        sub.add_argument("--timeout", type=float, default=240.0)
        sub.add_argument("--supply", type=float)
        sub.add_argument("--edge", type=float, default=1e-12)
        sub.add_argument("--evidence", type=Path)
        sub.add_argument("--report", type=Path)

    observe = subparsers.add_parser("observe")
    common(observe)
    observe.add_argument("--family", required=True, choices=sorted(INSTALLED))
    observe.add_argument("--cell", required=True)
    observe.add_argument("--input", action="append", required=True, dest="inputs")
    observe.add_argument("--event", action="append", required=True,
                         help="Complete PIN=0/1 mapping; repeat in persistent order")
    observe.add_argument("--observe", action="append", required=True,
                         help="Node or LABEL=node, including XDUT.internal; repeat")
    observe.add_argument("--event-period", type=float, required=True)
    observe.add_argument("--sample-offset", type=float, action="append", required=True)

    comparison = subparsers.add_parser("compare")
    common(comparison)
    comparison.add_argument("candidate", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.mode == "observe":
            events = [parse_vector(item) for item in args.event]
            observations = tuple(parse_observation(item) for item in args.observe)
            result = reference(
                args.pdk_root.resolve(), args.family, args.cell, tuple(args.inputs),
                events, observations, sample_offsets_s=args.sample_offset,
                event_period_s=args.event_period, executable=args.ngspice,
                evidence=args.evidence, timeout_s=args.timeout, vdd=args.supply,
                edge_s=args.edge, osdi_root=args.osdi_root)
        else:
            candidate = json.loads(args.candidate.read_text(encoding="utf-8"))
            result = compare(args.pdk_root.resolve(), candidate,
                executable=args.ngspice, evidence=args.evidence, timeout_s=args.timeout,
                vdd=args.supply, edge_s=args.edge, osdi_root=args.osdi_root)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        result = {"schema": SCHEMA if args.mode == "observe" else COMPARISON_ENVELOPE,
                  "valid": False if args.mode == "observe" else None,
                  "agree": False if args.mode == "compare" else None,
                  "errors": [f"{type(exc).__name__}: {exc}"]}
    text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
    print(text, end="")
    _write_report(args.report, text)
    if args.mode == "observe":
        return 0 if result.get("valid") is True else 1
    return 0 if result.get("agree") is True else 1


if __name__ == "__main__":
    raise SystemExit(main())
