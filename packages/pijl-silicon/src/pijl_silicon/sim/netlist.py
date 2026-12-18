"""Deterministic SPICE parsing and MOS transistor graphs.

The parser preserves source order, exact pin order and device parameters.  It
implements the four-terminal MOS instances used by the three pinned standard
cell libraries; hierarchical and unsupported primitive instances remain
explicit records instead of being silently discarded.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from functools import lru_cache
from typing import Any, Iterable, Mapping


class NetlistError(ValueError):
    """A graph cannot be simulated without losing circuit information."""


class SpiceSyntaxError(NetlistError):
    """A netlist cannot be interpreted without losing circuit information."""

    def __init__(self, message: str, line: int | None = None):
        self.line = line
        super().__init__(f"SPICE line {line}: {message}" if line else message)


@dataclass(frozen=True)
class Instance:
    name: str
    nodes: tuple[str, ...]
    model: str
    parameters: Mapping[str, str]
    line: int

    @property
    def kind(self) -> str:
        return mos_kind(self.model)

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "nodes": list(self.nodes), "model": self.model,
                "kind": self.kind, "parameters": dict(sorted(self.parameters.items())),
                "line": self.line}


@dataclass
class Subcircuit:
    name: str
    pins: tuple[str, ...]
    instances: list[Instance] = field(default_factory=list)
    source_reconciliation: tuple[Mapping[str, str], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "pins": list(self.pins),
                "instances": [item.to_dict() for item in self.instances],
                "source_reconciliation": [dict(item) for item in self.source_reconciliation]}


@dataclass
class Netlist:
    subcircuits: dict[str, Subcircuit]
    source: str | None = None
    reference: "Netlist | None" = None

    def subcircuit(self, name: str) -> Subcircuit:
        try:
            circuit = self.subcircuits[name.lower()]
            if self.reference is not None:
                from .source import reconcile_subcircuit
                circuit = reconcile_subcircuit(circuit, self.reference.subcircuit(name))
            return circuit
        except KeyError as exc:
            raise KeyError(f"unknown SPICE subcircuit {name!r}") from exc

    @classmethod
    @lru_cache(maxsize=12)
    def load(cls, pdk: str, *, root: str | Path | None = None) -> "Netlist":
        """Read the shipped standard-cell SPICE source through the pinned PDK."""
        from ..pdk import load
        source = load(pdk, root=root).oracle["cell_spice"]
        netlist = read_spice(source)
        if pdk == "sky130":
            reference = source.parent.parent / "cdl" / source.with_suffix(".cdl").name
            if reference.is_file():
                # Both files are independently shipped PDK inputs.  A second
                # source is consulted only by the complete, fail-closed
                # device-isomorphism check; ordinary SPICE cells are returned
                # byte-for-byte as parsed and no PDK file is edited.
                netlist.reference = read_spice(reference)
        return netlist

    def cell(self, name: str) -> "CellGraph":
        return CellGraph.from_subcircuit(self.subcircuit(name))

    def to_dict(self) -> dict[str, Any]:
        return {"source": self.source,
                "subcircuits": [self.subcircuits[key].to_dict() for key in sorted(self.subcircuits)]}


# Model names are PDK data at this boundary, not PDK-specific engine branches.
# The two sky130 "special" devices are ordinary four-terminal switch devices in
# the shipped sequential cells.  Their analog threshold differences are not
# claimed by this digital model.
_NMOS = frozenset({
    "nmos", "nfet", "nfet_05v0", "sg13_lv_nmos", "sg13_hv_nmos",
    "sky130_fd_pr__nfet_01v8", "sky130_fd_pr__special_nfet_01v8",
    "nfet_01v8", "special_nfet_01v8",
})
_PMOS = frozenset({
    "pmos", "pfet", "pfet_05v0", "sg13_lv_pmos", "sg13_hv_pmos",
    "sky130_fd_pr__pfet_01v8", "sky130_fd_pr__pfet_01v8_hvt",
    "sky130_fd_pr__special_pfet_01v8_hvt",
    "pfet_01v8", "pfet_01v8_hvt", "special_pfet_01v8_hvt",
})


# The shipped sky130 constant cell uses this explicit two-terminal poly
# resistor subcircuit.  It is a passive, always-conducting switch element,
# not a MOS transistor and not an instance-specific behavioral shortcut.
_RESISTORS = frozenset({"sky130_fd_pr__res_generic_po"})


def mos_kind(model: str) -> str:
    name = model.lower()
    if name in _NMOS:
        return "nmos"
    if name in _PMOS:
        return "pmos"
    return "unsupported"


@dataclass(frozen=True)
class Transistor:
    name: str
    kind: str
    gate: str
    source: str
    drain: str
    bulk: str
    model: str
    width_m: float | None
    length_m: float | None
    parameters: Mapping[str, str]

    @property
    def terminals(self) -> tuple[str, str]:
        """Channel terminals in source-file order (MOS channels are symmetric)."""
        return self.source, self.drain

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "kind": self.kind, "gate": self.gate,
                "source": self.source, "drain": self.drain, "bulk": self.bulk,
                "model": self.model, "width_m": self.width_m,
                "length_m": self.length_m, "parameters": dict(sorted(self.parameters.items()))}


@dataclass(frozen=True)
class Resistor:
    """Two-terminal passive connection with geometry-derived switch strength."""
    name: str
    a: str
    b: str
    model: str
    width_m: float | None
    length_m: float | None
    parameters: Mapping[str, str]

    @property
    def conductance(self) -> float:
        if self.width_m is None or self.length_m is None or self.width_m <= 0 or self.length_m <= 0:
            raise NetlistError(f"{self.name}: positive W and L are required for switch strength")
        return self.width_m * number(self.parameters.get("m", "1")) / self.length_m

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "a": self.a, "b": self.b, "model": self.model,
                "width_m": self.width_m, "length_m": self.length_m,
                "parameters": dict(sorted(self.parameters.items()))}


@dataclass(frozen=True)
class CellGraph:
    name: str
    pins: tuple[str, ...]
    transistors: tuple[Transistor, ...]
    unsupported: tuple[Instance, ...] = ()
    resistors: tuple[Resistor, ...] = ()

    @classmethod
    def from_subcircuit(cls, circuit: Subcircuit) -> "CellGraph":
        devices = []
        resistors = []
        unsupported = []
        for item in circuit.instances:
            kind = item.kind
            if item.model.lower() in _RESISTORS and len(item.nodes) == 2:
                resistors.append(Resistor(
                    name=item.name, a=item.nodes[0], b=item.nodes[1], model=item.model,
                    width_m=number(item.parameters.get("w"), optional=True),
                    length_m=number(item.parameters.get("l"), optional=True),
                    parameters=item.parameters))
                continue
            if kind == "unsupported" or len(item.nodes) != 4:
                unsupported.append(item)
                continue
            # Subcircuit X-lines and native M-lines both use D G S B here.
            drain, gate, source, bulk = item.nodes
            devices.append(Transistor(
                name=item.name, kind=kind.upper(), gate=gate, source=source, drain=drain,
                bulk=bulk, model=item.model,
                width_m=number(item.parameters.get("w"), optional=True),
                length_m=number(item.parameters.get("l"), optional=True),
                parameters=item.parameters,
            ))
        return cls(circuit.name, circuit.pins, tuple(devices), tuple(unsupported), tuple(resistors))

    @property
    def nodes(self) -> tuple[str, ...]:
        found = set(self.pins)
        for device in self.transistors:
            found.update((device.gate, device.source, device.drain, device.bulk))
        for resistor in self.resistors:
            found.update((resistor.a, resistor.b))
        return tuple(sorted(found, key=str.lower))

    @property
    def devices(self) -> tuple[Transistor, ...]:
        return self.transistors

    @property
    def pin_order(self) -> tuple[str, ...]:
        return self.pins

    @property
    def nets(self) -> tuple[str, ...]:
        names = list(dict.fromkeys(self.pins))
        for device in self.transistors:
            for net in (device.drain, device.gate, device.source, device.bulk):
                if net not in names:
                    names.append(net)
        for resistor in self.resistors:
            for net in (resistor.a, resistor.b):
                if net not in names:
                    names.append(net)
        return tuple(names)

    @property
    def power_nets(self) -> tuple[str, ...]:
        names = {
            "VDD", "VNW", "VPB", "VPWR", "KAPWR", "VCC", "VSS", "VPW",
            "VNB", "VGND", "GND", "0",
            # Declared sky130 level-shifter supply pins, not signal inputs.
            "LOWLVPWR", "VPWRIN",
        }
        return tuple(pin for pin in self.pins if pin.upper() in names)

    @property
    def inputs(self) -> tuple[str, ...]:
        gates = {d.gate for d in self.transistors}
        return tuple(pin for pin in self.pins if pin not in self.power_nets and pin in gates)

    @property
    def outputs(self) -> tuple[str, ...]:
        channels = {d.drain for d in self.transistors} | {d.source for d in self.transistors}
        channels.update(net for resistor in self.resistors for net in (resistor.a, resistor.b))
        gates = {d.gate for d in self.transistors}
        gates = {d.gate for d in self.transistors}
        return tuple(pin for pin in self.pins if pin not in self.power_nets and pin in channels
                     and pin not in gates)

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "pins": list(self.pins), "nodes": list(self.nodes),
                "transistors": [device.to_dict() for device in self.transistors],
                "resistors": [item.to_dict() for item in self.resistors],
                "unsupported": [item.to_dict() for item in self.unsupported]}


_NUMBER = re.compile(r"^([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)([a-z]*)$", re.I)
_SUFFIX = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3,
           "mil": 25.4e-6, "u": 1e-6, "µ": 1e-6, "n": 1e-9,
           "p": 1e-12, "f": 1e-15, "a": 1e-18}


def number(text: str | None, *, optional: bool = False) -> float | None:
    if text is None:
        if optional:
            return None
        raise ValueError("missing SPICE number")
    match = _NUMBER.fullmatch(text.strip())
    if not match:
        raise SpiceSyntaxError(f"invalid SPICE number {text!r}")
    value = float(match.group(1))
    suffix = match.group(2).lower()
    if not suffix:
        return value
    # Trailing unit names (e.g. 1uF, 2ohms) follow the first scale prefix.
    for prefix in ("meg", "mil", "t", "g", "k", "m", "u", "µ", "n", "p", "f", "a"):
        if suffix.startswith(prefix):
            return value * _SUFFIX[prefix]
    raise SpiceSyntaxError(f"unknown SPICE numeric suffix {text!r}")


def _logical_lines(text: str) -> Iterable[tuple[int, str]]:
    buffered = ""
    start = 1
    for line_number, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("*"):
            continue
        if stripped.startswith("+"):
            if not buffered:
                raise SpiceSyntaxError("continuation without a statement", line_number)
            buffered += " " + stripped[1:].strip()
            continue
        if buffered:
            yield start, buffered
        buffered = stripped
        start = line_number
    if buffered:
        yield start, buffered


def parse_spice(text: str, *, source: str | None = None) -> Netlist:
    """Parse subcircuits without evaluating includes or executing model code."""
    circuits: dict[str, Subcircuit] = {}
    current: Subcircuit | None = None
    for line_number, line in _logical_lines(text):
        # A semicolon starts a comment in the pinned ngspice netlists.  '$' is
        # accepted only when preceded by whitespace, as in common SPICE decks.
        line = re.split(r"\s+;|;|\s+\$", line, maxsplit=1)[0].strip()
        if not line:
            continue
        fields = line.split()
        directive = fields[0].lower()
        if directive == ".subckt":
            if current is not None or len(fields) < 2:
                raise SpiceSyntaxError("invalid or nested .subckt", line_number)
            current = Subcircuit(fields[1], tuple(fields[2:]))
            key = current.name.lower()
            if key in circuits:
                raise SpiceSyntaxError(f"duplicate subcircuit {current.name}", line_number)
            circuits[key] = current
            continue
        if directive == ".ends":
            if current is None:
                raise SpiceSyntaxError(".ends outside .subckt", line_number)
            if len(fields) > 1 and fields[1].lower() != current.name.lower():
                raise SpiceSyntaxError("mismatched .ends", line_number)
            current = None
            continue
        if directive.startswith("."):
            # Global includes/models/options are deliberately not executed.
            if current is not None and directive not in (".end",):
                raise SpiceSyntaxError(f"unsupported in-subcircuit directive {fields[0]}", line_number)
            continue
        if current is None:
            raise SpiceSyntaxError("top-level device requires a .subckt", line_number)
        parameters: dict[str, str] = {}
        positional = []
        for token in fields[1:]:
            if "=" in token:
                name, value = token.split("=", 1)
                if not name or not value or name.lower() in parameters:
                    raise SpiceSyntaxError(f"invalid/duplicate parameter {token}", line_number)
                parameters[name.lower()] = value
            else:
                if parameters:
                    raise SpiceSyntaxError("positional field after parameter", line_number)
                positional.append(token)
        if len(positional) < 2:
            raise SpiceSyntaxError("instance has no model", line_number)
        current.instances.append(Instance(fields[0], tuple(positional[:-1]),
                                          positional[-1], parameters, line_number))
    if current is not None:
        raise SpiceSyntaxError(f"unterminated subcircuit {current.name}")
    return Netlist(circuits, source)


def read_spice(path: str | Path) -> Netlist:
    path = Path(path)
    parsed = parse_spice(path.read_text(encoding="utf-8"), source=str(path))
    return Netlist(parsed.subcircuits, str(path), parsed.reference)


def cell_graph(source: str | Path | Netlist, cell: str) -> CellGraph:
    netlist = read_spice(source) if isinstance(source, (str, Path)) else source
    return netlist.cell(cell)


# Public device vocabulary used by the simulator and transistor-view adapter.
Device = Transistor


def _device_a(self):
    return self.drain

def _device_b(self):
    return self.source

def _device_g(self):
    return self.gate

def _device_conductance(self):
    if self.width_m is None or self.length_m is None or self.width_m <= 0 or self.length_m <= 0:
        raise NetlistError(f"{self.name}: positive W and L are required for switch strength")
    multiplicity = number(self.parameters.get("m", "1"))
    fingers = number(self.parameters.get("ng", "1"))
    return self.width_m * multiplicity / (self.length_m * fingers)

Transistor.a = property(_device_a)
Transistor.b = property(_device_b)
Transistor.g = property(_device_g)
Transistor.w_m = property(lambda self: self.width_m)
Transistor.l_m = property(lambda self: self.length_m)
Transistor.conductance = property(_device_conductance)


def flatten(netlist: Netlist, cell: str) -> CellGraph:
    """Flatten shipped cell hierarchy into one deterministic transistor graph.

    Internal nets are instance-qualified; port connections and transistor
    source order are retained. Non-MOS devices remain explicit errors.
    """
    top = netlist.subcircuit(cell)
    devices: list[Transistor] = []
    resistors: list[Resistor] = []
    unsupported: list[Instance] = []

    def visit(circuit: Subcircuit, mapping: Mapping[str, str], prefix: str,
              stack: tuple[str, ...]) -> None:
        if circuit.name.lower() in stack:
            raise NetlistError(f"recursive SPICE hierarchy at {circuit.name}")
        for item in circuit.instances:
            if item.model.lower() in netlist.subcircuits:
                child = netlist.subcircuit(item.model)
                if len(item.nodes) != len(child.pins):
                    raise NetlistError(f"{item.name}: expected {len(child.pins)} pins, got {len(item.nodes)}")
                child_map = {pin: mapping.get(node, prefix + node)
                             for pin, node in zip(child.pins, item.nodes)}
                visit(child, child_map, prefix + item.name + "/", stack + (circuit.name.lower(),))
                continue
            if item.model.lower() in _RESISTORS and len(item.nodes) == 2:
                a, b = (mapping.get(n, prefix + n) for n in item.nodes)
                resistors.append(Resistor(
                    name=prefix + item.name, a=a, b=b, model=item.model,
                    width_m=number(item.parameters.get("w"), optional=True),
                    length_m=number(item.parameters.get("l"), optional=True),
                    parameters=item.parameters))
                continue
            if item.kind == "unsupported" or len(item.nodes) != 4:
                unsupported.append(item)
                continue
            drain, gate, source, bulk = (mapping.get(n, prefix + n) for n in item.nodes)
            devices.append(Transistor(
                name=prefix + item.name, kind=item.kind.upper(), gate=gate,
                source=source, drain=drain, bulk=bulk, model=item.model,
                width_m=number(item.parameters.get("w"), optional=True),
                length_m=number(item.parameters.get("l"), optional=True),
                parameters=item.parameters))

    mapping = {pin: pin for pin in top.pins}
    visit(top, mapping, "", ())
    return CellGraph(top.name, top.pins, tuple(devices), tuple(unsupported), tuple(resistors))
