#!/usr/bin/env python3
"""Run real netgen-lvs self-match and single-device-open controls per PDK.

The reference is the installed nand2_1 SPICE subcircuit. The control is a
*temporary* copy with exactly one transistor instance line removed. No PDK
file is edited. The same subcircuit is used for both inputs; netgen refuses
to compare two circuits read from one file, so separate copies are required.

The reference must explicitly match uniquely. The control must explicitly
report ``Result: Netlists do not match.`` and ``Netlists do not match.`` in
its log. Netgen commonly exits zero for an LVS mismatch, so exit status and
``LVS Done.`` are never accepted as evidence of a match.

Run all three PDKs:
  python3 packages/pijl-silicon/oracle/netgen_controls.py --all \
      --evidence-dir /tmp/netgen-controls-evidence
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
    from environment import FAMILIES, INSTALLED, sha256
    from netgen_probe import netlist_path, setup_path
except ImportError:
    from .environment import FAMILIES, INSTALLED, sha256
    from .netgen_probe import netlist_path, setup_path

SCHEMA = "pijl-silicon-netgen-negative-control/1"


def subcircuit_span(text: str, cell: str) -> tuple[int, int]:
    """Return half-open line span for exactly the requested subcircuit."""
    lines = text.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines)
              if re.match(r"^\s*\.subckt\s+" + re.escape(cell) + r"(?:\s|$)", line, re.I)]
    if len(starts) != 1:
        raise ValueError(f"expected one .subckt {cell}, found {len(starts)}")
    start = starts[0]
    ends = [i for i in range(start + 1, len(lines)) if re.match(r"^\s*\.ends(?:\s|$)", lines[i], re.I)]
    if not ends:
        raise ValueError(f"unterminated .subckt {cell}")
    return start, ends[0] + 1


def device_edit_preflight(before: str, after: str, cell: str) -> dict[str, Any]:
    """Prove an edit removes exactly one X instance and retains another.

    A wrapper's sole X line is a cell instance, not a leaf transistor.  Its
    deletion gives netgen a zero-device ``Not checked`` result, not a device
    negative control.  This preflight does not decide the netgen verdict.
    """
    def instances(text: str) -> list[str]:
        start, end = subcircuit_span(text, cell)
        return [line.strip() for line in text.splitlines()[start + 1:end - 1]
                if re.match(r"^\s*X\S+\s+", line, re.I)]

    original = instances(before)
    edited = instances(after)
    removed = [line for line in original if line not in edited]
    added = [line for line in edited if line not in original]
    valid = (len(original) >= 2 and len(edited) == len(original) - 1
             and len(removed) == 1 and not added)
    return {
        "original_instance_count": len(original),
        "edited_instance_count": len(edited),
        "removed_instances": removed,
        "added_instances": added,
        "one_instance_removed": len(removed) == 1 and not added
                                and len(edited) == len(original) - 1,
        "nonzero_device_comparison_possible": bool(edited),
        "valid": valid,
        "failure": None if valid else (
            "negative edit must remove exactly one X instance and retain at least one"
        ),
    }


def remove_one_device(text: str, cell: str) -> tuple[str, str, int]:
    """Remove the first transistor X line only from the requested subcircuit."""
    start, end = subcircuit_span(text, cell)
    lines = text.splitlines(keepends=True)
    for index in range(start + 1, end - 1):
        # These installed cells use X-prefixed primitive subcircuit instances.
        if re.match(r"^\s*X\S+\s+", lines[index], re.I):
            removed = lines[index].rstrip("\r\n")
            return "".join(lines[:index] + lines[index + 1:]), removed, index + 1
    raise ValueError(f"no transistor instance line found in {cell}")


def comparison(executable: str, first: Path, second: Path, cell: str, setup: Path,
               work: Path, label: str) -> dict[str, Any]:
    log = work / f"{label}.lvs.log"
    command = [executable, "-batch", "lvs", f"{first} {cell}", f"{second} {cell}",
               str(setup), str(log)]
    result: dict[str, Any] = {"command": command}
    try:
        completed = subprocess.run(command, cwd=work, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        result.update(passed=False, failure=f"{type(error).__name__}: {error}")
        return result
    output = completed.stdout
    log_text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    result.update(returncode=completed.returncode, log_exists=log.is_file(),
        explicit_unique_match="Result: Circuits match uniquely." in output,
        explicit_mismatch="Result: Netlists do not match." in output,
        lvs_done="LVS Done." in output,
        log_explicit_match="Netlists match uniquely." in log_text,
        log_explicit_mismatch="Netlists do not match." in log_text,
        output_sha256=hashlib.sha256(output.encode("utf-8")).hexdigest(),
        output_tail=output[-12000:], log_tail=log_text[-8000:])
    result["_output"] = output
    result["_log"] = log_text
    return result


def probe(family: str, pdk_root: Path, executable: str, evidence_dir: Path | None) -> dict[str, Any]:
    item = INSTALLED[family]
    source = netlist_path(pdk_root, family)
    setup = setup_path(pdk_root, family)
    result: dict[str, Any] = {
        "schema": SCHEMA, "status": "real-negative-control-not-golden-fixture-or-signoff",
        "family": family, "variant": item["variant"], "cell": item["nand"],
        "netgen_executable": executable,
        "source": {"path": str(source), "exists": source.is_file()},
        "setup": {"path": str(setup), "exists": setup.is_file()},
    }
    if not source.is_file() or not setup.is_file():
        result.update(passed=False, failure="required source or setup missing")
        return result
    result["source"].update(sha256=sha256(source), size_bytes=source.stat().st_size)
    result["setup"].update(sha256=sha256(setup), size_bytes=setup.stat().st_size)
    with tempfile.TemporaryDirectory(prefix=f"pijl-netgen-control-{family}-") as temporary:
        work = Path(temporary)
        original = source.read_text(encoding="utf-8")
        try:
            modified, removed, line = remove_one_device(original, item["nand"])
        except ValueError as error:
            result.update(passed=False, failure=str(error))
            return result
        reference = work / "reference.spice"
        control = work / "single-device-open.spice"
        reference.write_text(original, encoding="utf-8")
        control.write_text(modified, encoding="utf-8")
        result.update(control_kind="remove-one-transistor-instance",
            removed_line_number=line, removed_instance_line=removed,
            reference_sha256=sha256(reference), control_sha256=sha256(control))
        good = comparison(executable, source, reference, item["nand"], setup, work, "reference")
        bad = comparison(executable, source, control, item["nand"], setup, work, "control")
        result["reference"] = {k: v for k, v in good.items() if not k.startswith("_")}
        result["control"] = {k: v for k, v in bad.items() if not k.startswith("_")}
        result["reference"]["passed"] = (good.get("returncode") == 0 and good["log_exists"]
            and good["explicit_unique_match"] and good["lvs_done"] and good["log_explicit_match"]
            and not good["explicit_mismatch"] and not good["log_explicit_mismatch"])
        # A nonzero tool failure is not a valid negative control: the comparison
        # must run to completion and positively diagnose the injected mismatch.
        result["control"]["passed"] = (bad.get("returncode") == 0 and bad["log_exists"]
            and bad["explicit_mismatch"] and bad["lvs_done"] and bad["log_explicit_mismatch"]
            and not bad["explicit_unique_match"] and not bad["log_explicit_match"])
        result["passed"] = result["reference"]["passed"] and result["control"]["passed"]
        if not result["passed"]:
            result["failure"] = "reference unique match or explicit completed mismatch control failed"
        if evidence_dir is not None:
            evidence_dir.mkdir(parents=True, exist_ok=True)
            for label, run in (("reference", good), ("control", bad)):
                (evidence_dir / f"{family}.{label}.stdout.txt").write_text(run.get("_output", ""), encoding="utf-8")
                (evidence_dir / f"{family}.{label}.lvs.log").write_text(run.get("_log", ""), encoding="utf-8")
                (evidence_dir / f"{family}.{label}.command.json").write_text(
                    json.dumps(run["command"], indent=2) + "\n", encoding="utf-8")
            (evidence_dir / f"{family}.removed-line.json").write_text(json.dumps({
                "family": family, "source": str(source), "line": line,
                "removed_instance_line": removed}, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("family", nargs="?", choices=FAMILIES)
    selection.add_argument("--all", action="store_true")
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--netgen", default=os.environ.get("NETGEN") or shutil.which("netgen-lvs") or "/usr/bin/netgen-lvs")
    parser.add_argument("--evidence-dir", type=Path)
    args = parser.parse_args(argv)
    families = FAMILIES if args.all else (args.family,)
    reports = [probe(name, args.pdk_root.resolve(), args.netgen, args.evidence_dir) for name in families]
    text = json.dumps(reports, indent=2, sort_keys=True) + "\n"
    print(text, end="")
    if args.evidence_dir:
        args.evidence_dir.mkdir(parents=True, exist_ok=True)
        (args.evidence_dir / "summary.json").write_text(text, encoding="utf-8")
    return 0 if reports and all(row.get("passed") for row in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
