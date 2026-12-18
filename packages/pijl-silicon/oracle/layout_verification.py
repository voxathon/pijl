#!/usr/bin/env python3
"""Independent Magic DRC/extraction and netgen-lvs for an arbitrary GDS cell.

The caller supplies the reference SPICE explicitly or selects an installed
cell.  This module never infers schematic connectivity, rewrites a netlist,
filters DRC reasons, or treats a zero exit status as success.  Positive and
negative controls are separate cases and retain complete tool logs.

``lvs_match`` requires netgen's explicit unique circuit/netlist match and
completion.  Netgen 1.5.133 does not print a separate equivalent-pins line on
these successful comparisons; that absence is reported rather than converted
into a pin claim.  A removed-device reference is a negative control, not a
normalized mismatch.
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
from typing import Sequence

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from environment import INSTALLED, sha256, variant_root  # noqa: E402
from layout_diagnostics import gds_report, spice_report  # noqa: E402
from magic_drc import parse_result, script as drc_script  # noqa: E402
from magic_probe import gds_path, magicrc_path  # noqa: E402

DEFAULT_CELLS = {
    "gf180mcu": "gf180mcu_fd_sc_mcu7t5v0__inv_1",
    "sky130": "sky130_fd_sc_hd__inv_1",
    "ihp-sg13g2": "sg13g2_inv_1",
}


def paths(root: Path, family: str) -> dict[str, Path]:
    variant = variant_root(root, family)
    library = INSTALLED[family]["library"]
    return {
        "gds": gds_path(root, family),
        "magicrc": magicrc_path(root, family),
        "netgen": variant / "libs.tech" / "netgen" / f"{INSTALLED[family]['variant']}_setup.tcl",
        "reference": variant / "libs.ref" / library / "spice" / f"{library}.spice",
    }


def reference_cell(family: str, workspace: Path, *, pdk_root: Path) -> Path:
    """Read one installed SPICE cell without modifying its source."""
    source = paths(pdk_root, family)["reference"]
    if not source.is_file():
        raise FileNotFoundError(source)
    # netgen can read a monolithic library, but selecting a temporary copy
    # avoids accidentally comparing a different same-named subcircuit.  Copy
    # bytes verbatim, then point netgen at the requested cell in that library.
    # Do not parse/reconstruct the circuit.  The source hash is retained.
    destination = workspace / "installed_reference.spice"
    shutil.copyfile(source, destination)
    return destination


def execute_magic(family: str, cell: str, gds: Path, reference: Path,
                  workspace: Path, *, magic: str, pdk_root: Path) -> dict:
    rcfile = magicrc_path(pdk_root, family)
    if not Path(magic).is_file() or not rcfile.is_file() or not gds.is_file():
        raise RuntimeError("required Magic, GDS or startup file is missing")
    drc_source = drc_script(gds, cell, False)
    extract_source = f'''gds read {{{gds.resolve()}}}
load {{{cell}}}
select top cell
extract all
ext2spice lvs
ext2spice -o {{{workspace / 'top_magic_extract.spice'}}}
puts "ORACLE_EXTRACT_END"
quit -noprompt
'''
    command = [magic, "-dnull", "-noconsole", "-rcfile", str(rcfile)]
    env = dict(os.environ, PDK_ROOT=str(variant_root(pdk_root, family).parent))
    drc_run = subprocess.run(command, input=drc_source, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             cwd=workspace, env=env, timeout=300, check=False)
    (workspace / "drc.log").write_text(drc_run.stdout, encoding="utf-8")
    drc = parse_result(family, cell, False, command, drc_run.returncode,
                       drc_run.stdout, str(gds), str(rcfile))
    # Keep the raw stream separately from the parsed summary.
    drc.pop("magic_output", None)
    extract_run = subprocess.run(command, input=extract_source, text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 cwd=workspace, env=env, timeout=300, check=False)
    (workspace / "extract.log").write_text(extract_run.stdout, encoding="utf-8")
    netlist = workspace / "top_magic_extract.spice"
    extracted = netlist.exists() and re.search(
        r"(?im)^\s*\.subckt\s+" + re.escape(cell) + r"(?:\s|$)",
        netlist.read_text(encoding="utf-8", errors="replace")) is not None
    return {
        "drc": drc,
        "extraction": {
            "command": command,
            "returncode": extract_run.returncode,
            "log": str(workspace / "extract.log"),
            "log_sha256": sha256(workspace / "extract.log"),
            "log_tail": extract_run.stdout[-12000:],
            "explicit_finish": "ORACLE_EXTRACT_END" in extract_run.stdout,
            "explicit_write": 'exttospice finished.' in extract_run.stdout,
            "netlist": str(netlist),
            "netlist_sha256": sha256(netlist) if netlist.exists() else None,
            "extracted_subcircuit": extracted,
            "valid": extract_run.returncode == 0 and extracted
                     and "ORACLE_EXTRACT_END" in extract_run.stdout
                     and 'exttospice finished.' in extract_run.stdout,
        },
    }


def _open_one_device(reference: Path, cell: str, destination: Path) -> dict:
    """Remove one transistor instance in exactly the requested subcircuit."""
    from netgen_controls import device_edit_preflight, remove_one_device
    text = reference.read_text(encoding="utf-8")
    modified, removed, line_number = remove_one_device(text, cell)
    destination.write_text(modified, encoding="utf-8")
    preflight = device_edit_preflight(text, modified, cell)
    return {
        "edit_preflight": preflight,
        "selection_valid": preflight["valid"],
        "reference_sha256": sha256(reference),
        "control_sha256": sha256(destination),
        "removed_line_number": line_number,
        "removed_instance_line": removed,
        "reference_unchanged": sha256(reference) == hashlib.sha256(
            reference.read_bytes()).hexdigest(),
    }


def lvs_predicate(raw: str, comparison_log: str, returncode: int = 0) -> dict:
    """Parse completed netgen output without accepting exit status alone."""
    circuit = "Circuits match uniquely." in raw
    nets = "Netlists match uniquely." in comparison_log
    pins_reported = "Cell pin lists are equivalent." in raw
    # The detailed pin table is written to comp.out, not necessarily stdout.
    # Netgen may alter an empty extracted pin list to match the reference and
    # still print a unique circuit match.  That is a mismatch, never a pass.
    # Netgen 1.5.133's detailed table marks mismatched rows with
    # ``**Mismatch**``; those rows need not contain the word "pin".  Accepting
    # only prose diagnostics would turn a visibly bad port table into a pass.
    pin_mismatch = bool(re.search(
        r"(?im)^.*pin.*(?:mismatch|not equivalent)", raw + "\n" + comparison_log))
    pin_mismatch = pin_mismatch or bool(re.search(
        r"\*\*\s*mismatch\s*\*\*", comparison_log, re.IGNORECASE))
    missing_pin = bool(re.search(
        r"\(no matching pin\)|\(no pins\)", comparison_log))
    not_checked = bool(re.search(r"(?im)^.*Not checked\.?$", raw + "\n" + comparison_log))
    explicit_mismatch = "Result: Netlists do not match." in raw
    log_explicit_mismatch = "Netlists do not match." in comparison_log
    done = "LVS Done." in raw
    log_present = bool(comparison_log.strip())
    return {
        "circuits_match_uniquely": circuit,
        "netlists_match_uniquely": nets,
        "pin_lists_equivalent_reported": pins_reported,
        "pin_mismatch_reported": pin_mismatch,
        "missing_pin_reported": missing_pin,
        "not_checked_reported": not_checked,
        "explicit_mismatch": explicit_mismatch,
        "log_explicit_mismatch": log_explicit_mismatch,
        "lvs_done": done,
        "comparison_log_present": log_present,
        "valid": (returncode == 0 and circuit and nets and not pin_mismatch
                  and not missing_pin and not not_checked and done),
        # A Tcl traceback may contain a partially printed mismatch sentence
        # and still exit zero.  Without a nonempty detailed comparison log,
        # that is an aborted control, not evidence that a fault was detected.
        "mismatch_valid": (returncode == 0 and log_present and explicit_mismatch
                           and log_explicit_mismatch and done
                           and not circuit and not nets),
    }


def compare_netlists(reference: Path, extracted: Path, cell: str, family: str,
                     workspace: Path, *, netgen: str, pdk_root: Path) -> dict:
    setup = paths(pdk_root, family)["netgen"]
    if not setup.is_file():
        raise FileNotFoundError(setup)
    # Pass each file/cell pair as one command-line word, matching the PDK
    # workflow. Do not use quoted Tcl words here: netgen parses its own argv.
    # Netgen 1.5.133 can smash its input-reader stack on a path word longer
    # than 202 characters (observed boundary), even though the same file is
    # valid. Normalize caller spelling, then use workspace-relative symlinks
    # only when necessary to avoid that tool limit. Symlinks preserve the
    # exact caller-selected files: do not copy, edit, simplify or otherwise
    # alter either netlist. This is an invocation fix, not an acceptance
    # relaxation: all output predicates and negative controls are unchanged.
    log = workspace / "comp.out"
    reference_word = reference.resolve(strict=False)
    extracted_word = extracted.resolve(strict=False)
    invocation_inputs = None
    if max(len(str(reference_word)), len(str(extracted_word)),
           len(str(reference_word)) + len(str(cell)) + 1,
           len(str(extracted_word)) + len(str(cell)) + 1) > 202:
        links = []
        for name, target in (("oracle-reference.cdl", reference_word),
                             ("oracle-extracted.spice", extracted_word)):
            link = workspace / name
            if link.exists() or link.is_symlink():
                if not link.is_symlink() or link.resolve() != target:
                    raise FileExistsError(
                        f"refusing to replace unrelated netgen input: {link}")
            else:
                link.symlink_to(target)
            links.append(link)
        invocation_inputs = {
            "reason": "netgen-1.5.133-input-cell-word-over-202-characters",
            "reference": str(reference_word),
            "extracted": str(extracted_word),
            "reference_symlink": str(links[0]),
            "extracted_symlink": str(links[1]),
            "reference_symlink_target": str(links[0].resolve()),
            "extracted_symlink_target": str(links[1].resolve()),
        }
        reference_word = Path(links[0].name)
        extracted_word = Path(links[1].name)
    command = [netgen, "-batch", "lvs", f"{reference_word} {cell}",
               f"{extracted_word} {cell}", str(setup), str(log)]
    try:
        run = subprocess.run(command, cwd=workspace, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, errors="replace", timeout=300, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"command": command, "setup": str(setup), "valid": False,
                "failure": f"{type(error).__name__}: {error}"}
    raw = run.stdout
    log = workspace / "comp.out"
    netgen_log = workspace / "netgen.log"
    netgen_log.write_text(raw, encoding="utf-8")
    comparison_log = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    result = {
        "command": command,
        "returncode": run.returncode,
        "setup": str(setup),
        "invocation_inputs": invocation_inputs,
        "log": str(log),
        "netgen_stdout": str(netgen_log),
        "log_sha256": sha256(log) if log.exists() else None,
        "log_tail": raw[-12000:],
        "comparison_log_tail": comparison_log[-8000:],
    }
    result.update(lvs_predicate(raw, comparison_log, run.returncode))
    return result


def interface_diagnostics(gds: Path, reference: Path, family: str,
                          cell: str) -> dict:
    """Inspect the caller's declared interface without assuming a PDK pinout.

    The explicit reference is the interface authority for an arbitrary-cell
    comparison.  Installed-cell references declare their own ports too, so no
    family-specific wrapper names are needed.  These diagnostics never alter
    DRC/LVS acceptance.
    """
    reference_report = spice_report(reference, cell, ())
    ports = list(reference_report["ports"])
    reference_report["required_ports"] = ports
    reference_report["missing_ports"] = []
    return {
        "layout_text_diagnostic": gds_report(gds, family, cell, ports),
        "reference_topology_diagnostic": reference_report,
    }


def verify(gds: Path, reference: Path | None, family: str, cell: str,
           evidence: Path, *, magic: str = "/usr/local/bin/magic",
           netgen: str = "netgen-lvs", pdk_root: Path = Path("/opt/pdks"),
           negative_control: bool = True) -> dict:
    evidence = evidence.resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    gds = gds.resolve()
    work = evidence / "work"
    work.mkdir(exist_ok=True)
    if reference is None:
        reference = reference_cell(family, work, pdk_root=pdk_root)
    reference = reference.resolve()
    report = {
        "schema": "pijl-silicon-layout-oracle/1",
        "status": "compatibility-and-comparison-not-fixture",
        "family": family,
        "cell": cell,
        "gds": {"path": str(gds), "sha256": sha256(gds)},
        "reference": {"path": str(reference), "sha256": sha256(reference)},
        "controls": {},
    }
    magic_result = execute_magic(family, cell, gds, reference, work,
                                 magic=magic, pdk_root=pdk_root)
    report.update(magic_result)
    report["drc_clean"] = magic_result["drc"]["clean"]
    # Diagnostics describe artifact shape only.  They are not evidence that
    # geometries connect, and never participate in the DRC/LVS predicate.
    report.update(interface_diagnostics(gds, reference, family, cell))
    if not magic_result["extraction"]["valid"]:
        report["valid"] = False
        report["failure"] = "Magic extraction did not complete with a subcircuit"
        return report
    extracted = Path(magic_result["extraction"]["netlist"])
    positive_dir = evidence / "self_match"
    positive_dir.mkdir(exist_ok=True)
    report["controls"]["self_match"] = compare_netlists(
        reference, extracted, cell, family, positive_dir, netgen=netgen,
        pdk_root=pdk_root)
    if negative_control:
        negative_dir = evidence / "negative_control"
        negative_dir.mkdir(exist_ok=True)
        broken = negative_dir / "reference_open.spice"
        edit = _open_one_device(reference, cell, broken)
        report["controls"]["open_device_edit"] = edit
        if edit["selection_valid"]:
            report["controls"]["open_device"] = compare_netlists(
                broken, extracted, cell, family, negative_dir, netgen=netgen,
                pdk_root=pdk_root)
        else:
            # An empty edited circuit (sole wrapper child or sole transistor)
            # cannot establish a removed-device mismatch.  Do not launch
            # netgen or reinterpret "Not checked" as success.
            report["controls"]["open_device"] = {
                "valid": False, "mismatch_valid": False,
                "not_attempted": True,
                "failure": "invalid removed-device control selection: "
                           + edit["edit_preflight"]["failure"],
            }
        if edit["edit_preflight"]["nonzero_device_comparison_possible"]:
            # More than one original device can remain connected even when
            # another retained X line is hierarchical rather than a leaf.
            # Netgen must still complete an explicit mismatch.
            report["controls"]["open_device"] = compare_netlists(
                broken, extracted, cell, family, negative_dir, netgen=netgen,
                pdk_root=pdk_root)
    positive = report["controls"]["self_match"]["valid"]
    negative = report["controls"].get("open_device", {}).get("valid")
    negative_detected = report["controls"].get("open_device", {}).get(
        "mismatch_valid", False)
    report["lvs_match"] = positive
    report["negative_control_detected"] = negative_detected if negative_control else None
    negative_valid = (negative is False and negative_detected
                      if negative_control else True)
    report["valid"] = bool(report["drc_clean"] and positive and negative_valid)
    # Name every failed independent gate.  In particular, a true lvs_match
    # must not obscure a real Magic DRC failure or imply overall validity.
    failures = []
    if not report["drc_clean"]:
        count = report["drc"].get("drc_count")
        suffix = f" ({count} violations)" if count is not None else ""
        failures.append("Magic DRC is not clean" + suffix)
    if not positive:
        failures.append("netgen positive LVS did not establish a unique match")
    if not negative_valid:
        edit = report["controls"].get("open_device_edit", {})
        if edit.get("selection_valid") is False:
            failures.append("netgen removed-device negative control selection is invalid: "
                            + edit["edit_preflight"]["failure"])
        else:
            failures.append("netgen removed-device negative control was not detected")
    if failures:
        report["failure"] = "; ".join(failures)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=tuple(DEFAULT_CELLS))
    parser.add_argument("--gds", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--cell")
    parser.add_argument("--pdk-root", type=Path,
                        default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--magic", default="/usr/local/bin/magic")
    parser.add_argument("--netgen", default="netgen-lvs")
    parser.add_argument("--no-negative-control", action="store_true")
    args = parser.parse_args(argv)
    cell = args.cell or DEFAULT_CELLS[args.family]
    gds = args.gds or paths(args.pdk_root, args.family)["gds"]
    report = verify(gds, args.reference, args.family, cell, args.evidence_dir,
                    magic=args.magic, netgen=args.netgen, pdk_root=args.pdk_root,
                    negative_control=not args.no_negative_control)
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.json:
        args.json.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
