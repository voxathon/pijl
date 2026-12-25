"""Hierarchical transistor-event simulation for mapped design JSON.

Every standard-cell instance owns an independent :class:`SwitchSimulator`.
Mapped nets carry its 0/1/X/Z values without a behavioral substitute.  This is
bounded hierarchical execution, not a flattened whole-design proof: sequential
instances are stepped explicitly and combinational instances are evaluated on
demand through the mapped connectivity.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any, Iterable, Mapping

from .engine import Snapshot, SwitchSimulator
from .netlist import CellGraph, Netlist, NetlistError, flatten
from ..cells.liberty import load as load_liberty
from ..cells.lef import read_macros
from ..cells.model import build_parts
from .event_order import sequential_event_order
from ..pdk import load as load_pdk


def _endpoint(raw: Mapping[str, Any], widths: Mapping[str, int]) -> tuple[str, int]:
    name = str(raw["pin"])
    match = re.fullmatch(r"(.+)\[(\d+)\]", name)
    if match:
        name, lane = match.group(1), int(match.group(2))
    else:
        lane = int(raw.get("lane", 0))
    if name not in widths or not 0 <= lane < widths[name]:
        raise NetlistError(f"invalid top-level endpoint {dict(raw)!r}")
    return name, lane


@dataclass
class _Instance:
    name: str
    graph: CellGraph
    engine: SwitchSimulator
    previous: dict[str, Any] | None = None
    snapshot: Snapshot | None = None
    previous_event_index: int = -1

    def step(self, inputs: Mapping[str, Any], event_index: int) -> Snapshot:
        # Cache only repeated evaluations within one top-level event.  Even an
        # unchanged input vector may release a stored charge at the next event.
        if (self.snapshot is not None and dict(inputs) == self.previous
                and self.previous_event_index == event_index):
            return self.snapshot
        snapshots = self.engine.run([inputs])
        self.snapshot = snapshots[-1]
        self.previous = dict(inputs)
        self.previous_event_index = event_index
        return self.snapshot


class MappedDesignSimulator:
    """Own-engine simulation of a mapped, single-driver netlist.

    Top-level event keys are scalar pin names (``wd[0]``, ``clk``).  Values
    remain four-state.  Power-up transistor state is not initialized from an
    architectural reference; uninitialized storage therefore remains X until
    the applied transistor stimulus establishes it.
    """

    def __init__(self, document: str | Path | Mapping[str, Any], *,
                 pdk_root: str | Path | None = None, max_iterations: int = 200):
        if isinstance(document, (str, Path)):
            document = json.loads(Path(document).read_text())
        self.document = dict(document)
        self.pdk = str(self.document["pdk"])
        self.inputs = {p["name"]: int(p["width"]) for p in self.document["inputs"]}
        self.outputs = {p["name"]: int(p["width"]) for p in self.document["outputs"]}
        self.cells = {c["id"]: c for c in self.document["cells"]}
        self.nets = {n["name"]: n for n in self.document["nets"]}
        if len(self.cells) != len(self.document["cells"]) or len(self.nets) != len(self.document["nets"]):
            raise NetlistError("duplicate mapped cell or net name")
        widths = self.inputs | self.outputs
        self.top_drivers: dict[tuple[str, int], list[str]] = {}
        self.top_loads: dict[tuple[str, int], list[str]] = {}
        self.driver: dict[tuple[str, str], str] = {}
        self.load: dict[tuple[str, str], str] = {}
        for net_name, net in self.nets.items():
            if not net.get("drivers"):
                raise NetlistError(f"{net_name}: no driver")
            for raw in net["drivers"]:
                if "cell" in raw:
                    key = (raw["cell"], raw["pin"])
                    if key in self.driver:
                        raise NetlistError(f"{key}: multiple output nets")
                    if raw["pin"] not in self.cells[raw["cell"]]["pins"]["outs"]:
                        raise NetlistError(f"{key}: not a declared output")
                    self.driver[key] = net_name
                else:
                    key = _endpoint(raw, widths)
                    if key[0] not in self.inputs:
                        raise NetlistError(f"{key}: top output cannot drive a net")
                    self.top_drivers.setdefault(key, []).append(net_name)
            for raw in net.get("loads", ()):
                if "cell" in raw:
                    key = (raw["cell"], raw["pin"])
                    if key in self.load:
                        raise NetlistError(f"{key}: multiple input nets")
                    if raw["pin"] not in self.cells[raw["cell"]]["pins"]["ins"]:
                        raise NetlistError(f"{key}: not a declared input")
                    self.load[key] = net_name
                else:
                    key = _endpoint(raw, widths)
                    if key[0] not in self.outputs:
                        raise NetlistError(f"{key}: top input cannot load a net")
                    self.top_loads.setdefault(key, []).append(net_name)
        pdk = load_pdk(self.pdk, root=pdk_root)
        lib, liberty_cells = load_liberty(pdk.cell_lib_path)
        parts = build_parts(lib.name, liberty_cells, read_macros(pdk.cell_lef_path))
        kinds = {variant.cell: part for part in parts for variant in part.variants}
        library = Netlist.load(self.pdk, root=pdk_root)
        graphs: dict[str, CellGraph] = {}
        self.instances: dict[str, _Instance] = {}
        for name, cell in self.cells.items():
            kind = cell["kind"]
            if kind not in graphs:
                graphs[kind] = flatten(library, kind)
            graph = graphs[kind]
            if kind not in kinds:
                raise NetlistError(f"{self.pdk}/{kind}: no generated Liberty part")
            order = sequential_event_order(kinds[kind]) if kinds[kind].sequential else None
            self.instances[name] = _Instance(
                name, graph, SwitchSimulator(graph, max_iterations=max_iterations,
                                             event_order=order))
        self.sequential = tuple(
            name for name, cell in self.cells.items() if kinds[cell["kind"]].sequential)
        self._inputs: dict[tuple[str, int], Any] = {}
        self._cell_values: dict[tuple[str, str], str] = {}
        self._net_values: dict[str, str] = {}
        self._active: set[str] = set()
        self._cell_active: set[str] = set()
        self._event_index = 0
        self._consensus_active = False

    def _cell_inputs(self, name: str) -> dict[str, Any]:
        graph = self.instances[name].graph
        result = {}
        for pin in graph.inputs:
            net = self.load.get((name, pin))
            if net is None:
                raise NetlistError(f"{name}.{pin}: unconnected transistor input")
            result[pin] = self._net(net)
        return result

    def _step_cell(self, name: str, event_index: int) -> Snapshot:
        instance = self.instances[name]
        if name in self._cell_active:
            if name not in self.sequential:
                raise NetlistError(f"combinational cycle through mapped cell {name}")
            # A Q->D self-loop must not cause the instance to cache an event
            # while other non-feedback inputs are still being discovered.
            # Sample the previous settled output, not the output being
            # computed by this edge. Power-up output remains explicitly X.
            for pin in instance.graph.outputs:
                if (name, pin) not in self._cell_values:
                    previous = (instance.snapshot.outputs.get(pin, "X")
                                if instance.snapshot is not None else "X")
                    self._cell_values[(name, pin)] = previous
            return instance.snapshot
        self._cell_active.add(name)
        snapshot = instance.step(self._cell_inputs(name), event_index)
        self._cell_active.remove(name)
        for pin in instance.graph.outputs:
            self._cell_values[(name, pin)] = snapshot.outputs.get(pin, "X")
        return snapshot

    def _net(self, name: str) -> str:
        if name in self._net_values:
            return self._net_values[name]
        if name in self._active:
            # Re-entering a net that is still being resolved is a genuine
            # combinational cycle only when some cell driver is combinational.
            # A net driven solely by sequential cells carries registered state:
            # its value for this edge is the previously settled Q, never a
            # combinational cycle. This arises when one sequential instance's
            # sampled D reads another sequential's shared Q net while that net
            # is mid-resolution (Q -> combinational -> D hold path).
            drivers = self.nets[name]["drivers"]
            cell_drivers = [raw for raw in drivers if "cell" in raw]
            if cell_drivers and all(raw["cell"] in self.sequential for raw in cell_drivers):
                values = []
                for raw in drivers:
                    if "cell" not in raw:
                        values.append(self._inputs[_endpoint(raw, self.inputs | self.outputs)])
                        continue
                    instance = self.instances[raw["cell"]]
                    previous = (instance.snapshot.outputs.get(raw["pin"], "X")
                                if instance.snapshot is not None else "X")
                    self._cell_values.setdefault((raw["cell"], raw["pin"]), previous)
                    values.append(self._cell_values[(raw["cell"], raw["pin"])])
                driven = [item for item in values if item != "Z"]
                if not driven:
                    return "Z"
                return driven[0] if all(item == driven[0] for item in driven) else "X"
            raise NetlistError(f"combinational cycle through mapped net {name}")
        self._active.add(name)
        values = []
        for raw in self.nets[name]["drivers"]:
            if "cell" not in raw:
                values.append(self._inputs[_endpoint(raw, self.inputs | self.outputs)])
                continue
            key = (raw["cell"], raw["pin"])
            if key not in self._cell_values:
                self._step_cell(raw["cell"], self._event_index)
            values.append(self._cell_values.get(key, "X"))
        driven = [item for item in values if item != "Z"]
        if not driven:
            value = "Z"
        elif all(item == driven[0] for item in driven):
            # High-impedance drivers do not contend with an active driver.
            value = driven[0]
        else:
            # Do not conceal mapped 0/1 (or unknown/driven) contention as an
            # arbitrary driver choice.  Per-transistor strength is resolved
            # inside each instance, never by choosing a top-level driver.
            value = "X"
        self._active.remove(name)
        self._net_values[name] = value
        return value

    def _step_resolved(self, event: Mapping[str, Any]) -> dict[str, Any]:
        expected = {(name, lane) for name, width in self.inputs.items() for lane in range(width)}
        packed = dict(event)
        # Packed integers are convenient binary defaults for every lane.  An
        # explicitly named scalar lane is more specific and may carry X/Z;
        # preserve it before packed expansion instead of silently overwriting
        # the scalar stimulus with the packed default.
        scalar = {name: value for name, value in packed.items()
                  if re.fullmatch(r"(.+)\[(\d+)\]", name)}
        for name, width in self.inputs.items():
            if name not in packed:
                continue
            value = packed.pop(name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise NetlistError(f"packed input {name} must be an integer bit vector")
            if value < 0 or value >= (1 << width):
                raise NetlistError(f"packed input {name}={value} exceeds width {width}")
            for lane in range(width):
                packed[f"{name}[{lane}]"] = (value >> lane) & 1
        packed.update(scalar)
        normalized: dict[tuple[str, int], Any] = {}
        for raw_name, value in packed.items():
            match = re.fullmatch(r"(.+)\[(\d+)\]", raw_name)
            key = (match.group(1), int(match.group(2))) if match else (raw_name, 0)
            if key not in expected:
                raise NetlistError(f"unknown top-level input {raw_name}")
            normalized[key] = value
        if set(normalized) != expected:
            missing = sorted(f"{n}[{i}]" for n, i in expected - set(normalized))
            raise NetlistError(f"missing top-level inputs: {missing}")
        self._inputs = normalized
        self._cell_values = {}
        self._net_values = {}
        self._active = set()
        self._cell_active = set()
        # State-holding instances must see the new clock before downstream
        # combinational reads.  Their internal event deltas remain owned by
        # SwitchSimulator.run; no expected state is injected here.
        # Sample every sequential input before applying any edge. In
        # particular, Q->D feedback must see the previous settled Q. Publishing
        # each new Q immediately would both leave its primed net-cache entry
        # stale and make later registers race earlier ones on the same edge.
        pending: dict[str, dict[str, Any]] = {}
        # Mark every sequential cell active for the whole sampling pass. Any
        # Q read that reaches a sequential cell (directly or through a
        # combinational chain, including a shared Q net feeding another
        # register's D) is registered state and must return the previously
        # settled Q, not trigger a spurious combinational-cycle error. Only
        # genuinely combinational loops still raise.
        self._cell_active = set(self.sequential)
        try:
            for name in self.sequential:
                pending[name] = self._cell_inputs(name)
        finally:
            self._cell_active = set()
        # Discard combinational/net values derived from the old outputs. Seed
        # the new evaluation only with settled sequential outputs, so no
        # provisional feedback value can leak to a top-level read.
        self._cell_values = {}
        self._net_values = {}
        for name in self.sequential:
            instance = self.instances[name]
            snapshot = instance.step(pending[name], self._event_index)
            for pin in instance.graph.outputs:
                self._cell_values[(name, pin)] = snapshot.outputs.get(pin, "X")
        outputs = {}
        for name, width in self.outputs.items():
            for lane in range(width):
                nets = self.top_loads.get((name, lane), ())
                if not nets:
                    raise NetlistError(f"unconnected top-level output {name}[{lane}]")
                values = [self._net(net) for net in nets]
                key = name if width == 1 else f"{name}[{lane}]"
                outputs[key] = values[0] if all(v == values[0] for v in values) else "X"
        converged = all(i.snapshot is None or i.snapshot.converged for i in self.instances.values())
        row = {"index": self._event_index, "inputs": dict(event), "outputs": outputs,
               "converged": converged,
               "cell_outputs": {f"{name}.{pin}": value for (name, pin), value in self._cell_values.items()}}
        self._event_index += 1
        return row

    def step(self, event: Mapping[str, Any]) -> dict[str, Any]:
        """Settle one event, preserving shared top-level X correlation.

        A cell-local X enumeration cannot retain the identity of a top-level
        address bit shared by many cells.  For a bounded set of X inputs with
        clocks low, settle the event normally and then evaluate the complete
        mapped network once per binary assignment.  Only output/state consensus
        is reported; speculative sequential state is never committed.
        """
        if self._consensus_active:
            return self._step_resolved(event)
        packed = dict(event)
        scalar = {name: value for name, value in packed.items()
                  if re.fullmatch(r"(.+)\[(\d+)\]", name)}
        for name, width in self.inputs.items():
            if name in packed:
                value = packed.pop(name)
                if isinstance(value, bool) or not isinstance(value, int):
                    return self._step_resolved(event)
                if value < 0 or value >= (1 << width):
                    return self._step_resolved(event)
                for lane in range(width):
                    packed[f"{name}[{lane}]"] = (value >> lane) & 1
        packed.update(scalar)
        unknown = [name for name, value in packed.items()
                   if isinstance(value, str) and value.upper() == "X"]
        clock_edges = {(name, 0) for name in self.inputs
                       if name.lower() in {"clk", "clock"}}
        if (not unknown or len(unknown) > 4 or
                any(_endpoint({"pin": name}, self.inputs) in clock_edges and
                    str(value).upper() == "1" for name, value in packed.items())):
            return self._step_resolved(event)
        committed = self._step_resolved(event)
        saved = {name: (instance.previous, instance.previous_event_index, instance.snapshot,
                        None if instance.engine._stored is None else instance.engine._stored.copy(),
                        None if instance.engine._charge is None else instance.engine._charge.copy(),
                        None if instance.engine._last is None else instance.engine._last.copy())
                 for name, instance in self.instances.items()}
        saved_index = self._event_index
        rows = []
        self._consensus_active = True
        try:
            for assignment in range(1 << len(unknown)):
                binary = dict(packed)
                for bit, name in enumerate(unknown):
                    binary[name] = (assignment >> bit) & 1
                row = self._step_resolved(binary)
                if not row["converged"]:
                    return committed
                rows.append(row)
        finally:
            self._consensus_active = False
            for name, state in saved.items():
                instance = self.instances[name]
                (instance.previous, instance.previous_event_index, instance.snapshot, instance.engine._stored,
                 instance.engine._charge, instance.engine._last) = state
            self._event_index = saved_index
        def consensus(key: str) -> dict[str, str]:
            return {name: values[0] if all(value == values[0] for value in values) else "X"
                    for name in rows[0][key]
                    for values in ([row[key][name] for row in rows],)}
        return {"index": committed["index"], "inputs": dict(committed["inputs"]),
                "outputs": consensus("outputs"), "converged": True,
                "cell_outputs": consensus("cell_outputs")}

    def run(self, events: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
        rows = [self.step(event) for event in events]
        return {"pdk": self.pdk, "events": rows, "event_count": len(rows),
                "converged": all(row["converged"] for row in rows),
                "ok": all(row["converged"] for row in rows),
                "initialization": "transistor power-up X; no architectural state injection"}


def simulate_mapped(document: str | Path | Mapping[str, Any], events: Iterable[Mapping[str, Any]], *,
                    pdk_root: str | Path | None = None, max_iterations: int = 200) -> dict[str, Any]:
    if isinstance(document, (str, Path)):
        document = json.loads(Path(document).read_text())
    return MappedDesignSimulator(document, pdk_root=pdk_root, max_iterations=max_iterations).run(events)
