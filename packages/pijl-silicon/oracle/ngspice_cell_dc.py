#!/usr/bin/env python3
"""Run named real standard cells through independent ngspice DC references.

The selected cell, driven input pins, ordered input vectors and observed
external/internal nodes are command-line data, not a cell registry.  The
installed PDK SPICE subcircuit is instantiated by declared port name.  No
pijl-silicon simulator code or candidate result is imported or read here.

Each vector is an independent DC operating point.  This does NOT establish a
sequential cell's latch/flip-flop truth table or dynamic behavior: retained
state needs a transient stimulus and history.  Intermediate and converged DC
values are retained without logic-level normalization.

Example GF180 latch observation (raw evidence and report outside the repo):
  python3 ngspice_cell_dc.py --family gf180mcu \
    --cell gf180mcu_fd_sc_mcu7t5v0__latq_1 --input D --input E \
    --observe Q --observe storage=XDUT.net5 --observe complement=XDUT.net6 \
    --vector D=0,E=0 --vector D=1,E=0 --vector D=0,E=1 --vector D=1,E=1 \
    --evidence /tmp/latq-dc --report /tmp/latq-dc/report.json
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
    from environment import INSTALLED, variant_root
    from ngspice_probe import SPECS
    from sim_ngspice import OSDI, _subckt_pins
except ImportError:
    from .environment import INSTALLED, variant_root
    from .ngspice_probe import SPECS
    from .sim_ngspice import OSDI, _subckt_pins

SCHEMA = "pijl-silicon-ngspice-real-cell-dc/1"
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?"
IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
OBSERVATION = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$")


def parse_vector(text: str) -> dict[str, int]:
    """Parse one complete ordered PIN=0/1 mapping, rejecting duplicates."""
    if not text:
        raise ValueError("empty vector")
    vector: dict[str, int] = {}
    for item in text.split(","):
        match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)=([01])", item)
        if not match:
            raise ValueError(f"invalid vector item {item!r}; expected PIN=0 or PIN=1")
        pin, value = match.groups()
        if pin in vector:
            raise ValueError(f"duplicate input {pin!r} in vector")
        vector[pin] = int(value)
    return vector


def parse_observation(text: str) -> tuple[str, str]:
    """Return output label and SPICE node expression without a v() wrapper."""
    label, separator, node = text.partition("=")
    if not separator:
        label = node = text
    if not IDENTIFIER.fullmatch(label) or not OBSERVATION.fullmatch(node):
        raise ValueError(f"invalid observation {text!r}; use LABEL=instance.node")
    return label, node


def _declared_ports(path: Path, cell: str) -> tuple[str, ...]:
    return _subckt_pins(path, cell)


def make_deck(root: Path, family: str, cell: str, inputs: tuple[str, ...],
              vectors: list[dict[str, int]], observations: tuple[tuple[str, str], ...],
              vdd: float | None = None,
              osdi_root: Path = Path("/opt/ihp-osdi")) -> tuple[str, dict[str, Any]]:
    """Build a real-cell deck; return it with its independent input metadata."""
    if family not in INSTALLED:
        raise ValueError(f"unsupported family {family!r}")
    if not IDENTIFIER.fullmatch(cell):
        raise ValueError(f"invalid cell name {cell!r}")
    if not inputs or len(set(inputs)) != len(inputs):
        raise ValueError("at least one unique input pin is required")
    if any(not IDENTIFIER.fullmatch(pin) for pin in inputs):
        raise ValueError("input pins must be simple SPICE identifiers")
    if not vectors:
        raise ValueError("at least one explicit vector is required")
    if not observations or len({label for label, _ in observations}) != len(observations):
        raise ValueError("observations require unique labels")
    supply = SPECS[family]["vdd"] if vdd is None else float(vdd)
    if not math.isfinite(supply) or supply <= 0:
        raise ValueError("supply must be a positive finite voltage")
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
    ports = _declared_ports(spice, cell)
    lookup = {pin.lower(): pin for pin in ports}
    driven = []
    for pin in inputs:
        if pin.lower() not in lookup:
            raise ValueError(f"{cell}: driven input {pin!r} is not a declared port: {ports}")
        driven.append(lookup[pin.lower()])
    for index, vector in enumerate(vectors):
        if set(vector) != set(inputs):
            raise ValueError(f"vector {index}: pins {sorted(vector)} != requested {list(inputs)}")
        if any(type(value) is not int or value not in (0, 1) for value in vector.values()):
            raise ValueError(f"vector {index}: input states must be integer 0 or 1")
    if family == "gf180mcu":
        supplies = {"VDD": ("VDD", supply), "VNW": ("VNW", supply),
                    "VPW": ("VPW", 0.0), "VSS": ("VSS", 0.0)}
    elif family == "sky130":
        supplies = {"VPWR": ("VDD", supply), "VPB": ("VDD", supply),
                    "VGND": ("VSS", 0.0), "VNB": ("VSS", 0.0)}
    else:
        supplies = {"VDD": ("VDD", supply), "VSS": ("VSS", 0.0)}
    binding = {pin: pin for pin in driven}
    binding.update({pin: node for pin, (node, _) in supplies.items()})
    observed_ports = {node.split(".", 1)[0].lower() for _, node in observations
                      if "." not in node}
    binding.update({pin: pin for pin in ports if pin not in binding and pin.lower() in observed_ports})
    undriven = [pin for pin in ports if pin not in binding]
    if undriven:
        raise ValueError(f"{cell}: undriven/unobserved output or unknown supply ports: {undriven}; "
                         "drive every input and observe every output by declared name")
    lines = [f"* independent ngspice {family} {cell} real-cell DC reference",
             "* independent operating points only; not sequential/dynamic truth",
             *[f".include {variant / rel}" for rel in spec["models"]],
             *[f".lib {variant / rel} {section}" for rel, section in spec["libs"]],
             f".include {spice}",
             f"XDUT {' '.join(binding[pin] for pin in ports)} {cell}"]
    unique_supplies = {node: volts for node, volts in supplies.values()}
    lines += [f"V{node} {node} 0 {volts:.17g}" for node, volts in sorted(unique_supplies.items())]
    lines += [f"V{pin} {pin} 0 0" for pin in driven]
    lines += [".control", "set noaskquit"]
    if family == "ihp-sg13g2":
        paths = [osdi_root / f"{name}.osdi" for name in OSDI]
        absent = [str(path) for path in paths if not path.is_file()]
        if absent:
            raise FileNotFoundError(f"missing IHP OSDI libraries: {absent}")
        lines += [f"pre_osdi {path}" for path in paths]
    for index, vector in enumerate(vectors):
        lines += [f"alter @V{pin}[dc]={vector[pin] * supply:.17g}" for pin in driven]
        lines += ["op", f"echo CELLDC_{index}_BEGIN"]
        lines += [f"print v({pin})" for pin in driven]
        lines += [f"print v({node})" for _, node in observations]
        lines += [f"echo CELLDC_{index}_END"]
    lines += ["quit", ".endc", ".end", ""]
    metadata = {"cell": cell, "ports": list(ports), "inputs": driven,
                "observations": [{"label": label, "node": node} for label, node in observations],
                "vectors": [dict(vector) for vector in vectors], "supply_volts": supply,
                "cell_spice": str(spice), "cell_spice_sha256": hashlib.sha256(spice.read_bytes()).hexdigest(),
                "model_paths": [str(path) for path in required[1:]]}
    return "\n".join(lines), metadata


def parse_output(text: str, metadata: dict[str, Any]) -> dict[str, Any]:
    """Require exactly one complete numeric block per requested vector."""
    errors: list[str] = []
    vectors = metadata["vectors"]
    markers = re.findall(r"^CELLDC_(\d+)_(BEGIN|END)\s*$", text, re.M)
    expected_markers = [(str(index), edge) for index in range(len(vectors)) for edge in ("BEGIN", "END")]
    if markers != expected_markers:
        errors.append(f"result markers differ from requested sequence: {markers!r}")
    blocks = re.findall(r"^CELLDC_(\d+)_BEGIN\s*$\n(.*?)^CELLDC_\1_END\s*$", text, re.M | re.S)
    if len(blocks) != len(vectors):
        errors.append(f"complete result count {len(blocks)} != {len(vectors)}")
    measured: list[dict[str, Any]] = []
    observations = metadata["observations"]
    for position, (number, block) in enumerate(blocks):
        index = int(number)
        if index != position or index >= len(vectors):
            errors.append(f"unexpected result block {number} at position {position}")
            continue
        fields: dict[str, float] = {}
        for line in block.splitlines():
            match = re.fullmatch(rf"\s*v\(([^)]+)\)\s*=\s*({NUMBER})\s*", line, re.I)
            if match:
                node = match.group(1).lower()
                if node in fields:
                    errors.append(f"block {index}: duplicate v({node})")
                value = float(match.group(2))
                if not math.isfinite(value):
                    errors.append(f"block {index}: nonfinite v({node})")
                fields[node] = value
        input_values = {}
        for pin in metadata["inputs"]:
            if pin.lower() not in fields:
                errors.append(f"block {index}: missing driven input v({pin})")
                continue
            actual = fields[pin.lower()]
            expected = vectors[index][pin] * metadata["supply_volts"]
            if abs(actual - expected) > max(1e-6, 1e-6 * metadata["supply_volts"]):
                errors.append(f"block {index}: {pin} expected {expected}, got {actual}")
            input_values[pin] = actual
        values = {}
        for item in observations:
            node = item["node"].lower()
            if node not in fields:
                errors.append(f"block {index}: missing observation v({item['node']})")
            else:
                values[item["label"]] = fields[node]
        measured.append({"index": index, "inputs": dict(vectors[index]),
                         "input_volts": input_values, "observed_volts": values})
    for line in text.splitlines():
        if re.search(r"unknown model|simulation interrupted|fatal error|could not find|"
                     r"doAnalyses:|error on line|singular matrix|no convergence|"
                     r"iteration limit|gmin stepping failed|source stepping failed", line, re.I):
            errors.append(f"ngspice diagnostic: {line.strip()}")
    return {"valid": not errors and len(measured) == len(vectors),
            "errors": errors, "measured": measured,
            "supply_volts": metadata["supply_volts"]}


def reference(root: Path, family: str, cell: str, inputs: tuple[str, ...],
              vectors: list[dict[str, int]], observations: tuple[tuple[str, str], ...],
              executable: str = "ngspice", evidence: Path | None = None,
              vdd: float | None = None, osdi_root: Path = Path("/opt/ihp-osdi")) -> dict[str, Any]:
    deck, metadata = make_deck(root, family, cell, inputs, vectors, observations, vdd, osdi_root)
    spec = SPECS[family]
    run_dir = variant_root(root, family) / "libs.tech/ngspice" if spec["cwd_relative"] else None
    with tempfile.TemporaryDirectory(prefix="pijl-celldc-") as temporary:
        path = Path(temporary) / "reference.cir"
        path.write_text(deck, encoding="utf-8")
        command = [executable, "-b", str(path)]
        try:
            run = subprocess.run(command, cwd=run_dir or temporary, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=240, check=False)
            text, returncode = run.stdout, run.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            text, returncode = "", None
            parsed = {"valid": False, "errors": [f"{type(exc).__name__}: {exc}"],
                      "measured": [], "supply_volts": metadata["supply_volts"]}
        else:
            parsed = parse_output(text, metadata)
            if returncode != 0:
                parsed["errors"].append(f"ngspice exit status {returncode}")
                parsed["valid"] = False
    result = {**parsed, "schema": SCHEMA, "family": family, **metadata,
              "command": command, "cwd": str(run_dir) if run_dir else None,
              "returncode": returncode,
              "analysis": "independent-dc-operating-points-not-sequential-or-dynamic-truth",
              "output_sha256": hashlib.sha256(text.encode()).hexdigest(),
              "deck_sha256": hashlib.sha256(deck.encode()).hexdigest(),
              "output_tail": text[-50000:]}
    if evidence:
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "reference.cir").write_text(deck, encoding="utf-8")
        (evidence / "ngspice.stdout.txt").write_text(text, encoding="utf-8")
        (evidence / "command.json").write_text(json.dumps(
            {"command": command, "cwd": result["cwd"]}, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--family", required=True, choices=sorted(INSTALLED))
    parser.add_argument("--cell", required=True)
    parser.add_argument("--input", action="append", required=True, dest="inputs",
                        help="Driven declared cell port; repeat in vector order")
    parser.add_argument("--vector", action="append", required=True,
                        help="Explicit PIN=0/1 comma-separated mapping; repeat per DC point")
    parser.add_argument("--observe", action="append", required=True,
                        help="Node or LABEL=node, e.g. Q or storage=XDUT.net5; repeat")
    parser.add_argument("--supply", type=float, help="Override family default VDD (default: PDK probe value)")
    parser.add_argument("--ngspice", default=shutil.which("ngspice") or "ngspice")
    parser.add_argument("--osdi-root", type=Path, default=Path("/opt/ihp-osdi"))
    parser.add_argument("--evidence", type=Path, help="External directory for raw stdout/deck/argv")
    parser.add_argument("--report", type=Path, help="Also write this JSON report to an external path")
    args = parser.parse_args(argv)
    try:
        vectors = [parse_vector(item) for item in args.vector]
        observations = tuple(parse_observation(item) for item in args.observe)
        result = reference(args.pdk_root.resolve(), args.family, args.cell,
                           tuple(args.inputs), vectors, observations, args.ngspice,
                           args.evidence, args.supply, args.osdi_root)
    except (OSError, ValueError) as exc:
        result = {"schema": SCHEMA, "valid": False,
                  "errors": [f"{type(exc).__name__}: {exc}"], "measured": []}
    text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
    print(text, end="")
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    return 0 if result.get("valid") else 1


if __name__ == "__main__":
    raise SystemExit(main())
