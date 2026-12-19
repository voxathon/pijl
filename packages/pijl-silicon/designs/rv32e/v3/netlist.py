"""Structural evaluator for the exported scalar pijl cell netlist.

No RV32E decoding is performed here. This module knows only primary ports,
Boolean gates and rising-edge REG primitives. It intentionally does not import
reference.py or pijl.engine. State is the actual state of every REG cell.
"""
from __future__ import annotations

import json
from pathlib import Path


class Machine:
    def __init__(self, source: str | Path | dict):
        if isinstance(source, dict):
            self.doc = source
        else:
            self.doc = json.loads(Path(source).read_text())
        assert self.doc["format"] == "pijl-silicon-cell-netlist"
        self.widths = {p["name"]: p["width"] for p in self.doc["inputs"] + self.doc["outputs"]}
        self.cells = {c["id"]: c for c in self.doc["cells"]}
        assert len(self.cells) == len(self.doc["cells"])
        self.net_of_input = {}
        self.net_of_output = {}
        self.drivers = {}
        self.loads = {}
        self.nets = []
        for net in self.doc["nets"]:
            name = net["name"]
            self.nets.append(name)
            self.drivers[name] = net["drivers"]
            for end in net["drivers"]:
                if "cell" not in end:
                    self.net_of_input[end["pin"]] = name
            for end in net["loads"]:
                if "cell" not in end:
                    self.net_of_output[end["pin"]] = name
                else:
                    key = (end["cell"], end["pin"], end.get("lane", 0))
                    assert key not in self.loads, f"multiple nets on {key}"
                    self.loads[key] = name
        for port, width in self.widths.items():
            for lane in range(width):
                terminal = port if width == 1 else f"{port}[{lane}]"
                # Both directions use the same width map; select by membership.
                if port in {p["name"] for p in self.doc["inputs"]}:
                    assert terminal in self.net_of_input, terminal
                else:
                    assert terminal in self.net_of_output, terminal
        self.cell_outputs = {c["id"]: {p: 0 for p in c["pins"]["outs"]} for c in self.doc["cells"]}
        self.state = {c["id"]: c.get("initial", 0) for c in self.doc["cells"] if c["kind"] == "REG"}
        self.values = {name: 0 for name in self.nets}
        self._drive({p["name"]: 0 for p in self.doc["inputs"]})

    def _drive(self, inputs: dict[str, int]) -> None:
        for port in self.doc["inputs"]:
            name = port["name"]
            value = inputs[name]
            assert 0 <= value < (1 << port["width"])
            for lane in range(port["width"]):
                terminal = name if port["width"] == 1 else f"{name}[{lane}]"
                self.values[self.net_of_input[terminal]] = (value >> lane) & 1

    def settle(self, **inputs: int) -> None:
        self._drive(inputs)
        # Scalar topological relaxation. The generic netlist has no combinational
        # loops; REG outputs are held throughout this operation.
        for _ in range(2 * len(self.cells) + 2):
            changed = False
            for cell in self.doc["cells"]:
                cid, kind = cell["id"], cell["kind"]
                if kind == "REG":
                    continue
                if kind == "CONST":
                    self.cell_outputs[cid][cell["pins"]["outs"][0]] = cell.get("value", cell.get("props", {}).get("value", 0))
                    continue
                args = [self.values[self.loads[(cid, pin, 0)]] for pin in cell["pins"]["ins"]]
                if kind == "NOT":
                    result = 1 - args[0]
                elif kind == "BUF":
                    result = args[0]
                elif kind == "AND":
                    result = args[0] & args[1]
                elif kind == "OR":
                    result = args[0] | args[1]
                elif kind == "XOR":
                    result = args[0] ^ args[1]
                elif kind == "NAND":
                    result = 1 - (args[0] & args[1])
                else:
                    raise AssertionError(f"unsupported primitive {kind}")
                out = cell["pins"]["outs"][0]
                if self.cell_outputs[cid][out] != result:
                    self.cell_outputs[cid][out] = result
                    changed = True
            for name in self.nets:
                drivers = self.drivers[name]
                if not drivers:
                    raise AssertionError(f"undriven net {name}")
                if len(drivers) == 1 and "cell" not in drivers[0]:
                    continue  # already assigned by _drive
                vals = [((self.state[d["cell"]] >> d.get("lane", 0)) & 1)
                        if self.cells[d["cell"]]["kind"] == "REG"
                        else self.cell_outputs[d["cell"]][d["pin"]]
                        for d in drivers if "cell" in d]
                if not vals:
                    raise AssertionError(f"missing cell driver on {name}")
                assert all(v == vals[0] for v in vals), f"driver conflict on {name}"
                if self.values.get(name) != vals[0]:
                    self.values[name] = vals[0]
                    changed = True
            if not changed:
                return
        raise AssertionError("combinational netlist did not settle")

    def read(self, name: str) -> int:
        width = self.widths[name]
        result = 0
        for lane in range(width):
            terminal = name if width == 1 else f"{name}[{lane}]"
            result |= self.values[self.net_of_output[terminal]] << lane
        return result

    def outputs(self) -> dict[str, int]:
        return {p["name"]: self.read(p["name"]) for p in self.doc["outputs"]}

    def rising_edge(self) -> None:
        updates = {}
        for cid, cell in self.cells.items():
            if cell["kind"] != "REG":
                continue
            if (cid, "rst", 0) in self.loads and self.values[self.loads[(cid, "rst", 0)]]:
                updates[cid] = 0
                continue
            enabled = (cid, "en", 0) not in self.loads or self.values[self.loads[(cid, "en", 0)]] == 1
            if enabled:
                updates[cid] = sum(
                    self.values[self.loads[(cid, "d", lane)]] << lane
                    for lane in range(cell["width"]))
        self.state.update(updates)

    def reset(self) -> None:
        self.state = {c["id"]: c.get("initial", 0)
                      for c in self.doc["cells"] if c["kind"] == "REG"}
