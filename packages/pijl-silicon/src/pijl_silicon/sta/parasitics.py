"""Validated lumped and distributed extracted-RC models (all quantities SI).

The graph consumes only :class:`RCNetwork` objects.  This module deliberately
contains no geometry or PDK constants: extraction supplies electrical values,
and STA validates topology and applies the ordinary Elmore tree sum.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .model import TimingError


def _number(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TimingError(f"{what} must be a finite nonnegative number, not null/string")
    result = float(value)
    import math
    if not math.isfinite(result) or result < 0.0:
        raise TimingError(f"{what} must be finite and nonnegative")
    return result


def _coupling_number(value: Any, what: str) -> float:
    """Return a finite signed Magic coupling value.

    Installed IHP sidewall decks have a signed offset, so a negative coupling
    record is real extraction data rather than a negative timing credit.  The
    caller applies its absolute value to the conservative Miller bound.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TimingError(f"{what} must be a finite number, not null/string")
    result = float(value)
    import math
    if not math.isfinite(result):
        raise TimingError(f"{what} must be finite")
    return result


@dataclass(frozen=True, slots=True)
class RCNetwork:
    """One lumped net or one connected, directed, root-to-terminal RC tree."""

    name: str
    model: str
    root: str
    capacitance: dict[str, float]
    edges: tuple[tuple[str, str, float], ...]
    terminals: dict[str, str]
    # Extracted-C-only terminal -> (delay in seconds, path resistance in ohms).
    # The graph adds pin/external terminal capacitance through terminal_delays.
    delays: dict[str, tuple[float, float]]
    total_capacitance_f: float
    topology: dict[str, Any] | None = None
    # Worst-case opposite-switching Miller contributions by extracted node.
    # These are explicit extraction records, not fitted capacitance values.
    coupling_capacitance: dict[str, float] | None = None

    def terminal_delays(self, capacitance_f: dict[str, float]) -> dict[str, float]:
        """Return each terminal's Elmore delay including terminal loads.

        Extracted node capacitance (including root-node capacitance) and every
        receiver/external load contribute to all resistors on the paths between
        the root and that capacitance.  Thus another branch's pin capacitance
        also contributes to this terminal's delay through a shared stem.
        """
        if self.model != "distributed_elmore":
            raise TimingError("terminal-load Elmore delays require a distributed RC tree")
        unknown = sorted(set(capacitance_f) - set(self.terminals))
        if unknown:
            raise TimingError(f"distributed net {self.name!r} has loads at unknown terminals: {unknown}")
        node_capacitance = dict(self.capacitance)
        for node, value in (self.coupling_capacitance or {}).items():
            node_capacitance[node] += value
        for terminal, value in capacitance_f.items():
            value = _number(value, f"{self.name}.{terminal} terminal capacitance")
            node = self.terminals[terminal]
            node_capacitance[node] += value
        children: dict[str, list[str]] = {node: [] for node in self.capacitance}
        for source, target, _ in self.edges:
            children[source].append(target)
        resistance = {(source, target): value for source, target, value in self.edges}

        downstream_capacitance: dict[str, float] = {}

        def downstream(node: str) -> float:
            if node not in downstream_capacitance:
                downstream_capacitance[node] = node_capacitance[node] + sum(
                    downstream(child) for child in children[node])
            return downstream_capacitance[node]

        # The trees are validated as connected and acyclic at read time.  Sum
        # R * downstream-C on each terminal's own root path; a maximum over
        # branch delays would be incorrect for non-critical terminals.
        path_delay = {self.root: 0.0}
        frontier = [self.root]
        while frontier:
            node = frontier.pop()
            for child in sorted(children[node]):
                path_delay[child] = path_delay[node] + resistance[(node, child)] * downstream(child)
                frontier.append(child)
        return {terminal: path_delay[node] for terminal, node in self.terminals.items()}


def _entries(value: Any) -> list[tuple[str, dict[str, Any]]]:
    if isinstance(value, dict) and "parasitics" in value:
        value = value["parasitics"]
        if not isinstance(value, dict):
            raise TimingError("extraction parasitics envelope must be an object")
    if isinstance(value, dict) and "nets" in value:
        status = value.get("status")
        if status is not None and status not in {"complete", "ok", "available", "extracted"}:
            raise TimingError(f"extraction parasitics status is {status!r}, not 'complete'; null R/C is not zero")
        value = value["nets"]
    if isinstance(value, dict):
        entries = list(value.items())
    elif isinstance(value, (list, tuple)):
        entries = [(item.get("name") if isinstance(item, dict) else None, item) for item in value]
    else:
        raise TimingError("parasitics must be a mapping or a list of net records")
    result = []
    for name, item in entries:
        if not isinstance(name, str) or not name or not isinstance(item, dict):
            raise TimingError("parasitics need net names and mapping values")
        result.append((name, item))
    return result


