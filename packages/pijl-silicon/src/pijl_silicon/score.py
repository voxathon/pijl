"""Canonical score document; unknown results remain null."""

from pathlib import Path


def null_score(design: str | Path, pdk: str, seed: int = 0) -> dict:
    """Return the complete stage-0 score schema without inventing results."""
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
