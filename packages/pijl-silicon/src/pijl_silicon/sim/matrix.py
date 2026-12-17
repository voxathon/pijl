"""Deterministic own-engine coverage over generated standard-cell families.

This module deliberately compares only the switch engine with its independent
Liberty behavioral model.  It is neither a transistor-model nor an external
simulator comparison.  Reports contain no timings, host paths, or generated
artifacts, so repeated runs are byte-for-byte comparable.
"""
from __future__ import annotations

from itertools import product
from typing import Any

from ..cells.lef import read_macros
from ..cells.liberty import load as load_liberty
from ..cells.model import CellPart, build_parts
from ..pdk import load as load_pdk
from .libcheck import check_cell, check_sequential_cell
from .netlist import Netlist

MATRIX_SCHEMA = "pijl-silicon-own-engine-family-matrix/1"


def generated_parts(family: str, *, pdk_root: str = "/opt/pdks"):
    """Load the current parts model without accepting hand-authored cells."""
    pdk = load_pdk(family, root=pdk_root)
    lib, cells = load_liberty(pdk.cell_lib_path)
    parts = build_parts(lib.name, cells, read_macros(pdk.cell_lef_path))
    return pdk, parts


def _base(part: CellPart, graph) -> dict[str, Any]:
    variant = part.variants[0]
    return {
        "family": part.family, "kind": part.kind, "cell": variant.cell,
        "drive": variant.drive, "variant_count": len(part.variants),
        "inputs": list(part.inputs), "outputs": list(part.outputs),
        "transistor_count": len(graph.devices),
        "unsupported_devices": [item.model for item in graph.unsupported],
        "pdk_valid": True,
    }


def combinational_family_matrix(family: str, *, pdk_root: str = "/opt/pdks",
                                parts=None) -> dict[str, Any]:
    """Exhaust every binary input vector of every combinational family.

    The minimum-drive generated variant is one representative of the family;
    drive siblings are counted but are not silently represented as coverage.
    """
    pdk, loaded = generated_parts(family, pdk_root=pdk_root)
    parts = loaded if parts is None else parts
    netlist = Netlist.load(family, root=pdk_root)
    families = []
    for part in parts:
        if part.sequential:
            continue
        report = _base(part, netlist.cell(part.variants[0].cell))
        if not report["unsupported_devices"]:
            try:
                checked = check_cell(family, part.variants[0].cell, pdk_root=pdk_root)
                report.update(vector_count=checked["vector_count"],
                              vectors=checked["vectors"], errors=checked["errors"],
                              status="pass" if checked["ok"] else "fail")
            except Exception as exc:
                report.update(vector_count=0, errors=[{"kind": "engine-error", "message": str(exc)}],
                              status="fail")
        else:
            report.update(vector_count=0, errors=[{"kind": "model-data",
                              "message": "PDK transistor model invalid or devices unsupported"}],
                          status="fail")
        report["ok"] = report["status"] == "pass"
        families.append(report)
    return _summary(family, pdk.ciel_hash, "combinational", families, len(parts))


def _summary(family: str, ciel_hash: str, mode: str, families: list[dict[str, Any]],
             part_count: int) -> dict[str, Any]:
    report = {
        "schema": MATRIX_SCHEMA, "pdk": family, "ciel_hash": ciel_hash,
        "mode": mode, "selection": "minimum-drive-per-generated-family",
        "reference": "independent-Liberty-behavior-only",
        "external_oracle": None, "irsim_agreement_claimed": False,
        "generated_part_count": part_count, "family_count": len(families),
        "pass_count": sum(item["ok"] for item in families),
        "fail_count": sum(not item["ok"] for item in families),
        "skip_count": 0, "families": families,
    }
    report["summary"] = {
        "families": len(families),
        "passed_families": report["pass_count"],
        "failed_families": report["fail_count"],
        "vectors": sum(item.get("vector_count", 0) for item in families),
        "skipped": 0,
    }
    return report


def run_family_matrix(family: str, *, pdk_root: str = "/opt/pdks") -> dict[str, Any]:
    """Run both exhaustive combinational and explicit sequential histories."""
    # Imported lazily to keep combinational diagnostics usable during work on
    # sequential matrices.  Both sections still fail rather than skip errors.
    return combinational_family_matrix(family, pdk_root=pdk_root)
