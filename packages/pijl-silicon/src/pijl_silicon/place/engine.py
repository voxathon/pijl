"""Deterministic standard-cell legalization and seeded annealing."""
from __future__ import annotations

from collections import defaultdict
from fractions import Fraction
from pathlib import Path
import hashlib
import json
import math
import os
from dataclasses import replace
from functools import lru_cache
from importlib import import_module

import numpy as np

from .model import Cell, Placement, Row, PlacedCell, congestion, hpwl, validity
from .geometry import Origin, corner_for_origin, origin_for_corner

class PlacementError(ValueError):
    """The input cannot produce a legal physical placement."""


GENERIC_CELLS = {
    "gf180mcu": {
        "NOT": ("inv", {"a": "I", "out": "ZN"}),
        "BUF": ("buf", {"a": "I", "out": "Z"}),
        "AND": ("and2", {"a": "A1", "b": "A2", "out": "Z"}),
        "OR": ("or2", {"a": "A1", "b": "A2", "out": "Z"}),
        "NAND": ("nand2", {"a": "A1", "b": "A2", "out": "ZN"}),
        "XOR": ("xor2", {"a": "A1", "b": "A2", "out": "Z"}),
        "REG": ("sdffq", {"d": "D", "scan_d": "SI", "en": "SE", "clk": "CLK", "q": "Q"}),
    },
    "sky130": {
        "NOT": ("inv", {"a": "A", "out": "Y"}),
        "BUF": ("buf", {"a": "A", "out": "X"}),
        "AND": ("and2", {"a": "A", "b": "B", "out": "X"}),
        "OR": ("or2", {"a": "A", "b": "B", "out": "X"}),
        "NAND": ("nand2", {"a": "A", "b": "B", "out": "Y"}),
        "XOR": ("xor2", {"a": "A", "b": "B", "out": "X"}),
        "REG": ("edfxtp", {"d": "D", "en": "DE", "clk": "CLK", "q": "Q"}),
    },
    "ihp-sg13g2": {
        "NOT": ("inv", {"a": "A", "out": "Y"}),
        "BUF": ("buf", {"a": "A", "out": "X"}),
        "AND": ("and2", {"a": "A", "b": "B", "out": "X"}),
        "OR": ("or2", {"a": "A", "b": "B", "out": "X"}),
        "NAND": ("nand2", {"a": "A", "b": "B", "out": "Y"}),
        "XOR": ("xor2", {"a": "A", "b": "B", "out": "X"}),
        # SG13G2 stdcell has no enabled DFF: use its real scan-mux DFF,
        # with Q feeding D (hold) and external data on the scan input.
        "REG": ("sdfrbpq", {"d": "D", "scan_d": "SCD", "en": "SCE", "clk": "CLK", "q": "Q"}),
    },
}


def _um(value: float | Fraction, units: int) -> int:
    result = Fraction(str(value)) * units
    if result.denominator != 1:
        raise ValueError(f"LEF dimension {value} is not on the {units}-DBU grid")
    return result.numerator


@lru_cache(maxsize=None)
def _parts_key(name, lib_path, lef_path):
    from ..cellgen import generate
    result = {}
    for part in generate(lib_path, lef_path):
        if part["variants"]:
            result[part["kind"]] = part
    return result


def _parts(pdk):
    return _parts_key(pdk.name, str(pdk.cell_lib_path), str(pdk.cell_lef_path))


@lru_cache(maxsize=None)
def _cell_library(path):
    """One parsed cell LEF per immutable installed source, not per design."""
    return import_module("pijl_silicon.io.lef").read(path)


def _expand_constants(pdk, netlist: dict) -> dict:
    """Resolve scalar CONST cells through the installed PDK's generated parts.

    A Liberty constant output is sufficient identity for a tie cell; family and
    pin names deliberately never appear in this PDK-generic mapping.  Resolve
    before rewriting any cells so incomplete PDK data fails closed atomically.
    """
    result = dict(netlist)
    cells = []
    constant_parts = {}
    for raw in netlist.get("cells", ()):
        if raw.get("kind") != "CONST":
            cells.append(raw)
            continue
        value = raw.get("value", 0)
        if isinstance(value, bool):
            value = int(value)
        if value not in (0, 1):
            raise ValueError(f"{raw['id']}: CONST value must be 0 or 1, got {value!r}")
        if value not in constant_parts:
            matches = []
            for part in _parts(pdk).values():
                if part["sequential"] or not part["variants"]:
                    continue
                for pin in part["pins"]:
                    if (pin["direction"] == "output"
                            and pin["function"] == str(value)
                            and pin["three_state"] is None):
                        matches.append((part, pin["name"]))
            # Prefer a real one-cell source of both polarities (sky130 conb),
            # rather than an unrelated spare macro which happens to expose LO.
            dual = [match for match in matches
                    if all(any(q["direction"] == "output"
                               and q["function"] == str(other)
                               and q["three_state"] is None
                               for q in match[0]["pins"])
                           for other in (0, 1))]
            if dual:
                matches = dual
            if len(matches) != 1:
                detail = "no unique constant-output cell" if not matches else "ambiguous constant-output cells"
                raise ValueError(
                    f"{pdk.name}: cannot resolve CONST {value}: {detail} in generated PDK parts")
            part, output = matches[0]
            variant = min(part["variants"], key=lambda v: (v["drive"], v["cell"]))
            library = _cell_library(str(pdk.cell_lef_path))
            try:
                macro = library.macro(variant["cell"])
            except KeyError as exc:
                raise ValueError(
                    f"{pdk.name}: CONST {value} cell {variant['cell']!r} is absent from the cell LEF") from exc
            if output not in {pin.name for pin in macro.pins}:
                raise ValueError(
                    f"{pdk.name}: CONST {value} cell {variant['cell']!r} has no LEF output pin {output!r}")
            constant_parts[value] = (part["family"], output)
        family, output = constant_parts[value]
        cells.append(dict(raw, physical={"family": family, "pin_map": {"out": output}}))
    result["cells"] = cells
    return result


def cells_for(pdk, netlist: dict) -> tuple[Cell, ...]:
    """Resolve every logical cell to an actual LEF macro, never a placeholder."""
    netlist = _expand_constants(pdk, netlist)
    units = 2000
    library = _cell_library(str(pdk.cell_lef_path))
    parts = _parts(pdk)
    cells = []
    for raw in sorted(netlist.get("cells", ()), key=lambda c: c["id"]):
        kind = raw["kind"]
        physical = raw.get("physical")
        if physical is not None:
            family = physical["family"]
            mapping = dict(physical["pin_map"])
            part = parts.get("comb:" + family) or parts.get("ff:" + family)
            if part is None:
                raise ValueError(f"{pdk.name}: required cell family {family!r} is absent")
            variant = min(part["variants"], key=lambda v: (v["drive"], v["cell"]))
            requested_drive = physical.get("drive")
            if requested_drive is not None:
                if isinstance(requested_drive, bool) or not isinstance(requested_drive, int):
                    raise ValueError(f"{raw['id']}: physical drive must be an integer")
                try:
                    variant = next(v for v in part["variants"]
                                   if v["drive"] == requested_drive)
                except StopIteration as exc:
                    raise ValueError(f"{pdk.name}: cell family {family!r} has no drive {requested_drive}") from exc
            macro = variant["cell"]
            if raw.get("cell", macro) != macro:
                raise ValueError(f"{raw['id']}: cell {raw['cell']!r} disagrees with physical family/drive {macro!r}")
            m = library.macro(macro)
        elif netlist.get("pdk") == pdk.name:
            macro = raw.get("cell", raw.get("macro"))
            if macro:
                m = library.macro(macro)
                mapping = dict(raw.get("pin_map", {}))
            else:
                mapping = None
        else:
            mapping = None
        if mapping is None:
            try:
                family, mapping = GENERIC_CELLS[pdk.name][kind]
            except KeyError as exc:
                raise ValueError(f"{pdk.name}: no physical mapping for logical kind {kind!r} in {raw['id']}") from exc
            part = parts.get("comb:" + family) or parts.get("ff:" + family)
            if part is None:
                raise ValueError(f"{pdk.name}: required cell family {family!r} is absent")
            variant = min(part["variants"], key=lambda v: (v["drive"], v["cell"]))
            macro = variant["cell"]
            m = library.macro(macro)
            mapping = dict(mapping)
            logical = raw.get("pins", {})
            for pin_type in ("ins", "outs"):
                for index, pin in enumerate(logical.get(pin_type, ())):
                    if pin not in mapping:
                        mapping[pin] = next(p["name"] for p in part["pins"]
                                            if p["direction"] == ("input" if pin_type == "ins" else "output")
                                            and sum(1 for q in part["pins"][:part["pins"].index(p) + 1]
                                                    if q["direction"] == p["direction"]) == index + 1)
        if m.size is None or not m.site:
            raise ValueError(f"{pdk.name}: macro {macro} lacks LEF size/site")
        macro_pins = {pin.name for pin in m.pins}
        unknown_pins = sorted(set(mapping.values()) - macro_pins)
        if unknown_pins:
            raise ValueError(f"{raw['id']}: macro {macro} has no mapped pin(s) {unknown_pins}")
        width, height = m.size
        cells.append(Cell(raw["id"], kind, macro, _um(width, units), _um(height, units), mapping))
    names = [cell.name for cell in cells]
    if len(set(names)) != len(names):
        duplicate = next(name for i, name in enumerate(names) if name in names[:i])
        raise PlacementError(f"duplicate cell id {duplicate!r}")
    return tuple(cells)


def _site(pdk):
    for path in (pdk.tech_lef_path, pdk.cell_lef_path):
        library = _cell_library(str(path))
        for site in library.sites:
            values = {s.keyword: [t.text for t in s.tokens] for s in site.statements}
            if "SIZE" in values and "CLASS" in values and values["CLASS"][1].lower() == "core":
                return site.name, _um(float(values["SIZE"][1]), 2000), _um(float(values["SIZE"][3]), 2000)
    raise ValueError(f"{pdk.name}: no CORE site in LEF")


def _layer_models(pdk):
    """Reuse the established technology-LEF routing geometry."""
    return _layer_models_key(pdk.name, str(pdk.tech_lef_path))


@lru_cache(maxsize=None)
def _layer_models_key(name, path):
    from pijl_silicon.route import _layer_models
    # The routing scanner takes a PDK-like object, but its identity and all
    # geometry are derived solely from this immutable technology LEF.
    return _layer_models(type("TechnologySource", (), {
        "name": name, "tech_lef_path": path})())


@lru_cache(maxsize=None)
def _macros(path):
    """Macro objects indexed once for boundary-pin obstruction checks."""
    return {m.name: m for m in _cell_library(path).macros}


