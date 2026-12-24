"""Physical routed-wire RC extraction and the STA distributed-Elmore envelope.

The routed GDS does not carry net text.  Consequently this module requires the
router's exact net/terminal object *and* verifies every top-level wire rectangle
against that GDS.  A geometry-only guess is never treated as connectivity.
"""
from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
from math import atan, isfinite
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


@lru_cache(maxsize=8)
def _installed_macros(cell_lef_path: str) -> dict[str, object]:
    """Cache immutable installed cell macros across nets in one extraction.

    Routed extraction reconstructs terminal access for every net.  Reparsing a
    full standard-cell LEF for each net is quadratic in net count and dominated
    the physical-v2 sky130 probe even after GDS units were reused.
    """
    from ..io import lef
    return {macro.name: macro for macro in lef.read(cell_lef_path).macros}


def _physical_vertices(points):
    """Stable physical vertices for a route's possibly backtracking traversal."""
    vertices = []
    for point in points:
        if point not in vertices:
            vertices.append(point)
    return vertices


def _terminal_indices(result, routed, pdk) -> tuple[int, ...]:
    """Match terminals to the exact access vertices used by the router.

    Component access points come from the router's exact source-backed access
    candidates and top-level points from DEF PINS.  In particular sky130's
    composite met1 supply access can replace its abstract track/centre points
    with a non-centre LI/MCON/path/text witness.  A two-terminal synthetic
    RouteResult without any pin geometry retains the historical endpoint
    convention; anything richer must provide physical terminal geometry
    instead of guessing by order.
    """
    from ..route import Point, _top_pin_geometry
    from ..route.geometry import (macro_geometry, pin_access,
                                  source_access_geometry)

    document = result.document
    layers = result.layers
    unit = int(document.units_per_micron)
    component_pins = {}
    if any(instance != "PIN" for instance, _pin in routed.connections):
        try:
            macros = _installed_macros(str(pdk.cell_lef_path))
            geometry = macro_geometry(document, macros,
                                      {layer.name: layer.index for layer in layers})
            component_pins = geometry.pins
            source_witnesses = source_access_geometry(pdk, document, macros, layers)
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise RcExtractionError(
                f"net {routed.name}: cannot reconstruct placed terminal geometry: {exc}") from exc

    available = {}
    for connection in routed.connections:
        instance, pin = connection
        if instance == "PIN":
            matches = [item for item in document.pins if item.name == pin]
            if len(matches) != 1:
                available[connection] = []
                continue
            try:
                point, _rect = _top_pin_geometry(matches[0], layers, unit)
            except (AttributeError, TypeError, ValueError) as exc:
                raise RcExtractionError(
                    f"net {routed.name}: invalid DEF pin {pin}: {exc}") from exc
            available[connection] = (point,)
        else:
            rects = component_pins.get(connection, ())
            try:
                candidates = [access.point for access in
                              pin_access(rects, layers, unit, Point)]
                # Consume exactly the same replacement as route._route_once.
                # Keep the source LEF box and every non-witness layer; never
                # infer a witness from a routed point or reconstruct its box.
                layer_names = {index: layers[index].name
                               for index, _box in rects}
                witnesses = {layer: (point, box)
                             for (instance, pin, layer), (point, box)
                             in source_witnesses.items()
                             if (instance, pin) == connection}
                if witnesses:
                    corrected = [Point(layer_index, *point)
                                 for layer_index, layer_name in layer_names.items()
                                 for name, (point, box) in witnesses.items()
                                 if name == layer_name]
                    other = [point for point in candidates
                             if layers[point.layer].name not in witnesses]
                    candidates = sorted(other + corrected)
                available[connection] = tuple(candidates)
            except (IndexError, TypeError, ValueError) as exc:
                raise RcExtractionError(
                    f"net {routed.name}: invalid LEF pin {instance}/{pin}: {exc}") from exc

    # The small fixed-via unit fixture deliberately has no placed components
    # or PINS.  It can still prove the series RC arithmetic, but a third terminal
    # removes the information needed for this unambiguous fallback.
    if len(routed.connections) == 2 and not any(available.values()):
        return (0, len(_physical_vertices(routed.points)) - 1)

    # Terminal identity is a physical vertex, not its occurrence number in an
    # Euler traversal.  A branch endpoint can be revisited while the route
    # backtracks to another terminal.  The graph below checks that all
    # terminals are actually connected to the source vertex.
    vertices = _physical_vertices(routed.points)
    indices = []
    used = set()
    for connection in routed.connections:
        candidates = tuple(index for index, point in enumerate(vertices)
                           if point in available[connection])
        if len(candidates) != 1:
            raise RcExtractionError(
                f"net {routed.name}: terminal {connection[0]}/{connection[1]} has "
                f"{len(candidates)} routed access vertices (expected exactly one)")
        if candidates[0] in used:
            raise RcExtractionError(
                f"net {routed.name}: multiple terminals share one routed access vertex")
        used.add(candidates[0])
        indices.append(candidates[0])
    if indices[0] != 0:
        raise RcExtractionError(
            f"net {routed.name}: source terminal is not the routed path root")
    return tuple(indices)


