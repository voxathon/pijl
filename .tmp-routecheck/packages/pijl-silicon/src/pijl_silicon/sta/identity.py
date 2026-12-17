"""Explicit identity alignment between routed RC terminals and a cell netlist.

Routing works on DEF's physical cell-pin names.  STA works on the names in the
cell netlist.  Only the design's declared ``physical.pin_map`` can justify
translating between those namespaces; extraction must not invent aliases.
"""
from __future__ import annotations

from copy import deepcopy
import json
import os
from typing import Any

from .model import TimingError


def align_routed_rc_to_design(
    parasitics: Any,
    design: dict[str, Any] | str | os.PathLike[str],
    physical_pin_maps: dict[str, Any] | None = None,
) -> Any:
    """Return RC data with DEF terminal identities mapped to ``design`` names.

    Net names and all electrical/topological values are preserved.  The only
    accepted input terminal spellings are ``<cell>/<pin>`` for cell pins and
    ``PIN/<port>`` for top-level ports.  A cell pin must match either the
    design's existing name or the inverse of its declared physical pin_map.
    The conversion is explicit so a generic logical design cannot accidentally
    accept unrelated physical pins.  Unknown, ambiguous and colliding names
    fail rather than disappearing from the timing graph.
    """
    if isinstance(design, (str, os.PathLike)):
        with open(design, encoding="utf-8") as stream:
            design = json.load(stream)
    if not isinstance(parasitics, dict) or not isinstance(design, dict):
        raise TimingError("routed RC alignment needs an RC object and a design object")
    if parasitics.get("format") != "pijl-silicon-extracted-rc":
        raise TimingError("routed RC alignment requires format pijl-silicon-extracted-rc")
    if not isinstance(parasitics.get("nets"), list):
        raise TimingError("routed RC alignment needs a nets list")

    ports = set()
    for value in (*design.get("inputs", ()), *design.get("outputs", ())):
        name = value.get("name") if isinstance(value, dict) else value
        if isinstance(name, str) and name:
            ports.add(name)
    cells = {}
    design_pins = {}
    for net in design.get("nets", ()):
        for endpoint in (*net.get("drivers", ()), *net.get("loads", ())):
            cell, pin = endpoint.get("cell"), endpoint.get("pin")
            if cell is not None and isinstance(cell, str) and isinstance(pin, str):
                design_pins.setdefault(cell, set()).add(pin)
    for cell in design.get("cells", ()):
        if not isinstance(cell, dict) or not isinstance(cell.get("id"), str):
            raise TimingError("routed RC alignment requires valid design cell ids")
        name = cell["id"]
        if name in cells:
            raise TimingError(f"routed RC alignment has duplicate design cell {name!r}")
        cells[name] = None
    for name, raw_map in list(cells.items()):
        cell = next(c for c in design.get("cells", ()) if c.get("id") == name)
        physical = cell.get("physical", {})
        raw_map = physical.get("pin_map", {}) if isinstance(physical, dict) else raw_map
        if not isinstance(raw_map, dict):
            raise TimingError(f"{name}: physical.pin_map must be an object")
        physical_to_design = {}
        for logical, physical_pin in raw_map.items():
            if not isinstance(logical, str) or not logical or not isinstance(physical_pin, str) or not physical_pin:
                raise TimingError(f"{name}: physical.pin_map entries must be nonempty strings")
            previous = physical_to_design.get(physical_pin)
            if previous is not None and previous != logical:
                raise TimingError(f"{name}: physical pin {physical_pin!r} has an ambiguous pin_map")
            physical_to_design[physical_pin] = logical
        cells[name] = physical_to_design
    for name, raw_map in (physical_pin_maps or {}).items():
        if name not in cells:
            raise TimingError(f"physical pin_map references unknown cell {name!r}")
        if not isinstance(raw_map, dict):
            raise TimingError(f"{name}: physical.pin_map must be an object")
        supplied = {physical: logical for logical, physical in raw_map.items()}
        if cells[name] and cells[name] != supplied:
            raise TimingError(f"conflicting physical pin_map for {name!r}")
        cells[name] = supplied

    def terminal_name(value: Any, net_name: Any) -> str:
        if not isinstance(value, str) or not value:
            raise TimingError(f"routed RC net {net_name!r} has an invalid terminal")
        prefix, separator, pin = value.rpartition("/")
        if not separator or not prefix or not pin:
            raise TimingError(f"routed RC net {net_name!r} terminal {value!r} is not a DEF terminal")
        if prefix == "PIN":
            if pin not in ports:
                raise TimingError(f"routed RC net {net_name!r} references unknown top-level port {pin!r}")
            return pin
        if prefix not in cells:
            raise TimingError(f"routed RC net {net_name!r} references unknown cell {prefix!r}")
        mapping = cells[prefix]
        declared = design_pins.get(prefix, set())
        # A v2 physical netlist uses I/ZN as its endpoint names; retain those
        # names.  A logical netlist with the same declared map uses a/out;
        # translate the physical spelling only in that case.
        if pin in declared:
            logical = pin
        elif mapping and mapping.get(pin) in declared:
            logical = mapping[pin]
        else:
            raise TimingError(
                f"routed RC net {net_name!r} terminal {value!r} has no declared physical.pin_map identity")
        return f"{prefix}.{logical}"

    result = deepcopy(parasitics)
    for record in result["nets"]:
        if not isinstance(record, dict):
            raise TimingError("routed RC alignment found a non-object net record")
        raw_terminals = record.get("terminals")
        if not isinstance(raw_terminals, dict):
            raise TimingError(f"routed RC net {record.get('name')!r} needs a terminals object")
        mapped = {}
        for terminal, node in raw_terminals.items():
            name = terminal_name(terminal, record.get("name"))
            if name in mapped:
                raise TimingError(
                    f"routed RC net {record.get('name')!r} terminals collide at {name!r}")
            mapped[name] = node
        record["terminals"] = mapped
    return result


__all__ = ["align_routed_rc_to_design"]
