"""Deterministic rise/fall static timing graph for pijl cell netlists."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
from pathlib import Path
from typing import Any, Iterable

from .model import Arc, TimingError, TimingLibrary, load_for_pdk
from .parasitics import RCNetwork, read_parasitics

_CARTOONS = {
    "AND": (("a", "b"), ("out",)), "BUF": (("a",), ("out",)),
    "NAND": (("a", "b"), ("out",)), "NOT": (("a",), ("out",)),
    "OR": (("a", "b"), ("out",)), "TRI": (("a", "en"), ("out",)),
    "XOR": (("a", "b"), ("out",)),
}


def _finite(value: Any, name: str, *, nonnegative: bool = True) -> float:
    if isinstance(value, bool):
        raise TimingError(f"{name} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise TimingError(f"{name} must be a finite number") from exc
    if not math.isfinite(result) or (nonnegative and result < 0):
        raise TimingError(f"{name} must be {'nonnegative and ' if nonnegative else ''}finite")
    return result


def _ports(values: Iterable[Any]) -> tuple[str, ...]:
    result = []
    for value in values:
        name = value.get("name") if isinstance(value, dict) else value
        if not isinstance(name, str) or not name:
            raise TimingError("top-level ports need nonempty names")
        result.append(name)
    return tuple(result)


def _ref_name(ref: dict[str, Any]) -> str:
    cell, pin = ref.get("cell"), ref.get("pin")
    if not isinstance(pin, str) or not pin:
        raise TimingError(f"invalid net endpoint {ref!r}")
    return f"{cell}.{pin}" if cell is not None else pin


@dataclass(frozen=True, slots=True)
class Netlist:
    name: str
    cells: dict[str, str]
    cell_pins: dict[str, tuple[tuple[str, ...], tuple[str, ...]]]
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    # net -> (driver node or None, sorted load nodes)
    nets: dict[str, tuple[str | None, tuple[str, ...]]]
    cartoons: frozenset[str]
    port_widths: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any], library: TimingLibrary | None = None) -> "Netlist":
        if not isinstance(data, dict):
            raise TimingError("netlist must be a JSON object")
        cells: dict[str, str] = {}
        pins: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {}
        cartoons: set[str] = set()
        for item in data.get("cells", ()):
            name, kind = item.get("id"), item.get("kind")
            if not isinstance(name, str) or not name or name in cells:
                raise TimingError(f"invalid or duplicate cell id {name!r}")
            if not isinstance(kind, str) or not kind:
                raise TimingError(f"{name}: cell kind is required")
            cells[name] = kind
            if kind in _CARTOONS:
                cartoons.add(name)
                ins, outs = _CARTOONS[kind]
            else:
                declared = item.get("pins") or {}
                ins = tuple(declared.get("ins", ()))
                outs = tuple(declared.get("outs", ()))
            pins[name] = (tuple(ins), tuple(outs))
        if library is not None:
            for name, kind in cells.items():
                if name in cartoons:
                    continue
                cell = library.cell(kind)
                pins[name] = (tuple(pin for pin, group in cell.pins.items() if group.get("direction") == "input"),
                              tuple(pin for pin, group in cell.pins.items() if group.get("direction") == "output"))
        input_items, output_items = data.get("inputs", ()), data.get("outputs", ())
        inputs, outputs = _ports(input_items), _ports(output_items)
        port_widths = {}
        for item in (*input_items, *output_items):
            if isinstance(item, dict):
                width = item.get("width", 1)
                if isinstance(width, bool) or not isinstance(width, int) or width < 1:
                    raise TimingError(f"{item.get('name')}: port width must be a positive integer")
                port_widths[item["name"]] = width
        nets: dict[str, tuple[str | None, tuple[str, ...]]] = {}
        for item in data.get("nets", ()):
            name = item.get("name")
            if not isinstance(name, str) or not name or name in nets:
                raise TimingError(f"invalid or duplicate net name {name!r}")
            drivers = [_ref_name(ref) for ref in item.get("drivers", ())]
            loads = tuple(sorted({_ref_name(ref) for ref in item.get("loads", ())}))
            if len(drivers) > 1:
                raise TimingError(f"{name}: multiple drivers require a resolved driver model")
            nets[name] = (drivers[0] if drivers else None, loads)
        return cls(str(data.get("name") or "design"), cells, pins, inputs, outputs,
                   nets, frozenset(cartoons), port_widths)

    @classmethod
    def read(cls, path: str | Path, library: TimingLibrary | None = None) -> "Netlist":
        with open(path, encoding="utf-8") as stream:
            return cls.from_dict(json.load(stream), library)


@dataclass(slots=True)
class Transition:
    arrival: float
    slew: float
    predecessor: dict[str, Any] | None = None
    cartoon: bool = False
    table_slew: bool = False


@dataclass(slots=True)
class PinState:
    rise: Transition | None = None
    fall: Transition | None = None

    def get(self, transition: str) -> Transition | None:
        return self.rise if transition == "rise" else self.fall

    def set(self, transition: str, value: Transition) -> None:
        if transition == "rise":
            self.rise = value
        else:
            self.fall = value


@dataclass(slots=True)
class _Engine:
    netlist: Netlist
    library: TimingLibrary
    parasitics: dict[str, tuple[float, float]]
    distributed_parasitics: dict[str, RCNetwork]
    input_slew: dict[str, float]
    output_loads: dict[str, float]
    clock_slew: float
    latest: bool = field(default=True, kw_only=True)
    states: dict[str, PinState] = field(default_factory=dict)
    arcs: list[dict[str, Any]] = field(default_factory=list)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    net_loads: dict[str, float] = field(default_factory=dict)
    wire_delays: dict[tuple[str, str], float] = field(default_factory=dict)
    coupling_records: int = 0
    coupling_timing_records: int = 0
    output_nets: dict[str, str] = field(default_factory=dict, init=False)
    input_nets: dict[str, tuple[str, ...]] = field(default_factory=dict, init=False)
    cell_output_nets: dict[str, tuple[str, ...]] = field(default_factory=dict, init=False)
    _diagnostic_keys: set[str] = field(default_factory=set, init=False)

    def __post_init__(self) -> None:
        # Net membership is invariant during analysis. Index it once instead
        # of scanning the whole design for every pin and Liberty table lookup.
        for name, (driver, loads) in self.netlist.nets.items():
            if driver is not None:
                if driver in self.output_nets:
                    raise TimingError(f"{driver}: drives more than one net")
                self.output_nets[driver] = name
                cell = driver.rsplit(".", 1)[0] if "." in driver else None
                if cell is not None:
                    self.cell_output_nets.setdefault(cell, ())
                    self.cell_output_nets[cell] += (name,)
            for load in loads:
                # A mapped feedback pin may legitimately have both a primary
                # input and a cell-output source. Preserve every source net;
                # propagate_nets still chooses the maximum arriving state.
                self.input_nets[load] = self.input_nets.get(load, ()) + (name,)


        if self.coupling_timing_records:
            self.diagnostic(
                "coupling_worst_case_miller",
                "Extracted coupling capacitors use conservative opposite-switching 2*abs(C) at each surviving timing endpoint",
                capacitor_count=self.coupling_records,
                timing_net_capacitor_count=self.coupling_timing_records)
        fixed_supply_records = self.coupling_records - self.coupling_timing_records
        if fixed_supply_records:
            self.diagnostic(
                "coupling_fixed_supply_only",
                "Source coupling between excluded supply trees is retained in accounting but loads no logical timing net",
                capacitor_count=fixed_supply_records)

    def diagnostic(self, code: str, message: str, **details: Any) -> None:
        item = {"code": code, "message": message, **details}
        key = json.dumps(item, sort_keys=True)
        if key not in self._diagnostic_keys:
            self._diagnostic_keys.add(key)
            self.diagnostics.append(item)

    def output_net(self, node: str) -> str | None:
        return self.output_nets.get(node)

    def driver_net(self, node: str) -> str | None:
        names = self.input_nets.get(node, ())
        return names[0] if names else None

    def calculate_loads(self) -> None:
        for name, (driver, loads) in self.netlist.nets.items():
            resistance, wire_cap = self.parasitics.get(name, (0.0, 0.0))
            distributed = self.distributed_parasitics.get(name)
            load = wire_cap
            terminal_capacitance: dict[str, float] = {}
            if distributed is not None:
                load = distributed.total_capacitance_f
            for node in loads:
                if "." not in node:
                    capacitance = self.output_loads.get(node, 0.0)
                else:
                    cell_name, pin = node.rsplit(".", 1)
                    capacitance = (0.0 if cell_name in self.netlist.cartoons else
                                   self.library.pin_capacitance(self.netlist.cells[cell_name], pin))
                load += capacitance
                if distributed is not None:
                    if node in distributed.terminals:
                        terminal_capacitance[node] = capacitance
                else:
                    self.wire_delays[(name, node)] = resistance * (capacitance + wire_cap / 2.0)
            if distributed is not None:
                delays = distributed.terminal_delays(terminal_capacitance)
                for node in loads:
                    if node in delays:
                        self.wire_delays[(name, node)] = delays[node]
            self.net_loads[name] = load
            if driver is None and name not in self.parasitics:
                pass

    def dependencies(self) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
        forward = {name: set() for name in self.netlist.cells}
        reverse = {name: set() for name in self.netlist.cells}
        for driver, loads in self.netlist.nets.values():
            if driver is None or "." not in driver:
                continue
            source = driver.rsplit(".", 1)[0]
            if self._sequential(source):
                continue
            for load in loads:
                if "." not in load:
                    continue
                target = load.rsplit(".", 1)[0]
                if source != target and not self._sequential(target):
                    forward[source].add(target)
                    reverse[target].add(source)
                elif source == target:
                    forward[source].add(target)
        return forward, reverse

    def _sequential(self, cell: str) -> bool:
        return cell not in self.netlist.cartoons and self.library.is_sequential(self.netlist.cells[cell])

    def _latch(self, cell: str) -> bool:
        return self._sequential(cell) and self.library.is_latch(self.netlist.cells[cell])

    def loop_components(self, forward: dict[str, set[str]]) -> list[list[str]]:
        # Tarjan SCC: loops are removed as whole components, never broken at an
        # arbitrary edge.  Sorting makes component and diagnostic order stable.
        index = 0
        indices: dict[str, int] = {}
        low: dict[str, int] = {}
        stack: list[str] = []
        on_stack: set[str] = set()
        components: list[list[str]] = []

        def visit(node: str) -> None:
            nonlocal index
            indices[node] = low[node] = index
            index += 1
            stack.append(node)
            on_stack.add(node)
            for target in sorted(forward[node]):
                if target not in indices:
                    visit(target)
                    low[node] = min(low[node], low[target])
                elif target in on_stack:
                    low[node] = min(low[node], indices[target])
            if low[node] == indices[node]:
                component = []
                while True:
                    member = stack.pop()
                    on_stack.remove(member)
                    component.append(member)
                    if member == node:
                        break
                component.sort()
                if len(component) > 1 or component[0] in forward[component[0]]:
                    components.append(component)

        for node in sorted(forward):
            if node not in indices:
                visit(node)
        components.sort()
        return components

    def _load_for_arc(self, net: str | None, output_transition: str,
                      sense: str) -> float:
        """Select receiving-pin capacitance from the propagated input edge."""
        if net is None or net not in self.net_loads:
            return 0.0
        _, loads = self.netlist.nets[net]
        # Liberty edge capacitance is indexed by the *driver's* output edge;
        # it is not the logical edge after a receiving inverter.  OpenSTA uses
        # the same convention for lumped-cap load accounting.
        input_transition = output_transition
        result = self.net_loads[net]
        for node in loads:
            if "." not in node:
                continue
            cell_name, pin = node.rsplit(".", 1)
            if cell_name in self.netlist.cartoons:
                continue
            scalar = self.library.pin_capacitance(self.netlist.cells[cell_name], pin)
            edge = self.library.pin_capacitance_for_transition(
                self.netlist.cells[cell_name], pin, input_transition)
            result += edge - scalar
        return result

    def _arc_candidates(self, cell: str, output: str, related: str,
                        launch: PinState, load: float, launch_slew: float | None = None,
                        base_arrival: float | None = None, wire_delay: float = 0.0) -> list[tuple[str, Transition, Arc, tuple[str, ...]]]:
        kind = self.netlist.cells[cell]
        candidates = []
        for arc in self.library.arcs.get((kind, output), ()):
            if arc.related_pin != related or not arc.propagating:
                continue
            input_transitions = ("rise", "fall")
            if arc.timing_type == "rising_edge":
                input_transitions = ("rise",)
            elif arc.timing_type == "falling_edge":
                input_transitions = ("fall",)
            for input_transition in input_transitions:
                source = launch.get(input_transition)
                if source is None:
                    continue
                if launch_slew is None:
                    input_slew = source.slew
                    arrival = source.arrival
                    cartoon = source.cartoon
                else:
                    input_slew = launch_slew
                    arrival = base_arrival if base_arrival is not None else 0.0
                    cartoon = False
                senses = ({"positive_unate": {"rise": "rise", "fall": "fall"},
                           "negative_unate": {"rise": "fall", "fall": "rise"}}
                          .get(arc.sense, {"rise": "rise", "fall": "rise"}))
                output_transitions = {senses[input_transition]}
                if arc.sense not in {"positive_unate", "negative_unate"}:
                    output_transitions = {"rise", "fall"}
                # Liberty edge-specific combinational arcs restrict the
                # output edge, independently of timing_sense.  Treating them
                # like unrestricted sequential-edge arcs would discard real
                # combinational paths merely because only one table exists.
                if arc.timing_type in {"combinational_rise", "combinational_fall"}:
                    output_transitions &= {arc.timing_type.rsplit("_", 1)[1]}
                for output_transition in sorted(output_transitions):
                    delay_table = arc.delay.get(f"cell_{output_transition}")
                    if delay_table is None:
                        continue
                    arc_load = self._load_for_arc(self.output_net(f"{cell}.{output}"),
                                                  output_transition, arc.sense)
                    delay = self.library.table_seconds(delay_table, input_slew, arc_load)
                    transition_table = arc.transition.get(f"{output_transition}_transition")
                    transition = (self.library.table_seconds(transition_table, input_slew, arc_load)
                                  if transition_table is not None else None)
                    extrapolated = tuple(sorted(set(delay.extrapolated) |
                                                (set(transition.extrapolated) if transition else ())))
                    predecessor = {
                        "previous": source.predecessor,
                        "from": f"{cell}.{related}", "to": f"{cell}.{output}",
                        "input_transition": input_transition,
                        "output_transition": output_transition,
                        "delay_s": delay.value, "cell": kind,
                        "timing_type": arc.timing_type, "conditional": arc.conditional,
                        "table_slew_s": transition.value if transition else None,
                        "extrapolated": list(extrapolated),
                    }
                    # ``source`` already includes the distributed input wire
                    # delay and its predecessor.  Adding ``wire_delay`` again
                    # would double-count that RC in the cell's arrival.
                    value = Transition(arrival + delay.value,
                                       transition.value if transition else input_slew,
                                       predecessor, cartoon or cell in self.netlist.cartoons,
                                       transition is not None)
                    candidates.append((output_transition, value, arc, extrapolated))
        return candidates

    def _choose(self, state: PinState, candidates: list[tuple[str, Transition, Arc, tuple[str, ...]]]) -> None:
        for transition, value, arc, extrapolated in sorted(candidates, key=lambda item: (
                item[0], -item[1].arrival if self.latest else item[1].arrival, str(item[1].predecessor))):
            previous = state.get(transition)
            selected = previous is None or (value.arrival > previous.arrival if self.latest
                                            else value.arrival < previous.arrival)
            if selected:
                state.set(transition, value)
            if selected:
                self.arcs.append({"cell": arc.cell, **{k: v for k, v in value.predecessor.items() if k != "previous"},
                                  "arrival_s": value.arrival, "slew_s": value.slew})
            if extrapolated:
                self.diagnostic("table_extrapolation", "Liberty lookup extrapolated beyond its characterized axes",
                                cell=arc.cell, output=arc.output, related_pin=arc.related_pin,
                                axes=list(extrapolated))
            if arc.conditional:
                self.diagnostic("conditional_arc", "Conditional Liberty arc included conservatively; Boolean condition was not evaluated",
                                cell=arc.cell, output=arc.output, related_pin=arc.related_pin)

    def _wire_rc_slew(self, delay: float, transition: str) -> float:
        """First-order RC transition in the Liberty table slew domain."""
        if delay == 0.0:
            return 0.0
        lower = self.library.thresholds[f"slew_lower_threshold_pct_{transition}"]
        upper = self.library.thresholds[f"slew_upper_threshold_pct_{transition}"]
        if not 0.0 <= lower < upper < 100.0:
            raise TimingError(f"invalid Liberty {transition} slew thresholds: {lower}, {upper}")
        return delay * math.log((100.0 - lower) / (100.0 - upper))

    def initialize(self) -> None:
        driven_nodes = {driver for driver, _ in self.netlist.nets.values()
                        if driver is not None}
        for port in self.netlist.inputs:
            slew = self.input_slew.get(port, self.input_slew.get("*", 0.0))
            # Mapped designs retain a logical vector port name but use one
            # physical driver per lane (a[0], a[1], ...).  Discover the lanes
            # from actual net drivers, not from an optional width annotation.
            # Keep the bare node as well for scalar ports and direct aliases.
            nodes = {port} if port in driven_nodes else set()
            prefix = port + "["
            nodes.update(node for node in driven_nodes if node.startswith(prefix) and node.endswith("]"))
            if not nodes:
                self.diagnostic("undriven_primary_input",
                                f"{port}: primary input has no driven net", port=port)
            for node in sorted(nodes):
                self.states[node] = PinState(Transition(0.0, slew),
                                             Transition(0.0, slew))
        for cell, kind in sorted(self.netlist.cells.items()):
            if not self._sequential(cell) or self._latch(cell):
                # Edge-triggered outputs are path startpoints. A transparent
                # latch output is instead derived from its available data and
                # enable inputs below, rather than inventing an enable launch
                # at time zero when that enable is not a primary clock input.
                continue
            for output in self.netlist.cell_pins[cell][1]:
                state = PinState()
                launch = PinState(Transition(0.0, self.clock_slew), Transition(0.0, self.clock_slew))
                related_pins = sorted({arc.related_pin for arc in self.library.arcs.get((kind, output), ())
                                       if arc.sequential_launch})
                net = self.output_net(f"{cell}.{output}")
                load = self.net_loads.get(net, 0.0) if net else 0.0
                for related in related_pins:
                    candidates = self._arc_candidates(cell, output, related, launch, load,
                                                      launch_slew=self.clock_slew, base_arrival=0.0)
                    self._choose(state, candidates)
                self.states[f"{cell}.{output}"] = state
                if not related_pins:
                    self.diagnostic("missing_clock_to_q", f"{cell}.{output}: no sequential launch arc", cell=cell, pin=output)

    def propagate_cell(self, cell: str) -> None:
        kind = self.netlist.cells[cell]
        if cell in self.netlist.cartoons:
            self.diagnostic("cartoon_no_real_delay", f"{cell}: generic Boolean cell has zero real delay", cell=cell)
            ins, outs = self.netlist.cell_pins[cell]
            for output in outs:
                net = self.output_net(f"{cell}.{output}")
                candidates = []
                for related in ins:
                    state = self.states.get(f"{cell}.{related}")
                    if state is None:
                        continue
                    for transition in ("rise", "fall"):
                        source = state.get(transition)
                        if source is None:
                            continue
                        wire = self.wire_delays.get((net, f"{cell}.{related}"), 0.0) if net else 0.0
                        for output_transition in ("rise", "fall"):
                            predecessor = {"from": f"{cell}.{related}", "to": f"{cell}.{output}",
                                           "input_transition": transition, "output_transition": output_transition,
                                           "delay_s": 0.0, "cell": kind, "timing_type": "cartoon",
                                           "conditional": False, "extrapolated": []}
                            candidates.append((output_transition, Transition(source.arrival, source.slew, predecessor, True), None, ()))
                state = PinState()
                for output_transition, value, _, _ in candidates:
                    previous = state.get(output_transition)
                    if previous is None or (value.arrival > previous.arrival if self.latest
                                            else value.arrival < previous.arrival):
                        state.set(output_transition, value)
                self.states[f"{cell}.{output}"] = state
            return
        for output in self.netlist.cell_pins[cell][1]:
            net = self.output_net(f"{cell}.{output}")
            load = self.net_loads.get(net, 0.0) if net else 0.0
            state = PinState()
            related_pins = sorted({arc.related_pin for arc in self.library.arcs.get((kind, output), ())
                                   if arc.propagating and (self._latch(cell) or not arc.sequential_launch)})
            for related in related_pins:
                source_node = f"{cell}.{related}"
                source = self.states.get(source_node)
                if source is None:
                    continue
                input_net = self.driver_net(source_node)
                wire = self.wire_delays.get((input_net, source_node), 0.0) if input_net else 0.0
                candidates = self._arc_candidates(cell, output, related, source, load, wire_delay=wire)
                self._choose(state, candidates)
            if not related_pins:
                self.diagnostic("missing_timing_arc", f"{cell}.{output}: no combinational propagation arc", cell=cell, pin=output)
            self.states[f"{cell}.{output}"] = state

    def propagate_nets(self, only_nets: Iterable[str] | None = None) -> None:
        items = (sorted(self.netlist.nets.items()) if only_nets is None else
                 ((name, self.netlist.nets[name]) for name in only_nets))
        for net, (driver, loads) in items:
            if driver is None:
                continue
            source = self.states.get(driver)
            if source is None:
                continue
            for load in loads:
                delay = self.wire_delays.get((net, load), 0.0)
                values = {}
                for transition in ("rise", "fall"):
                    value = source.get(transition)
                    if value is None:
                        continue
                    # The Elmore value is the first-order time constant at this
                    # sink, including branch resistances and this net's bounded
                    # Miller capacitance.  Propagating only its arrival
                    # increment but reusing the driver's slew made every
                    # downstream Liberty lookup independent of wire RC.  For a
                    # first-order exponential, the table-domain transition is
                    # tau*ln((100-low)/(100-high)); add it to the incoming
                    # transition as an explicit approximation rather than
                    # pretending to recover the waveform.
                    rc_slew = self._wire_rc_slew(delay, transition)
                    wire_slew = value.slew + rc_slew
                    predecessor = None
                    if delay:
                        predecessor = {"from": driver, "to": load, "input_transition": transition,
                                       "output_transition": transition, "delay_s": delay,
                                       "cell": None, "timing_type": ("distributed_elmore_wire" if net in self.distributed_parasitics
                                           else "lumped_elmore_wire"),
                                       "conditional": False, "extrapolated": [],
                                       "driver_table_slew_s": value.slew if value.table_slew else None,
                                       "driver_slew_s": value.slew,
                                       "rc_slew_s": rc_slew, "slew_s": wire_slew,
                                       "output_slew_s": (self.library.output_slew_s(wire_slew)
                                                         if value.table_slew else wire_slew)}
                        if value.predecessor:
                            predecessor["previous"] = value.predecessor
                        self.arcs.append({key: item for key, item in predecessor.items()
                                          if key not in {"previous", "conditional", "extrapolated"}} |
                                         {"arrival_s": value.arrival + delay})
                    values[transition] = Transition(value.arrival + delay, wire_slew,
                                                    predecessor or value.predecessor, value.cartoon,
                                                    value.table_slew)
                existing = self.states.get(load, PinState())
                for transition, value in values.items():
                    previous = existing.get(transition)
                    if previous is None or (value.arrival >= previous.arrival if self.latest
                                            else value.arrival <= previous.arrival):
                        existing.set(transition, value)
                self.states[load] = existing
            for output in self.netlist.outputs:
                if net == output and output not in loads:
                    existing_output = self.states.get(output, PinState())
                    for transition in ("rise", "fall"):
                        value = source.get(transition)
                        if value is not None:
                            existing_output.set(transition, value)
                    self.states[output] = existing_output

    def run(self, clock_period: float | None) -> dict[str, Any]:
        self.calculate_loads()
        forward, reverse = self.dependencies()
        loops = self.loop_components(forward)
        looped = {cell for component in loops for cell in component}
        for component in loops:
            self.diagnostic("combinational_loop", "Combinational loop detected; no arbitrary loop edge was broken",
                            cells=component)
        self.initialize()
        remaining = {node: len([item for item in reverse[node] if item not in looped])
                     for node in self.netlist.cells if node not in looped and (not self._sequential(node) or self._latch(node))}
        ready = sorted(node for node, count in remaining.items() if count == 0)
        processed = []
        # Seed only primary-input and sequential-output nets. Thereafter each
        # cell is evaluated exactly once in topological order and immediately
        # propagates its own outputs. Re-evaluating the whole design after
        # every level made acyclic STA quadratic in cell count.
        self.propagate_nets(net for net, (driver, _) in self.netlist.nets.items()
                            if driver is not None and driver in self.states)
        while ready:
            node = ready.pop(0)
            self.propagate_cell(node)
            processed.append(node)
            self.propagate_nets(self.cell_output_nets.get(node, ()))
            for target in sorted(forward[node]):
                if target not in remaining:
                    continue
                remaining[target] -= 1
                if remaining[target] == 0:
                    ready.append(target)
                    ready.sort()
        return self.report(clock_period, loops) if self.latest else self.minimum_report(clock_period)

    def minimum_report(self, clock_period: float | None) -> dict[str, Any]:
        """Earliest-data hold analysis on the same graph and characterized RC.

        This deliberately uses zero-cycle, same-edge checks with zero skew and
        uncertainty.  Those are analysis assumptions, not extra Liberty data;
        recovery/removal and pulse-width checks remain separate constraints.
        """
        checks = []
        for (kind, endpoint), arcs in sorted(self.library.arcs.items()):
            setup_arcs = [arc for arc in arcs if arc.timing_type.startswith("setup_")]
            if not setup_arcs:
                continue
            cells = sorted(cell for cell, cell_kind in self.netlist.cells.items()
                           if cell_kind == kind and not self._latch(cell))
            hold_arcs = [arc for arc in arcs if arc.timing_type.startswith("hold_")]
            for cell in cells:
                for transition in ("rise", "fall"):
                    source = self.states.get(f"{cell}.{endpoint}")
                    final = None if source is None else source.get(transition)
                    path = self._path(final, f"{cell}.{endpoint}", transition)
                    if path is None:
                        checks.append({"endpoint": f"{cell}.{endpoint}", "transition": transition,
                                       "status": "unknown", "arrival_s": None, "hold_s": None,
                                       "slack_s": None, "reason": "no earliest data path"})
                        continue
                    candidates = []
                    for arc in hold_arcs:
                        table = arc.constraint.get(f"{transition}_constraint")
                        if table is None:
                            continue
                        lookup = self.library.table_seconds(table, final.slew, self.clock_slew)
                        candidates.append((lookup.value, arc, lookup.extrapolated))
                    if not candidates:
                        checks.append({"endpoint": f"{cell}.{endpoint}", "transition": transition,
                                       "status": "unsupported", "arrival_s": final.arrival,
                                       "hold_s": None, "slack_s": None,
                                       "reason": "no hold table for this data transition"})
                        continue
                    # Hold slack = earliest arrival - required hold.  The most
                    # pessimistic hold requirement for a fixed data slew is its
                    # maximum characterized table value, independent of whether
                    # launch propagation selected earliest or latest.
                    hold, arc, extrapolated = max(candidates, key=lambda item: item[0])
                    path.update(hold_s=hold, slack_s=final.arrival - hold,
                                hold_extrapolated=list(extrapolated), hold_conditional=arc.conditional,
                                hold_timing_type=arc.timing_type, status="checked")
                    checks.append(path)
        worst = [check["slack_s"] for check in checks if check["slack_s"] is not None]
        return {"format": "pijl-silicon-sta-hold", "version": 1,
                "analysis": "minimum", "clock_period_s": clock_period,
                "hold_checks": checks,
                "worst_hold_slack_s": min(worst) if worst else None,
                "diagnostics": self.diagnostics}

    def _path(self, final: Transition | None, endpoint: str, transition: str) -> dict[str, Any] | None:
        if final is None:
            return None
        arcs = []
        seen = set()
        current = final.predecessor
        while current is not None and id(current) not in seen:
            seen.add(id(current))
            arcs.append({key: value for key, value in current.items() if key != "previous"})
            current = current.get("previous")
        arcs.reverse()
        start = arcs[0]["from"] if arcs else endpoint
        launch_delay = sum(arc["delay_s"] for arc in arcs if arc["timing_type"] in {"rising_edge", "falling_edge"})
        # Include net/wire arcs that precede the first recorded cell arc.
        start = arcs[0]["from"] if arcs else endpoint
        return {"startpoint": start, "endpoint": endpoint, "transition": transition,
                "arrival_s": final.arrival,
                "slew_s": (self.library.output_slew_s(final.slew)
                           if final.table_slew else final.slew),
                "table_slew_s": final.slew if final.table_slew else None,
                "contains_cartoon": final.cartoon, "cartoon": final.cartoon, "launch_delay_s": launch_delay, "arcs": arcs}

    def report(self, clock_period: float | None, loops: list[list[str]]) -> dict[str, Any]:
        pin_report = {}
        for node in sorted(self.states):
            state = self.states[node]
            pin_report[node] = {transition: (None if state.get(transition) is None else {
                "arrival_s": state.get(transition).arrival,
                "slew_s": (self.library.output_slew_s(state.get(transition).slew)
                           if state.get(transition).table_slew else state.get(transition).slew),
            }) for transition in ("rise", "fall")}
        candidates = []
        for node, state in self.states.items():
            for transition in ("rise", "fall"):
                path = self._path(state.get(transition), node, transition)
                if path is not None:
                    candidates.append(path)
        output_nodes = {}
        for port in self.netlist.outputs:
            width = self.netlist.port_widths.get(port, 1)
            output_nodes[port] = ([port] if width == 1 else
                                  [f"{port}[{lane}]" for lane in range(width)])
        output_candidates = [path for path in candidates
                             if any(path["endpoint"] in nodes for nodes in output_nodes.values())]
        # A primary input timed back to itself is not a design critical path.
        # Keep direct input-to-output connections (a legitimate zero-delay
        # connection), but never use unconsumed input states as a fallback
        # when no output or sequential endpoint was reached.
        timed_candidates = [path for path in candidates
                            if path["arcs"] or path["contains_cartoon"]]
        candidates = output_candidates or timed_candidates
        candidates.sort(key=lambda path: (-path["arrival_s"], path["endpoint"], path["transition"]))
        reachable_nodes = {path["endpoint"] for path in output_candidates}
        reachable_outputs = sorted(port for port, nodes in output_nodes.items()
                                   if all(node in reachable_nodes for node in nodes))
        partially_reachable_outputs = sorted(
            port for port, nodes in output_nodes.items()
            if any(node in reachable_nodes for node in nodes)
            and not all(node in reachable_nodes for node in nodes))
        unreachable_outputs = [name for name, nodes in output_nodes.items()
                               if not any(node in reachable_nodes for node in nodes)]
        for output in unreachable_outputs:
            self.diagnostic("unreachable_output",
                            f"{output}: no timing path reaches this output; missing paths are not zero delay",
                            output=output)
        if self.netlist.outputs and (unreachable_outputs or partially_reachable_outputs):
            self.diagnostic("incomplete_path_coverage",
                            "Some primary outputs have no timing path; critical delay/frequency coverage is incomplete",
                            reachable_outputs=reachable_outputs,
                            unreachable_outputs=unreachable_outputs,
                            partially_reachable_outputs=partially_reachable_outputs)
        sequential_paths = []
        for cell, kind in sorted(self.netlist.cells.items()):
            if not self._sequential(cell):
                continue
            for data_pin in self.netlist.cell_pins[cell][0]:
                node = f"{cell}.{data_pin}"
                setup_arcs = [arc for (arc_cell, output), arcs in self.library.arcs.items()
                              if arc_cell == kind and output == data_pin for arc in arcs
                              if arc.timing_type.startswith("setup")]
                if not setup_arcs:
                    continue
                state = self.states.get(node, PinState())
                for transition in ("rise", "fall"):
                    path = self._path(state.get(transition), node, transition)
                    if path is None:
                        continue
                    setup_values = []
                    for arc in setup_arcs:
                        table = arc.constraint.get(f"{transition}_constraint")
                        if table is None:
                            continue
                        lookup = self.library.table_seconds(
                            table,
                            (path["table_slew_s"] if path["table_slew_s"] is not None
                             else path["slew_s"]), self.clock_slew)
                        setup_values.append((lookup.value, arc, lookup.extrapolated))
                    if not setup_values:
                        continue
                    setup, arc, extrapolated = max(setup_values, key=lambda item: item[0])
                    latch = self._latch(cell)
                    required_period = None if latch else path["arrival_s"] + setup
                    self.arcs.append({"cell": kind, "from": f"{cell}.{arc.related_pin}",
                                      "to": node, "input_transition": transition,
                                      "output_transition": transition, "delay_s": setup,
                                      "slew_s": self.clock_slew, "table_slew_s": None,
                                      "arrival_s": path["arrival_s"] + setup,
                                      "timing_type": arc.timing_type, "conditional": arc.conditional,
                                      "extrapolated": list(extrapolated), "constraint": True})
                    if extrapolated:
                        self.diagnostic("table_extrapolation", "Liberty setup lookup extrapolated beyond its characterized axes",
                                        cell=kind, output=data_pin, related_pin=arc.related_pin,
                                        axes=list(extrapolated))
                    path.update(setup_s=setup, required_period_s=required_period,
                                slack_s=None if clock_period is None or latch else clock_period - path["arrival_s"] - setup,
                                setup_extrapolated=list(extrapolated), setup_conditional=arc.conditional,
                                latch=latch,
                                timing_assumption=("transparent latch: no time borrowing/window constraints; arrival+setup is not a max-clock bound" if latch else None))
                    sequential_paths.append(path)
        setup_checks = sorted({
            (f"{cell}.{pin}", transition.rsplit("_", 1)[0])
            for (kind, pin), arcs in self.library.arcs.items()
            for arc in arcs if arc.timing_type.startswith("setup_")
            for transition, table in arc.constraint.items()
            if table is not None
            for cell, cell_kind in self.netlist.cells.items()
            if cell_kind == kind and not self._latch(cell)})
        setup_endpoints = sorted({endpoint for endpoint, _ in setup_checks})
        bounded = [path for path in sequential_paths if path["required_period_s"] is not None]
        covered_checks = {(item["endpoint"], item["transition"]) for item in bounded}
        missing_checks = [{"endpoint": endpoint, "transition": transition}
                          for endpoint, transition in setup_checks
                          if (endpoint, transition) not in covered_checks]
        covered_endpoints = {item["endpoint"] for item in bounded}
        missing_endpoints = sorted({item["endpoint"] for item in missing_checks})
        for endpoint in missing_endpoints:
            self.diagnostic("missing_setup_path",
                            f"{endpoint}: one or more characterized data transitions have no launch-to-setup timing path; whole-design max clock is unknown",
                            endpoint=endpoint)
        setup_coverage = {"status": "complete" if not missing_checks else "incomplete",
                          "expected_endpoints": setup_endpoints,
                          "covered_endpoints": sorted(covered_endpoints & set(setup_endpoints)),
                          "missing_endpoints": missing_endpoints,
                          "missing_checks": missing_checks}
        bounded.sort(key=lambda path: (-path["required_period_s"], path["endpoint"], path["transition"]))
        required = bounded[0]["required_period_s"] if bounded and not missing_checks else None
        critical = bounded[0] if bounded else (candidates[0] if candidates else None)
        if critical is None and (self.netlist.cells or self.netlist.outputs):
            self.diagnostic("no_critical_path",
                            "No timed output, sequential endpoint, or flagged cartoon path is available; critical delay is unknown")
        for cell, kind in sorted(self.netlist.cells.items()):
            if self._latch(cell):
                self.diagnostic("latch_time_borrowing_unsupported",
                                f"{cell}: transparent-latch time borrowing and window constraints are not implemented",
                                cell=cell)
        unique_arcs = {}
        for arc in self.arcs:
            key = (arc.get("from"), arc.get("to"), arc.get("input_transition"), arc.get("output_transition"), arc.get("timing_type"))
            previous = unique_arcs.get(key)
            if previous is None or arc["arrival_s"] > previous["arrival_s"]:
                unique_arcs[key] = arc
        unique_diagnostics = {json.dumps(item, sort_keys=True): item for item in self.diagnostics}
        return {
            "format": "pijl-silicon-sta", "version": 1, "design": self.netlist.name,
            "library": str(self.library.path), "corner": self.library.name,
            "units": {"time": "s", "capacitance": "F", "resistance": "ohm"},
            "thresholds": self.library.thresholds,
            "liberty_interpolation": "bilinear_in_table_order_with_explicit_extrapolation",
            "load_model": ("extracted_distributed_elmore_rc" if self.distributed_parasitics and not self.parasitics
                           else "extracted_mixed_rc" if self.distributed_parasitics
                           else "extracted_lumped_rc" if self.parasitics else "fanout"),
            "coupling_model": ("worst_case_opposite_switching_miller_2x_at_both_endpoints"
                               if self.coupling_timing_records else None),
            "coupling_capacitor_count": self.coupling_records,
            "coupling_timing_net_capacitor_count": self.coupling_timing_records,
            "coupling_fixed_supply_capacitor_count": self.coupling_records - self.coupling_timing_records,
            "rc_assumption": ("Distributed rooted RC trees; driver sees total C and each receiver adds shared-path-R times downstream-C Elmore delay. No dynamic RC solver or inductance is implied."
                              if self.distributed_parasitics else
                              "Lumped net R/C; driver sees total C and each sink adds R*(sink_C+wire_C/2) Elmore delay. No distributed topology is implied."
                              if self.parasitics else None),
            "clock_period_s": clock_period,
            "max_clock_period_s": required,
            "max_clock_frequency_hz": None if not required or required <= 0 else 1.0 / required,
            "max_clock_hz": None if not required or required <= 0 else 1.0 / required,
            "critical_path": critical, "sequential_paths": sequential_paths,
            "setup_endpoint_coverage": setup_coverage,
            "timing_assumptions": {
                "corner_analysis": "nominal_single_corner_no_min_max_derating",
                "output_slew_measurement": self.library.output_slew_measurement(),
                "hold_clock_model": "zero_cycle_same_edge_zero_skew_zero_uncertainty",
                "conditional_arcs": "included_without_boolean_evaluation",
                "coupling": ("2*abs(C) at each endpoint for conservative opposite switching; aggressor windows, direction correlation and crosstalk waveforms are not resolved"
                             if self.coupling_timing_records else None),
                "wire_slew": {
                    "model": "additive_first_order_elmore",
                    "equation": "driver_slew + elmore_delay*ln((100-slew_lower_pct)/(100-slew_upper_pct))",
                    "scope": "Liberty table slew domain",
                    "accuracy": "conservative approximation; not a simulated waveform",
                },
                "unimplemented_constraint_checks": ["recovery_removal", "minimum_pulse_width", "minimum_period"],
            },
            "paths": sequential_paths, "timing_corner": self.library.name.split("__")[-1],
            "path_coverage": {
                "status": ("incomplete" if unreachable_outputs or partially_reachable_outputs else "complete"),
                "scope": "primary_outputs_with_at_least_one_rise_or_fall_path",
                "outputs_total": len(self.netlist.outputs),
                "outputs_reachable": reachable_outputs,
                "outputs_unreachable": unreachable_outputs,
                "outputs_partially_reachable": partially_reachable_outputs,
                "output_nodes_total": sum(len(nodes) for nodes in output_nodes.values()),
                "output_nodes_reachable": sum(node in reachable_nodes for nodes in output_nodes.values() for node in nodes),
                "sequential_endpoints_timed": len({path["endpoint"] for path in sequential_paths}),
                "note": ("Incomplete output coverage: critical_path is only a lower bound on reached endpoints, never a whole-design maximum."
                         if unreachable_outputs or partially_reachable_outputs else
                         "Every declared primary output has at least one path; this is not a proof of arc-condition or side-input completeness."),
            },
            "longest_paths": candidates[:20], "pins": pin_report,
            "net_loads_f": {key: self.net_loads[key] for key in sorted(self.net_loads)},
            "combinational_loops": [{"cells": component, "real_delay": not any(cell in self.netlist.cartoons for cell in component)} for component in loops],
            "cartoon_cells": sorted(self.netlist.cartoons),
            "cartoon_paths": [path for path in candidates if path["contains_cartoon"]],
            "diagnostics": [unique_diagnostics[key] for key in sorted(unique_diagnostics)],
            "arcs": sorted(unique_arcs.values(), key=lambda item: json.dumps(item, sort_keys=True)),
            "arc_delays": [{key: value for key, value in arc.items() if key in {"cell", "from", "to", "input_transition", "output_transition", "delay_s", "timing_type", "extrapolated", "conditional", "constraint",
                             "driver_table_slew_s", "driver_slew_s", "rc_slew_s", "slew_s"}} |
                         {"output_slew_s": (arc["output_slew_s"] if "output_slew_s" in arc else
                                            self.library.output_slew_s(arc["table_slew_s"])
                                            if arc.get("table_slew_s") is not None else arc["slew_s"])}
             for arc in sorted(unique_arcs.values(), key=lambda item: json.dumps(item, sort_keys=True))],
        }


def _mapping(value: float | dict[str, Any] | None, name: str) -> dict[str, float]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return {str(key): _finite(item, f"{name}[{key!r}]") for key, item in value.items()}
    return {"*": _finite(value, name)}


def _parasitics(value: Any) -> tuple[dict[str, tuple[float, float]], dict[str, RCNetwork]]:
    networks = read_parasitics(value)
    lumped, distributed = {}, {}
    for name, network in networks.items():
        if network.model == "distributed_elmore":
            distributed[name] = network
        else:
            resistance = network.delays["$wire"][0]
            lumped[name] = (resistance, network.total_capacitance_f)
    return lumped, distributed


def analyze(netlist: Netlist | dict[str, Any] | str | Path, pdk: Any, *,
            parasitics: Any = None, clock_period_s: float | None = None,
            input_slew_s: float | dict[str, Any] = 0.0,
            output_loads_f: float | dict[str, Any] = 0.0,
            clock_slew_s: float | None = None) -> dict[str, Any]:
    """Run deterministic STA; all arguments and returned electrical values are SI.

    ``pdk`` is a loaded PDK or canonical PDK name.  ``parasitics`` accepts the
    extractor mapping ``net -> {resistance_ohm, capacitance_farad}`` or a list
    of such records with ``name``.  No missing timing/RC value is replaced by a
    characterized-looking nonzero number.
    """
    library = pdk if isinstance(pdk, TimingLibrary) else load_for_pdk(pdk)
    if isinstance(netlist, Netlist):
        design = netlist
    elif isinstance(netlist, (str, Path)):
        design = Netlist.read(netlist, library)
    else:
        design = Netlist.from_dict(netlist, library)
    input_slew = _mapping(input_slew_s, "input_slew_s")
    output_load = _mapping(output_loads_f, "output_loads_f")
    if clock_slew_s is None:
        clock_slew = input_slew.get("*", 0.0)
    else:
        clock_slew = _finite(clock_slew_s, "clock_slew_s")
    period = None if clock_period_s is None else _finite(clock_period_s, "clock_period_s")
    if period is not None and period <= 0:
        raise TimingError("clock_period_s must be positive")
    unknown_inputs = sorted(set(input_slew) - set(design.inputs) - {"*"})
    if unknown_inputs:
        raise TimingError(f"input_slew_s references unknown inputs: {', '.join(unknown_inputs)}")
    unknown_outputs = sorted(set(output_load) - set(design.outputs) - {"*"})
    if unknown_outputs:
        raise TimingError(f"output_loads_f references unknown outputs: {', '.join(unknown_outputs)}")
    lumped, distributed = _parasitics(parasitics)
    engine_args = (design, library, lumped, distributed, input_slew,
                   {key: value for key, value in output_load.items() if key != "*"}, clock_slew)
    raw_coupling = (parasitics.get("coupling_capacitances", [])
                    if isinstance(parasitics, dict) else [])
    alignment = parasitics.get("alignment", {}) if isinstance(parasitics, dict) else {}
    excluded_supply = set(alignment.get("excluded_supply_nets", []))
    coupling_records = len(raw_coupling)
    coupling_timing_records = sum(
        any(net is not None and net not in excluded_supply
            for net in (record.get("from_net"), record.get("to_net")))
        for record in raw_coupling)
    engine = _Engine(*engine_args, coupling_records=coupling_records,
                     coupling_timing_records=coupling_timing_records)
    for name, net in distributed.items():
        driver, loads = design.nets.get(name, (None, ()))
        terminals = set(net.terminals)
        required = ({driver} if driver is not None else set()) | {node for node in loads if "." in node}
        missing = sorted(required - terminals)
        extra = sorted(terminals - required - set(loads))
        if missing or extra:
            raise TimingError(f"distributed parasitic net {name!r} terminal mapping mismatch: missing={missing}, extra={extra}")
    if "*" in output_load:
        engine.output_loads = {name: output_load["*"] for name in design.outputs}
    unknown_nets = sorted((set(engine.parasitics) | set(engine.distributed_parasitics)) - set(design.nets))
    if unknown_nets:
        raise TimingError(f"parasitics reference unknown nets: {', '.join(unknown_nets)}")
    report = engine.run(period)
    earliest = _Engine(*engine_args, latest=False).run(period)
    report["hold_analysis"] = {key: value for key, value in earliest.items()
                               if key not in {"diagnostics"}}
    hold_diagnostics = []
    for diagnostic in earliest["diagnostics"]:
        key = json.dumps(diagnostic, sort_keys=True)
        if key not in engine._diagnostic_keys:
            hold_diagnostics.append(diagnostic)
    report["hold_analysis"]["diagnostics"] = hold_diagnostics
    return report


def dumps(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"


def analyze_file(netlist: str | Path, pdk: Any, **kwargs: Any) -> dict[str, Any]:
    return analyze(netlist, pdk, **kwargs)


__all__ = ["Netlist", "analyze", "analyze_file", "dumps"]
