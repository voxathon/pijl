"""Fail-closed reconciliation of independently shipped transistor sources.

The pinned sky130 SPICE and CDL files normally describe the same network with
different internal names and parallel-device folding.  Where a SPICE-only
floating channel net is the sole difference, a second shipped source can
identify its rail connection.  This module accepts such a correction only
when the complete resulting device network is uniquely isomorphic to CDL.
"""
from __future__ import annotations

from dataclasses import replace
from itertools import permutations
from math import isclose
from typing import Mapping

from .netlist import CellGraph, Instance, NetlistError, Subcircuit, number


def _devices(circuit: Subcircuit):
    graph = CellGraph.from_subcircuit(circuit)
    if graph.unsupported or graph.resistors:
        return None
    return graph


def _folded_network(circuit: Subcircuit, net_names: Mapping[str, str]):
    """Return a pin-anchored, parallel-folded device multiset or ``None``.

    Channel terminals are unordered; gate, bulk, device kind and total W/L
    are not.  The mapping must rename every net.  Geometry is summed only for
    otherwise identical parallel channels, which is exactly the CDL ``m``
    folding used by the shipped sources.
    """
    graph = _devices(circuit)
    if graph is None or tuple(circuit.pins) != tuple(graph.pins):
        return None
    folded: dict[tuple, float] = {}
    for device in graph.devices:
        if device.width_m is None or device.length_m is None:
            return None
        if device.width_m <= 0 or device.length_m <= 0:
            return None
        try:
            a = net_names[device.a]
            b = net_names[device.b]
            gate = net_names[device.gate]
            bulk = net_names[device.bulk]
            conductance = device.conductance
        except (KeyError, ValueError):
            return None
        key = (device.kind, gate, tuple(sorted((a, b), key=str.lower)), bulk)
        folded[key] = folded.get(key, 0.0) + conductance
    return folded


def _same_network(left: dict[tuple, float], right: dict[tuple, float]) -> bool:
    if left.keys() != right.keys():
        return False
    return all(isclose(left[key], right[key], rel_tol=1e-12, abs_tol=1e-24)
               for key in left)


def equivalent_device_network(spice: Subcircuit, cdl: Subcircuit) -> bool:
    """Compare complete flat MOS networks, allowing internal net renaming.

    Pins retain their identities and order.  Parallel channels may be folded,
    but no device, gate, bulk or supply connection is ignored.  The bounded
    matcher deliberately declines large anonymous-internal-net problems
    instead of risking a combinatorial or approximate comparison.
    """
    if tuple(spice.pins) != tuple(cdl.pins):
        return False
    reference = _folded_network(cdl, {name: name for name in cdl.pins} |
                                {name: name for name in _internal_nets(cdl)})
    if reference is None:
        return False
    spice_internal = sorted(_internal_nets(spice), key=str.lower)
    cdl_internal = sorted(_internal_nets(cdl), key=str.lower)
    if len(spice_internal) != len(cdl_internal) or len(spice_internal) > 7:
        return False
    pin_mapping = {name: name for name in spice.pins}
    for names in permutations(cdl_internal):
        mapping = pin_mapping | dict(zip(spice_internal, names))
        candidate = _folded_network(spice, mapping)
        if candidate is not None and _same_network(candidate, reference):
            return True
    return False


def _internal_nets(circuit: Subcircuit) -> set[str]:
    pins = {name.lower() for name in circuit.pins}
    found = set()
    for item in circuit.instances:
        found.update(name for name in item.nodes if name.lower() not in pins)
    return found


def _floating_channel_nets(circuit: Subcircuit) -> tuple[str, ...]:
    """Internal nets used only as MOS channel terminals, never gate/bulk."""
    graph = _devices(circuit)
    if graph is None:
        return ()
    pins = {name.lower() for name in circuit.pins}
    channels = {name for device in graph.devices for name in device.terminals}
    anchored = {device.gate for device in graph.devices}
    anchored.update(device.bulk for device in graph.devices)
    return tuple(sorted((name for name in channels - anchored
                         if name.lower() not in pins), key=str.lower))


def _alias(circuit: Subcircuit, internal: str, supply: str) -> Subcircuit:
    instances = [replace(item, nodes=tuple(supply if node == internal else node
                                          for node in item.nodes))
                 for item in circuit.instances]
    return replace(circuit, instances=instances)


def reconcile_subcircuit(spice: Subcircuit, cdl: Subcircuit) -> Subcircuit:
    """Repair only a unique, CDL-proven floating-channel supply alias.

    A missing match preserves the original SPICE and its explicit X behavior.
    Multiple distinct matches are ambiguous model data and raise rather than
    selecting by net order.  No output values or transistor strengths are
    supplied by this routine.
    """
    if spice.name.lower() != cdl.name.lower() or tuple(spice.pins) != tuple(cdl.pins):
        return spice
    graph = _devices(spice)
    if graph is None:
        return spice
    corrections = []
    matches = []
    for internal in _floating_channel_nets(spice):
        for supply in graph.power_nets:
            candidate = _alias(spice, internal, supply)
            if equivalent_device_network(candidate, cdl):
                matches.append((internal, supply, candidate))
    if len(matches) > 1:
        choices = ", ".join(f"{internal}->{supply}" for internal, supply, _ in matches)
        raise NetlistError(f"{spice.name}: ambiguous shipped-source reconciliation: {choices}")
    if not matches:
        return spice
    internal, supply, candidate = matches[0]
    corrections.append({"internal_net": internal, "supply_pin": supply,
                        "reference": cdl.name})
    return replace(candidate, source_reconciliation=tuple(corrections))
