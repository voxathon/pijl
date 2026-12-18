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

import numpy as np
from typing import Mapping

from ..io import gds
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
        *((point.x, point.y, result.layers[point.layer].name,
           (net.name, f"{net.name}:p{index}"))
          for net in result.nets for index, point in enumerate(net.points)),
        # Route's separate source-backed graph carries exact placed LEF
        # POWER/GROUND rectangles.  Consume it explicitly; a GDS label or a
        # coincident polygon alone never creates one of these vertices.
        *((pin.point[0], pin.point[1], pin.layer, (pin.net, pin.vertex))
          for pin in result.physical_pins),
    ]
    for x_dbu, y_dbu, layer_name, physical in physical_points:
        # Compare exact DEF nanometre coordinates to Magic's physical
        # coordinates; never pass through a float or assume GDS rounding.
        x = Fraction(x_dbu * 1000, unit)
        y = Fraction(y_dbu * 1000, unit)
        identity = (x, y, _magic_layer(layer_name, pdk))
        old = vertices.get(identity)
        if old is not None and old != physical:
            vertices[identity] = None
        else:
            vertices[identity] = physical
    if any(value is None for value in vertices.values()):
        raise MagicNodeMapError("same point/layer is an ambiguous physical vertex")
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
    parent representative.  Only an unmapped raw ``cap`` endpoint with a merge
    to an already exactly mapped node is eligible.  The other direction (a
    merge with no mapped representative) remains a mapping failure.  Merge
    records never introduce coordinates, vertices, or connectivity by name.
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
    progress = True
    while progress:
        progress = False
        for name in sorted(cap_endpoints):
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


def _add_source_containment_vertices(vertices, result, source, pdk,
                                      requested_points) -> None:
    """Add source-pin identities at other exact points on their real GDS plane.

    A Magic node coordinate is *a* point in a node, not necessarily a LEF
    rectangle centre or a routed segment endpoint.  A top-level label on the
    same exact point/layer identifies the relevant physical terminal.  The
    corresponding placed LEF rectangle must itself be fully present in the
    flattened source GDS on that layer.  This adds no vertex: it supplies the
    other exact representative point for an existing source-backed pin.

    Multiple physical pins at the point/layer, a moved top-level label, or a
    partially missing source rectangle remain unmapped.  There is deliberately
    no nearest-point, net-name, child-label or cross-layer fallback.
    """
    from .geometry import intersect, rectangle_polygon

    unit = result.document.units_per_micron
    if not isinstance(unit, int) or unit <= 0:
        raise MagicNodeMapError("physical-pin mapping needs positive integer DEF units")
    identities = {item.name: item.key for item in pdk.gds_layers()}
    for layer, key in TEXT_LAYERS.get(pdk.name, {}).items():
        identities.setdefault(layer, key)
    layout = gds.flatten_gds(gds.read(source), result.document.design,
                             include_text=True)
    # Convert source GDS integers to DEF DBU only when the transform is exact.
    # Wrapper routes are normally already on this grid; retaining that common
    # case avoids converting unrelated child polygons whose finer grid need
    # not be representable in DEF units.
    source_to_def = unit / layout.dbu_per_um
    def exact_def(points):
        converted = []
        for x_raw, y_raw in points:
            pair = []
            for value in (int(x_raw), int(y_raw)):
                number = Fraction(value) * source_to_def
                if number.denominator != 1:
                    return None
                pair.append(int(number))
            converted.append(pair)
        return converted
    exact_centres = {(Fraction(x * 1000, unit), Fraction(y * 1000, unit),
                      _magic_layer(pin.layer, pdk)): (pin.net, pin.vertex)
                     for pin in result.physical_pins
                     for x, y in (pin.point,)}
    for pin in result.physical_pins:
        layer = _magic_layer(pin.layer, pdk)
        identity = identities.get(layer)
        if identity is None:
            continue
        polygons = [shape.points for shape in layout.shapes
                    if shape.kind == "boundary" and (shape.layer, shape.datatype) == identity]
        polygons = [np.asarray(points, dtype=np.int64)
                    for raw_points in polygons if (points := exact_def(raw_points)) is not None]
        box = tuple(int(value) for value in pin.box)
        covered = sum(region.area_nm2 for region in intersect(
            polygons, (rectangle_polygon(box),)))
        if covered != (box[2] - box[0]) * (box[3] - box[1]):
            # In particular this preserves the fail-closed sky130 abstract
            # met1/LI/MCON discrepancy in RC extraction; do not weaken it here.
            continue
        for shape in layout.shapes:
            text_identity = TEXT_LAYERS.get(pdk.name, {}).get(layer, identity)
            if (shape.kind != "text" or shape.path != (layout.top,)
                    or shape.text != pin.net
                    or (shape.layer, shape.datatype) != text_identity
                    or len(shape.points) != 1):
                continue
            converted = exact_def(shape.points)
            if converted is None:
                continue
            ((x_dbu, y_dbu),) = converted
            point = (Fraction(x_dbu * 1000, unit),
                     Fraction(y_dbu * 1000, unit), layer)
            if point not in requested_points:
                continue
            physical = (pin.net, pin.vertex)
            if point in exact_centres and exact_centres[point] != physical:
                continue
            old = vertices.get(point)
            if old is not None and old != physical:
                vertices[point] = None
            else:
                vertices[point] = physical
    # A repeated local GDS label point in another instance is not necessarily
    # ambiguous here: the placement offset selects the intended top-level pin.
    # Leave such contested additions out; only an exactly unique identity maps.


def map_magic_nodes_to_routed_rc(result, source, pdk, ext_text: str) -> dict[str, tuple[str, str]]:
    """Return only exactly evidenced ``Magic node -> (net, RC vertex)`` pairs.

    Unmatched Magic nodes are absent so callers can preserve a partial-map
    error and list every affected raw capacitor.  Duplicate physical vertices,
    moved labels, unknown layers and nodes without a routed or source-backed
    physical-pin vertex never map.  A top-level GDS port label can witness a
    second exact point on a fully source-covered physical pin; it cannot move
    that pin, synthesize a new identity, or choose between two pins.
    """
    technology, magic_points = magic_node_points(ext_text)
    expected_technology = {
        "gf180mcu": "gf180mcuA", "sky130": "sky130A", "ihp-sg13g2": "ihp-sg13g2",
    }.get(pdk.name)
    if expected_technology is not None and technology != expected_technology:
        raise MagicNodeMapError(
            f"Magic technology {technology!r} does not match PDK {expected_technology!r}")
    vertices = _routed_vertices(result, pdk)
    if source is not None:
        _add_source_containment_vertices(vertices, result, source, pdk,
                                      set(magic_points.values()))
    # Source GDS is an optional consistency witness, never the source of
    # physical-pin identity.  Synthetic/source-only mappings need no GDS read.
    labels = _gds_label_points(result, source, pdk) if source is not None else {}
    mapped: dict[str, tuple[str, str]] = {}
    owners: dict[tuple[str, str], str] = {}
    for magic_name, point in magic_points.items():
        physical = vertices.get(point)
        if physical is None:
            continue
        # If this Magic name is a real top-level GDS label, it must have a
        # declaration at this exact point.  A moved label must not silently
        # validate a coordinate match to another physical node.
        declared = labels.get(magic_name)
        if declared is not None and point not in declared:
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
