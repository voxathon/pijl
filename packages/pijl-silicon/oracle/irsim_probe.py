#!/usr/bin/env python3
"""Attempt an explicit, noninteractive IRSIM inverter simulation.

This is an installation compatibility probe, not a simulation claim or a
frozen fixture. IRSIM must load the real SKY130 parameter file and an explicit
two-transistor .sim netlist, run the command file, and report opposite logic
outputs. Tk initialization, help output, and process exit alone are failures.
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

SCHEMA = "pijl-silicon-irsim-probe/v1"
NETLIST = """| units: 1 lambda: 100
| Two-transistor inverter; explicit vdd/vss for IRSIM recognition.
p out in vdd 10 4
n out in vss 10 4
"""
# These are IRSIM's native batch commands, not Tcl/Tk or an interactive UI.
COMMANDS = """stepsize 10
h in
s
print ORACLE_HIGH_BEGIN
d in out
print ORACLE_HIGH_END
l in
s
print ORACLE_LOW_BEGIN
d in out
print ORACLE_LOW_END
exit 0
"""


class Parsed:
    def __init__(self, high, low, errors):
        self.high, self.low, self.errors = high, low, errors


def parse_output(output: str) -> Parsed:
    """Parse d output only between command markers after real simulation."""
    states: dict[str, tuple[str, str] | None] = {"high": None, "low": None}
    errors = [
        line for line in output.splitlines()
        if re.search(r"no display name|application-specific initialization failed|"
                     r"cannot open|can't read|not found|fatal|simulation error", line, re.I)
    ]
    for state in states:
        begin = f"ORACLE_{state.upper()}_BEGIN"
        end = f"ORACLE_{state.upper()}_END"
        match = re.search(re.escape(begin) + r"\s*\n(.*?)\n\s*" + re.escape(end), output, re.S)
        if not match:
            continue
        values = dict(re.findall(r"\b(in|out)=([01Xx])", match.group(1)))
        if set(values) == {"in", "out"}:
            states[state] = (values["in"].upper(), values["out"].upper())
    return Parsed(states["high"], states["low"], errors)


def probe(pdk_root: Path, family: str, executable: str, evidence_dir: Path | None) -> dict[str, Any]:
    item = INSTALLED[family]
    parameter = variant_root(pdk_root, family) / "libs.tech/irsim/sky130A_tt_nom_27.prm"
    result: dict[str, Any] = {
        "schema": SCHEMA, "family": family, "variant": item["variant"],
        "installed_hash": item["hash"], "irsim_executable": executable,
        "parameter_path": str(parameter), "parameter_exists": parameter.is_file(),
        "input_netlist_sha256": hashlib.sha256(NETLIST.encode()).hexdigest(),
        "command_file_sha256": hashlib.sha256(COMMANDS.encode()).hexdigest(),
        "headless_display_removed": True,
    }
    if parameter.is_file():
        result["parameter_sha256"] = hashlib.sha256(parameter.read_bytes()).hexdigest()
    else:
        result.update(passed=False, failure="missing real IRSIM parameter file")
        return result
    with tempfile.TemporaryDirectory(prefix="pijl-irsim-") as temporary:
        work = Path(temporary)
        netlist = work / "inverter.sim"
        commands = work / "inverter.cmd"
        netlist.write_text(NETLIST, encoding="utf-8")
        commands.write_text(COMMANDS, encoding="utf-8")
        # Debian's -noconsole wrapper substitutes irsimexec but also passes
        # -noconsole through Tcl argv, where the parser rejects it.  Direct
        # irsimexec avoids that wrapper inconsistency without modifying tools.
        executable_path = Path(executable)
        if executable_path.resolve() == Path("/usr/bin/irsim"):
            interpreter = Path("/usr/lib/x86_64-linux-gnu/irsim/tcl/irsimexec")
            if interpreter.is_file():
                executable_path = interpreter
        # irsimexec is a wish-style launcher.  Without Tcl's "--" end-of-options
        # marker, its first filename is sourced as the startup script (hence the
        # sky130 PRM comment becoming Tcl's invalid "configuration" command).
        command = [str(executable_path), "--", str(parameter), str(netlist), f"-{commands}"]
        result["command"] = command
        environment = os.environ.copy()
        display_supplied = bool(environment.get("DISPLAY"))
        result["display_supplied"] = display_supplied
        try:
            completed = subprocess.run(command, cwd=work, env=environment, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30, check=False)
            output = completed.stdout
            result["returncode"] = completed.returncode
        except (OSError, subprocess.TimeoutExpired) as error:
            result.update(passed=False, failure=f"{type(error).__name__}: {error}")
            return result
        parsed = parse_output(output)
        if "unknown electrical parameter: (device)" in output:
            parsed.errors.append("Debian IRSIM rejects installed sky130 PRM device declarations")
        if 'invalid command name "configuration"' in output:
            parsed.errors.append("IRSIM sourced the sky130 PRM as Tcl instead of loading it as a parameter deck")
        if not display_supplied and "no display name" not in output:
            parsed.errors.append("no-display negative control did not expose a display failure")
        passed = (completed.returncode == 0 and parsed.high == ("1", "0")
                  and parsed.low == ("0", "1") and not parsed.errors)
        result.update(passed=passed, high=parsed.high, low=parsed.low,
            simulation_errors=parsed.errors,
            output_sha256=hashlib.sha256(output.encode()).hexdigest(), output=output[-30000:], output_tail=output[-20000:])
        if not passed:
            result["failure"] = "no successful explicit command-file inverter simulation (no explicit inverter result is not success)"
        if evidence_dir is not None:
            evidence_dir.mkdir(parents=True, exist_ok=True)
            (evidence_dir / "irsim.stdout.txt").write_text(output, encoding="utf-8")
            (evidence_dir / "irsim.inverter.sim").write_text(NETLIST, encoding="utf-8")
            (evidence_dir / "irsim.inverter.cmd").write_text(COMMANDS, encoding="utf-8")
            (evidence_dir / "irsim.command.json").write_text(json.dumps(command, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", nargs="?", choices=sorted(INSTALLED))
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--irsim", default=shutil.which("irsim") or "irsim")
    parser.add_argument("--evidence-dir", type=Path)
    args = parser.parse_args(argv)
    if args.all == bool(args.family):
        parser.error("choose one family or --all")
    families = sorted(INSTALLED) if args.all else [args.family]
    results = [probe(args.pdk_root.resolve(), family, args.irsim, args.evidence_dir)
               for family in families]
    print(json.dumps(results if args.all else results[0], indent=2, sort_keys=True))
    return 0 if all(result.get("passed") for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
