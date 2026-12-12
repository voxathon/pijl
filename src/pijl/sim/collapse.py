"""Collapse a macro into one lookup table (engine option collapse=macros).

Normally a macro is expanded: the circuit builds the body's parts as hidden parts and
wires them up, so the macro costs one tick per gate it contains (see macros.py and
Circuit._expand). With collapse=macros a macro whose body is purely combinational and
small enough becomes *one* tabulated unit instead: a step looks its outputs up in a
table built once per macro type, and the body is never expanded at all.

Eligible -- everything else expands exactly as before:

  - every kind in the body (nested macros followed in) is pure with an eval, outputs,
    and no joined pins, so a CLK, a latch, a TRI, a pull, or a port is never in the
    closure of something collapsed (macro ports themselves -- the body's IN and OUT --
    are what a macro is, and are skipped);
  - the body's wiring has no feedback loop: a latch is pure NANDs around a loop, and
    mutually reachable body parts are the test (scipy's strongly connected components),
    so a D latch, a D flip-flop and a counter are never collapsed;
  - no pin is a bus, and there are at most `config.COLLAPSE_INPUTS` input pins (default
    6: 4^k rows).

The table: a macro type with k inputs has its outputs recorded for every combination of
the four levels Z, 0, 1, X on those k pins (4^k rows -- all of them: X and Z rows are
real table rows, not a fallback), made by building the body once in a scratch circuit
and driving every row through it until it settles. Rows are indexed as in sim/lut.py:
row = c0 + 4*c1 + 16*c2 + ..., c_i the code of input pin i (logic.py: Z=0, 0=1, 1=2,
X=3). The table is made once per macro type and reused by every instance of it, on every
board (a WeakKeyDictionary, like lut._tables), so the cost is paid once per definition.
A row that doesn't settle -- an output nothing drives, a fight that never resolves --
makes the macro ineligible: a guessed row would be a wrong answer, so it expands.

In the engine a collapsed macro is an instance of CollapsedMacro: the macro's pins,
layout, look and props, but pure, with no body (so _make never expands it) and with an
eval that reads the table. So every evaluator (sim/batches.py, sim/lut.py, and the
dirty-set stepper) treats it as one more pure kind and needs no changes, and
collapse=macros composes with the other engine options as they are.

Timing and glitches differ by design. A collapsed macro answers in one step where the
expanded one takes one step per gate, and it never shows the half-settled answers in
between (a collapsed ripple-carry adder is one lookup, not a carry rippling through its
gates tick by tick): inputs to outputs in one tick, no intermediate values, no glitches.
That is the trade for the speed, and what makes it useful: a big combinational macro
costs one lookup per step, not its gate count. Settled, both give the same answer: the
table is the expanded body's, row by row. With collapse=off -- the default -- none of
this runs, and the engine is exactly as it was, tick for tick.
"""

from __future__ import annotations

import weakref
from dataclasses import replace
from typing import TYPE_CHECKING

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from ..logic import CODE, Logic
from ..macros import MacroType

if TYPE_CHECKING:
    from ..parts import PartType
    from .circuit import Circuit

DEPTH = 16  # macros nested deeper than this inside one another: expand them


class CollapsedMacro(MacroType):
    """A macro whose body is a lookup table: the macro's pins, layout and look, but pure
    and with no body, so the engine evaluates it as one part instead of expanding its
    gates. `macro` is the type it stands in for; `table` its outputs for every input
    combination, (outputs, 4^k) codes (see the module docstring)."""

    pure = True

    def __init__(self, macro: MacroType, table: np.ndarray) -> None:
        self.name, self.kind, self.title = macro.name, macro.kind, macro.title
        self.look = replace(macro.look, body="COLLAPSED_BODY")  # (so it shows: see theme)
        self.in_ids, self.out_ids = macro.in_ids, macro.out_ids
        self.ins, self.outs = macro.ins, macro.outs
        self._widths = macro._widths
        self.uses = macro.uses
        self.macro = macro  # the macro it stands in for
        self.table = table  # (outputs, 4^k), row = c0 + 4*c1 + ...
        self.body = None  # (so _make's getattr(t, "body", None) never expands it)

    def eval(self, ctx, *ins):
        """Every instance's row, looked up: one array per output pin. (A pure eval needs
        nothing from ctx.)"""
        row = ins[0].codes.astype(np.intp)
        for i, c in enumerate(ins[1:], 1):
            row = row + (c.codes.astype(np.intp) << (2 * i))
        return tuple(Logic.of_codes(self.table[j][row]) for j in range(len(self.outs)))

    def __repr__(self) -> str:
        return f"<CollapsedMacro {self.kind}>"


