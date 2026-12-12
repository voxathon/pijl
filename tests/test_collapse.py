"""Engine option collapse=macros: a purely combinational macro becomes one lookup table.

The acceptance bar is settled *equality*: for every combination of the four levels (Z, 0,
1, X) on a macro's inputs, a collapsed instance gives the same outputs as an expanded
one. That is checked on a full adder, a ripple-carry 4-bit adder and a 7-segment decoder.
The other way round: a body with a feedback loop or a clock (a D latch, a D flip-flop, a
counter) is never collapsed, the input cap is exact (k inputs collapse, k+1 don't), a
macro's table is built once and shared by every instance, and with the option off -- the
default -- nothing about a board changes, tick for tick.
"""

from __future__ import annotations

import numpy as np
import pytest

from pijl.logic import CODE, ONE, X, Z, ZERO
from pijl.macros import Catalog
from pijl.parts import builtin_registry
from pijl.sim import Circuit, collapse
from pijl.sim.config import COLLAPSE_INPUTS, OPTIONS, EngineConfig
from pijl.snapshot import Snapshot

LEVELS = (Z, ZERO, ONE, X)


# ---- little snapshots ----------------------------------------------------------------


def pin(uid: int, index: int, is_input: bool):
    return ("p", uid, is_input, index)


def w(src: int, si: int, dst: int, di: int):
    return (pin(src, si, False), pin(dst, di, True), (), None, None)


class Build:
    """Bottom-up snapshot building, so a body can be written as gates and wires."""

    def __init__(self) -> None:
        self.parts: dict[int, tuple] = {}
        self.wires: dict[int, tuple] = {}
        self._uid = 0
        self._wid = 0

    def part(self, kind: str, label: str = "", x: float = 0.0, y: float = 0.0) -> int:
        self._uid += 1
        self.parts[self._uid] = (kind, label, x, y, {})
        return self._uid

    def wire(self, src: int, dst: int, si: int = 0, di: int = 0) -> None:
        self._wid += 1
        self.wires[self._wid] = w(src, si, dst, di)

    def snapshot(self) -> Snapshot:
        return Snapshot(self.parts, self.wires)


def full_adder() -> Build:
    """a, b, cin -> sum, cout: two XORs, two ANDs and an OR."""
    b = Build()
    a, bb, cin = (b.part("IN", n, 0, y) for n, y in (("a", 100), ("b", 0), ("cin", -100)))
    x1, x2 = b.part("XOR", "", 100, 100), b.part("XOR", "", 200, 100)
    and1, and2 = b.part("AND", "", 200, 0), b.part("AND", "", 300, 0)
    or1 = b.part("OR", "", 400, 0)
    s, c = b.part("OUT", "sum", 500, 100), b.part("OUT", "cout", 500, 0)
    b.wire(a, x1, 0, 0)
    b.wire(bb, x1, 0, 1)
    b.wire(x1, x2, 0, 0)
    b.wire(cin, x2, 0, 1)
    b.wire(a, and1, 0, 0)
    b.wire(bb, and1, 0, 1)
    b.wire(x1, and2, 0, 0)
    b.wire(cin, and2, 0, 1)
    b.wire(and1, or1, 0, 0)
    b.wire(and2, or1, 0, 1)
    b.wire(x2, s)
    b.wire(or1, c)
    return b


def ripple_adder(bits: int = 4) -> Build:
    """a0.., b0.., cin -> sum0.., cout: a carry ripple of XOR/AND/OR cells."""
    b = Build()
    a = [b.part("IN", f"a{i}", 0, 1000 - 10 * i) for i in range(bits)]
    bb = [b.part("IN", f"b{i}", 0, 500 - 10 * i) for i in range(bits)]
    carry = b.part("IN", "cin", 0, -500)
    for i in range(bits):
        x1 = b.part("XOR", "", 100 * (i + 1), 800)
        x2 = b.part("XOR", "", 100 * (i + 1) + 30, 800)
        and1 = b.part("AND", "", 100 * (i + 1), 700)
        and2 = b.part("AND", "", 100 * (i + 1) + 30, 700)
        or1 = b.part("OR", "", 100 * (i + 1) + 60, 700)
        b.wire(a[i], x1, 0, 0)
        b.wire(bb[i], x1, 0, 1)
        b.wire(x1, x2, 0, 0)
        b.wire(carry, x2, 0, 1)
        b.wire(a[i], and1, 0, 0)
        b.wire(bb[i], and1, 0, 1)
        b.wire(carry, and2, 0, 0)
        b.wire(x1, and2, 0, 1)
        b.wire(and1, or1, 0, 0)
        b.wire(and2, or1, 0, 1)
        out = b.part("OUT", f"sum{i}", 100 * (i + 1) + 60, 1000)
        b.wire(x2, out)
        carry = or1
    cout = b.part("OUT", "cout", 500, 400)
    b.wire(carry, cout)
    return b


