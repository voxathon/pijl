#!/usr/bin/env python3
"""Materialize and compare the append-only GF180 resolved-controls/v1 package.

The positive bytes are copied exactly from gf180mcu-inverter-resolved/v1.  The
negative removes only X_i_0 from the installed child, retaining the other real
transistor.  This producer is never called by layout_verification.  Comparison
uses the unchanged compare_netlists/lvs_predicate implementation explicitly for
the positive and negative controls; it does not reinterpret a failed primary
LVS comparison as a passing negative.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout_verification import compare_netlists, execute_magic, paths, sha256
from netgen_controls import device_edit_preflight, remove_one_device, subcircuit_span

SCHEMA = "pijl-silicon-gf180-resolved-controls-provenance/v1"
PACKAGE_VERSION = "gf180mcu-inverter-resolved-controls/v1"
CHILD = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
POSITIVE_NAME = "positive.reference.cdl"
NEGATIVE_NAME = "child-device-open.reference.cdl"


def materialize(source: Path, output_dir: Path, manifest: Path, *,
                pdk_root: Path) -> dict[str, Any]:
    source = source.resolve(strict=True)
    output_dir = output_dir.resolve(strict=False)
    manifest = manifest.resolve(strict=False)
    library = paths(pdk_root, "gf180mcu")["reference"].resolve(strict=True)
    positive = output_dir / POSITIVE_NAME
    negative = output_dir / NEGATIVE_NAME
    if len({source, library, positive, negative, manifest}) != 5:
        raise ValueError("package outputs and manifest must be distinct from inputs")
    if (output_dir in {source, library}
            or output_dir in source.parents or output_dir in library.parents):
        raise ValueError("refusing to write a package over an input directory")
    before = source.read_bytes()
    library_bytes = library.read_bytes()
    text = before.decode("utf-8")
    bounds = subcircuit_span(library_bytes.decode("utf-8"), CHILD)
    if bounds is None:
        raise ValueError(f"installed library has no definition for {CHILD}")
    start, end = bounds
    modified, removed, line = remove_one_device(text, CHILD)
    preflight = device_edit_preflight(text, modified, CHILD)
    if not preflight["valid"]:
        raise ValueError("child-device negative did not pass exact edit preflight")
    output_dir.mkdir(parents=True, exist_ok=True)
    positive.write_bytes(before)
    negative.write_bytes(modified.encode("utf-8"))
    generator = Path(__file__).resolve(strict=True)
    result = {
        "schema": SCHEMA,
        "package_version": PACKAGE_VERSION,
        "family": "gf180mcu",
        "top_cell": "inverter",
        "child_cell": CHILD,
        "generator": {"path": str(generator), "sha256": sha256(generator)},
        "source_positive": {
            "reference_version": "gf180mcu-inverter-resolved/v1",
            "path": str(source), "sha256": sha256(source),
        },
        "installed_library": {
            "path": str(library), "sha256": sha256(library),
            "child_first_line": start + 1, "child_last_line": end,
        },
        "positive": {"path": str(positive), "sha256": sha256(positive),
                     "source_bytes_preserved": positive.read_bytes() == before},
        "negative": {
            "path": str(negative), "sha256": sha256(negative),
            "removed_line_number": line, "removed_instance": removed,
            "edit_preflight": preflight,
        },
        "source_unchanged": sha256(source) == sha256(positive)
                            and source.read_bytes() == before,
        "installed_library_unchanged": library.read_bytes() == library_bytes,
        "comparison_contract": {
            "implementation": "layout_verification.compare_netlists/lvs_predicate (unchanged)",
            "positive_required": ["valid=true", "not_checked_reported=false"],
            "negative_required": ["valid=false", "mismatch_valid=true",
                                  "not_checked_reported=false"],
        },
        "reproduce": [
            "cd packages/pijl-silicon && PDK_ROOT=/opt/pdks PYTHONPATH=src "
            "python3 oracle/gf180_resolved_controls_v1.py materialize "
            "--source oracle/gf180_inverter_resolved_v1.reference.cdl "
            "--output-dir oracle/gf180_inverter_resolved_controls_v1 "
            "--manifest <scratch>/provenance.json"
        ],
        "status": "append-only-versioned-controls-not-frozen-not-stage-or-parity-evidence",
    }
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    return result


def compare(package_dir: Path, gds: Path, evidence: Path, *,
            pdk_root: Path, magic: str = "/usr/local/bin/magic",
            netgen: str = "netgen-lvs") -> dict[str, Any]:
    package_dir = package_dir.resolve(strict=True)
    positive_reference = package_dir / POSITIVE_NAME
    negative_reference = package_dir / NEGATIVE_NAME
    provenance_path = package_dir / "provenance.json"
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    for key, path in (("positive", positive_reference), ("negative", negative_reference)):
        if sha256(path) != provenance[key]["sha256"]:
            raise ValueError(f"{key} bytes do not match versioned provenance")
    gds = gds.resolve(strict=True)
    evidence = evidence.resolve(strict=False)
    evidence.mkdir(parents=True, exist_ok=False)
    work = evidence / "work"
    work.mkdir()
    magic_result = execute_magic("gf180mcu", "inverter", gds, positive_reference,
                                 work, magic=magic, pdk_root=pdk_root)
    report: dict[str, Any] = {
        "schema": "pijl-silicon-gf180-resolved-controls-comparison/v1",
        "package_version": PACKAGE_VERSION,
        "status": "comparison-evidence-not-original-verdict-or-stage-or-parity-claim",
        "gds": {"path": str(gds), "sha256": sha256(gds)},
        "package_provenance": {"path": str(provenance_path),
                               "sha256": sha256(provenance_path)},
        "positive_reference_sha256": sha256(positive_reference),
        "negative_reference_sha256": sha256(negative_reference),
        "drc": magic_result["drc"], "extraction": magic_result["extraction"],
        "drc_clean": magic_result["drc"]["clean"],
    }
    if not magic_result["extraction"]["valid"]:
        report.update(valid=False, failure="Magic extraction did not complete")
    else:
        extracted = Path(magic_result["extraction"]["netlist"])
        (evidence / "positive").mkdir()
        (evidence / "negative").mkdir()
        positive = compare_netlists(positive_reference, extracted, "inverter", "gf180mcu",
                                    evidence / "positive", netgen=netgen,
                                    pdk_root=pdk_root)
        negative = compare_netlists(negative_reference, extracted, "inverter", "gf180mcu",
                                    evidence / "negative", netgen=netgen,
                                    pdk_root=pdk_root)
        report["positive"] = positive
        report["negative"] = negative
        positive_ok = positive.get("valid") and not positive.get("not_checked_reported")
        negative_ok = (negative.get("valid") is False
                       and negative.get("mismatch_valid") is True
                       and not negative.get("not_checked_reported"))
        report.update(positive_complete=bool(positive_ok),
                      negative_complete=bool(negative_ok),
                      valid=bool(report["drc_clean"] and positive_ok and negative_ok))
    (evidence / "comparison.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)
    make = subparsers.add_parser("materialize")
    make.add_argument("--source", type=Path, required=True)
    make.add_argument("--output-dir", type=Path, required=True)
    make.add_argument("--manifest", type=Path, required=True)
    make.add_argument("--pdk-root", type=Path,
                      default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    run = subparsers.add_parser("compare")
    run.add_argument("--package-dir", type=Path, required=True)
    run.add_argument("--gds", type=Path, required=True)
    run.add_argument("--evidence-dir", type=Path, required=True)
    run.add_argument("--pdk-root", type=Path,
                     default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    run.add_argument("--magic", default="/usr/local/bin/magic")
    run.add_argument("--netgen", default="netgen-lvs")
    args = parser.parse_args(argv)
    if args.action == "materialize":
        result = materialize(args.source, args.output_dir, args.manifest,
                             pdk_root=args.pdk_root)
        rc = 0
    else:
        result = compare(args.package_dir, args.gds, args.evidence_dir,
                         pdk_root=args.pdk_root, magic=args.magic, netgen=args.netgen)
        rc = 0 if result["valid"] else 1
    print(json.dumps(result, indent=2, sort_keys=True) + "\n", end="")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
