"""Example circuits for the SystemVerilog export, and the input sequences driven through them.

These are the *acceptance* fixtures: each one is built with pijl's own project/save API
(never by hand-writing JSON), saved into a throwaway data root, and then driven twice --
once through `pijl run <macro> -` (the line stream) and once through the exported
SystemVerilog under iverilog -- with the same vectors. The two traces must be identical.

Nothing here is written into `tests/part_scripts/good`: these fixtures use the project's
own copy of the shipped part scripts (Project.open copies the templates in), so the
existing part-script tests can't see them.

    uv run python tests/sv/build_fixtures.py out/        # a project to poke at by hand

Conventions that make the differential comparison meaningful:

- **A clock is a switch, not a CLK part.** A `CLK` part's output is a function of the
  engine's tick count (see parts/templates/io/clock.py), which a zero-delay structural
  netlist cannot express. Every fixture here exposes its clock as an `IN` pin (a
  top-level port) and the sequence toggles it. A `CLK` part is therefore a documented
  limit of the export, not something these tests paper over.
- **Power-on noise is off** (`--noise 0` / `Engine.harness(..., settle_ticks=0)`). With no
  noise a fresh gate loop is all `X`, exactly like gate-level SV at time 0, so the two
  sides start in the same state. Every fixture that has state drives it to a known value
  with its first vectors before the interesting part of the trace.
- **Each vector is one line**: drive these switches, then let the circuit settle (pijl) /
  `#1` to let the nets settle (iverilog). No `step N` lines, so no tick counts appear in
  the protocol.
- Only 0/1 are ever driven. Outputs *may* still be `X` (a closed latch nobody has opened
  yet, or the two-inverter ring below); the trace comparison treats `X` literally, so a
  side that guesses `0` where the other says `X` fails. Nothing about 0/1 output depends
  on pijl's tick count, so the comparison stays strict.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from pijl.project import Project
from pijl.snapshot import MACRO, Snapshot
from pijl.storage import MacroStore

PROJECT = "sv-fixtures"

# ---- boards -------------------------------------------------------------------------


def pin(uid: int, index: int, is_input: bool):
    return ("p", uid, is_input, index)


def w(src: int, src_pin: int, dst: int, dst_pin: int):
    """A wire from an output pin to an input pin (of a part or of a placed macro)."""
    return (pin(src, src_pin, False), pin(dst, dst_pin, True), (), None, None)


class Board:
    """A tiny builder: place parts by hand, wire pins by hand. Positions are cosmetic
    (the loader wants them; nothing in the export or the engine reads them)."""

    def __init__(self) -> None:
        self.parts: dict[int, tuple] = {}
        self.wires: dict[int, tuple] = {}
        self._next = 1

    def _add(self, kind: str, label: str = "", **props) -> int:
        uid = self._next
        self._next += 1
        self.parts[uid] = (kind, label, 100.0 * (uid % 8), 60.0 * (uid // 8), props)
        return uid

    # ports
    def switch(self, label: str, width: int = 1) -> int:
        return self._add("IN", label, **({"width": width} if width > 1 else {}))

    def led(self, label: str, width: int = 1) -> int:
        return self._add("OUT", label, **({"width": width} if width > 1 else {}))

    def macro(self, title: str) -> int:
        return self._add(MACRO + _slug(title))

    # gates (all of them are NAND: every other gate can be built from it, and keeping to
    # one primitive keeps the fixtures readable and the export's assign set small)
    def nand(self) -> int:
        return self._add("NAND")

    def not_(self, src: int, src_pin: int = 0) -> int:
        """A NAND with both inputs tied together."""
        g = self.nand()
        for i in (0, 1):
            self.wire(src, src_pin, g, i)
        return g

    def wire(self, src: int, src_pin: int, dst: int, dst_pin: int) -> None:
        uid = max(self.wires, default=0) + 1
        self.wires[uid] = w(src, src_pin, dst, dst_pin)

    def bus(self, src: int, src_pin: int, dst: int, dst_pins: list[int]) -> None:
        for pin_index in dst_pins:
            self.wire(src, src_pin, dst, pin_index)

    def snapshot(self) -> Snapshot:
        return Snapshot(dict(self.parts), dict(self.wires))


# ---- the macros ---------------------------------------------------------------------


def d_latch() -> Snapshot:
    """`d latch`: a gated D latch from four NANDs (plus one to invert d).

    Inputs `d`, `en`; outputs `q`, `qn`. `en` high: q follows d; `en` low: q holds.
    """
    b = Board()
    d, en = b.switch("d"), b.switch("en")
    nd = b.not_(d)  # ~d
    s_bar = b.nand()  # NAND(d, en)   (set, active low)
    r_bar = b.nand()  # NAND(~d, en)  (reset, active low)
    q, qn = b.nand(), b.nand()  # the cross-coupled pair
    out_q, out_qn = b.led("q"), b.led("qn")
    b.wire(d, 0, s_bar, 0)
    b.wire(en, 0, s_bar, 1)
    b.wire(nd, 0, r_bar, 0)
    b.wire(en, 0, r_bar, 1)
    b.wire(s_bar, 0, q, 0)
    b.wire(qn, 0, q, 1)
    b.wire(r_bar, 0, qn, 0)
    b.wire(q, 0, qn, 1)
    b.wire(q, 0, out_q, 0)
    b.wire(qn, 0, out_qn, 0)
    return b.snapshot()


def dff() -> Snapshot:
    """`dff`: a positive-edge D flip-flop, two `d latch` macros back to back.

    Inputs `d`, `clk`; outputs `q`, `qn`. The master is transparent while `clk` is low.
    """
    b = Board()
    d, clk = b.switch("d"), b.switch("clk")
    nclk = b.not_(clk)
    master, slave = b.macro("d latch"), b.macro("d latch")
    out_q, out_qn = b.led("q"), b.led("qn")
    b.wire(d, 0, master, 0)  # master.d <- d
    b.wire(nclk, 0, master, 1)  # master.en <- ~clk
    b.wire(master, 0, slave, 0)  # slave.d <- master.q
    b.wire(clk, 0, slave, 1)  # slave.en <- clk
    b.wire(slave, 0, out_q, 0)
    b.wire(slave, 1, out_qn, 0)
    return b.snapshot()


def counter4() -> Snapshot:
    """`counter 4`: a 4-bit synchronous binary counter out of `dff`s and NANDs.

    Inputs `rst`, `clk`; outputs `q0`..`q3` (q0 the least significant). Every bit is
    clocked by `clk`; bit i's next value is `q_i ^ (q_0 & ... & q_{i-1})` (bit 0: `~q0`),
    and while `rst` is high every bit's input is 0, so clocks with `rst` high walk the
    register from an all-X power-on to 0 deterministically (no power-on noise needed).
    With `rst` low it counts 0,1,2,...,15,0: `_counter_vectors` clocks it far enough for
    q1, q2 *and* q3 to reach 1 and come back to 0, so the carry chain is measured, and
    `counter_carries` fails the fixture loudly if pijl itself never gets there.
    """
    b = Board()
    clk, rst = b.switch("clk"), b.switch("rst")
    nrst = b.not_(rst)
    stages = [b.macro("dff") for _ in range(4)]
    outs = [b.led(f"q{i}") for i in range(4)]

    def and_of(gates: list[int]) -> int:  # noqa: D401 - a NAND-and-invert
        acc = gates[0]
        for g in gates[1:]:
            n = b.nand()
            b.wire(acc, 0, n, 0)
            b.wire(g, 0, n, 1)
            acc = b.not_(n, 0)
        return acc

    carries: list[int | None] = [None, None, None, None]  # q0 & ... & q_{i-1}, None: tied high
    for i in range(4):
        q = stages[i]
        if carries[i] is None:  # bit 0 toggles: d = ~q
            d = b.not_(q, 0)
        else:
            nc = b.not_(carries[i], 0)  # type: ignore[arg-type]
            g1, g2 = b.nand(), b.nand()  # ~(c & ~q), ~(~c & q)
            b.wire(carries[i], 0, g1, 0)  # type: ignore[arg-type]
            # ~q straight from the dff's qn pin. (This used to go through a NOT built
            # as NAND(qn, qn) -- which is q, not ~q -- so bit i's input was the *XNOR*
            # of the carry and q: q0 toggled and bits 1-3 never left 0, i.e. the
            # "4-bit counter" was 1 bit deep and its carry network was unmeasured.)
            b.wire(q, 1, g1, 1)
            b.wire(nc, 0, g2, 0)
            b.wire(q, 0, g2, 1)
            d = b.nand()  # c ^ q
            b.wire(g1, 0, d, 0)
            b.wire(g2, 0, d, 1)
        held = b.nand()  # d & ~rst
        b.wire(d, 0, held, 0)
        b.wire(nrst, 0, held, 1)
        final = b.not_(held, 0)
        b.wire(final, 0, stages[i], 0)  # dff.d
        b.wire(clk, 0, stages[i], 1)  # dff.clk
        b.wire(q, 0, outs[i], 0)
        if i < 3:
            carries[i + 1] = q if carries[i] is None else and_of([q, carries[i]])
    return b.snapshot()


def half_adder() -> Snapshot:
    """`half adder`: sum = a ^ b, carry = a & b, out of NANDs only."""
    b = Board()
    a, c = b.switch("a"), b.switch("b")
    n1 = b.nand()  # ~(a&b)
    n2, n3 = b.nand(), b.nand()  # ~(a&n1), ~(b&n1)
    s, co = b.nand(), b.nand()
    out_s, out_c = b.led("sum"), b.led("carry")
    b.wire(a, 0, n1, 0)
    b.wire(c, 0, n1, 1)
    b.wire(a, 0, n2, 0)
    b.wire(n1, 0, n2, 1)
    b.wire(c, 0, n3, 0)
    b.wire(n1, 0, n3, 1)
    b.wire(n2, 0, s, 0)
    b.wire(n3, 0, s, 1)
    b.wire(n1, 0, co, 0)
    b.wire(n1, 0, co, 1)
    b.wire(s, 0, out_s, 0)
    b.wire(co, 0, out_c, 0)
    return b.snapshot()


def full_adder() -> Snapshot:
    """`full adder`: two half adders and an OR (a NAND of inverted inputs)."""
    b = Board()
    a, c, cin = b.switch("a"), b.switch("b"), b.switch("cin")
    ha1, ha2 = b.macro("half adder"), b.macro("half adder")
    out_s, out_co = b.led("sum"), b.led("cout")
    b.wire(a, 0, ha1, 0)
    b.wire(c, 0, ha1, 1)
    b.wire(ha1, 0, ha2, 0)  # sum of a,b into the second half adder
    b.wire(cin, 0, ha2, 1)
    b.wire(ha2, 0, out_s, 0)
    # cout = carry(a,b) | carry(a^b, cin):  nand(nand(x,x), nand(y,y))
    nx, ny = b.not_(ha1, 1), b.not_(ha2, 1)
    or_gate = b.nand()
    b.wire(nx, 0, or_gate, 0)
    b.wire(ny, 0, or_gate, 1)
    b.wire(or_gate, 0, out_co, 0)
    return b.snapshot()


def adder4() -> Snapshot:
    """`adder 4`: a pure-combinational 4-bit ripple-carry adder (no state at all)."""
    b = Board()
    ins = {f"a{i}": b.switch(f"a{i}") for i in range(4)}
    ins |= {f"b{i}": b.switch(f"b{i}") for i in range(4)}
    cin = b.switch("cin")
    stages = [b.macro("full adder") for _ in range(4)]
    outs = [b.led(f"s{i}") for i in range(4)]
    cout = b.led("cout")
    carry = cin
    for i in range(4):
        b.wire(ins[f"a{i}"], 0, stages[i], 0)
        b.wire(ins[f"b{i}"], 0, stages[i], 1)
        b.wire(carry, 0, stages[i], 2)
        b.wire(stages[i], 0, outs[i], 0)
        carry = stages[i]  # the carry out of this stage feeds the next
    b.wire(carry, 0, cout, 0)
    return b.snapshot()


def ring() -> Snapshot:
    """`ring`: two NOTs in a loop, no input. A combinational loop with one stable answer:
    both sides must report `y` as X (undriven / fighting), not pick a value."""
    b = Board()
    n1, n2 = b.nand(), b.nand()
    out = b.led("y")
    b.wire(n1, 0, n2, 0)
    b.wire(n1, 0, n2, 1)
    b.wire(n2, 0, n1, 0)
    b.wire(n2, 0, n1, 1)
    b.wire(n2, 0, out, 0)
    return b.snapshot()


def sanitize() -> Snapshot:
    """`9 weird Names!`: pin labels an SV module header cannot print as they are.

    Every output is driven by its own gate, so the only thing this circuit tests is the
    port list and its names: an ugly label (`my d!`), reserved words (`wire`, `logic`), an
    empty label and a numeric one (both fall back to the numbered pin name `in3`/`in4`),
    and a 2-lane bus (a vector port with lane 0 = bit 0). The macro title is ugly too, so
    the module name is sanitized as well. The bodies are simple NANDs so that the same
    vectors can be run on both sides (`test_weird_names`).
    """
    b = Board()
    a = b.switch("my d!")
    r = b.switch("wire")
    e = b.switch("", width=1)
    num = b.switch("9")
    bus = b.switch("bus", width=2)
    out_a, out_r = b.led("q out"), b.led("logic")
    out_e, out_n = b.led("", width=1), b.led("~5")  # lanes: ``out1``, ``out2``
    out_bus = b.led("out y", width=2)  # a 2-lane port: `output logic [1:0] out_y`

    def both(src, dst, invert=False):
        g = b.nand()
        b.wire(src, 0, g, 0)
        b.wire(src, 0, g, 1) if invert else b.wire(r, 0, g, 1)
        b.wire(g, 0, dst, 0)

    both(a, out_a)  # ~(my d! & wire)
    both(a, out_r, invert=True)  # ~my d!  (a NAND with both inputs on one pin)
    both(e, out_e)
    both(num, out_n)
    # `out y` is deliberately undriven: the export must still declare it as a 2-lane
    # output port (and tie it to z, like pijl's undriven net).
    del out_bus
    return b.snapshot()


# title -> builder. Order matters: a macro must be built after the ones it places.
MACROS: dict[str, object] = {
    "d latch": d_latch,
    "dff": dff,
    "counter 4": counter4,
    "half adder": half_adder,
    "full adder": full_adder,
    "adder 4": adder4,
    "ring": ring,
    "9 weird Names!": sanitize,
}

# ---- the input sequences ------------------------------------------------------------


def _counter_vectors(pulses: int = 17, reset_pulses: int = 6) -> list[dict[str, int]]:
    """`reset_pulses` clock pulses with rst high (walking the counter to 0 from all-X),
    then rst low and `pulses` counted pulses. One vector per half period.

    17 counted pulses take q0..q3 through 1,2,4,8,15 and back to 0, so every bit reaches
    1 and every bit is also seen at 0 again: the full carry chain is exercised (see
    `counter_carries`, which fails the fixture if pijl does not get that far)."""
    out = [{"rst": 1, "clk": 0}]
    for _ in range(reset_pulses):
        out += [{"rst": 1, "clk": 1}, {"rst": 1, "clk": 0}]
    out += [{"rst": 0, "clk": 0}, {"rst": 0, "clk": 1}]
    for _ in range(pulses):
        out += [{"rst": 0, "clk": 0}, {"rst": 0, "clk": 1}]
    return out


def check_counter_carries(trace: list[str]) -> None:
    """Anti-trivial guard for the `counter 4` fixture (in the spirit of `clock_case`'s
    `levels == {"0","1"}`): *pijl's own* trace must reach q1=q2=q3=1, and all four bits 1
    at once, before the export is allowed to be called a 4-bit counter.

    Without this the fixture is green by accident: a carry fault that pins bits 1-3 low
    is invisible if the circuit never carries (which is exactly what a NOT built as
    NAND(qn, qn) -- i.e. q, not ~q -- used to do: only q0 ever toggled).
    """
    seen: dict[str, set[str]] = {f"q{i}": set() for i in range(4)}
    fifteen = False
    for line in trace:
        state = dict(word.rsplit("=", 1) for word in line.split())
        for bit, levels in seen.items():
            level = state.get(bit)
            if level is not None:
                levels.add(level)
        if all(state.get(f"q{i}") == "1" for i in range(4)):
            fifteen = True
    for bit, levels in seen.items():
        assert {"0", "1"} <= levels, (
            f"the `counter 4` fixture does not exercise {bit}: pijl's trace only ever "
            f"reports {sorted(levels) or 'nothing'} for it.\n" + "\n".join(trace)
        )
    assert fifteen, (
        "the `counter 4` fixture never has q0..q3 all 1 at the same time (the counter "
        "has to reach 15), so the full carry chain is unmeasured:\n" + "\n".join(trace)
    )


class Fixture:
    """A top macro, its vectors, and (optionally) output lanes that may be X."""

    def __init__(self, name: str, top: str, vectors: list[dict[str, int]], note: str = ""):
        self.name = name
        self.top = top
        self.vectors = vectors
        self.note = note

    def __repr__(self) -> str:
        return f"Fixture({self.name!r}, top={self.top!r}, {len(self.vectors)} vectors)"


FIXTURES: list[Fixture] = [
    # (a) the D latch: stateful, and the first vectors pin its state down
    Fixture(
        "d_latch",
        "d latch",
        [
            {"en": 1, "d": 1},  # set: q=1 (from an all-X power-on, in both simulators)
            {"en": 0, "d": 0},  # closed: holds
            {"en": 1, "d": 0},  # reset
            {"en": 0, "d": 1},  # closed: holds 0
            {"en": 1, "d": 1},
            {"en": 0, "d": 0},
            {"en": 1, "d": 0},
            {"en": 1, "d": 1},
        ],
        "gated D latch: transparent, then opaque",
    ),
    # (b) the D flip-flop: two latches, so the clock has to be pulsed half a cycle at a time
    Fixture(
        "dff",
        "dff",
        [
            {"clk": 0, "d": 1},  # master transparent, slave still X
            {"clk": 1},  # rising edge: q=1
            {"clk": 0},  # holds
            {"d": 0},  # master takes 0, slave holds 1
            {"clk": 1},  # rising edge: q=0
            {"clk": 0},
            {"clk": 1},  # no change on d=0
            {"clk": 0, "d": 1},
            {"clk": 1},  # q=1 again
            {"clk": 0},
        ],
        "positive-edge D flip-flop",
    ),
    # (c) the counter: same clock protocol, nine pulses
    Fixture("counter4", "counter 4", _counter_vectors(17), "4-bit binary counter, q0 lowest, synchronous reset"),
    # (d) the adder: pure combinational, so every vector stands alone
    Fixture(
        "adder4",
        "adder 4",
        [
            {"a%i" % 0: 0, "b%i" % 0: 0, "cin": 0},
            *[
                {
                    **{f"a{i}": (a >> i) & 1 for i in range(4)},
                    **{f"b{i}": (b >> i) & 1 for i in range(4)},
                    "cin": cin,
                }
                for a, b, cin in [
                    (0, 0, 1),
                    (1, 0, 0),
                    (15, 1, 0),
                    (15, 15, 0),
                    (15, 15, 1),
                    (7, 8, 0),
                    (8, 7, 0),
                    (10, 5, 1),
                    (0, 15, 0),
                    (2, 3, 1),
                ]
            ],
        ],
        "4-bit ripple-carry adder, all 9 inputs swept",
    ),
    # (e) feedback: a combinational loop that the engine reports as X
    Fixture("ring", "ring", [{}], "two inverters in a loop: X, and no oscillation"),
    # (f) names: driven from the SV side only (`test_weird_names`); pijl's own names for
    # these pins (`my d!`, `3`, ...) are not what the export prints, so it must not go
    # through the differential path, which drives both sides with the same keys.
    Fixture("weird_names", "9 weird Names!", [], "ugly/reserved/empty/numeric labels + a 2-lane bus"),
]


# ---- building the project -----------------------------------------------------------


def _slug(title: str) -> str:
    return title.lower().replace(" ", "-")


def build(dest: Path | str, project: str = PROJECT) -> Path:
    """Write every macro into a fresh project at `dest` and return the project's path.

    `dest` becomes a data root (`dest/projects/<project>`), the same layout
    `PIJL_DATA` makes, so `pijl -p <returned path> run ...` works and the engine's
    catalog resolves the placed macros.
    """
    root = Path(dest)
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    old = os.environ.get("PIJL_DATA")
    os.environ["PIJL_DATA"] = str(root)
    try:
        proj = Project.open(project)
        store = MacroStore(proj.macros_dir)
        for title, make in MACROS.items():
            # save() needs the catalog to know a placed macro's pins; build one afresh
            # for each macro so it sees the macros saved before it.
            from pijl.engine import Engine

            store.save(
                _slug(title),
                make(),  # type: ignore[operator]
                Engine(project).catalog,
                title=title,
            )
    finally:
        if old is None:
            del os.environ["PIJL_DATA"]
        else:
            os.environ["PIJL_DATA"] = old
    return proj.path


if __name__ == "__main__":
    import sys

    where = build(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("sv-fixtures"))
    print(where)


# ---- regression fixtures: the reviewer's confirmed exporter blockers ---------------
#
# Added after the four acceptance fixtures above: each one is a circuit `pijl run`
# executes fine but the exporter used to get wrong (or refused outright). Kept at the end
# so the original fixtures, their vectors and the pinned port-name contract are untouched.


def bus() -> Snapshot:
    """`bus` (blocker B1): IN d (2 lanes) -> OUT q (2 lanes), one lane per wire."""
    b = Board()
    d, q = b.switch("d", width=2), b.led("q", width=2)
    b.wire(d, 0, q, 0)
    return Snapshot(dict(b.parts), dict(b.wires), wire_widths=dict.fromkeys(b.wires, 2))


def buswrap() -> Snapshot:
    """`buswrap` (blocker B1): places `bus`, so the export must connect a *bus* port."""
    b = Board()
    d, q = b.switch("d", width=2), b.led("q", width=2)
    sub = b.macro("bus")
    b.wire(d, 0, sub, 0)
    b.wire(sub, 0, q, 0)
    return Snapshot(dict(b.parts), dict(b.wires), wire_widths=dict.fromkeys(b.wires, 2))


def unsup() -> Snapshot:
    """`unsup` (blocker B3): IN a -> CUSTOM -> OUT q. `CUSTOM` is a part script the
    exporter has no mapping for (written by `write_custom_part`); pijl runs its eval."""
    b = Board()
    a, q = b.switch("a"), b.led("q")
    custom = b._add("CUSTOM")
    b.wire(a, 0, custom, 0)
    b.wire(custom, 0, q, 0)
    return b.snapshot()


def buf_float() -> Snapshot:
    """`buf float` (blocker B4): a BUF whose input pin is attached to nothing.

    pijl reads a floating net as Z and a Z *gate input* as X, so `q=X` (BUF is `a & 1`).
    The export must read the same: `assign q = buf_a & 1'b1;` with `buf_a` undriven is x
    in a 4-state simulator. Deliberately *no* X == Z licence here: pre-fix the export was
    a plain wire (`assign q = buf_a;`) and read `z`, which is the bug -- folding z into X
    would hide it. The undriven net stays inside the module, so the comparison is exact.
    """
    b = Board()
    a = b.switch("a")  # a top-level input the body never uses (it still has to be a port)
    buf = b._add("BUF")
    q = b.led("q")
    b.wire(buf, 0, q, 0)
    del a
    return b.snapshot()


def pullup() -> Snapshot:
    """`pull` (blocker B5): IN a -> PULLUP -> OUT q.

    A pull sits *inline*: `in` and `out` are one net and the pull drives it weakly, so a
    strong switch beats it -- pijl reads q=a. `assign q = 1'b1` (the pre-fix export) reads
    1 always.
    """
    b = Board()
    a, q = b.switch("a"), b.led("q")
    pull = b._add("PULLUP")
    b.wire(a, 0, pull, 0)
    b.wire(pull, 0, q, 0)
    return b.snapshot()


def collide() -> Snapshot:
    """`collide` (blocker B6): an IN labelled `n1` next to the generated net names.

    `n1` is also what the exporter calls its first anonymous net, so a flat net namespace
    redeclares the port (`wire n1;` after `input logic n1`) and iverilog refuses the file.
    """
    b = Board()
    n1 = b.switch("n1")
    g, q = b.nand(), b.led("q")
    b.wire(n1, 0, g, 0)
    b.wire(n1, 0, g, 1)
    b.wire(g, 0, q, 0)
    return b.snapshot()


def write_custom_part(root: Path | str, project: str = PROJECT) -> Path:
    """Drop a project-local part script the exporter doesn't know into the built project.

    Project.open gives the project its own copy of the shipped templates, so this is the
    same place a user's own part would live; `tests/part_scripts/` is not touched.
    """
    path = Path(root) / "projects" / project / "parts" / "custom" / "through.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        '"""A user part the SV exporter has no mapping for (B3). In pijl: pass through."""\n'
        "\n"
        "from pijl.parts import part\n"
        "\n"
        "API = 1\n"
        "\n"
        "\n"
        "def register(reg):\n"
        '    reg.add(part("CUSTOM", ins=("a",), outs=("q",), eval=lambda a: a))\n'
        "\n",
        encoding="utf-8",
    )
    return path


def gates() -> Snapshot:
    """`gates` (B2): one independent lane per gate row, plus a TRI.

    The original fixtures build every gate out of NAND (see `Board.nand`), so the AND, OR,
    XOR and NOT rows of the exporter's mapping and its TRI enable ternary were live but
    unmeasured: mutating any of them left the whole suite green. Here each row drives its
    own LED, so a wrong row is visible on that lane:

        a, b --AND--> q_and
        a, b --OR --> q_or
        a, b --XOR--> q_xor
        a    --NOT--> q_not
        a, en--TRI--> q_tri      (en=1 drives a, en=0 is Z)

    Only 0/1 are driven (no floating enable), so the comparison is exact -- pijl reads Z
    for a released TRI and Icarus reads z, and `harness.normalise` lowercases both.
    """
    b = Board()
    a, b_in, en = b.switch("a"), b.switch("b"), b.switch("en")
    for kind, label in (("AND", "q_and"), ("OR", "q_or"), ("XOR", "q_xor")):
        g = b._add(kind)
        b.wire(a, 0, g, 0)
        b.wire(b_in, 0, g, 1)
        q = b.led(label)
        b.wire(g, 0, q, 0)
    inv = b._add("NOT")
    b.wire(a, 0, inv, 0)
    q_not = b.led("q_not")
    b.wire(inv, 0, q_not, 0)
    tri = b._add("TRI")
    b.wire(a, 0, tri, 0)  # pin 0 = a
    b.wire(en, 0, tri, 1)  # pin 1 = en
    q_tri = b.led("q_tri")
    b.wire(tri, 0, q_tri, 0)
    return b.snapshot()


def clkmod() -> Snapshot:
    """`clkmod` (blocker B2): a *sub-macro that contains a CLK part*.

    `pijl`'s CLK is a function of the circuit's global tick (`ctx.tick % period`), so the
    module that holds it needs one top-level `clk` input in the export, and a wrapper that
    places this macro has to connect it (`.clk(clk)`) instead of leaving it floating.
    """
    b = Board()
    clk = b._add("CLK", period=2)  # period 2: low on even ticks, high on odd ticks
    q = b.led("q")
    b.wire(clk, 0, q, 0)
    return b.snapshot()


def clkwrap() -> Snapshot:
    """`clkwrap` (blocker B2): places `clkmod`, so the clock is one level down.

    `a` is a plain input the wrapper passes nowhere: it exists so the line stream can
    address one vector per line and the only thing that changes between lines is the
    circuit's own tick count.
    """
    b = Board()
    b.switch("a")
    sub = b.macro("clkmod")
    q = b.led("q")
    b.wire(sub, 0, q, 0)
    return b.snapshot()


def consts() -> Snapshot:
    """`consts`: three CONSTs straight into LEDs -- a byte (0x5A), one lane (1), and a
    negative value cut to 4 lanes (-1: all ones). `a` only addresses the lines."""
    b = Board()
    b.switch("a")
    widths = {}
    for label, width, value in (("q8", 8, "0x5A"), ("q1", 1, "1"), ("q4", 4, "-1")):
        c = b._add("CONST", width=width, value=value)
        q = b.led(label, width)
        b.wire(c, 0, q, 0)
        widths[max(b.wires)] = width
    return Snapshot(dict(b.parts), dict(b.wires), wire_widths=widths)


def wide_pulls() -> Snapshot:
    """`wide_pulls`: an 8-lane PULLDOWN on a bus nothing drives (all 0), and an 8-lane
    PULLUP on a bus whose lanes 0-3 come from a 4-lane switch `a` through a merging
    SPLIT (lanes 4-7 float: the pull shows there, `a` on 0-3)."""
    b = Board()
    a = b.switch("a", 4)
    widths = {}
    down, q0 = b._add("PULLDOWN", width=8), b.led("q0", 8)
    b.wire(down, 0, q0, 0)
    widths[max(b.wires)] = 8
    merge = b._add("SPLIT", width=8, pattern="4", flip=True)
    up, q1 = b._add("PULLUP", width=8), b.led("q1", 8)
    b.wire(a, 0, merge, 0)
    widths[max(b.wires)] = 4
    for src, dst in ((merge, up), (up, q1)):
        b.wire(src, 0, dst, 0)
        widths[max(b.wires)] = 8
    return Snapshot(dict(b.parts), dict(b.wires), wire_widths=widths)


def split_pulls() -> Snapshot:
    """`split_pulls`: a 4-lane switch `a` into two merging 8-lane SPLITs, their top pins
    left empty, one pulled down (q0: zero extension) and one up (q1)."""
    b = Board()
    a = b.switch("a", 4)
    widths = {}
    for pull, label in (("down", "q0"), ("up", "q1")):
        s = b._add("SPLIT", width=8, pattern="4", flip=True, pull=pull)
        q = b.led(label, 8)
        b.wire(a, 0, s, 0)
        widths[max(b.wires)] = 4
        b.wire(s, 0, q, 0)
        widths[max(b.wires)] = 8
    return Snapshot(dict(b.parts), dict(b.wires), wire_widths=widths)


MACROS.update(
    {
        "wide_pulls": wide_pulls,
        "split_pulls": split_pulls,
        "consts": consts,
        "bus": bus,
        "buswrap": buswrap,
        "unsup": unsup,
        "buf float": buf_float,
        "pull": pullup,
        "collide": collide,
        "clkmod": clkmod,
        "clkwrap": clkwrap,
        "gates": gates,
    }
)


class BusFixture(Fixture):
    """A fixture whose pins are buses: vectors carry one number per pin (lane 0 = bit 0).

    `widths` is the contract the export's header must match (checked by
    `tests/sv/regressions.py`): a 2-lane pin must come out as ``[1:0]``.
    """

    def __init__(self, name, top, vectors, widths, note=""):
        super().__init__(name, top, vectors, note)
        self.widths = widths


FIXTURES.extend(
    [
        # B1: every vector of a 2-lane bus, lane 0 = bit 0 (pijl: `d=2`; SV: `2'b10`)
        BusFixture(
            "buswrap",
            "buswrap",
            [{"d": 0}, {"d": 1}, {"d": 2}, {"d": 3}],
            {"d": 2, "q": 2},
            "nested macro with a 2-lane bus pin",
        ),
        # PULLUP / PULLDOWN with a width: a floating bus, and one driven on half its lanes
        BusFixture("wide_pulls", "wide_pulls", [{"a": 0}, {"a": 0b1010}, {"a": 0b0101}], {"q0": 8, "q1": 8}, "8-lane pulls"),
        # SPLIT with a pull: a merger's empty pins read 0 / 1
        BusFixture("split_pulls", "split_pulls", [{"a": 0}, {"a": 0b1010}, {"a": 0b0101}], {"q0": 8, "q1": 8}, "pulled SPLITs"),
        # CONST: a byte, one lane and a negative value, each driven straight to an LED
        BusFixture("consts", "consts", [{"a": 0}, {"a": 1}], {"q8": 8, "q1": 1, "q4": 4}, "CONST parts"),
        # B3: an unsupported part (structural assertion, see regressions.unsupported_case)
        Fixture("unsup", "unsup", [{"a": 0}, {"a": 1}], "part script the exporter cannot map"),
        # B4: a BUF with a floating input: pijl X, iverilog x/z (unknowns_equal)
        Fixture("buf_float", "buf float", [{"a": 0}, {"a": 1}], "BUF with an undriven input"),
        # B5: an inline PULLUP: one net straight through, strong switch wins
        Fixture("pull", "pull", [{"a": 0}, {"a": 1}], "inline PULLUP in the middle of a path"),
        # B6: a pin label that collides with a generated net name
        Fixture("collide", "collide", [{"n1": 0}, {"n1": 1}], "pin label n1 vs generated net names"),
        # B2: every gate row and the TRI enable, one independent lane each. All 4
        # combinations of (a, b) with the TRI released, then with it enabled -- so a wrong
        # AND / OR / XOR / NOT row or a swapped TRI enable fails on its own lane.
        Fixture(
            "gates",
            "gates",
            [
                *[{"a": a, "b": b, "en": 0} for a in (0, 1) for b in (0, 1)],
                *[{"a": a, "b": b, "en": 1} for a in (0, 1) for b in (0, 1)],
            ],
            "AND/OR/XOR/NOT lanes and a TRI enable",
        ),
        # B2: a sub-macro with a CLK part placed by a wrapper. One vector per tick; the
        # bench drives the wrapper's `clk` port with the sequence pijl's CLK produces
        # (period 2 -> low on even ticks). `a` exists only so each line is addressable.
        Fixture(
            "clkwrap",
            "clkwrap",
            [{"a": i % 2} for i in range(8)],
            "nested macro containing a CLK part",
        ),
    ]
)
