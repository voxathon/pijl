"""Small LEF macro reader for physical sizing and signal pin directions."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Macro:
    name: str
    width_um: float = 0.0
    height_um: float = 0.0
    directions: dict[str, str] = field(default_factory=dict)
    uses: dict[str, str] = field(default_factory=dict)


def read_macros(path: str | Path) -> dict[str, Macro]:
    """Read macro outlines and pin directions, ignoring detailed geometry.

    LEF's nesting is simple enough for this focused reader, but END statements
    are matched to their PIN/MACRO name rather than to indentation.
    """
    macros: dict[str, Macro] = {}
    current: Macro | None = None
    pin: str | None = None
    property_definitions = False
    for number, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        text = raw.split("#", 1)[0].strip()
        if not text:
            continue
        words = text.rstrip(";").split()
        if words[0] == "PROPERTYDEFINITIONS":
            property_definitions = True
        elif words[0] == "END" and words[1:] == ["PROPERTYDEFINITIONS"]:
            property_definitions = False
        elif property_definitions:
            continue
        elif words[0] == "MACRO":
            if len(words) != 2:
                raise ValueError(f"LEF line {number}: malformed MACRO")
            current = Macro(words[1])
            macros[current.name] = current
        elif words[0] == "END" and len(words) > 1:
            if pin == words[1]:
                pin = None
            elif current is not None and current.name == words[1]:
                current = None
        elif current is None:
            continue
        elif words[0] == "SIZE" and len(words) == 4 and words[2] == "BY":
            current.width_um = float(words[1])
            current.height_um = float(words[3])
        elif words[0] == "PIN":
            pin = words[1]
        elif words[0] == "DIRECTION" and pin is not None:
            current.directions[pin] = words[1].upper()
        elif words[0] == "USE" and len(words) == 2 and pin is not None:
            current.uses[pin] = words[1].upper()
    return macros
