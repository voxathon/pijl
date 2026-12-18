"""Source-declared supply binding for one flat, placed standard cell.

Flat-cell extraction keeps well terminals separate, as Magic does.  A wrapper
with one placed cell may also publish explicit logical supply declarations.
This module applies only that declaration; net names alone never merge nodes.
"""
from __future__ import annotations

from dataclasses import replace

from ..io.gds import GDSLibrary, read


def _source_library(source):
    return source if isinstance(source, GDSLibrary) else read(source)


def _single_wrapper_cell(library, top):
    structures = [item for item in library.structures if item.name == top]
    if len(structures) != 1:
        return None
    structure = structures[0]
    # A top-level drawing shape/text means this is a cell, not a pure wrapper.
    # Pure wrappers currently contain exactly one placed standard-cell SREF.
    if any(element.kind != "sref" for element in structure.elements):
        return None
    if len(structure.elements) != 1:
        return None
    reference = structure.elements[0]
    child = getattr(reference, "structure", None)
    instance = getattr(reference, "name", None)
    if not child or not instance:
        return None
    return instance, child


def _explicit_declarations(design):
    """Read explicit supplies without inventing conventional defaults.

    ``supplies`` maps each logical net to the exact child terminal names it
    connects.  It is intentionally separate from ordinary design signal nets.
    Legacy designs without this field keep their raw physical connectivity.
    """
    if design is None or not isinstance(design, dict):
        return None
    supplies = design.get("supplies")
    if supplies is None:
        return None
    if not isinstance(supplies, dict) or not supplies:
        raise ValueError("design.supplies must be a nonempty object")
    result = {}
    for net, pins in supplies.items():
        if not isinstance(net, str) or not net or not isinstance(pins, (list, tuple)):
            raise ValueError("each design supply needs an exact terminal-name list")
        for pin in pins:
            if not isinstance(pin, str) or not pin:
                raise ValueError("supply terminal names must be nonempty strings")
            if pin in result and result[pin] != net:
                raise ValueError(f"child supply {pin!r} has multiple logical nets")
            result[pin] = net
    return result


def _raw_port_map(result, instance, child):
    ports = {}
    for index, net in enumerate(result.nets):
        for label in net.get("labels", ()):
            if "/" not in label:
                ports.setdefault(label, index)
            elif label.startswith(instance + "/"):
                ports.setdefault(label[len(instance) + 1:], index)
        # IHP cells use PIN record aliases rather than a text label for wells.
        if child and net.get("pin_record"):
            pin = net["pin_record"].get("pin")
            if pin:
                ports.setdefault(pin, index)
    return ports


def normalize_routed_supplies(result, source, design=None):
    """Return a result with explicitly declared wrapper supply nets merged.

    The default no-declaration path is exactly identity.  Standalone cells
    likewise retain every physical bulk pin.  Every target must be an existing
    public wrapper port and every child terminal must identify one raw net.
    Capacitances are summed on the retained net; raw names remain in labels.
    """
    declarations = _explicit_declarations(design)
    if declarations is None:
        return result
    from .engine import Device, ExtractionError, ExtractionResult
    try:
        placed = _single_wrapper_cell(_source_library(source), result.design)
    except (OSError, ValueError) as error:
        raise ExtractionError(f"cannot verify routed supply wrapper: {error}") from error
    if placed is None:
        raise ExtractionError("logical supplies require a pure one-instance routed wrapper")
    instance, child = placed
    cells = design.get("cells")
    if not isinstance(cells, list):
        raise ExtractionError("design.supplies requires a placed-cell declaration")
    matches = [cell for cell in cells if isinstance(cell, dict)
               and cell.get("id") == instance
               and child in {cell.get("cell"), cell.get("kind")}]
    if len(matches) != 1:
        raise ExtractionError(f"routed instance {instance}/{child} has no unique design declaration")

    raw_ports = _raw_port_map(result, instance, child)
    terminal_indices = {net["name"]: index for index, net in enumerate(result.nets)}
    target_indices = {net["name"]: index for index, net in enumerate(result.nets)
                      if net.get("port")}
    replacements = {}
    applied = []
    for pin, target in sorted(declarations.items()):
        if pin not in raw_ports:
            raise ExtractionError(f"declared raw port {pin!r} is absent or ambiguous")
        if target not in target_indices:
            raise ExtractionError(f"declared supply {target!r} is not a public wrapper net")
        source_index, target_index = raw_ports[pin], target_indices[target]
        old = replacements.get(source_index)
        if old is not None and old != target_index:
            raise ExtractionError(f"raw net for {pin!r} has conflicting logical supplies")
        if source_index != target_index:
            replacements[source_index] = target_index
        applied.append({"instance": instance, "child": child, "pin": pin,
                        "raw_net": result.nets[source_index]["name"], "logical_net": target})
    if not replacements:
        return result

    # Resolve chains through the exact index map, then merge capacitances and
    # source aliases.  No new physical capacitance or connectivity is created.
    def root(index):
        seen = set()
        while index in replacements:
            if index in seen:
                raise ExtractionError("cyclic logical supply declaration")
            seen.add(index)
            index = replacements[index]
        return index
    groups = {}
    for index in range(len(result.nets)):
        groups.setdefault(root(index), []).append(index)
    nets = []
    for index, net in enumerate(result.nets):
        if root(index) != index:
            continue
        members = groups[index]
        labels = sorted({label for member in members
                         for label in result.nets[member].get("labels", ())})
        capacitance = sum(result.nets[member]["capacitance_farad"] for member in members)
        aliases = sorted(result.nets[member]["name"] for member in members if member != index)
        nets.append(dict(net, labels=labels, capacitance_farad=capacitance,
                         physical_supply_aliases=aliases))
    names = {index: result.nets[root(index)]["name"] for index in range(len(result.nets))}
    # Explicit declarations may legitimately bind VNB/VSS or VPB/VDD; they
    # must not silently bind the opposite supply classes together.
    for members in groups.values():
        raw = {result.nets[index]["name"].upper() for index in members}
        if raw & {"VDD", "VPWR", "VPB", "VNW"} and raw & {"VSS", "VGND", "VNB", "VPW"}:
            raise ExtractionError("logical supply declaration creates a power/ground short")
    def name(index):
        return names[index]
    def terminal_name(terminal):
        return names[terminal_indices.get(terminal, -1)] if terminal in terminal_indices else terminal

    devices = tuple(replace(device, terminals=tuple(terminal_name(terminal)
                                                for terminal in device.terminals))
                    for device in result.devices)
    ports = tuple(dict.fromkeys(terminal_name(port) for port in result.ports
                                if port.rsplit("/", 1)[-1] not in declarations))
    diagnostics = dict(result.diagnostics)
    bindings = []
    for net in sorted(set(declarations.values())):
        bindings.append({"instance": instance, "child": child,
                         net: sorted(pin for pin, target in declarations.items()
                                     if target == net)})
    diagnostics["logical_supply_bindings"] = {
        "schema": "pijl-silicon-logical-supply-bindings/1", "top": result.design,
        "source": "design.supplies", "bindings": bindings}
    return ExtractionResult(result.design, result.pdk, result.dbu_per_um, ports,
                            devices, tuple(nets), diagnostics)
