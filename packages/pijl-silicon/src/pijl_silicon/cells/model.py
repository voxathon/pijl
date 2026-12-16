"""Portable, deterministic cells-as-parts model."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any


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
    return base[len(cell_prefix):] if cell_prefix and base.startswith(cell_prefix) else base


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
            state=tuple(s.strip() for s in group.name.split(",") if s.strip()),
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
            state=tuple(s.strip() for s in group.name.split(",") if s.strip()),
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


def build_parts(library_name: str, cells: list[Any], macros: dict[str, Any]) -> list[CellPart]:
    """Collapse Liberty cells by family and attach LEF sizes per drive variant.

    Every Liberty cell in the family must have matching pins and memory data;
    otherwise it is a generator error instead of a silently merged part.
    """
    prefix = _library_prefix([cell.name for cell in cells])
    families: dict[str, list[tuple[Any, int, str]]] = {}
    for cell in cells:
        if _DRIVE.match(cell.name) is None or _is_physical_only(cell):
            # Fillers, taps, endcaps and other physical-only cells have no
            # logic part, but remain available through the PDK LEF/GDS data.
            continue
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
        drives: set[int] = set()
        variants: list[DriveVariant] = []
        for cell, drive, _base in entries:
            if drive in drives:
                raise ValueError(f"{library_name}/{family}: duplicate drive {drive}")
            drives.add(drive)
            if _pin_models(cell) != reference_pins or _memory(cell) != reference_memory:
                raise ValueError(
                    f"{library_name}/{family}: drive {drive} differs in pins or memory from drive {entries[0][1]}"
                )
            macro = macros.get(cell.name)
            if macro is None:
                raise ValueError(f"{library_name}/{family}: no LEF macro for {cell.name}")
            variants.append(DriveVariant(drive, cell.name, macro.width_um, macro.height_um))
        variants.sort(key=lambda v: v.drive)
        memory = reference_memory
        kind = "latch" if memory and memory.kind == "latch" else "ff" if memory else f"comb:{family}"
        # Sequential families must have state; keep the name stable.
        if memory:
            kind = f"{memory.kind}:{family}"
        parts.append(CellPart(
            family=family,
            kind=kind,
            library=library_name,
            sequential=memory is not None,
            memory=memory,
            pins=reference_pins,
            variants=tuple(variants),
        ))
    return parts
