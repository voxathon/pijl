"""Explicit, geometry-derived parasitic subsets for whole-layout extraction.

This module deliberately does not present a substrate-only Metal1 model as a
complete Magic extraction.  Each emitted value identifies the physical subset
it covers; unsupported resistance, other-layer and coupling terms stay absent.
"""
from __future__ import annotations

from math import isfinite
from typing import Iterable

from .geometry import Region


def metal1_capacitance(regions: Iterable[Region], process) -> dict:
    """Return the nominal Magic default area/perimeter capacitance of Metal1.

    ``regions`` must be the actual connected Metal1 regions of one physical
    net.  Overlapping shapes must already have been unioned so shared internal
    edges are not counted as perimeter.  The result is in SI units and keeps
    the integer geometry measurements visible for independent checking.
    """
    regions = tuple(regions)
    area_nm2 = sum(region.area_nm2 for region in regions)
    perimeter_nm = sum(region.perimeter_nm for region in regions)
    area_um2 = area_nm2 / 1_000_000.0
    perimeter_um = perimeter_nm / 1000.0
    area_coefficient = process.area_cap_af_um2.get("m1")
    perimeter_coefficient = process.perimeter_cap_af_um.get("m1")
    if area_coefficient is None or perimeter_coefficient is None:
        raise ValueError(f"{process.family}: no nominal Metal1 capacitance model")
    capacitance_af = (area_coefficient * area_um2
                      + perimeter_coefficient * perimeter_um)
    capacitance_farad = capacitance_af * 1e-18
    if not isfinite(capacitance_farad) or capacitance_farad < 0:
        raise ValueError(f"{process.family}: invalid Metal1 capacitance")
    return {
        "kind": "metal1_area_perimeter",
        "area_nm2": area_nm2,
        "perimeter_nm": perimeter_nm,
        "area_cap_af_um2": area_coefficient,
        "perimeter_cap_af_um": perimeter_coefficient,
        "capacitance_farad": capacitance_farad,
    }


def metal1_parasitics(nets: Iterable[tuple[str, Iterable[Region]]],
                      process) -> tuple[dict, dict[str, float]]:
    """Build a partial whole-layout report and per-net lumped capacitances.

    Only Metal1 area/perimeter capacitance is implemented here.  A zero value
    on a net without Metal1 is the exact value of this modeled subset, not a
    claim that the complete physical net has no capacitance.
    """
    entries = []
    capacitances = {}
    for name, regions in nets:
        component = metal1_capacitance(regions, process)
        capacitance = component["capacitance_farad"]
        capacitances[name] = capacitance
        entries.append({"net": name, "resistance_ohm": None,
                        "capacitance_farad": capacitance,
                        "components": [component]})
    report = {
        "status": "partial",
        "model": "nominal_magic_metal1_area_perimeter",
        "nets": entries,
        "coverage": {
            "metal1_area_capacitance": True,
            "metal1_perimeter_capacitance": True,
            "resistance": False,
            "other_conductor_capacitance": False,
            "overlap_capacitance": False,
            "sidewall_coupling": False,
        },
        "magic_agreement": None,
        "source": process.source,
        "note": ("Partial Metal1 substrate capacitance only. Resistance, poly, "
                 "diffusion/well, overlap and coupling parasitics are not modeled; "
                 "these values are not full-cell Magic-equivalent parasitics."),
    }
    return report, capacitances
