"""Portable, deterministic cells-as-parts model."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from .boolean import parse_expression
from .statetable import StateTable, parse_statetable


@dataclass(frozen=True)
class Pin:
    name: str
    direction: str
    function: str | None = None
    three_state: str | None = None


@dataclass(frozen=True)
class Memory:
    kind: str  # "ff" or "latch"
    state: tuple[str, ...]
    clocked_on: str | None
    next_state: str | None
    enable: str | None
    data_in: str | None
    clear: str | None
    preset: str | None
    clear_preset_var1: str | None = None
    clear_preset_var2: str | None = None


@dataclass(frozen=True)
class DriveVariant:
    drive: int
    cell: str
    width_um: float
    height_um: float


@dataclass(frozen=True)
class CellPart:
    """One library cell family, with a DriveVariant for each drive strength."""

    family: str
    kind: str
    library: str
    sequential: bool
    memory: Memory | None
    state_table: StateTable | None
    pins: tuple[Pin, ...]
    variants: tuple[DriveVariant, ...]

    @property
    def inputs(self) -> tuple[str, ...]:
        return tuple(p.name for p in self.pins if p.direction == "input")

    @property
    def outputs(self) -> tuple[str, ...]:
        return tuple(p.name for p in self.pins if p.direction == "output")

    @property
    def inouts(self) -> tuple[str, ...]:
        return tuple(p.name for p in self.pins if p.direction == "inout")

    @property
    def drives(self) -> tuple[int, ...]:
        return tuple(v.drive for v in self.variants)

    def variant(self, drive: int) -> DriveVariant:
        for variant in self.variants:
            if variant.drive == drive:
                return variant
        raise KeyError((self.kind, drive))

    def to_dict(self) -> dict[str, Any]:
        return {
            "family": self.family,
            "kind": self.kind,
            "library": self.library,
            "sequential": self.sequential,
            "memory": None if self.memory is None else {
                "kind": self.memory.kind,
                "state": list(self.memory.state),
                "clocked_on": self.memory.clocked_on,
                "next_state": self.memory.next_state,
                "enable": self.memory.enable,
                "data_in": self.memory.data_in,
                "clear": self.memory.clear,
                "preset": self.memory.preset,
                "clear_preset_var1": self.memory.clear_preset_var1,
                "clear_preset_var2": self.memory.clear_preset_var2,
            },
            "state_table": None if self.state_table is None else self.state_table.to_dict(),
            "pins": [
                {
                    "name": p.name,
                    "direction": p.direction,
                    "function": p.function,
                    "three_state": p.three_state,
                }
                for p in self.pins
            ],
            "variants": [
                {
                    "drive": v.drive,
                    "cell": v.cell,
                    "width_um": v.width_um,
                    "height_um": v.height_um,
                }
                for v in self.variants
            ],
        }


_DRIVE = re.compile(r"^(?P<base>.+)_(?P<drive>\d+)$")


def split_drive(name: str) -> tuple[str, int]:
    """Turn ``prefix__nand2_4`` into (``prefix__nand2``, 4)."""
    match = _DRIVE.match(name)
    if not match:
        raise ValueError(f"cell name has no trailing drive index: {name!r}")
    return match.group("base"), int(match.group("drive"))

def _is_physical_only(cell: Any) -> bool:
    if _memory(cell) is not None:
        return False
    if any(p.function is not None for p in _pin_models(cell)):
        return False
    group = _cell_group(cell)
    # Some integration clock-gate/latch models use statetable rather than
    # ff/latch groups. Keep those logic cells; fillers/diodes/decaps do not.
    return group.first("statetable") is None and group.get("cell_footprint") != "dlclkp"


def _library_prefix(cell_names: list[str]) -> str:
    """Return the common prefix ending in ``__`` (if present)."""
    if cell_names and "__" in cell_names[0]:
        return cell_names[0].split("__", 1)[0] + "__"
    return ""


def _family_name(cell_prefix: str, base: str) -> str:
    if cell_prefix and base.startswith(cell_prefix):
        return base[len(cell_prefix):]
    # IHP cell names conventionally start with ``sg13g2_`` but have no ``__``
    # vendor/library separator. Strip that conventional prefix once.
    if library_prefix := re.match(r"^(sg13g2_)(?=[A-Za-z])", base):
        return base[len(library_prefix.group(1)):]
    return base


def _state_names(text: str) -> tuple[str, ...]:
    names = tuple(name.strip().strip(chr(34)).strip("'") for name in text.split(",") if name.strip())
    if not names or any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) for name in names):
        raise ValueError(f"invalid sequential state names: {text!r}")
    return names


def _cell_group(cell: Any) -> Any:
    return cell if hasattr(cell, "find") else cell.group


def _pin_models(cell: Any) -> tuple[Pin, ...]:
    pins: list[Pin] = []
    for group in _cell_group(cell).find("pin"):
        direction = (group.get("direction") or "inout").lower()
        pins.append(Pin(group.name, direction, group.get("function"), group.get("three_state")))
    return tuple(sorted(pins, key=lambda p: (p.direction, p.name)))

def _memory(cell: Any) -> Memory | None:
    group = _cell_group(cell).first("ff")
    if group is not None:
        return Memory(
            kind="ff",
            state=_state_names(group.name),
            clocked_on=group.get("clocked_on"),
            next_state=group.get("next_state"),
            enable=None,
            data_in=None,
            clear=group.get("clear"),
            preset=group.get("preset"),
            clear_preset_var1=group.get("clear_preset_var1"),
            clear_preset_var2=group.get("clear_preset_var2"),
        )
    group = _cell_group(cell).first("latch")
    if group is not None:
        return Memory(
            kind="latch",
            state=_state_names(group.name),
            clocked_on=None,
            next_state=None,
            enable=group.get("enable"),
            data_in=group.get("data_in"),
            clear=group.get("clear"),
            preset=group.get("preset"),
            clear_preset_var1=group.get("clear_preset_var1"),
            clear_preset_var2=group.get("clear_preset_var2"),
        )
    return None


def _state_table(cell: Any) -> StateTable | None:
    group = _cell_group(cell).first("statetable")
    if group is None:
        return None
    table = group.get("table")
    if table is None:
        raise ValueError(f"{cell.name}: statetable has no table attribute")
    try:
        return parse_statetable(group.name, table)
    except ValueError as error:
        raise ValueError(f"{cell.name}: invalid statetable: {error}") from None



def _validate_logic(cell: Any, memory: Memory | None, state_table: StateTable | None) -> None:
    """Reject malformed expressions and references to undeclared signals."""
    known = {pin.name for pin in _pin_models(cell)}
    if memory:
        known.update(memory.state)
    if state_table:
        if memory is not None:
            raise ValueError(f"{cell.name}: both ff/latch and statetable are present")
        known.update(state_table.state)
        if not set(state_table.inputs) <= known:
            raise ValueError(f"{cell.name}: statetable has undeclared input names")
    expressions = []
    for group in _cell_group(cell).find("pin"):
        if group.get("direction") == "internal":
            continue
        for name in ("function", "three_state"):
            text = group.get(name)
            if text is not None:
                expressions.append((f"pin({group.name}).{name}", text))
    if memory:
        for name in ("clocked_on", "next_state", "enable", "data_in", "clear", "preset"):
            text = getattr(memory, name)
            if text is not None:
                expressions.append((f"{memory.kind}.{name}", text))
    for where, text in expressions:
        try:
            expression = parse_expression(text)
        except ValueError as error:
            raise ValueError(f"{cell.name}: invalid {where} expression {text!r}: {error}") from None
        unknown = expression.names() - known
        if unknown:
            raise ValueError(f"{cell.name}: {where} references undeclared {sorted(unknown)}")


def build_parts(library_name: str, cells: list[Any], macros: dict[str, Any]) -> list[CellPart]:
    """Collapse Liberty cells by family and attach LEF sizes per drive variant.

    Every Liberty cell in the family must have matching pins and memory data;
    otherwise it is a generator error instead of a silently merged part.
    """
    prefix = _library_prefix([cell.name for cell in cells])
    families: dict[str, list[tuple[Any, int, str]]] = {}
    for cell in cells:
        if _is_physical_only(cell):
            # Fillers, taps, endcaps and other physical-only cells have no
            # logic part, but remain available through the PDK LEF/GDS data.
            # Constant and hold cells do have Liberty behavior and are not
            # physical-only merely because their names have no drive suffix.
            continue
        if _DRIVE.match(cell.name) is None:
            # Liberty tiehi/tielo/spare/hold cells are conventionally named
            # without a strength. Represent their sole implementation as
            # drive 1, preserving the one-family/variants API.
            base, drive = cell.name, 1
        else:
            base, drive = split_drive(cell.name)
        family = _family_name(prefix, base)
        families.setdefault(family, []).append((cell, drive, base))

    parts: list[CellPart] = []
    for family in sorted(families):
        entries = families[family]
        entries.sort(key=lambda e: e[1])
        reference = entries[0][0]
        reference_pins = _pin_models(reference)
        reference_memory = _memory(reference)
        reference_state_table = _state_table(reference)
        _validate_logic(reference, reference_memory, reference_state_table)
        drives: set[int] = set()
        variants: list[DriveVariant] = []
        for cell, drive, _base in entries:
            if drive in drives:
                raise ValueError(f"{library_name}/{family}: duplicate drive {drive}")
            drives.add(drive)
            _validate_logic(cell, _memory(cell), _state_table(cell))
            if (_pin_models(cell) != reference_pins or _memory(cell) != reference_memory
                    or _state_table(cell) != reference_state_table):
                raise ValueError(
                    f"{library_name}/{family}: drive {drive} differs in pins, memory or state table from drive {entries[0][1]}"
                )
            macro = macros.get(cell.name)
            if macro is None:
                raise ValueError(f"{library_name}/{family}: no LEF macro for {cell.name}")
            directions = getattr(macro, "directions", {})
            uses = getattr(macro, "uses", {})
            if directions:
                signal_directions = {name: direction.lower() for name, direction in directions.items()
                                     if uses.get(name, "SIGNAL") not in ("POWER", "GROUND")}
                liberty_directions = {p.name: p.direction for p in _pin_models(cell)
                                      if p.direction in ("input", "output", "inout")}
                if signal_directions != liberty_directions:
                    raise ValueError(f"{library_name}/{family}/{cell.name}: LEF and Liberty signal pins differ")
            variants.append(DriveVariant(drive, cell.name, macro.width_um, macro.height_um))
        variants.sort(key=lambda v: v.drive)
        memory = reference_memory
        kind = ("latch" if memory and memory.kind == "latch" else "ff" if memory
                else "statetable" if reference_state_table else f"comb:{family}")
        # Sequential families must have state; keep the name stable.
        if memory:
            kind = f"{memory.kind}:{family}"
        elif reference_state_table:
            kind = f"statetable:{family}"
        parts.append(CellPart(
            family=family,
            kind=kind,
            library=library_name,
            sequential=memory is not None or reference_state_table is not None,
            memory=memory,
            state_table=reference_state_table,
            pins=reference_pins,
            variants=tuple(variants),
        ))
    return parts
