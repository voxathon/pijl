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


def _source_supply_pins(design, process=None, physical_macros=None):
    """Read pg_pin/LEF USE declarations; never classify by a net-name guess.

    A generic logical design has no installed PDK identity of its own.  Its
    producer must supply the placement PDK explicitly; otherwise no pin is
    classified as supply and an extracted rail remains an unknown terminal.
    """
    from ..pdk import load
    from ..pdk.cache import read_lef
    from .model import load_for_pdk
    try:
        if process is None:
            family = design.get("pdk", "gf180mcu")
            if family == "generic":
                return {}
            process = load(family)
        library = load_for_pdk(process)
        macros = {m.name: m for m in read_lef(process.cell_lef_path).macros}
    except (OSError, KeyError):
        return {}
    result = {}
    for cell in design.get("cells", ()):
        kind = cell.get("kind")
        explicit_macro = (physical_macros or {}).get(cell["id"])
        if explicit_macro is not None:
            kind = explicit_macro
        try:
            names = set(library.cell(kind).pg_pins)
        except TimingError:
            if explicit_macro is not None:
                raise
            names = set()
        macro = macros.get(kind)
        if macro is not None:
            names.update(pin.name for pin in macro.pins if pin.use in {"POWER", "GROUND"})
        result[cell["id"]] = names
    return result


def align_routed_rc_to_design(
    parasitics: Any,
    design: dict[str, Any] | str | os.PathLike[str],
    physical_pin_maps: dict[str, Any] | None = None,
    physical_macros: dict[str, str] | None = None,
    pdk: Any = None,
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
    for name, macro in (physical_macros or {}).items():
        if name not in cells:
            raise TimingError(f"physical macro map references unknown cell {name!r}")
        if not isinstance(macro, str) or not macro:
            raise TimingError(f"{name}: physical macro must be a nonempty string")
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
    supply_pins = _source_supply_pins(design, pdk, physical_macros)
    excluded = set()
    kept = []
    for record in result["nets"]:
        if not isinstance(record, dict):
            raise TimingError("routed RC alignment found a non-object net record")
        raw_terminals = record.get("terminals")
        if not isinstance(raw_terminals, dict):
            raise TimingError(f"routed RC net {record.get('name')!r} needs a terminals object")
        def is_supply(terminal):
            if not isinstance(terminal, str):
                return False
            prefix, separator, pin = terminal.rpartition("/")
            if not separator:
                return False
            # An extracted top-level rail is represented by a synthetic PIN
            # even though logical netlists deliberately omit supply ports.
            if prefix == "PIN":
                return pin in set().union(*supply_pins.values(), set())
            if prefix not in cells:
                return False
            return pin in supply_pins.get(prefix, set()) or cells[prefix].get(pin) in supply_pins.get(prefix, set())
        # Extraction emits complete rail trees although logical netlists omit
        # rails.  Drop only records whose every terminal is source-declared
        # POWER/GROUND; mixed or unknown signal records still fail below.
        if raw_terminals and all(is_supply(t) for t in raw_terminals):
            excluded.add(record.get("name"))
            continue
        mapped = {}
        for terminal, node in raw_terminals.items():
            name = terminal_name(terminal, record.get("name"))
            if name in mapped:
                raise TimingError(
                    f"routed RC net {record.get('name')!r} terminals collide at {name!r}")
            mapped[name] = node
        record["terminals"] = mapped
        kept.append(record)
    result["nets"] = kept
    if excluded:
        # Keep every source capacitor byte-for-byte, including rail-to-rail
        # records.  The RC reader uses this declared supply-tree ledger to
        # apply only endpoints which survive in the logical timing graph.
        # Rewriting endpoints to null or dropping rail-to-rail records would
        # make the report's source count disagree with actual extraction.
        result["alignment"] = {"excluded_supply_nets": sorted(excluded)}
    return result


__all__ = ["align_routed_rc_to_design"]