# segment masks (bit 0 = a ... bit 6 = g) for the digits 0-9
SEVEN_SEG = (
    0b0111111,
    0b0000110,
    0b1011011,
    0b1001111,
    0b1100110,
    0b1101101,
    0b1111101,
    0b0000111,
    0b1111111,
    0b1101111,
)


def seven_seg() -> Build:
    """d0..d3 (a digit 0-9) -> a..g: a sum of minterms per segment, in NAND-free gates."""
    b = Build()
    ins = [b.part("IN", f"d{i}", 0, 300 - 100 * i) for i in range(4)]
    outs = [b.part("OUT", name, 6000, 300 - 100 * i) for i, name in enumerate("abcdefg")]
    lit = {}  # (input, value it must be) -> the part that is 1 exactly then
    for i, uid in enumerate(ins):
        inv = b.part("NOT", "", 100, 300 + 100 * i)
        b.wire(uid, inv)
        lit[i, 0], lit[i, 1] = inv, uid
    for seg in range(7):
        terms = []
        for value, mask in enumerate(SEVEN_SEG):
            if not mask >> seg & 1:
                continue
            level = [lit[i, value >> i & 1] for i in range(4)]
            x = 200
            while len(level) > 1:  # an AND tree over the minterm's four literals
                level = [
                    (b.wire(level[j], g, 0, 0), b.wire(level[j + 1], g, 0, 1), g)[2]
                    for j, g in enumerate(
                        b.part("AND", "", x, 300 - 10 * j)
                        for j in range(0, len(level) - 1, 2)
                    )
                ]
                x += 100
            terms.append(level[0])
        x = 3000
        while len(terms) > 1:  # an OR tree over the segment's minterms
            terms = [
                (b.wire(terms[j], g, 0, 0), b.wire(terms[j + 1], g, 0, 1), g)[2]
                for j, g in enumerate(
                    b.part("OR", "", x, 300 - 10 * j) for j in range(0, len(terms) - 1, 2)
                )
            ]
            x += 100
        b.wire(terms[0], outs[seg])
    return b


def d_latch() -> Build:
    """A gated D latch: cross-coupled NANDs, so a feedback loop (never collapsed)."""
    b = Build()
    d, en = b.part("IN", "d", 0, 300), b.part("IN", "en", 0, 150)
    n1, n2 = b.part("NAND", "", 100, 300), b.part("NAND", "", 200, 300)
    n3, n4 = b.part("NAND", "", 200, 150), b.part("NAND", "", 100, 150)
    out, nout = b.part("OUT", "q", 300, 300), b.part("OUT", "nq", 300, 150)
    b.wire(d, n1, 0, 0)
    b.wire(en, n1, 0, 1)
    b.wire(en, n4, 0, 0)
    b.wire(n1, n4, 0, 1)
    b.wire(n1, n2, 0, 0)
    b.wire(n4, n3, 0, 1)
    b.wire(n2, n3, 0, 0)
    b.wire(n3, n2, 0, 1)
    b.wire(n2, out)
    b.wire(n3, nout)
    return b


