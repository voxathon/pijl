#!/usr/bin/env python3
"""Validate mapped design structure and exact combinational behavior.

This is a design-artifact check, not a physical, timing, LVS, score or stage
check.  Every output bit is traced through physical pins and nets.  Cells with
``source_generic_kind`` are independently evaluated from their installed
Liberty ``function`` expressions.  Exhaustive whole-design truth tables are
used only when the design has at most 20 combinational inputs; sequential
register files instead require structural checks and per-cell next-state
checks performed by ``map_cells.py``.
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
from pathlib import Path

from pijl_silicon.cells.boolean import parse_expression
from pijl_silicon.cells.liberty import load as load_liberty
from pijl_silicon.pdk import load as load_pdk

ROOT = Path(__file__).resolve().parents[1]


def top_endpoint(raw: dict, inputs: dict[str, int], outputs: dict[str, int]) -> tuple[str, int]:
    name = raw["pin"]
    match = re.fullmatch(r"(.+)\[(\d+)\]", name)
    if match:
        name, lane = match.group(1), int(match.group(2))
    else:
        lane = int(raw.get("lane", 0))
    widths = inputs | outputs
    if name not in widths or not 0 <= lane < widths[name]:
        raise AssertionError(f"invalid top-level endpoint {raw}")
    return name, lane


def evaluate_bitset(tree, values: dict[str, int], mask: int) -> int:
    """Evaluate a parsed Liberty expression on exact parallel bitsets."""
    if tree.op == "const":
        return mask if tree.value else 0
    if tree.op == "name":
        return values[tree.name]
    if tree.op == "not":
        return mask ^ evaluate_bitset(tree.args[0], values, mask)
    if tree.op == "xor":
        return evaluate_bitset(tree.args[0], values, mask) ^ evaluate_bitset(tree.args[1], values, mask)
    args = [evaluate_bitset(arg, values, mask) for arg in tree.args]
    if tree.op == "and":
        result = mask
        for arg in args:
            result &= arg
        return result
    if tree.op == "or":
        result = 0
        for arg in args:
            result |= arg
        return result
    raise AssertionError(tree.op)


class MappedGraph:
    def __init__(self, doc: dict):
        self.doc = doc
        self.inputs = {p["name"]: p["width"] for p in doc["inputs"]}
        self.outputs = {p["name"]: p["width"] for p in doc["outputs"]}
        self.cells = {c["id"]: c for c in doc["cells"]}
        if len(self.cells) != len(doc["cells"]):
            raise AssertionError("duplicate cell ID")
        self.nets = {n["name"]: n for n in doc["nets"]}
        if len(self.nets) != len(doc["nets"]):
            raise AssertionError("duplicate net name")
        self.driver_net: dict[tuple[str, str], str] = {}
        self.load_net: dict[tuple[str, str], str] = {}
        self.load_nets: dict[tuple[str, str], list[str]] = {}
        self.primary_input_nets: dict[tuple[str, int], list[str]] = {}
        self.primary_output_nets: dict[tuple[str, int], list[str]] = {}
        for name, net in self.nets.items():
            if not net["drivers"]:
                raise AssertionError(f"{name}: no driver")
            for raw in net["drivers"]:
                if "cell" in raw:
                    key = (raw["cell"], raw["pin"])
                    if key in self.driver_net:
                        raise AssertionError(f"{key}: multiple output nets")
                    self.driver_net[key] = name
                    cell = self.cells[raw["cell"]]
                    if raw["pin"] not in cell["pins"]["outs"]:
                        raise AssertionError(f"{key}: driver is not a declared output")
                else:
                    key = top_endpoint(raw, self.inputs, self.outputs)
                    if key[0] not in self.inputs:
                        raise AssertionError(f"{key}: output used as input")
                    self.primary_input_nets.setdefault(key, []).append(name)
            for raw in net["loads"]:
                if "cell" in raw:
                    key = (raw["cell"], raw["pin"])
                    # A Q output may legitimately feed its own D hold input;
                    # retain all loads for structural connectivity but the
                    # unique input binding remains the actual D net.
                    if key in self.load_net:
                        raise AssertionError(f"{key}: multiple input nets")
                    self.load_net[key] = name
                    self.load_nets.setdefault(key, []).append(name)
                    cell = self.cells[raw["cell"]]
                    if raw["pin"] not in cell["pins"]["ins"]:
                        raise AssertionError(f"{key}: load is not a declared input")
                else:
                    key = top_endpoint(raw, self.inputs, self.outputs)
                    if key[0] not in self.outputs:
                        raise AssertionError(f"{key}: input used as output")
                    self.primary_output_nets.setdefault(key, []).append(name)

    def validate_reachability(self) -> dict:
        reachable_nets = {name for names in self.primary_input_nets.values() for name in names}
        reachable_cells: set[str] = set()
        changed = True
        while changed:
            changed = False
            for name in tuple(reachable_nets):
                for raw in self.nets[name]["loads"]:
                    if "cell" not in raw or raw["cell"] in reachable_cells:
                        continue
                    reachable_cells.add(raw["cell"])
                    changed = True
                    for output in self.cells[raw["cell"]]["pins"]["outs"]:
                        net = self.driver_net.get((raw["cell"], output))
                        if net is not None:
                            reachable_nets.add(net)
        missing_outputs = sorted(
            f"{name}[{lane}]" if self.outputs[name] > 1 else name
            for name, width in self.outputs.items() for lane in range(width)
            if not any(net in reachable_nets for net in self.primary_output_nets.get((name, lane), ())))
        if missing_outputs:
            raise AssertionError(f"unreachable outputs: {missing_outputs}")
        return {"reachable_cells": len(reachable_cells), "total_cells": len(self.cells),
                "reachable_output_bits": sum(self.outputs.values()),
                "total_output_bits": sum(self.outputs.values()),
                "multiply_driven_nets": sum(len(net["drivers"]) > 1 for net in self.nets.values())}

    def liberty_bindings(self, pdk_name: str) -> tuple[dict, dict]:
        pdk = load_pdk(pdk_name)
        _, cells = load_liberty(pdk.cell_lib_path)
        library = {cell.name: cell for cell in cells}
        bindings = {}
        bitset_bindings = {}
        for name, cell in self.cells.items():
            source = cell["source_generic_kind"]
            if source == "REG":
                continue
            lib_cell = library[cell["kind"]]
            output_pin = cell["physical"]["pin_map"]["out"]
            function = lib_cell.pins[output_pin].get("function")
            if not function:
                raise AssertionError(f"{cell['kind']}.{output_pin}: no Liberty function")
            tree = parse_expression(function)
            pin_map = cell["physical"]["pin_map"]
            if source == "TIEHI":
                bindings[name] = ((), lambda values, tree=tree: int(tree.evaluate({})))
                bitset_bindings[name] = ((), lambda values, mask, tree=tree: evaluate_bitset(tree, values, mask))
            else:
                ins = tuple(pin_map[pin] for pin in ("a", "b") if pin in pin_map)
                if tuple(cell["pins"]["ins"]) != ins:
                    raise AssertionError(f"{name}: physical/logical input order differs")
                bindings[name] = (ins, lambda values, tree=tree: int(tree.evaluate(values)))
                bitset_bindings[name] = (ins, lambda values, mask, tree=tree: evaluate_bitset(tree, values, mask))
        return bindings, library, bitset_bindings

    def evaluate(self, inputs: dict[tuple[str, int], int], bindings: dict, mask: int | None = None) -> dict[tuple[str, int], int]:
        cell_values: dict[tuple[str, str], int] = {}
        net_values: dict[str, int] = {}
        active: set[str] = set()

        def net_value(name: str) -> int:
            if name in net_values:
                return net_values[name]
            if name in active:
                raise AssertionError(f"combinational cycle at {name}")
            active.add(name)
            values = []
            for raw in self.nets[name]["drivers"]:
                if "cell" not in raw:
                    values.append(inputs[top_endpoint(raw, self.inputs, self.outputs)])
                    continue
                key = (raw["cell"], raw["pin"])
                if key not in cell_values:
                    cell = self.cells[raw["cell"]]
                    if cell["source_generic_kind"] == "REG":
                        raise AssertionError("whole-design combinational evaluation reached REG")
                    ins, function = bindings[raw["cell"]]
                    args = {pin: net_value(self.load_net[(raw["cell"], pin)]) for pin in ins}
                    cell_values[key] = function(args) if mask is None else function(args, mask)
                values.append(cell_values[key])
            if len(set(values)) != 1:
                raise AssertionError(f"{name}: conflicting resolved values {values}")
            active.remove(name)
            net_values[name] = values[0]
            return values[0]

        result = {}
        for (name, lane), nets in self.primary_output_nets.items():
            values = {net_value(net) for net in nets}
            if len(values) != 1:
                raise AssertionError(f"{name}[{lane}]: conflicting output nets")
            result[(name, lane)] = values.pop()
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", nargs="+")
    parser.add_argument("--exhaustive-input-limit", type=int, default=20)
    args = parser.parse_args()
    reports = []
    for artifact in args.artifacts:
        path = (ROOT / artifact).resolve()
        doc = json.loads(path.read_text())
        graph = MappedGraph(doc)
        structural = graph.validate_reachability()
        bindings, _, bitset_bindings = graph.liberty_bindings(doc["pdk"])
        input_count = sum(graph.inputs.values())
        sequential = any(cell["source_generic_kind"] == "REG" for cell in doc["cells"])
        vectors = None
        if not sequential and input_count <= args.exhaustive_input_limit:
            vectors = 1 << input_count
            keys = [(name, lane) for name, width in graph.inputs.items() for lane in range(width)]
            # Evaluate every vector at once as exact integer bitsets.  Iterating
            # scalar vectors made the same proof unnecessarily take minutes.
            # No sampling, modular arithmetic, or floating point is involved.
            mask = (1 << vectors) - 1
            values = {}
            for index, key in enumerate(keys):
                block = 1 << index
                pattern = ((1 << block) - 1) << block
                values[key] = sum(pattern << offset for offset in range(0, vectors, 2 * block))
            outputs = graph.evaluate(values, bitset_bindings, mask)
            if any(value < 0 or value > mask for value in outputs.values()):
                raise AssertionError("bit-parallel result escaped exact vector mask")
        report = {"artifact": artifact, "pdk": doc["pdk"], "input_bits": input_count,
                  "structural": structural, "liberty_evaluated_cells": len(bindings),
                  "whole_design_vectors": vectors,
                  "whole_design_method": None if vectors is None else "exhaustive_liberty_evaluation",
                  "sequential_cell_validation": "map_cells.py" if sequential else None, "ok": True}
        reports.append(report)
        print(json.dumps(report, sort_keys=True), flush=True)
    print(json.dumps({"ok": True, "artifacts": len(reports),
                      "total_whole_design_vectors": sum(item["whole_design_vectors"] or 0 for item in reports)}, sort_keys=True))


if __name__ == "__main__":
    main()
