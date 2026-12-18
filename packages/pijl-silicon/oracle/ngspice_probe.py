#!/usr/bin/env python3
"""Exercise real PDK ngspice models on an installed inverter, both polarities.

This is a tool/model compatibility probe, not a timing sign-off or frozen
fixture. The DUT is the PDK's own standard-cell SPICE subcircuit. Each PDK's
own typical model library is included without modifying any installed file.
The two DC input values are run in the same deck, so a single operating point
or a zero exit status cannot be mistaken for inverter functionality.

A passing result requires ngspice exit zero, no simulation-interruption or
unknown-model errors, four numeric measurements, low output for high input
and high output for low input. IHP may fail honestly if its required OSDI
models are absent; no model substitution or fabricated passing value occurs.

Run all three and preserve raw evidence outside the repository:
  python3 packages/pijl-silicon/oracle/ngspice_probe.py --all \
      --evidence-dir /tmp/ngspice-probe-evidence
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
import tempfile
from typing import Any

try:
    from environment import FAMILIES, INSTALLED, sha256, variant_root
except ImportError:
    from .environment import FAMILIES, INSTALLED, sha256, variant_root

SCHEMA = "pijl-silicon-ngspice-inverter-probe/1"
# Values are ordinary SPICE expressions in the installed device units. The
# output thresholds are deliberately broad functional checks, not delay claims.
SPECS = {
    "gf180mcu": {
        "cell": "gf180mcu_fd_sc_mcu7t5v0__clkinv_1", "vdd": 1.8,
        "models": ("libs.tech/ngspice/design.ngspice",),
        "libs": (("libs.tech/ngspice/sm141064.ngspice", "typical"),),
        "dut": "XDUT in out vdd vnw vpw vss gf180mcu_fd_sc_mcu7t5v0__clkinv_1",
        "supplies": "VDD vdd 0 1.8\nVSS vss 0 0\nVNW vnw 0 1.8\nVPW vpw 0 0",
        "cwd_relative": True,
    },
    "sky130": {
        "cell": "sky130_fd_sc_hd__clkinv_1", "vdd": 1.8,
        "models": (), "libs": (("libs.tech/ngspice/sky130.lib.spice", "tt"),),
        "dut": "XDUT in vss vss vdd vdd out sky130_fd_sc_hd__clkinv_1",
        "supplies": "VDD vdd 0 1.8\nVSS vss 0 0",
        "cwd_relative": False,
    },
    "ihp-sg13g2": {
        "cell": "sg13g2_inv_1", "vdd": 1.2,
        "models": ("libs.tech/ngspice/models/sg13g2_moslv_mod.lib",),
        "libs": (("libs.tech/ngspice/models/cornerMOSlv.lib", "mos_tt"),),
        "dut": "XDUT out in vdd vss sg13g2_inv_1",
        "supplies": "VDD vdd 0 1.2\nVSS vss 0 0",
        "cwd_relative": False,
    },
}
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


def cell_spice_path(root: Path, family: str) -> Path:
    item = INSTALLED[family]
    return variant_root(root, family) / "libs.ref" / item["library"] / "spice" / f"{item['library']}.spice"


def model_paths(root: Path, family: str) -> list[Path]:
    variant = variant_root(root, family)
    spec = SPECS[family]
    return [variant / relative for relative in spec["models"]] + [variant / relative for relative, _ in spec["libs"]]


def make_deck(root: Path, family: str) -> str:
    variant = variant_root(root, family)
    spec = SPECS[family]
    lines = [f"pijl-silicon real {family} inverter functional compatibility probe"]
    osdi_names = ("psp103", "psp103_nqs", "r3_cmc", "mosvar", "cap_cmomi", "cap_cmomf")
    ihp_osdi = Path(os.environ.get("IHP_OSDI_ROOT", "/opt/ihp-osdi"))
    osdi_paths = [ihp_osdi / f"{name}.osdi" for name in osdi_names]
    if family == "ihp-sg13g2":
        missing = [str(path) for path in osdi_paths if not path.is_file()]
        if missing:
            raise FileNotFoundError(f"missing IHP OSDI model libraries: {missing}")
    lines += [f".include {variant / relative}" for relative in spec["models"]]
    lines += [f".lib {variant / relative} {section}" for relative, section in spec["libs"]]
    lines += [f".include {cell_spice_path(root, family)}", spec["supplies"], f".param input_level={spec['vdd']}"]
    lines += [
        "VIN in 0 {input_level}", spec["dut"], ".control",
        # ngspice 44.2 requires pre_osdi in the control section, before op.
        # Top-level pre_osdi statements fail with "model name is not found".
        *([f"pre_osdi {path}" for path in osdi_paths] if family == "ihp-sg13g2" else []),
        "op", 'echo ORACLE_HIGH_BEGIN', "print v(in) v(out)",
        'echo ORACLE_HIGH_END', "alterparam input_level = 0", "reset", "op",
        'echo ORACLE_LOW_BEGIN', "print v(in) v(out)", 'echo ORACLE_LOW_END', ".endc",
    ]
    lines += [".end", ""]
    return "\n".join(lines)


def parse_measurements(output: str) -> dict[str, dict[str, float | None]]:
    values: dict[str, dict[str, float | None]] = {}
    for state in ("HIGH", "LOW"):
        match = re.search(rf"ORACLE_{state}_BEGIN(.*?)ORACLE_{state}_END", output, re.DOTALL)
        block = match.group(1) if match else ""
        result: dict[str, float | None] = {}
        for node in ("in", "out"):
            found = re.search(rf"v\({node}\)\s*=\s*({NUMBER})", block)
            result[node] = float(found.group(1)) if found else None
        values[state.lower()] = result
    return values


def probe(family: str, pdk_root: Path, executable: str, evidence_dir: Path | None) -> dict[str, Any]:
    item = INSTALLED[family]
    spec = SPECS[family]
    spice = cell_spice_path(pdk_root, family)
    models = model_paths(pdk_root, family)
    required = {"cell_spice": spice, **{f"model_{index}": path for index, path in enumerate(models)}}
    result: dict[str, Any] = {
        "schema": SCHEMA, "status": "functional-compatibility-not-timing-or-signoff",
        "family": family, "variant": item["variant"], "installed_hash": item["hash"],
        "cell": spec["cell"], "ngspice_executable": executable, "supply_volts": spec["vdd"],
        "model_paths": [str(path) for path in models],
    }
    for key, path in required.items():
        result[key] = {"path": str(path), "exists": path.is_file()}
        if path.is_file():
            result[key].update(size_bytes=path.stat().st_size, sha256=sha256(path))
    missing = [key for key, path in required.items() if not path.is_file()]
    if missing:
        result.update(passed=False, failure=f"missing required model/cell files: {missing}")
        return result
    deck = make_deck(pdk_root, family)
    with tempfile.TemporaryDirectory(prefix=f"pijl-ngspice-{family}-") as temporary:
        work = Path(temporary)
        # GF180's own typical library includes sm141064.spice by relative name.
        # Run in its directory, writing only the explicitly external temp deck.
        run_dir = variant_root(pdk_root, family) / "libs.tech/ngspice" if spec["cwd_relative"] else work
        command = [executable, "-b", str(work / "inverter.cir")]
        (work / "inverter.cir").write_text(deck, encoding="utf-8")
        environment = os.environ.copy()
        environment["PDK_ROOT"] = str(variant_root(pdk_root, family).parent)
        environment["PDK"] = item["variant"]
        result.update(command=command, cwd=str(run_dir), deck_sha256=hashlib.sha256(deck.encode()).hexdigest())
        try:
            completed = subprocess.run(command, cwd=run_dir, env=environment, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180, check=False)
            output = completed.stdout
            result["returncode"] = completed.returncode
        except (OSError, subprocess.TimeoutExpired) as error:
            result.update(passed=False, failure=f"{type(error).__name__}: {error}")
            return result
        measurements = parse_measurements(output)
        numeric = all(value is not None for state in measurements.values() for value in state.values())
        high_input_low_output = bool(numeric and abs(measurements["high"]["in"] - spec["vdd"]) < 1e-6 * spec["vdd"] and measurements["high"]["out"] < 0.1 * spec["vdd"])
        low_input_high_output = bool(numeric and abs(measurements["low"]["in"]) < 1e-6 * spec["vdd"] and measurements["low"]["out"] > 0.9 * spec["vdd"])
        errors = [line for line in output.splitlines() if re.search(
            r"Simulation interrupted|could not find a valid modelname|Unknown model type|fatal error|doAnalyses: TRAN", line, re.I)]
        passed = (completed.returncode == 0 and numeric and high_input_low_output and low_input_high_output and not errors)
        result.update(passed=passed, measurements=measurements,
            high_input_low_output=high_input_low_output, low_input_high_output=low_input_high_output,
            model_or_simulation_errors=errors,
            output_sha256=hashlib.sha256(output.encode()).hexdigest(), output_tail=output[-20000:])
        if not passed:
            result["failure"] = "real-model simulation did not produce two numeric, opposite inverter outputs without model/simulation errors"
        if evidence_dir is not None:
            evidence_dir.mkdir(parents=True, exist_ok=True)
            (evidence_dir / f"{family}.stdout.txt").write_text(output, encoding="utf-8")
            (evidence_dir / f"{family}.inverter.cir").write_text(deck, encoding="utf-8")
            (evidence_dir / f"{family}.command.json").write_text(json.dumps(command, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("family", nargs="?", choices=FAMILIES)
    selection.add_argument("--all", action="store_true")
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--ngspice", default=os.environ.get("NGSPICE") or shutil.which("ngspice") or "/usr/bin/ngspice")
    parser.add_argument("--evidence-dir", type=Path, help="Write raw stdout, generated deck and argv per PDK")
    args = parser.parse_args(argv)
    reports = [probe(name, args.pdk_root.resolve(), args.ngspice, args.evidence_dir)
        for name in (FAMILIES if args.all else (args.family,))]
    text = json.dumps(reports, indent=2, sort_keys=True) + "\n"
    print(text, end="")
    if args.evidence_dir:
        args.evidence_dir.mkdir(parents=True, exist_ok=True)
        (args.evidence_dir / "summary.json").write_text(text, encoding="utf-8")
    return 0 if reports and all(report.get("passed") for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
