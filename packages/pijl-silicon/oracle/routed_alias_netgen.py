#!/usr/bin/env python3
"""Explicit netgen connectivity check for independently proven DEF pin aliases.

No netlist, PDK, setup file, physical label or netgen comparison is modified.
Netgen first performs its ordinary strict hierarchical LVS.  Only then are the
caller-proven aliases applied with native ``equate nodes`` commands, and a new
native ``verify equivalent`` result is required.  A failed equate is RED; its
non-exception "Unable" return must never be mistaken for success.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
from typing import Any, Iterable


def _tcl_quote(value: str) -> str:
    # Use a braced Tcl word only for data that cannot evaluate substitutions.
    if re.fullmatch(r"[A-Za-z0-9_./+:\-]+", value):
        return value
    return "{" + value.replace("}", "\\}") + "}"


def verify_explicit_aliases(*, reference: Path, extracted: Path, cell: str,
                            aliases: Iterable[tuple[str, str]], setup: Path,
                            workspace: Path, netgen: str = "netgen-lvs",
                            timeout: int = 300) -> dict[str, Any]:
    workspace = workspace.resolve(strict=False)
    workspace.mkdir(parents=True, exist_ok=False)
    pairs = list(aliases)
    if not pairs or len(set(pairs)) != len(pairs):
        raise ValueError("explicit netgen aliases must be nonempty and unique")
    reference = reference.resolve(strict=True)
    extracted = extracted.resolve(strict=True)
    setup = setup.resolve(strict=True)
    # Relative paths avoid the old netgen long-input-word failure.  The paths
    # themselves and all input bytes remain exactly the caller's originals.
    rel_reference = os.path.relpath(reference, workspace)
    rel_extracted = os.path.relpath(extracted, workspace)
    rel_setup = os.path.relpath(setup, workspace)
    tcl_lines = [
        "if {[catch {",
        f"set f1 [readnet spice {_tcl_quote(rel_extracted)}]",
        f"set f2 [readnet spice {_tcl_quote(rel_reference)}]",
        f'lvs "$f1 {_tcl_quote(cell)}" "$f2 {_tcl_quote(cell)}" '
        f'{_tcl_quote(rel_setup)} initial_strict.out',
    ]
    for index, (reference_pin, physical_pin) in enumerate(pairs, 1):
        tcl_lines.append(
            f'set equate_{index} [equate nodes "-circuit1 {_tcl_quote(cell)}" '
            f'{_tcl_quote(physical_pin)} "-circuit2 {_tcl_quote(cell)}" '
            f'{_tcl_quote(reference_pin)}]')
    tcl_lines += [
        'set alias_verified [verify equivalent]',
        'set alias_nodes [print -list nodes]',
        '} oracle_error]} {',
        'puts "ORACLE_TCL_ERROR=$oracle_error"',
        'exit 2',
        '}',
        'puts "ORACLE_EQUATES=' + " ".join(f"$equate_{i}" for i in range(1, len(pairs) + 1)) + '"',
        'puts "ORACLE_VERIFY=$alias_verified"',
        'puts "ORACLE_NODES=$alias_nodes"',
        'exit 0',
    ]
    script = workspace / "explicit_aliases.tcl"
    script.write_text("\n".join(tcl_lines) + "\n", encoding="utf-8")
    command = [netgen, "-batch", "source", str(script)]
    try:
        run = subprocess.run(command, cwd=workspace, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, errors="replace", timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"schema": "pijl-silicon-explicit-netgen-aliases/v1",
                "valid": False, "command": command,
                "failure": f"{type(error).__name__}: {error}"}
    stdout_path = workspace / "netgen.log"
    stdout_path.write_text(run.stdout, encoding="utf-8")
    initial_log = workspace / "initial_strict.out"
    initial = initial_log.read_text(encoding="utf-8", errors="replace") if initial_log.exists() else ""
    equate_match = re.search(r"(?m)^ORACLE_EQUATES=(.*)$", run.stdout)
    verify_match = re.search(r"(?m)^ORACLE_VERIFY=(.*)$", run.stdout)
    equates = equate_match.group(1).split() if equate_match else []
    verified = verify_match.group(1).strip() if verify_match else None
    verify_completed = verified in ("0", "1")
    equates_ok = len(equates) == len(pairs) and all(value == "1" for value in equates)
    result = {
        "schema": "pijl-silicon-explicit-netgen-aliases/v1",
        "kind": "explicit-node-equivalence-followed-by-netgen-verify",
        "command": command, "script": str(script),
        "script_sha256": hashlib.sha256(script.read_bytes()).hexdigest(),
        "returncode": run.returncode,
        "reference": str(reference), "extracted": str(extracted), "cell": cell,
        "setup": str(setup), "aliases": [
            {"reference": r, "layout": p} for r, p in pairs],
        "equate_results": equates, "all_equates_succeeded": equates_ok,
        "verify_equivalent": verified, "verify_completed": verify_completed,
        "initial_strict_log": str(initial_log),
        "initial_strict_log_sha256": hashlib.sha256(initial_log.read_bytes()).hexdigest() if initial_log.exists() else None,
        "initial_strict_pin_mismatch_reported": bool(re.search(r"\*\*\s*mismatch\s*\*\*", initial, re.I)),
        "netgen_stdout": str(stdout_path),
        "stdout_tail": run.stdout[-12000:],
        "valid": bool(run.returncode == 0 and equates_ok and verified == "1"),
    }
    if not result["valid"]:
        result["failure"] = "explicit netgen aliases did not all equate and verify equivalent"
        if not verify_completed:
            result["failure"] += "; final verification did not complete"
    return result
