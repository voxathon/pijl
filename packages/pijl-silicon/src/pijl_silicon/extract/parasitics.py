"""Explicit, geometry-derived parasitic subsets for whole-layout extraction.

This module deliberately does not present conductor-only or lumped estimates as
complete Magic extraction.  Every value identifies its physical subset;
unsupported current paths and parasitic interactions remain explicit.
"""
from __future__ import annotations

from fractions import Fraction
from math import isfinite
from typing import Iterable, Mapping

from .geometry import Region, intersect, region_polygons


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
    # In the installed nominal decks, defaultoverlap/defaultsideoverlap to the
    # substrate use exactly these same area/perimeter coefficients.  This is a
    # decomposition of the existing substrate term, not another capacitance and
    # not an interlayer Magic coupling/shielding model.
    return {
        "kind": "area_perimeter_capacitance", "layer": layer,
        "area_nm2": area_nm2, "perimeter_nm": perimeter_nm,
        "area_cap_af_um2": area_coefficient,
        "perimeter_cap_af_um": perimeter_coefficient,
        "substrate_interactions": {
            "defaultoverlap": {
                "to": "substrate", "reference_net": "substrate",
                "area_nm2": area_nm2,
                "overlap_cap_af_um2": area_coefficient,
                "capacitance_farad": area_coefficient * area_um2 * 1e-18,
            },
            "defaultsideoverlap": {
                "to": "substrate", "reference_net": "substrate",
                "perimeter_nm": perimeter_nm,
                "sideoverlap_cap_af_um": perimeter_coefficient,
                "capacitance_farad": perimeter_coefficient * perimeter_um * 1e-18,
            },
        },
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



def _boundary_edges(net_regions):
    """Return merged exposed Manhattan edges for each connected net.

    Edge keys are ``(axis, fixed_coordinate, normal)`` where axis 0 denotes a
    vertical edge.  Elementary coordinate-grid edges are merged only when
    collinear and contiguous; internal edges between slabs of one net vanish.
    """
    rectangles = [(net, rect) for net, regions in net_regions
                  for region in regions for rect in region.rects]
    xs = sorted({rect[i] for _, rect in rectangles for i in (0, 2)})
    ys = sorted({rect[i] for _, rect in rectangles for i in (1, 3)})
    xi = {value: index for index, value in enumerate(xs)}
    yi = {value: index for index, value in enumerate(ys)}
    occupied = {}
    for net, (x0, y0, x1, y1) in rectangles:
        for iy in range(yi[y0], yi[y1]):
            for ix in range(xi[x0], xi[x1]):
                previous = occupied.setdefault((ix, iy), net)
                if previous != net:
                    raise ValueError("different physical nets overlap on one layer")
    intervals = {}
    for (ix, iy), net in occupied.items():
        x0, x1, y0, y1 = xs[ix], xs[ix + 1], ys[iy], ys[iy + 1]
        for dx, dy, edge in ((-1, 0, (0, x0, -1, y0, y1)),
                             (1, 0, (0, x1, 1, y0, y1)),
                             (0, -1, (1, y0, -1, x0, x1)),
                             (0, 1, (1, y1, 1, x0, x1))):
            if occupied.get((ix + dx, iy + dy)) == net:
                continue
            axis, fixed, normal, start, end = edge
            intervals.setdefault((net, axis, fixed, normal), []).append((start, end))
    result = {}
    for key, values in intervals.items():
        merged = []
        for start, end in sorted(values):
            if merged and merged[-1][1] == start:
                merged[-1] = (merged[-1][0], end)
            else:
                merged.append((start, end))
        result[key] = tuple(merged)
    return result


def _sidewall_coupling(nets, process):
    """Compute nominal Magic ``defaultsidewall`` pairs on exposed edges.

    Every routing layer with an installed coefficient and supplied physical
    geometry is handled independently.  Only same-layer, positive-gap parallel
    overlap is covered.  Ordered net pairs avoid counting the two facing edges
    twice.  This remains a pairwise subset: shielding and other-layer overlap
    are not inferred, and no coupling is folded into grounded node C.
    """
    if not process.sidewall_cap_af_um2 or not process.sidewall_offset_um:
        return []
    nets = tuple(nets)
    layers = tuple(layer for layer in sorted(process.sidewall_cap_af_um2)
                   if layer in process.sidewall_offset_um)
    edges = {}
    for layer in layers:
        for key, intervals in _boundary_edges(
                [(name, tuple(layer_regions.get(layer, ())))
                 for name, layer_regions in nets]).items():
            edges[(layer, *key)] = intervals
    records = []
    for left_index, (left_name, _left_layers) in enumerate(nets):
        for right_name, _right_layers in nets[left_index + 1:]:
            for layer in layers:
                coefficient = process.sidewall_cap_af_um2[layer]
                offset = process.sidewall_offset_um[layer]
                for (edge_layer, net, axis, fixed, normal), intervals in sorted(edges.items()):
                    if edge_layer != layer or net != left_name:
                        continue
                    for (other_layer, other, other_axis, other_fixed, other_normal), other_intervals in sorted(edges.items()):
                        if (other_layer != layer or other != right_name
                                or other_axis != axis or other_normal != -normal):
                            continue
                        gap_nm = (other_fixed - fixed) * normal
                        if gap_nm <= 0:
                            continue
                        for start, end in intervals:
                            for other_start, other_end in other_intervals:
                                overlap_nm = min(end, other_end) - max(start, other_start)
                                if overlap_nm <= 0:
                                    continue
                                denominator_exact = (Fraction(gap_nm, 1000)
                                                     + Fraction(str(offset)))
                                if denominator_exact == 0:
                                    raise ValueError(f"{process.family}: zero {layer} sidewall denominator")
                                capacitance_af = (coefficient * (overlap_nm / 1000.0)
                                                  / float(denominator_exact))
                                capacitance = capacitance_af * 1e-18
                                if not isfinite(capacitance):
                                    raise ValueError(f"{process.family}: invalid {layer} sidewall capacitance")
                                records.append({
                                    "from_net": left_name, "to_net": right_name,
                                    "layer": layer, "kind": "defaultsidewall",
                                    "overlap_nm": overlap_nm, "gap_nm": gap_nm,
                                    "sidewall_cap_af_um2": coefficient,
                                    "sidewall_offset_um": offset,
                                    "capacitance_farad": capacitance,
                                })
    return records


def _interlayer_overlap(nets, process):
    """Measure explicit projected-area ``defaultoverlap`` capacitors.

    Each record is top-to-bottom from the installed nominal deck.  Only
    positive-area overlap between different physical nets is covered.  Grounded
    capacitance, Magic's shielding/substrate redistribution, and sideoverlap
    are deliberately left untouched.
    """
    terms = getattr(process, "interlayer_overlap_attofarad", {}) or {}
    records = []
    ordered_nets = tuple(sorted(nets, key=lambda item: item[0]))
    for left_index, (left_name, left_layers) in enumerate(ordered_nets):
        for right_name, right_layers in ordered_nets[left_index + 1:]:
            for top in sorted(terms):
                for bottom, coefficient in sorted(terms[top].items()):
                    if not isfinite(coefficient) or coefficient < 0:
                        raise ValueError(f"{process.family}: invalid {top}/{bottom} overlap coefficient")
                    # Assign top/bottom without depending on net input order.
                    if top in left_layers and bottom in right_layers:
                        from_net, to_net = left_name, right_name
                        top_regions = left_layers[top]
                        bottom_regions = right_layers[bottom]
                    elif top in right_layers and bottom in left_layers:
                        from_net, to_net = right_name, left_name
                        top_regions = right_layers[top]
                        bottom_regions = left_layers[bottom]
                    else:
                        continue
                    area_nm2 = 0
                    for upper in top_regions:
                        for lower in bottom_regions:
                            # Region slabs are already disjoint; intersect
                            # polygons rather than treating Region as iterable.
                            polygons = region_polygons((upper,))
                            for overlap in intersect(polygons, region_polygons((lower,))):
                                area_nm2 += overlap.area_nm2
                    if area_nm2 <= 0:
                        continue
                    capacitance_af = coefficient * area_nm2 / 1_000_000.0
                    if not isfinite(capacitance_af):
                        raise ValueError(f"{process.family}: invalid {top}/{bottom} overlap capacitance")
                    records.append({
                        "from_net": from_net, "to_net": to_net,
                        "top_layer": top, "bottom_layer": bottom,
                        "kind": "defaultoverlap",
                        "overlap_area_nm2": area_nm2,
                        "overlap_cap_af_um2": coefficient,
                        "capacitance_farad": capacitance_af * 1e-18,
                    })
    return records

def physical_parasitics(nets: Iterable[tuple[str, Mapping[str, Iterable[Region]]]],
                        process) -> tuple[dict, dict[str, float]]:
    """Build an explicit partial report from connectivity-owned layer regions.

    The initial increment measures every supported layer's grounded area/perim
    capacitance and rectangular Metal1 lumped resistance.  Explicit deck
    projected-area coupling is pairwise and separate from grounded totals.
    Other resistance, wells, shielding and sideoverlap remain absent, not zero.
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
    overlap_records = _interlayer_overlap(nets, process)
    sidewall_records = _sidewall_coupling(nets, process)
    coupling_records = sidewall_records + overlap_records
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
            "overlap_capacitance": "grounded substrate defaultoverlap only",
            "sideoverlap_capacitance": "grounded substrate defaultsideoverlap only",
            "interlayer_overlap_capacitance": sorted(
                f"{top}/{bottom}" for top, bottoms in
                (getattr(process, "interlayer_overlap_attofarad", {}) or {}).items()
                for bottom in bottoms) or False,
            "interlayer_sideoverlap_capacitance": False,
            "sidewall_coupling": False,
            "metal1_sidewall_coupling": any(
                item["layer"] == "m1" for item in sidewall_records),
            "sidewall_coupling_layers": sorted({item["layer"] for item in sidewall_records}),
            "sidewall_shielding": False,
            "distributed_network": False,
        },
        "coupling_capacitances": coupling_records,
        "interlayer_overlap_capacitances": overlap_records,
        "resistance_components": resistor_entries,
        "unmodeled_resistance_regions": unmodeled_resistance,
        "magic_agreement": None,
        "source": process.source,
        "note": ("Connected non-channel conductor grounded C and rectangular Metal1 "
                 "lumped-R "
                 "geometry subsets only. Nonrectangular/other-layer R and wells "
                 "remain absent; grounded area/perimeter interactions "
                 "sideoverlap and shielding are not modeled; explicit projected-area "
                 "interlayer overlap records are reported separately; same-layer sidewall pairs "
                 "on supplied routing geometry are reported separately without "
                 "a shielding model. Lumped R "
                 "is not Magic node R or a distributed network; Magic agreement "
                 "has not been established."),
    }
    return report, capacitances


def metal1_parasitics(nets: Iterable[tuple[str, Iterable[Region]]],
                      process) -> tuple[dict, dict[str, float]]:
    """Compatibility wrapper retaining the original Metal1-only public helper."""
    return physical_parasitics(((name, {"m1": regions}) for name, regions in nets), process)
