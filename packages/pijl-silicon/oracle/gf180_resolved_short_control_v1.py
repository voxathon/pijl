#!/usr/bin/env python3
"""Materialize the append-only GF180 resolved-short-control/v1 package.

The short is a new PMOS instance in the installed inv_1 child.  Its source and
body are VDD/VNW; its drain AND gate are ZN.  It therefore connects output ZN
directly to VDD without removing or editing either original transistor.  This
is a real two-terminal short, not the existing child-device-open relabeled.

The source positive and the existing resolved-controls/v1 package are read only.
No layout verifier calls this producer.  Comparison uses the unchanged
layout_verification.compare_netlists/lvs_predicate; netgen must complete and
explicitly diagnose the mismatch.  Not checked is never a negative success.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout_verification import compare_netlists, paths, sha256
from netgen_controls import subcircuit_span

SCHEMA = "pijl-silicon-gf180-resolved-short-control-provenance/v1"
PACKAGE_VERSION = "gf180mcu-inverter-resolved-short-control/v1"
CHILD = "gf180mcu_fd_sc_mcu7t5v0__inv_1"
SHORT_NAME = "child-device-short.reference.cdl"
INJECTED = "X_pijl_short_0 ZN ZN VDD VNW pfet_05v0 W=1.22e-06 L=5e-07"


def inject_short(text: str, cell: str) -> tuple[str, int]:
    """Insert exactly one constant shorting PMOS before the child's .ENDS."""
    start, end = subcircuit_span(text, cell)
    lines = text.splitlines(keepends=True)
    if any(line.strip() == INJECTED for line in lines):
        raise ValueError("short instance already exists in source")
    # .ENDS is the final line of the half-open subcircuit span.
    at = end - 1
    return "".join(lines[:at] + [INJECTED + "\n"] + lines[at:]), at + 1


def short_edit_preflight(before: str, after: str, cell: str) -> dict[str, Any]:
    """Bind the mutation to exact bytes, original-device retention and pins."""
    start, end = subcircuit_span(before, cell)
    after_start, after_end = subcircuit_span(after, cell)
    original_lines = before.splitlines(keepends=True)[start:end]
    edited_lines = after.splitlines(keepends=True)[after_start:after_end]
    inserted = [line.strip() for line in edited_lines if line not in original_lines]
    # Reinsertion order is significant; deleting only the injected line must
    # recover every original byte, including comments, ports and the wrapper.
    recovered = after.replace(INJECTED + "\n", "", 1)
    pins = INJECTED.split()[1:5]
    short_valid = (len(original_lines) + 1 == len(edited_lines)
                   and inserted == [INJECTED] and recovered == before
                   and pins[0] == pins[1] == "ZN" and pins[2:] == ["VDD", "VNW"]
                   and "nfet_05v0" not in INJECTED)
    return {
        "edit_kind": "add-one-pmos-with-drain-and-gate-tied-to-output",
        "inserted_instance": INJECTED,
        "inserted_line_number": after_start + len(edited_lines) - 1,
        "inserted_instances": inserted,
        "original_bytes_recovered_by_single_line_removal": recovered == before,
        "original_subcircuit_lines": len(original_lines),
        "edited_subcircuit_lines": len(edited_lines),
        "short_nets": ["ZN", "VDD"],
        "drain_gate_source_body": pins,
        "device_model": "pfet_05v0",
        "valid": short_valid,
        "failure": None if short_valid else "not exactly one genuine ZN-VDD short insertion",
    }


