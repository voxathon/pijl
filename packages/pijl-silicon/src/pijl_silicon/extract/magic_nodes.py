"""Fail-closed identity between Magic nodes and physical routed vertices.

Magic's ``.ext`` manual defines the coordinate on a ``node`` record as *a*
point inside that node on the stated layer.  It is not a distributed-RC node
identifier.  A Magic node can therefore be attached to routed RC only when
that point and layer identify one and only one actual routed RC vertex.  Text
names, proximity, connectivity, and cell-pin spellings are never aliases here.

The same manual says that ``extresist`` leaves a coupling capacitor connected
to one node on each net.  Consequently a mapped pair is one Magic lumped
endpoint pair, not proof of a particular distributed segment.  An ordinary
whole-cell extraction also contains supplies, wells and internal device nets;
internal device nodes without an exact physical vertex remain explicit mapping
failures instead of being discarded.  Supply/well mappings are identities in
route's instance-local physical-pin graph, not global connectivity or RC edges.
"""
from __future__ import annotations

from fractions import Fraction
import shlex
from typing import Mapping

import numpy as np

from ..io import gds
from .geometry import intersect, rectangle_polygon
from ..route.gds import ALIASES, TEXT_LAYERS


class MagicNodeMapError(ValueError):
    """A Magic node has no unique, source-backed routed physical vertex."""


def _decimal_int(value: str, description: str) -> int:
    try:
        number = Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise MagicNodeMapError(f"{description}: invalid integer {value!r}") from exc
    if number.denominator != 1:
        raise MagicNodeMapError(f"{description}: non-integer {value!r}")
    return int(number)


def _magic_point_scale(text: str) -> tuple[str, Fraction]:
    """Return ``(technology, nanometres per Magic .ext coordinate unit)``.

    The ext(5) unit is centimicrons, i.e. 10 nm, multiplied by ``lscale``.
    Fraction arithmetic makes the 0.5 GF180 scale (5 nm) exact.
    """
    technology = None
    scale = None
    for line_number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            fields = shlex.split(line, posix=True)
        except ValueError as exc:
            raise MagicNodeMapError(f".ext line {line_number}: {exc}") from exc
        if not fields:
            continue
        if fields[0] == "tech":
            if len(fields) != 2 or technology is not None:
                raise MagicNodeMapError(f".ext line {line_number}: malformed tech")
            technology = fields[1]
        elif fields[0] == "scale":
            if len(fields) != 4 or scale is not None:
                raise MagicNodeMapError(f".ext line {line_number}: malformed scale")
            try:
                scale = Fraction(fields[3])
            except (ValueError, ZeroDivisionError) as exc:
                raise MagicNodeMapError(f".ext line {line_number}: invalid lscale") from exc
            if scale <= 0:
                raise MagicNodeMapError(f".ext line {line_number}: nonpositive lscale")
    if scale is None:
        # ext(5) specifies all three defaults as one.
        scale = Fraction(1)
    if technology == "sky130A":
        # The installed sky130A ngspice extract style declares ``lambda 1E6``
        # (micron SPICE dimensions).  Magic consequently writes lscale=500000
        # while its coordinate unit remains one 5 nm database unit, rather
        # than GF180/IHP's 10*lscale nanometres.  Magic's own EFread.c first
        # converts with lscale/exts_unitsPerLambda; these two operations give
        # the same exact 5 nm factor.  Keep the installed-style identity
        # explicit instead of treating a large lscale as micrometre geometry.
        # The caller applies the common 10 nm base unit, hence one half here.
        if scale == 500000:
            scale = Fraction(1, 2)
    return technology, scale


def _magic_coordinate(value: str, scale: Fraction) -> Fraction:
    """Return the exact integer GDS database coordinate (not nanometres)."""
    result = Fraction(_decimal_int(value, "Magic point"), 1) * scale
    return result


