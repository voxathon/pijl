"""Physical routed-wire RC extraction and the STA distributed-Elmore envelope.

The routed GDS does not carry net text.  Consequently this module requires the
router's exact net/terminal object *and* verifies every top-level wire rectangle
against that GDS.  A geometry-only guess is never treated as connectivity.
"""
from __future__ import annotations

from fractions import Fraction
from math import isfinite
import json
from pathlib import Path

from ..io.gds import GDSLibrary, convert_to_dbu, flatten_gds, read
from .process import Process, process as process_model


class RcExtractionError(ValueError):
    """Unsupported geometry or inconsistent routed source artifacts."""


def _number(value: float) -> float:
    result = float(value)
    if not result == result or result in (float("inf"), float("-inf")):
        raise RcExtractionError("non-finite parasitic")
    return result


def extract_routed_rc(result, source, pdk, top: str | None = None) -> dict:
    """Extract real routing-sheet/capacitance models from a routed GDS.

    Supported coverage is deliberately narrow: pinned PDK nets consisting of
    Manhattan metal segments on one routing layer, with exactly two
    router terminals and no vias.  Each segment becomes one resistor.  Half of
    its area/fringe capacitance is assigned to each incident node.  The result
    is a connected rooted RC tree, not a lumped or zero-valued placeholder.
    """
    family = pdk if isinstance(pdk, str) else pdk.name
    try:
        process = process_model(family)
    except (KeyError, NotImplementedError) as exc:
        raise RcExtractionError(f"{family}: routed-wire RC not implemented") from exc
    pdk_object = pdk
    if getattr(result, "pdk", None) != family:
        raise RcExtractionError("router/PDK mismatch")
    if not getattr(result, "nets", None):
        raise RcExtractionError("no routed nets")
    unit = int(result.document.units_per_micron)
    if unit <= 0:
        raise RcExtractionError("invalid DEF distance units")
    library = read(source) if not isinstance(source, GDSLibrary) else source
    top_name = top or result.document.design
    layout = convert_to_dbu(flatten_gds(library, top_name, include_text=False), Fraction(1000))
    from ..route.gds import net_gds_boxes
    # Route owns the sole centreline/via-to-polygon conversion.  Keep each
    # rectangle's logical-net attribution and the producer's exact GDS units.
    _user_unit, gds_db_unit = library.units
    nm_per_gds = Fraction(str(gds_db_unit)) * 1_000_000_000
    def nm(value):
        scaled = Fraction(value) * nm_per_gds
        if scaled.denominator != 1:
            raise RcExtractionError("GDS geometry is not on the nanometre grid")
        return int(scaled)
    canonical = {}
    ownership = {}
    for net_name, identity, box in net_gds_boxes(result, pdk_object):
        item = (identity, box)
        previous = ownership.get(item)
        if previous is not None and previous != net_name:
            raise RcExtractionError("identical routed rectangle has ambiguous net ownership")
        ownership[item] = net_name
        canonical.setdefault(net_name, []).append((identity, box))
    aliases = {"metal1": "m1", "metal2": "m2", "metal3": "m3", "metal4": "m4", "metal5": "m5",
               "met1": "m1", "met2": "m2", "met3": "m3", "met4": "m4", "met5": "m5", "li1": "li1"}
    if hasattr(pdk_object, "gds_layers"):
        identities = {row.name.lower(): row.key for row in pdk_object.gds_layers()}
    else:
        from ..pdk.layers import gds_layers
        identities = {row.name.lower(): row.key for row in gds_layers(family)}
    top_shapes = {}
    for shape in layout.shapes:
        if shape.kind == "boundary" and shape.path == (layout.top,):
            key = (shape.layer, shape.datatype)
            if key not in set(identities.values()):
                raise RcExtractionError(f"unattributed top-level GDS layer {key}")
            values = shape.points.tolist()
            if len(values) != 5 or values[0] != values[-1]:
                raise RcExtractionError("top-level route geometry is not a closed rectangle")
            xs, ys = [p[0] for p in values[:-1]], [p[1] for p in values[:-1]]
            if len(set(xs)) != 2 or len(set(ys)) != 2:
                raise RcExtractionError("top-level route geometry is not an axis-aligned rectangle")
            if any(tuple(point) not in {(min(xs), min(ys)), (min(xs), max(ys)),
                                 (max(xs), min(ys)), (max(xs), max(ys))}
                   for point in values[:-1]):
                raise RcExtractionError("top-level route geometry is not an axis-aligned rectangle")
            box = (min(xs), min(ys), max(xs), max(ys))
            top_shapes.setdefault(key, []).append(box)

    records = []
    # The writer emits one shared top-level geometry namespace.  Compare the
    # complete global multiset, not one net against every rectangle on its
    # layer (which falsely rejects independent same-layer nets).
    expected_by_identity = {}
    for routed in result.nets:
        if len(routed.connections) != 2:
            raise RcExtractionError(f"net {routed.name}: only two-terminal RC trees are supported")
        if routed.vias:
            raise RcExtractionError(f"net {routed.name}: via RC is not implemented")
        points = list(routed.points)
        if len(points) < 2:
            raise RcExtractionError(f"net {routed.name}: no routed wire geometry")
        if len({point.layer for point in points}) != 1:
            raise RcExtractionError(f"net {routed.name}: layer changes require via RC")
        layer = result.layers[points[0].layer]
        key_name = aliases.get(layer.name.lower())
        if key_name not in identities:
            raise RcExtractionError(f"no exact GDS identity for {layer.name}")
        boxes = canonical.get(routed.name, [])
        expected = []
        segments = []
        via_geometry = {}
        if routed.vias:
            from ..route import _via_models
            via_geometry = _via_models(pdk_object, result.layers)
        # Consume every rectangle exactly once. Segment boxes are matched by
        # centreline/order; remaining boxes are via cuts or via landing metal.
        unused = list(boxes)
        via_at = {}
        for via in routed.vias:
            matches = [model for (lo, hi), model in via_geometry.items()
                       if model.name == via.name and model.cut == via.cut]
            if len(matches) != 1:
                raise RcExtractionError(f"net {routed.name}: unknown via master {via.name}")
            model = matches[0]
            cuts = 0
            for layer_name, rect in model.rectangles:
                def_to_nm = 1_000_000.0 / unit
                if abs(def_to_nm - int(def_to_nm)) > 1e-9:
                    raise RcExtractionError("via geometry is not on nanometre grid")
                factor = int(def_to_nm)
                # Coordinates come from LEF microns, unlike centreline DEF DBU.
                target = tuple(nm(round((coord * 1e6 + (via.x if i % 2 == 0 else via.y)) * factor))
                               for i, coord in enumerate(rect))
                key_name = layer_name.lower() if layer_name.lower() in identities else layer_name
                if key_name not in identities:
                    if layer_name == via.cut:
                        found = [i for i, (_, b) in enumerate(unused) if b == target]
                        if len(found) != 1:
                            raise RcExtractionError(f"net {routed.name}: via cut identity mismatch")
                        expected.append(target); unused.pop(found[0]); cuts += 1
                        continue
                    raise RcExtractionError(f"net {routed.name}: no GDS mapping for via layer {layer_name}")
                identity = identities[key_name]
                found = [i for i, (ident, b) in enumerate(unused) if ident == identity and b == target]
                if len(found) != 1:
                    raise RcExtractionError(f"net {routed.name}: via landing identity mismatch")
                expected.append(target); unused.pop(found[0])
            if not cuts:
                raise RcExtractionError(f"net {routed.name}: via has no cuts")
            contact = process.via_aliases.get(via.cut)
            resistance = None if process.via_contact_resistance_mohm is None else process.via_contact_resistance_mohm.get(contact)
            if resistance is None:
                raise RcExtractionError(f"net {routed.name}: no via resistance model for {via.cut}")
            via_at[(via.x, via.y)] = (resistance / 1000.0) / cuts
        for a, b, (identity, box_gds) in zip(points, points[1:], boxes):
            if a.layer != b.layer:
                continue
            if (identity, box_gds) not in unused:
                raise RcExtractionError(f"net {routed.name}: segment rectangle missing or reused")
            unused.remove((identity, box_gds))
            box_nm = tuple(nm(value) for value in box_gds)
            expected.append(box_nm)
            length_nm = (box_nm[2] - box_nm[0] if a.y == b.y
                         else box_nm[3] - box_nm[1])
            width_nm = (box_nm[3] - box_nm[1] if a.y == b.y
                        else box_nm[2] - box_nm[0])
            length_um = length_nm / 1000.0
            width_um = width_nm / 1000.0
            if key_name not in process.sheet_resistance_ohm or key_name not in process.area_cap_af_um2 or key_name not in process.perimeter_cap_af_um:
                raise RcExtractionError(f"no real PDK parasitic model for {layer.name}")
            sheet = process.sheet_resistance_ohm[key_name]
            area_cap = process.area_cap_af_um2[key_name]
            fringe_cap = process.perimeter_cap_af_um[key_name]
            resistance = sheet * length_um / width_um
            capacitance = (area_cap * length_um * width_um + fringe_cap * (2.0 * length_um + width_um)) * 1e-18
            segments.append((a, b, resistance, capacitance))
        if unused:
            raise RcExtractionError(f"net {routed.name}: canonical rectangles are not attributed to segments/vias")
        for identity_key, box_gds in boxes:
            expected_by_identity.setdefault(identity_key, []).append(tuple(nm(value) for value in box_gds))

        ids = [f"{routed.name}:p{index}" for index in range(len(points))]
        node_caps = [0.0] * len(points)
        edges = []
        for index, (a, b, resistance, capacitance) in enumerate(segments):
            node_caps[index] += capacitance / 2.0
            node_caps[index + 1] += capacitance / 2.0
            edges.append({"from": ids[index], "to": ids[index + 1],
                          "resistance_ohm": _number(resistance), "kind": "wire"})
            via_r = via_at.get((a.x, a.y))
            if via_r is not None:
                edges.append({"from": ids[index], "to": ids[index + 1],
                              "resistance_ohm": _number(via_r), "kind": "via"})
        nodes = [{"id": node, "capacitance_farad": _number(cap)}
                 for node, cap in zip(ids, node_caps)]
        terminals = {f"{instance}/{pin}": node for (instance, pin), node in
                     zip(routed.connections, (ids[0], ids[-1]))}
        records.append({"name": routed.name, "root": ids[0], "nodes": nodes,
                        "edges": edges, "terminals": terminals})
    for identity in sorted(set(top_shapes) | set(expected_by_identity)):
        if sorted(expected_by_identity.get(identity, [])) != sorted(top_shapes.get(identity, [])):
            raise RcExtractionError("routed GDS rectangles do not match RouteResult")

    return {"format": "pijl-silicon-extracted-rc", "version": 1,
            "model": "distributed_elmore", "status": "complete",
            "coverage": {"pdk": family, "vias": any(n.vias for n in result.nets),
                         "coupling_capacitance": False,
                         "geometry": "GDS-verified two-terminal Manhattan routing"},
            "nets": records}


def routed_rc_json(result, source, pdk, top: str | None = None) -> str:
    return json.dumps(extract_routed_rc(result, source, pdk, top), indent=2,
                      sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"


def extract_routed_rc_file(result, source, pdk, output, top: str | None = None) -> dict:
    data = extract_routed_rc(result, source, pdk, top)
    Path(output).write_text(json.dumps(data, indent=2, sort_keys=True,
                                      ensure_ascii=False, allow_nan=False) + "\n",
                            encoding="utf-8", newline="\n")
    return data


__all__ = ["RcExtractionError", "extract_routed_rc", "routed_rc_json",
           "extract_routed_rc_file"]
