#!/usr/bin/env python3
"""Append deterministic, real standard-cell versions of the generic ladder.

``generic.json`` remains the immutable logical reference.  A mapped v2 export
has the same top-level ports and one scalar cell per generic cell.  Its ``kind``
is the exact Liberty/LEF macro, so STA consumes it directly.  Internal cell
endpoints are the exact Liberty pins.  ``physical.pin_map`` records the logical
source names; this also lets placement use the same mapping without guessing.

Enabled REG cells are expanded with placement's reviewed sequential expansion:
for GF180, SE implements enable and Q feeds D for hold.  The mapper does not
invent a second sequential mapping.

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


def mapping_for_sequential(pdk_name: str, kind: str) -> dict[str, str]:
    from pijl_silicon.place.engine import GENERIC_CELLS
    family, pin_map = GENERIC_CELLS[pdk_name][kind]
    return {"family": family, "pin_map": dict(pin_map)}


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


def _repair_bused_scan_data(expanded: dict, pdk_name: str) -> None:
    """Repair bus-lane scan data in new v3 sequential exports only.

    The current placement producer renames scalar d to scan_d but leaves bus
    lane d unchanged.  On scan-mux flops that merges external data with Q hold
    feedback on D and leaves SI/SCD dangling.  Preserve every v2 artifact and
    repair only new v3 output here.  Feedback nets remain on D.
    """
    if pdk_name not in {"gf180mcu", "ihp-sg13g2"}:
        return
    for net in expanded["nets"]:
        feedback = str(net.get("name", "")).startswith("__place_q_feedback/") or any(
            str(source).startswith("__place_q_feedback/") for source in net.get("source_nets", ()))
        if feedback:
            continue
        for endpoint in net.get("loads", ()):
            if endpoint.get("pin") == "d" and "[" in str(endpoint.get("cell", "")):
                endpoint["pin"] = "scan_d"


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
    # Reuse its reviewed, Liberty-driven CONST resolution as well: this keeps
    # tie-low/tie-high family and output-pin selection in one public mapping.
    from pijl_silicon.place.engine import _expand_constants, _parts
    generic = _expand_constants(pdk, generic)
    parts = _parts(pdk)
    cells = []
    mapped_cells = cells
    logical_to_physical = {}
    register_sources = {raw["id"]: raw for raw in generic.get("cells", ())
                        if raw.get("kind") == "REG"}
    for raw in generic.get("cells", ()):
        kind = raw.get("kind")
        if kind == "REG":
            continue
        if kind != "CONST" and kind not in LOGICAL:
            raise ValueError(f"{raw.get('id')}: unsupported logical kind {kind!r}")
        physical = (dict(raw["physical"]) if kind == "CONST"
                    else mapping_for(pdk_name, kind))
        pins = raw.get("pins", {})
        ins, outs = ((), ("out",)) if kind == "CONST" else LOGICAL[kind][:2]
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
        # GF180 tie-low/tie-high are single, unnumbered variants; retain the
        # generated part's drive rather than requiring a numeric cell suffix.
        drive = variant["drive"] if kind == "CONST" else split_drive(macro)[1]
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
        if kind == "CONST":
            # Keep the source polarity explicit for downstream simulation and
            # independent Liberty-function validation.
            item["value"] = raw.get("value", 0)
        cells.append(item)
        logical_to_physical[raw["id"]] = physical["pin_map"]
    if register_sources:
        from pijl_silicon.place.engine import _expand_registers
        from normalize_nets import normalized
        # Reuse the exact lane expansion and Q-to-D hold feedback used by
        # placement. Coalesce its duplicated Q drivers into physical fanout
        # nets before mapping; the original generic file is untouched.
        raw_expanded = _expand_registers(pdk, generic)
        _repair_bused_scan_data(raw_expanded, pdk_name)
        expanded = normalized(raw_expanded,
                              "../v1/generic.json + corrected bused scan-data expansion")
        reset_inverters = [raw for raw in expanded["cells"]
                           if raw["id"].startswith("__place_reset_inv/")]
        assert len(expanded["cells"]) == len(generic["cells"]) + sum(
            int(raw.get("width", 1)) - 1 for raw in register_sources.values()
        ) + len(reset_inverters)
        cells = []
        logical_to_physical = {}
        for raw in expanded["cells"]:
            if raw["kind"] == "REG":
                # Expansion selects reset-capable real variants and adds their
                # reset pin map (GF180 sdffrnq.RN); do not replace that with
                # the base enabled-flop map and silently drop reset endpoints.
                physical = (raw.get("physical") or
                            mapping_for_sequential(pdk_name, raw["kind"]))
                part = parts.get("ff:" + physical["family"])
                if part is None:
                    raise ValueError(f"{pdk_name}: missing FF family {physical['family']}")
                macro = min(part["variants"], key=lambda item: (item["drive"], item["cell"]))["cell"]
                if macro not in cells_by_name:
                    raise ValueError(f"{macro}: absent from Liberty")
                if library.macro(macro).size is None:
                    raise ValueError(f"{macro}: missing LEF outline")
                if pdk_name == "gf180mcu":
                    pin_list = ["D", "SE", "SI", "CLK"]
                    if "rst" in physical["pin_map"]:
                        pin_list.append("RN")
                elif pdk_name == "sky130":
                    pin_list = ["D", "DE", "CLK"]
                elif pdk_name == "ihp-sg13g2":
                    pin_list = ["D", "SCE", "SCD", "CLK", "RESET_B"]
                else:
                    raise ValueError(f"{pdk_name}: no validated sequential pin list")
                physical_map = dict(physical["pin_map"])
                if pdk_name == "ihp-sg13g2":
                    physical_map["reset_b"] = "RESET_B"
                item = {"id": raw["id"], "kind": macro, "cell": macro,
                        "width": 1,
                        "pins": {"ins": pin_list, "outs": ["Q"]},
                        "physical": {"family": physical["family"], "drive": 1,
                                     "pin_map": physical_map},
                        "source_generic_kind": "REG"}
                cells.append(item)
                logical_to_physical[raw["id"]] = physical["pin_map"]
            else:
                source = raw["source_generic_kind"] if "source_generic_kind" in raw else raw["kind"]
                # Recover an original combinational entry by ID.  The reset
                # expansion may add a real source-faithful inverter, which is
                # not in that original list and must be mapped normally.
                item = next((cell for cell in mapped_cells if cell["id"] == raw["id"]), None)
                if item is None:
                    if raw["kind"] not in LOGICAL:
                        raise ValueError(f"{raw['id']}: unsupported expanded kind {raw['kind']!r}")
                    physical = mapping_for(pdk_name, raw["kind"])
                    part = parts.get("comb:" + physical["family"])
                    if part is None:
                        raise ValueError(f"{pdk_name}: missing family {physical['family']}")
                    macro = min(part["variants"], key=lambda v: (v["drive"], v["cell"]))["cell"]
                    if macro not in cells_by_name or library.macro(macro).size is None:
                        raise ValueError(f"{macro}: missing Liberty or LEF definition")
                    logical_map = physical["pin_map"]
                    ins, outs, _ = LOGICAL[raw["kind"]]
                    item = {"id": raw["id"], "kind": macro, "cell": macro,
                            "pins": {"ins": [logical_map[p] for p in ins],
                                     "outs": [logical_map[p] for p in outs]},
                            "physical": {"family": physical["family"], "drive": 1,
                                         "pin_map": dict(sorted(logical_map.items()))},
                            "source_generic_kind": raw["kind"]}
                cells.append(item)
                logical_to_physical[raw["id"]] = item["physical"]["pin_map"]
    if register_sources and pdk_name == "ihp-sg13g2":
        # sdfrbpq has an asynchronous active-low reset absent from the generic
        # enabled register.  Tie RESET_B inactive with a real library tie-high
        # cell and a dedicated scalar net per flip-flop; never leave it floating.
        tie_part = parts.get("comb:tiehi")
        if tie_part is None:
            raise ValueError("ihp-sg13g2: tiehi family required for sdfrbpq RESET_B")
        tie_macro = min(tie_part["variants"], key=lambda item: (item["drive"], item["cell"]))["cell"]
        tie_cell = cells_by_name[tie_macro]
        tie_outputs = [name for name, group in tie_cell.pins.items() if group.get("direction") == "output"]
        if len(tie_outputs) != 1 or library.macro(tie_macro).size is None:
            raise ValueError("ihp-sg13g2: invalid tie-high cell")
        tie_output = tie_outputs[0]
        expanded_nets = result_nets = _mapped_nets(expanded["nets"], logical_to_physical)
        for raw in expanded["cells"]:
            if raw["kind"] != "REG":
                continue
            name = raw["id"]
            tie_id = f"__place_reset_tiehi/{name}"
            cells.append({"id": tie_id, "kind": tie_macro, "cell": tie_macro,
                          "width": 1, "pins": {"ins": [], "outs": [tie_output]},
                          "physical": {"family": "tiehi", "drive": 1,
                                       "pin_map": {"out": tie_output}},
                          "source_generic_kind": "TIEHI"})
            result_nets.append({"name": f"__place_reset_inactive/{name}",
                                "drivers": [{"cell": tie_id, "pin": tie_output}],
                                "loads": [{"cell": name, "pin": "RESET_B"}],
                                "source_nets": ["constant:ihp-sg13g2:sdfrbpq:RESET_B=1"]})
    result = {
        "format": FORMAT,
        "version": VERSION,
        "name": generic["name"],
        "pdk": pdk_name,
        "source": ("macro.json" if register_sources else "../v1/generic.json"),
        "source_version": 1,
        "mapping_version": 3 if register_sources else 2,
        "inputs": generic["inputs"],
        "outputs": generic["outputs"],
        "cells": sorted(cells, key=lambda cell: cell["id"]),
        "nets": (result_nets if register_sources and pdk_name == "ihp-sg13g2" else
                 _mapped_nets(expanded["nets"] if register_sources else generic["nets"], logical_to_physical)),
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
        if source == "REG":
            lib_cell = cells_by_name[cell["kind"]]
            ff = lib_cell.group.first("ff")
            if ff is None or ff.get("clocked_on") != "CLK":
                raise AssertionError(f"{cell['kind']}: expected CLK flip-flop")
            next_tree = parse_expression(ff.get("next_state"))
            # Scan-mux libraries use Q->D for hold; sky130's real enable
            # flop instead uses D=external data and DE=en with internal hold.
            for en, data, q in itertools.product((False, True), repeat=3):
                if pdk_name == "gf180mcu":
                    values = {"D": q, "SE": en, "SI": data}
                elif pdk_name == "sky130":
                    values = {"D": data, "DE": en, "IQ": q}
                elif pdk_name == "ihp-sg13g2":
                    values = {"D": q, "SCE": en, "SCD": data}
                else:
                    raise AssertionError(pdk_name)
                got = next_tree.evaluate(values)
                want = data if en else q
                if got != want:
                    raise AssertionError((cell["id"], en, data, q, got, want))
                checks += 1
            if pdk_name != "sky130":
                feedback = [net for net in doc["nets"]
                            if f"__place_q_feedback/{cell['id']}" in net.get("source_nets", [])]
                if len(feedback) != 1:
                    raise AssertionError(f"{cell['id']}: missing Q-to-D hold net")
                net = feedback[0]
                if not any(end.get("cell") == cell["id"] and end["pin"] == "Q"
                           for end in net["drivers"]) or \
                   {"cell": cell["id"], "pin": "D"} not in net["loads"]:
                    raise AssertionError(f"{cell['id']}: wrong hold feedback")
            if pdk_name == "ihp-sg13g2":
                reset_nets = [net for net in doc["nets"]
                              if {"cell": cell["id"], "pin": "RESET_B"} in net["loads"]]
                if len(reset_nets) != 1:
                    raise AssertionError(f"{cell['id']}: missing inactive reset connection")
                driver = reset_nets[0]["drivers"]
                if len(driver) != 1:
                    raise AssertionError(f"{cell['id']}: reset must have one tie-high driver")
                tie = next(item for item in doc["cells"] if item["id"] == driver[0]["cell"])
                function = cells_by_name[tie["kind"]].pins[driver[0]["pin"]].get("function")
                if parse_expression(function).evaluate({}) is not True:
                    raise AssertionError(f"{cell['id']}: reset is not tied inactive high")
            continue
        if source in {"CONST", "TIEHI"}:
            lib_cell = cells_by_name[cell["kind"]]
            output = cell["physical"]["pin_map"]["out"]
            function = lib_cell.pins[output].get("function")
            expected = bool(cell["value"]) if source == "CONST" else True
            if not function or parse_expression(function).evaluate({}) is not expected:
                raise AssertionError(
                    f"{cell['kind']}.{output} is not constant {int(expected)}")
            checks += 1
            continue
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


def check_structure(doc: dict, generic: dict, pdk_name: str) -> None:
    if doc["inputs"] != generic["inputs"] or doc["outputs"] != generic["outputs"]:
        raise AssertionError("mapped top-level ports differ")
    reverse_maps = {cell["id"]: {actual: logical for logical, actual in
                                  cell["physical"]["pin_map"].items()}
                    for cell in doc["cells"]}
    logical_nets = _mapped_nets(doc["nets"], reverse_maps)
    expected_generic = generic
    if any(cell.get("kind") == "REG" for cell in generic["cells"]):
        from pijl_silicon.place.engine import _expand_registers
        from normalize_nets import normalized
        raw_expanded = _expand_registers(load_pdk(pdk_name), generic)
        _repair_bused_scan_data(raw_expanded, pdk_name)
        expected_generic = normalized(raw_expanded,
                                      "../v1/generic.json + corrected bused scan-data expansion")
    if pdk_name == "ihp-sg13g2" and any(cell.get("kind") == "REG" for cell in generic["cells"]):
        logical_nets = [net for net in logical_nets
                        if not any(source.startswith("constant:ihp-sg13g2:sdfrbpq:RESET_B=1")
                                   for source in net.get("source_nets", ()))]
    if logical_nets != expected_generic["nets"]:
        raise AssertionError("mapped logical connectivity differs")
    expected_cell_count = len(expected_generic["cells"])
    if pdk_name == "ihp-sg13g2" and any(cell.get("kind") == "REG" for cell in generic["cells"]):
        expected_cell_count += sum(1 for cell in doc["cells"]
                                   if cell["source_generic_kind"] == "TIEHI")
    if len(doc["cells"]) != expected_cell_count:
        raise AssertionError("mapped cell count differs")
    generic_by_id = {cell["id"]: cell for cell in expected_generic["cells"]}
    cells = {cell["id"]: cell for cell in doc["cells"]}
    if pdk_name == "ihp-sg13g2" and any(cell.get("kind") == "REG" for cell in generic["cells"]):
        cells = {name: cell for name, cell in cells.items()
                 if cell["source_generic_kind"] != "TIEHI"}
    if set(cells) != set(generic_by_id):
        raise AssertionError("mapped cell IDs differ")
    for name, cell in cells.items():
        pin_map = cell["physical"]["pin_map"]
        if generic_by_id[name]["kind"] != cell["source_generic_kind"]:
            raise AssertionError(f"{name}: source kind differs")
    # Validate every physical endpoint in one net pass.  The former
    # cell-by-cell full-net scan made the public RV32E validation quadratic.
    for net in doc["nets"]:
        for side in ("drivers", "loads"):
            for end in net[side]:
                name = end.get("cell")
                if name in cells:
                    actual_pins = set(cells[name]["physical"]["pin_map"].values())
                    if end["pin"] not in actual_pins:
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


def artifact_version(path: Path, doc: dict | None = None) -> int:
    """Return the append-only directory version, with explicit overlay parity."""
    if not path.parent.name.startswith("v"):
        raise ValueError(f"artifact is not in a version directory: {path}")
    directory_version = int(path.parent.name[1:])
    if doc is not None and "artifact_version" in doc:
        if doc["artifact_version"] != directory_version:
            raise AssertionError(f"artifact_version differs from directory: {path}")
    return directory_version


def active_artifact(name: str, pdk_name: str) -> Path | None:
    """Select exactly one highest-version active export deterministically."""
    candidates = []
    for path in (ROOT / name).glob(f"v*/{pdk_name}.json"):
        doc = json.loads(path.read_text())
        if doc.get("name") != name or doc.get("pdk") != pdk_name:
            raise AssertionError(f"artifact identity differs: {path}")
        candidates.append((artifact_version(path, doc), path))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[-1][1]


def expected_export(base: dict, active_path: Path, active: dict) -> dict:
    """Reproduce a mapped base plus a reviewed additive timing overlay.

    v4 ALU metadata is additive and names its v3 mapped source.  Connectivity,
    cells, ports and every mapped field are still regenerated and compared;
    metadata is never used to excuse changed mapping bytes.
    """
    overlay_keys = {"artifact_version", "input_slew_s", "timing_metadata"}
    if not overlay_keys.intersection(active):
        return base
    if set(active) - set(base) != overlay_keys:
        raise AssertionError(f"unsupported additive fields in {active_path}")
    source = (active_path.parent / active["source"]).resolve()
    candidates = [path for path in active_path.parent.parent.glob(f"v*/{active['pdk']}.json")
                  if path.resolve() == source]
    if len(candidates) != 1 or artifact_version(candidates[0]) >= artifact_version(active_path):
        raise AssertionError(f"overlay source is not an earlier mapped artifact: {active_path}")
    source_doc = json.loads(source.read_text())
    for key, value in source_doc.items():
        if key not in {"source", "source_version", "artifact_version"} and active.get(key) != value:
            raise AssertionError(f"overlay changed mapped field {key}: {active_path}")
    expected = dict(base)
    for key in overlay_keys:
        if key in active:
            expected[key] = active[key]
    expected["source"] = active["source"]
    expected["source_version"] = active["source_version"]
    return expected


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
        normalized_path = ROOT / name / "v2" / "generic.normalized.json"
        if normalized_path.is_file():
            generic_path = normalized_path
        path = active_artifact(name, args.pdk)
        if args.check and path is None:
            raise FileNotFoundError(ROOT / name / "v*" / f"{args.pdk}.json")
        generic = json.loads(generic_path.read_text())
        original = (json.loads((ROOT / name / "v1" / "generic.json").read_text())
                    if generic_path == normalized_path else None)
        doc = mapped(generic, args.pdk)
        if path is not None:
            active = json.loads(path.read_text())
            doc = expected_export(doc, path, active)
        text = dumps(doc)
        if path is not None and path.read_text() != text:
            if not args.write:
                raise AssertionError(f"append-only/stale active mapped export: {path}")
            # A changed generator may only create the next version.  The old
            # active file remains untouched and remains available for history.
            path = ROOT / name / f"v{artifact_version(path) + 1}" / f"{args.pdk}.json"
        if path is not None and path.exists() and path.read_text() != text:
            raise AssertionError(f"append-only/stale mapped export: {path}")
        if args.write and (path is None or not path.exists()):
            if path is None:
                path = ROOT / name / "v2" / f"{args.pdk}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
        assert path is not None
        check_structure(doc, generic, args.pdk)
        if original is not None:
            # Normalization preserves every directed logical connection.
            from normalize_nets import edges
            reverse = {cell["id"]: {actual: logical for logical, actual in
                                     cell["physical"]["pin_map"].items()}
                       for cell in doc["cells"]}
            logical_nets = _mapped_nets(doc["nets"], reverse)
            if edges(logical_nets) != edges(original["nets"]):
                raise AssertionError(f"{name}: normalized mapping changed directed edges")
        total_vectors += _check_functions(doc, args.pdk)
        exported.append(str(path.relative_to(ROOT)))
    print(json.dumps({"designs": len(names), "liberty_function_vectors": total_vectors,
                      "pdk": args.pdk, "status": "ok", "artifacts": exported}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