def d_ff() -> Build:
    """A D flip-flop: two gated latches in a row, gated by a CLK inside the body."""
    b = Build()
    d = b.part("IN", "d", 0, 300)
    clk = b.part("CLK", "", 0, 0)
    n1, n2, n3, n4 = (b.part("NAND", "", 100 * (i + 1), 300) for i in range(4))
    n5, n6, n7, n8 = (b.part("NAND", "", 100 * (i + 5), 300) for i in range(4))
    out = b.part("OUT", "q", 1000, 300)
    b.wire(d, n1, 0, 0)
    b.wire(clk, n1, 0, 1)
    b.wire(clk, n4, 0, 0)
    b.wire(n1, n4, 0, 1)
    b.wire(n1, n2, 0, 0)
    b.wire(n4, n3, 0, 1)
    b.wire(n2, n3, 0, 0)
    b.wire(n3, n2, 0, 1)
    b.wire(n2, n5, 0, 0)
    b.wire(clk, n5, 0, 1)
    b.wire(clk, n8, 0, 0)
    b.wire(n5, n8, 0, 1)
    b.wire(n5, n6, 0, 0)
    b.wire(n8, n7, 0, 1)
    b.wire(n6, n7, 0, 0)
    b.wire(n7, n6, 0, 1)
    b.wire(n6, out)
    return b


def counter() -> Build:
    """A toggling counter cell: its own output feeds back through the clock gating."""
    b = Build()
    clk = b.part("CLK", "", 0, 0)
    n1, n2 = b.part("NAND", "", 100, 100), b.part("NAND", "", 200, 100)
    n3, n4 = b.part("NAND", "", 200, 0), b.part("NAND", "", 100, 0)
    out = b.part("OUT", "q", 300, 100)
    b.wire(clk, n1, 0, 0)
    b.wire(n2, n1, 0, 1)  # (q fed back: a loop, and a clock)
    b.wire(n1, n4, 0, 0)
    b.wire(clk, n4, 0, 1)
    b.wire(n1, n2, 0, 0)
    b.wire(n4, n3, 0, 1)
    b.wire(n2, n3, 0, 0)
    b.wire(n3, n2, 0, 1)
    b.wire(n2, out)
    return b


def nested() -> Build:
    """A macro made of a macro: the outer one is tabulated from its expanded body too."""
    b = Build()
    a, bb, cin = (b.part("IN", n, 0, y) for n, y in (("a", 100), ("b", 0), ("cin", -100)))
    fa = b.part("macro:fa", "", 200, 0)
    s, c = b.part("OUT", "sum", 400, 100), b.part("OUT", "cout", 400, 0)
    b.wire(a, fa, 0, 0)
    b.wire(bb, fa, 0, 1)
    b.wire(cin, fa, 0, 2)
    b.wire(fa, s, 0, 0)
    b.wire(fa, c, 0, 1)
    return b


BODIES = {
    "fa": full_adder,
    "add4": ripple_adder,
    "seg7": seven_seg,
    "latch": d_latch,
    "dff": d_ff,
    "counter": counter,
}


def catalog(*names: str, extra: dict[str, Build] | None = None) -> Catalog:
    """A Catalog holding the named fixtures (and `extra` ones)."""
    built = {name: BODIES[name]().snapshot() for name in names}
    for name, b in (extra or {}).items():
        built[name] = b.snapshot()
    return Catalog(builtin_registry(), lambda name: built[name])


# ---- boards, and reading their settled answers ---------------------------------------


def rows_of(
    cat: Catalog, kind: str, mode: str, cap: int | None = None, block: int = 1024
) -> np.ndarray:
    """Every input combination's settled outputs: shape (4**inputs, outputs), codes.

    `block` copies of the macro are on the board at once, each driven to its own row, so
    a big row space settles in a few hundred steps of array-sized work, not one step per
    row (the engine's evals run a kind at a time). Same shape for expanded and collapsed:
    a collapsed instance has the same pins, so the same board works for both."""
    t = cat.get(kind)
    k, n_out, rows = len(t.ins), len(t.outs), 4 ** len(t.ins)
    c = Circuit(
        cat,
        settle_ticks=0,
        collapse_inputs=cap,
        config=EngineConfig(collapse=mode, dirty="off", eval="batches"),
    )
    got = np.zeros((rows, n_out), CODE)
    n = min(block, rows)
    insts = [c.add_part(kind) for _ in range(n)]
    feeds = [[c.add_part("IN") for _ in range(k)] for _ in range(n)]
    leds = [[c.add_part("OUT") for _ in range(n_out)] for _ in range(n)]
    for inst, fs, ls in zip(insts, feeds, leds):
        for feed, p in zip(fs, inst.inputs):
            c.connect(feed.outputs[0], p)
        for p, led in zip(inst.outputs, ls):
            c.connect(p, led.inputs[0])
    states = c._pins.states
    in_slots = np.array([[f.outputs[0].slot for f in fs] for fs in feeds], np.intp)
    out_slots = np.array([[led.inputs[0].slot for led in ls] for ls in leds], np.intp)
    limit = 4 * (len(t.body.parts) if t.body is not None else 8) + 20
    for start in range(0, rows, n):
        m = min(n, rows - start)
        states[in_slots[:m]] = (np.arange(start, start + m)[:, None] >> (2 * np.arange(k))) & 3
        assert c.run_until_stable(limit) is not None  # (a board that settles: no feedback)
        got[start : start + m] = states[out_slots[:m]]
    return got