# ---- which type an instance is made as ------------------------------------------------

# MacroType -> {cap: CollapsedMacro or None} (None: not eligible at that cap). Kept, so
# eligibility is worked out once per macro definition, tables included; weak, like
# lut._tables, so a macro definition reloaded from disk is a new type and is done again.
_kinds: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def kind_of(macro: MacroType, catalog, cap: int | None = None, depth: int = 0) -> PartType:
    """What an instance of `macro` is made as: its CollapsedMacro (the table is built on
    the spot, once), or the macro itself if it isn't eligible at this input cap -- the
    engine then expands it, exactly as it always did."""
    if depth > DEPTH:
        return macro
    if cap is None:
        from .config import COLLAPSE_INPUTS

        cap = COLLAPSE_INPUTS
    kinds = _kinds.get(macro)
    if kinds is None:
        kinds = _kinds[macro] = {}
    if cap not in kinds:
        kinds[cap] = _kind(macro, catalog, cap, depth)
    kind = kinds[cap]
    return macro if kind is None else kind


def _kind(macro: MacroType, catalog, cap: int, depth: int) -> CollapsedMacro | None:
    """The collapsed type for this macro, or None if it isn't eligible."""
    if not eligible(macro, catalog, cap, depth):
        return None
    table = _table(macro, catalog)
    return None if table is None else CollapsedMacro(macro, table)


def eligible(macro: MacroType, catalog, cap: int | None = None, depth: int = 0) -> bool:
    """Could this macro be collapsed at this input cap (its table building aside)?"""
    if cap is None:
        from .config import COLLAPSE_INPUTS

        cap = COLLAPSE_INPUTS
    if depth > DEPTH or not macro.ins or not macro.outs:
        return False  # (nothing to tabulate: no pins, or only LEDs)
    if len(macro.ins) > cap or any(w != 1 for w in macro._widths):
        return False  # (too many inputs, or a bus: no table this shape)
    try:
        parts = [catalog.get(d[0]) for d in macro.body.parts.values()]
    except (KeyError, ValueError):
        return False  # (a kind it needs is gone: let the engine fault it, as it does now)
    if not all(_combinational(t, catalog, cap, depth) for t in parts):
        return False
    return _loop_of(macro) is None


def _purely_combinational(macro: MacroType, catalog, depth: int = 0) -> bool:
    """Is every kind in this macro's body (nested ones followed in) pure and free of
    feedback? This is eligibility without the input cap and without building anything: a
    macro this holds for can be expanded into gates that settle in one pass."""
    if depth > DEPTH or _loop_of(macro) is not None:
        return False
    try:
        parts = [catalog.get(d[0]) for d in macro.body.parts.values()]
    except (KeyError, ValueError):
        return False
    for t in parts:
        if t.port is not None:
            continue
        if isinstance(t, MacroType):
            if not _purely_combinational(t, catalog, depth + 1):
                return False
        elif not _gate(t):
            return False
    return True


def _gate(t: PartType) -> bool:
    """A kind the engine may tabulate: pure, with an eval, outputs, and no joined nets."""
    return bool(t.pure) and t.has("eval") and bool(t.outs) and not t.joins


def _combinational(t: PartType, catalog, cap: int, depth: int) -> bool:
    """Is every output of this kind in a macro's body a function of its inputs alone --
    as far as the engine may tell: it can be tabulated, and nothing about it settles,
    holds state, or joins nets?"""
    if t.port is not None:
        return True  # (the body's own IN and OUT: they're what the macro's pins are)
    if isinstance(t, MacroType):
        # A nested macro is as combinational as its own body is -- whether or not it is
        # itself tabulated (it may have more inputs than the cap, and still be made of
        # gates: the outer table is built from expanded bodies either way).
        return _purely_combinational(t, catalog, depth + 1)
    return _gate(t)