def magic_node_points(text: str) -> tuple[str, dict[str, tuple[int, int, str]]]:
    """Read exact representative points from every ``node``/``substrate`` record.

    Duplicate declarations and nonintegral GDS coordinates are errors;
    neither can be resolved by choosing the first record or rounding.
    """
    technology, nm_per_unit = _magic_point_scale(text)
    points: dict[str, tuple[int, int, str]] = {}
    for line_number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            fields = shlex.split(line, posix=True)
        except ValueError as exc:
            raise MagicNodeMapError(f".ext line {line_number}: {exc}") from exc
        if not fields or fields[0] not in {"node", "substrate"}:
            continue
        if len(fields) < 7:
            raise MagicNodeMapError(f".ext line {line_number}: short {fields[0]} record")
        name = fields[1]
        if name in points:
            raise MagicNodeMapError(f".ext line {line_number}: duplicate node {name!r}")
        x_raw = _decimal_int(fields[4], f".ext line {line_number} x")
        y_raw = _decimal_int(fields[5], f".ext line {line_number} y")
        x = _magic_coordinate(fields[4], nm_per_unit * 10)
        y = _magic_coordinate(fields[5], nm_per_unit * 10)
        if x.denominator != 1 or y.denominator != 1:
            raise MagicNodeMapError(
                f".ext line {line_number}: point {name!r} is not on the nanometre grid")
        points[name] = (int(x), int(y), fields[6].lower())
    if technology is None:
        raise MagicNodeMapError(".ext has no tech declaration")
    return technology, points


def _magic_layer(layer_name: str, pdk) -> str:
    """Translate source LEF layer identity to Magic's extraction-plane name."""
    # Wells are instance geometry, never routing.  Their installed Magic
    # extraction names are nevertheless the point/layer identities nw/pw.
    return {"nwell": "nw", "pwell": "pw"}.get(
        layer_name.lower(),
        ALIASES.get(pdk.name, {}).get(layer_name.lower(), layer_name.lower()))


def _routed_vertices(result, pdk) -> dict[tuple[Fraction, Fraction, str], tuple[str, str] | None]:
    vertices: dict[tuple[Fraction, Fraction, str], tuple[str, str] | None] = {}
    unit = result.document.units_per_micron
    physical_points = [
        (point.x, point.y, result.layers[point.layer].name,
         (net.name, f"{net.name}:p{index}"))
        for net in result.nets for index, point in enumerate(net.points)
    ]
    for x_dbu, y_dbu, layer_name, physical in physical_points:
        x = Fraction(x_dbu * 1000, unit)
        y = Fraction(y_dbu * 1000, unit)
        identity = ((x, y), _magic_layer(layer_name, pdk))
        old = vertices.get(identity)
        # A same-net routed path vertex and its exact access PhysicalPin can
        # now share a non-centre source witness.  Defer that alias until the
        # routed connection/index relation is consumed below.  A different
        # PhysicalPin or any cross-net collision remains a hard error.
        if old is not None and old != physical:
            if (isinstance(old, tuple) and old[0] == physical[0]
                    and (old[1].startswith("pin:")
                         or old[1].startswith(f"{physical[0]}:p"))):
                vertices[identity] = physical
            else:
                vertices[identity] = None
        else:
            vertices[identity] = physical
    vertices = {(point[0], point[1], layer): identity
                for (point, layer), identity in vertices.items()}
    # A router access vertex and its placed-cell PhysicalPin are two records
    # for one terminal, not two electrical vertices.  Prove the relationship
    # from the exact RouteResult connection and access-terminal index.  Two
    # PhysicalPins, different nets, or unrelated same-net terminals remain
    # hard errors; names alone never establish identity.
    from .rc import _terminal_indices
    routed_terminals = {}
    for net in result.nets:
        if not net.points:
            continue
        indices = _terminal_indices(result, net, pdk)
        for (cell, pin), point_index in zip(net.connections, indices):
            if cell == "PIN":
                continue
            terminal = (net.name, cell, pin)
            if terminal in routed_terminals:
                raise MagicNodeMapError("ambiguous routed physical terminal")
            routed_terminals[terminal] = (net.points[point_index], point_index)
    def exact_point(point):
        return tuple(Fraction(value * 1000, unit) for value in point)

    physical_identities = set()
    for pin in result.physical_pins:
        identity = (pin.net, pin.vertex)
        if identity in physical_identities:
            raise MagicNodeMapError("duplicate physical pin terminal")
        physical_identities.add(identity)
        # PhysicalPin.vertex is cell/pin:layer:source-rectangle-index.
        # Strip both source geometry fields, never comparing that rectangle
        # index with the route's access-terminal point index.
        prefix = pin.vertex.rsplit(":", 2)[0]
        cell, separator, terminal = prefix.rpartition("/")
        routed = routed_terminals.get((pin.net, cell, terminal)) if separator else None
        point = (exact_point(pin.point), _magic_layer(pin.layer, pdk))
        if routed is not None:
            # The access index is the route's exact identity.  sky130 composite
            # supply witnesses intentionally differ from the LEF box centre;
            # do not reimpose a centre-coordinate check here.  Malformed and
            # ambiguous terminal indices have already failed closed in
            # _terminal_indices.
            routed_point, index = routed
            expected = (exact_point((routed_point.x, routed_point.y)),
                        _magic_layer(pin.layer, pdk))
            if point != expected:
                # Keep legacy physical pins distinct unless route explicitly
                # publishes their exact source witness.  sky130 composite
                # replacement is that explicit case; no nearest-point alias.
                if not (pdk.name == "sky130" and pin.layer.lower() == "met1"):
                    routed = None
        if routed is not None:
            key = (*point[0], point[1])
            representative = (pin.net, f"{pin.net}:p{routed[1]}")
            if vertices.get(key) == representative:
                vertices[key] = identity
                continue
        elif separator:
            # An isolated source rectangle may have no routed access vertex
            # (for example a second placed supply terminal).  It is not an
            # alias candidate and retains its exact source identity.
            routed = None
        key = (*point[0], point[1])
        old = vertices.get(key)
        if routed is not None and old == (pin.net, f"{pin.net}:p{routed[1]}"):
            vertices[key] = identity
            continue
        if old is not None and old != identity:
            raise MagicNodeMapError("same point/layer is an ambiguous physical vertex")
        vertices[key] = identity
    return vertices


