"""Canonical score documents and deterministic design-by-PDK grids.

Unknown results remain null.  A grid is execution evidence, not a leaderboard
entry: callers decide separately whether a completed run may be committed.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Iterable, Mapping

_PACKAGE = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = _PACKAGE / "designs" / "manifest.json"


def _is_rv32e(design: str | Path) -> bool:
    name = Path(design).stem
    return name.lower().replace("-", "").replace("_", "") == "rv32e"


def null_score(design: str | Path, pdk: str, seed: int = 0) -> dict:
    """Return the complete stage-0 score schema without inventing results.

    The RV32E proctor gate applies even to null scores: emitting one would make
    the gated design look like an attempted benchmark row.  This constructor
    does not claim that ``design`` resolved to an input file; use ``score_file``
    at the CLI file boundary for that check.
    """
    if _is_rv32e(design):
        raise ValueError("RV32E cannot be scored before PROCTOR SIGN-OFF: rv32e")
    return {
        "design": Path(design).stem,
        "pdk": pdk,
        "seed": seed,
        "cells": None,
        "cartoon_parts": None,
        "drc": {"ours": None, "oracle": None, "agree": None},
        "lvs": {"pass": None},
        "wirelength_um": None,
        "vias": None,
        "max_track_util": None,
        "runtime_s": {"place": None, "route": None, "drc": None, "extract": None},
    }


def _cartoon_kind(kind: str) -> bool:
    """Recognize pijl generic gates, not arbitrary names containing a keyword."""
    if kind.startswith("cartoon:"):
        return kind.removeprefix("cartoon:") in {"AND", "BUF", "NAND", "NOT", "OR", "TRI", "XOR"}
    return kind in {"AND", "BUF", "NAND", "NOT", "OR", "REG", "TRI", "XOR"}


def _resolved_counts(design: Mapping[str, Any]) -> tuple[str, int, int]:
    """Read only design identity and instance facts from a resolved netlist.

    A mapped export identifies its physical cells with ``physical`` and keeps
    their logical source in ``source_generic_kind``.  Generic inputs instead
    carry their cartoon kind directly.  In particular, a generic logical cell
    does not become a real cell merely because placement could map it later.
    """
    if design.get("format") != "pijl-silicon-cell-netlist":
        raise ValueError("score input is not a pijl-silicon-cell-netlist")
    if design.get("version") != 1:
        raise ValueError("score input has an unsupported cell-netlist version")
    name = design.get("name")
    if not isinstance(name, str) or not name.strip() or name != name.strip():
        raise ValueError("score input has no valid design name")
    if _is_rv32e(name):
        raise ValueError("RV32E cannot be scored before PROCTOR SIGN-OFF: rv32e")
    cells = design.get("cells")
    if not isinstance(cells, list):
        raise ValueError("score input cells must be a list")
    real = 0
    cartoon = 0
    for cell in cells:
        if not isinstance(cell, dict):
            raise ValueError("score input contains a non-object cell")
        kind = cell.get("kind")
        if not isinstance(kind, str) or not kind:
            raise ValueError("score input contains a cell without a kind")
        if "physical" in cell:
            physical = cell["physical"]
            if not isinstance(physical, dict):
                raise ValueError(f"{cell.get('id', '<unnamed>')}: physical must be an object")
            # The explicit physical annotation is authoritative for mapped
            # exports; do not reclassify its source_generic_kind as a cartoon.
            real += 1
        elif design.get("pdk") == "generic" and _cartoon_kind(kind):
            cartoon += 1
        else:
            raise ValueError(
                f"{cell.get('id', '<unnamed>')}: cannot classify cell kind {kind!r} "
                "as a physical cell or generic cartoon part"
            )
    return name, real, cartoon


def score_file(design: str | os.PathLike[str], pdk: str, seed: int = 0) -> dict:
    """Return a canonical score for an existing, resolved cell-netlist file.

    Only identity and cell/cartoon counts are currently resolved.  No physical
    stage is run here, so every DRC/LVS/routing/runtime field stays null.
    Missing or malformed inputs and design/PDK disagreements are errors rather
    than successful all-null rows.
    """
    source = Path(design)
    if _is_rv32e(source):
        raise ValueError("RV32E cannot be scored before PROCTOR SIGN-OFF: rv32e")
    with source.open(encoding="utf-8") as stream:
        document = json.load(stream)
    if not isinstance(document, dict):
        raise ValueError("score input must be a JSON object")
    name, real, cartoon = _resolved_counts(document)
    declared_pdk = document.get("pdk")
    if declared_pdk not in {pdk, "generic"}:
        raise ValueError(
            f"design PDK {declared_pdk!r} does not match requested PDK {pdk!r}"
        )
    result = null_score(name, pdk, seed)
    result["cells"] = real
    result["cartoon_parts"] = cartoon
    return result


def load_manifest(path: str | Path = DEFAULT_MANIFEST) -> dict[str, Any]:
    """Read and minimally validate the append-only design manifest."""
    with Path(path).open(encoding="utf-8") as stream:
        manifest = json.load(stream)
    if manifest.get("format") != "pijl-silicon-design-manifest":
        raise ValueError("not a pijl-silicon design manifest")
    designs = manifest.get("designs")
    if not isinstance(designs, list) or not designs:
        raise ValueError("design manifest contains no designs")
    return manifest


def score_grid(manifest: str | Path | Mapping[str, Any] = DEFAULT_MANIFEST,
               pdks: Iterable[str] = ("gf180mcu", "sky130", "ihp-sg13g2"),
               seed: int = 0) -> dict[str, Any]:
    """Return one canonical null score for every active design and PDK.

    The RV32E benchmark is excluded until its independent proctor gate exists;
    encountering it is an error rather than an implicit skip.  Physical stages
    stay null regardless of how many designs are present in the manifest.
    """
    if isinstance(manifest, Mapping):
        data = manifest
        base = _PACKAGE / "designs"
    else:
        manifest_path = Path(manifest)
        data = load_manifest(manifest_path)
        base = manifest_path.parent
    pdk_names = tuple(pdks)
    if not pdk_names:
        raise ValueError("score grid needs at least one PDK")
    scores = []
    for entry in data["designs"]:
        if entry.get("status") != "active":
            continue
        name = str(entry["name"])
        if _is_rv32e(name):
            raise ValueError("RV32E cannot be scored before PROCTOR SIGN-OFF: rv32e")
        source = entry.get("artifacts", {}).get("generic_netlist")
        if not source or not (base / source).is_file():
            raise ValueError(f"{name}: generic netlist artifact is missing")
        for pdk in pdk_names:
            scores.append(null_score(name, pdk, seed))
    if not scores:
        raise ValueError("score grid contains no active designs")
    return {
        "format": "pijl-silicon-score-grid",
        "version": 1,
        "seed": seed,
        "scores": scores,
    }
