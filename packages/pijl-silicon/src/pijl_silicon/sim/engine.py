"""Deterministic IRSIM-style transistor switch and strength evaluation.

This is an engine, not an adapter to an external circuit simulator.  Nodes
carry logic 0/1, unknown X, or high impedance Z.  Driven nodes retain their
input strength; isolated conducting components retain their previous value
with weaker storage strength.  Unknown gates and equal opposing drivers are
never resolved by an arbitrary preference for zero or one.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from enum import Enum
from typing import Iterable, Mapping

import numpy as np

from .netlist import Transistor, CellGraph, NetlistError
from .event_order import EventOrder, identity_event_order

INPUT_STRENGTH = 1_000_000.0
_STORAGE_FACTOR = 0.001
_MAX_ENUMERATED_STORAGE_NODES = 8


def logic(value: bool | int | str) -> str:
    if value in (False, 0, "0", "L", "l"):
        return "0"
    if value in (True, 1, "1", "H", "h"):
        return "1"
    if isinstance(value, str) and value.upper() in ("X", "Z"):
        return value.upper()
    raise ValueError(f"invalid switch-level value {value!r}; use 0, 1, X or Z")


@dataclass(frozen=True)
class NodeState:
    value: str
    strength: float
    source: str  # "input", "driven", "stored", or "floating"


@dataclass(frozen=True)
class Snapshot:
    """One settled event; no waveform or convergence failure is invented."""

    index: int
    inputs: dict[str, str]
    outputs: dict[str, str]
    nodes: dict[str, NodeState]
    iterations: int
    converged: bool
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "inputs": dict(self.inputs),
            "outputs": dict(self.outputs),
            "nodes": {
                name: {"value": state.value, "strength": state.strength,
                       "source": state.source}
                for name, state in sorted(self.nodes.items())
            },
            "iterations": self.iterations,
            "converged": self.converged,
            "error": self.error,
        }


class SwitchSimulator:
    """Fixed-point switch network for one already-flattened :class:`CellGraph`.

    ``drive`` supplies only non-supply primary inputs. Supply pins are strong
    constants; their values must be specified in ``power`` (or are recognized
    by their conventional names). Bulk terminals have no switch-level effect.
    All events, including unchanged ones, settle to the same deterministic
    fixed point. Failure to settle is returned explicitly.
    """

    def __init__(self, graph: CellGraph, *, power: Mapping[str, bool | int | str] | None = None,
                 max_iterations: int = 1000, event_order: EventOrder | None = None):
        if graph.unsupported:
            raise NetlistError(f"{graph.name}: unsupported devices: {graph.unsupported[0].model}")
        if not graph.devices and not graph.resistors:
            raise NetlistError(f"{graph.name}: no supported switch devices")
        if max_iterations < 1:
            raise ValueError("max_iterations must be positive")
        self.graph = graph
        self.max_iterations = max_iterations
        self._event_order = event_order or identity_event_order(graph.inputs)
        names = graph.nets
        self._index = {name: i for i, name in enumerate(names)}
        self._a = np.array([self._index[d.a] for d in graph.devices], dtype=np.intp)
        self._b = np.array([self._index[d.b] for d in graph.devices], dtype=np.intp)
        self._g = np.array([self._index[d.gate] for d in graph.devices], dtype=np.intp)
        self._conductance = np.array([d.conductance for d in graph.devices], dtype=np.float64)
        self._attenuation = np.minimum(self._conductance, 1.0)
        self._resistor_a = np.array([self._index[d.a] for d in graph.resistors], dtype=np.intp)
        self._resistor_b = np.array([self._index[d.b] for d in graph.resistors], dtype=np.intp)
        self._resistor_conductance = np.array(
            [d.conductance for d in graph.resistors], dtype=np.float64)
        self._resistor_attenuation = np.minimum(self._resistor_conductance, 1.0)
        self._diode = np.array([d.gate == d.a or d.gate == d.b for d in graph.devices], dtype=bool)
        # Treat passive elements as symmetric channels that are always on.
        # Their separate endpoints avoid inventing a MOS gate or connecting
        # the terminals through a third net; the empty-gate decode is inactive.
        self._a = np.concatenate((self._a, self._resistor_a))
        self._b = np.concatenate((self._b, self._resistor_b))
        self._g = np.concatenate((self._g, np.full(len(graph.resistors), -1, dtype=np.intp)))
        self._attenuation = np.concatenate((self._attenuation, self._resistor_attenuation))
        self._diode = np.concatenate((self._diode, np.zeros(len(graph.resistors), dtype=bool)))
        self._is_nmos = np.array([d.kind == "NMOS" for d in graph.devices], dtype=bool)
        self._is_pmos = ~self._is_nmos
        self._is_nmos = np.concatenate((self._is_nmos, np.zeros(len(graph.resistors), dtype=bool)))
        self._is_pmos = np.concatenate((self._is_pmos, np.zeros(len(graph.resistors), dtype=bool)))
        # Device incidence is fixed by the flattened transistor graph.  Cache
        # it once instead of scanning every transistor for every propagated
        # node value; the active-device subset still depends on current gates.
        self._node_devices = [
            np.flatnonzero((self._a == node) | (self._b == node))
            for node in range(len(names))
        ]
        self._node_edges = [
            tuple((int(device),
                   int(self._b[device] if self._a[device] == node else self._a[device]),
                   float(self._attenuation[device]))
                  for device in devices)
            for node, devices in enumerate(self._node_devices)
        ]
        self._diode_devices = tuple(int(device) for device in np.flatnonzero(self._diode))
        self._gates = {d.gate for d in graph.devices}
        # Initial X is uncertainty in a storage loop, not charge on every
        # acyclic wire.  Mark gate-feedback components using real transistor
        # topology only, with no cell/PDK cases.  Diode-connected devices are
        # intentionally excluded: their gate is a channel terminal, not an
        # independent gate input in this feedback relation.
        channels = [[] for _ in names]
        gates_by_net = [[] for _ in names]
        for a, b, gate in zip(self._a, self._b, self._g):
            a, b, gate = int(a), int(b), int(gate)
            channels[a].append(b)
            channels[b].append(a)
            if gate >= 0 and gate != a and gate != b:
                gates_by_net[gate].extend((a, b))
        self._feedback = np.zeros(len(names), dtype=bool)
        for start in range(len(names)):
            # A gate is driven by its channel nodes, and those nodes can then
            # drive the other terminal of the same pass device.  This directed
            # gate -> drain/source -> gate relation identifies feedback without
            # treating an inverter's gate->output edge as an output->gate loop.
            pending_nodes = list(gates_by_net[start])
            seen = set()
            while pending_nodes and not self._feedback[start]:
                node = pending_nodes.pop()
                if node == start:
                    self._feedback[start] = True
                elif node not in seen:
                    seen.add(node)
                    pending_nodes.extend(channels[node])
        self._outputs = tuple(name for name in graph.outputs if name in self._index)
        if not self._outputs:
            self._outputs = tuple(name for name in graph.nets if name not in graph.power_nets)
        self._power = dict(power or {})
        self._supply = {}
        for name in graph.power_nets:
            value = self._power.get(name)
            if value is None:
                upper = name.upper()
                if upper in ("VDD", "VPWR", "KAPWR", "VCC", "VNW", "VPB"):
                    value = 1
                elif upper in ("VSS", "VGND", "GND", "VPW", "VNB", "0"):
                    value = 0
            if value is None:
                raise NetlistError(f"{graph.name}: supply {name!r} has no explicit value")
            value = logic(value)
            if value not in ("0", "1"):
                raise NetlistError(f"{graph.name}: no path to a logic supply: {name} must be 0 or 1")
            self._supply[name] = value
        supplied = set(self._supply)
        self._inputs = tuple(name for name in graph.inputs if name not in supplied and name not in self._outputs)
        self._last: np.ndarray | None = None
        self._stored: np.ndarray | None = None
        self._charge: np.ndarray | None = None

    @property
    def inputs(self) -> tuple[str, ...]:
        return self._inputs

    @property
    def outputs(self) -> tuple[str, ...]:
        return self._outputs

    def reset(self) -> None:
        self._last = None
        self._stored = None
        self._charge = None

    def _on(self, gates: np.ndarray) -> np.ndarray:
        return ((self._is_nmos & (gates == 1)) |
                (self._is_pmos & (gates == 0)))

    def _uncertain(self, gates: np.ndarray) -> np.ndarray:
        return (gates != 0) & (gates != 1) & (gates != 3)

    def _propagate(self, values: np.ndarray, sources: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Return values, strengths and source kinds for one complete update.

        Best 0 and best 1 strengths are tracked independently.  Discarding a
        weaker opposite candidate would incorrectly erase contention and X.
        """
        # Traversal is dominated by scalar strength updates. Python lists
        # avoid NumPy scalar boxing at every node/device visit while retaining
        # exactly the same float64 arithmetic and device order.
        high = [0.0] * len(values)
        low = [0.0] * len(values)
        definite_high = [0.0] * len(values)
        definite_low = [0.0] * len(values)
        source_list = sources.tolist()
        value_list = values.tolist()
        gate_values = (self._last if self._last is not None else values).tolist()
        # Known supplies/inputs dominate any retained X gate label.
        for node in np.flatnonzero(sources):
            gate_values[node] = value_list[node]
            if value_list[node] == 0:
                definite_low[node] = INPUT_STRENGTH
            elif value_list[node] == 1:
                definite_high[node] = INPUT_STRENGTH
        # Resolve a self-biased supply channel before decoding other gates.
        # Its definite pull is applied below as well; this does not add a
        # drive to the other terminal or make an arbitrary X channel conduct.
        for device in self._diode_devices:
            a, b, gate = int(self._a[device]), int(self._b[device]), int(self._g[device])
            # Either channel terminal may carry the supply.  The other is
            # the gate node (for example VSS-A-A or VDD-A-A).
            for terminal, other in ((a, b), (b, a)):
                if (gate == other and source_list[terminal] and not source_list[other]
                        and value_list[terminal] in (0, 1)
                        and gate_values[other] not in (0, 1)):
                    gate_values[other] = value_list[terminal]
        # Resolve gates from definite paths before considering uncertain
        # channels.  Only strong sources seed this phase; a gate event is a
        # change in a known/unknown value, never a conditional X candidate.
        for _gate_pass in range(len(values) + 1):
            gate_levels = np.asarray(
                [gate_values[gate] if gate >= 0 else 3 for gate in self._g], dtype=np.int8)
            definite_on = self._on(gate_levels)
            definite_on[len(self.graph.devices):] = True
            definite_high = np.zeros(len(values))
            definite_low = np.zeros(len(values))
            # Supply-connected diodes are one-way pulls, not bidirectional
            # X-gated channels.  Seed their known polarity before the path
            # search so downstream gate events see the conducting source.
            for device in self._diode_devices:
                da, db, gate = int(self._a[device]), int(self._b[device]), int(self._g[device])
                for terminal, other in ((da, db), (db, da)):
                    if gate == other and source_list[terminal] and not source_list[other]:
                        if value_list[terminal] == 0:
                            definite_low[other] = max(definite_low[other], INPUT_STRENGTH * attenuation[device])
                        elif value_list[terminal] == 1:
                            definite_high[other] = max(definite_high[other], INPUT_STRENGTH * attenuation[device])
            for node in range(len(values)):
                if value_list[node] not in (0, 1) or sources[node]:
                    continue
                # A known stored node can seed a gate event only when a
                # definite source of that same polarity reaches it now.
                if definite_high[node] > 0 and value_list[node] == 1:
                    pending.append((node, definite_high[node], 1))
                elif definite_low[node] > 0 and value_list[node] == 0:
                    pending.append((node, definite_low[node], 0))
            pending = []
            for node in np.flatnonzero(sources & (values != 3)):
                if value_list[node] == 0:
                    definite_low[node] = INPUT_STRENGTH
                    pending.append((int(node), INPUT_STRENGTH, 0))
                elif value_list[node] == 1:
                    definite_high[node] = INPUT_STRENGTH
                    pending.append((int(node), INPUT_STRENGTH, 1))
            while pending:
                node, drive_strength, value = pending.pop()
                for device, other, device_attenuation in self._node_edges[node]:
                    if device >= len(self.graph.devices) or not definite_on[device]:
                        continue
                    propagated = drive_strength * device_attenuation
                    target = definite_low if value == 0 else definite_high
                    if propagated > target[other]:
                        target[other] = propagated
                        pending.append((other, propagated, value))
            changed = False
            for node in range(len(values)):
                # A known stored node is a source only when a definite path
                # confirms its polarity.  Otherwise leave it X: a storage
                # hypothesis must not become a strong drive in this pass.
                if value_list[node] in (0, 1):
                    if sources[node]:
                        continue
                    polarity = int(value_list[node])
                    if polarity == 1 and definite_high[node] > 0:
                        gate_values[node] = 1
                    elif polarity == 0 and definite_low[node] > 0:
                        gate_values[node] = 0
                    else:
                        gate_values[node] = 2
                    continue
                if definite_high[node] > definite_low[node]:
                    gate_value = 1
                elif definite_low[node] > definite_high[node]:
                    gate_value = 0
                elif definite_high[node] > 0 or definite_low[node] > 0:
                    gate_value = 2
                else:
                    continue
                if gate_values[node] != gate_value:
                    gate_values[node] = gate_value
                    changed = True
            if not changed:
                break
        for _diode_pass in range(len(values) + 1):
            gate_levels = np.asarray(
                [gate_values[gate] if gate >= 0 else 3 for gate in self._g], dtype=np.int8)
            on = self._on(gate_levels)
            on[len(self.graph.devices):] = True
            on = on.tolist()
            changed = False
            for device in self._diode_devices:
                a, b, gate = int(self._a[device]), int(self._b[device]), int(self._g[device])
                if not on[device]:
                    continue
                # A conducting supply diode is a definite source of its rail
                # polarity.  This is independent of an X gate on a parallel
                # channel and cannot manufacture the opposite polarity.
                for terminal, other in ((a, b), (b, a)):
                    if gate != other or not source_list[terminal] or source_list[other]:
                        continue
                    if value_list[terminal] not in (0, 1):
                        continue
                    if gate_values[other] != value_list[terminal]:
                        gate_values[other] = value_list[terminal]
                        changed = True
            if not changed:
                break
        gate_levels = np.asarray(
            [gate_values[gate] if gate >= 0 else 3 for gate in self._g], dtype=np.int8)
        on = self._on(gate_levels)
        on[len(self.graph.devices):] = True
        on = on.tolist()
        uncertain = self._uncertain(gate_levels)
        pending = [(i, INPUT_STRENGTH, int(values[i])) for i in range(len(values))
                   if source_list[i] and value_list[i] in (0, 1)]
        attenuation = self._attenuation
        while pending:
            node, drive_strength, value = pending.pop()
            best = low if value == 0 else high
            definite = definite_low if value == 0 else definite_high
            if drive_strength <= best[node]:
                continue
            best[node] = drive_strength
            definite[node] = max(definite[node], drive_strength)
            for device, other, device_attenuation in self._node_edges[node]:
                if not on[device] or source_list[other]:
                    continue
                propagated = drive_strength * device_attenuation
                if propagated > best[other]:
                    pending.append((other, propagated, value))
        # A supply whose rail is also the device gate is a known diode pull,
        # not an uncertain self-loop.  This is a topology/source property and
        # is independent of the current iterative label at the gate.
        for device in self._diode_devices:
            a, b, gate = int(self._a[device]), int(self._b[device]), int(self._g[device])
            if a == gate and source_list[a] and not source_list[b] and value_list[a] in (0, 1):
                target = high if value_list[a] == 1 else low
                definite = definite_high if value_list[a] == 1 else definite_low
                target[b] = max(target[b], INPUT_STRENGTH * attenuation[device])
                definite[b] = max(definite[b], INPUT_STRENGTH * attenuation[device])
            if b == gate and source_list[b] and not source_list[a] and value_list[b] in (0, 1):
                target = high if value_list[b] == 1 else low
                definite = definite_high if value_list[b] == 1 else definite_low
                target[a] = max(target[a], INPUT_STRENGTH * attenuation[device])
                definite[a] = max(definite[a], INPUT_STRENGTH * attenuation[device])
        # An X gate does not select a polarity.  If an uncertain channel
        # connects a driven component to a node, retain both possible drives;
        # a single 0 or 1 here would incorrectly manufacture logic state.
        for device in np.flatnonzero(uncertain):
            # A diode-connected MOS is a one-way pull in this switch model:
            # its gate/channel node cannot drive back into the supply through
            # an unknown channel.  Ordinary pass gates remain bidirectional.
            if self._diode[device]:
                a, b = self._a[device], self._b[device]
                gate = self._g[device]
                # A supply tied to its own gate is handled above as a known
                # pull.  Reflecting the output back through that same X gate
                # would add an opposite conditional polarity to the pull.
                if gate in (self._a[device], self._b[device]) and source_list[gate]:
                    continue
                if self._g[device] == a:
                    a, b = b, a
                if high[a] > 0:
                    high[b] = max(high[b], high[a] * attenuation[device])
                if low[a] > 0:
                    low[b] = max(low[b], low[a] * attenuation[device])
                continue
            for node in (self._a[device], self._b[device]):
                if source_list[node]:
                    continue
                other = self._b[device] if self._a[device] == node else self._a[device]
                if self._g[device] in (self._a[device], self._b[device]):
                    if high[other] > 0:
                        high[node] = max(high[node], high[other] * attenuation[device])
                    if low[other] > 0:
                        low[node] = max(low[node], low[other] * attenuation[device])
                elif high[other] > 0 or low[other] > 0:
                    # A known rail behind an unknown gate contributes only its
                    # own polarity.  A conducting VDD/PMOS path cannot turn
                    # into a low drive, whether or not a parallel path exists.
                    # An X-gated switch propagates existing drive, never an
                    # invented opposite rail.  This lets a definite path
                    # dominate an undriven uncertain channel while stored X
                    # remains represented by storage-charge semantics.
                    possible = INPUT_STRENGTH * attenuation[device]
                    if source_list[other] and value_list[other] == 0:
                        low[node] = max(low[node], possible)
                    elif source_list[other] and value_list[other] == 1:
                        high[node] = max(high[node], possible)
                    elif definite_high[other] > 0:
                        # A conditional candidate depends on an unknown gate
                        # conducting; it is not an independent source for a
                        # second uncertain channel.  Propagating only definite
                        # drive prevents conditional candidates from circulating
                        # and manufacturing opposite contention elsewhere.
                        high[node] = max(high[node], definite_high[other] * attenuation[device])
                    elif definite_low[other] > 0:
                        low[node] = max(low[node], definite_low[other] * attenuation[device])
        # A value reached through an uncertain channel is conditional on that
        # channel conducting.  An independent definite path does not erase an
        # opposite possibility: with an X gate both channel states remain live,
        # so discarding conditional contention would manufacture a logic value
        # (for example, an asynchronous reset would assert from power-up X).
        # A conditional candidate with the *same* polarity as a definite path
        # adds no new possibility and must not create contention either.
        non_sources = ~sources
        high = np.asarray(high, dtype=np.float64)
        low = np.asarray(low, dtype=np.float64)
        definite_high = np.asarray(definite_high, dtype=np.float64)
        definite_low = np.asarray(definite_low, dtype=np.float64)
        conditional_high = (non_sources & (definite_high == 0) &
                            (high > definite_high))
        conditional_low = (non_sources & ~conditional_high &
                           (definite_low == 0) & (low > definite_low))
        conditional = conditional_high | conditional_low
        possible = np.maximum(high, low)
        high[conditional] = possible[conditional]
        low[conditional] = possible[conditional]
        # A retained gate is a state hypothesis, not a new supply.  Do not
        # reflect its own known output back through an uncertain channel as
        # a strong opposing drive; leave the actual definite paths to decide.
        # If no definite path exists, the channel is high impedance.
        # Retention is valid only for a gate feedback component.  A disabled
        # combinational pass gate is not a storage loop: if no definite path
        # reaches its output, remove conditional reflection and report Z.
        for device in np.flatnonzero(uncertain):
            if self._diode[device]:
                continue
            da, db, gate = int(self._a[device]), int(self._b[device]), int(self._g[device])
            if gate in (da, db):
                continue
            for node in (da, db):
                if sources[node] or self._feedback[node]:
                    continue
                if not self._feedback[gate] and not self._is_storage_hypothesis(gate):
                    high[node] = 0.0
                    low[node] = 0.0
        strength = np.maximum(high, low)
        resolved = np.full(len(values), 3, dtype=values.dtype)
        resolved[high > low] = 1
        resolved[low > high] = 0
        resolved[(high > 0) & (low > 0)] = 2
        # A channel-only storage component is a passive charge hypothesis.
        # It cannot inject a new polarity into an output through an X-gated
        # channel; definite paths alone determine the output.  Remove only
        # the conditional contribution whose source is this component.
        for device in np.flatnonzero(uncertain):
            if self._diode[device]:
                continue
            da, db, gate = int(self._a[device]), int(self._b[device]), int(self._g[device])
            if gate not in (da, db):
                continue
            terminal, other = (db, da) if gate == da else (da, db)
            if sources[other] or value_list[terminal] not in (0, 1):
                continue
            if value_list[terminal] == 0:
                high[other] = 0.0
            else:
                low[other] = 0.0
            if high[other] == 0 and low[other] == 0:
                resolved[other] = 3
                strength[other] = 0.0
        values[non_sources] = resolved[non_sources]
        return values, strength, sources.astype(np.int8)

    def _has_sequential_feedback(self) -> bool:
        """Return whether a cell output can reach its own transistor gates."""
        if not self._outputs:
            return False
        channels = [[] for _ in self._index]
        gates = [[] for _ in self._index]
        for a, b, gate in zip(self._a, self._b, self._g):
            a, b, gate = int(a), int(b), int(gate)
            channels[a].append(b)
            channels[b].append(a)
            if gate >= 0 and gate not in (a, b):
                gates[a].append(gate)
                gates[b].append(gate)
        for output in self._outputs:
            start = self._index[output]
            seen = {start}
            pending = [start]
            while pending:
                node = pending.pop()
                for gate in gates[node]:
                    if gate == start:
                        return True
                    if gate not in seen:
                        seen.add(gate)
                        pending.append(gate)
                for other in channels[node]:
                    if other not in seen:
                        seen.add(other)
                        pending.append(other)
        return False

    def _is_storage_hypothesis(self, start: int) -> bool:
        """Return whether *start* participates in mutual gate feedback.

        This mask is used only for stored-state hypotheses; the broader
        switch/charge mask remains unchanged.  A single gate controlling a
        combinational output cone is not an independent state variable.
        """
        channels = [[] for _ in self._index]
        gates = [[] for _ in self._index]
        for a, b, gate in zip(self._a, self._b, self._g):
            a, b, gate = int(a), int(b), int(gate)
            channels[a].append(b)
            channels[b].append(a)
            if gate >= 0 and gate not in (a, b):
                gates[gate].extend((a, b))
        for terminal in gates[start]:
            pending = [terminal]
            seen = set()
            while pending:
                node = pending.pop()
                if node in seen:
                    continue
                seen.add(node)
                for other in channels[node]:
                    if other == start:
                        continue
                    if start in gates[other]:
                        return True
                    if other not in seen:
                        pending.append(other)
        return False

    def settle(self, drive: Mapping[str, bool | int | str]) -> Snapshot:
        """Settle an event, resolving acyclic primary-input X by enumeration.

        Scalar switch strengths cannot express that AND(0,X) is zero while
        AND(X,X) is unknown. For an acyclic cell, enumerate a bounded number
        of unknown *primary inputs* against the real transistor graph. Every
        branch starts from identical state; values are retained only when all
        branches agree. Feedback/sequential cells stay on the event solver.
        """
        # A converged all-X fixed point is not evidence that a storage loop
        # is logically unknown. It can also mean relaxation never chose a
        # hypothesis for its initial state. Enumerate only unknown, non-supply
        # storage nodes identified from transistor feedback topology. A value
        # survives the join only when every binary stored-state hypothesis
        # produces it. This is not a reset special case or oracle initialization.
        stored = (np.full(len(self._index), 2, dtype=np.int8)
                  if self._stored is None else self._stored)
        supplied = {self._index[name] for name in self._supply} | {
            self._index[name] for name in drive}
        uncertain_storage = [i for i in np.flatnonzero(self._feedback & (stored == 2))
                             if i not in supplied and self._is_storage_hypothesis(i)]
        if uncertain_storage:
            if len(uncertain_storage) <= _MAX_ENUMERATED_STORAGE_NODES:
                return self._settle_storage_uncertainty(drive, uncertain_storage)
            return self._settle_switch(drive)
        unknown = [name for name, value in drive.items()
                   if isinstance(value, str) and value.upper() == "X"]
        if not unknown or len(unknown) > 4 or self._has_sequential_feedback():
            return self._settle_switch(drive)
        stored = None if self._stored is None else self._stored.copy()
        charge = None if self._charge is None else self._charge.copy()
        branches = []
        for assignment in range(1 << len(unknown)):
            self._stored = None if stored is None else stored.copy()
            self._charge = None if charge is None else charge.copy()
            binary = dict(drive)
            for bit, name in enumerate(unknown):
                binary[name] = (assignment >> bit) & 1
            branches.append(self._settle_switch(binary))
        first = branches[0]
        nodes = {}
        for name, state in first.nodes.items():
            states = [branch.nodes[name] for branch in branches]
            value = states[0].value
            if any(item.value != value for item in states[1:]):
                value = "X"
            nodes[name] = NodeState(value, max(item.strength for item in states),
                                    state.source)
        converged = all(branch.converged for branch in branches)
        errors = sorted({branch.error for branch in branches if branch.error})
        outputs = {name: nodes[name].value for name in self._outputs}
        snapshot = Snapshot(first.index, dict(first.inputs), outputs, nodes,
                            sum(branch.iterations for branch in branches),
                            converged, "; ".join(errors) or None)
        self._stored = np.array(["01XZ".index(nodes[name].value)
                                 for name in self._index], dtype=np.int8)
        self._charge = np.array([nodes[name].strength for name in self._index],
                                dtype=np.float64)
        return snapshot

    def _settle_storage_uncertainty(
            self, drive: Mapping[str, bool | int | str],
            uncertain_storage: list[int]) -> Snapshot:
        """Join settled values over all binary hypotheses for unknown storage.

        Non-feedback X nodes are deliberately not initialized: they are wires
        whose value must follow from the network. Feedback hypotheses carry
        only weak storage charge, never input/source strength. Disagreement
        remains X, and any failed branch makes the complete result fail.
        """
        stored = (np.full(len(self._index), 2, dtype=np.int8)
                  if self._stored is None else self._stored)
        charge = (np.zeros(len(self._index), dtype=np.float64)
                  if self._charge is None else self._charge)
        branches = []
        for assignment in range(1 << len(uncertain_storage)):
            branch_stored = stored.copy()
            branch_charge = charge.copy()
            for bit, node in enumerate(uncertain_storage):
                branch_stored[node] = (assignment >> bit) & 1
                branch_charge[node] = _STORAGE_FACTOR * INPUT_STRENGTH
            # A retained gate node is also a candidate source for the
            # hypothesis it controls.  Seed that polarity at its gate-level
            # strength, rather than leaving every hypothesis as an unknown
            # gate in the first event.  Definite paths still dominate it.
            for node in uncertain_storage:
                if branch_stored[node] in (0, 1):
                    branch_charge[node] = INPUT_STRENGTH
            self._stored = branch_stored
            self._charge = branch_charge
            branches.append(self._settle_switch(drive))
        first = branches[0]
        nodes = {}
        for name, state in first.nodes.items():
            states = [branch.nodes[name] for branch in branches]
            value = states[0].value
            if any(item.value != value for item in states[1:]):
                value = "X"
            kind = "driven" if any(item.source == "driven" for item in states) else state.source
            nodes[name] = NodeState(value, max(item.strength for item in states), kind)
        converged = all(branch.converged for branch in branches)
        errors = sorted({branch.error for branch in branches if branch.error})
        outputs = {name: nodes[name].value for name in self._outputs}
        snapshot = Snapshot(first.index, dict(first.inputs), outputs, nodes,
                            sum(branch.iterations for branch in branches),
                            converged, "; ".join(errors) or None)
        if converged:
            self._stored = np.array(["01XZ".index(nodes[name].value)
                                     for name in self._index], dtype=np.int8)
            self._charge = np.array([nodes[name].strength for name in self._index],
                                    dtype=np.float64)
        return snapshot

    def _settle_switch(self, drive: Mapping[str, bool | int | str]) -> Snapshot:
        unknown = set(drive) - set(self._index)
        missing = set(self._inputs) - set(drive)
        if unknown or missing:
            raise ValueError(f"{self.graph.name}: input mismatch; missing={sorted(missing)}, unknown={sorted(unknown)}")
        values = (self._stored.copy() if self._stored is not None
                  else np.full(len(self._index), 2, dtype=np.int8))  # 0, 1, X=2, Z=3
        sources = np.zeros(len(values), dtype=bool)
        normalized = {name: logic(value) for name, value in drive.items()}
        constants = dict(self._supply) | normalized
        code = {"0": 0, "1": 1, "X": 2, "Z": 3}
        for name, value in constants.items():
            i = self._index[name]
            values[i] = code[value]
            sources[i] = value != "Z"
        initial_values = values.copy()
        initial_charge = (self._charge.copy() if self._charge is not None
                          else np.zeros(len(values), dtype=np.float64))
        history: dict[bytes, int] = {}
        # Charge retention also applies between relaxation iterations.  Without
        # this, a node driven on one pass transiently becomes Z on the next,
        # which can create artificial two-state oscillation in latch loops.
        working_charge = (self._charge.copy() if self._charge is not None
                          else np.zeros(len(values), dtype=np.float64))
        self._last = None
        error = None
        iterations = 0
        for iterations in range(1, self.max_iterations + 1):
            key = values.tobytes()
            if key in history:
                error = f"switch-level fixed point did not converge (cycle at iteration {history[key]})"
                break
            history[key] = iterations
            self._last = values.copy()
            new_values, strength, _ = self._propagate(values.copy(), sources)
            for i in range(len(values)):
                retain = values[i] in (0, 1) or self._feedback[i]
                if strength[i] == 0 and working_charge[i] > 0 and retain and values[i] != 3:
                    new_values[i] = values[i]
                    strength[i] = working_charge[i]
            working_charge = strength.copy()
            if np.array_equal(new_values, values):
                values = new_values
                break
            values = new_values
        else:
            error = f"switch-level fixed point did not converge in {self.max_iterations} iterations"
        if error is not None:
            # Unit-delay switch simulators relax one node event at a time; a
            # synchronous whole-network update can oscillate around a valid
            # bistable latch state.  Retry deterministically in net order.
            # A cycle in this relaxation remains a real convergence failure.
            values = initial_values.copy()
            working_charge = initial_charge.copy()
            history = {}
            error = None
            for sweep in range(1, self.max_iterations + 1):
                key = values.tobytes()
                if key in history:
                    error = f"switch-level event relaxation did not converge (cycle at sweep {history[key]})"
                    break
                history[key] = sweep
                changed = False
                for node in range(len(values)):
                    if sources[node]:
                        continue
                    self._last = values.copy()
                    updated, strengths, _ = self._propagate(values.copy(), sources)
                    retain = values[node] in (0, 1) or self._feedback[node]
                    if strengths[node] == 0 and working_charge[node] > 0 and retain and values[node] != 3:
                        updated[node] = values[node]
                        strengths[node] = working_charge[node]
                    changed |= bool(updated[node] != values[node])
                    values[node] = updated[node]
                    working_charge[node] = strengths[node]
                iterations += sweep
                if not changed:
                    break
            else:
                error = f"switch-level event relaxation did not converge in {self.max_iterations} sweeps"
        # The returned state is the last complete evaluation, never a partially
        # updated node list. Convergence requires the fixed-point comparison.
        converged = error is None
        nodes = {}
        for name, i in self._index.items():
            value = int(values[i])
            nodes[name] = NodeState("01XZ"[value], INPUT_STRENGTH if sources[i] else 0.0,
                                    "input" if sources[i] else "floating")
        if converged:
            # Recompute strengths at the settled state for diagnostics. Values
            # are retained exactly; source kind identifies input vs network.
            settled, strengths, _ = self._propagate(values.copy(), sources)
            for i in range(len(values)):
                retain = values[i] in (0, 1) or self._feedback[i]
                if strengths[i] == 0 and working_charge[i] > 0 and retain and values[i] != 3:
                    settled[i] = values[i]
                    strengths[i] = working_charge[i]
            assert np.array_equal(settled, values)
            for name, i in self._index.items():
                if not sources[i]:
                    value = "01XZ"[int(values[i])]
                    kind = "driven" if strengths[i] > 0 else "floating"
                    nodes[name] = NodeState(value, float(strengths[i]), kind)
        if converged:
            self._stored = values.copy()
            self._charge = working_charge.copy()
        outputs = {name: nodes[name].value for name in self._outputs}
        return Snapshot(0, dict(normalized), outputs, nodes, iterations, converged, error)

    def run(self, vectors: Iterable[Mapping[str, bool | int | str]]) -> list[Snapshot]:
        """Run vectors as deterministic unit-delay primary-input event queues.

        Simultaneous input changes are separate zero-time event deltas, not a
        fictitious half-updated circuit state.  Applying every changed input
        in reverse net declaration order gives control/enable events their
        own delta before the data event in the shipped cell port order.  The
        final complete vector is reported as one user event; every internal
        delta must converge.  No cell names or behavioral reference values
        participate in scheduling.
        """
        result = []
        for index, vector in enumerate(vectors):
            phases = [vector]
            if self._stored is not None:
                previous = {name: "01XZ"[int(self._stored[self._index[name]])]
                            for name in self._inputs}
                requested = dict(previous)
                for name, value in vector.items():
                    requested[name] = logic(value)
                changed = self._event_order(previous, requested)
                if len(changed) > 1:
                    current = dict(previous)
                    phases = []
                    for name in changed:
                        current[name] = requested[name]
                        phases.append(dict(current))
            snapshots = [self.settle(phase) for phase in phases]
            snapshot = snapshots[-1]
            iterations = sum(item.iterations for item in snapshots)
            failed = next((item for item in snapshots if not item.converged), None)
            if failed is not None:
                snapshot = Snapshot(0, snapshot.inputs, snapshot.outputs,
                                    snapshot.nodes, iterations, False, failed.error)
            result.append(Snapshot(index, snapshot.inputs, snapshot.outputs,
                                   snapshot.nodes, iterations,
                                   snapshot.converged, snapshot.error))
        return result


