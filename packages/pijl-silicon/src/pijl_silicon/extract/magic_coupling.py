"""Strict Magic ``.ext`` coupling records and routed-RC attachment.

Magic coupling is a physical pairwise capacitor, including when both nodes have
the same logical net name.  This module never fits coefficients or converts an
unmapped Magic node into a guessed pijl node.  A caller must provide the exact
mapping from Magic extraction nodes to physical routed-RC vertices.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from math import isfinite
from pathlib import Path
import shlex
from typing import Mapping


class MagicCouplingError(ValueError):
    """Malformed, ambiguous, or unbindable independent extraction data."""


@dataclass(frozen=True, slots=True)
class MagicCoupling:
    """One raw, directed ``cap`` record in Magic source order."""

    source_node: str
    target_node: str
    source_net: str
    target_net: str
    capacitance_farad: float
    source_record: str


@dataclass(frozen=True, slots=True)
class MagicExtCoupling:
    """The complete coupling subset of one Magic extraction file."""

    capacitance_scale_af: float
    couplings: tuple[MagicCoupling, ...]
    nodes: tuple[str, ...] = ()


def _physical_net(node: str) -> str:
    # Magic's own ``ext do local`` flat-cell names have no hierarchy separator.
    # For hierarchical names, the prefix before '/' is the owning cell/net.
    return node.split("/", 1)[0]


def parse_magic_ext(source: str | Path) -> MagicExtCoupling:
    """Parse ``scale`` and ``cap`` records with exact attofarad arithmetic.

    ``source`` may be text or a file path.  Capacitance is the second value in
    the ``scale`` record, in attofarads per raw ``cap`` unit.  Repeated or
    out-of-order scale records, duplicate directed pairs and non-finite values
    are rejected rather than normalized into apparently valid evidence.
    """
    try:
        text = source.read_text(encoding="utf-8") if isinstance(source, Path) else source
    except OSError as exc:
        raise MagicCouplingError(f"cannot read Magic .ext: {exc}") from exc
    if not isinstance(text, str):
        raise MagicCouplingError("Magic .ext input must be text or a path")
    scale = None
    records = []
    seen = set()
    nodes = set()
    for line_number, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            fields = shlex.split(line, comments=False, posix=True)
        except ValueError as exc:
            raise MagicCouplingError(f"line {line_number}: invalid .ext quoting: {exc}") from exc
        if not fields:
            continue
        if fields[0] == "scale":
            if len(fields) != 4 or scale is not None:
                raise MagicCouplingError(f"line {line_number}: invalid or repeated scale record")
            try:
                resistance, capacitance, length = (Fraction(field) for field in fields[1:])
            except (ValueError, ZeroDivisionError) as exc:
                raise MagicCouplingError(f"line {line_number}: invalid scale record") from exc
            if resistance <= 0 or capacitance <= 0 or length <= 0:
                raise MagicCouplingError(f"line {line_number}: scale values must be positive")
            scale = capacitance
            continue
        if fields[0] in {"node", "substrate"} and len(fields) >= 2:
            if fields[1] in nodes:
                raise MagicCouplingError(f"line {line_number}: duplicate extraction node")
            nodes.add(fields[1])
        if fields[0] != "cap":
            continue
        if len(fields) != 4:
            raise MagicCouplingError(f"line {line_number}: invalid cap record")
        if scale is None:
            raise MagicCouplingError(f"line {line_number}: cap record precedes scale")
        source_node, target_node = fields[1:3]
        if not source_node or not target_node:
            raise MagicCouplingError(f"line {line_number}: empty coupling node")
        identity = (source_node, target_node)
        if identity in seen:
            raise MagicCouplingError(f"line {line_number}: duplicate cap {source_node!r} {target_node!r}")
        seen.add(identity)
        try:
            raw = Decimal(fields[3])
            if not raw.is_finite():
                raise InvalidOperation
            value = raw * Decimal(scale.numerator) / Decimal(scale.denominator) * Decimal("1e-18")
            capacitance = float(value)
        except (InvalidOperation, ValueError, OverflowError) as exc:
            raise MagicCouplingError(f"line {line_number}: coupling must be finite") from exc
        if not isfinite(capacitance):
            raise MagicCouplingError(f"line {line_number}: coupling must be finite")
        records.append(MagicCoupling(source_node, target_node,
                                     _physical_net(source_node), _physical_net(target_node),
                                     capacitance, line))
    return MagicExtCoupling(float(scale) if scale is not None else 1.0, tuple(records),
                            tuple(sorted(nodes)))


def apply_magic_coupling(report: Mapping, source: str | Path,
                         node_map: Mapping[str, tuple[str, str]]) -> dict:
    """Replace analytic coupling with raw Magic records bound to exact vertices.

    The input report is not mutated.  Existing analytic records are removed as
    a set, never doubled with Magic.  Empty Magic coupling is valid only with an
    empty map; supplying unused mappings is an integration error.  Every output
    node must be present in the same-net physical distributed RC topology.
    """
    if not isinstance(node_map, Mapping):
        raise MagicCouplingError("Magic node map must be a mapping")
    result = deepcopy(dict(report))
    available = set()
    for net in result.get("nets", []):
        name = net.get("name")
        for node in net.get("nodes", []):
            identity = (name, node.get("id"))
            if identity in available:
                raise MagicCouplingError(f"duplicate routed RC node {identity!r}")
            available.add(identity)
    # Instance-local source rectangles are isolated attachment vertices,
    # deliberately separate from the routed signal-net list.  They carry no
    # inferred connectivity or parasitic of their own; only exact extraction
    # identities may bind here, and all other unknown identities still fail.
    for pin in result.get("physical_pin_nodes", []):
        identity = (pin.get("net"), pin.get("node"))
        if identity in available:
            raise MagicCouplingError(f"duplicate routed RC node {identity!r}")
        available.add(identity)
    used_nodes = set()
    couplings = []
    parsed = parse_magic_ext(source)
    for record in parsed.couplings:
        endpoints = []
        for node in (record.source_node, record.target_node):
            if node not in node_map:
                raise MagicCouplingError(f"unmapped Magic coupling node {node!r}")
            identity = node_map[node]
            if (not isinstance(identity, tuple) or len(identity) != 2
                    or not all(isinstance(item, str) and item for item in identity)):
                raise MagicCouplingError(f"invalid routed RC binding for Magic node {node!r}")
            if identity not in available:
                raise MagicCouplingError(f"unknown routed RC node {identity!r}")
            used_nodes.add(node)
            endpoints.append(identity)
        (left_net, left_node), (right_net, right_node) = endpoints
        couplings.append({"from_net": left_net, "from_node": left_node,
                          "to_net": right_net, "to_node": right_node,
                          "capacitance_farad": record.capacitance_farad,
                          "source_record": record.source_record})
    result["coupling_capacitances"] = couplings
    coverage = deepcopy(result.get("coverage", {}))
    coverage["coupling_capacitance"] = bool(couplings)
    coverage["coupling_model"] = "Magic .ext cap records"
    result["coverage"] = coverage
    return result


__all__ = ["MagicCouplingError", "MagicCoupling", "MagicExtCoupling",
           "parse_magic_ext", "apply_magic_coupling"]
