#!/usr/bin/env python3
"""Probe the installed PDK netgen setup using a real standard-cell netlist.

This is a *setup compatibility self-check*, not layout-versus-schematic LVS
and not a golden fixture. Circuit 2 is an unmodified byte-for-byte copy of the
same library SPICE file in a temporary directory, because netgen refuses to
compare two circuits read from one file. No PDK or oracle-tool file is edited.
A probe passes only when netgen exits zero, writes its comparison log, reports
"LVS Done.", and explicitly reports "Result: Circuits match uniquely.".

Run one PDK:
  python3 packages/pijl-silicon/oracle/netgen_probe.py gf180mcu
Run all three and preserve raw evidence outside the repository:
  python3 packages/pijl-silicon/oracle/netgen_probe.py --all \
      --evidence-dir /tmp/netgen-probe-evidence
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
from urllib.parse import quote

# Direct script execution puts oracle/ on sys.path. environment.py only holds
# discovery metadata; it never invokes netgen on this module's behalf.
try:  # Direct script execution.
    from environment import FAMILIES, INSTALLED, sha256, variant_root
except ImportError:  # Import by test harness or another package loader.
    from .environment import FAMILIES, INSTALLED, sha256, variant_root

SCHEMA = "pijl-silicon-netgen-setup-probe/1"


def netlist_path(root: Path, family: str) -> Path:
    item = INSTALLED[family]
    return variant_root(root, family) / "libs.ref" / item["library"] / "spice" / f"{item['library']}.spice"


def setup_path(root: Path, family: str) -> Path:
    item = INSTALLED[family]
    return variant_root(root, family) / "libs.tech" / "netgen" / f"{item['variant']}_setup.tcl"


def probe(family: str, pdk_root: Path, executable: str, evidence_dir: Path | None) -> dict[str, Any]:
    item = INSTALLED[family]
    source = netlist_path(pdk_root, family)
    setup = setup_path(pdk_root, family)
    result: dict[str, Any] = {
        "schema": SCHEMA,
        "status": "compatibility-self-check-not-lvs-signoff",
        "family": family,
        "variant": item["variant"],
        "installed_hash": item["hash"],
        "cell": item["nand"],
        "netgen_executable": executable,
        "source": {"path": str(source), "exists": source.is_file()},
        "setup": {"path": str(setup), "exists": setup.is_file()},
    }
    if not source.is_file() or not setup.is_file():
        result.update(passed=False, failure="required input or setup file is missing")
        return result
    result["source"].update(size_bytes=source.stat().st_size, sha256=sha256(source))
    result["setup"].update(size_bytes=setup.stat().st_size, sha256=sha256(setup))

    with tempfile.TemporaryDirectory(prefix=f"pijl-netgen-{family}-") as temporary:
        work = Path(temporary)
        # copyfile, not a SPICE transformation: both netlists must be identical.
        reference = work / "reference.spice"
        shutil.copyfile(source, reference)
        log = work / "lvs.log"
        command = [
            executable,
            "-batch",
            "lvs",
            f"{quote(str(source))} {item['nand']}",
            f"{quote(str(reference))} {item['nand']}",
            str(setup),
            str(log),
        ]
        result["reference_copy_sha256"] = sha256(reference)
        result["command"] = command
        try:
            completed = subprocess.run(
                command,
                cwd=work,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=120,
                check=False,
            )
            output = completed.stdout
            result["returncode"] = completed.returncode
        except (OSError, subprocess.TimeoutExpired) as error:
            result.update(passed=False, failure=f"{type(error).__name__}: {error}")
            return result

        log_text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
        match = "Result: Circuits match uniquely." in output
        done = "LVS Done." in output
        log_match = "Netlists match uniquely." in log_text
        passed = completed.returncode == 0 and log.is_file() and match and done and log_match
        result.update(
            passed=passed,
            explicit_unique_match=match,
            lvs_done=done,
            log_exists=log.is_file(),
            log_explicit_match=log_match,
            output_sha256=hashlib.sha256(output.encode("utf-8")).hexdigest(),
            log_sha256=hashlib.sha256(log_text.encode("utf-8")).hexdigest() if log.is_file() else None,
            output_tail=output[-12000:],
            log_tail=log_text[-8000:],
        )
        if not passed:
            result["failure"] = "zero exit alone is insufficient; required explicit match/log markers were not all present"
        if evidence_dir is not None:
            evidence_dir.mkdir(parents=True, exist_ok=True)
            (evidence_dir / f"{family}.stdout.txt").write_text(output, encoding="utf-8")
            (evidence_dir / f"{family}.lvs.log").write_text(log_text, encoding="utf-8")
            (evidence_dir / f"{family}.command.json").write_text(
                json.dumps(command, indent=2) + "\n", encoding="utf-8"
            )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("family", nargs="?", choices=FAMILIES)
    selection.add_argument("--all", action="store_true")
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument(
        "--netgen",
        default=os.environ.get("NETGEN") or shutil.which("netgen-lvs") or "/usr/bin/netgen-lvs",
        help="netgen-lvs executable; a bare netgen is not assumed to exist",
    )
    parser.add_argument("--evidence-dir", type=Path, help="Write raw stdout, LVS log and argv per PDK")
    args = parser.parse_args(argv)
    families = FAMILIES if args.all else (args.family,)
    reports = [probe(name, args.pdk_root.resolve(), args.netgen, args.evidence_dir) for name in families]
    text = json.dumps(reports, indent=2, sort_keys=True) + "\n"
    print(text, end="")
    if args.evidence_dir:
        args.evidence_dir.mkdir(parents=True, exist_ok=True)
        (args.evidence_dir / "summary.json").write_text(text, encoding="utf-8")
    return 0 if reports and all(report.get("passed") for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
