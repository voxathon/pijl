#!/usr/bin/env python3
"""Run Magic extraction and netgen-lvs on one real standard-cell GDS.

This checks tool/PDK hook compatibility, not pijl-silicon extraction and not
golden-fixture sign-off. Magic runs with ``-rcfile`` in a temporary directory;
its extracted SPICE is compared against the installed library SPICE by the
separate Debian ``netgen-lvs`` program and the PDK's own netgen setup.

Success requires correct Magic technology/cell, an ``exttospice finished.``
marker, a non-empty extracted subcircuit, netgen exit zero, and explicit
unique-match/LVS-done markers. No success is inferred from exit codes alone.

Run all three PDKs:
  python3 packages/pijl-silicon/oracle/magic_lvs_probe.py --all \
      --evidence-dir /tmp/magic-lvs-probe-evidence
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
    from magic_probe import gds_path, magicrc_path, marker
    from netgen_probe import netlist_path, setup_path
except ImportError:
    from .environment import FAMILIES, INSTALLED, sha256, variant_root
    from .magic_probe import gds_path, magicrc_path, marker
    from .netgen_probe import netlist_path, setup_path

SCHEMA = "pijl-silicon-magic-extract-netgen-probe/1"


def probe(family: str, pdk_root: Path, magic: str, netgen: str, evidence_dir: Path | None) -> dict[str, Any]:
    item = INSTALLED[family]
    gds = gds_path(pdk_root, family)
    magicrc = magicrc_path(pdk_root, family)
    reference = netlist_path(pdk_root, family)
    setup = setup_path(pdk_root, family)
    ciel_root = variant_root(pdk_root, family).parent
    result: dict[str, Any] = {
        "schema": SCHEMA, "status": "tool-hook-compatibility-not-pijl-extraction-or-signoff",
        "family": family, "variant": item["variant"], "cell": item["nand"],
        "magic_executable": magic, "netgen_executable": netgen,
        "pdk_root_for_magic": str(ciel_root),
    }
    required = {"gds": gds, "magicrc": magicrc, "reference_spice": reference, "netgen_setup": setup}
    for key, path in required.items():
        result[key] = {"path": str(path), "exists": path.is_file()}
    missing = [key for key, path in required.items() if not path.is_file()]
    if missing:
        result.update(passed=False, failure=f"missing required inputs: {missing}")
        return result
    for key, path in required.items():
        result[key].update(size_bytes=path.stat().st_size, sha256=sha256(path))
    with tempfile.TemporaryDirectory(prefix=f"pijl-magic-lvs-{family}-") as temporary:
        work = Path(temporary)
        extracted = work / "extracted.spice"
        lvs_log = work / "lvs.log"
        lines = [
            'puts "ORACLE_TECH [tech name]"',
            f"gds read {{{gds}}}",
            f"load {{{item['nand']}}}",
            'puts "ORACLE_LOADED [cellname list self]"',
            "extract all", "ext2spice lvs", f"ext2spice -o {{{extracted}}}", "quit -noprompt", "",
        ]
        script = "\n".join(lines)
        magic_command = [magic, "-dnull", "-noconsole", "-rcfile", str(magicrc)]
        environment = os.environ.copy()
        environment["PDK_ROOT"] = str(ciel_root)
        result["magic_command"] = magic_command
        result["magic_stdin_sha256"] = hashlib.sha256(script.encode("utf-8")).hexdigest()
        try:
            completed = subprocess.run(magic_command, input=script, cwd=work, env=environment,
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=240, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            result.update(passed=False, failure=f"Magic {type(error).__name__}: {error}")
            return result
        magic_output = completed.stdout
        result.update(magic_returncode=completed.returncode,
            magic_output_sha256=hashlib.sha256(magic_output.encode("utf-8")).hexdigest(),
            magic_output_tail=magic_output[-16000:], loaded_tech=marker(magic_output, "TECH"),
            loaded_cell=marker(magic_output, "LOADED"), extraction_finished="exttospice finished." in magic_output,
            extracted_spice_exists=extracted.is_file())
        extracted_text = extracted.read_text(encoding="utf-8", errors="replace") if extracted.is_file() else ""
        if extracted.is_file():
            result["extracted_spice_sha256"] = hashlib.sha256(extracted.read_bytes()).hexdigest()
        result["extracted_subcircuit"] = any(line.lower().startswith(".subckt ") and item["nand"].lower() in line.lower()
            for line in extracted_text.splitlines())
        netgen_command = [netgen, "-batch", "lvs", f"{extracted} {item['nand']}",
            f"{reference} {item['nand']}", str(setup), str(lvs_log)]
        result["netgen_command"] = netgen_command
        try:
            comparison = subprocess.run(netgen_command, cwd=work, text=True, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, timeout=120, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            result.update(passed=False, failure=f"netgen {type(error).__name__}: {error}")
            return result
        netgen_output = comparison.stdout
        lvs_text = lvs_log.read_text(encoding="utf-8", errors="replace") if lvs_log.is_file() else ""
        result.update(netgen_returncode=comparison.returncode,
            explicit_unique_match="Result: Circuits match uniquely." in netgen_output,
            lvs_done="LVS Done." in netgen_output, log_explicit_match="Netlists match uniquely." in lvs_text,
            netgen_output_sha256=hashlib.sha256(netgen_output.encode("utf-8")).hexdigest(),
            netgen_output_tail=netgen_output[-12000:], lvs_log_tail=lvs_text[-8000:])
        result["passed"] = (completed.returncode == 0 and comparison.returncode == 0
            and result["loaded_tech"] == item["variant"] and result["loaded_cell"] == item["nand"]
            and result["extraction_finished"] and result["extracted_subcircuit"]
            and result["explicit_unique_match"] and result["lvs_done"] and result["log_explicit_match"])
        if not result["passed"]:
            result["failure"] = "one or more required technology, extraction or explicit LVS match markers were absent"
        if evidence_dir is not None:
            evidence_dir.mkdir(parents=True, exist_ok=True)
            (evidence_dir / f"{family}.magic.stdout.txt").write_text(magic_output, encoding="utf-8")
            (evidence_dir / f"{family}.extracted.spice").write_text(extracted_text, encoding="utf-8")
            (evidence_dir / f"{family}.netgen.stdout.txt").write_text(netgen_output, encoding="utf-8")
            (evidence_dir / f"{family}.lvs.log").write_text(lvs_text, encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("family", nargs="?", choices=FAMILIES)
    selection.add_argument("--all", action="store_true")
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--magic", default=os.environ.get("MAGIC") or shutil.which("magic") or "/usr/local/bin/magic")
    parser.add_argument("--netgen", default=os.environ.get("NETGEN") or shutil.which("netgen-lvs") or "/usr/bin/netgen-lvs")
    parser.add_argument("--evidence-dir", type=Path, help="Write raw outputs, extracted SPICE and LVS logs")
    args = parser.parse_args(argv)
    families = FAMILIES if args.all else (args.family,)
    reports = [probe(name, args.pdk_root.resolve(), args.magic, args.netgen, args.evidence_dir) for name in families]
    text = json.dumps(reports, indent=2, sort_keys=True) + "\n"
    print(text, end="")
    if args.evidence_dir:
        args.evidence_dir.mkdir(parents=True, exist_ok=True)
        (args.evidence_dir / "summary.json").write_text(text, encoding="utf-8")
    return 0 if reports and all(report.get("passed") for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