def materialize(source: Path, output_dir: Path, manifest: Path, *,
                pdk_root: Path) -> dict[str, Any]:
    source = source.resolve(strict=True)
    existing = (source.parent if source.parent.name == "gf180_inverter_resolved_controls_v1"
                else source.parent / "gf180_inverter_resolved_controls_v1")
    existing_open = (existing / "child-device-open.reference.cdl").resolve(strict=True)
    existing_provenance = (existing / "provenance.json").resolve(strict=True)
    output_dir = output_dir.resolve(strict=False)
    output = output_dir / SHORT_NAME
    manifest = manifest.resolve(strict=False)
    library = paths(pdk_root, "gf180mcu")["reference"].resolve(strict=True)
    protected = {source, existing_open, existing_provenance, library}
    if (output in protected or manifest in protected or output == manifest
            or output.exists() or manifest.exists()):
        raise ValueError("package outputs must be new and distinct from all inputs")
    if (output_dir in protected or output_dir in source.parents
            or output_dir in library.parents):
        raise ValueError("refusing to write a package over an input directory")
    before = source.read_bytes()
    library_bytes = library.read_bytes()
    open_bytes = existing_open.read_bytes()
    provenance_bytes = existing_provenance.read_bytes()
    text = before.decode("utf-8")
    bounds = subcircuit_span(library_bytes.decode("utf-8"), CHILD)
    if bounds is None:
        raise ValueError(f"installed library has no definition for {CHILD}")
    start, end = bounds
    modified, line = inject_short(text, CHILD)
    preflight = short_edit_preflight(text, modified, CHILD)
    if not preflight["valid"]:
        raise ValueError("short negative did not pass exact edit preflight")
    output_dir.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        stream.write(modified.encode("utf-8"))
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
        "negative": {
            "path": str(output), "sha256": sha256(output),
            "inserted_line_number": line, "edit_preflight": preflight,
            "distinct_from_existing_open": output.read_bytes() != open_bytes,
        },
        "preserved_inputs": {
            "source_positive_unchanged": source.read_bytes() == before,
            "existing_open_unchanged": existing_open.read_bytes() == open_bytes,
            "existing_provenance_unchanged": existing_provenance.read_bytes() == provenance_bytes,
            "installed_library_unchanged": library.read_bytes() == library_bytes,
            "existing_open_path": str(existing_open),
            "existing_open_sha256": sha256(existing_open),
            "existing_provenance_path": str(existing_provenance),
            "existing_provenance_sha256": sha256(existing_provenance),
        },
        "comparison_contract": {
            "implementation": "layout_verification.compare_netlists/lvs_predicate (unchanged)",
            "negative_required": ["valid=false", "mismatch_valid=true",
                                  "not_checked_reported=false"],
        },
        "reproduce": [
            "cd packages/pijl-silicon && PDK_ROOT=/opt/pdks PYTHONPATH=src "
            "python3 oracle/gf180_resolved_short_control_v1.py materialize "
            "--source oracle/gf180_inverter_resolved_controls_v1/positive.reference.cdl "
            "--output-dir oracle/gf180_inverter_resolved_short_control_v1 "
            "--manifest <scratch>/provenance.json"
        ],
        "status": "append-only-versioned-short-control-not-frozen-not-stage-or-parity-evidence",
    }
    manifest.parent.mkdir(parents=True, exist_ok=True)
    with manifest.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


def compare(package_dir: Path, extracted: Path, evidence: Path, *,
            pdk_root: Path, netgen: str = "netgen-lvs") -> dict[str, Any]:
    """Run only this short control against a caller's Magic-extracted netlist."""
    package_dir = package_dir.resolve(strict=True)
    short_reference = package_dir / SHORT_NAME
    provenance_path = package_dir / "provenance.json"
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    if sha256(short_reference) != provenance["negative"]["sha256"]:
        raise ValueError("short bytes do not match versioned provenance")
    extracted = extracted.resolve(strict=True)
    evidence = evidence.resolve(strict=False)
    evidence.mkdir(parents=True, exist_ok=False)
    result = compare_netlists(short_reference, extracted, "inverter", "gf180mcu",
                              evidence, netgen=netgen, pdk_root=pdk_root)
    result.update(
        schema="pijl-silicon-gf180-resolved-short-control-comparison/v1",
        package_version=PACKAGE_VERSION,
        status="comparison-evidence-not-original-verdict-or-stage-or-parity-claim",
        package_provenance={"path": str(provenance_path),
                            "sha256": sha256(provenance_path)},
        short_reference_sha256=sha256(short_reference),
        extracted_sha256=sha256(extracted),
        complete=bool(result.get("valid") is False
                      and result.get("mismatch_valid") is True
                      and not result.get("not_checked_reported")),
    )
    (evidence / "short-comparison.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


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
    run.add_argument("--extracted", type=Path, required=True)
    run.add_argument("--evidence-dir", type=Path, required=True)
    run.add_argument("--pdk-root", type=Path,
                     default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    run.add_argument("--netgen", default="netgen-lvs")
    args = parser.parse_args(argv)
    if args.action == "materialize":
        result = materialize(args.source, args.output_dir, args.manifest,
                             pdk_root=args.pdk_root)
        rc = 0
    else:
        result = compare(args.package_dir, args.extracted, args.evidence_dir,
                         pdk_root=args.pdk_root, netgen=args.netgen)
        rc = 0 if result["complete"] else 1
    print(json.dumps(result, indent=2, sort_keys=True) + "\n", end="")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