def _gds_label_points(result, source, pdk) -> dict[str, set[tuple[int, int, str]]]:
    """Index real top-level GDS labels, without treating them as net identity."""
    library = gds.read(source)
    top = result.document.design
    structures = [item for item in library.structures if item.name == top]
    if len(structures) != 1:
        raise MagicNodeMapError(
            f"routed GDS must have exactly one top structure {top!r}; got {len(structures)}")
    structure = structures[0]
    _user, database_unit = library.units
    if database_unit <= 0:
        raise MagicNodeMapError("routed GDS has nonpositive database unit")
    nm_per_unit = Fraction(str(database_unit)) * 1_000_000_000
    text_layers = TEXT_LAYERS.get(pdk.name, {})
    by_layer = {key: name for name, key in text_layers.items()}
    labels: dict[str, set[tuple[int, int, str]]] = {}
    for element in structure.elements:
        if element.kind != gds.TEXT:
            continue
        identity = (element.layer, element.datatype)
        layer = by_layer.get(identity)
        string = element.first(gds.STRING)
        xy = element.xy
        if layer is None or string is None or len(xy) != 1:
            continue
        x = int(xy[0, 0]) * nm_per_unit
        y = int(xy[0, 1]) * nm_per_unit
        if x.denominator != 1 or y.denominator != 1:
            raise MagicNodeMapError(f"GDS label {string.text()!r} is not on the nanometre grid")
        labels.setdefault(string.text(), set()).add(
            (int(x), int(y), _magic_layer(layer, pdk)))
    return labels


def _merge_coupling_endpoints(ext_text: str, mapped: dict[str, tuple[str, str]]) -> None:
    """Bind child endpoints using Magic's explicit ``merge`` declarations.

    Hierarchical extraction can omit a ``node`` record for a child terminal:
    its coupling records retain the child name, while ``merge`` identifies the
    parent representative.  Only an unmapped raw ``cap`` endpoint, or an
    explicit merge-only intermediate needed to reach one, is eligible.  Every
    step must be an explicit merge to an already exactly mapped node; the
    initial representative must have been established by exact geometry.
    Merge records never introduce coordinates, vertices, or connectivity by
    name.
    """
    cap_endpoints = set()
    merge_records = []
    for line_number, raw in enumerate(ext_text.splitlines(), 1):
        try:
            fields = shlex.split(raw.strip(), posix=True)
        except ValueError as exc:
            raise MagicNodeMapError(f".ext line {line_number}: {exc}") from exc
        if not fields:
            continue
        if fields[0] == "cap":
            if len(fields) == 4:
                cap_endpoints.update(fields[1:3])
        elif fields[0] == "merge":
            if len(fields) < 3:
                raise MagicNodeMapError(f".ext line {line_number}: short merge record")
            merge_records.append((fields[1], fields[2]))
    # A merge-only node (notably IHP's ``sub!``) can be the explicit bridge
    # between a mapped top node and a raw coupling endpoint.  Traverse the
    # declared merge graph rather than treating only cap endpoints as aliases.
    merge_endpoints = {name for record in merge_records for name in record}
    progress = True
    while progress:
        progress = False
        for name in sorted(cap_endpoints | merge_endpoints):
            if name in mapped:
                continue
            for left, right in merge_records:
                if left == name and right in mapped:
                    parent, child = right, left
                elif right == name and left in mapped:
                    parent, child = left, right
                else:
                    continue
                physical = mapped[parent]
                previous = mapped.get(child)
                if previous is not None and previous != physical:
                    raise MagicNodeMapError(
                        f"conflicting Magic merge representatives for {child!r}")
                mapped[child] = physical
                progress = True


