#!/usr/bin/env python3
"""Independent ngspice reference and comparator for candidate switch vectors.

No candidate code is imported here.  Candidate JSON is produced by a separate
exact-source ``python -m pijl_silicon.sim`` process.  Real foundry cell models
are evaluated by ngspice; both execution results remain independently visible.
This is agreement evidence, not a frozen fixture, timing result or sign-off.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

from environment import INSTALLED, variant_root
from ngspice_probe import SPECS
from sim_contract import SCHEMA, assembled_report, compare_logical, make_reference_vectors

CELLS = {
    "gf180mcu": {
        "inv": ("gf180mcu_fd_sc_mcu7t5v0__inv_1", ("I",), "ZN", 1.8),
        "nand2": ("gf180mcu_fd_sc_mcu7t5v0__nand2_1", ("A1", "A2"), "ZN", 1.8),
    },
    "sky130": {
        "inv": ("sky130_fd_sc_hd__inv_1", ("A",), "Y", 1.8),
        "nand2": ("sky130_fd_sc_hd__nand2_1", ("A", "B"), "Y", 1.8),
    },
    "ihp-sg13g2": {
        "inv": ("sg13g2_inv_1", ("A",), "Y", 1.2),
        "nand2": ("sg13g2_nand2_1", ("A", "B"), "Y", 1.2),
    },
}
OSDI = ("psp103", "psp103_nqs", "r3_cmc", "mosvar", "cap_cmomi", "cap_cmomf")


def vectors_for(inputs: tuple[str, ...]) -> list[dict[str, int]]:
    # LSB-first pin order gives 00,10,01,11 for two pins, matching sim tests.
    return [{pin: (index >> bit) & 1 for bit, pin in enumerate(inputs)}
            for index in range(1 << len(inputs))]


def make_deck(root: Path, family: str, kind: str,
              osdi_root: Path = Path("/opt/ihp-osdi")) -> tuple[str, list[dict[str, int]]]:
    cell, inputs, output, vdd = CELLS[family][kind]
    item = INSTALLED[family]
    variant = variant_root(root, family)
    spec = SPECS[family]
    spice = variant / "libs.ref" / item["library"] / "spice" / f"{item['library']}.spice"
    required = [spice] + [variant / rel for rel in spec["models"]] + [variant / rel for rel, _ in spec["libs"]]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing real cell/model files: {missing}")
    # Bind by declared pin names, never by assumed cell port position.
    binding = {pin: pin for pin in (*inputs, output)}
    supplies: dict[str, tuple[str, float]] = {}
    if family == "gf180mcu":
        supplies = {"VDD": ("VDD", vdd), "VNW": ("VNW", vdd),
                    "VPW": ("VPW", 0.0), "VSS": ("VSS", 0.0)}
    elif family == "sky130":
        supplies = {"VPWR": ("VDD", vdd), "VPB": ("VDD", vdd),
                    "VGND": ("VSS", 0.0), "VNB": ("VSS", 0.0)}
    else:
        supplies = {"VDD": ("VDD", vdd), "VSS": ("VSS", 0.0)}
    binding.update({pin: node for pin, (node, _) in supplies.items()})
    lines = [f"* independent ngspice {family} {kind} DC logical reference",
             *[f".include {variant / rel}" for rel in spec["models"]],
             *[f".lib {variant / rel} {section}" for rel, section in spec["libs"]],
             f".include {spice}",
             f"XDUT {' '.join(binding[pin] for pin in _subckt_pins(spice, cell))} {cell}"]
    lines += [f"V{node} {node} 0 {volts}" for node, volts in
              sorted({node: (node, volts) for node, volts in supplies.values()}.values())]
    lines += [f"V{pin} {pin} 0 0" for pin in inputs]
    lines += [".control", "set noaskquit"]
    if family == "ihp-sg13g2":
        paths = [osdi_root / f"{name}.osdi" for name in OSDI]
        absent = [str(path) for path in paths if not path.is_file()]
        if absent:
            raise FileNotFoundError(f"missing IHP OSDI libraries: {absent}")
        lines += [f"pre_osdi {path}" for path in paths]
    vectors = vectors_for(inputs)
    for index, vector in enumerate(vectors):
        lines += [f"alter @V{pin}[dc]={vector[pin] * vdd}" for pin in inputs]
        lines += ["op", f"echo SIMREF_{index}_BEGIN"]
        lines += [f"print v({pin})" for pin in inputs]
        lines += [f"print v({output})", f"echo SIMREF_{index}_END"]
    lines += ["quit", ".endc", ".end", ""]
    return "\n".join(lines), vectors


def _subckt_pins(path: Path, cell: str) -> tuple[str, ...]:
    """Read only the selected cell declaration for safe named-pin binding."""
    pattern = re.compile(r"^\s*\.subckt\s+(\S+)(.*)$", re.I)
    for raw in path.read_text(encoding="utf-8").splitlines():
        match = pattern.match(raw)
        if match and match.group(1).lower() == cell.lower():
            pins = match.group(2).split()
            if not pins:
                raise ValueError(f"{cell}: empty subcircuit pin list")
            return tuple(pins)
    raise ValueError(f"{cell}: selected subcircuit declaration not found in {path}")


_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?"


def parse_ngspice(text: str, expected: list[dict[str, int]], inputs: tuple[str, ...],
                  output: str, vdd: float) -> dict[str, Any]:
    """Strict marker parser: exactly one complete block per requested vector."""
    errors: list[str] = []
    markers = re.findall(r"^SIMREF_(\d+)_(BEGIN|END)\s*$", text, re.M)
    expected_markers = [(str(i), edge) for i in range(len(expected)) for edge in ("BEGIN", "END")]
    if markers != expected_markers:
        errors.append(f"result markers differ from requested sequence: {markers!r}")
    blocks = re.findall(r"^SIMREF_(\d+)_BEGIN\s*$\n(.*?)^SIMREF_\1_END\s*$", text, re.M | re.S)
    if len(blocks) != len(expected):
        errors.append(f"complete result count {len(blocks)} != {len(expected)}")
    measured = []
    for index, (number, block) in enumerate(blocks):
        if int(number) != index:
            errors.append(f"result block {number} at position {index}")
            continue
        fields: dict[str, float] = {}
        for line in block.splitlines():
            match = re.fullmatch(rf"\s*v\(([^)]+)\)\s*=\s*({_NUMBER})\s*", line, re.I)
            if match:
                pin = match.group(1).lower()
                if pin in fields:
                    errors.append(f"block {index}: duplicate v({pin})")
                fields[pin] = float(match.group(2))
        needed = [*inputs, output]
        if any(pin.lower() not in fields for pin in needed):
            errors.append(f"block {index}: missing voltages for {needed}: {sorted(fields)}")
            continue
        vector = expected[index]
        for pin in inputs:
            actual = fields[pin.lower()]
            if abs(actual - vector[pin] * vdd) > max(1e-6, 1e-6 * vdd):
                errors.append(f"block {index}: input {pin} expected {vector[pin] * vdd}, got {actual}")
        measured.append({"inputs": dict(vector), "output_volts": fields[output.lower()]})
    # Exit zero is not enough; preserve common model/abort failures explicitly.
    for line in text.splitlines():
        if re.search(r"unknown model|simulation interrupted|fatal error|could not find|doAnalyses:|error on line", line, re.I):
            errors.append(f"ngspice diagnostic: {line.strip()}")
    logical = make_reference_vectors(measured, inputs, output, vdd)
    errors.extend(logical["errors"])
    return {"valid": not errors and len(measured) == len(expected),
            "errors": errors, "measured": measured,
            "vectors": logical["vectors"], "vdd": vdd}


def reference(root: Path, family: str, kind: str, executable: str = "ngspice",
              evidence: Path | None = None, osdi_root: Path = Path("/opt/ihp-osdi")) -> dict[str, Any]:
    cell, inputs, output, vdd = CELLS[family][kind]
    deck, expected = make_deck(root, family, kind, osdi_root)
    spec = SPECS[family]
    run_dir = variant_root(root, family) / "libs.tech/ngspice" if spec["cwd_relative"] else None
    with tempfile.TemporaryDirectory(prefix="pijl-simref-") as temporary:
        path = Path(temporary) / "reference.cir"
        path.write_text(deck, encoding="utf-8")
        command = [executable, "-b", str(path)]
        try:
            run = subprocess.run(command, cwd=run_dir or temporary, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=240, check=False)
            text, returncode = run.stdout, run.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"valid": False, "errors": [f"{type(exc).__name__}: {exc}"],
                    "measured": [], "vectors": [], "vdd": vdd,
                    "deck_sha256": hashlib.sha256(deck.encode()).hexdigest()}
    parsed = parse_ngspice(text, expected, inputs, output, vdd)
    if returncode != 0:
        parsed["errors"].append(f"ngspice exit status {returncode}")
        parsed["valid"] = False
    parsed.update(cell=cell, family=family, kind=kind, command=command,
                  returncode=returncode, output_sha256=hashlib.sha256(text.encode()).hexdigest(),
                  deck_sha256=hashlib.sha256(deck.encode()).hexdigest(), output_tail=text[-30000:])
    if evidence:
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / f"{family}-{kind}.ngspice.txt").write_text(text, encoding="utf-8")
        (evidence / f"{family}-{kind}.cir").write_text(deck, encoding="utf-8")
    return parsed


def candidate_to_logical(data: Any, inputs: tuple[str, ...], output: str) -> tuple[list[dict] | None, bool, list[str]]:
    """Independently extract the candidate's ordered events without normalization."""
    errors: list[str] = []
    if not isinstance(data, dict) or data.get("schema") != "pijl-silicon-sim-vectors/1":
        return None, False, ["candidate schema is not pijl-silicon-sim-vectors/1"]
    if type(data.get("ok")) is not bool or not data["ok"]:
        errors.append("candidate engine did not report ok=true")
    if not isinstance(data.get("events"), list):
        return None, False, errors + ["candidate events is not an array"]
    rows = []
    for index, event in enumerate(data["events"]):
        if not isinstance(event, dict) or not isinstance(event.get("inputs"), dict) \
                or not isinstance(event.get("outputs"), dict) or type(event.get("index")) is not int \
                or event.get("index") != index or event.get("converged") is not True:
            errors.append(f"candidate event {index}: malformed, reordered or unconverged")
            continue
        supplied = event["inputs"]
        # The sim adapter may preserve event time metadata, not a logic pin.
        supplied = {pin: value for pin, value in supplied.items() if pin != "time"}
        states = {}
        for pin in inputs:
            value = supplied.get(pin)
            states[pin] = str(value) if not isinstance(value, bool) and value in (0, 1, "0", "1") else value
        if set(supplied) != set(inputs):
            errors.append(f"candidate event {index}: inputs {sorted(supplied)} != {list(inputs)}")
        if set(event["outputs"]) != {output}:
            errors.append(f"candidate event {index}: outputs {sorted(event['outputs'])} != [{output!r}]")
            continue
        rows.append({"inputs": states, "output": event["outputs"][output]})
    return rows, not errors, errors


