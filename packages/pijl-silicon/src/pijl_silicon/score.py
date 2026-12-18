"""Canonical score documents and deterministic design-by-PDK grids.

Unknown results remain null.  A grid is execution evidence, not a leaderboard
entry: callers decide separately whether a completed run may be committed.
"""

from __future__ import annotations

import json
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
    the gated design look like an attempted benchmark row.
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