def _source_pin_at_point(pin, point, polygons_by_identity, unit, layout, pdk):
    """Return a pin identity only for exact source-plane containment.

    The point may be on a closed rectangle boundary.  sky130 met1 PINs have
    no met1 drawing in the cell; their complete source attachment is the
    exact LI drawing plus MCON cut, with the route witness at their overlap.
    """
    layer = _magic_layer(pin.layer, pdk)
    if layer != point[2]:
        return None
    values = tuple(Fraction(value * 1000, unit) for value in pin.box)
    if any(value.denominator != 1 for value in values):
        return None
    box = tuple(int(value) for value in values)
    if box[2] <= box[0] or box[3] <= box[1]:
        return None
    if not (box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]):
        return None
    identities = {item.name: item.key for item in pdk.gds_layers()}
    identity = identities.get(layer)
    if identity is None and pin.layer.lower() in {"nwell", "pwell"}:
        identity = (TEXT_LAYERS[pdk.name][pin.layer.lower()][0], 0)
    def polygons_for(key):
        polygons = polygons_by_identity.get(key)
        if polygons is None:
            source_to_def = Fraction(1000) / layout.dbu_per_um
            polygons = []
            for shape in layout.shapes:
                if shape.kind != "boundary" or shape.identity != key:
                    continue
                converted = []
                for x_raw, y_raw in shape.points:
                    pair = []
                    for value in (int(x_raw), int(y_raw)):
                        number = Fraction(value) * source_to_def
                        if number.denominator != 1:
                            break
                        pair.append(int(number))
                    if len(pair) != 2:
                        break
                    converted.append(pair)
                else:
                    polygons.append(np.asarray(converted, dtype=np.int64))
            polygons_by_identity[key] = polygons
        return polygons
    rectangle = rectangle_polygon(box)
    if pdk.name == "sky130" and pin.layer.lower() == "met1":
        planes = (polygons_for(identities.get("li1")),
                  polygons_for(identities.get("mcon")))
    else:
        polygons = polygons_for(identity)
        if not polygons:
            return None
        planes = (polygons,)
    for polygons in planes:
        if not polygons:
            return None
        covered_regions = intersect(tuple(polygons), (rectangle,))
        covered = sum(region.area_nm2 for region in covered_regions)
        if pdk.name == "sky130" and pin.layer.lower() == "met1":
            # The source met1 box is the LEF routing PORT, not LI/MCON drawn
            # extent.  RC's attachment witness is exact: one LI region, one
            # MCON region and the met1 PIN text at the source point.  The
            # caller's PhysicalPin and route terminal already prove net and
            # identity; this helper proves the two source planes contain it.
            if not any(region.contains(point[0], point[1])
                       for region in covered_regions):
                return None
            continue
        if covered != (box[2] - box[0]) * (box[3] - box[1]):
            return None
        if not any(region.contains(point[0], point[1]) for region in covered_regions):
            return None
    return pin.net, pin.vertex