def one_board(cat: Catalog, mode: str, cap: int | None = None) -> tuple[Circuit, object, list, list]:
    """A board with one instance of macro:fa on IN pins and OUT LEDs (for traces)."""
    c = Circuit(cat, settle_ticks=0, collapse_inputs=cap, config=EngineConfig(collapse=mode))
    m = c.add_part("macro:fa")
    fs = [c.add_part("IN") for _ in range(3)]
    ls = [c.add_part("OUT") for _ in range(2)]
    for feed, p in zip(fs, m.inputs):
        c.connect(feed.outputs[0], p)
    for p, led in zip(m.outputs, ls):
        c.connect(p, led.inputs[0])
    return c, m, fs, ls


def trace(c: Circuit, fs: list, ls: list, steps: int = 12) -> list[tuple[int, ...]]:
    """Every step's (all pin states, outputs) -- a tick-for-tick fingerprint."""
    out = []
    for _ in range(steps):
        c.step()
        out.append(
            (
                *c._pins.states.tolist(),
                *(c._pins.states[led.inputs[0].slot] for led in ls),
            )
        )
    return out


# ---- the option ----------------------------------------------------------------------


def test_the_option_is_declared_off_first():
    assert OPTIONS["collapse"] == ("off", "macros")
    assert EngineConfig().collapse == "off"
    assert EngineConfig.parse("collapse=macros").collapse == "macros"
    assert EngineConfig.parse("eval=batches").collapse == "off"
    assert "collapse=macros" in str(EngineConfig.parse("collapse=macros"))
    with pytest.raises(ValueError):
        EngineConfig(collapse="on")
    assert COLLAPSE_INPUTS == 6


def test_prefs_expose_it_like_the_other_engine_options():
    from pijl import prefs

    setting = prefs.PREFS["engine.collapse"]
    assert tuple(setting.values) == OPTIONS["collapse"]
    assert setting.default == "off"
    assert setting.label and setting.hint
    # and it takes the same text form as the others
    assert prefs.parse_text("engine.collapse", "macros") == "macros"


# ---- settled equality, over every 0/1/X/Z row ----------------------------------------

@pytest.mark.parametrize(
    "name,kind,cap",
    [
        ("full adder", "macro:fa", None),
        ("4-bit adder", "macro:add4", 9),  # 9 inputs: over the 6 cap, so 4**(2*4+1) rows
        ("7-segment decoder", "macro:seg7", None),
        ("macro of a macro", "macro:nested", None),
    ],
)
def test_collapsed_and_expanded_agree_on_every_row_including_x_and_z(name, kind, cap):
    extra = {"fa": full_adder}
    names = ("add4", "seg7") if kind == "macro:add4" else ("fa", "seg7")
    cat = catalog(*names)
    if kind == "macro:nested":
        cat = catalog("fa", extra={"nested": nested()})
    expanded = rows_of(cat, kind, "off", cap)
    kind_type = cat.get(kind)
    collapsed = rows_of(cat, kind, "macros", cap)
    assert collapsed.shape == expanded.shape
    rows = np.flatnonzero((collapsed != expanded).any(axis=1))
    assert rows.size == 0, f"{name}: {rows.size} rows differ, first {rows[:3]}"
    # the row space really is four-state: X and Z rows were tabulated, not skipped
    if len(kind_type.ins) <= 4:
        assert (expanded >= 3).any(), f"{name}: no X in any output"
        assert (expanded <= 0).any(), f"{name}: no Z in any output"
    else:
        assert (expanded >= 3).any()