def sidewall_coupling(left: tuple[int, int, int, int],
                      right: tuple[int, int, int, int],
                      capacitance_af_um2: float | None,
                      offset_um: float | None) -> float | None:
    """Return one Magic ``defaultsidewall`` coupling in aF.

    Only a positive parallel edge overlap contributes.  Separation is the
    exact gap between rectangles, not centre-to-centre pitch.  The PDK rule is
    C0 * overlap_um / (gap_um + offset_um).  A missing rule means unsupported
    coupling and returns ``None`` rather than silently inventing a constant.
    """
    if capacitance_af_um2 is None or offset_um is None:
        return None
    lx1, ly1, lx2, ly2 = left
    rx1, ry1, rx2, ry2 = right
    horizontal_overlap = min(lx2, rx2) - max(lx1, rx1)
    vertical_overlap = min(ly2, ry2) - max(ly1, ry1)
    candidates = []
    if horizontal_overlap > 0:
        gap = max(ly1, ry1) - min(ly2, ry2)
        if gap >= 0:
            candidates.append((horizontal_overlap, gap))
    if vertical_overlap > 0:
        gap = max(lx1, rx1) - min(lx2, rx2)
        if gap >= 0:
            candidates.append((vertical_overlap, gap))
    if len(candidates) != 1:
        return None
    overlap_nm, gap_nm = candidates[0]
    # IHP M1..M3 have negative installed offsets.  Magic preserves the signed
    # quotient when gap + offset is negative; rejecting that finite result
    # would discard real deck behavior.  Only the exact singularity is
    # unsupported.  Decimal-rational arithmetic avoids treating 0.057 - 0.057
    # as a nonzero binary-float residue.
    exact_denominator = Fraction(gap_nm, 1000) + Fraction(str(offset_um))
    if exact_denominator == 0:
        raise RcExtractionError("zero sidewall separation denominator")
    denominator = gap_nm / 1000.0 + offset_um
    return capacitance_af_um2 * (overlap_nm / 1000.0) / denominator


def sidewall_ground_shielding(rectangles, perimeter_cap_af_um):
    """Return Magic ``extRemoveSubcap`` reductions per routed segment.

    Each facing edge is independently visited by Magic.  Its clipped search
    area ends at the nearest same-plane neighbor, so ``dnear`` is the positive
    edge separation.  With Magic's ``exts_overlapMult=0.02`` and 1000 internal
    units/um, the blocked substrate-fringe fraction is
    ``1 - 0.6366*atan(0.02*d)``.  The reduction changes grounded C only; the
    pairwise sidewall capacitor is calculated separately below.
    """
    records = sorted(rectangles, key=lambda item: (item[0], item[1], item[2], item[3]))
    candidates = []
    for net, index, layer, box in records:
        if layer not in perimeter_cap_af_um:
            raise ValueError(f"missing sidewall shielding perimeter model for {layer}")
        x0, y0, x1, y1 = box
        for axis, normal, lo, hi, outward in (
                (0, x0, y0, y1, -1), (0, x1, y0, y1, 1),
                (1, y0, x0, x1, -1), (1, y1, x0, x1, 1)):
            nearest = None
            overlaps = []
            for other_net, other_index, other_layer, other in records:
                if other_layer != layer or (other_net == net and other_index == index):
                    continue
                ox0, oy0, ox1, oy1 = other
                if axis == 0:
                    start, end = max(lo, oy0), min(hi, oy1)
                    separation = (ox0 - normal) if outward > 0 else (normal - ox1)
                else:
                    start, end = max(lo, ox0), min(hi, ox1)
                    separation = (oy0 - normal) if outward > 0 else (normal - oy1)
                if end <= start or separation <= 0:
                    continue
                if nearest is None or separation < nearest:
                    nearest, overlaps = separation, []
                if separation == nearest:
                    overlaps.append((start, end))
            if nearest is None:
                continue
            # Disjoint intervals make multiple adjacent tiles additive without
            # counting their overlapping projections twice.
            intervals = sorted(overlaps)
            merged = []
            for start, end in intervals:
                if merged and start <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
                else:
                    merged.append((start, end))
            length_nm = sum(end - start for start, end in merged)
            separation_um = nearest / 1000.0
            blocked = 1.0 - 0.6366 * atan(0.02 * separation_um)
            capacitance = (perimeter_cap_af_um[layer] * length_nm / 1000.0
                           * blocked * 1e-18)
            candidates.append((net, index, capacitance))
    totals = {}
    for net, index, capacitance in candidates:
        totals[(net, index)] = totals.get((net, index), 0.0) + capacitance
    return [(net, index, totals[(net, index)]) for net, index in sorted(totals)]


