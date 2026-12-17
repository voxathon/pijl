"""Generic pijl gates represented as cartoon parts.

Cartoons retain their pijl logic and pin names but deliberately have no drive
variants, physical dimensions, or real delay.  They are a separate inventory
from generated PDK cells; renderers can show them as ghosts and STA can flag
paths through them without inventing a Liberty timing model.
"""
from __future__ import annotations

from .model import CellPart, Pin


def generic_cartoon_parts() -> tuple[CellPart, ...]:
    """Return the seven logic parts in pijl's built-in ``parts/templates/gates``.

    The expressions use the same two-state truth table as pijl.  pijl's
    four-state X/Z behavior remains the engine's responsibility, not Liberty's.
    """
    functions = {
        "AND": ("a&b", None),
        "BUF": ("a", None),
        "NAND": ("!(a&b)", None),
        "NOT": ("!a", None),
        "OR": ("a|b", None),
        "TRI": ("a", "en"),
        "XOR": ("a^b", None),
    }
    inputs = {name: ("a", "en") if name == "TRI" else ("a",) if name in ("BUF", "NOT") else ("a", "b")
              for name in functions}
    result = []
    for family in sorted(functions):
        function, enable = functions[family]
        pins = tuple(Pin(name, "input") for name in inputs[family]) + (
            Pin("out", "output", function, enable),
        )
        part = CellPart(
            family=family, kind=f"cartoon:{family}", library="pijl-generic",
            sequential=False, memory=None, state_table=None, pins=pins, variants=(),
        )
        result.append(part)
    return tuple(result)


def generic_cartoon_dicts() -> list[dict]:
    parts = []
    for part in generic_cartoon_parts():
        data = part.to_dict()
        data.update(cartoon=True, real_delay=False)
        parts.append(data)
    return parts
