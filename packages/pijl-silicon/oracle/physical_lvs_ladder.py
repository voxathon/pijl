#!/usr/bin/env python3
"""GF180 routed-GDS physical netgen ladder; never an acceptance verdict.

This driver compares the mapped design, flattened only through the existing
source-faithful ``flatten_mapped`` adapter, with the actual Magic extraction.
Magic DRC, positive native netgen LVS and a removed-device negative control
are independent fail-closed gates.  Routed DEF connectivity is a diagnostic,
not an LVS pass.  The mapped-netlist ``netlist_lvs_ladder.py`` is a different
control and must not be substituted for this physical comparison.

Inputs are caller-supplied routed artifacts; this script neither routes nor
repairs geometry/netlists and never edits installed PDK files.  It preserves
raw logs, input hashes, source hashes and command records in an evidence
manifest.  A fresh output directory is required to avoid overwriting an
observation.  No result is a fixture, freeze, Stage-2 pass or proctor signoff.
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
import time
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from environment import INSTALLED, sha256, variant_root  # noqa: E402
from layout_verification import compare_netlists, execute_magic, paths  # noqa: E402
from magic_ext_connectivity import analyze as analyze_supply_connectivity  # noqa: E402
from netgen_controls import device_edit_preflight, remove_one_device  # noqa: E402
from netlist_lvs_ladder import flatten_mapped  # noqa: E402


def _record_path(path: Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    return {"path": str(path.resolve()), "bytes": path.stat().st_size,
            "sha256": sha256(path)}


def _validate_identity(reference: Path, extracted: Path, cell: str,
                       design: Path, pdk: str) -> None:
    """Refuse a mismatched extraction before interpreting netgen output."""
    pattern = re.compile(r"(?im)^\s*\.subckt\s+" + re.escape(cell) + r"(?:\s|$)")
    for label, path in (("mapped reference", reference),
                        ("Magic extraction", extracted)):
        text = path.read_text(encoding="utf-8", errors="replace")
        if len(pattern.findall(text)) != 1:
            raise ValueError(f"{label} does not contain exactly one .subckt {cell}")
    data = json.loads(design.read_text(encoding="utf-8"))
    identity = data.get("design") or data.get("name")
    if identity != cell or data.get("pdk") != pdk:
        raise ValueError("mapped design identity does not match requested cell/PDK")



def retain_ext_observations(work: Path, destination: Path,
                            expected_cells: Sequence[str]) -> dict[str, Any]:
    """Retain the raw hierarchical observations consumed by ext2spice.

    The flattened SPICE loses the merge chain needed to distinguish supply
    connectivity from device mismatches.  Missing observations fail closed.
    """
    destination.mkdir(parents=True, exist_ok=True)
    required = [work / f"{name}.ext" for name in expected_cells]
    if any(not source.is_file() or source.stat().st_size == 0 for source in required):
        raise ValueError(f"missing raw Magic .ext observations: {required!r}")
    artifacts = {}
    for source in required:
        target = destination / source.name
        target.write_bytes(source.read_bytes())
        artifacts[source.name] = _record_path(target)
    return artifacts

# Well-tap cells of the installed standard-cell libraries.  GF180 logic cells
# have no well or substrate contacts: their n-well and p-well are the VNW and
# VPW pins.  A placed tap ties every well to the rails, so in a tapped layout
# VNW *is* VDD and VPW *is* VSS, and a reference that keeps them as separate
# nets can never match it.  Untapped layouts keep the reference unchanged.
WELL_TAP_CELLS = {
    "gf180mcu": ("gf180mcu_fd_sc_mcu7t5v0__filltie", "gf180mcu_fd_sc_mcu9t5v0__filltie"),
}
WELL_TIES = {"gf180mcu": {"VNW": "VDD", "VPW": "VSS"}}


def tie_wells(reference_text: str, cell: str, ties: dict[str, str]) -> str:
    """Join each body supply to its rail in the top ``.subckt`` only.

    The body ports leave the top port list and every device terminal on a
    body net is renamed to its rail.  Nothing else changes: devices, their
    order and all other nets are the adapter's exact bytes.
    """
    lines = reference_text.splitlines(keepends=True)
    out, inside, seen, in_header = [], False, False, False
    header = re.compile(r"(?i)^\s*\.subckt\s+" + re.escape(cell) + r"(?:\s|$)")
    for line in lines:
        tokens = line.split()
        if header.match(line):
            if seen:
                raise ValueError(f"reference has more than one .subckt {cell}")
            seen = inside = in_header = True
            kept = [t for t in tokens if t not in ties]
            out.append(" ".join(kept) + "\n")
            continue
        if in_header and tokens and tokens[0] == "+":
            out.append(" ".join(t for t in tokens if t not in ties) + "\n")
            continue
        in_header = False
        if inside and tokens and tokens[0].lower() == ".ends":
            inside = False
        elif inside and tokens and not tokens[0].startswith("*"):
            line = " ".join(ties.get(t, t) for t in tokens) + "\n"
        out.append(line)
    if not seen:
        raise ValueError(f"reference does not contain .subckt {cell}")
    return "".join(out)


def tapped_cells(work: Path, family: str) -> list[str]:
    """Well-tap cells that Magic actually extracted from the routed GDS."""
    return sorted(name for name in WELL_TAP_CELLS.get(family, ())
                  if (work / f"{name}.ext").is_file())


def verify_physical(gds: Path, design: Path, evidence: Path, *,
                    cell: str | None = None, routed_def: Path | None = None,
                    pdk_root: Path = Path("/opt/pdks"),
                    magic: str = "/usr/local/bin/magic",
                    netgen: str = "netgen-lvs") -> dict[str, Any]:
    """Run one mapped-GDS observation with independent physical verdicts."""
    evidence = evidence.resolve()
    if evidence.exists():
        raise FileExistsError(f"refusing to overwrite evidence: {evidence}")
    evidence.mkdir(parents=True)
    work = evidence / "work"
    work.mkdir()
    gds = gds.resolve(strict=True)
    design = design.resolve(strict=True)
    routed_def = routed_def.resolve(strict=True) if routed_def else None
    data = json.loads(design.read_text(encoding="utf-8"))
    cell = cell or data.get("design") or data.get("name")
    if not isinstance(cell, str) or not cell:
        raise ValueError("a nonempty top cell is required")
    if not gds.is_file() or gds.stat().st_size == 0:
        raise ValueError("a nonempty caller-supplied routed GDS is required")
    family = data.get("pdk")
    if family not in INSTALLED:
        raise ValueError(f"unsupported PDK: {family}")
    source = paths(pdk_root, family)["reference"]
    source_text = source.read_text(encoding="utf-8")
    reference_text, adapter = flatten_mapped(data, source_text, family)
    # Debian netgen dispatches this SPICE source by suffix; .cdl is not
    # recognized by its installed reader, while .spc preserves these exact
    # flattened bytes and the same strict native-netgen controls.
    reference = work / "mapped_flattened.spc"
    reference.write_text(reference_text, encoding="utf-8")
    report: dict[str, Any] = {
        "schema": "pijl-silicon-physical-lvs-ladder/1",
        "status": "real-routed-observation-not-fixture-not-acceptance",
        "family": family, "cell": cell,
        "design": _record_path(design), "routed_def": _record_path(routed_def),
        "gds": _record_path(gds),
        "installed_source": _record_path(source),
        "mapped_reference": _record_path(reference),
        "mapped_reference_adapter": adapter,
        "tools": {"magic": magic, "netgen": netgen},
    }
    runtime: dict[str, float] = {}
    started = time.monotonic()
    magic_result = execute_magic(family, cell, gds, source, work,
                                 magic=magic, pdk_root=pdk_root)
    runtime["magic_drc_and_extract_seconds"] = time.monotonic() - started
    report["runtime_seconds"] = runtime
    report.update(magic_result)
    report["drc_clean"] = magic_result["drc"]["clean"]
    report["raw_magic_ext"] = retain_ext_observations(
        work, work / "raw-ext", [cell, *(row["cell"] for row in adapter["source_cells"])])
    report["supply_connectivity"] = analyze_supply_connectivity(
        sorted((work / "raw-ext").glob("*.ext")), top=cell)
    if not magic_result["extraction"]["valid"]:
        report.update(lvs_match=False, negative_control_detected=None, valid=False,
                      failure="Magic extraction did not complete with a subcircuit")
        return report
    taps = tapped_cells(work, family)
    report["well_ties"] = {"tap_cells": taps, "applied": bool(taps),
                           "ties": WELL_TIES.get(family, {}) if taps else {}}
    if taps:
        reference_text = tie_wells(reference_text, cell, WELL_TIES[family])
        reference = work / "mapped_flattened_well_tied.spc"
        reference.write_text(reference_text, encoding="utf-8")
        report["mapped_reference_well_tied"] = _record_path(reference)
    extracted = Path(magic_result["extraction"]["netlist"])
    _validate_identity(reference, extracted, cell, design, family)
    report["magic_extraction_netlist"] = _record_path(extracted)
    positive_dir = evidence / "positive"
    positive_dir.mkdir()
    started = time.monotonic()
    positive = compare_netlists(reference, extracted, cell, family, positive_dir,
                                netgen=netgen, pdk_root=pdk_root)
    runtime["netgen_positive_seconds"] = time.monotonic() - started
    report["controls"] = {"positive": positive}
    negative_dir = evidence / "negative_control"
    negative_dir.mkdir()
    broken = negative_dir / "mapped_one_device_removed.cdl"
    modified, removed, line_number = remove_one_device(reference_text, cell)
    broken.write_text(modified, encoding="utf-8")
    edit = {"reference_sha256": sha256(reference), "control_sha256": sha256(broken),
            "removed_line_number": line_number, "removed_instance_line": removed,
            "preflight": device_edit_preflight(reference_text, modified, cell)}
    report["controls"]["removed_device_edit"] = edit
    if not edit["preflight"]["valid"]:
        negative = {"valid": False, "mismatch_valid": False, "not_attempted": True,
                    "failure": "invalid one-device negative-control selection"}
    else:
        started = time.monotonic()
        negative = compare_netlists(broken, extracted, cell, family, negative_dir,
                                    netgen=netgen, pdk_root=pdk_root)
        runtime["netgen_negative_seconds"] = time.monotonic() - started
    report["controls"]["removed_device"] = negative
    report["lvs_match"] = bool(positive.get("valid"))
    report["negative_control_detected"] = bool(
        negative.get("valid") is False and negative.get("mismatch_valid")
        and not negative.get("not_checked_reported"))
    failures = []
    if not report["drc_clean"]:
        failures.append(f"Magic DRC is not clean ({magic_result['drc'].get('drc_count')} violations)")
    if not report["lvs_match"]:
        failures.append("native netgen physical comparison did not establish a unique match")
    if report["supply_connectivity"]["power_ground_shorts"]:
        failures.append("Magic raw EXT reports a physical power/ground short")
    if not report["negative_control_detected"]:
        failures.append("native netgen removed-device control was not detected")
    report["valid"] = not failures
    if failures:
        report["failure"] = "; ".join(failures)
    return report


def summarize(report: dict[str, Any]) -> dict[str, Any]:
    """Keep physical DRC and LVS as separate, non-substitutable verdicts."""
    return {
        "magic_drc_count": report.get("drc", {}).get("drc_count"),
        "magic_drc_clean": report.get("drc_clean"),
        "netgen_lvs_match": report.get("lvs_match"),
        "negative_control_detected": report.get("negative_control_detected"),
    }


def strict_control_valid(designs: list[dict[str, Any]]) -> bool:
    """The explicit 5/5 matrix is required; no missing Magic defaults to clean."""
    if len(designs) != 5 or not all(isinstance(row, dict) for row in designs):
        return False
    names = {row.get("design") for row in designs}
    if None in names or len(names) != 5:
        return False
    return all(row.get("magic_drc_count") == 0
               and row.get("magic_drc_clean") is True
               and row.get("netgen_lvs_match") is True
               and row.get("negative_control_detected") is True
               for row in designs)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gds", type=Path, required=True)
    parser.add_argument("--design", type=Path, required=True)
    parser.add_argument("--routed-def", type=Path)
    parser.add_argument("--cell")
    parser.add_argument("--pdk-root", type=Path,
                        default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--magic", default="/usr/local/bin/magic")
    parser.add_argument("--netgen", default="netgen-lvs")
    args = parser.parse_args(argv)
    try:
        report = verify_physical(args.gds, args.design, args.evidence_dir,
                                 cell=args.cell, routed_def=args.routed_def,
                                 pdk_root=args.pdk_root, magic=args.magic,
                                 netgen=args.netgen)
    except Exception as error:
        # A failed observation remains machine-readable.  Existing evidence
        # directories are never replaced; no exception becomes a pass.
        report = {"schema": "pijl-silicon-physical-lvs-ladder/1", "valid": False,
                  "drc_clean": False, "lvs_match": False,
                  "negative_control_detected": False,
                  "failure": f"{type(error).__name__}: {error}"}
    command = [sys.executable, str(Path(__file__).resolve()), *map(str, argv or sys.argv[1:])]
    manifest = {"command": command, "pdk_root": str(args.pdk_root), "report": report}
    text = json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n"
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(text, encoding="utf-8")
    print(json.dumps({key: report.get(key) for key in
                      ("cell", "drc_clean", "lvs_match", "negative_control_detected",
                       "valid", "failure")}, sort_keys=True))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
