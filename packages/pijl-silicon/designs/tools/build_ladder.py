#!/usr/bin/env python3
"""Build the append-only pijl-silicon test ladder.

The board descriptions below are the source of the *initial* v1 files. Once a
file has been committed, --check is the normal mode: regeneration is a
byte-for-byte check, not a licence to replace a checked-in design.  The
checked-in macro is also the source used for its generic cell netlist.

Run from the repository root, with pijl installed:

    python packages/pijl-silicon/designs/tools/build_ladder.py --write
    python packages/pijl-silicon/designs/tools/build_ladder.py --check

The second command also validates every checked-in netlist with an independent
plain-Python evaluator and compares it with pijl.engine.  No PDK is needed for
the generic designs.  PDK-specific exports are separate, later additions.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FORMAT = "pijl-silicon-cell-netlist"
VERSION = 1


class Board:
    """Small deterministic board builder; positions are editor-only."""

    def __init__(self) -> None:
        self.parts: dict[int, tuple] = {}
        self.wires: dict[int, tuple] = {}
        self.uid = 0

    def part(self, kind: str, label: str = "", width: int = 1, **props) -> int:
        self.uid += 1
        uid = self.uid
        self.parts[uid] = (
            kind,
            label,
            100.0 * (uid % 12),
            80.0 * (uid // 12),
            ({"width": width} if width > 1 else {}) | props,
        )
        return uid

    def input(self, name: str, width: int = 1) -> int:
        return self.part("IN", name, width)

    def output(self, name: str, width: int = 1) -> int:
        return self.part("OUT", name, width)

    def gate(self, kind: str, *sources: tuple[int, int]) -> int:
        uid = self.part(kind)
        for i, (src, pin) in enumerate(sources):
            self.wire(src, pin, uid, i)
        return uid

    def wire(self, src: int, src_pin: int, dst: int, dst_pin: int) -> None:
        self.uid += 1
        self.wires[self.uid] = (
            ("p", src, False, src_pin),
            ("p", dst, True, dst_pin),
            (),
            None,
            None,
        )

    def snapshot(self):
        from pijl.snapshot import Snapshot

        return Snapshot(dict(self.parts), dict(self.wires))


@dataclass(frozen=True)
class Design:
    name: str
    title: str
    description: str
    builder: Any
    dependencies: tuple[str, ...] = ()
    vectors: str = "exhaustive"
    count: int = 0
    truth: Any = None


DESIGNS: list[Design] = []


def design(name: str, title: str, description: str, dependencies=(), vectors="exhaustive", count=0, truth=None):
    def register(builder):
        DESIGNS.append(Design(name, title, description, builder, tuple(dependencies), vectors, count, truth))
        return builder

    return register


@design("inverter", "inverter", "One generic pijl NOT gate.")
def inverter():
    b = Board()
    a, y = b.input("a"), b.output("y")
    g = b.gate("NOT", (a, 0))
    b.wire(g, 0, y, 0)
    return b


@design("nand2", "nand2", "One generic pijl two-input NAND gate.")
def nand2():
    b = Board()
    a, c = b.input("a"), b.input("b")
    y = b.output("y")
    g = b.gate("NAND", (a, 0), (c, 0))
    b.wire(g, 0, y, 0)
    return b


@design("half_adder", "half adder", "Sum XOR and carry AND; XOR and AND remain distinct exported cells.")
def half_adder():
    b = Board()
    a, c = b.input("a"), b.input("b")
    total, carry = b.output("sum"), b.output("carry")
    x = b.gate("XOR", (a, 0), (c, 0))
    n = b.gate("AND", (a, 0), (c, 0))
    b.wire(x, 0, total, 0)
    b.wire(n, 0, carry, 0)
    return b


def full_adder_truth(case):
    total = case["a"] + case["b"] + case["cin"]
    return {"sum": total & 1, "cout": int(total >= 2)}


@design(
    "full_adder", "full adder", "Two half-adder macros plus an OR carry combine.",
    ("half_adder",), truth=full_adder_truth,
)
def full_adder():
    b = Board()
    a, c, ci = b.input("a"), b.input("b"), b.input("cin")
    total, co = b.output("sum"), b.output("cout")
    h1 = b.part("macro:half_adder")
    h2 = b.part("macro:half_adder")
    b.wire(a, 0, h1, 0)
    b.wire(c, 0, h1, 1)
    b.wire(h1, 0, h2, 0)
    b.wire(ci, 0, h2, 1)
    carry = b.gate("OR", (h1, 1), (h2, 1))
    b.wire(h2, 0, total, 0)
    b.wire(carry, 0, co, 0)
    return b


def ripple_builder(width: int):
    def build():
        b = Board()
        a, c, ci = b.input("a", width), b.input("b", width), b.input("cin")
        total, co = b.output("sum", width), b.output("cout")
        wire_widths = {}
        a_split = b.part("SPLIT", width=width, pattern="1x%d" % width)
        b_split = b.part("SPLIT", width=width, pattern="1x%d" % width)
        sum_merge = b.part("SPLIT", width=width, pattern="1x%d" % width, flip=True)
        for src, dst in ((a, a_split), (c, b_split), (sum_merge, total)):
            b.wire(src, 0, dst, 0)
            wire_widths[max(b.wires)] = width
        stages = []
        for i in range(width):
            stage = b.part("macro:full_adder")
            b.wire(a_split, i, stage, 0)
            b.wire(b_split, i, stage, 1)
            if i == 0:
                b.wire(ci, 0, stage, 2)
            else:
                b.wire(stages[-1], 1, stage, 2)
            b.wire(stage, 0, sum_merge, i)
            stages.append(stage)
        b.wire(stages[-1], 1, co, 0)
        from pijl.snapshot import Snapshot
        return Snapshot(dict(b.parts), dict(b.wires), wire_widths=wire_widths)

    return build


def adder_truth(case, width):
    total = case["a"] + case["b"] + case["cin"]
    return {"sum": total & ((1 << width) - 1), "cout": total >> width}


def ripple_vectors(width: int, count: int):
    mask = (1 << width) - 1
    directed = [
        (0, 0, 0),
        (mask, 0, 0),
        (0, mask, 0),
        (mask, mask, 0),
        (mask, mask, 1),
        (0, 0, 1),
        (mask, 1, 0),
        (1, 1, 1),
        (0x55555555 & mask, 0xAAAAAAAA & mask, 0),
        (0xAAAAAAAA & mask, 0xAAAAAAAA & mask, 1),
        (1 << (width - 1), (1 << (width - 1)) - 1, 1),
    ]
    if width == 32:
        directed.extend([(0xFFFFFFFF, 0x80000000, 1), (0x7FFFFFFF, 0x80000000, 0)])
    return directed, mask


for width in (4, 8, 32):
    def _adder_truth(case, width=width):
        return adder_truth(case, width)
    design(
        f"ripple_adder_{width}",
        f"ripple adder {width}",
        f"{width}-bit combinational ripple-carry adder built from full-adder macros.",
        ("full_adder",),
        "directed-plus-seeded-random",
        512 if width < 32 else 256,
        _adder_truth,
    )(ripple_builder(width))


def mux_tree_truth(case):
    return {"y": case[f"d{case['sel0'] + 2 * case['sel1']}"]}


@design(
    "mux_tree", "4-way mux tree",
    "Three generic 2:1 muxes, each AND/OR with a shared inverted select; two select bits choose d0..d3.",
    truth=mux_tree_truth,
)
def mux_tree():
    b = Board()
    data = [b.input(f"d{i}") for i in range(4)]
    sel0, sel1 = b.input("sel0"), b.input("sel1")
    y = b.output("y")

    def mux2(lo, hi, sel, inverted_sel):
        low = b.gate("AND", (lo, 0), (inverted_sel, 0))
        high = b.gate("AND", (hi, 0), (sel, 0))
        return b.gate("OR", (low, 0), (high, 0))

    not0 = b.gate("NOT", (sel0, 0))
    not1 = b.gate("NOT", (sel1, 0))
    pair0 = mux2(data[0], data[1], sel0, not0)
    pair1 = mux2(data[2], data[3], sel0, not0)
    picked = mux2(pair0, pair1, sel1, not1)
    b.wire(picked, 0, y, 0)
    return b


def decoder_truth(case):
    selected = case["a0"] + 2 * case["a1"] + 4 * case["a2"]
    return {f"y{i}": int(i == selected) for i in range(8)}


@design(
    "decoder", "3-to-8 decoder",
    "Eight one-hot minterms over three scalar address inputs, using generic NOT/AND gates.",
    truth=decoder_truth,
)
def decoder():
    b = Board()
    address = [b.input(f"a{i}") for i in range(3)]
    outputs = [b.output(f"y{i}") for i in range(8)]
    inverted = [b.gate("NOT", (a, 0)) for a in address]
    for i, out in enumerate(outputs):
        terms = [inverted[bit] if not (i >> bit) & 1 else address[bit] for bit in range(3)]
        first = b.gate("AND", (terms[0], 0), (terms[1], 0))
        minterm = b.gate("AND", (first, 0), (terms[2], 0))
        b.wire(minterm, 0, out, 0)
    return b


def alu_truth(case):
    a, b, op = case["a"], case["b"], case["op"]
    mask = 0xFF
    if op < 4:
        values = (a & b, a | b, a ^ b, (~a) & mask)
        return {"result": values[op], "cout": 0}
    total = a + b if op == 4 else a + ((~b) & mask) + 1
    return {"result": total & mask, "cout": (total >> 8) & 1}


def alu_vectors(count=256):
    rng = __import__("random").Random(0)
    directed = [
        (0, 0, 0), (0xFF, 0, 0), (0xAA, 0x55, 1),
        (0xAA, 0x55, 2), (0xF0, 0x0F, 2), (0, 0xFF, 3),
        (0, 0, 4), (0xFF, 1, 4), (0x7F, 1, 4),
        (0x55, 0xAA, 4), (0, 0, 5), (0, 1, 5),
        (1, 1, 5), (0x80, 1, 5), (0xFF, 0xFF, 5),
    ]
    cases = [{"a": a, "b": b, "op": op} for a, b, op in directed]
    cases.extend({"a": rng.randrange(256), "b": rng.randrange(256), "op": rng.randrange(6)} for _ in range(count))
    return cases


@design(
    "alu", "8-bit ALU",
    "AND, OR, XOR, NOT-A, ADD and SUB selected by op=0..5; add/sub share a ripple adder and export carry.",
    ("ripple_adder_8",), vectors="directed-plus-seeded-random", count=256, truth=alu_truth,
)
def alu():
    b = Board()
    a, c, op = b.input("a", 8), b.input("b", 8), b.input("op", 3)
    result, cout = b.output("result", 8), b.output("cout")
    widths = {}
    a_split = b.part("SPLIT", width=8, pattern="1x8")
    b_split = b.part("SPLIT", width=8, pattern="1x8")
    op_split = b.part("SPLIT", width=3, pattern="1x3")
    merge = b.part("SPLIT", width=8, pattern="1x8", flip=True)
    for src, dst in ((a, a_split), (c, b_split), (op, op_split), (merge, result)):
        b.wire(src, 0, dst, 0)
        widths[max(b.wires)] = 3 if src == op else 8
    arithmetic = b.part("macro:ripple_adder_8")
    b.wire(a, 0, arithmetic, 0); widths[max(b.wires)] = 8
    arithmetic_sum = b.part("SPLIT", width=8, pattern="1x8")
    b.wire(arithmetic, 0, arithmetic_sum, 0); widths[max(b.wires)] = 8
    is_sub = b.gate("AND", (op_split, 0), (op_split, 2))
    arithmetic_b = b.part("SPLIT", width=8, pattern="1x8", flip=True)
    b.wire(arithmetic_b, 0, arithmetic, 1); widths[max(b.wires)] = 8
    b.wire(is_sub, 0, arithmetic, 2)
    for i in range(8):
        not_b = b.gate("NOT", (b_split, i))
        not_sub = b.gate("NOT", (is_sub, 0))
        b_and_not_sub = b.gate("AND", (b_split, i), (not_sub, 0))
        not_b_and_sub = b.gate("AND", (not_b, 0), (is_sub, 0))
        selected_b = b.gate("OR", (b_and_not_sub, 0), (not_b_and_sub, 0))
        b.wire(selected_b, 0, arithmetic_b, i)

        bit_ops = [
            b.gate("AND", (a_split, i), (b_split, i)),
            b.gate("OR", (a_split, i), (b_split, i)),
            b.gate("XOR", (a_split, i), (b_split, i)),
            b.gate("NOT", (a_split, i)),
        ]
        # A balanced four-way tree for op 0..3, selected by op[1:0].
        pair0_lo = b.gate("AND", (bit_ops[0], 0), (b.gate("NOT", (op_split, 0)), 0))
        pair0_hi = b.gate("AND", (bit_ops[1], 0), (op_split, 0))
        pair0 = b.gate("OR", (pair0_lo, 0), (pair0_hi, 0))
        pair1_lo = b.gate("AND", (bit_ops[2], 0), (b.gate("NOT", (op_split, 0)), 0))
        pair1_hi = b.gate("AND", (bit_ops[3], 0), (op_split, 0))
        pair1 = b.gate("OR", (pair1_lo, 0), (pair1_hi, 0))
        not_op1 = b.gate("NOT", (op_split, 1))
        logical_lo = b.gate("AND", (pair0, 0), (not_op1, 0))
        logical_hi = b.gate("AND", (pair1, 0), (op_split, 1))
        logical = b.gate("OR", (logical_lo, 0), (logical_hi, 0))
        not_op2 = b.gate("NOT", (op_split, 2))
        final_lo = b.gate("AND", (logical, 0), (not_op2, 0))
        final_hi = b.gate("AND", (arithmetic_sum, i), (op_split, 2))
        final = b.gate("OR", (final_lo, 0), (final_hi, 0))
        b.wire(final, 0, merge, i)
    # Carry is meaningful only for arithmetic opcodes, zero for all four logical ones.
    carry = b.gate("AND", (arithmetic, 1), (op_split, 2))
    b.wire(carry, 0, cout, 0)
    from pijl.snapshot import Snapshot
    return Snapshot(dict(b.parts), dict(b.wires), wire_widths=widths)


class RegisterFileModel:
    """Plain-Python architectural reference: 16 x 8 bits, write-before-read."""

    def __init__(self):
        self.words = [0] * 16

    def read(self, case):
        return {"rd0": self.words[case["ra0"]], "rd1": self.words[case["ra1"]]}

    def edge(self, case):
        if case["we"]:
            self.words[case["wa"]] = case["wd"]


def register_file_vectors(count=64):
    rng = __import__("random").Random(0)
    directed = [
        (0, 0x00, 1, 0, 0), (0, 0xA5, 1, 0, 1), (0, 0x5A, 0, 0, 1),
        (15, 0xFF, 1, 15, 15), (15, 0x11, 0, 15, 0), (1, 0x7E, 1, 1, 15),
        (1, 0x81, 1, 1, 0), (15, 0x00, 0, 1, 15),
    ]
    cases = [{"wa": wa, "wd": wd, "we": we, "ra0": ra0, "ra1": ra1} for wa, wd, we, ra0, ra1 in directed]
    cases.extend({
        "wa": rng.randrange(16), "wd": rng.randrange(256), "we": rng.randrange(2),
        "ra0": rng.randrange(16), "ra1": rng.randrange(16),
    } for _ in range(count))
    return cases


def register_file_builder():
    from pijl.snapshot import Snapshot
    b = Board()
    wa, wd, we = b.input("wa", 4), b.input("wd", 8), b.input("we")
    ra0, ra1, clk = b.input("ra0", 4), b.input("ra1", 4), b.input("clk")
    rd0, rd1 = b.output("rd0", 8), b.output("rd1", 8)
    widths = {}
    def wide(src, dst, width=8):
        b.wire(src, 0, dst, 0)
        widths[max(b.wires)] = width
    wa_split = b.part("SPLIT", width=4, pattern="1x4")
    wide(wa, wa_split, 4)
    registers, read_wires = [], {0: [], 1: []}
    for address in range(16):
        terms = [
            (b.gate("NOT", (wa_split, bit)), 0) if not (address >> bit) & 1
            else (wa_split, bit)
            for bit in range(4)
        ]
        # Pair the four address literals, then AND the pairs and write enable.
        pair0 = b.gate("AND", terms[0], terms[1])
        pair1 = b.gate("AND", terms[2], terms[3])
        selected = b.gate("AND", (pair0, 0), (pair1, 0))
        enabled = b.gate("AND", (selected, 0), (we, 0))
        reg = b.part("REG", width=8, en=True)
        wide(wd, reg)
        b.wire(enabled, 0, reg, 1)
        b.wire(clk, 0, reg, 2)
        registers.append(reg)
    for address_input, output in ((ra0, rd0), (ra1, rd1)):
        address_split = b.part("SPLIT", width=4, pattern="1x4")
        wide(address_input, address_split, 4)
        level = registers
        for bit in range(4):
            inverted = b.gate("NOT", (address_split, bit))
            following = []
            for i in range(0, len(level), 2):
                lo_split = b.part("SPLIT", width=8, pattern="1x8")
                hi_split = b.part("SPLIT", width=8, pattern="1x8")
                merge = b.part("SPLIT", width=8, pattern="1x8", flip=True)
                wide(level[i], lo_split)
                wide(level[i + 1], hi_split)
                for lane in range(8):
                    low = b.gate("AND", (lo_split, lane), (inverted, 0))
                    high = b.gate("AND", (hi_split, lane), (address_split, bit))
                    picked = b.gate("OR", (low, 0), (high, 0))
                    b.wire(picked, 0, merge, lane)
                following.append(merge)
            level = following
        wide(level[0], output)
    return Snapshot(dict(b.parts), dict(b.wires), wire_widths=widths)


@design(
    "register_file", "16 x 8 register file",
    "Sixteen enabled 8-bit REG primitives, decoded rising-edge writes and two asynchronous 16-way read trees.",
    ("mux_tree",), vectors="sequential-directed-plus-seeded-random", count=64,
)
def register_file():
    return register_file_builder()


# ---- pijl export: a real JSON load and macro pin resolution -----------------------


def make_project(root: Path, definitions: dict[str, Design]) -> None:
    """Save initial boards through pijl.storage, dependencies before users."""
    from pijl.engine import Engine
    from pijl.project import Project
    from pijl.snapshot import Snapshot
    from pijl.storage import MacroStore

    old = os.environ.get("PIJL_DATA")
    os.environ["PIJL_DATA"] = str(root)
    try:
        project = Project.open("ladder")
        # Headless projects don't auto-enable bundled mods. The register file uses
        # pijl's stock REG type, so register that implementation explicitly.
        from pijl.bundled.junk.parts import Reg
        from pijl.engine import Engine as _Engine
        engine = _Engine(project.path)
        if "REG" not in engine.catalog.registry:
            engine.catalog.registry.add(Reg)
        store = MacroStore(project.macros_dir)
        for d in definitions.values():
            board = d.builder()
            snapshot = board if isinstance(board, Snapshot) else board.snapshot()
            store.save(d.name, snapshot, engine.catalog, title=d.title)
    finally:
        if old is None:
            os.environ.pop("PIJL_DATA", None)
        else:
            os.environ["PIJL_DATA"] = old


def lane_end(end: tuple, layouts: dict[int, Any]) -> list[tuple[int, str, int, int, bool]]:
    """Expand one pin end into (part uid, pin name, pin index, lane) ends."""
    if end[0] != "p":
        raise ValueError("ladder boards deliberately use pin-to-pin wires")
    _, uid, is_input, index = end
    lay = layouts[uid]
    names = lay.ins if is_input else lay.outs
    widths = lay.widths
    offset = index if is_input else len(lay.ins) + index
    width = widths[offset] if isinstance(widths, (tuple, list)) else widths.get(names[index], 1)
    # Return raw board ends. add_end expands the selected pin once; this helper
    # intentionally never calls itself recursively.
    return [(uid, names[index], index, lane, is_input) for lane in range(width)]


def export_netlist(path: Path, project: Path, name: str, pdk: str = "generic") -> dict:
    """Flatten pijl macros into a deterministic scalar cell netlist.

    The input is decoded by pijl.storage.load_file.  Macro pins are resolved by
    their saved port uid, and macro bodies are recursively flattened.  This is
    deliberately not a second, handwritten representation of the circuit.
    """
    from pijl.engine import Engine
    from pijl.parts.registry import layout_of
    from pijl.snapshot import MACRO

    engine = Engine(project)
    top = engine.macro(str(path))
    bodies: dict[str, Any] = {}
    pins: dict[tuple[str, int, int, int], str] = {}
    nets: dict[str, dict[str, list]] = {}
    cells: list[dict] = []

    def net(n: str) -> dict:
        # A later pin on a wire may be processed after that wire was joined
        # into a macro-port net. Never recreate the aliased wire in that case.
        while n in aliases:
            n = aliases[n]
        return nets.setdefault(n, {"name": n, "drivers": [], "loads": []})

    def macro_body(macro_name: str):
        if macro_name not in bodies:
            bodies[macro_name] = engine.catalog.get(MACRO + macro_name)
        return bodies[macro_name]

    def add_end(ref: tuple, n: str, layouts: dict[int, Any], instance: str, cells_here: dict, body):
        uid, pin_name, pin_index, lane, is_input = ref
        kind = cells_here[uid][0]
        if kind in ("IN", "OUT"):
            internal = pins[(instance, uid, 0 if kind == "OUT" else 1, lane)]
            join(internal, n)
        elif kind.startswith(MACRO):
            mt = macro_body(kind[len(MACRO):])
            port_uid = (mt.in_ids if is_input else mt.out_ids)[pin_index]
            child = f"{instance}/{uid}"
            internal = pins[(child, port_uid, 0 if is_input else 1, lane)]
            join(internal, n)
        elif kind == "SPLIT":
            lay = layouts[uid]
            absolute_pin = pin_index if is_input else lay.n_in + pin_index
            for group in lay.joins:
                if any(member[0] == absolute_pin for member in group):
                    bus_pin, bus_first, bus_width = group[0]
                    fan_pin, fan_first, fan_width = group[1]
                    assert bus_pin in (0, lay.n_in)
                    assert fan_width == bus_width
                    join(f"__split/{instance}/{uid}/{bus_first + lane}", n)
                    break
            else:
                raise AssertionError(f"unjoined SPLIT pin {instance}/{uid}/{pin_index}")
        else:
            cell_id = f"{instance}/{uid}"
            net(n)["drivers" if not is_input else "loads"].append({"cell": cell_id, "pin": pin_name, "lane": lane})

    def join(a: str, b: str) -> None:
        """Union two net names, preserving the smaller deterministic name."""
        ra, rb = root_of(a), root_of(b)
        if ra == rb:
            return
        net(ra)
        net(rb)
        keep, drop = sorted((ra, rb))
        aliases[drop] = keep
        old = nets.pop(drop)
        dst = net(keep)
        for side in ("drivers", "loads"):
            dst[side].extend(old[side])

    aliases: dict[str, str] = {}

    def root_of(n: str) -> str:
        while n in aliases:
            n = aliases[n]
        return n

    # A two-pass flatten: create primitive cells and nets, then resolve unions.
    def flatten(macro, instance: str, is_top: bool = False) -> None:
        body = macro.body
        types = {uid: engine.catalog.get(data[0]) for uid, data in body.parts.items()}
        layouts = {uid: layout_of(t, body.parts[uid][4]) for uid, t in types.items()}
        for uid in sorted(body.parts):
            kind, label, x, y, props = body.parts[uid]
            if kind in ("IN", "OUT"):
                # Keep the boundary terminal on a private net. Instantiating the
                # macro joins that net to the parent's wire; at the top it stays.
                lay = layouts[uid]
                port_index = (macro.out_ids if kind == "OUT" else macro.in_ids).index(uid)
                port_name = (macro.outs if kind == "OUT" else macro.ins)[port_index]
                width = lay.widths[0]
                for lane in range(width):
                    private = f"__port/{instance}/{uid}/{lane}"
                    pins[(instance, uid, 0 if kind == "OUT" else 1, lane)] = private
                    if is_top:
                        terminal = {"pin": port_name if width == 1 else f"{port_name}[{lane}]"}
                        net(private)["loads" if kind == "OUT" else "drivers"].append(terminal)
            elif kind.startswith(MACRO):
                mt = macro_body(kind[len(MACRO):])
                child = f"{instance}/{uid}"
                port_ids = mt.in_ids + mt.out_ids
                widths = layout_of(mt, {}).widths
                for port_index, port_uid in enumerate(port_ids):
                    width = widths[port_index]
                    for lane in range(width):
                        private = f"__port/{child}/{port_uid}/{lane}"
                        pins[(child, port_uid, 0 if port_uid in mt.in_ids else 1, lane)] = private
                        net(private)
                flatten(mt, f"{instance}/{uid}")
            elif kind != "SPLIT":
                cell_id = f"{instance}/{uid}"
                lay = layouts[uid]
                item = {"id": cell_id, "kind": kind, "pins": {"ins": list(lay.ins), "outs": list(lay.outs)}}
                if kind == "REG":
                    item["width"] = int(props.get("width", 1))
                    item["en"] = bool(props.get("en", False))
                    item["rst"] = bool(props.get("rst", False))
                    item["initial"] = 0
                cells.append(item)
        for uid in sorted(body.wires):
            src, dst = body.wires[uid][:2]
            base = f"{instance}/n{uid}"
            for lane, (s, d) in enumerate(zip(lane_end(src, layouts), lane_end(dst, layouts))):
                n = base if lane == 0 else f"{base}[{lane}]"
                net(n)
                add_end(s, n, layouts, instance, body.parts, body)
                add_end(d, n, layouts, instance, body.parts, body)

    flatten(top, name, is_top=True)
    # Union-find above is intentionally resolved before final references are emitted.
    canonical = {n: root_of(n) for n in list(nets)}
    for n in list(nets):
        if root_of(n) != n:
            join(n, root_of(n))
    out_nets = []
    for n in sorted(nets):
        item = nets[n]
        for side in ("drivers", "loads"):
            item[side] = sorted(item[side], key=lambda x: json.dumps(x, sort_keys=True))
        out_nets.append(item)
    return {
        "format": FORMAT,
        "version": VERSION,
        "name": name,
        "pdk": pdk,
        "source": "macro.json",
        "inputs": [{"name": n, "width": layout_of(top, {}).widths[i]} for i, n in enumerate(top.ins)],
        "outputs": [{"name": n, "width": layout_of(top, {}).widths[len(top.ins) + i]} for i, n in enumerate(top.outs)],
        "cells": sorted(cells, key=lambda c: c["id"]),
        "nets": out_nets,
    }


# ---- independent scalar netlist evaluator ----------------------------------------


def eval_netlist(doc: dict, inputs: dict[str, int], state=None, rising=False):
    values: dict[str, int] = {}
    for n in doc["nets"]:
        for driver in n["drivers"]:
            if "cell" not in driver:
                continue
    for d in doc["inputs"]:
        for lane in range(d["width"]):
            terminal = d["name"] if d["width"] == 1 else f"{d['name']}[{lane}]"
            matches = [n for n in doc["nets"] if any(
                p.get("pin") == terminal and "cell" not in p for p in n["drivers"]
            )]
            if len(matches) != 1:
                raise AssertionError(f"input {terminal} has {len(matches)} nets")
            values[matches[0]["name"]] = (inputs[d["name"]] >> lane) & 1
    cells = {c["id"]: c for c in doc["cells"]}
    cell_outputs = {c["id"]: {p: "X" for p in c["pins"]["outs"]} for c in doc["cells"]}
    if state is not None:
        for c in doc["cells"]:
            if c["kind"] == "REG":
                value = state.get(c["id"], c.get("initial", 0))
                if value != "X":
                    cell_outputs[c["id"]][c["pins"]["outs"][0]] = value
    cell_input_nets = {(load["cell"], load["pin"], load.get("lane", 0)): net["name"] for net in doc["nets"] for load in net["loads"] if "cell" in load}
    for _ in range(max(8, len(cells) * 2 + 2)):
        changed = False
        for n in doc["nets"]:
            vs = []
            for d in n["drivers"]:
                if "cell" in d:
                    out = cell_outputs[d["cell"]][d["pin"]]
                    if isinstance(out, int) and out not in (0, 1):
                        out = (out >> d.get("lane", 0)) & 1
                    vs.append(out)
                else:
                    vs.append(values.get(n["name"], "X"))
            value = "Z"
            for v in vs:
                if v != "Z":
                    value = v if value == "Z" else (value if value == v else "X")
            if values.get(n["name"], "Z") != value:
                values[n["name"]] = value
                changed = True
        for c in doc["cells"]:
            args = []
            for p in c["pins"]["ins"]:
                net_name = cell_input_nets.get((c["id"], p, 0))
                found = values.get(net_name, "Z") if net_name is not None else "Z"
                args.append(0 if found == "Z" else found)
            def inv(a): return "X" if a == "X" else 1 - a
            def op(a, b, kind):
                if a == "X" or b == "X":
                    return "X"
                return int({"AND": a and b, "OR": a or b, "XOR": a != b, "NAND": not (a and b)}[kind])
            if c["kind"] == "REG":
                # Sequential state never participates in the combinational fixed point.
                # Only the explicit rising-edge update below may change Q.
                continue
            else:
                result = {"NOT": lambda: inv(args[0]), "BUF": lambda: args[0], "AND": lambda: op(*args, "AND"), "OR": lambda: op(*args, "OR"), "XOR": lambda: op(*args, "XOR"), "NAND": lambda: op(*args, "NAND")}[c["kind"]]()
            if cell_outputs[c["id"]][c["pins"]["outs"][0]] != result:
                cell_outputs[c["id"]][c["pins"]["outs"][0]] = result
                changed = True
        if not changed:
            break
    else:
        raise AssertionError("netlist did not settle")
    if state is not None and rising:
        for c in doc["cells"]:
            if c["kind"] != "REG":
                continue
            def pin(name, lane=0):
                net_name = cell_input_nets.get((c["id"], name, lane))
                return values.get(net_name, "Z") if net_name is not None else "Z"
            dval = 0
            for lane in range(c["width"]):
                v = pin("d", lane)
                if v == "X":
                    dval = "X"
                    break
                dval |= (v & 1) << lane
            if c.get("rst") and pin("rst") == 1:
                state[c["id"]] = 0
            elif not c.get("en") or pin("en") == 1:
                state[c["id"]] = dval
    result = {}
    for p in doc["outputs"]:
        lanes = []
        for lane in range(p["width"]):
            terminal = p["name"] if p["width"] == 1 else f"{p['name']}[{lane}]"
            matches = [n for n in doc["nets"] if any(
                l.get("pin") == terminal and "cell" not in l for l in n["loads"]
            )]
            if len(matches) != 1:
                raise AssertionError(f"output {terminal} has {len(matches)} nets")
            lanes.append(values.get(matches[0]["name"], "Z"))
        result[p["name"]] = lanes[0] if p["width"] == 1 else (
            sum(v << lane for lane, v in enumerate(lanes))
            if all(isinstance(v, int) for v in lanes) else "X"
        )
    return result



def read_harness(h):
    from pijl.logic import Logic, ints
    got = {}
    for name, value in h.read().items():
        if isinstance(value, Logic):
            vals, known = ints(value)
            got[name] = int(vals) if bool(known) else str(value)
        else:
            got[name] = int(str(value)) if str(value) in ("0", "1") else str(value)
    return got


def check_one(d: Design, project: Path) -> int:
    path = ROOT / d.name / "v1" / "macro.json"
    doc_path = ROOT / d.name / "v1" / "generic.json"
    doc = json.loads(doc_path.read_text())
    assert doc["format"] == FORMAT and doc["version"] == VERSION
    from pijl.engine import Engine
    h = Engine(project).harness(str(path))
    if d.name == "register_file":
        cases = register_file_vectors(d.count)
    elif d.vectors == "exhaustive":
        cases = [dict(zip(h.inputs, map(int, bits))) for bits in __import__("itertools").product((0, 1), repeat=len(h.inputs))]
    elif d.name == "alu":
        cases = alu_vectors(d.count)
    elif d.name == "register_file":
        cases = register_file_vectors(d.count)
    else:
        import random
        rng = random.Random(0)
        width = max(next(d["width"] for d in doc["inputs"] if d["name"] == k) for k in ("a", "b"))
        directed, mask = ripple_vectors(width, d.count)
        cases = [{"a": a, "b": c, "cin": ci} for a, c, ci in directed]
        for _ in range(d.count):
            cases.append({"a": rng.randrange(1 << width), "b": rng.randrange(1 << width), "cin": rng.randrange(2)})
    from pijl.logic import Logic, ints
    if d.name == "register_file":
        state = {}
        reference = RegisterFileModel()
        for case in register_file_vectors(d.count):
            case = dict(case, clk=0)
            h.set(case)
            assert h.settle(2000), d.name
            got_low = read_harness(h)
            assert got_low == reference.read(case), (d.name, "low", case, got_low, reference.words)
            assert eval_netlist(doc, case, state) == got_low, (d.name, "low-netlist", case, got_low)
            case["clk"] = 1
            h.set(case)
            assert h.settle(2000), d.name
            got_high = read_harness(h)
            reference.edge(case)
            eval_netlist(doc, case, state, rising=True)
            want_high = reference.read(case)
            assert got_high == want_high, (d.name, "high", case, got_high, want_high)
            assert eval_netlist(doc, case, state) == got_high, (d.name, "high-netlist", case, got_high)
        return 2 * len(register_file_vectors(d.count))
    for case in cases:
        h.set(case)
        assert h.settle(), d.name
        got_cmp = {}
        for name, value in h.read().items():
            if isinstance(value, Logic):
                vals, known = ints(value)
                got_cmp[name] = int(vals) if bool(known) else str(value)
            else:
                got_cmp[name] = int(str(value)) if str(value) in ("0", "1") else str(value)
        want = eval_netlist(doc, case)
        assert got_cmp == want, (d.name, case, got_cmp, want)
        if d.truth is not None:
            assert got_cmp == d.truth(case), (d.name, case, got_cmp, d.truth(case))
    return len(cases)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="create initial v1 files only; never overwrite")
    ap.add_argument("--check", action="store_true", help="validate checked-in files")
    ap.add_argument("--design", action="append", help="only these designs (repeatable)")
    args = ap.parse_args()
    if not (args.write or args.check):
        ap.error("choose --write or --check")
    if args.write and not args.design:
        ap.error("--write requires an explicit --design (dependencies are generated but never written)")
    all_defs = {d.name: d for d in DESIGNS}
    if args.design:
        selected = set(args.design)
        unknown = selected - {d.name for d in DESIGNS}
        if unknown:
            ap.error(f"unknown designs: {sorted(unknown)}")
        DESIGNS[:] = [d for d in DESIGNS if d.name in selected]
    defs = all_defs
    with tempfile.TemporaryDirectory(prefix="pijl-ladder-") as tmp:
        root = Path(tmp)
        make_project(root, defs)
        project = root / "projects" / "ladder"
        from pijl.storage import load_file
        from pijl.engine import Engine
        for d in DESIGNS:
            target = ROOT / d.name / "v1"
            target.mkdir(parents=True, exist_ok=True)
            macro_path = target / "macro.json"
            net_path = target / "generic.json"
            if args.write:
                if macro_path.exists() or net_path.exists():
                    raise SystemExit(f"append-only: refusing to replace {target}")
                macro_path.write_bytes((project / "macros" / f"{d.name}.json").read_bytes())
            # Export from the checked-in file (or the just-created initial file).
            doc = export_netlist(macro_path, project, d.name)
            text = json.dumps(doc, indent=2, sort_keys=True) + "\n"
            if args.write:
                net_path.write_text(text)
            elif args.check:
                assert net_path.read_text() == text, f"stale export: {net_path}"
        if args.check:
            total = sum(check_one(d, project) for d in DESIGNS)
            print(json.dumps({"designs": len(DESIGNS), "vectors": total, "status": "ok"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