def _lumped(name: str, item: dict[str, Any]) -> RCNetwork:
    resistance = item.get("resistance_ohm", item.get("r_ohm", 0.0))
    capacitance = item.get("capacitance_farad", item.get("c_farad", 0.0))
    if resistance is None or capacitance is None:
        raise TimingError(f"parasitics for net {name!r} are explicitly missing (null); extraction must provide measured R and C")
    return RCNetwork(name, "lumped_elmore", "$driver", {"$driver": 0.0}, (), {},
                     {"$wire": (_number(resistance, f"{name} resistance"), _number(resistance, f"{name} resistance"))},
                     _number(capacitance, f"{name} capacitance"))


def _distributed(name: str, item: dict[str, Any]) -> RCNetwork:
    root = item.get("root")
    if not isinstance(root, str) or not root:
        raise TimingError(f"distributed net {name!r} needs one root node")
    nodes = item.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise TimingError(f"distributed net {name!r} needs a nonempty nodes list")
    capacitance: dict[str, float] = {}
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get("id"), str) or not node["id"]:
            raise TimingError(f"distributed net {name!r} has an invalid node")
        node_id = node["id"]
        if node_id in capacitance:
            raise TimingError(f"distributed net {name!r} repeats node {node_id!r}")
        if "capacitance_farad" not in node or node["capacitance_farad"] is None:
            raise TimingError(f"distributed net {name!r} node {node_id!r} has missing/null capacitance")
        capacitance[node_id] = _number(node["capacitance_farad"], f"{name}.{node_id} capacitance")
    if root not in capacitance:
        raise TimingError(f"distributed net {name!r} root {root!r} is not a declared node")

    raw_edges = item.get("edges")
    if not isinstance(raw_edges, list):
        raise TimingError(f"distributed net {name!r} needs an edges list")
    edges: list[tuple[str, str, float]] = []
    parent: dict[str, str] = {}
    children: dict[str, list[str]] = {node: [] for node in capacitance}
    for edge in raw_edges:
        if not isinstance(edge, dict):
            raise TimingError(f"distributed net {name!r} has a non-object edge")
        source, target = edge.get("from"), edge.get("to")
        if source not in capacitance or target not in capacitance or source == target:
            raise TimingError(f"distributed net {name!r} has an unknown/self edge {source!r}->{target!r}")
        if target == root or target in parent:
            raise TimingError(f"distributed net {name!r} has a cycle or multiple parents at {target!r}")
        if "resistance_ohm" not in edge or edge["resistance_ohm"] is None:
            raise TimingError(f"distributed net {name!r} edge {source!r}->{target!r} has missing/null resistance")
        resistance = _number(edge["resistance_ohm"], f"{name} edge resistance")
        parent[target] = source
        children[source].append(target)
        edges.append((source, target, resistance))
    if len(edges) != len(capacitance) - 1:
        raise TimingError(f"distributed net {name!r} is not a tree: expected {len(capacitance)-1} edges, got {len(edges)}")
    if set(parent) != set(capacitance) - {root}:
        raise TimingError(f"distributed net {name!r} is not a rooted RC tree")
    reached = {root}
    frontier = [root]
    while frontier:
        current = frontier.pop()
        for child in children[current]:
            if child in reached:
                raise TimingError(f"distributed net {name!r} has a cycle at {child!r}")
            reached.add(child)
            frontier.append(child)
    if reached != set(capacitance):
        raise TimingError(f"distributed net {name!r} is disconnected from its root")

    raw_terminals = item.get("terminals")
    if not isinstance(raw_terminals, dict) or not raw_terminals:
        raise TimingError(f"distributed net {name!r} needs an explicit terminal-to-node mapping")
    terminals: dict[str, str] = {}
    for terminal, node in raw_terminals.items():
        if not isinstance(terminal, str) or not terminal or not isinstance(node, str) or node not in capacitance:
            raise TimingError(f"distributed net {name!r} has an invalid terminal mapping")
        if terminal in terminals:
            raise TimingError(f"distributed net {name!r} repeats terminal {terminal!r}")
        terminals[terminal] = node

    # Elmore delay at a node is the sum over every resistor on its root path of
    # R times all capacitance below that resistor.  Compute downstream C once,
    # then accumulate path delay; this is exact for an RC tree, not a lumped
    # approximation disguised as distributed extraction.
    resistance = {(source, target): value for source, target, value in edges}
    downstream: dict[str, float] = {}
    path_delay: dict[str, float] = {root: 0.0}
    path_resistance: dict[str, float] = {root: 0.0}

    def visit(node: str) -> float:
        below = capacitance[node]
        for child in sorted(children[node]):
            below_child = visit(child)
            below += below_child
        downstream[node] = below
        return below

    visit(root)

    def propagate(node: str) -> None:
        for child in sorted(children[node]):
            path_delay[child] = path_delay[node] + resistance[(node, child)] * downstream[child]
            path_resistance[child] = path_resistance[node] + resistance[(node, child)]
            propagate(child)

    propagate(root)
    return RCNetwork(name, "distributed_elmore", root, capacitance, tuple(edges), terminals,
                     {terminal: (path_delay[node], path_resistance[node]) for terminal, node in terminals.items()},
                     sum(capacitance.values()),
                     {"root": root, "nodes": len(capacitance), "edges": len(edges),
                      "terminal_nodes": dict(sorted(terminals.items()))})