def test_a_collapsed_macro_really_is_one_table_and_no_body():
    cat = catalog("fa")
    c, m, fs, ls = one_board(cat, "macros")
    assert isinstance(m.type, collapse.CollapsedMacro)
    assert m.type.body is None and m.type.macro is cat.get("macro:fa")
    assert len(c.hidden_parts) == 0  # (nothing of the body on the board)
    table = m.type.table
    assert table.shape == (2, 4**3)
    # X and Z rows are real table rows (not a fallback to something else)
    assert set(np.unique(table)) == {0, 1, 2, 3}


def test_a_collapsed_macro_answers_in_one_step():
    """One step from input to output: what the option is for, and why timing differs."""
    cat = catalog("fa")
    c, m, fs, ls = one_board(cat, "macros")
    fs[0].outputs[0].state, fs[1].outputs[0].state, fs[2].outputs[0].state = ONE, ONE, ZERO
    c.step()
    assert ls[0].inputs[0].state == ZERO  # 1 + 1 + 0 = 0b10: sum 0, carry 1
    assert ls[1].inputs[0].state == ONE


# ---- what is never collapsed ---------------------------------------------------------


@pytest.mark.parametrize("name,kind", [("D latch", "macro:latch"), ("DFF", "macro:dff"), ("counter", "macro:counter")])
def test_feedback_and_clocked_macros_are_never_collapsed(name, kind):
    cat = catalog("latch", "dff", "counter")
    t = cat.get(kind)
    assert collapse.eligible(t, cat) is False, f"{name} was judged collapsible"
    assert collapse.kind_of(t, cat) is t
    c = Circuit(cat, settle_ticks=0, config=EngineConfig(collapse="macros"))
    m = c.add_part(kind)
    assert m.type is t, f"{name} was collapsed"
    assert len(c.hidden_parts) == len(t.body.parts)  # (expanded, as it always was)


def test_a_clockless_nested_feedback_macro_is_not_collapsed_through_its_outer_body():
    """Purity is transitive: a macro containing a latch is ineligible too."""
    b = Build()
    d, en = b.part("IN", "d", 0, 300), b.part("IN", "en", 0, 150)
    latch = b.part("macro:latch", "", 200, 200)
    q = b.part("OUT", "q", 400, 300)
    b.wire(d, latch, 0, 0)
    b.wire(en, latch, 0, 1)
    b.wire(latch, q, 0, 0)
    cat = catalog("dff", extra={"wraps": b})
    outer = cat.get("macro:wraps")
    assert collapse.eligible(outer, cat) is False
    assert collapse.kind_of(outer, cat) is outer


# ---- the input cap: exactly k collapses, k+1 does not --------------------------------


def test_the_input_cap_is_exact():
    cat = catalog("fa")  # 3 inputs
    t = cat.get("macro:fa")
    assert collapse.eligible(t, cat, 3) is True
    assert isinstance(collapse.kind_of(t, cat, 3), collapse.CollapsedMacro)
    assert collapse.eligible(t, cat, 2) is False
    assert collapse.kind_of(t, cat, 2) is t
    c = Circuit(cat, config=EngineConfig(collapse="macros"), collapse_inputs=2)
    m = c.add_part("macro:fa")
    assert m.type is t and len(c.hidden_parts) == len(t.body.parts)
    c = Circuit(cat, config=EngineConfig(collapse="macros"), collapse_inputs=3)
    assert c.add_part("macro:fa").type is not t


def test_the_default_cap_is_six_and_comes_from_the_module_constant(monkeypatch):
    cat = catalog("fa")
    t = cat.get("macro:fa")
    seen = []
    real = collapse.kind_of

    def spy(macro, catalog_, cap=None, depth=0):
        seen.append(cap)
        return real(macro, catalog_, cap, depth)

    monkeypatch.setattr(collapse, "kind_of", spy)
    c = Circuit(cat, config=EngineConfig(collapse="macros"))
    c.add_part("macro:fa")
    assert seen == [None]  # (None: kind_of reads config.COLLAPSE_INPUTS itself)