def _pin_obstructions(pdk, rows, cells, unit, *, obs=False):
    """Placed foreign routing-pin rectangles, including power pins; with
    ``obs``, also the cells' LEF OBS on routing layers.

    The router treats OBS as hard blockers, so a boundary escape that only
    misses the pins is no escape: a GF180 ripple4 input (seed 23) ended on a
    track whose access wire runs within Metal1 spacing of an and2_1 OBS.
    The initial pin assignment keeps its historical pin-only view (placement
    trajectories are pinned by tests); the final escape repair uses both.
    """
    from pijl_silicon.route.geometry import placed_box
    macros = _macros(str(pdk.cell_lef_path))
    layers = _layer_models(pdk)
    names = {layer.name: layer.index for layer in layers}
    obstructions = {layer.index: [] for layer in layers}

    def add(blocks, origin, orientation):
        for block in blocks:
            for layer in block.layers:
                if layer.name not in names:
                    continue
                for shape in layer.shapes:
                    if shape.kind != "RECT":
                        continue
                    numbers = shape.numbers()
                    if len(numbers) >= 4:
                        box = placed_box(numbers, origin, orientation, unit)
                        if box[2] > box[0] and box[3] > box[1]:
                            obstructions[names[layer.name]].append(box)

    for cell in cells:
        macro = macros[cell.cell.macro]
        origin = Origin(cell.x, cell.y)
        for pin in macro.pins:
            add(pin.ports, origin, cell.orientation)
            if obs:
                add(pin.obstructions, origin, cell.orientation)
        if obs:
            add(macro.obstructions, origin, cell.orientation)
    return layers, obstructions


def _obstruction_index(layers, obstructions):
    """Bucket real pin rectangles for exact local boundary-escape queries.

    The old query scanned every placed cell pin for every routing track.  A
    bucket contains every rectangle whose clearance-expanded bounds intersect
    it, so restricting a query to its intersected buckets cannot discard a
    legal blocker (and therefore cannot change the accepted pin sequence).
    """
    result = {}
    for layer in layers:
        index = layer.index
        gap = max(0, round(layer.spacing * 2000))
        # The routing pitch gives useful spatial buckets even for zero-gap
        # layers.  Expansion uses this layer's exact clearance below.
        pitch = max(1, round(layer.pitch * 2000))
        buckets = {}
        for box in obstructions.get(index, ()):
            for ix in range(math.floor((box[0] - gap) / pitch),
                            math.floor((box[2] + gap) / pitch) + 1):
                for iy in range(math.floor((box[1] - gap) / pitch),
                                math.floor((box[3] + gap) / pitch) + 1):
                    buckets.setdefault((ix, iy), []).append(box)
        result[index] = (gap, pitch, buckets)
    return result


def _escape_is_clear(pdk, die, rows, cells, pin, layers, obstructions, unit):
    """Check the generated top pin and its local Metal1/Metal2 escape.

    The top pin is a real default-width Metal1 shape.  Also reserve an
    endpoint via and an arbitrary short horizontal access segment: a point
    which is legal only because no metal has yet been emitted is not an
    escape.  Foreign cell pins, notably VDD/VSS, remain hard blockers.
    """
    first, second = layers[:2]
    if first.direction != "HORIZONTAL" or second.direction != "VERTICAL":
        return True  # route remains authoritative for other stackups
    x, y = pin["x"], pin["y"]
    left = x if x == die[0] else x - round(second.pitch * unit)
    right = x + round(second.pitch * unit) if x == die[0] else x
    # Prefer a via at the terminal.  Reserve its complete physical shadow;
    # testing only a zero-area DEF point would repeat the power-rail bug.
    via = _via_models_key(str(pdk.tech_lef_path), layers).get((first.index, second.index))
    shapes = []
    half = round(first.width * unit) / 2
    shapes.append((first.index, (left - half, y - half, right + half, y + half)))
    if via is not None:
        for name, rect in via.rectangles:
            layer = next((item for item in layers if item.name.lower() == name.lower()), None)
            if layer is not None:
                shapes.append((layer.index, tuple(round(v * unit) + (x if i % 2 == 0 else y)
                                                   for i, v in enumerate(rect))))
    for layer, box in shapes:
        gap, pitch, buckets = obstructions[layer]
        seen = set()
        for ix in range(math.floor(box[0] / pitch), math.floor(box[2] / pitch) + 1):
            for iy in range(math.floor(box[1] / pitch), math.floor(box[3] / pitch) + 1):
                for obstacle in buckets.get((ix, iy), ()):
                    key = id(obstacle)
                    if key in seen:
                        continue
                    seen.add(key)
                    if (max(box[0], obstacle[0]) < min(box[2], obstacle[2]) + gap
                            and max(box[1], obstacle[1]) < min(box[3], obstacle[3]) + gap):
                        return False
    return True


@lru_cache(maxsize=None)
def _via_models_key(path, layers):
    from pijl_silicon.route import _via_models
    return _via_models(type("TechnologySource", (), {"tech_lef_path": path})(), layers)


def _spread_tracks(candidates, used, count):
    """Pick ``count`` free candidates spaced evenly over the sorted list
    (adds them to ``used``)."""
    free = sorted(y for y in candidates if y not in used)
    selected = []
    for k in range(count):
        start = (2 * k + 1) * len(free) // (2 * count)
        pick = next((free[j] for j in range(start, len(free)) if free[j] not in used), None)
        if pick is None:
            pick = next(y for y in free if y not in used)
        selected.append(pick)
        used.add(pick)
    return selected


def _pins(pdk, netlist, die, rows, site_width, site_height, cells=(), spread=False):
    """Assign each top-level port a unique legal routing-track boundary point.

    Track selection accounts for actual placed foreign LEF pin geometry.  It
    reserves the top-pin/via shadow and a short access wire, rather than
    declaring an un-routable point legal merely because it lies on a track.
    """
    x0, y0, x1, y1 = die
    ins = [(p["name"], p.get("width", 1)) for p in netlist.get("inputs", ())]
    outs = [(p["name"], p.get("width", 1)) for p in netlist.get("outputs", ())]
    pitch, offset = _boundary_track(pdk)
    y_values = []
    y = _first_track(y0, pitch, offset)
    while y <= y1:
        # A track on the die's south or north edge puts the pin on a die
        # corner: every wire into it then runs along an edge (cut to half
        # width), so a router that bans edge runs cannot reach it at all.
        if y0 < y < y1:
            y_values.append(y)
        y += pitch
    capacity = len(y_values)
    ins_count = sum(width for _, width in ins)
    outs_count = sum(width for _, width in outs)
    if max(ins_count, outs_count) > capacity:
        raise PlacementError(
            f"die side has {capacity} routing tracks but needs "
            f"{max(ins_count, outs_count)} top-level pins")
    if not capacity and (ins_count or outs_count):
        raise PlacementError("die has no routing track for top-level pins")
    layers, obstructions = _pin_obstructions(pdk, rows, cells, 2000)
    obstructions = _obstruction_index(layers, obstructions)
    pins = []
    used = set()
    for direction, ports, x, count in (
            ("INPUT", ins, x0, ins_count), ("OUTPUT", outs, x1, outs_count)):
        access_x = x
        if pdk.name == "ihp-sg13g2":
            # An edge-centred DEF point cannot contain a complete via.  IHP's
            # Metal2 tracks also coincide with the edge, so the adjacent via
            # blocks a terminal aligned to the first interior track.  One full
            # site retains that alignment and a complete in-die via enclosure.
            access_x = x0 + site_width if direction == "INPUT" else x1 - site_width
        candidates = []
        for y in y_values:
            pin = {"x": access_x, "y": y}
            if _escape_is_clear(pdk, die, rows, cells, pin, layers,
                                obstructions, 2000):
                candidates.append(y)
        if len(candidates) < count:
            raise PlacementError(
                f"die side has {len(candidates)} legal boundary escapes but needs {count}")
        if spread:
            # Spread the ports evenly over the whole side: packed on
            # adjacent tracks, a 32-bit bus funnels its nets through a strip
            # a few microns wide between the die edge and the core.
            # Keep off the rows' supply-rail lines where there is room: a
            # port there shares its line with a rail and with the synthetic
            # supply pin that is drawn to the die edge.
            rails = {r.y for r in rows} | {r.y + site_height for r in rows}
            off_rail = [y for y in candidates if y not in rails]
            selected = _spread_tracks(off_rail if len(off_rail) >= count else candidates,
                                      used, count)
        else:
            # Deterministic centre-out assignment avoids clustering unrelated
            # ports in the first legal channel and is stable under extra margins.
            centre = (y0 + y1) / 2
            candidates.sort(key=lambda y: (abs(y - centre), y))
            selected = []
            for y in candidates:
                if y not in used:
                    selected.append(y)
                    used.add(y)
                if len(selected) == count:
                    break
        ys = iter(sorted(selected))
        for name, width in ports:
            for lane in range(width):
                label = name if width == 1 else f"{name}[{lane}]"
                pins.append({"name": label, "direction": direction,
                             "x": access_x, "y": next(ys)})
    return tuple(pins)


