#!/usr/bin/env python3
"""Compare a real routed design's pijl-extracted GDS connectivity with netgen.

This is deliberately a different comparison from ``routed_lvs.py``: Magic is
not run.  The layout side is the SPICE written by pijl-silicon's own extractor
from the routed GDS.  The GF180 reference side is the installed standard-cell
transistor definition plus the logical wrapper already defined independently
in ``routed_lvs.py``.  Sky130 and IHP references are selected verbatim from
the installed libraries; their thin wrappers bind each installed child pin to
the design-declared top port through the design's own explicit nets, not an
extracted netlist.  The ``physical.pin_map`` ``out`` key is only a generic
cell-port alias: it is not a declared top-level port name and is never used as
one.  Routed DEF and GDS are both generated and hashed; no DEF pin alias,
case-folding, netlist rewrite, or setup-file modification is used.

The positive comparison must meet layout_verification's strict native-netgen
predicate.  A second comparison removes one real transistor from the installed
child definition and must complete with an explicit mismatch.  A passing result
is connectivity evidence only: it does not run DRC, establish extraction/RC
agreement, freeze fixtures, or claim a stage, score, or sign-off.

Example (run from packages/pijl-silicon):

  PDK_ROOT=/opt/pdks PYTHONPATH=src:oracle python3 \
    oracle/routed_connectivity.py gf180mcu \
    --design designs/inverter/v2/gf180mcu.json --seed 0 \
    --work-dir /tmp/pijl-routed-connectivity --json report.json
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from environment import sha256
from layout_verification import compare_netlists, paths
from netgen_controls import device_edit_preflight, remove_one_device
from routed_lvs import DESIGNS, materialize_reference
import re
import shutil

SCHEMA = "pijl-silicon-routed-pijl-netgen-connectivity/v1"
EXPECTED_PIN_MAPS = {
    "gf180mcu": {"a": "I", "out": "ZN"},
    "sky130": {"a": "A", "out": "Y"},
    "ihp-sg13g2": {"a": "A", "out": "Y"},
}


def _comparison_summary(result: dict[str, Any]) -> dict[str, Any]:
    """Keep strict verdicts and log locations; the complete logs stay on disk."""
    keys = (
        "command", "returncode", "setup", "valid", "mismatch_valid",
        "circuits_match_uniquely", "netlists_match_uniquely",
        "pin_lists_equivalent_reported", "pin_mismatch_reported",
        "missing_pin_reported", "not_checked_reported", "explicit_mismatch",
        "log_explicit_mismatch", "lvs_done", "comparison_log_present",
        "log", "netgen_stdout", "log_sha256", "comparison_log_tail",
    )
    return {key: result.get(key) for key in keys}


def _selected_subckt(source: Path, cell: str, destination: Path) -> None:
    """Copy exactly one installed subckt, preserving every device line."""
    text = source.read_text(encoding="utf-8", errors="strict")
    match = re.search(r"(?im)^\s*\.subckt\s+" + re.escape(cell) + r"(?:\s|$)", text)
    if not match:
        raise ValueError(f"installed cell {cell!r} not found in {source}")
    end = re.search(r"(?im)^\s*\.ends(?:\s+\S+)?\s*$", text[match.start():])
    if not end:
        raise ValueError(f"unterminated installed subckt {cell!r}")
    destination.write_text(text[match.start():match.start() + end.end()] + "\n", encoding="utf-8")


def _declared_pin_bindings(design_source: dict[str, Any], cell_id: str,
                           child_pins: Sequence[str], *,
                           supply_pins: Sequence[str] = ()) -> dict[str, str]:
    """Bind installed child pins to source-declared top ports, fail closed.

    The binding comes only from the design source's declared ``inputs`` /
    ``outputs`` and its explicit driver/load nets.  It never reads the pijl
    extractor's output, never case-folds, and never substitutes the generic
    ``physical.pin_map`` ``out`` alias for a top-level port name.
    """
    ports = [port["name"] for port in
             list(design_source.get("inputs", [])) + list(design_source.get("outputs", []))]
    if len(ports) != len(set(ports)) or not ports:
        raise ValueError("design top-level port declarations are empty or duplicated")
    binding: dict[str, str] = {}
    for pin in child_pins:
        hits: set[str] = set()
        for net in design_source.get("nets", []):
            endpoints = list(net.get("drivers", [])) + list(net.get("loads", []))
            on_cell = any(endpoint.get("cell") == cell_id
                          and endpoint.get("pin") == pin for endpoint in endpoints)
            if not on_cell:
                continue
            for endpoint in endpoints:
                if "cell" not in endpoint and endpoint.get("pin") in ports:
                    hits.add(endpoint["pin"])
        if not hits and pin in supply_pins:
            continue
        if len(hits) != 1:
            raise ValueError(
                f"child pin {pin!r} does not have exactly one declared top-port "
                f"binding in the design source: {sorted(hits)!r}")
        binding[pin] = next(iter(hits))
    return binding


def materialize_family_reference(design: str, family: str, workspace: Path, *,
                                 pdk_root: Path,
                                 design_source: dict[str, Any] | None = None
                                 ) -> tuple[Path, dict[str, Any]]:
    """Materialize the thin logical wrapper and exact installed child SPICE."""
    if family == "gf180mcu":
        return materialize_reference(design, workspace, pdk_root=pdk_root)
    library_paths = paths(pdk_root, family)
    source = library_paths["reference"]
    child = {"sky130": "sky130_fd_sc_hd__inv_1", "ihp-sg13g2": "sg13g2_inv_1"}[family]
    # Debian netgen 1.5.133 dispatches SPICE input by suffix and rejects
    # .cdl before parsing it. .spc is its native SPICE/CDL extension. Renaming
    # the exact materialized bytes does not alter any circuit or PDK source.
    destination = workspace / f"{design}.reference.spc"
    selected = workspace / f"installed-{child}.cdl"
    _selected_subckt(source, child, selected)
    if not isinstance(design_source, dict):
        raise ValueError(
            "source-declared design is required for independent pin identity")
    child_id = design_source["cells"][0]["id"]
    selected_text = selected.read_text(encoding="utf-8")
    child_decl = next(line for line in selected_text.splitlines()
                      if re.match(r"(?i)^\s*\.subckt\s", line)).split()
    child_pins = child_decl[2:]
    if not child_pins:
        raise ValueError(f"installed child {child!r} declares no pins")
    # Independent electrical supply bindings are explicit per family.  Only
    # signal identity is inferred, and only from the design's declared nets.
    supplies = {
        "sky130": {"VGND": "VSS", "VNB": "VSS", "VPB": "VDD", "VPWR": "VDD",
                   "VDD": "VDD", "VSS": "VSS"},
        "ihp-sg13g2": {"VDD": "VDD", "VSS": "VSS"},
    }[family]
    binding = _declared_pin_bindings(design_source, child_id, child_pins,
                                     supply_pins=tuple(supplies))
    # Bind every installed child pin in its own declared order.  Supply pins
    # use the design's declared supply net names, which are also the routed
    # DEF power/ground pin names; no positional signal list is hardcoded here.
    unknown_supplies = set(supplies).intersection(binding)
    if unknown_supplies:
        raise ValueError(f"supply pins unexpectedly bound as signals: {sorted(unknown_supplies)!r}")
    pins = tuple(supplies[pin] if pin in supplies else binding[pin]
                 for pin in child_pins)
    logical_ports: list[str] = []
    for port in list(design_source.get("inputs", [])) + list(design_source.get("outputs", [])):
        if port["name"] not in logical_ports:
            logical_ports.append(port["name"])
    for supply in ("VDD", "VSS"):
        if supply not in logical_ports:
            logical_ports.append(supply)
    if set(pins) != set(logical_ports):
        raise ValueError(
            f"wrapper terminals {sorted(set(pins))!r} do not equal declared "
            f"top ports/supplies {sorted(logical_ports)!r}")
    instance = workspace / f"{design}.instance.cdl"
    instance.write_text("X_i_0 " + " ".join(pins) + " " + child + "\n", encoding="utf-8")
    wrapper = (f".subckt {design} " + " ".join(logical_ports) + "\n"
               + instance.read_text(encoding="utf-8")
               + f".ends {design}\n")
    with destination.open("w", encoding="utf-8") as output:
        output.write(wrapper)
        output.write(selected.read_text(encoding="utf-8"))
    provenance = {
        "reference_library": str(source), "reference_sha256": sha256(source),
        "installed_child": child, "instance_child": child,
        "selected_child_sha256": sha256(selected),
        "instance_sha256": sha256(instance), "reference_sha256_materialized": sha256(destination),
        "wrapper": wrapper,
        "pin_identity": {
            "source": "design-declared inputs/outputs and explicit nets",
            "child_declaration": " ".join(child_decl),
            "child_pin_to_top_port": binding,
            "child_supply_to_top_net": supplies,
            "instance_nets": list(pins),
            "top_ports": logical_ports,
        },
    }
    for key in ("ref", "child", "inst"):
        provenance.pop(key, None)
    return destination, provenance


def compare_routed(reference: Path, extracted: Path, design: str, family: str,
                   workspace: Path, *, netgen: str = "netgen-lvs",
                   pdk_root: Path = Path("/opt/pdks")) -> dict[str, Any]:
    """Run independent positive and removed-device native-netgen comparisons."""
    if design not in DESIGNS:
        raise ValueError(f"no independent installed-child reference for {design!r}")
    workspace.mkdir(parents=True, exist_ok=False)
    positive_dir = workspace / "positive"
    positive_dir.mkdir()
    positive = compare_netlists(reference, extracted, design, family, positive_dir,
                                netgen=netgen, pdk_root=pdk_root)

    source_before = reference.read_bytes()
    child = DESIGNS[design]["child"] if family == "gf180mcu" else {"sky130": "sky130_fd_sc_hd__inv_1", "ihp-sg13g2": "sg13g2_inv_1"}[family]
    modified, removed, line = remove_one_device(source_before.decode("utf-8"), child)
    preflight = device_edit_preflight(source_before.decode("utf-8"), modified, child)
    if not preflight["valid"]:
        raise ValueError("removed-device control selection is invalid: "
                         + preflight["failure"])
    negative_dir = workspace / "removed_device"
    negative_dir.mkdir()
    negative_reference = negative_dir / "reference.spc"
    negative_reference.write_bytes(modified.encode("utf-8"))
    negative = compare_netlists(negative_reference, extracted, design, family,
                                negative_dir, netgen=netgen, pdk_root=pdk_root)
    source_unchanged = reference.read_bytes() == source_before
    if not source_unchanged:
        raise RuntimeError("positive reference changed during negative-control generation")

    match = positive.get("valid") is True
    detected = bool(negative.get("valid") is False
                    and negative.get("mismatch_valid") is True
                    and not negative.get("not_checked_reported"))
    return {
        "connectivity_match": match,
        "negative_control_detected": detected,
        "valid": bool(match and detected),
        "positive": _comparison_summary(positive),
        "removed_device": _comparison_summary(negative),
        "removed_device_edit": {
            "child": child, "removed_instance": removed,
            "removed_line_number": line, "preflight": preflight,
            "source_unchanged": source_unchanged,
            "negative_sha256": sha256(negative_reference),
        },
    }


def generate_and_compare(design_path: Path, family: str, seed: int,
                         workspace: Path, *, netgen: str = "netgen-lvs",
                         pdk_root: Path = Path("/opt/pdks")) -> dict[str, Any]:
    """Generate real placement/routing artifacts, then compare GDS extraction."""
    if family not in ("gf180mcu", "sky130", "ihp-sg13g2"):
        raise ValueError(f"unsupported PDK family: {family}")
    workspace = workspace.resolve(strict=False)
    workspace.mkdir(parents=True, exist_ok=False)
    design_path = design_path.resolve(strict=True)
    design_source = json.loads(design_path.read_text(encoding="utf-8"))
    design = design_source.get("name")
    if design not in DESIGNS:
        raise ValueError(f"unsupported routed-connectivity design: {design!r}")
    if design_source.get("pdk") != family:
        raise ValueError("design PDK does not match the selected family")
    cells = design_source.get("cells", [])
    if len(cells) != 1 or cells[0].get("kind") != (DESIGNS[design]["child"] if family == "gf180mcu" else {"sky130": "sky130_fd_sc_hd__inv_1", "ihp-sg13g2": "sg13g2_inv_1"}[family]):
        raise ValueError("design does not contain the expected independent standard cell")
    pin_map = cells[0].get("physical", {}).get("pin_map")
    if pin_map != EXPECTED_PIN_MAPS[family]:
        raise ValueError("design pin map differs from the independent logical wrapper")

    # Import the product only after validating the explicit independent source.
    from pijl_silicon import pdk
    from pijl_silicon.extract import extract_file
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text as placement_def_text
    from pijl_silicon.route import route_file

    def_io = importlib.import_module("pijl_silicon.io.def")
    process = pdk.load(family, pdk_root)
    placed = def_io.parse(placement_def_text(place(process, design_source, seed=seed)))
    placed_def = workspace / "placed.def"
    def_io.write(placed, placed_def)
    routed_def = workspace / "routed.def"
    route_json = workspace / "route.json"
    routed_gds = workspace / "routed.gds"
    routed = route_file(placed, process, seed=seed, def_output=routed_def,
                        json_output=route_json, gds_output=routed_gds)
    # Read back the actual DEF artifact, rather than reporting only the object
    # from which it was serialized.  This also binds the requested top name.
    routed_document = def_io.read(routed_def)
    if routed_document.design != design:
        raise ValueError("routed DEF top differs from the independent reference top")

    extracted_spice = workspace / "pijl_extracted.spice"
    extraction_json = workspace / "pijl_extract.json"
    extracted = extract_file(routed_gds, process, top=design,
                             spice_output=extracted_spice,
                             json_output=extraction_json)
    reference, provenance = materialize_family_reference(design, family, workspace,
                                                          pdk_root=pdk_root,
                                                          design_source=design_source)
    comparison = compare_routed(reference, extracted_spice, design, family,
                                workspace / "netgen", netgen=netgen,
                                pdk_root=pdk_root)
    extraction_report = json.loads(extraction_json.read_text(encoding="utf-8"))
    report = {
        "schema": SCHEMA,
        "status": "connectivity-only-not-drc-not-stage-or-parity-evidence",
        "family": family,
        "design": design,
        "seed": seed,
        "design_source": {"path": str(design_path), "sha256": sha256(design_path)},
        "artifacts": {
            "placed_def": {"path": str(placed_def), "sha256": sha256(placed_def)},
            "routed_def": {"path": str(routed_def), "sha256": sha256(routed_def)},
            "routed_gds": {"path": str(routed_gds), "sha256": sha256(routed_gds)},
            "pijl_spice": {"path": str(extracted_spice), "sha256": sha256(extracted_spice)},
        },
        "reference_provenance": provenance,
        "route_metrics": routed.metrics,
        "extraction": {
            "ports": list(extracted.ports),
            "device_count": len(extracted.devices),
            "devices": [device.as_dict() for device in extracted.devices],
            # Preserve the product's own unrun-oracle fields verbatim.
            "oracle": extraction_report["oracle"],
        },
        "comparison": comparison,
        "connectivity_match": comparison["connectivity_match"],
        "negative_control_detected": comparison["negative_control_detected"],
    }
    route_complete = routed.metrics.get("unrouted_nets") == 0
    report["valid"] = bool(route_complete and comparison["valid"])
    if not route_complete:
        report["failure"] = "route did not connect every net"
    elif not comparison["connectivity_match"]:
        report["failure"] = "native netgen did not establish strict connectivity equality"
    elif not comparison["negative_control_detected"]:
        report["failure"] = "native netgen did not detect the removed-device control"
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=("gf180mcu", "sky130", "ihp-sg13g2"))
    parser.add_argument("--design", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--pdk-root", type=Path,
                        default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--netgen", default="netgen-lvs")
    args = parser.parse_args(argv)
    report = generate_and_compare(args.design, args.family, args.seed,
                                  args.work_dir, netgen=args.netgen,
                                  pdk_root=args.pdk_root)
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.json:
        args.json.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