def extract_routed_rc(result, source, pdk, top: str | None = None) -> dict:
    """Extract real routing-sheet/capacitance models from a routed GDS.

    Coverage is limited to connected Manhattan physical trees and explicit
    fixed vias.  Every wire, landing and cut rectangle must exist in the actual GDS.
    Wire segments and via cuts are series elements on the source path; no
    connectivity is inferred from touching metal.  Half of each segment's
    area/fringe capacitance is assigned to its incident physical nodes.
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
    # Supply PIN text is a source-plane witness for sky130's LEF met1 access
    # abstractions.  It never creates connectivity: the RouteResult physical
    # pin remains authoritative and the LI/MCON drawing planes must also match.
    layout = convert_to_dbu(flatten_gds(library, top_name, include_text=True), Fraction(1000))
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
    for net_name, identity, box in net_gds_boxes(result, pdk_object, gds_db_unit=gds_db_unit):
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
    source_shapes = {}
    for shape in layout.shapes:
        if shape.kind == "boundary":
            source_shapes.setdefault((shape.layer, shape.datatype), []).append(shape.points)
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

    # Pairwise same-layer coupling uses the installed Magic sidewall rule.
    # Rectangles are attributed to exactly one logical net by the route/GDS
    # checks below; no touching geometry is used to infer connectivity.
    wire_rectangles = []

    records = []
    # The writer emits one shared top-level geometry namespace.  Compare the
    # complete global multiset, not one net against every rectangle on its
    # layer (which falsely rejects independent same-layer nets).
    expected_by_identity = {}
    for routed in result.nets:
        if len(routed.connections) < 2:
            raise RcExtractionError(f"net {routed.name}: fewer than two terminals")
        points = list(routed.points)
        if len(points) < 2:
            raise RcExtractionError(f"net {routed.name}: no routed wire geometry")
        vertices = _physical_vertices(points)
        vertex_ids = {point: index for index, point in enumerate(vertices)}
        terminal_indices = _terminal_indices(result, routed, pdk_object)
        point_keys = [aliases.get(result.layers[p.layer].name.lower()) for p in points]
        if any(k not in identities for k in point_keys):
            raise RcExtractionError(f"net {routed.name}: no exact GDS identity for a routing layer")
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
            masters = getattr(via_geometry, "by_name", None) or {
                model.name: model for model in via_geometry.values()}
            matches = [model for model in masters.values()
                       if model.name == via.name and model.cut == via.cut]
            if len(matches) != 1:
                raise RcExtractionError(f"net {routed.name}: unknown via master {via.name}")
            model = matches[0]
            layer_ids = {name.lower(): index for index, name in enumerate(routed.layers)} if hasattr(routed, "layers") else None
            lower_index = next(i for i, x in enumerate(result.layers) if x.name == model.lower)
            upper_index = next(i for i, x in enumerate(result.layers) if x.name == model.upper)
            if upper_index != lower_index + 1:
                raise RcExtractionError(f"net {routed.name}: via is not between adjacent routing layers")
            transitions = [(i, a, b) for i, (a, b) in enumerate(zip(points, points[1:]))
                           if a.layer != b.layer and a.x == via.x and a.y == via.y
                           and {a.layer, b.layer} == {lower_index, upper_index}]
            if not transitions:
                raise RcExtractionError(f"net {routed.name}: via has no path transition")
            physical_transitions = {frozenset((vertex_ids[a], vertex_ids[b]))
                                    for _i, a, b in transitions}
            if len(physical_transitions) != 1:
                raise RcExtractionError(f"net {routed.name}: via has ambiguous path transitions")
            transition, a, b = transitions[0]
            via_key = next(iter(physical_transitions))
            if via_key in via_at:
                raise RcExtractionError(f"net {routed.name}: duplicate via declarations")
            cuts = 0
            cut_boxes = []
            landing_boxes = {}
            for layer_name, rect in model.rectangles:
                def_to_nm = Fraction(1_000, unit)
                if layer_name != via.cut:
                    identity = identities.get(aliases.get(layer_name.lower(), layer_name.lower()))
                    if identity is None:
                        raise RcExtractionError(f"net {routed.name}: no via landing GDS identity")
                    target = tuple(int((Fraction(str(coord)) * unit +
                                        (via.x if i % 2 == 0 else via.y)) * def_to_nm)
                                   for i, coord in enumerate(rect))
                    found = [i for i, (ident, b) in enumerate(unused) if ident == identity and b == target]
                    if len(found) != 1:
                        raise RcExtractionError(f"net {routed.name}: via landing identity mismatch")
                    unused.pop(found[0]); landing_boxes[layer_name] = target
                    continue
                target = tuple(int((Fraction(str(coord)) * unit +
                                    (via.x if i % 2 == 0 else via.y)) * def_to_nm)
                               for i, coord in enumerate(rect))
                if layer_name == via.cut:
                    identity = identities.get(layer_name.lower())
                    if identity is None:
                        raise RcExtractionError(f"net {routed.name}: no GDS mapping for via cut {layer_name}")
                    found = [i for i, (ident, b) in enumerate(unused) if ident == identity and b == target]
                    if len(found) != 1:
                        raise RcExtractionError(f"net {routed.name}: via cut identity mismatch")
                    unused.pop(found[0]); cuts += 1; cut_boxes.append(target)
                    continue
            if not cuts:
                raise RcExtractionError(f"net {routed.name}: via has no cuts")
            contact = process.via_aliases.get(via.cut)
            resistance = None if process.via_contact_resistance_mohm is None else process.via_contact_resistance_mohm.get(contact)
            if resistance is None:
                raise RcExtractionError(f"net {routed.name}: no via resistance model for {via.cut}")
            via_at[via_key] = {"resistance": resistance / 1000.0 / cuts,
                               "cuts": cuts, "cut_boxes": cut_boxes,
                               "landings": landing_boxes,
                               "lower": vertex_ids[a] if a.layer == lower_index else vertex_ids[b],
                               "upper": vertex_ids[a] if a.layer == upper_index else vertex_ids[b]}
        for index, (a, b) in enumerate(zip(points, points[1:])):
            key = frozenset((vertex_ids[a], vertex_ids[b]))
            if a.layer == b.layer:
                if a.x != b.x and a.y != b.y:
                    raise RcExtractionError(f"net {routed.name}: diagonal route edge")
            elif a != b and key not in via_at:
                raise RcExtractionError(
                    f"net {routed.name}: layer transition has no explicit fixed via")

        # Canonical route boxes contain all centreline wires first. Via cuts
        # and landings follow and must never be interpreted as centreline wire.
        wire_edges = [(index, a, b) for index, (a, b) in enumerate(zip(points, points[1:])) if a.layer == b.layer and a != b]
        segment_seen = set()
        if len(boxes) < len(wire_edges):
            raise RcExtractionError(f"net {routed.name}: too few routed rectangles")
        for wire_index, (index, a, b) in enumerate(wire_edges):
            identity, box_gds = boxes[wire_index]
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
            segment_key = point_keys[index]
            if segment_key not in process.sheet_resistance_ohm or segment_key not in process.area_cap_af_um2 or segment_key not in process.perimeter_cap_af_um:
                raise RcExtractionError(f"no real PDK parasitic model for {result.layers[a.layer].name}")
            sheet = process.sheet_resistance_ohm[segment_key]
            area_cap = process.area_cap_af_um2[segment_key]
            fringe_cap = process.perimeter_cap_af_um[segment_key]
            resistance = sheet * length_um / width_um
            # Magic defaultareacap/defaultperimeter apply to the actual
            # conductor rectangle.  Its perimeter is 2*(L+W), not a
            # centreline perimeter and not the former 2*L+W hybrid.
            capacitance = (area_cap * length_um * width_um + fringe_cap * (2.0 * (length_um + width_um))) * 1e-18
            # Verify every emitted occurrence, but assign a repeated identical
            # conductor only once to the physical RC tree.
            key = (min(vertex_ids[a], vertex_ids[b]),
                   max(vertex_ids[a], vertex_ids[b]))
            if key not in segment_seen:
                segment_seen.add(key)
                segments.append((key, resistance, capacitance))
                wire_rectangles.append((routed.name, key, segment_key, box_nm))
        # Same-net notch fills (route/notch.py) close sub-spacing gaps
        # between this net's own shapes and add no new conductor path.  The
        # route geometry emits them last, after every wire and via box.
        for item in boxes[len(boxes) - len(getattr(routed, "patches", ())):]:
            if item in unused:
                unused.remove(item)
        if unused:
            raise RcExtractionError(f"net {routed.name}: canonical rectangles are not attributed to segments/vias")
        for identity_key, box_gds in boxes:
            expected_by_identity.setdefault(identity_key, []).append(tuple(nm(value) for value in box_gds))

        # Node ids are physical route vertices; a via inserts one resistor per
        # cut between the two same-coordinate layer vertices.  Wire capacitance
        # stays attached to its own two endpoints, never to a via landing.
        # Resistors are undirected physical elements, but the output is a tree
        # rooted at the source terminal.  In particular, a route may climb a
        # via and descend a later one: assigning every via lower-to-upper would
        # point the second resistor back towards the source and create a false
        # multiple-parent cycle.  Orient every edge away from the actual root.
        ids = [f"{routed.name}:p{index}" for index in range(len(vertices))]
        node_caps = [0.0] * len(vertices)
        adjacency = {index: set() for index in range(len(vertices))}
        physical_edges = []
        for (left, right), resistance, capacitance in segments:
            node_caps[left] += capacitance / 2.0
            node_caps[right] += capacitance / 2.0
            physical_edges.append((left, right,
                                   {"resistance_ohm": _number(resistance), "kind": "wire"}))
            adjacency[left].add(right)
            adjacency[right].add(left)
        for via in sorted(via_at.values(), key=lambda value: (value["lower"], value["upper"])):
            left, right = via["lower"], via["upper"]
            physical_edges.append((left, right,
                                   {"resistance_ohm": _number(via["resistance"]),
                                    "kind": "via", "cut_count": via["cuts"]}))
            adjacency[left].add(right)
            adjacency[right].add(left)
        if len(physical_edges) != len(vertices) - 1:
            raise RcExtractionError(
                f"net {routed.name}: route contains a physical cycle or disconnected edge")
        parent = {0: None}
        pending = [0]
        while pending:
            current = pending.pop()
            for other in sorted(adjacency[current], reverse=True):
                if other in parent:
                    continue
                parent[other] = current
                pending.append(other)
        if len(parent) != len(vertices):
            raise RcExtractionError(
                f"net {routed.name}: route vertices are disconnected from the source")
        missing = set(terminal_indices) - parent.keys()
        if missing:
            raise RcExtractionError(
                f"net {routed.name}: terminal vertices are disconnected from the source")
        edges = []
        for left, right, values in physical_edges:
            if parent.get(right) == left:
                source, target = left, right
            elif parent.get(left) == right:
                source, target = right, left
            else:
                raise RcExtractionError(
                    f"net {routed.name}: route edge is outside the rooted physical tree")
            edges.append({"from": ids[source], "to": ids[target], **values})
        nodes = [{"id": node, "capacitance_farad": _number(cap)}
                 for node, cap in zip(ids, node_caps)]
        terminals = {f"{instance}/{pin}": ids[index]
                     for (instance, pin), index in zip(routed.connections, terminal_indices)}
        records.append({"name": routed.name, "root": ids[0], "nodes": nodes,
                        "edges": edges, "terminals": terminals})

    # Magic's fringe halo removes the substrate-fringe portion obscured by
    # each nearest facing conductor edge.  Apply after collecting all nets so
    # both directions of a pair see exactly the same source geometry.
    for net_name, index, shielded in sidewall_ground_shielding(
            wire_rectangles, process.perimeter_cap_af_um):
        record = next(record for record in records if record["name"] == net_name)
        for endpoint in index:
            record["nodes"][endpoint]["capacitance_farad"] = _number(
                record["nodes"][endpoint]["capacitance_farad"] - shielded / 2.0)

    # Physical POWER/GROUND/well rectangles are source attachment sites, not
    # routed nets.  Expose one isolated vertex per exact LEF rectangle so
    # independently extracted coupling can bind to it without manufacturing
    # global supplies, well routes, wire resistance, or pin capacitance.
    physical_pin_nodes = []
    physical_identities = set()
    if family in {"gf180mcu", "sky130", "ihp-sg13g2"} and getattr(result, "physical_pins", ()):
        from ..route.gds import ALIASES, TEXT_LAYERS
        from .geometry import intersect, rectangle_polygon, union
        for pin in result.physical_pins:
            # This correction concerns only sky130's met1 supply access.  Its
            # well abstractions have different source-plane semantics and are
            # deliberately not promoted to RC attachment vertices here.
            if family == "sky130" and pin.layer.lower() != "met1":
                continue
            identity = (pin.net, pin.vertex)
            if identity in physical_identities:
                raise RcExtractionError(f"duplicate physical pin RC node {identity!r}")
            physical_identities.add(identity)
            key = ALIASES.get(family, {}).get(pin.layer.lower(), pin.layer.lower())
            gds_identity = identities.get(key)
            if gds_identity is None and key in {"nwell", "pwell"}:
                # Wells have no routing-layer row.  TEXT_LAYERS is the same
                # source-tracked raw GDS layer number; datatype zero is the
                # drawing plane, as distinct from its port-label texttype.
                gds_identity = (TEXT_LAYERS[family][key][0], 0)
            if gds_identity is None:
                raise RcExtractionError(
                    f"physical pin {pin.vertex}: no exact GDS identity for {pin.layer}")
            values = tuple(Fraction(value * 1000, unit) for value in pin.box)
            if any(value.denominator != 1 for value in values):
                raise RcExtractionError(f"physical pin {pin.vertex}: box is not on nanometre grid")
            box = tuple(int(value) for value in values)
            if box[2] <= box[0] or box[3] <= box[1]:
                raise RcExtractionError(f"physical pin {pin.vertex}: nonpositive source rectangle")
            area = (box[2] - box[0]) * (box[3] - box[1])
            polygons = source_shapes.get(gds_identity, ())
            covered = sum(region.area_nm2 for region in intersect(
                polygons, (rectangle_polygon(box),)))
            attachment = None
            if covered != area and family == "sky130" and pin.layer.lower() == "met1":
                # Installed sky130 cells abstract a real LI/MCON rail as one
                # LEF met1 PORT rectangle.  Accept only the actual composite:
                # LI drawing and an MCON cut must cover the exact route source
                # witness, and the unmodified cell's top-level met1 PIN text must name
                # this physical terminal at that same point.  In particular,
                # do not treat the LEF box as a new met1 drawing polygon.
                # The installed cell keeps its PIN as met1 texttype 5 inside
                # the referenced cell; route's top-level texttype 16 copy is
                # optional.  Accept that exact source label/path, never a
                # synthetic met1 boundary or a different-point text match.
                witness_nm = tuple(Fraction(value * 1000, unit)
                                   for value in pin.point)
                if any(value.denominator != 1 for value in witness_nm):
                    raise RcExtractionError(
                        f"physical pin {pin.vertex}: source witness is not on nanometre grid")
                witness_nm = tuple(int(value) for value in witness_nm)

                def covering_regions(identity):
                    # Cell rails need not be rectangles: nand2_1 has notched LI
                    # polygons around its internal contacts.  Rasterise the actual
                    # Manhattan boundary instead of accepting its bounding box (or
                    # rejecting it for having more than five vertices).
                    found = []
                    for shape in layout.shapes:
                        if ((shape.layer, shape.datatype) != identity
                                or shape.kind != "boundary"):
                            continue
                        for region in union((shape.points,)):
                            if region.contains(*witness_nm):
                                found.append(region)
                    return sorted(found, key=lambda region: (region.bbox, region.rects))

                def text_points(identity, text):
                    found = []
                    for shape in layout.shapes:
                        if ((shape.layer, shape.datatype) != identity
                                or shape.kind != "text" or shape.text != text
                                or not shape.path or shape.path[0] != layout.top):
                            continue
                        values = shape.points.tolist()
                        if len(values) == 1 and tuple(values[0]) == witness_nm:
                            found.append(witness_nm)
                    return sorted(set(found))

                li_regions = covering_regions(identities["li1"])
                mcon_regions = covering_regions(identities["mcon"])
                pin_points = text_points((identities["m1"][0], 5), pin.net)
                if len(li_regions) == len(mcon_regions) == len(pin_points) == 1:
                    attachment = {"kind": "li1+mcon+met1-pin",
                                  "met1_pin_point_nm": list(witness_nm)}
                    for name, region in (("li1", li_regions[0]),
                                         ("mcon", mcon_regions[0])):
                        if region.rectangular:
                            attachment[f"{name}_box_nm"] = list(region.bbox)
                        else:
                            attachment[f"{name}_regions_nm"] = [
                                list(rect) for rect in region.rects]
            composite_pin = family == "sky130" and pin.layer.lower() == "met1"
            if (covered != area or composite_pin) and attachment is None:
                raise RcExtractionError(
                    f"physical pin {pin.vertex}: placed LEF rectangle is not fully present in routed GDS"
                    + (" or its exact LI/mcon/met1-PIN source composite"
                       if family == "sky130" and pin.layer.lower() == "met1" else ""))
            node = {
                "net": pin.net, "node": pin.vertex, "layer": pin.layer,
                "box_nm": list(box), "capacitance_farad": 0.0,
            }
            if attachment is not None:
                node["source_attachment"] = attachment
            physical_pin_nodes.append(node)

    coupling_records = []
    for left_index, (left_net, left_segment, layer, left_box) in enumerate(wire_rectangles):
        for right_net, right_segment, other_layer, right_box in wire_rectangles[left_index + 1:]:
            if left_net == right_net or layer != other_layer:
                continue
            coupling = sidewall_coupling(left_box, right_box,
                                         process.sidewall_cap_af_um2.get(layer),
                                         process.sidewall_offset_um.get(layer))
            if coupling is None:
                continue
            coupling_records.append({"from_net": left_net, "from_node": f"{left_net}:p{left_segment[0]}",
                                     "to_net": right_net, "to_node": f"{right_net}:p{right_segment[0]}",
                                     "capacitance_farad": _number(coupling * 1e-18)})

    for identity in sorted(set(top_shapes) | set(expected_by_identity)):
        if sorted(expected_by_identity.get(identity, [])) != sorted(top_shapes.get(identity, [])):
            raise RcExtractionError("routed GDS rectangles do not match RouteResult")

    return {"format": "pijl-silicon-extracted-rc", "version": 1,
            "model": "distributed_elmore", "status": "complete",
            "coverage": {"pdk": family, "vias": any(n.vias for n in result.nets),
                         "coupling_capacitance": bool(coupling_records),
                         "geometry": "GDS-verified Manhattan physical trees",
                         "coupling_model": "Magic defaultsidewall edge overlap"},
            "nets": records, "physical_pin_nodes": physical_pin_nodes,
            "coupling_capacitances": coupling_records}


def routed_rc_json(result, source, pdk, top: str | None = None) -> str:
    return json.dumps(extract_routed_rc(result, source, pdk, top), indent=2,
                      sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"


def extract_routed_rc_file(result, source, pdk, output, top: str | None = None) -> dict:
    data = extract_routed_rc(result, source, pdk, top)
    Path(output).write_text(json.dumps(data, indent=2, sort_keys=True,
                                      ensure_ascii=False, allow_nan=False) + "\n",
                            encoding="utf-8", newline="\n")
    return data


__all__ = ["RcExtractionError", "sidewall_coupling", "extract_routed_rc", "routed_rc_json",
           "extract_routed_rc_file"]