def _loop_of(macro: MacroType) -> int | None:
    """A body part that can reach itself in the body's wiring, or None if there is no
    feedback loop. Each body part is a node and each wire from a part's output to another
    part's input an edge; a body where two parts can reach each other's inputs (a latch's
    cross-coupled NANDs) has a loop, and a body whose loop runs through its own ports has
    one too (the outside can wire the macro back into itself, and then collapsing it
    would hide a latch inside a "pure" part). So: no loop anywhere in the body's pin
    graph. (scipy's strongly connected components: a loop is a component of more than
    one part -- or one part wired round to itself.)"""
    body = macro.body
    uids = list(body.parts)
    index = {uid: i for i, uid in enumerate(uids)}
    edges = set()
    for wire in body.wires.values():
        if not wire:
            continue
        pins = [ref for ref in wire[:2] if ref and ref[0] == "p"]
        if len(pins) != 2:
            continue  # (an end that's a wire: the same net, not an edge of its own)
        (_, u, u_in, _), (_, v, v_in, _) = pins
        if u not in index or v not in index or u_in == v_in:
            continue  # (unknown part, or two outputs / two inputs: nothing flows through)
        src, dst = (v, u) if u_in else (u, v)  # from the output end to the input end
        edges.add((index[src], index[dst]))
    if not edges:
        return None
    a, b = (np.array(x, np.intp) for x in zip(*edges))
    n = len(uids)
    graph = coo_matrix((np.ones(len(a), bool), (a, b)), shape=(n, n))
    _, label = connected_components(graph, directed=True, connection="strong")
    sizes = np.bincount(label, minlength=n)
    looped = np.flatnonzero(sizes[label] > 1)
    if not looped.size:
        return None
    return uids[int(looped[0])]


# ---- the tables ------------------------------------------------------------------------

_tables: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()  # MacroType -> table


def _table(macro: MacroType, catalog) -> np.ndarray | None:
    """The macro's outputs for every input combination (see the module docstring), made
    once and kept. None if some row doesn't settle."""
    try:
        return _tables[macro]
    except KeyError:
        table = _tables[macro] = _build(macro, catalog)
        return table


def _build(macro: MacroType, catalog) -> np.ndarray | None:
    """Settle the expanded body over every row of inputs, and record its outputs.

    One scratch board holds BLOCK copies of the macro, each with its own input pins; a
    block of rows is one round of (drive every copy to its row, settle, read). Rows go in
    blocks because the engine's evals run a kind at a time as array ops: a board with a
    thousand copies of the body settles a thousand rows for barely more than one row
    costs. Answers carry over from block to block, so a body one gate deep settles in a
    step and a deep one in as many steps as it has gates. A block that doesn't settle --
    an output nothing drives, a fight that never resolves -- makes the macro ineligible: a
    guessed row would be a wrong answer, so it expands instead."""
    from .circuit import Circuit
    from .config import EngineConfig

    k = len(macro.ins)
    rows = 4**k
    limit = 4 * len(macro.body.parts) + 8
    # The reference engine (dirty=off, eval=batches) with collapse=off and settle_ticks=0:
    # the body settles as an expanded macro's does, and nothing random or power-on
    # flavoured gets into the table. (Tables are always built from *expanded* bodies: a
    # collapsed one's timing is exactly what must not be recorded.)
    c = Circuit(
        catalog,
        settle_ticks=0,
        config=EngineConfig(collapse="off", dirty="off", eval="batches"),
    )
    block = min(BLOCK, rows)
    try:
        insts = [c.add_part(macro.kind) for _ in range(block)]
        if any(inst.type is not macro for inst in insts):
            return None  # (not the macro it says it is: don't build a table from it)
        if len(insts[0].inputs) != k or len(insts[0].outputs) != len(macro.outs):
            return None  # (a shape a table of this shape can't stand in for)
        feeds = [
            [c.add_part("IN", live=False) for _ in range(k)] for _ in range(block)
        ]
        leds = [
            [c.add_part("OUT", live=False) for _ in range(len(macro.outs))]
            for _ in range(block)
        ]
        for inst, fs, ls in zip(insts, feeds, leds):
            for feed, pin in zip(fs, inst.inputs):
                c.connect(feed.outputs[0], pin)
            for pin, led in zip(inst.outputs, ls):
                c.connect(pin, led.inputs[0])
        states = c._pins.states
        in_slots = np.array([[feed.outputs[0].slot for feed in fs] for fs in feeds], np.intp)
        out_slots = np.array([[led.inputs[0].slot for led in ls] for ls in leds], np.intp)
        outs = np.zeros((len(macro.outs), rows), CODE)
        codes = (np.arange(rows)[:, None] >> (2 * np.arange(k))[None, :]) & 3
        for start in range(0, rows, block):
            stop = min(start + block, rows)
            states[in_slots[: stop - start]] = codes[start:stop]
            if c.run_until_stable(limit) is None:
                return None
            got = states[out_slots[: stop - start]]
            if (got > 3).any():
                return None
            outs[:, start:stop] = got.T
    except Exception:  # (a body that can't be built here: expand it, as before)
        return None
    return outs


BLOCK = 1024  # rows settled at a time: one scratch board with this many copies of the body