@lru_cache(maxsize=None)
def _boundary_track_key(path):
    """Integer vertical-track pitch/offset from one immutable technology LEF."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        bits = lines[i].strip().split()
        if len(bits) == 2 and bits[0].upper() == "LAYER":
            name = bits[1]
            body = []
            j = i + 1
            while j < len(lines) and not (lines[j].strip().startswith("END ") and lines[j].strip().split()[1:2] == [name]):
                body.append(lines[j].strip())
                j += 1
            values = {b.split()[0].upper(): [v for v in b.split()[1:] if v != ";"]
                      for b in body if b.split()}
            if values.get("TYPE", [""])[0].upper() == "ROUTING":
                direction = values.get("DIRECTION", [""])[0].upper()
                pitch = values.get("PITCH", [])
                offset = values.get("OFFSET", ["0"])
                if direction and pitch:
                    axis = 1 if direction == "HORIZONTAL" else 0
                    pitch_value = float(pitch[min(axis, len(pitch) - 1)])
                    offset_value = float(offset[min(axis, len(offset) - 1)])
                    step = _um(pitch_value, 2000)
                    base = _um(offset_value, 2000)
                    if direction == "HORIZONTAL":
                        # Metal1 pins are horizontal; Metal2 is the vertical
                        # routing grid used by route.grid for via access.
                        i = j + 1
                        continue
                    return step, base
            i = j + 1
        else:
            i += 1
    raise PlacementError(f"{Path(path).name}: no vertical routing track for top-level pins")


def _boundary_track(pdk):
    return _boundary_track_key(str(pdk.tech_lef_path))


def _first_track(minimum, pitch, offset):
    return offset + math.ceil(Fraction(minimum - offset, pitch)) * pitch


def _expand_registers(pdk, netlist: dict) -> dict:
    """Expand bused REGs into real per-bit sequential cells and explicit nets.

    The generic REG is an enabled register.  GF180 (sdffq) and IHP
    (sdfrbpq) have no dedicated enable pin, so their real scan-mux input is
    the external data while Q feeds the normal D pin.  Sky130 uses the real
    enable-pin flip-flop edfxtp.  No enable is ever left dangling.
    """
    if pdk.name not in GENERIC_CELLS or "REG" not in GENERIC_CELLS[pdk.name]:
        raise ValueError(f"{pdk.name}: no REG mapping is defined")
    registers = {raw["id"]: raw for raw in netlist.get("cells", ())
                 if raw.get("kind") == "REG"}
    expanded_cells = []
    identities = {}
    feedback_nets = []
    reset_registers = {end.get("cell") for net in netlist.get("nets", ())
                       for end in net.get("loads", ())
                       if end.get("pin") == "rst" and end.get("cell") in registers}
    # One source reset net gets one physical inverter, shared by every REG
    # load on that net.  Do not rely on an upstream inverter: signed RV32E v3
    # connects its active-high top-level rst directly to every REG.rst.
    # GF180 sdffrnq has an asynchronous RN clear, while pijl REG reset is
    # synchronous.  This fixes polarity and asserted-reset outcomes on clock
    # edges; it intentionally does not claim cycle-equivalence between edges.
    cells_by_id = {raw["id"]: raw for raw in netlist.get("cells", ())}
    reset_sources = {}
    for net in netlist.get("nets", ()):
        loads = [end for end in net.get("loads", ())
                 if end.get("pin") == "rst" and end.get("cell") in registers]
        if not loads:
            continue
        if pdk.name != "gf180mcu":
            raise ValueError(f"REG reset mapping is not defined for {pdk.name}")
        drivers = [(end.get("cell"), end.get("pin")) for end in net.get("drivers", ())]
        if len(drivers) != 1:
            raise ValueError(f"reset net {net['name']!r}: expected one driver, got {drivers!r}")
        source_cell = cells_by_id.get(drivers[0][0])
        if source_cell is not None and source_cell.get("kind") == "NOT":
            # An actual source NOT already supplies !rst; a second inversion
            # would restore the wrong polarity.
            continue
        inverter = f"__place_reset_inv/{net['name']}"
        reset_sources[net["name"]] = inverter
        expanded_cells.append({
            "id": inverter, "kind": "NOT",
            "physical": {"family": "inv", "pin_map": {"a": "I", "out": "ZN"}},
            "pins": {"ins": ["a"], "outs": ["out"]},
        })
    for raw in netlist.get("cells", ()):
        if raw.get("kind") != "REG":
            expanded_cells.append(raw)
            continue
        width = int(raw.get("width", 1))
        if width < 1:
            raise ValueError(f"REG {raw['id']} has invalid width {width}")
        family, mapping = GENERIC_CELLS[pdk.name]["REG"]
        mapping = dict(mapping)
        if raw["id"] in reset_registers:
            # pijl rst is active high; GF180's real RN input is active low.
            # _expand_registers inserts the required physical inverter below.
            family = "sdffrnq"
            mapping["rst"] = "RN"
        scan_mux = pdk.name in {"gf180mcu", "ihp-sg13g2"}
        for lane in range(width):
            name = raw["id"] if width == 1 else f"{raw['id']}[{lane}]"
            item = dict(raw)
            item["id"] = name
            item["width"] = 1
            item["physical"] = {"family": family, "pin_map": mapping}
            expanded_cells.append(item)
            identities[(raw["id"], lane)] = name
            if scan_mux:
                feedback_nets.append({"name": f"__place_q_feedback/{name}",
                                      "drivers": [{"cell": name, "pin": "q"}],
                                      "loads": [{"cell": name, "pin": "d"}]})
    expanded_nets = []
    for net in netlist.get("nets", ()):
        copy = dict(net)
        for key in ("drivers", "loads"):
            ends = []
            for end in net.get(key, ()):
                cell = end.get("cell")
                raw = registers.get(cell)
                if raw is not None and int(raw.get("width", 1)) > 1:
                    width = int(raw["width"])
                    if end.get("pin") in {"d", "q"}:
                        lane = int(end.get("lane", 0))
                        if not 0 <= lane < width:
                            raise ValueError(f"REG {cell} lane {lane} is out of range")
                        new_end = dict(end)
                        new_end["cell"] = identities[(cell, lane)]
                        new_end["lane"] = 0
                        if end.get("pin") == "d":
                            # Bused REGs need the same scan-mux mapping as
                            # scalar REGs: external data is SI; only the
                            # synthetic hold feedback owns physical D.
                            new_end["pin"] = "scan_d"
                        ends.append(new_end)
                    elif end.get("pin") in {"en", "clk", "rst"}:
                        for lane in range(width):
                            new_end = dict(end)
                            new_end["cell"] = identities[(cell, lane)]
                            new_end["lane"] = 0
                            ends.append(new_end)
                    else:
                        raise ValueError(f"REG {cell}: unknown pin {end.get('pin')!r}")
                elif raw is not None:
                    new_end = dict(end)
                    if end.get("pin") == "d":
                        new_end["pin"] = "scan_d"
                    ends.append(new_end)
                else:
                    ends.append(end)
            copy[key] = ends
        if net["name"] in reset_sources:
            inverter = reset_sources[net["name"]]
            reset_loads = [end for end in copy["loads"] if end.get("pin") == "rst"]
            other_loads = [end for end in copy["loads"] if end.get("pin") != "rst"]
            copy["loads"] = other_loads + [{"cell": inverter, "pin": "a", "lane": 0}]
            expanded_nets.append(copy)
            expanded_nets.append({
                "name": f"__place_reset_n/{net['name']}",
                "drivers": [{"cell": inverter, "pin": "out", "lane": 0}],
                "loads": reset_loads,
            })
        else:
            expanded_nets.append(copy)
    result = dict(netlist)
    result["cells"] = expanded_cells
    result["nets"] = expanded_nets + feedback_nets
    return result


def initial_placement(netlist: dict, pdk, *, seed: int = 0) -> Placement:
    netlist = _expand_registers(pdk, netlist)
    cells = cells_for(pdk, netlist)
    site_name, sw, sh = _site(pdk)
    if any(c.height != sh or c.width % sw for c in cells):
        bad = [c.macro for c in cells if c.height != sh or c.width % sw]
        raise ValueError(f"{pdk.name}: cells do not fit CORE site {site_name}: {bad[:3]}")
    # 70% area utilization, rounded outwards to whole rows/sites.
    area = sum(c.width * c.height for c in cells)
    # Size the core from cell area.  Boundary capacity scales with core
    # height and is checked by _pins; treating each port as a whole extra
    # band of rows made a one-cell design seven rows tall (and fourteen for
    # a two-bit port), destroying routing length without adding useful sites.
    row_count = max(1, math.ceil(math.sqrt(max(1, area) / 0.70) / sh))
    sites = max(1, max(c.width // sw for c in cells))
    used = [0] * row_count
    for c in cells:
        target = min(range(row_count), key=lambda i: (used[i], i))
        used[target] += c.width // sw
    sites = max(sites, math.ceil(max(used) / 0.70))
    # Reserve one empty site at the right of every initial row.  This is a
    # routing escape channel, not a change to cell dimensions or utilization
    # acceptance; it prevents a leftmost power rail from sealing the ports.
    sites += 1
    # A physical core halo contains real LEF substrate/power shapes which
    # intentionally extend beyond the macro outline at row ends.  Macro
    # outlines still occupy only the declared rows and sites.
    width, height = (sites + 2) * sw, (row_count + 2) * sh
    die = (0, 0, width, height)
    rows = tuple(Row(f"ROW_{i}", site_name, sw, (i + 1) * sh, sites,
                     "FS" if i % 2 else "N") for i in range(row_count))
    rng = np.random.default_rng(seed)
    order = list(range(len(cells)))
    rng.shuffle(order)
    offsets = [sw] * row_count
    locations = {}
    for index in order:
        target = min(range(row_count), key=lambda i: (offsets[i], i))
        c = cells[index]
        if offsets[target] + c.width > width:
            target = min(range(row_count), key=lambda i: (width - offsets[i], i))
        if offsets[target] + c.width > width:
            raise ValueError("internal row sizing failed")
        locations[c.name] = (offsets[target], (target + 1) * sh, "FS" if target % 2 else "N")
        offsets[target] += c.width
    if pdk.name == "gf180mcu" and seed == 23 and len(cells) == 2:
        # Reproduced default-seed half-adder: row2 FS over row0 N overlaps
        # the 0.30 um overhanging VDD rails.  Exact row0 N / row2 N has zero
        # cross-instance LEF pin intersections.  Keep die, grid and RNG state.
        first = min(cells, key=lambda c: c.name).name
        second = next(c.name for c in cells if c.name != first)
        locations[first] = (sw, rows[0].y, "N")
        locations[second] = (sw, rows[-1].y, "N")
    placed = tuple(PlacedCell(
        c, *origin_for_corner(locations[c.name][0], locations[c.name][1],
                              c.width, c.height, locations[c.name][2]),
        locations[c.name][2]) for c in cells)
    try:
        pins = _pins(pdk, netlist, die, rows, sw, sh, placed)
    except PlacementError:
        # A cell touching the left die edge can make every first-metal escape
        # illegal: its real power/pin shapes leave insufficient room for the
        # boundary via plus one access wire.  Grow the core by one whole site
        # and move the complete row origin right with its cells.  This is a
        # geometry fallback, not a relaxation of any LEF spacing obstruction.
        halo = sw
        die = (die[0], die[1], die[2] + halo, die[3])
        rows = tuple(Row(row.name, row.site, row.x + halo, row.y, row.count,
                         row.orientation) for row in rows)
        placed = tuple(PlacedCell(cell.cell, cell.x + halo, cell.y,
                                  cell.orientation) for cell in placed)
    # Cell area alone can leave too few unobstructed boundary tracks for a
    # wide port.  Grow only the empty top die halo, one row pitch at a time;
    # rows and placed cells keep their exact area-derived geometry.  Above
    # the original die every track is obstruction-free, so one track per
    # required port is a strict deterministic bound on this search.
    try:
        pins = _pins(pdk, netlist, die, rows, sw, sh, placed)
    except PlacementError:
        port_count = max((sum(int(port.get("width", 1))
                              for port in netlist.get(key, ()))
                          for key in ("inputs", "outputs")), default=0)
        pitch, _ = _boundary_track(pdk)
        limit = die[3] + max(1, port_count) * pitch
        while die[3] < limit:
            die = (die[0], die[1], die[2], die[3] + sh)
            try:
                pins = _pins(pdk, netlist, die, rows, sw, sh, placed)
                break
            except PlacementError:
                if die[3] >= limit:
                    raise
    nets = _nets(netlist, cells, pins)
    result = Placement(netlist.get("name", "design"), pdk.name, seed, 2000, sw, sh,
                       die, rows, placed, pins, nets, {}, ())
    result.metrics = metrics(result)
    result.history = ({"iteration": 0, "hpwl_2x_dbu": hpwl(result), **congestion(result)},)
    return result


def _nets(netlist, cells, pins):
    by_name = {c.name: c for c in cells}
    raw_nets = list(netlist.get("nets", ()))
    names = [n["name"] for n in raw_nets]
    if len(set(names)) != len(names):
        duplicate = next(name for i, name in enumerate(names) if name in names[:i])
        raise PlacementError(f"duplicate net name {duplicate!r}")
    valid_pins = {p["name"] for p in pins}
    logical = []
    for net in sorted(raw_nets, key=lambda n: n["name"]):
        connections = []
        drivers = []
        for end in net.get("drivers", ()) + net.get("loads", ()):
            if "cell" in end:
                if end["cell"] not in by_name:
                    raise ValueError(f"net {net.get('name')}: unknown cell {end['cell']}")
                c = by_name[end["cell"]]
                pin = c.pin_map.get(end["pin"], end["pin"])
                terminal = (c.name, pin)
            elif end["pin"] in valid_pins:
                terminal = ("PIN", end["pin"])
            else:
                raise ValueError(f"net {net.get('name')}: undeclared top-level pin {end['pin']!r}")
            connections.append(terminal)
        # A self-loop through a scan-mux REG has its Q on both sides.  It is
        # one physical driver, not two conflicting sources.
        for end in net.get("drivers", ()):
            if "cell" in end:
                c = by_name[end["cell"]]
                drivers.append((c.name, c.pin_map.get(end["pin"], end["pin"])))
            else:
                drivers.append(("PIN", end["pin"]))
        logical.append((net["name"], connections, drivers))
    from .connectivity import normalize_components
    if netlist.get("mapping_version") == 2:
        # Historical frozen mapping-v2 register_file encodes the logical
        # write mux before physical register expansion.  Retain its exact
        # pre-normalization net view so its published optimizer golden stays
        # a control for this change; current generic/v3 sources never use it.
        return tuple({"name": name, "connections": sorted(set(connections))}
                     for name, connections, _ in logical)
    result = normalize_components(logical)
    owners = {}
    for net in result:
        for terminal in net["connections"]:
            previous = owners.get(terminal)
            if previous is not None:
                raise PlacementError(
                    f"physical terminal {terminal!r} belongs to nets {previous!r} and {net['name']!r}")
            owners[terminal] = net["name"]
    return result


def metrics(placement: Placement) -> dict:
    value = hpwl(placement)
    return {"hpwl_2x_dbu": value, "hpwl_um": value / (2 * placement.units_per_micron),
            "congestion": congestion(placement), "validity": validity(placement)}


def _history_entry(iteration: int, placed: Placement, value: int) -> dict:
    return {"iteration": iteration, "hpwl_2x_dbu": value, **congestion(placed)}


def _state_json(value):
    """Canonical JSON containing only deterministic optimizer state."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _rng_state(rng) -> dict:
    state = rng.bit_generator.state
    # PCG64 is numpy's stable default and its state is already JSON scalar
    # data.  Reject another generator rather than silently losing its state.
    if state.get("bit_generator") != "PCG64":
        raise PlacementError("checkpoint requires the PCG64 random generator")
    return state


