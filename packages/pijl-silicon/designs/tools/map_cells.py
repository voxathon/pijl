#!/usr/bin/env python3
"""Append deterministic, real standard-cell versions of the generic ladder.

``generic.json`` remains the immutable logical reference.  A mapped v2 export
has the same top-level ports and one scalar cell per generic cell.  Its ``kind``
is the exact Liberty/LEF macro, so STA consumes it directly.  Internal cell
endpoints are the exact Liberty pins.  ``physical.pin_map`` records the logical
source names; this also lets placement use the same mapping without guessing.

The first release handles combinational cells only.  Generic REG cells need an
explicit sequential mapping (including enable semantics), not a cosmetic pin
rename, and are deliberately rejected until that mapping is separately checked.

Run from packages/pijl-silicon:

    PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy \
      python designs/tools/map_cells.py --pdk gf180mcu --write --design inverter
    PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy \
      python designs/tools/map_cells.py --pdk gf180mcu --check

Both write and check modes require byte identity for an existing artifact.  A
conflicting existing artifact is never overwritten.  Validation checks every
Liberty/LEF cell and pin, and exhaustively compares each mapped cell's Liberty
functions with the corresponding generic Boolean cell.
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path

from pijl_silicon.cells.boolean import parse_expression
from pijl_silicon.cells.liberty import load as load_liberty
from pijl_silicon.cells.model import split_drive
from pijl_silicon.io import lef
from pijl_silicon.pdk import load as load_pdk

ROOT = Path(__file__).resolve().parents[1]
FORMAT = "pijl-silicon-cell-netlist"
VERSION = 1
LOGICAL = {
    "NOT": (("a",), ("out",), "!a"),
    "BUF": (("a",), ("out",), "a"),
    "AND": (("a", "b"), ("out",), "a&b"),
    "OR": (("a", "b"), ("out",), "a|b"),
    "NAND": (("a", "b"), ("out",), "!(a&b)"),
    "XOR": (("a", "b"), ("out",), "a^b"),
}


def mapping_for(pdk_name: str, kind: str) -> dict[str, str]:
    """Import the live placement map; this tool must not fork that mapping."""
    from pijl_silicon.place.engine import GENERIC_CELLS
    try:
        family, pin_map = GENERIC_CELLS[pdk_name][kind]
    except KeyError as exc:
        raise ValueError(f"{pdk_name}: no reviewed mapping for {kind}") from exc
    if kind == "REG":
        raise ValueError("REG mapping requires separately validated sequential expansion")
    return {"family": family, "pin_map": dict(pin_map)}


def mapped(generic: dict, pdk_name: str) -> dict:
    """Return a new document; never mutate the source object or artifact."""
    if generic.get("format") != FORMAT or generic.get("version") != VERSION:
        raise ValueError("unsupported generic cell-netlist schema")
    if generic.get("pdk") != "generic":
        raise ValueError("only generic.json is an input to this mapper")
    pdk = load_pdk(pdk_name)
    _, liberty_cells = load_liberty(pdk.cell_lib_path)
    cells_by_name = {cell.name: cell for cell in liberty_cells}
    library = lef.read(pdk.cell_lef_path)
    # The placement part index parses Liberty once, not once per instance.
    from pijl_silicon.place.engine import _parts
    parts = _parts(pdk)
    cells = []
    logical_to_physical = {}
    for raw in generic.get("cells", ()):
        kind = raw.get("kind")
        if kind not in LOGICAL:
            raise ValueError(f"{raw.get('id')}: unsupported logical kind {kind!r}")
        physical = mapping_for(pdk_name, kind)
        pins = raw.get("pins", {})
        ins, outs, _ = LOGICAL[kind]
        if tuple(pins.get("ins", ())) != ins or tuple(pins.get("outs", ())) != outs:
            raise ValueError(f"{raw['id']}: unexpected generic pins")
        if set(physical["pin_map"]) != set(ins + outs):
            raise ValueError(f"{raw['id']}: incomplete physical pin map")
        # Reproduce placement's deterministic drive choice rather than naming
        # a drive in this exporter independently.
        part = parts.get("comb:" + physical["family"])
        if part is None:
            raise ValueError(f"{pdk_name}: missing family {physical['family']}")
        variant = min(part["variants"], key=lambda item: (item["drive"], item["cell"]))
        macro = variant["cell"]
        liberty_cell = cells_by_name.get(macro)
        if liberty_cell is None:
            raise ValueError(f"{macro}: absent from typical Liberty")
        macro_lef = library.macro(macro)
        if macro_lef.size is None or not macro_lef.site:
            raise ValueError(f"{macro}: missing LEF outline or CORE site")
        actual = {name: (group.get("direction") or "inout")
                  for name, group in liberty_cell.pins.items()}
        for logical, pin in physical["pin_map"].items():
            expected = "input" if logical in ins else "output"
            if actual.get(pin) != expected:
                raise ValueError(f"{macro}: {logical}->{pin} is not {expected}")
        _, drive = split_drive(macro)
        item = {
            "id": raw["id"],
            "kind": macro,
            "cell": macro,
            "pins": {
                "ins": [physical["pin_map"][pin] for pin in ins],
                "outs": [physical["pin_map"][pin] for pin in outs],
            },
            "physical": {
                "family": physical["family"],
                "drive": drive,
                "pin_map": dict(sorted(physical["pin_map"].items())),
            },
            "source_generic_kind": kind,
        }
        cells.append(item)
        logical_to_physical[raw["id"]] = physical["pin_map"]
    result = {
        "format": FORMAT,
        "version": VERSION,
        "name": generic["name"],
        "pdk": pdk_name,
        "source": "../v1/generic.json",
        "source_version": 1,
        "mapping_version": 2,
        "inputs": generic["inputs"],
        "outputs": generic["outputs"],
        "cells": sorted(cells, key=lambda cell: cell["id"]),
        "nets": _mapped_nets(generic["nets"], logical_to_physical),
    }
    return result


def _mapped_nets(nets: list[dict], pin_maps: dict[str, dict[str, str]]) -> list[dict]:
    """Convert cell endpoints to real cell pins while retaining top ports."""
    result = []
    for net in nets:
        item = dict(net)
        for side in ("drivers", "loads"):
            endpoints = []
            for raw in net[side]:
                endpoint = dict(raw)
                if "cell" in endpoint:
                    endpoint["pin"] = pin_maps[endpoint["cell"]][endpoint["pin"]]
                endpoints.append(endpoint)
            item[side] = endpoints
        result.append(item)
    return result


def dumps(doc: dict) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _check_functions(doc: dict, pdk_name: str) -> int:
    """Independent exhaustive logical check using parsed Liberty functions."""
    pdk = load_pdk(pdk_name)
    _, liberty_cells = load_liberty(pdk.cell_lib_path)
    cells_by_name = {cell.name: cell for cell in liberty_cells}
    checks = 0
    for cell in doc["cells"]:
        source = cell["source_generic_kind"]
        ins, outs, expected = LOGICAL[source]
        expected_tree = parse_expression(expected)
        lib_cell = cells_by_name[cell["kind"]]
        logical_map = cell["physical"]["pin_map"]
        for output in outs:
            group = lib_cell.pins[logical_map[output]]
            function = group.get("function")
            if not function:
                raise AssertionError(f"{cell['kind']}.{logical_map[output]} has no Liberty function")
            actual_tree = parse_expression(function)
            names = sorted(actual_tree.names() | {logical_map[pin] for pin in ins})
            for bits in itertools.product((False, True), repeat=len(names)):
                values = dict(zip(names, bits))
                logical_values = {pin: values[logical_map[pin]] for pin in ins}
                want = expected_tree.evaluate(logical_values)
                got = actual_tree.evaluate(values)
                if got != want:
                    raise AssertionError((cell["id"], output, values, got, want))
                checks += 1
    return checks


def check_structure(doc: dict, generic: dict) -> None:
    if doc["inputs"] != generic["inputs"] or doc["outputs"] != generic["outputs"]:
        raise AssertionError("mapped top-level ports differ")
    reverse_maps = {cell["id"]: {actual: logical for logical, actual in
                                  cell["physical"]["pin_map"].items()}
                    for cell in doc["cells"]}
    logical_nets = _mapped_nets(doc["nets"], reverse_maps)
    if logical_nets != generic["nets"]:
        raise AssertionError("mapped logical connectivity differs")
    if len(doc["cells"]) != len(generic["cells"]):
        raise AssertionError("mapped cell count differs")
    generic_by_id = {cell["id"]: cell for cell in generic["cells"]}
    cells = {cell["id"]: cell for cell in doc["cells"]}
    if set(cells) != set(generic_by_id):
        raise AssertionError("mapped cell IDs differ")
    for name, cell in cells.items():
        pin_map = cell["physical"]["pin_map"]
        if generic_by_id[name]["kind"] != cell["source_generic_kind"]:
            raise AssertionError(f"{name}: source kind differs")
        actual_pins = set(pin_map.values())
        for side in ("drivers", "loads"):
            for net in doc["nets"]:
                for end in net[side]:
                    if end.get("cell") == name and end["pin"] not in actual_pins:
                        raise AssertionError(f"{name}: unmapped endpoint {end['pin']}")


def selected_designs(requested: list[str] | None) -> list[str]:
    manifest = json.loads((ROOT / "manifest.json").read_text())
    names = [entry["name"] for entry in manifest["designs"] if entry.get("status") == "active"]
    if requested:
        unknown = set(requested) - set(names)
        if unknown:
            raise ValueError(f"unknown designs: {sorted(unknown)}")
        return [name for name in names if name in set(requested)]
    return names


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk", required=True, choices=("gf180mcu", "sky130", "ihp-sg13g2"))
    parser.add_argument("--design", action="append", help="only this design (repeatable)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="append v2 artifacts; never overwrite")
    mode.add_argument("--check", action="store_true", help="validate existing mapped artifacts")
    args = parser.parse_args(argv)
    names = selected_designs(args.design)
    total_vectors = 0
    exported = []
    for name in names:
        generic_path = ROOT / name / "v1" / "generic.json"
        path = ROOT / name / "v2" / f"{args.pdk}.json"
        if args.check and not path.is_file():
            raise FileNotFoundError(path)
        generic = json.loads(generic_path.read_text())
        doc = mapped(generic, args.pdk)
        text = dumps(doc)
        if path.exists() and path.read_text() != text:
            raise AssertionError(f"append-only/stale mapped export: {path}")
        if args.write:
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8", newline="\n")
        else:
            path.read_text()
        check_structure(doc, generic)
        total_vectors += _check_functions(doc, args.pdk)
        exported.append(str(path.relative_to(ROOT)))
    print(json.dumps({"designs": len(names), "liberty_function_vectors": total_vectors,
                      "pdk": args.pdk, "status": "ok", "artifacts": exported}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