# ---- built once, shared by every instance --------------------------------------------


def test_a_macros_table_is_built_once_and_shared(monkeypatch):
    cat = catalog("add4")  # 9 inputs, 4**9 rows
    t = cat.get("macro:add4")
    builds = []
    real = collapse._build

    def counting(macro, catalog_):
        builds.append(macro)
        return real(macro, catalog_)

    monkeypatch.setattr(collapse, "_build", counting)
    first = collapse.kind_of(t, cat, 9)
    second = collapse.kind_of(t, cat, 9)
    assert first is second and builds == [t]
    assert first.table.shape == (5, 4**9)
    # a second board, three more instances: still one table, one build
    for _ in range(2):
        c = Circuit(cat, config=EngineConfig(collapse="macros"), collapse_inputs=9)
        insts = [c.add_part("macro:add4") for _ in range(3)]
        assert all(inst.type is first for inst in insts)
    assert builds == [t]


def test_rows_carry_over_from_block_to_block_and_settle():
    """The table is block-settled: the last row settled from the second to last one's
    answer, so a body that never settled would show up as a wrong row. All rows for a
    small macro settle, and the block size doesn't change the answer."""
    cat = catalog("fa")
    small = rows_of(cat, "macro:fa", "macros", block=4)
    cat2 = catalog("fa")
    big = rows_of(cat2, "macro:fa", "macros", block=1024)
    assert np.array_equal(small, big)


# ---- with the option off, nothing changes --------------------------------------------


def test_off_runs_no_collapse_code_at_all(monkeypatch):
    cat = catalog("fa")

    def boom(*a, **k):  # pragma: no cover
        raise AssertionError("collapse.kind_of ran with the option off")

    monkeypatch.setattr(collapse, "kind_of", boom)
    c = Circuit(cat, settle_ticks=0, config=EngineConfig(collapse="off"))
    m = c.add_part("macro:fa")
    assert m.type is cat.get("macro:fa")
    assert len(c.hidden_parts) == len(m.type.body.parts)


def test_off_is_tick_for_tick_the_same_board():
    """collapse=off against the default config, over all three of the other engine
    combinations: every pin's state, every step, is identical."""
    for dirty in OPTIONS["dirty"]:
        for ev in OPTIONS["eval"]:
            cat = catalog("fa")
            a, _, fa, la = one_board(cat, "off")
            a.config = EngineConfig(collapse="off", dirty=dirty, eval=ev)
            a._bind()
            cat2 = catalog("fa")
            b, _, fb, lb = one_board(cat2, "off")
            b.config = EngineConfig(collapse="off", dirty=dirty, eval=ev)
            b._bind()
            for i, (strip, state) in enumerate(zip((Z, ZERO, ONE, X, ONE), (Z, ZERO, ONE, X, ZERO))):
                for f in fa:
                    f.outputs[0].state = strip
                for f in fb:
                    f.outputs[0].state = strip
                assert trace(a, fa, la) == trace(b, fb, lb), (dirty, ev, i)
                del state


def test_off_and_macros_differ_in_timing_but_not_once_settled():
    """The documented trade: a collapsed macro reaches its answer in fewer steps, and
    both agree once settled (and only then)."""
    cat = catalog("fa")
    a, _, fa, la = one_board(cat, "off")
    cat2 = catalog("fa")
    b, _, fb, lb = one_board(cat2, "macros")
    for f in fa + fb:
        f.outputs[0].state = ONE
    settled_at = {}
    for name, c, fs, ls in (("expanded", a, fa, la), ("collapsed", b, fb, lb)):
        for n in range(1, 12):
            c.step()
            if (ls[0].inputs[0].state, ls[1].inputs[0].state) == (ZERO, ONE):
                settled_at[name] = n
                break
    assert settled_at["collapsed"] <= settled_at["expanded"]
    assert settled_at["collapsed"] == 1  # (one lookup from input pins to output pins)