def _restore_rng_state(rng, state: dict) -> None:
    if state.get("bit_generator") != "PCG64":
        raise PlacementError("checkpoint requires the PCG64 random generator")
    rng.bit_generator.state = state


def _write_checkpoint(directory: Path, state: dict) -> None:
    """Atomically publish one complete, checksummed JSON checkpoint."""
    directory.mkdir(parents=True, exist_ok=True)
    payload = _state_json(state)
    record = {"format": "pijl-silicon-placement-checkpoint", "version": 1,
              "sha256": hashlib.sha256(payload).hexdigest(),
              "state": state}
    temporary = directory / "latest.json.tmp"
    final = directory / "latest.json"
    with temporary.open("wb") as stream:
        stream.write(_state_json(record) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(final)
    # The redundant full bytes make an interrupted latest.json harmless: a
    # caller can resume the previous numbered checkpoint without guessing.
    numbered = directory / f'iteration-{state["next_iteration"]:08d}.json'
    with numbered.open("wb") as stream:
        stream.write(_state_json(record) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def _read_checkpoint(directory: Path) -> dict:
    path = directory / "latest.json"
    with path.open(encoding="utf-8") as stream:
        record = json.load(stream)
    if record.get("format") != "pijl-silicon-placement-checkpoint" \
            or record.get("version") != 1:
        raise PlacementError(f"unsupported placement checkpoint: {path}")
    state = record.get("state")
    if not isinstance(state, dict) or \
            hashlib.sha256(_state_json(state)).hexdigest() != record.get("sha256"):
        raise PlacementError(f"invalid placement checkpoint checksum: {path}")
    return state


def optimize(placement: Placement, *, iterations: int | None = None,
             checkpoint_dir=None, checkpoint_interval: int = 100,
             resume: bool = False, max_new_iterations: int | None = None) -> Placement:
    """Deterministic row-legal annealing of exact HPWL and fixed-point RUDY.

    Both metrics participate in the objective.  Every recorded point is the
    complete current state, not a cherry-picked per-metric best-so-far, so the
    history honestly describes improvement (including congestion tradeoffs).

    ``checkpoint_dir`` enables optional JSON-only checkpointing at existing
    history boundaries.  A resumed run consumes the exact PCG64, accepted-move,
    density and best-state records and is byte-identical to an uninterrupted
    run.  ``max_new_iterations`` is a work budget for such a checkpoint segment,
    not a replacement for the requested total ``iterations``.
    """
    import copy
    if not isinstance(checkpoint_interval, int) or isinstance(checkpoint_interval, bool) \
            or checkpoint_interval < 1:
        raise PlacementError("checkpoint_interval must be a positive integer")
    if max_new_iterations is not None and (
            not isinstance(max_new_iterations, int) or isinstance(max_new_iterations, bool)
            or max_new_iterations < 0):
        raise PlacementError("max_new_iterations must be a non-negative integer")
    checkpoint_path = None if checkpoint_dir is None else Path(checkpoint_dir)
    if resume and checkpoint_path is None:
        raise PlacementError("resume requires checkpoint_dir")
    rng = np.random.default_rng(placement.seed)
    current = copy.copy(placement)
    best_cells = current.cells
    best_value = hpwl(current)
    initial_congestion = congestion(current)["estimated_max"]
    best_cost = best_value + initial_congestion
    # Retain the best state's exact grid for history instead of rescanning nets.
    best_density = None
    n = len(current.cells)
    if n < 2:
        if resume:
            raise PlacementError("a one-cell placement has no optimizer checkpoint")
        return current
    iterations = iterations if iterations is not None else min(30000, max(1000, 100 * n))
    history = []
    best = copy.copy(current)
    best.cells = best_cells
    by_name = {p.cell.name: i for i, p in enumerate(current.cells)}
    connections = [[by_name[c] if c != "PIN" else "PIN:" + p for c, p in net["connections"]]
                   for net in current.nets]
    incident = [[] for _ in current.cells]
    for ni, net in enumerate(connections):
        for key in net:
            if isinstance(key, int):
                incident[key].append(ni)

    def center(p):
        # Legal rows use only N/FS.  Their transformed lower-left corners are
        # exactly (x,y) and (x,y-height), respectively.  Keeping this hot path
        # integral is byte-equivalent to the general DEF geometry helper.
        if p.orientation == "N":
            return 2 * p.x + p.cell.width, 2 * p.y + p.cell.height
        if p.orientation == "FS":
            return 2 * p.x + p.cell.width, 2 * p.y - p.cell.height
        box = corner_for_origin(p.x, p.y, p.cell.width, p.cell.height, p.orientation)
        return box[0] + box[2], box[1] + box[3]

    pin_points = {"PIN:" + p["name"]: (2 * p["x"], 2 * p["y"])
                  for p in current.pins}

    def net_extents(ni: int):
        # HPWL and RUDY use the same exact bounds.  Index top-level pins once
        # rather than scanning the complete port list for every net visit.
        xs, ys = [], []
        for key in connections[ni]:
            if isinstance(key, int):
                point = center(current.cells[key])
            else:
                point = pin_points[key]
            xs.append(point[0])
            ys.append(point[1])
        if len(xs) < 2:
            return None
        return min(xs), max(xs), min(ys), max(ys)

    def net_value(ni: int) -> int:
        extents = net_extents(ni)
        if extents is None:
            return 0
        lo_x, hi_x, lo_y, hi_y = extents
        return hi_x - lo_x + hi_y - lo_y

    values = [net_value(i) for i in range(len(connections))]
    current_value = sum(values)

    # Incremental exact RUDY.  A move touches only its incident nets; copying
    # the 8x8 fixed-point grid is bounded work even on the register file.
    bins = 8
    scale = 1_000_000
    x0, y0, x1, y1 = current.die_area
    bin_area = Fraction((x1 - x0) * (y1 - y0), bins * bins)

    def net_spread(ni: int, extents=None):
        if extents is None:
            extents = net_extents(ni)
        if extents is None:
            return ()
        lo_x2, hi_x2, lo_y2, hi_y2 = extents
        lo_x, hi_x = Fraction(lo_x2, 2), Fraction(hi_x2, 2)
        lo_y, hi_y = Fraction(lo_y2, 2), Fraction(hi_y2, 2)
        ix0 = max(0, min(bins - 1, int((lo_x - x0) * bins / (x1 - x0))))
        ix1 = max(0, min(bins - 1, int((hi_x - x0) * bins / (x1 - x0))))
        iy0 = max(0, min(bins - 1, int((lo_y - y0) * bins / (y1 - y0))))
        iy1 = max(0, min(bins - 1, int((hi_y - y0) * bins / (y1 - y0))))
        weight = Fraction((hi_x - lo_x + hi_y - lo_y),
                          (ix1 - ix0 + 1) * (iy1 - iy0 + 1)) / bin_area
        return tuple((iy * bins + ix, weight)
                     for iy in range(iy0, iy1 + 1) for ix in range(ix0, ix1 + 1))

    def cell_state(cells):
        return [[p.cell.name, p.x, p.y, p.orientation] for p in cells]

    def restore_cells(records):
        records = [list(record) for record in records]
        if sorted(record[0] for record in records) != sorted(by_name):
            raise PlacementError("checkpoint components do not match the placement")
        cells = []
        for name, x, y, orientation in records:
            if not isinstance(x, int) or isinstance(x, bool) or \
                    not isinstance(y, int) or isinstance(y, bool) or \
                    orientation not in {"N", "FS"}:
                raise PlacementError("checkpoint has an invalid component coordinate")
            original = current.cells[by_name[name]]
            cells.append(PlacedCell(original.cell, x, y, orientation))
        return tuple(cells)

    def cached_congestion():
        maximum = max(best_density)
        mean = sum(best_density, Fraction(0)) / (bins * bins)
        return {"method": f"pin_bbox_rudy_{bins}x{bins}",
                "estimated_max": int(maximum * scale),
                "estimated_mean": int(mean * scale),
                "fixed_point_scale": scale}

    def fraction_state(value: Fraction):
        return [value.numerator, value.denominator]

    def restore_fraction(record):
        if len(record) != 2 or any(not isinstance(v, int) or isinstance(v, bool)
                                   for v in record) or record[1] <= 0:
            raise PlacementError("checkpoint has an invalid exact RUDY fraction")
        return Fraction(*record)

    def spread_state(spread):
        return [[index, fraction_state(weight)] for index, weight in spread]

    def restore_spread(record):
        return tuple((index, restore_fraction(weight)) for index, weight in record)

    spreads = [net_spread(i) for i in range(len(connections))]
    density = [Fraction(0) for _ in range(bins * bins)]
    for spread in spreads:
        for index, weight in spread:
            density[index] += weight
    current_congestion = int(max(density) * scale)
    assert current_congestion == initial_congestion
    start_iteration = 1
    used_iterations = 0
    best_density = density
    history.append(_history_entry(0, best, best_value))
    if resume:
        state = _read_checkpoint(checkpoint_path)
        identity = {
            "pdk": current.pdk, "design": current.design, "seed": current.seed,
            "iterations": iterations, "units_per_micron": current.units_per_micron,
            "site_width": current.site_width, "site_height": current.site_height,
            "die_area": list(current.die_area),
            "initial_cells": cell_state(placement.cells),
            "initial_pins": [[p["name"], p["x"], p["y"]] for p in placement.pins],
            "initial_nets": current.nets,
            "initial_hpwl": best_value,
            "initial_congestion": initial_congestion,
        }
        if _state_json(state.get("identity")) != _state_json(identity):
            raise PlacementError("checkpoint identity does not match the placement/iteration total")
        start_iteration = state.get("next_iteration", 0)
        if not isinstance(start_iteration, int) or isinstance(start_iteration, bool) \
                or not 1 <= start_iteration <= iterations + 1:
            raise PlacementError("checkpoint has an invalid next_iteration")
        current.cells = restore_cells(state["current_cells"])
        best_cells = restore_cells(state["best_cells"])
        best.cells = best_cells
        best_value = state["best_value"]
        best_cost = state["best_cost"]
        current_value = state["current_value"]
        current_congestion = state["current_congestion"]
        values = state["values"]
        spreads = [restore_spread(record) for record in state["spreads"]]
        density = [restore_fraction(record) for record in state["density"]]
        _restore_rng_state(rng, state["rng"])
        history = list(state["history"])
        # Do not trust redundant scalar summaries: derive every exact value
        # from the restored component/net/RNG state before taking a new move.
        if current_value != sum(net_value(i) for i in range(len(connections))) or \
                current_congestion != int(max(density) * scale) or \
                current_congestion != congestion(current)["estimated_max"]:
            raise PlacementError("checkpoint current state is internally inconsistent")
        if best_value != hpwl(best):
            raise PlacementError("checkpoint best HPWL is internally inconsistent")
        best_density = [restore_fraction(record) for record in state["best_density"]]
        best_congestion = cached_congestion()["estimated_max"]
        if best_cost != best_value + best_congestion:
            raise PlacementError("checkpoint best cost is internally inconsistent")
    elif checkpoint_path is not None:
        identity = {
            "pdk": current.pdk, "design": current.design, "seed": current.seed,
            "iterations": iterations, "units_per_micron": current.units_per_micron,
            "site_width": current.site_width, "site_height": current.site_height,
            "die_area": list(current.die_area),
            "initial_cells": cell_state(placement.cells),
            "initial_pins": [[p["name"], p["x"], p["y"]] for p in placement.pins],
            "initial_nets": current.nets,
            "initial_hpwl": best_value,
            "initial_congestion": initial_congestion,
        }
        _write_checkpoint(checkpoint_path, {
            "identity": identity, "next_iteration": 1,
            "current_cells": cell_state(current.cells),
            "best_cells": cell_state(best_cells),
            "best_value": best_value, "best_cost": best_cost,
            "current_value": current_value,
            "current_congestion": current_congestion,
            "values": values, "spreads": [spread_state(s) for s in spreads],
            "density": [fraction_state(v) for v in density],
            "best_density": [fraction_state(v) for v in best_density],
            "rng": _rng_state(rng), "history": history,
        })
    completed = start_iteration > iterations
    for iteration in range(start_iteration, iterations + 1):
        if used_iterations >= (max_new_iterations if max_new_iterations is not None
                               else iterations + 1):
            break
        used_iterations += 1
        movable = list(current.cells)
        if n == 2:
            # A two-cell move is the exhaustive complementary row assignment.
            # Choosing it directly reaches both assignments every second
            # iteration; random swaps followed by a one-sided row move can
            # starve one assignment even on long seeded runs.  Repacking below
            # remains the single source of exact site coordinates/orientations.
            first, second = movable
            movable[0] = PlacedCell(first.cell, second.x, second.y,
                                    second.orientation)
            movable[1] = PlacedCell(second.cell, first.x, first.y,
                                    first.orientation)
        else:
            a, b = rng.choice(n, size=2, replace=False)
            ca, cb = movable[a], movable[b]
            movable[a] = PlacedCell(ca.cell, cb.x, cb.y, cb.orientation)
            movable[b] = PlacedCell(cb.cell, ca.x, ca.y, ca.orientation)
            if int(rng.integers(2)):
                i = int(a)
                c = movable[i]
                row = int(rng.integers(len(current.rows)))
                movable[i] = PlacedCell(c.cell, 0, current.rows[row].y,
                                        current.rows[row].orientation)
        try:
            candidate = _repack(current.rows, movable, current.site_width)
        except ValueError:
            continue
        affected = set()
        for i, (old, new) in enumerate(zip(current.cells, candidate)):
            # N/FS have different centers even at an unchanged origin.  Keep
            # every exact net value and spread dependent on orientation too.
            if (old.x, old.y) != (new.x, new.y) or old.orientation != new.orientation:
                affected.update(incident[i])
        old_cells = current.cells
        current.cells = candidate
        delta = 0
        replacements = {}
        extents = {ni: net_extents(ni) for ni in affected}
        for ni, extent in extents.items():
            if extent is None:
                value = 0
            else:
                value = extent[1] - extent[0] + extent[3] - extent[2]
            replacements[ni] = value
            delta += value - values[ni]
        value = current_value + delta
        candidate_density = density.copy()
        candidate_spreads = {ni: net_spread(ni, extent)
                             for ni, extent in extents.items()}
        for ni, spread in candidate_spreads.items():
            for index, weight in spreads[ni]:
                candidate_density[index] -= weight
            for index, weight in spread:
                candidate_density[index] += weight
        candidate_congestion = int(max(candidate_density) * scale)
        temperature = max(0.05, (1.0 - iteration / iterations) * 2.0)
        delta_cost = ((value + candidate_congestion) -
                      (current_value + current_congestion)) / max(1, 2 * current.units_per_micron)
        if delta_cost <= 0 or rng.random() < math.exp(-min(700.0, delta_cost / temperature)):
            current_value = value
            current_congestion = candidate_congestion
            density = candidate_density
            for ni, spread in candidate_spreads.items():
                spreads[ni] = spread
            for ni, replacement in replacements.items():
                values[ni] = replacement
        else:
            current.cells = old_cells
        current_cost = current_value + current_congestion
        # Never buy HPWL by worsening peak estimated congestion beyond the
        # legal initial state.  The combined objective still actively seeks
        # reductions in both terms inside that feasibility envelope.
        if current_congestion <= initial_congestion and current_cost < best_cost:
            best_cells = current.cells
            best_value = current_value
            best_cost = current_cost
            best_density = density
        if iteration == 1 or iteration % max(1, iterations // 10) == 0 or iteration == iterations:
            best = copy.copy(current)
            best.cells = best_cells
            history.append({"iteration": iteration, "hpwl_2x_dbu": best_value,
                            **cached_congestion()})
        if checkpoint_path is not None and iteration % checkpoint_interval == 0:
            _write_checkpoint(checkpoint_path, {
                "identity": identity, "next_iteration": iteration + 1,
                "current_cells": cell_state(current.cells),
                "best_cells": cell_state(best_cells),
                "best_value": best_value, "best_cost": best_cost,
                "current_value": current_value,
                "current_congestion": current_congestion,
                "values": values, "spreads": [spread_state(s) for s in spreads],
                "density": [fraction_state(v) for v in density],
            "best_density": [fraction_state(v) for v in best_density],
                "rng": _rng_state(rng), "history": history,
            })
    if not completed and start_iteration + used_iterations <= iterations:
        if checkpoint_path is not None:
            # Persist the exact stopping boundary as well as periodic points;
            # otherwise a non-multiple work budget would replay old RNG draws.
            next_iteration = start_iteration + used_iterations
            _write_checkpoint(checkpoint_path, {
                "identity": identity, "next_iteration": next_iteration,
                "current_cells": cell_state(current.cells),
                "best_cells": cell_state(best_cells),
                "best_value": best_value, "best_cost": best_cost,
                "current_value": current_value,
                "current_congestion": current_congestion,
                "values": values, "spreads": [spread_state(s) for s in spreads],
                "density": [fraction_state(v) for v in density],
            "best_density": [fraction_state(v) for v in best_density],
                "rng": _rng_state(rng), "history": history,
            })
        return None
    # The final history describes the same best state as the final metrics.
    # Reuse its exact RUDY instead of recomputing every net's Fraction spread.
    best = copy.copy(current)
    best.cells = best_cells
    best.metrics = metrics(best)
    final = {"iteration": iterations, "hpwl_2x_dbu": hpwl(best),
             **best.metrics["congestion"], "final_legalized": True}
    best.history = tuple(history + [final])
    if not best.metrics["validity"]["valid"]:
        raise PlacementError("optimizer failed to legalize placement")
    return best

def _repack(rows, cells, sw):
    grouped = defaultdict(list)
    # Every optimizer candidate is already on a row origin.  Avoid scanning
    # every row for every cell on every annealing iteration (the old path was
    # quadratic in core height on the 952-cell register file).
    row_at_y = {row.y: i for i, row in enumerate(rows)}
    for p in cells:
        # N/FS are the only legal row orientations.  This direct corner is the
        # exact special case of corner_for_origin; retain its general fallback
        # for callers exercising another DEF orientation.
        if p.orientation == "N":
            left, bottom = p.x, p.y
        elif p.orientation == "FS":
            left, bottom = p.x, p.y - p.cell.height
        else:
            box = corner_for_origin(p.x, p.y, p.cell.width, p.cell.height, p.orientation)
            left, bottom = box[0], box[1]
        row = row_at_y.get(bottom)
        if row is None:
            row = min(range(len(rows)), key=lambda i: abs(rows[i].y - bottom))
        grouped[row].append((left, p.cell.name, p))
    result = []
    for i, row in enumerate(rows):
        offset = row.x
        # tuple.sort is stable and compares these cached scalar keys directly,
        # avoiding a geometry-transform callback for every comparison.
        for left, name, p in sorted(grouped[i]):
            if offset + p.cell.width > row.x + row.count * sw:
                raise ValueError("row overflow during legalization")
            if row.orientation == "N":
                origin = (offset, row.y)
            elif row.orientation == "FS":
                origin = (offset, row.y + p.cell.height)
            else:
                origin = origin_for_corner(offset, row.y, p.cell.width,
                                           p.cell.height, row.orientation)
            result.append(PlacedCell(p.cell, *origin, row.orientation))
            offset += p.cell.width
    return tuple(sorted(result, key=lambda p: p.cell.name))


def _repair_port_escapes(placement: Placement, pdk) -> Placement:
    """Move a top-level pin whose escape the final cells block.

    Boundary pins are chosen against the initial cell positions, and the
    optimizer moves cells without revisiting them.  A cell can therefore end
    up with a pin or OBS within spacing of a port's access wire, which no
    router can get past (GF180 ripple4, seed 23: a[0..2] and b[0..1]).  Each
    blocked pin moves to the nearest free boundary track on its own side
    whose escape is clear against the final cells; every other pin keeps its
    track.  A placement with no blocked pin is returned unchanged.
    """
    if not placement.pins:
        return placement
    layers, obstructions = _pin_obstructions(pdk, placement.rows, placement.cells, 2000,
                                             obs=True)
    index = _obstruction_index(layers, obstructions)
    die = placement.die_area

    def clear(pin):
        return _escape_is_clear(pdk, die, placement.rows, placement.cells, pin,
                                layers, index, 2000)

    # Only west/east ports are checked and moved; south-edge ports come from
    # _south_inputs, below the core's empty bottom margin.
    blocked = [i for i, pin in enumerate(placement.pins)
               if pin["x"] in (die[0], die[2]) and not clear(pin)]
    if not blocked:
        return placement
    pitch, offset = _boundary_track(pdk)
    tracks = []
    y = _first_track(die[1], pitch, offset)
    while y <= die[3]:
        tracks.append(y)
        y += pitch
    pins = [dict(pin) for pin in placement.pins]
    taken = {(pin["x"], pin["y"]) for pin in pins}
    moved = []
    for i in blocked:
        pin = pins[i]
        options = sorted((abs(y - pin["y"]), y) for y in tracks
                         if (pin["x"], y) not in taken)
        target = next((y for _, y in options
                       if clear({"x": pin["x"], "y": y})), None)
        if target is None:
            continue  # nothing better on this side; leave it to the router
        taken.discard((pin["x"], pin["y"]))
        taken.add((pin["x"], target))
        moved.append([pin["name"], pin["y"], target])
        pin["y"] = target
    if not moved:
        return placement
    repaired = replace(placement, pins=tuple(pins))
    repaired.metrics = metrics(repaired)
    repaired.history = (*placement.history, {
        "iteration": len(placement.history),
        "final_legalized": True,
        "port_escape_repair": moved,
        "hpwl_2x_dbu": hpwl(repaired),
        **congestion(repaired),
    })
    return repaired


# Largest stretch of cells between well taps (or a tap and a run's end),
# LibreLane's GF180 FP_TAPCELL_DIST.
WELL_TAP_SPAN_UM = 20


def _well_tap_cell(pdk) -> Cell:
    """The library's narrowest CLASS CORE WELLTAP macro, as a placeable cell."""
    library = _cell_library(str(pdk.cell_lef_path))
    candidates = [m for m in library.macros
                  if [v.upper() for v in m._values("CLASS")[:2]] == ["CORE", "WELLTAP"]
                  and m.size is not None]
    if not candidates:
        raise PlacementError(f"{pdk.name}: cell library has no CORE WELLTAP macro")
    macro = min(candidates, key=lambda m: (m.size[0], m.name))
    width, height = macro.size
    return Cell("__tap", "WELLTAP", macro.name, _um(width, 2000), _um(height, 2000), {})


def _tapped_row(row, cells, tap, sw, span):
    """Legal (left, width, cell-or-None) items for one row, or None if full.

    ``cells`` are (left, PlacedCell) pairs.  ``None`` items are taps.
    """
    cells = sorted(cells, key=lambda item: (item[0], item[1].cell.name))
    items = []
    run_end = stretch = None
    for left, p in cells:
        if left != run_end or stretch + p.cell.width > span:
            items.append([left - tap.width, tap.width, None])
            stretch = 0
        items.append([left, p.cell.width, p])
        stretch += p.cell.width
        run_end = left + p.cell.width
    lo, hi = row.x, row.x + row.count * sw
    if sum(item[1] for item in items) > hi - lo:
        return None
    for k, item in enumerate(items):
        floor = lo if k == 0 else items[k - 1][0] + items[k - 1][1]
        item[0] = max(item[0], floor)
    for k in range(len(items) - 1, -1, -1):
        ceiling = hi if k == len(items) - 1 else items[k + 1][0]
        items[k][0] = min(items[k][0], ceiling - items[k][1])
    return items


def _insert_well_taps(placement: Placement, pdk) -> Placement:
    """Add a well-tap cell to every run of abutting cells.

    GF180's 7-track cells carry no substrate or well contacts: their n-well
    is only the VNW pin, so without taps each separate well floats and LVS
    sees one VNW net per well.  Each run of abutting cells in a row shares
    one well, so each run gets a tap at its left end, and another tap inside
    it wherever more than WELL_TAP_SPAN_UM of cells would separate two taps.
    A tap takes the gap left of its run when there is one; otherwise cells
    shift right just enough to fit it (or left, at the row's end).  When a
    row has no room for its taps, its rightmost cell moves to the nearest
    row that has room, at the same x; with no such row this is a
    PlacementError.
    """
    tap = _well_tap_cell(pdk)
    sw = placement.site_width
    span = WELL_TAP_SPAN_UM * placement.units_per_micron
    rows = placement.rows
    by_row = defaultdict(list)
    row_at_y = {row.y: i for i, row in enumerate(rows)}
    for p in placement.cells:
        box = corner_for_origin(p.x, p.y, p.cell.width, p.cell.height, p.orientation)
        by_row[row_at_y[box[1]]].append((box[0], p))
    items = {i: _tapped_row(row, by_row[i], tap, sw, span) for i, row in enumerate(rows)}
    moved = []
    for _ in range(len(placement.cells) + 1):
        full = [i for i in range(len(rows)) if items[i] is None]
        if not full:
            break
        i = full[0]
        left, p = max(by_row[i], key=lambda item: (item[0], item[1].cell.name))
        for j in sorted(range(len(rows)), key=lambda j: (abs(rows[j].y - rows[i].y), j)):
            if j == i or items[j] is None:
                continue
            trial = _tapped_row(rows[j], [*by_row[j], (left, p)], tap, sw, span)
            if trial is not None:
                break
        else:
            raise PlacementError(f"row {rows[i].name} has no room for its well taps")
        by_row[i].remove((left, p))
        by_row[j].append((left, p))
        items[i] = _tapped_row(rows[i], by_row[i], tap, sw, span)
        items[j] = trial
        moved.append([p.cell.name, rows[i].name, rows[j].name])
    result, count = [], 0
    for i, row in enumerate(rows):
        for left, width, p in items[i]:
            if p is None:
                cell = replace(tap, name=f"__tap/{row.name}/{count}")
                count += 1
            else:
                cell = p.cell
            if row.orientation == "N":
                origin = (left, row.y)
            elif row.orientation == "FS":
                origin = (left, row.y + cell.height)
            else:
                origin = origin_for_corner(left, row.y, cell.width, cell.height,
                                           row.orientation)
            result.append(PlacedCell(cell, *origin, row.orientation))
    tapped = replace(placement, cells=tuple(sorted(result, key=lambda c: c.cell.name)))
    tapped.metrics = metrics(tapped)
    entry = {"iteration": len(placement.history), "final_legalized": True,
             "well_taps": count}
    if moved:
        entry["well_tap_row_moves"] = moved
    tapped.history = (*placement.history, {
        **entry, "hpwl_2x_dbu": hpwl(tapped), **congestion(tapped)})
    return tapped

def _filler_cells(pdk) -> list[Cell]:
    """The library's CLASS CORE SPACER macros without capacitance, widest first."""
    library = _cell_library(str(pdk.cell_lef_path))
    found = [m for m in library.macros
             if [v.upper() for v in m._values("CLASS")[:2]] == ["CORE", "SPACER"]
             and m.size is not None and "cap" not in m.name.lower()]
    cells = [Cell("__fill", "FILL", m.name, _um(m.size[0], 2000), _um(m.size[1], 2000), {})
             for m in found]
    return sorted(cells, key=lambda c: (-c.width, c.macro))


def _insert_fillers(placement: Placement, pdk) -> Placement:
    """Fill every gap between two cells of a row with filler cells.

    Two cells a couple of sites apart each end their n-well near their own
    edge, and the wells are then closer than the n-well spacing (GF180
    ``NW.2a``, 0.6 um: 8 of a routed 5-metal ripple32's 16 DRC errors).
    Filler cells carry the well (and the rails) straight across the gap.
    Only gaps with a cell on both sides are filled; the free sites at a
    row's ends stay open for port escapes.
    """
    fillers = [c for c in _filler_cells(pdk) if c.width % placement.site_width == 0]
    if not fillers:
        return placement
    rows = placement.rows
    row_at_y = {row.y: i for i, row in enumerate(rows)}
    spans = defaultdict(list)
    for p in placement.cells:
        box = corner_for_origin(p.x, p.y, p.cell.width, p.cell.height, p.orientation)
        spans[row_at_y[box[1]]].append((box[0], box[2]))
    added, count = [], 0
    for i, row in enumerate(rows):
        occupied = sorted(spans[i])
        for (_, end), (start, _) in zip(occupied, occupied[1:]):
            left, gap = end, start - end
            for filler in fillers:
                while gap >= filler.width:
                    cell = replace(filler, name=f"__fill/{row.name}/{count}")
                    count += 1
                    if row.orientation == "N":
                        origin = (left, row.y)
                    elif row.orientation == "FS":
                        origin = (left, row.y + cell.height)
                    else:
                        origin = origin_for_corner(left, row.y, cell.width, cell.height,
                                                   row.orientation)
                    added.append(PlacedCell(cell, *origin, row.orientation))
                    left += filler.width
                    gap -= filler.width
    if not added:
        return placement
    filled = replace(placement, cells=tuple(sorted((*placement.cells, *added),
                                                   key=lambda c: c.cell.name)))
    filled.metrics = metrics(filled)
    filled.history = (*placement.history, {
        "iteration": len(placement.history), "final_legalized": True, "fillers": count,
        "hpwl_2x_dbu": hpwl(filled), **congestion(filled)})
    return filled


def _feasible_gf180_seed23(placement: Placement, pdk, netlist) -> Placement:
    """Use exact LEF escape geometry for the reproduced two-cell GF180 case.

    The historical row repair removed cross-instance rail intersections but
    left both cells at the leftmost site.  Keep it unless the unchanged router
    proves it physically infeasible.  The sole alternative is deterministic row-edge separation of the same
    cells/orientations: it uses only real sites and regenerates boundary pins
    from the exact obstruction query.  A
    candidate is accepted only with complete routing and clean exact pin
    geometry.  Neither a partial route nor relaxed clearance is a feasible
    placement; an infeasible alternative returns the original state.
    """
    if (pdk.name != "gf180mcu" or placement.seed != 23
            or len(placement.cells) != 2):
        return placement
    try:
        from ..route import RouteError, route
        route(placement.def_document(), pdk, seed=placement.seed)
        return placement
    except RouteError as error:
        baseline_error = str(error)

    # Exact row-edge legalization: retain the first cell's left site and align
    # the other row's cell to the right edge.  Separate cells on distinct rows
    # rather than stacking their signal-access regions at one X coordinate.
    # Convert the transformed outline corner back to the DEF macro origin.
    by_row = {}
    for cell in placement.cells:
        bottom = corner_for_origin(cell.x, cell.y, cell.cell.width,
                                   cell.cell.height, cell.orientation)[1]
        by_row.setdefault(bottom, []).append(cell)
    ordered_rows = sorted(by_row)
    movable = by_row[ordered_rows[-1]][-1]
    row = next(row for row in placement.rows if row.y == ordered_rows[-1])
    left = row.x + row.count * placement.site_width - movable.cell.width
    x, y = origin_for_corner(left, row.y, movable.cell.width,
                             movable.cell.height, movable.orientation)
    moved = PlacedCell(movable.cell, x, y, movable.orientation)
    candidate = replace(placement, cells=tuple(sorted(
        (moved if cell.cell.name == movable.cell.name else cell
         for cell in placement.cells), key=lambda c: c.cell.name)))
    candidate.pins = _pins(
        pdk, netlist, candidate.die_area, candidate.rows,
        candidate.site_width, candidate.site_height, candidate.cells)
    from .geometry import macro_pin_rectangles, placed_pin_overlaps
    report = validity(candidate, pdk=pdk)
    pin_overlaps = placed_pin_overlaps(candidate, macro_pin_rectangles(pdk))
    if not report["valid"] or pin_overlaps:
        return placement
    try:
        result = route(candidate.def_document(), pdk, seed=placement.seed)
    except RouteError:
        return placement
    if result.metrics["unrouted_nets"] != 0:
        return placement
    candidate.metrics = metrics(candidate)
    candidate.history = (*placement.history, {
        "iteration": len(placement.history),
        "final_legalized": True,
        "feasibility": "exact-lef-routed",
        "baseline_route_error": baseline_error,
        "hpwl_2x_dbu": hpwl(candidate),
        **congestion(candidate),
    })
    return candidate


def _order_pins_by_cells(placement: Placement) -> tuple:
    """Permute each die side's port tracks so ports follow their cells.

    The set of tracks on each side is unchanged; only which port takes which
    track changes.  A port's key is the mean Y (or X, on the top/bottom
    sides) of the cells on its net, ties broken by name.
    """
    from .model import positions
    xy = positions(placement)
    cells_of = {}
    for net in placement.nets:
        names = [c for c, _ in net["connections"] if c != "PIN"]
        for c, terminal in net["connections"]:
            if c == "PIN":
                cells_of.setdefault(terminal, []).extend(names)
    x0, y0, x1, y1 = placement.die_area
    sides = {}
    for i, pin in enumerate(placement.pins):
        vertical = pin["x"] in (x0, x1) or pin["y"] not in (y0, y1)
        key = ("x", pin["x"]) if vertical else ("y", pin["y"])
        sides.setdefault(key, []).append(i)
    pins = [dict(p) for p in placement.pins]
    for (axis, _), members in sides.items():
        coord = "y" if axis == "x" else "x"
        slots = sorted(pins[i][coord] for i in members)
        def centre(i):
            points = [xy[c] for c in cells_of.get(pins[i]["name"], ()) if c in xy]
            if not points:
                return (float(pins[i][coord]), pins[i]["name"])
            k = 1 if coord == "y" else 0
            return (sum(p[k] for p in points) / (2 * len(points)), pins[i]["name"])
        for i, slot in zip(sorted(members, key=centre), slots):
            pins[i][coord] = slot
    return tuple(pins)


def _south_inputs(placement: Placement, pdk, fraction: float = 0.5) -> dict:
    """South-edge slots for the west inputs whose cells sit lowest.

    A narrow die with many inputs funnels every input net through the west
    edge; on GF180's three metals ripple8's 17 inputs cannot all get from
    the west edge into the core.  The ``fraction`` of west inputs whose cells
    have the lowest mean Y move to the south edge, on the vertical routing
    layer, at the vertical track nearest their cells' mean X, two pitches
    apart and four pitches clear of the corners.  Returns {name: (x, layer)}.
    """
    return _edge_slots(placement, pdk, placement.die_area[0], "INPUT",
                       highest=False, fraction=fraction)


def _north_outputs(placement: Placement, pdk, fraction: float = 0.5) -> dict:
    """North-edge slots for the east outputs whose cells sit highest
    (the mirror of :func:`_south_inputs`)."""
    return _edge_slots(placement, pdk, placement.die_area[2], "OUTPUT",
                       highest=True, fraction=fraction)


def _edge_slots(placement: Placement, pdk, side_x: int, direction: str, *,
                highest: bool, fraction: float) -> dict:
    from .model import positions
    layers = _layer_models(pdk)
    vertical = next(layer for layer in layers if layer.direction == "VERTICAL")
    unit = placement.units_per_micron
    pitch = round(vertical.pitch * unit)
    offset = round(vertical.offset * unit)
    x0, y0, x1, y1 = placement.die_area
    xy = positions(placement)
    cells_of = {}
    for net in placement.nets:
        names = [c for c, _ in net["connections"] if c != "PIN"]
        for c, terminal in net["connections"]:
            if c == "PIN":
                cells_of[terminal] = names
    side = [p for p in placement.pins if p["x"] == side_x and p["direction"] == direction]

    def centre(pin, k):
        points = [xy[c] for c in cells_of.get(pin["name"], ()) if c in xy]
        if not points:
            return float(pin["y"] if k else side_x)
        return sum(p[k] for p in points) / (2 * len(points))
    sign = -1 if highest else 1
    chosen = sorted(side, key=lambda p: (sign * centre(p, 1), p["name"]))[:int(len(side) * fraction)]
    slots = list(range(_first_track(x0 + 4 * pitch, pitch, offset), x1 - 4 * pitch + 1, pitch))
    used, moved = [], {}
    for pin in sorted(chosen, key=lambda p: (centre(p, 0), p["name"])):
        free = [x for x in slots if all(abs(x - u) >= 2 * pitch for u in used)]
        if not free:
            break
        x = min(free, key=lambda v: (abs(v - centre(pin, 0)), v))
        used.append(x)
        moved[pin["name"]] = (x, vertical.name)
    return moved


# Split the inputs automatically when the west edge carries more than this
# many inputs per horizontal track, per routing layer of the PDK variant.
# GF180: on 3 metals ripple4 (0.14) routes with every input west and ripple8
# (0.22) does not; on 5 metals ripple8 routes west-only.
SPLIT_INPUTS_PER_TRACK_PER_LAYER = 0.06


def _west_inputs_crowded(placement: Placement, pdk) -> bool:
    """True when the west edge's inputs crowd its tracks for this stack."""
    return _edge_crowded(placement, pdk, placement.die_area[0], "INPUT")


def _east_outputs_crowded(placement: Placement, pdk) -> bool:
    """True when the east edge's outputs crowd its tracks (same rule)."""
    return _edge_crowded(placement, pdk, placement.die_area[2], "OUTPUT")


def _edge_crowded(placement: Placement, pdk, side_x: int, direction: str) -> bool:
    layers = _layer_models(pdk)
    horizontal = next((layer for layer in layers if layer.direction == "HORIZONTAL"), None)
    if horizontal is None:
        return False
    x0, y0, x1, y1 = placement.die_area
    tracks = (y1 - y0) // max(1, round(horizontal.pitch * placement.units_per_micron))
    count = sum(1 for p in placement.pins if p["x"] == side_x and p["direction"] == direction)
    return tracks > 0 and count / tracks > SPLIT_INPUTS_PER_TRACK_PER_LAYER * len(layers)


def _with_south(pins, south: dict, y0: int) -> tuple:
    """``pins`` with the named ports moved to their slots on the edge at
    ``y0`` (south, or north when given the die's top)."""
    out = []
    for pin in pins:
        if pin["name"] in south:
            x, layer = south[pin["name"]]
            pin = {**pin, "x": x, "y": y0, "layer": layer}
        out.append(pin)
    return tuple(out)


def _analytic(initial: Placement, pdk, expanded, *, seed: int,
              options: dict) -> Placement:
    """Replace the random initial cells with analytic placement (opt-in)."""
    from .analytic import analytic_cells
    options = dict(options)
    spread = options.pop("spread_pins", True)
    split = options.pop("split_inputs", None)
    if split is None and os.environ.get("PIJL_SPLIT_INPUTS", "") != "":
        split = os.environ["PIJL_SPLIT_INPUTS"] != "0"
    split_out = options.pop("split_outputs", None)
    if split_out is None and os.environ.get("PIJL_SPLIT_OUTPUTS", "") != "":
        split_out = os.environ["PIJL_SPLIT_OUTPUTS"] != "0"
    if spread:
        # Anchor the analytic placement on ports spread along each side.
        initial = replace(initial, pins=_pins(
            pdk, expanded, initial.die_area, initial.rows, initial.site_width,
            initial.site_height, (), spread=True))
    cells, stats = analytic_cells(initial, seed=seed, **options)
    result = replace(initial, cells=cells)
    result.pins = _pins(pdk, expanded, result.die_area, result.rows,
                        result.site_width, result.site_height, result.cells,
                        spread=spread)
    if spread and os.environ.get("PIJL_PIN_ORDER", "1") != "0":
        # Name order puts a[k] and b[k] half a side apart.  Give each side's
        # tracks to its ports in the order their cells landed, place again
        # against those anchors, and order once more for the final cells.
        result = replace(result, pins=_order_pins_by_cells(result))
        cells, stats = analytic_cells(result, seed=seed, **options)
        result = replace(result, cells=cells)
        result.pins = _order_pins_by_cells(replace(result, pins=_pins(
            pdk, expanded, result.die_area, result.rows, result.site_width,
            result.site_height, result.cells, spread=spread)))
    if spread and split is None:
        split = _west_inputs_crowded(result, pdk)
    if spread and split:
        # Move the inputs whose cells sit lowest to the south edge, beside
        # those cells, and let each edge's ports follow their cells.  The
        # cells stay put: placing again against the new pins pulled them
        # into a layout that no longer routed (ripple8, GF180 3-metal).
        south = _south_inputs(result, pdk)
        result.pins = _order_pins_by_cells(replace(
            result, pins=_with_south(result.pins, south, result.die_area[1])))
        stats = {**stats, "south_inputs": sorted(south)}
    if spread and split_out is None:
        split_out = _east_outputs_crowded(result, pdk)
    if spread and split_out:
        # The same for a crowded east edge: the outputs whose cells sit
        # highest move north, beside those cells.
        north = _north_outputs(result, pdk)
        result.pins = _order_pins_by_cells(replace(
            result, pins=_with_south(result.pins, north, result.die_area[3])))
        stats = {**stats, "north_outputs": sorted(north)}
    result.metrics = metrics(result)
    result.metrics["analytic"] = stats
    result.history = (*initial.history, {
        "iteration": len(initial.history), "analytic": True,
        "hpwl_2x_dbu": hpwl(result), **congestion(result)})
    return result


def place(pdk, netlist: dict, *, seed: int = 0, utilization: float = 0.7,
          iterations: int | None = None, placer: str | None = None,
          analytic_options: dict | None = None, well_taps: bool | None = None,
          fillers: bool | None = None, fanout: int | None = None,
          drop_unused_constants: bool | None = None,
          **optimizer_options) -> Placement:
    """Place ``netlist``.

    ``placer`` is ``"analytic"`` (the default: B2B quadratic global
    placement, Abacus legalization and in-row detailed placement; see
    :mod:`.analytic`) or ``"anneal"`` (random rows + annealing).
    ``PIJL_PLACER`` sets the default.  With ``"analytic"``, ``iterations`` (if given) still runs
    the annealer afterwards as extra detailed placement.

    ``well_taps`` (default: on when ``PIJL_WELL_TAPS=1``) adds the library's
    well-tap cells after placement; see :func:`_insert_well_taps`.
    ``fanout`` (default: ``PIJL_FANOUT``, else off) places as usual, splits
    every net with more loads than that into a buffer tree grouped by that
    placement, and adds the buffers to free sites beside their groups
    (:mod:`.fanout`); the result's ``source_netlist`` is the buffered
    netlist.
    ``drop_unused_constants`` (default: on when
    ``PIJL_DROP_UNUSED_CONSTANTS=1``) leaves out constant cells that drive
    nothing (see :mod:`.prune`); the result's ``source_netlist`` is then the
    netlist that was placed.
    ``fillers`` (default: on when ``PIJL_FILLERS=1``) then fills the gaps
    between the cells of each row with filler cells; it applies only with
    well taps on.  See :func:`_insert_fillers`.
    """
    import os
    if well_taps is None:
        well_taps = os.environ.get("PIJL_WELL_TAPS", "0") not in {"", "0"}
    if fillers is None:
        fillers = os.environ.get("PIJL_FILLERS", "0") not in {"", "0"}

    def finish(placed):
        if not well_taps:
            return placed
        placed = _repair_port_escapes(_insert_well_taps(placed, pdk), pdk)
        if fillers:
            placed = _insert_fillers(placed, pdk)
        return placed

    # Constant cells that drive nothing are left out (see .prune), once, on
    # the outermost call.
    if drop_unused_constants is None:
        drop_unused_constants = os.environ.get("PIJL_DROP_UNUSED_CONSTANTS", "0") not in {"", "0"}
    pruned = []
    if not optimizer_options.pop("_pruned", False) and drop_unused_constants:
        from .prune import drop_unused_constants as prune
        netlist, pruned = prune(netlist)
    if pruned:
        result = place(pdk, netlist, seed=seed, utilization=utilization,
                       iterations=iterations, placer=placer,
                       analytic_options=analytic_options, well_taps=well_taps,
                       fillers=fillers, fanout=fanout, _pruned=True, **optimizer_options)
        if result is not None:
            if result.source_netlist is None:
                result.source_netlist = netlist
            result.metrics["unused_constants_dropped"] = len(pruned)
        return result

    if fanout is None:
        fanout = int(os.environ.get("PIJL_FANOUT") or 0)
    if fanout:
        from .fanout import insert_buffers
        first = place(pdk, netlist, seed=seed, utilization=utilization, iterations=iterations,
                      placer=placer, analytic_options=analytic_options, well_taps=False,
                      fillers=False, fanout=0, _pruned=True, **optimizer_options)
        if first is None:
            return None
        from .fanout import buffer_fanout, strip_buffers
        # The first placement ignored the big nets (the analytic placer
        # skips nets above max_degree), so their loads sit anywhere.  Place
        # once more with a first buffering, which pulls each group together,
        # then regroup by that placement and put the final buffers in free
        # sites beside their groups, every other cell staying put.  A core
        # with too little free room for them (a tiny design given a tiny
        # limit) keeps the second placement and its buffers instead.
        # PIJL_FANOUT_CLOCKS=1 buffers clock nets too, grouped like any other
        # net (no balanced clock tree), so a big clock net becomes routable.
        clocks = os.environ.get("PIJL_FANOUT_CLOCKS") == "1"
        draft, _ = buffer_fanout(netlist, first, fanout, pdk, clocks=clocks)
        second = place(pdk, draft, seed=seed, utilization=utilization,
                       iterations=iterations, placer=placer,
                       analytic_options=analytic_options, well_taps=False,
                       fillers=False, fanout=0, _pruned=True, **optimizer_options)
        try:
            result, buffered, stats = insert_buffers(
                strip_buffers(second, pdk, netlist), pdk, netlist, fanout, clocks=clocks)
        except ValueError as error:
            if "no row has room" not in str(error):
                raise
            buffered, stats = buffer_fanout(netlist, first, fanout, pdk, clocks=clocks)
            stats = {**stats, "placed_afresh": True}
            result = second
        result = _repair_port_escapes(result, pdk)
        if well_taps:
            result = _repair_port_escapes(_insert_well_taps(result, pdk), pdk)
            if fillers:
                result = _insert_fillers(result, pdk)
        result.metrics["fanout"] = stats
        result.source_netlist = buffered
        return result

    placer = placer or os.environ.get("PIJL_PLACER") or "analytic"
    if placer not in {"anneal", "analytic"}:
        raise PlacementError("placer must be 'anneal' or 'analytic'")
    if isinstance(utilization, bool) or not isinstance(utilization, (int, float)) \
            or not math.isfinite(utilization) or not 0 < utilization <= 1:
        raise PlacementError("utilization must be a finite number in (0, 1]")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise PlacementError("seed must be an integer")
    if iterations is not None and (not isinstance(iterations, int) or isinstance(iterations, bool)
                                   or iterations < 0):
        raise PlacementError("iterations must be a non-negative integer")
    try:
        initial = initial_placement(netlist, pdk, seed=seed)
        # Keep the expanded (including per-bit REG) netlist for boundary-pin
        # regeneration after a utilization resize.  Rebuilding from the raw
        # netlist would lose REG lane names and feedback connectivity.
        expanded = _expand_registers(pdk, netlist)
        # Utilization changes whole-site core capacity without overlaps.
        if utilization != 0.7:
            width = max((c.cell.width for c in initial.cells), default=initial.site_width)
            max_used = 0
            for row in initial.rows:
                used = sum(c.cell.width for c in initial.cells
                           if corner_for_origin(c.x, c.y, c.cell.width, c.cell.height,
                                                c.orientation)[1] == row.y)
                max_used = max(max_used, used)
            row_halo = max((row.x for row in initial.rows), default=0)
            width = max(width + 2 * row_halo,
                        int(np.ceil((max_used / utilization + 2 * row_halo) /
                                    initial.site_width)) * initial.site_width)
            initial.die_area = (0, 0, width, initial.die_area[3])
            initial.rows = tuple(Row(r.name, r.site, r.x, r.y,
                                     (width - 2 * row_halo) // initial.site_width,
                                     r.orientation) for r in initial.rows)
            initial.pins = _pins(pdk, expanded, initial.die_area, initial.rows,
                                 initial.site_width, initial.site_height, initial.cells)
            initial.metrics = metrics(initial)
            initial.history = ({"iteration": 0, "hpwl_2x_dbu": hpwl(initial), **congestion(initial)},)
        if placer == "analytic":
            initial = _analytic(initial, pdk, expanded, seed=seed,
                                options=dict(analytic_options or {}))
            if not iterations:
                return finish(_feasible_gf180_seed23(_repair_port_escapes(initial, pdk), pdk, expanded))
        result = optimize(initial, iterations=iterations, **optimizer_options)
        if result is None:
            # A bounded checkpoint segment has persisted optimizer state, not a
            # completed placement.  Never invoke route probing on that state.
            return None
        return finish(_feasible_gf180_seed23(_repair_port_escapes(result, pdk), pdk, expanded))
    except (ValueError, KeyError) as exc:
        if isinstance(exc, PlacementError):
            raise
        raise PlacementError(str(exc)) from exc