class Logic(str, Enum):
    LOW = "0"
    HIGH = "1"
    UNKNOWN = "X"
    HIGH_IMPEDANCE = "Z"


@dataclass(frozen=True)
class NetState:
    value: Logic
    strength: float
    source: str


@dataclass(frozen=True)
class SimulationResult:
    samples: list[dict[str, str]]
    states: list[dict[str, Logic]]
    converged: bool
    diagnostics: dict
    events: list[dict]

    @property
    def ok(self) -> bool:
        return self.converged and all(s.converged for s in self.events)

    @property
    def state(self) -> dict[str, Logic]:
        return self.states[-1]

    def value(self, net: str) -> Logic:
        return self.state[net]

    def as_dict(self) -> dict:
        return {"ok": self.ok, "converged": self.converged,
                "samples": self.samples, "state": {k: v.value for k, v in self.state.items()},
                "diagnostics": self.diagnostics,
                "events": [event.to_dict() for event in self.events]}


def _result(events: list[Snapshot]) -> SimulationResult:
    samples = []
    states = []
    for event in events:
        samples.append({"index": event.index, **event.outputs})
        states.append({name: Logic(state.value) for name, state in event.nodes.items()})
    good = all(event.converged for event in events)
    diagnostics = {"code": None if good else "unconverged",
                   "errors": [event.error for event in events if event.error]}
    return SimulationResult(samples, states, good, diagnostics, events)


