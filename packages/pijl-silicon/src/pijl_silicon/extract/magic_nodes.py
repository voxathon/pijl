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

from ..route.geometry import placed_box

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




def _magic_use_instances(text: str, result) -> dict[str, str]:
    """Resolve Magic child ids only by exact macro, transform and DEF origin."""
    technology, nm_per_unit = _magic_point_scale(text)
    matrix = {
        "N": (1, 0, 0, 1), "S": (-1, 0, 0, -1),
        "E": (0, -1, 1, 0), "W": (0, 1, -1, 0),
        "FN": (1, 0, 0, -1), "FS": (-1, 0, 0, 1),
        "FE": (0, 1, 1, 0), "FW": (0, -1, -1, 0),
    }
    unit = int(result.document.units_per_micron)
    components = {component.name: component for component in result.document.components}
    resolved = {}
    for line_number, raw in enumerate(text.splitlines(), 1):
        fields = shlex.split(raw.strip(), posix=True)
        if not fields or fields[0] != "use":
            continue
        if len(fields) != 9:
            raise MagicNodeMapError(f".ext line {line_number}: malformed use record")
        macro, magic_instance = fields[1:3]
        numbers = [_decimal_int(value, f".ext line {line_number} use")
                   for value in fields[3:]]
        a, b, tx, c, d, ty = numbers
        x = Fraction(tx) * nm_per_unit * 10
        y = Fraction(ty) * nm_per_unit * 10
        candidates = []
        for component in result.document.components:
            placement = component.placement
            if component.macro != macro or placement is None:
                continue
            if placement.x is None or placement.y is None:
                continue
            if (Fraction(placement.x * 1000, unit) == x
                    and Fraction(placement.y * 1000, unit) == y
                    and matrix.get(placement.orientation or "N") == (a, b, c, d)):
                candidates.append(component.name)
        if len(candidates) > 1:
            raise MagicNodeMapError(f"ambiguous placed DEF origin for {magic_instance!r}")
        if candidates:
            if magic_instance in resolved and resolved[magic_instance] != candidates[0]:
                raise MagicNodeMapError(f"duplicate Magic child id {magic_instance!r}")
            resolved[magic_instance] = candidates[0]
    return resolved


def _signal_pin_witnesses(result, pdk) -> dict[
        tuple[int, int, str], list[tuple[tuple[str, str], tuple[int, int, int, int], str]]]:
    """Index placed signal-pin centres without inventing electrical nets.

    Magic emits hierarchical ``instance/pin`` names for some child terminals,
    but its representative point need not be one of the router's access
    vertices.  The point is nevertheless source-backed when it is the exact
    centre of that terminal's placed LEF rectangle.  Keep the complete box so
    callers can require the flattened source drawing to contain it.
    """
    from ..io import lef
    from .rc import _installed_macros

    macros = _installed_macros(str(pdk.cell_lef_path))
    layer_names = {layer.name.lower(): layer.index for layer in result.layers}
    unit = int(result.document.units_per_micron)
    found = {}
    for component in result.document.components:
        placement = component.placement
        if placement is None or placement.x is None or placement.y is None:
            raise MagicNodeMapError(f"component {component.name} is not placed")
        try:
            macro = macros[component.macro]
        except KeyError as exc:
            raise MagicNodeMapError(
                f"component {component.name} references absent LEF macro") from exc
        orientation = placement.orientation or "N"
        for pin in macro.pins:
            if pin.use in {"POWER", "GROUND"}:
                continue
            key = (component.name, pin.name)
            for port in pin.ports:
                for layer in port.layers:
                    if layer.name.lower() not in layer_names:
                        continue
                    for shape in layer.shapes:
                        if shape.kind != "RECT" or len(shape.numbers()) < 4:
                            continue
                        box = placed_box(shape.numbers(), placement, orientation, unit)
                        if box[2] <= box[0] or box[3] <= box[1]:
                            continue
                        centre = (Fraction((box[0] + box[2]) * 1000, 2 * unit),
                                  Fraction((box[1] + box[3]) * 1000, 2 * unit))
                        point = (*centre, _magic_layer(layer.name, pdk))
                        found.setdefault(point, []).append((key, box, layer.name))
    return found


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
    if expected_technology is not None and technology != expected_technology:
        raise MagicNodeMapError(
            f"Magic technology {technology!r} does not match PDK {expected_technology!r}")
    vertices = _routed_vertices(result, pdk)
    signal_witnesses = _signal_pin_witnesses(result, pdk)
    magic_instances = _magic_use_instances(ext_text, result)
    # Source GDS is an optional consistency witness, never the source of
    # physical-pin identity.  Synthetic/source-only mappings need no GDS read.
    labels = _gds_label_points(result, source, pdk) if source is not None else {}
    mapped: dict[str, tuple[str, str]] = {}
    owners: dict[tuple[str, str], str] = {}
    for magic_name, point in magic_points.items():
        physical = vertices.get(point)
        if physical is None and "/" in magic_name and source is not None:
            instance, pin = magic_name.rsplit("/", 1)
            def_instance = magic_instances.get(instance)
            matches = [item for item in signal_witnesses.get(point, ())
                       if def_instance is not None and item[0] == (def_instance, pin)]
            if len(matches) > 1:
                raise MagicNodeMapError(
                    f"ambiguous placed LEF signal rectangles for {magic_name!r}")
            if matches:
                key, box, layer_name = matches[0]
                terminal_nets = [net.name for net in result.nets if key in net.connections]
                if len(terminal_nets) == 1:
                    net = next(net for net in result.nets if net.name == terminal_nets[0])
                    unit = int(result.document.units_per_micron)
                    terminal_box = tuple(Fraction(value * 1000, unit) for value in box)
                    # LEF boxes are integer DBU but an odd-width box can
                    # have a half-nanometre centre.  Magic's .ext grid may
                    # round that centre, so verify containment in the exact
                    # placed box as well as complete drawing coverage.
                    exact_point = magic_points[magic_name]
                    inside = (terminal_box[0] <= exact_point[0] <= terminal_box[2]
                              and terminal_box[1] <= exact_point[1] <= terminal_box[3])
                    if inside:
                        # One lumped endpoint per physical net: attach at the
                        # router's root, not a fabricated pin-RC edge.
                        physical = (net.name, f"{net.name}:p0")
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
