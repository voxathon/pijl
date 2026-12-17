"""Explicit, geometry-derived parasitic subsets for whole-layout extraction.

This module deliberately does not present conductor-only or lumped estimates as
complete Magic extraction.  Every value identifies its physical subset;
unsupported current paths and parasitic interactions remain explicit.
"""
from __future__ import annotations

from math import isfinite
from typing import Iterable, Mapping

from .geometry import Region


def conductor_capacitance(regions: Iterable[Region], process, layer: str = "m1") -> dict:
    """Return nominal Magic area/perimeter capacitance for one conductor.

    ``regions`` are actual connected regions of one physical net.  Overlapping
    shapes must already be unioned so shared internal edges are not perimeter.
    Integer geometry measurements remain visible for independent checking.
    """
    regions = tuple(regions)
    area_nm2 = sum(region.area_nm2 for region in regions)
    perimeter_nm = sum(region.perimeter_nm for region in regions)
    area_um2 = area_nm2 / 1_000_000.0
    perimeter_um = perimeter_nm / 1000.0
    area_coefficient = process.area_cap_af_um2.get(layer)
    perimeter_coefficient = process.perimeter_cap_af_um.get(layer)
    if area_coefficient is None or perimeter_coefficient is None:
        raise ValueError(f"{process.family}: no nominal {layer} capacitance model")
    capacitance_af = (area_coefficient * area_um2
                      + perimeter_coefficient * perimeter_um)
    capacitance_farad = capacitance_af * 1e-18
    if not isfinite(capacitance_farad) or capacitance_farad < 0:
        raise ValueError(f"{process.family}: invalid {layer} capacitance")
    return {
        "kind": "area_perimeter_capacitance", "layer": layer,
        "area_nm2": area_nm2, "perimeter_nm": perimeter_nm,
        "area_cap_af_um2": area_coefficient,
        "perimeter_cap_af_um": perimeter_coefficient,
        "capacitance_farad": capacitance_farad,
    }


def metal1_capacitance(regions: Iterable[Region], process) -> dict:
    """Backward-compatible name for the Metal1 grounded-capacitance subset."""
    result = conductor_capacitance(regions, process, "m1")
    result["kind"] = "metal1_area_perimeter"
    return result


def rectangular_lumped_resistance(regions: Iterable[Region], process,
                                  layer: str = "m1") -> tuple[dict, tuple[dict, ...]]:
    """Measure independent rectangular conductors using deck sheet resistance.

    This is a lumped *geometry metric*, not Magic's coarse node R and not a
    distributed RC network.  A nonrectangular region has no unique two-terminal
    current path and is returned as an explicit unmodeled item, never as zero.
    """
    sheet = process.sheet_resistance_ohm.get(layer)
    if sheet is None:
        raise ValueError(f"{process.family}: no nominal {layer} sheet resistance")
    measured = []
    unmodeled = []
    total = 0.0
    for region in regions:
        x0, y0, x1, y1 = region.bbox
        if not region.rectangular:
            unmodeled.append({"layer": layer, "bbox_nm": list(region.bbox),
                              "reason": "nonrectangular_current_path"})
            continue
        # Use the longer dimension as the deterministic reference-current
        # direction.  This convention is reported and is not fitted to Magic.
        dx_nm, dy_nm = x1 - x0, y1 - y0
        length_nm, width_nm = max(dx_nm, dy_nm), min(dx_nm, dy_nm)
        if length_nm <= 0 or width_nm <= 0:
            unmodeled.append({"layer": layer, "bbox_nm": list(region.bbox),
                              "reason": "degenerate_current_path"})
            continue
        squares = length_nm / width_nm
        resistance = sheet * squares
        if not isfinite(resistance) or resistance < 0:
            raise ValueError(f"{process.family}: invalid {layer} resistance")
        total += resistance
        measured.append({"bbox_nm": list(region.bbox), "squares": squares,
                         "resistance_ohm": resistance})
    component = {
        "kind": "rectangular_lumped_resistance", "layer": layer,
        "sheet_resistance_ohm_per_square": sheet,
        "reference_current_direction": "longer_rectangle_axis",
        "regions": measured,
        "resistance_ohm": total if measured and not unmodeled else None,
    }
    return component, tuple(unmodeled)


def physical_parasitics(nets: Iterable[tuple[str, Mapping[str, Iterable[Region]]]],
                        process) -> tuple[dict, dict[str, float]]:
    """Build an explicit partial report from connectivity-owned layer regions.

    The initial increment measures every supported layer's grounded area/perim
    capacitance and rectangular Metal1 lumped resistance.  Other resistance,
    wells, overlap, sideoverlap and coupling remain absent, not zero.
    """
    nets = tuple(nets)
    entries = []
    capacitances = {}
    unmodeled_resistance = []
    for name, layer_regions in nets:
        components = []
        capacitance = 0.0
        for layer in sorted(layer_regions):
            regions = tuple(layer_regions[layer])
            if layer not in process.area_cap_af_um2 or layer not in process.perimeter_cap_af_um:
                continue
            component = conductor_capacitance(regions, process, layer)
            components.append(component)
            capacitance += component["capacitance_farad"]
            if layer == "m1" and layer in process.sheet_resistance_ohm:
                resistance, missing = rectangular_lumped_resistance(regions, process, layer)
                components.append(resistance)
                unmodeled_resistance.extend(dict(item, net=name) for item in missing)
        capacitances[name] = capacitance
        entries.append({"net": name, "resistance_ohm": None,
                        "capacitance_farad": capacitance,
                        "components": components})
    resistor_entries = []
    for name, layer_regions in nets:
        if "m1" not in layer_regions or "m1" not in process.sheet_resistance_ohm:
            continue
        regions = tuple(layer_regions["m1"])
        component, missing = rectangular_lumped_resistance(regions, process, "m1")
        resistor_entries.append({"net": name, **component})
    report = {
        "status": "partial",
        "model": "nominal_magic_connected_conductor_subsets",
        "nets": entries,
        "coverage": {
            "connected_conductor_area_capacitance": True,
            "connected_conductor_perimeter_capacitance": True,
            "metal1_rectangular_lumped_resistance": True,
            "resistance": False,
            "well_capacitance": False,
            "overlap_capacitance": False,
            "sideoverlap_capacitance": False,
            "sidewall_coupling": False,
            "distributed_network": False,
        },
        "resistance_components": resistor_entries,
        "unmodeled_resistance_regions": unmodeled_resistance,
        "magic_agreement": None,
        "source": process.source,
        "note": ("Connected-conductor grounded C and rectangular Metal1 lumped-R "
                 "geometry subsets only. Nonrectangular/other-layer R, wells, "
                 "overlap, sideoverlap and coupling are not modeled. Lumped R "
                 "is not Magic node R or a distributed network; Magic agreement "
                 "has not been established."),
    }
    return report, capacitances


def metal1_parasitics(nets: Iterable[tuple[str, Iterable[Region]]],
                      process) -> tuple[dict, dict[str, float]]:
    """Compatibility wrapper retaining the original Metal1-only public helper."""
    return physical_parasitics(((name, {"m1": regions}) for name, regions in nets), process)
