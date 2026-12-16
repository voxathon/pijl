#!/usr/bin/env python3
"""Probe a PDK Magic technology and DRC on a real standard-cell GDS.

This is a compatibility probe, not a golden DRC fixture or a sign-off. Magic
is a separate process, given the PDK startup file with ``-rcfile`` (a startup
file passed as a positional argument is instead treated as a layout file).
The loaded technology and cell must be explicitly identified; an apparently
clean DRC result under Magic's fallback ``minimum`` technology is a failure.

Run one PDK:
  python3 packages/pijl-silicon/oracle/magic_probe.py gf180mcu
Run all three:
  python3 packages/pijl-silicon/oracle/magic_probe.py --all \
      --evidence-dir /tmp/magic-probe-evidence
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any

try:
    from environment import FAMILIES, INSTALLED, sha256, variant_root
except ImportError:
    from .environment import FAMILIES, INSTALLED, sha256, variant_root

SCHEMA = "pijl-silicon-magic-gds-drc-probe/1"


def gds_path(root: Path, family: str) -> Path:
    item = INSTALLED[family]
    return variant_root(root, family) / "libs.ref" / item["library"] / "gds" / f"{item['library']}.gds"


def magicrc_path(root: Path, family: str) -> Path:
    item = INSTALLED[family]
    return variant_root(root, family) / "libs.tech" / "magic" / f"{item['variant']}.magicrc"


def marker(output: str, name: str) -> str | None:
    prefix = f"ORACLE_{name} "
    values = [line[len(prefix):] for line in output.splitlines() if line.startswith(prefix)]
    return values[-1] if values else None


def probe(family: str, pdk_root: Path, executable: str, evidence_dir: Path | None) -> dict[str, Any]:
    item = INSTALLED[family]
    gds = gds_path(pdk_root, family)
    magicrc = magicrc_path(pdk_root, family)
    # Ciel's magicrc files expect this root, not the outer directory containing
    # ciel/. Do not guess fallback PDK roots or use installed example paths.
    ciel_root = variant_root(pdk_root, family).parent
    result: dict[str, Any] = {
        "schema": SCHEMA,
        "status": "compatibility-probe-not-golden-fixture",
        "family": family,
        "variant": item["variant"],
        "installed_hash": item["hash"],
        "cell": item["nand"],
        "magic_executable": executable,
        "pdk_root_for_magic": str(ciel_root),
        "gds": {"path": str(gds), "exists": gds.is_file()},
        "magicrc": {"path": str(magicrc), "exists": magicrc.is_file()},
    }
    if not gds.is_file() or not magicrc.is_file():
        result.update(passed=False, failure="required GDS or Magic startup file is missing")
        return result
    result["gds"].update(size_bytes=gds.stat().st_size, sha256=sha256(gds))
    result["magicrc"].update(size_bytes=magicrc.stat().st_size, sha256=sha256(magicrc))
    with tempfile.TemporaryDirectory(prefix=f"pijl-magic-{family}-") as temporary:
        work = Path(temporary)
        # This command stream is executed by Magic's Tcl interpreter, not
        # sourced as a shell script. GDS reads remain wholly in the temp cwd.
        script = f'''puts "ORACLE_TECH [tech name]"
gds read {{{gds}}}
load {{{item["nand"]}}}
puts "ORACLE_LOADED [cellname list self]"
select top cell
drc check
puts "ORACLE_DRC_COUNT [drc list count total]"
puts "ORACLE_DRC_WHY [drc listall why]"
quit -noprompt
'''
        (work / "commands.tcl").write_text(script, encoding="utf-8")
        command = [executable, "-dnull", "-noconsole", "-rcfile", str(magicrc)]
        environment = os.environ.copy()
        environment["PDK_ROOT"] = str(ciel_root)
        result["command"] = command
        result["stdin_sha256"] = hashlib.sha256(script.encode("utf-8")).hexdigest()
        try:
            completed = subprocess.run(
                command,
                input=script,
                cwd=work,
                env=environment,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=240,
                check=False,
            )
            output = completed.stdout
            result["returncode"] = completed.returncode
        except (OSError, subprocess.TimeoutExpired) as error:
            result.update(passed=False, failure=f"{type(error).__name__}: {error}")
            return result
        tech = marker(output, "TECH")
        loaded = marker(output, "LOADED")
        count = marker(output, "DRC_COUNT")
        why = marker(output, "DRC_WHY")
        expected_tech = tech == item["variant"]
        expected_cell = loaded == item["nand"]
        zero = count == "0"
        no_errors = why == "" and "No errors found." in output
        # Require all identity and DRC markers. Never infer success from a zero
        # exit code or a bare "No errors found" line (also printed by minimum).
        passed = (
            completed.returncode == 0
            and expected_tech
            and expected_cell
            and zero
            and no_errors
            and "Don't know how to read GDS-II" not in output
        )
        result.update(
            passed=passed,
            loaded_tech=tech,
            loaded_tech_matches=expected_tech,
            loaded_cell=loaded,
            loaded_cell_matches=expected_cell,
            drc_count=count,
            drc_count_zero=zero,
            no_errors_marker=no_errors,
            output_sha256=hashlib.sha256(output.encode("utf-8")).hexdigest(),
            output_tail=output[-16000:],
        )
        if not passed:
            result["failure"] = "Magic exit 0 alone is insufficient; technology, cell and explicit DRC markers must all agree"
        if evidence_dir is not None:
            evidence_dir.mkdir(parents=True, exist_ok=True)
            (evidence_dir / f"{family}.stdout.txt").write_text(output, encoding="utf-8")
            (evidence_dir / f"{family}.commands.tcl").write_text(script, encoding="utf-8")
            (evidence_dir / f"{family}.command.json").write_text(json.dumps(command, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("family", nargs="?", choices=FAMILIES)
    selection.add_argument("--all", action="store_true")
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--magic", default=os.environ.get("MAGIC") or shutil.which("magic") or "/usr/local/bin/magic")
    parser.add_argument("--evidence-dir", type=Path, help="Write raw Magic stdout, Tcl and argv per PDK")
    args = parser.parse_args(argv)
    families = FAMILIES if args.all else (args.family,)
    reports = [probe(name, args.pdk_root.resolve(), args.magic, args.evidence_dir) for name in families]
    text = json.dumps(reports, indent=2, sort_keys=True) + "\n"
    print(text, end="")
    if args.evidence_dir:
        args.evidence_dir.mkdir(parents=True, exist_ok=True)
        (args.evidence_dir / "summary.json").write_text(text, encoding="utf-8")
    return 0 if reports and all(report.get("passed") for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
