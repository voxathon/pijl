#!/usr/bin/env python3
"""Independent Magic/netgen-lvs comparison of a routed GF180 GDS artifact.

The transistor child and the logical wrapper are *separate* comparisons.  A
matching transistor child does not prove that logical top-level labels are
bound correctly.  In particular, Magic may retain child pin names (I/ZN or
A1/A2/ZN) on wrapper nets where the design declares a/b/y.  Netgen's explicit
pin-table mismatches remain RED; they are never renamed, reordered or ignored.

The positive reference is materialized from the installed standard-cell SPICE
definition plus an explicit logical wrapper.  A second reference removes one
transistor from that child and must produce a completed netgen mismatch.  The
PDK is read-only and no reference is inferred from either extractor's output.
This is compatibility/comparison evidence, not an LVS sign-off or frozen
fixture.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout_verification import compare_netlists, execute_magic, paths, sha256
from netgen_controls import device_edit_preflight, remove_one_device, subcircuit_span
from routed_pin_aliases import analyze_def_pin_aliases
from routed_alias_netgen import verify_explicit_aliases

SCHEMA = "pijl-silicon-routed-lvs/v2"
DESIGNS = {
    "inverter": {
        "child": "gf180mcu_fd_sc_mcu7t5v0__inv_1",
        "ports": "a y VDD VSS VNW VPW",
        "instance_nets": "a y VDD VNW VPW VSS",
    },
    "nand2": {
        "child": "gf180mcu_fd_sc_mcu7t5v0__nand2_1",
        "ports": "a b y VDD VSS VNW VPW",
        "instance_nets": "a b y VDD VNW VPW VSS",
    },
}


def pin_mismatch_rows(comparison_log: str) -> list[dict[str, str]]:
    """Return the visible two-sided pin table mismatches, without repairing them."""
    rows = []
    for line in comparison_log.splitlines():
        if "|" not in line or not re.search(r"\*\*\s*mismatch\s*\*\*", line,
                                            re.IGNORECASE):
            continue
        left, right = line.split("|", 1)
        marker = re.search(r"\*\*\s*mismatch\s*\*\*", right, re.IGNORECASE)
        rows.append({"reference": left.strip(),
                     "layout": right[:marker.start()].strip(),
                     "raw": line})
    return rows


def materialize_reference(design: str, workspace: Path, *,
                          pdk_root: Path) -> tuple[Path, dict[str, Any]]:
    spec = DESIGNS[design]
    child = spec["child"]
    library = paths(pdk_root, "gf180mcu")["reference"].resolve(strict=True)
    library_bytes = library.read_bytes()
    text = library_bytes.decode("utf-8")
    bounds = subcircuit_span(text, child)
    if bounds is None:
        raise ValueError(f"installed library has no definition for {child}")
    first, last = bounds
    lines = text.splitlines(keepends=True)
    definition = "".join(lines[first:last])
    if not definition.endswith("\n"):
        definition += "\n"
    # Do not rename the child or any of its pins.  The wrapper maps the design's
    # logical ports positionally onto the installed child's declared pin order.
    wrapper = (f".SUBCKT {design} {spec['ports']}\n"
               f"X0 {spec['instance_nets']} {child}\n.ENDS {design}\n")
    generated = ("* Independent routed-layout reference; installed child is verbatim.\n"
                 + definition + "\n" + wrapper)
    destination = workspace / f"{design}.reference.cdl"
    destination.write_bytes(generated.encode("utf-8"))
    provenance = {
        "library": str(library), "library_sha256": hashlib.sha256(library_bytes).hexdigest(),
        "child": child, "child_first_line": first + 1, "child_last_line": last,
        "child_definition_sha256": hashlib.sha256(definition.encode("utf-8")).hexdigest(),
        "wrapper": wrapper, "reference": str(destination),
        "reference_sha256": sha256(destination),
    }
    return destination, provenance


def alias_negative_control_detected(result: dict[str, Any]) -> bool:
    """Require a fresh native mismatch, not successful equates on damaged circuits.

    Netgen can reject ``equate nodes`` after the initial comparison has already
    flattened non-matching subcircuits.  Such an ``Unable`` result is not fault
    detection by itself: the caller must independently require the ordinary
    strict removed-device mismatch.  Here, only a completed final verification
    that still disagrees qualifies the alias-aware control.
    """
    return bool(result.get("returncode") == 0
                and result.get("valid") is False
                and result.get("verify_completed") is True
                and result.get("verify_equivalent") == "0")


def _comparison_summary(result: dict[str, Any]) -> dict[str, Any]:
    """Retain the full logs separately while exposing exact strict predicates."""
    keys = ("command", "returncode", "valid", "mismatch_valid",
            "circuits_match_uniquely", "netlists_match_uniquely",
            "pin_lists_equivalent_reported", "pin_mismatch_reported",
            "missing_pin_reported", "not_checked_reported", "lvs_done",
            "comparison_log_present", "log", "netgen_stdout", "log_sha256",
            "comparison_log_tail")
    return {key: result.get(key) for key in keys}


def verify_routed(gds: Path, design: str, evidence: Path, *,
                  magic: str = "/usr/local/bin/magic", netgen: str = "netgen-lvs",
                  pdk_root: Path = Path("/opt/pdks"),
                  routed_def: Path | None = None) -> dict[str, Any]:
    if design not in DESIGNS:
        raise ValueError(f"unsupported routed-LVS design: {design}")
    gds = gds.resolve(strict=True)
    evidence = evidence.resolve(strict=False)
    evidence.mkdir(parents=True, exist_ok=False)
    work = evidence / "work"
    work.mkdir()
    reference, provenance = materialize_reference(design, work, pdk_root=pdk_root)
    magic_result = execute_magic("gf180mcu", design, gds, reference, work,
                                 magic=magic, pdk_root=pdk_root)
    report = {
        "schema": SCHEMA,
        "status": "not-frozen-not-stage-or-parity-evidence",
        "family": "gf180mcu", "design": design,
        "gds": {"path": str(gds), "sha256": sha256(gds)},
        "reference_provenance": provenance,
        "magic_drc": magic_result["drc"],
        "magic_extraction": magic_result["extraction"],
        "controls": {},
    }
    if not magic_result["extraction"]["valid"]:
        report.update(valid=False, lvs_match=False,
                      failure="Magic extraction did not complete with the requested top cell")
        return report
    extracted = Path(magic_result["extraction"]["netlist"])
    child = DESIGNS[design]["child"]
    child_dir = evidence / "child_positive"
    child_dir.mkdir()
    child_result = compare_netlists(reference, extracted, child, "gf180mcu", child_dir,
                                    netgen=netgen, pdk_root=pdk_root)
    top_dir = evidence / "logical_top"
    top_dir.mkdir()
    top_result = compare_netlists(reference, extracted, design, "gf180mcu", top_dir,
                                  netgen=netgen, pdk_root=pdk_root)
    negative_dir = evidence / "child_removed_device"
    negative_dir.mkdir()
    source_before = reference.read_bytes()
    modified, removed, line = remove_one_device(source_before.decode("utf-8"), child)
    preflight = device_edit_preflight(source_before.decode("utf-8"), modified, child)
    negative = negative_dir / "reference.cdl"
    negative.write_bytes(modified.encode("utf-8"))
    negative_result = compare_netlists(negative, extracted, child, "gf180mcu", negative_dir,
                                       netgen=netgen, pdk_root=pdk_root)
    # Alias handling cannot substitute for a top-level fault injection.  The
    # same child with one removed transistor is also compared at the wrapper;
    # this catches a future implementation that reports connectivity without
    # completing a genuine top-level comparison.
    top_negative_dir = evidence / "logical_top_removed_device"
    top_negative_dir.mkdir()
    top_negative_result = compare_netlists(
        negative, extracted, design, "gf180mcu", top_negative_dir,
        netgen=netgen, pdk_root=pdk_root)
    if reference.read_bytes() != source_before:
        raise RuntimeError("positive reference changed during negative-control generation")
    rows = pin_mismatch_rows(top_result.get("comparison_log_tail", ""))
    report["controls"] = {
        "child_positive": _comparison_summary(child_result),
        "logical_top": {**_comparison_summary(top_result), "pin_mismatch_rows": rows},
        "child_removed_device": _comparison_summary(negative_result),
        "logical_top_removed_device": _comparison_summary(top_negative_result),
        "removed_device_edit": {
            "child": child, "removed_instance": removed, "removed_line_number": line,
            "preflight": preflight, "source_unchanged": reference.read_bytes() == source_before,
            "negative_sha256": sha256(negative),
        },
    }
    child_ok = child_result.get("valid") is True
    top_ok = top_result.get("valid") is True
    negative_ok = (negative_result.get("valid") is False
                   and negative_result.get("mismatch_valid") is True
                   and not negative_result.get("not_checked_reported"))
    top_negative_ok = (top_negative_result.get("valid") is False
                       and top_negative_result.get("mismatch_valid") is True
                       and not top_negative_result.get("not_checked_reported"))
    report.update(
        drc_clean=magic_result["drc"]["clean"],
        child_lvs_match=child_ok,
        lvs_match=top_ok,
        negative_control_detected=negative_ok,
        top_negative_control_detected=top_negative_ok,
        valid=bool(magic_result["drc"]["clean"] and child_ok and top_ok
                   and negative_ok and top_negative_ok),
    )
    if routed_def is not None:
        alias = analyze_def_pin_aliases(
            routed_def, design, child, reference, extracted,
            top_result.get("comparison_log_tail", ""), pdk_root=pdk_root,
            strict_result=top_result, negative_result=top_negative_result)
        # A strict native match already includes equivalent pin labels.  The
        # validated DEF/LEF bindings are then evidence about the source
        # mapping, not a reason to run an empty ``equate classes`` command.
        # Only a mismatch-only native result needs explicit post-compare
        # equates and a fresh verification.  Never run either on bad bindings.
        bindings = alias.get("bindings", [])
        native_strict_match = (top_ok and alias.get("binding_valid")
                               and alias.get("strict_match_without_pin_mismatch"))
        if native_strict_match:
            top_alias = None
            negative_alias = None
            negative_alias_ok = True
        else:
            setup = paths(pdk_root, "gf180mcu")["netgen"]
            alias_pairs = [(b["reference"], b["layout"]) for b in bindings]
            top_alias = verify_explicit_aliases(
                reference=reference, extracted=extracted, cell=design, aliases=alias_pairs,
                setup=setup, workspace=evidence / "logical_top_alias_netgen",
                netgen=netgen) if alias.get("binding_valid") else {
                    "valid": False, "returncode": None, "design": design, "equates": [],
                    "failure": "DEF/LEF alias binding validation failed"}
            negative_alias = verify_explicit_aliases(
                reference=negative, extracted=extracted, cell=design, aliases=alias_pairs,
                setup=setup, workspace=evidence / "logical_top_removed_alias_netgen",
                netgen=netgen) if alias.get("binding_valid") else {
                    "valid": False, "returncode": None, "design": design, "equates": [],
                    "failure": "DEF/LEF alias binding validation failed"}
            # Positive aliases require every native equate.  A deliberately
            # damaged circuit can instead make equates fail after netgen
            # flattens unmatched children; only the fresh final mismatch (plus
            # top_negative_ok below) validates that negative control.
            negative_alias_ok = alias_negative_control_detected(negative_alias)
        report["controls"]["logical_top_alias_netgen"] = top_alias
        report["controls"]["logical_top_removed_alias_netgen"] = negative_alias
        alias = analyze_def_pin_aliases(
            routed_def, design, child, reference, extracted,
            top_result.get("comparison_log_tail", ""), pdk_root=pdk_root,
            strict_result=top_result, negative_result=top_negative_result,
            netgen_result=top_alias)
        alias_negative_ok = (top_negative_ok and negative_alias_ok)
        alias_valid = (child_ok and alias["binding_valid"] and alias["valid"]
                       and negative_ok and alias_negative_ok)
        report["def_pin_alias_evidence"] = alias
        report["logical_connectivity_match"] = alias_valid
        report["routed_def"] = {
            "path": str(routed_def.resolve()), "sha256": sha256(routed_def)}
        # ``lvs_match`` and ``valid`` deliberately remain strict.  The alias
        # verdict is not a top-level LVS pass and never changes the CLI exit.
    else:
        report["logical_connectivity_match"] = top_ok
    failures = []
    if not report["drc_clean"]:
        failures.append("Magic DRC is not clean")
    if not child_ok:
        failures.append("netgen transistor-child comparison did not match uniquely")
    if not top_ok:
        suffix = ("; separate explicit DEF/LEF pin-alias verdict is true, not a strict LVS pass"
                  if report.get("logical_connectivity_match") and not top_ok else "")
        failures.append("netgen logical-top comparison is RED"
                        + (f": pin mismatches {[(r['reference'], r['layout']) for r in rows]}"
                           if rows else "; inspect complete netgen logs") + suffix)
    if routed_def is not None and not report["logical_connectivity_match"]:
        failures.append("explicit DEF/LEF pin-alias connectivity comparison is RED")
    if not negative_ok:
        failures.append("netgen child removed-device control was not detected")
    if not top_negative_ok:
        failures.append("netgen logical-top removed-device control was not detected")
    if failures:
        report["failure"] = "; ".join(failures)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", choices=tuple(DESIGNS))
    parser.add_argument("--gds", type=Path, required=True)
    parser.add_argument("--routed-def", type=Path,
                        help="Caller-routed DEF; independently validate its PIN-to-child aliases "
                             "as a separate verdict (strict lvs_match/exit remain RED)")
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--pdk-root", type=Path,
                        default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--magic", default="/usr/local/bin/magic")
    parser.add_argument("--netgen", default="netgen-lvs")
    args = parser.parse_args(argv)
    report = verify_routed(args.gds, args.design, args.evidence_dir,
                           magic=args.magic, netgen=args.netgen, pdk_root=args.pdk_root,
                           routed_def=args.routed_def)
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.json:
        args.json.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
