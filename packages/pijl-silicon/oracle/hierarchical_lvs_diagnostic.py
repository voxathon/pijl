#!/usr/bin/env python3
"""Diagnose a hierarchical reference against an existing Magic extraction.

This is a bounded diagnostic, not an LVS acceptance command or a replacement
for ``layout_verification``.  It preserves the reference and extraction bytes,
places the verbatim installed child definition before the wrapper, and compares
that temporary input.  A second temporary input has one leaf device removed.
No design, route, PDK, setup, or fixture file is changed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout_verification import compare_netlists, paths, sha256, variant_root
from netgen_controls import device_edit_preflight, remove_one_device, subcircuit_span

SCHEMA = "pijl-silicon-hierarchical-lvs-diagnostic/v1"


def definition_first_reference(reference_text: str, library_text: str,
                               child_cell: str) -> tuple[str, str, int]:
    """Return diagnostic text, exact child definition, and its line number."""
    if re.search(r"(?im)^[ \t]*\.subckt[ \t]+" + re.escape(child_cell)
                 + r"(?:[ \t]|$)", reference_text):
        raise ValueError("reference already defines the requested child cell")
    bounds = subcircuit_span(library_text, child_cell)
    if bounds is None:
        raise ValueError(f"installed library has no definition for {child_cell}")
    start, end = bounds
    definition = "".join(library_text.splitlines(keepends=True)[start:end])
    if not definition.endswith("\n"):
        definition += "\n"
    # Debian netgen 1.5.133 uses the leading file character for format
    # discovery: a definition-first file beginning directly with ".SUBCKT"
    # is rejected with "don't know type of file".  A SPICE comment preserves
    # both following byte streams and lets that old reader identify the file.
    return ("* Diagnostic only: installed child, then unchanged wrapper.\n"
            + definition + "\n" + reference_text), definition, start + 1


def run(reference: Path, extracted: Path, family: str, cell: str,
        child_cell: str, evidence: Path, pdk_root: Path,
        netgen: str = "netgen-lvs") -> dict[str, Any]:
    reference = reference.resolve(strict=True)
    extracted = extracted.resolve(strict=True)
    library = paths(pdk_root, family)["reference"]
    if not library.is_file():
        raise FileNotFoundError(library)
    before = (sha256(reference), sha256(extracted), sha256(library))
    # Decode bytes directly rather than using universal-newline text reads:
    # the diagnostic child and wrapper bytes must remain independently exact.
    reference_text = reference.read_bytes().decode("utf-8")
    library_text = library.read_bytes().decode("utf-8")
    resolved_text, child_text, library_line = definition_first_reference(
        reference_text, library_text, child_cell)
    evidence.mkdir(parents=True, exist_ok=False)
    resolved = evidence / "child_first_reference.cdl"
    resolved.write_bytes(resolved_text.encode("utf-8"))
    (evidence / "installed_child_definition.spice").write_bytes(
        child_text.encode("utf-8"))
    broken_text, removed, removed_line = remove_one_device(
        resolved_text, child_cell)
    broken = evidence / "one_leaf_device_open.cdl"
    broken.write_bytes(broken_text.encode("utf-8"))
    edit_preflight = device_edit_preflight(resolved_text, broken_text, child_cell)
    if not edit_preflight["valid"]:
        raise ValueError("leaf negative edit did not retain a real device")

    positive_dir = evidence / "resolved_positive"
    negative_dir = evidence / "leaf_open_negative"
    positive_dir.mkdir()
    negative_dir.mkdir()
    # Netgen 1.5.133 sometimes discards a relative comparison log with
    # "Not logging data" even while returning zero.  Resolve this diagnostic
    # artifact path before invocation; never relax the required log predicate.
    positive_dir = positive_dir.resolve()
    negative_dir = negative_dir.resolve()
    positive = compare_netlists(resolved, extracted, cell, family, positive_dir,
                                netgen=netgen, pdk_root=pdk_root)
    negative = compare_netlists(broken, extracted, cell, family, negative_dir,
                                netgen=netgen, pdk_root=pdk_root)
    after = (sha256(reference), sha256(extracted), sha256(library))
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "status": "diagnostic-only-not-original-comparison-or-layout-acceptance",
        "family": family, "cell": cell, "child_cell": child_cell,
        "reference": str(reference), "reference_sha256": before[0],
        "extracted": str(extracted), "extracted_sha256": before[1],
        "installed_library": str(library), "installed_library_sha256": before[2],
        "child_definition_library_line": library_line,
        "child_definition_sha256": sha256(evidence / "installed_child_definition.spice"),
        "resolved_reference_sha256": sha256(resolved),
        "leaf_open_reference_sha256": sha256(broken),
        "leaf_open_removed_line": removed_line,
        "leaf_open_removed_instance": removed,
        "leaf_open_edit_preflight": edit_preflight,
        "inputs_unchanged": before == after,
        "resolved_positive": positive,
        "leaf_open_negative": negative,
    }
    report["diagnostic_complete"] = bool(
        report["inputs_unchanged"] and edit_preflight["valid"]
        and positive.get("valid") and negative.get("mismatch_valid")
        and not negative.get("not_checked_reported"))
    report["interpretation"] = {
        "placeholder_warning_is_not_physical_evidence": True,
        "resolved_child_matches_by_named_pins": positive.get("pin_lists_equivalent_reported"),
        "leaf_control_has_completed_comparison": negative.get("mismatch_valid"),
        "original_comparison_still_separate": True,
    }
    (evidence / "diagnostic.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=("gf180mcu", "sky130", "ihp-sg13g2"))
    parser.add_argument("--cell", required=True)
    parser.add_argument("--child-cell", required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--extracted", type=Path, required=True)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--netgen", default="netgen-lvs")
    args = parser.parse_args(argv)
    pdk_root = Path(os.environ.get("PDK_ROOT") or "")
    if not pdk_root.is_dir():
        parser.error("PDK_ROOT must name the installed read-only PDK root")
    result = run(args.reference, args.extracted, args.family, args.cell,
                 args.child_cell, args.evidence_dir, pdk_root, args.netgen)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["diagnostic_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