def simulate(graph: CellGraph, inputs: Mapping[str, bool | int | str], *,
             supplies: Mapping[str, bool | int | str] | None = None,
             max_iterations: int = 1000) -> SimulationResult:
    """Settle one input event, preserving X/Z and convergence diagnostics."""
    supply = dict(supplies or {})
    names = {name.upper(): name for name in graph.nets}
    for name in list(inputs):
        if name.upper() in {"VDD", "VPWR", "KAPWR", "VCC", "VNW", "VPB", "VSS", "VGND", "GND", "VPW", "VNB", "0"}:
            supply[name] = inputs[name]
    drive = {name: value for name, value in inputs.items() if name not in supply}
    # The engine uses canonical pin spelling, not the caller's case.
    canonical_supply = {names.get(name.upper(), name): value for name, value in supply.items()}
    engine = SwitchSimulator(graph, power=canonical_supply, max_iterations=max_iterations)
    canonical_drive = {names.get(name.upper(), name): value for name, value in drive.items()}
    return _result(engine.run([canonical_drive]))


def simulate_events(graph: CellGraph, vectors: Iterable[Mapping[str, bool | int | str]], *,
                    supplies: Mapping[str, bool | int | str] | None = None,
                    reset: bool = False, max_iterations: int = 1000,
                    event_order: EventOrder | None = None) -> SimulationResult:
    """Run ordered events, retaining charge unless reset is requested."""
    supply = dict(supplies or {})
    names = {name.upper(): name for name in graph.nets}
    canonical_supply = {names.get(name.upper(), name): value for name, value in supply.items()}
    engine = SwitchSimulator(graph, power=canonical_supply, max_iterations=max_iterations,
                             event_order=event_order)
    events = []
    for vector in vectors:
        if reset:
            engine.reset()
        drive = {}
        for name, value in vector.items():
            canonical = names.get(name.upper(), name)
            if canonical in graph.power_nets:
                if canonical in engine._supply and engine._supply[canonical] != logic(value):
                    raise NetlistError(f"{graph.name}: supply {canonical} changed during event stream")
            else:
                drive[canonical] = value
        events.extend(engine.run([drive]))
    for index, event in enumerate(events):
        events[index] = Snapshot(index, event.inputs, event.outputs, event.nodes,
                                 event.iterations, event.converged, event.error)
    return _result(events)