def map_magic_nodes_to_routed_rc(result, source, pdk, ext_text: str) -> dict[str, tuple[str, str]]:
    """Return only exactly evidenced ``Magic node -> (net, RC vertex)`` pairs.

    Unmatched Magic nodes are absent so callers can preserve a partial-map
    error and list every affected raw capacitor.  Duplicate physical vertices,
    moved labels, unknown layers and nodes without a routed or source-backed
    physical-pin vertex never map.
    A GDS label is checked only as an additional consistency witness when it
    exists at the Magic point; labels alone never establish a physical vertex.
    """
    technology, magic_points = magic_node_points(ext_text)
    expected_technology = {
        "gf180mcu": "gf180mcuA", "sky130": "sky130A", "ihp-sg13g2": "ihp-sg13g2",
    }.get(pdk.name)
    if pdk.name == "gf180mcu" and getattr(pdk, "variant", None):
        expected_technology = pdk.variant
    if expected_technology is not None and technology != expected_technology:
        raise MagicNodeMapError(
            f"Magic technology {technology!r} does not match PDK {expected_technology!r}")
    vertices = _routed_vertices(result, pdk)
    # Source GDS is an optional consistency witness, never the source of
    # physical-pin identity.  Synthetic/source-only mappings need no GDS read.
    labels = _gds_label_points(result, source, pdk) if source is not None else {}
    mapped: dict[str, tuple[str, str]] = {}
    owners: dict[tuple[str, str], str] = {}
    layout = None
    polygons_by_identity = {}
    unit = result.document.units_per_micron
    for magic_name, point in magic_points.items():
        physical = vertices.get(point)
        source_backed_pin = False
        if physical is None:
            # ext(5) defines this coordinate as *a* point inside the node,
            # not necessarily a LEF centre, label, or routed path vertex.
            # Resolve that case only against route's existing physical-pin
            # graph and actual flattened source geometry.  No name or label
            # participates in this containment identity.
            candidates = set()
            if source is not None and isinstance(unit, int) and unit > 0:
                if layout is None:
                    layout = gds.convert_to_dbu(
                        gds.flatten_gds(gds.read(source), result.document.design), 1000)
                for pin in result.physical_pins:
                    candidate = _source_pin_at_point(
                        pin, point, polygons_by_identity, unit, layout, pdk)
                    if candidate is not None:
                        candidates.add(candidate)
            if len(candidates) != 1:
                continue
            physical = candidates.pop()
            source_backed_pin = True
            # A representative need not coincide with a top-level label.
            # Geometry, not the coincidentally equal pin/net name, established
            # this identity.  Retain any same-name top-level label declaration
            # for the explicit source-pin exception below.
            declared = labels.get(magic_name)
        else:
            # If this Magic name is a real top-level GDS label, it must have a
            # declaration at this exact point.  A moved label must not silently
            # validate a coordinate match to another physical node.
            declared = labels.get(magic_name)
        # A top-level label is one declaration of a net, not an exhaustive
        # list of its legal representative points.  Explicit supply routing
        # can move that label to a DIEAREA pin while Magic retains a point in
        # the original cell PORT.  The complete source rectangle and flattened
        # GDS containment above are stronger evidence than label coincidence.
        # Ordinary routed vertices still require an existing same-name label
        # to occur at the exact Magic point (the moved-label negative control).
        if declared is not None and point not in declared and not source_backed_pin:
            # The exact point may already be the centre of a physical pin, so
            # the containment fallback above was not needed.  Validate that
            # same graph vertex against its complete source rectangle before
            # accepting a representative away from the top-level label.
            matching_pins = [pin for pin in result.physical_pins
                             if (pin.net, pin.vertex) == physical]
            if (len(matching_pins) == 1 and source is not None
                    and isinstance(unit, int) and unit > 0):
                if layout is None:
                    layout = gds.convert_to_dbu(
                        gds.flatten_gds(gds.read(source), result.document.design), 1000)
                source_backed_pin = _source_pin_at_point(
                    matching_pins[0], point, polygons_by_identity,
                    unit, layout, pdk) == physical
            if not source_backed_pin:
                continue
        owner = owners.get(physical)
        if owner is not None:
            # One .ext representative point belongs to one electrical node.
            # Distinct node records cannot both claim the same distributed RC
            # vertex; aliases belong in equiv records, not fabricated nodes.
            raise MagicNodeMapError(
                f"ambiguous Magic nodes {owner!r} and {magic_name!r} share "
                f"routed RC vertex {physical!r}")
        owners[physical] = magic_name
        mapped[magic_name] = physical
    _merge_coupling_endpoints(ext_text, mapped)
    return mapped


def mapping_failures(ext_text: str, node_map: Mapping[str, tuple[str, str]]) -> list[str]:
    """Preserve every partially mapped raw coupling record as a stable error."""
    failures = []
    for line in ext_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("cap "):
            continue
        fields = shlex.split(stripped, posix=True)
        if len(fields) == 4 and (fields[1] not in node_map or fields[2] not in node_map):
            missing = [name for name in fields[1:3] if name not in node_map]
            failures.append(f"unmapped Magic coupling node(s) {', '.join(missing)}: {stripped}")
    return failures



__all__ = ["MagicNodeMapError", "magic_node_points", "map_magic_nodes_to_routed_rc",
           "mapping_failures"]