def compare(root: Path, family: str, kind: str, candidate_path: Path,
            executable: str = "ngspice", evidence: Path | None = None) -> dict[str, Any]:
    from sim_contract import load_json
    cell, inputs, output, vdd = CELLS[family][kind]
    oracle = reference(root, family, kind, executable, evidence)
    candidate_errors: list[str] = []
    try:
        candidate_data = load_json(candidate_path)
        rows, candidate_valid, candidate_errors = candidate_to_logical(candidate_data, inputs, output)
    except Exception as exc:
        candidate_data, rows, candidate_valid = None, None, False
        candidate_errors = [f"{type(exc).__name__}: {exc}"]
    oracle_comparison = {"valid": oracle["valid"], "vectors": oracle["vectors"]}
    result = compare_logical(rows if rows is not None else [], oracle_comparison, inputs, output)
    result["candidate_valid"] = bool(result["candidate_valid"] and candidate_valid)
    result["errors"] = candidate_errors + result["errors"] + oracle["errors"]
    # Identity checks below append further errors after this initial list.
    result["agree"] = bool(result["candidate_valid"] and result["oracle_valid"] and not result["mismatches"])
    if not isinstance(candidate_data, dict) or candidate_data.get("pdk") != family or candidate_data.get("cell") != cell:
        candidate_valid = False
        candidate_errors.append(f"candidate identity must be {family}/{cell}")
        result["candidate_valid"] = False
        result["agree"] = False
    if isinstance(candidate_data, dict):
        if candidate_data.get("inputs") != list(inputs) or candidate_data.get("outputs") != [output]:
            candidate_valid = False
            candidate_errors.append(f"candidate declared inputs/outputs must be {list(inputs)}/[{output!r}]")
            result["candidate_valid"] = False
            result["agree"] = False
        if candidate_data.get("supply_volts") != vdd:
            candidate_valid = False
            candidate_errors.append(f"candidate supply must be {vdd} V")
            result["candidate_valid"] = False
            result["agree"] = False
    try:
        candidate_sha = hashlib.sha256(candidate_path.read_bytes()).hexdigest()
    except OSError:
        candidate_sha = None
    if candidate_errors:
        result["candidate_valid"] = False
        result["agree"] = False
    result["candidate_source_sha256"] = candidate_sha
    result["candidate_json"] = candidate_data
    result["oracle"] = {key: value for key, value in oracle.items() if key != "vectors"}
    candidate_provenance = {
        "path": str(candidate_path.resolve()),
        "sha256": result["candidate_source_sha256"],
        "exists": candidate_path.is_file(),
        "schema": "pijl-silicon-sim-vectors/1",
    }
    oracle_provenance = {
        "program": "ngspice", "executable": shutil.which(executable) or executable,
        "cell_spice": str(variant_root(root, family) / "libs.ref" / INSTALLED[family]["library"] /
                          "spice" / f"{INSTALLED[family]['library']}.spice"),
        "model_setup": SPECS[family], "deck_sha256": oracle.get("deck_sha256"),
        "raw_output_sha256": oracle.get("output_sha256"),
    }
    if family == "ihp-sg13g2":
        oracle_provenance["pre_osdi"] = [f"/opt/ihp-osdi/{name}.osdi" for name in OSDI]
    result["errors"] = list(dict.fromkeys(candidate_errors + result["errors"] + oracle["errors"]))
    return assembled_report(family=family, cell=cell, contract="logical", comparison=result,
                            candidate_provenance=candidate_provenance,
                            oracle_provenance=oracle_provenance)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--ngspice", default=shutil.which("ngspice") or "ngspice")
    sub = parser.add_subparsers(dest="command", required=True)
    ref = sub.add_parser("reference")
    ref.add_argument("family", choices=sorted(CELLS)); ref.add_argument("kind", choices=("inv", "nand2"))
    ref.add_argument("--evidence", type=Path)
    comp = sub.add_parser("compare")
    comp.add_argument("family", choices=sorted(CELLS)); comp.add_argument("kind", choices=("inv", "nand2"))
    comp.add_argument("candidate", type=Path); comp.add_argument("--evidence", type=Path)
    args = parser.parse_args(argv)
    if args.command == "reference":
        result = reference(args.pdk_root.resolve(), args.family, args.kind, args.ngspice, args.evidence)
    else:
        result = compare(args.pdk_root.resolve(), args.family, args.kind, args.candidate,
                         args.ngspice, args.evidence)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0 if result.get("valid", result.get("agree", False)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
