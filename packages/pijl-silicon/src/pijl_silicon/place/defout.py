"""Canonical placed DEF generated from the Stage-2 model."""
from __future__ import annotations

from importlib import import_module

_defio = import_module("pijl_silicon.io.def")
dump_document = _defio.dumps
parse = _defio.parse


def _quoted(text: str) -> str:
    # Existing component/net names are slash-delimited unquoted DEF names.
    if any(c in text for c in ' \t\r\n";()'):
        raise ValueError(f"unsupported DEF identifier: {text!r}")
    return text


def text(placement) -> str:
    x0, y0, x1, y1 = placement.die_area
    lines = [
        "VERSION 5.8 ;", 'DIVIDERCHAR "/" ;', 'BUSBITCHARS "[]" ;',
        f"DESIGN {_quoted(placement.design)} ;",
        f"UNITS DISTANCE MICRONS {placement.units_per_micron} ;",
        f"DIEAREA ( {x0} {y0} ) ( {x1} {y1} ) ;", "",
    ]
    for row in placement.rows:
        lines.append(f"ROW {row.name} {row.site} {row.x} {row.y} {row.orientation} "
                     f"DO {row.count} BY 1 STEP {placement.site_width} 0 ;")
    lines.extend(("", f"COMPONENTS {len(placement.cells)} ;"))
    for p in placement.cells:
        lines.append(f"- {_quoted(p.cell.name)} {_quoted(p.cell.macro)} + PLACED "
                     f"( {p.x} {p.y} ) {p.orientation} ;")
    lines.extend(("END COMPONENTS", "", f"PINS {len(placement.pins)} ;"))
    layer = {"gf180mcu": "Metal1", "sky130": "met1", "ihp-sg13g2": "Metal1"}[placement.pdk]
    for pin in placement.pins:
        pin = dict(pin)
        matches = [net["name"] for net in placement.nets
                   if any(cell == "PIN" and name == pin["name"]
                          for cell, name in net["connections"])]
        if len(matches) != 1:
            raise ValueError(f"top pin {pin['name']!r} must belong to exactly one net")
        pin["net"] = matches[0]
        x, y = pin["x"], pin["y"]
        lines.extend((f"- {_quoted(pin['name'])} + NET {_quoted(pin['net'])} "
                      f"+ DIRECTION {pin['direction']} + USE SIGNAL ;",
                      f"  + LAYER {pin.get('layer', layer)} ( 0 0 ) ( 1 1 ) ;",
                      f"  + PLACED ( {x} {y} ) N ;"))
    lines.extend(("END PINS", "", f"NETS {len(placement.nets)} ;"))
    for net in placement.nets:
        lines.append(f"- {_quoted(net['name'])}")
        for cell, pin in net["connections"]:
            lines.append(f"  ( {_quoted(cell)} {_quoted(pin)} )")
        lines[-1] += " ;"
    lines.extend(("END NETS", "", "END DESIGN", ""))
    return "\n".join(lines)


def document(placement):
    """Return the established lossless DEFDocument, ready for routing."""
    return parse(text(placement))


def dumps(placement) -> str:
    # Generate canonical DEF once. Parsing and re-dumping normalizes net
    # continuations but is deterministic and exercises the established model.
    return dump_document(document(placement))


def write(placement, path) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(dumps(placement))