def read_parasitics(value: Any) -> dict[str, RCNetwork]:
    """Read legacy lumped records or the versioned distributed-tree envelope."""
    if value is None:
        return {}
    result: dict[str, RCNetwork] = {}
    distributed_envelope = isinstance(value, dict) and value.get("model") == "distributed_elmore"
    if distributed_envelope and value.get("format") != "pijl-silicon-extracted-rc":
        raise TimingError("distributed parasitics require format pijl-silicon-extracted-rc")
    coupling_by_net: dict[str, dict[str, float]] = {}
    coupling_count = 0
    if distributed_envelope:
        raw_coupling = value.get("coupling_capacitances", [])
        if not isinstance(raw_coupling, list):
            raise TimingError("coupling_capacitances must be a list")
        # Opposite switching gives a conservative Miller factor of two.  The
        # same factor is applied on both endpoints for the worst-case graph.
        # This is not a claim to resolve actual simultaneous aggressor timing.
        alignment = value.get("alignment", {})
        if not isinstance(alignment, dict):
            raise TimingError("parasitic alignment must be an object")
        excluded_supply = alignment.get("excluded_supply_nets", [])
        if (not isinstance(excluded_supply, list)
                or any(not isinstance(name, str) or not name for name in excluded_supply)):
            raise TimingError("excluded_supply_nets must be a list of net names")
        excluded_supply = set(excluded_supply)
        seen: set[tuple[Any, ...]] = set()
        for index, record in enumerate(raw_coupling):
            if not isinstance(record, dict):
                raise TimingError(f"coupling record {index} must be an object")
            fields = tuple(record.get(key) for key in
                           ("from_net", "from_node", "to_net", "to_node"))
            # A rail-side Miller capacitor has one timing endpoint after the
            # identity adapter removes its fixed supply RC tree.  Retain its
            # conservative load at that endpoint, not at the absent rail.
            if fields[0] is None and record.get("from_node") is None:
                fields = fields[2:] + (None, None)
            if fields[2] is None and record.get("to_node") is None:
                fields = fields[:2] + (None, None)
            if any(not isinstance(field, str) or not field for field in fields[:2]):
                raise TimingError(f"coupling record {index} needs explicit net and node identities")
            identity = (fields, record.get("capacitance_farad"))
            if identity in seen:
                raise TimingError(f"coupling record {index} is a duplicate")
            seen.add(identity)
            if "capacitance_farad" not in record or record["capacitance_farad"] is None:
                raise TimingError(f"coupling record {index} has missing/null capacitance")
            capacitance = _coupling_number(record["capacitance_farad"], f"coupling record {index} capacitance")
            miller = 2.0 * abs(capacitance)
            for net_name, node in (fields[:2], fields[2:]):
                if net_name is None or net_name in excluded_supply:
                    continue
                coupling_by_net.setdefault(net_name, {})
                coupling_by_net[net_name][node] = coupling_by_net[net_name].get(node, 0.0) + miller
            coupling_count += 1
    for name, item in _entries(value):
        if name in result:
            raise TimingError(f"parasitics repeat net {name!r}")
        distributed = distributed_envelope or item.get("model") == "distributed_elmore" or "nodes" in item or "edges" in item
        network = _distributed(name, item) if distributed else _lumped(name, item)
        coupling = coupling_by_net.pop(name, {})
        unknown = sorted(set(coupling) - set(network.capacitance))
        if unknown:
            raise TimingError(f"coupling net {name!r} references unknown nodes: {unknown}")
        if coupling:
            if not distributed:
                raise TimingError(f"coupling net {name!r} requires distributed extracted topology")
            network = RCNetwork(network.name, network.model, network.root, network.capacitance,
                                network.edges, network.terminals, network.delays,
                                network.total_capacitance_f + sum(coupling.values()), network.topology,
                                coupling)
        result[name] = network
    if coupling_by_net:
        raise TimingError(f"coupling records reference unknown nets: {sorted(coupling_by_net)}")
    if coupling_count and distributed_envelope:
        coverage = value.get("coverage")
        if not isinstance(coverage, dict) or coverage.get("coupling_capacitance") is not True:
            raise TimingError("nonempty coupling records require explicit coupling coverage")
    return result
