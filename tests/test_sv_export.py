"""Acceptance test for `pijl export-sv`: the exported netlist must simulate, in a real
SystemVerilog simulator, exactly like the pijl engine runs the same macro.

Every test here is differential (`tests/sv/differential.py`): build a fixture with pijl's
own project API, drive a scripted 0/1 input sequence through `pijl run <macro> -` and
through the exported SV under iverilog, and require the two traces to be the same text.

These pass rather than skip in CI: `.github/workflows/tests.yml` installs iverilog, and
`tests/sv/toolchain.py` also finds an extracted package in `$XDG_CACHE_HOME` (or fetches
one with `tools/fetch_iverilog.sh`).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sv import differential, fixtures, names, regressions, toolchain  # noqa: E402

TOOL = toolchain.find()
needs_iverilog = pytest.mark.skipif(TOOL is None, reason=toolchain.why_not())


@needs_iverilog
def test_d_latch(tmp_path):
    """Stateful: `q` follows `d` while `en` is high and holds it while `en` is low."""
    differential.case(tmp_path, "d_latch")


@needs_iverilog
def test_dff(tmp_path):
    """Two `d latch` macros back to back, so the export has to nest modules."""
    differential.case(tmp_path, "dff")


@needs_iverilog
def test_4bit_counter(tmp_path):
    """A synchronous 4-bit counter: four nested macros plus a pile of gates.

    Plus an anti-trivial guard on *pijl's* trace (`fixtures.check_counter_carries`): the
    sequence has to carry into bits 1-3 and reach 15, or the export's carry network is
    not being measured at all.
    """
    trace = differential.case(tmp_path, "counter4")
    fixtures.check_counter_carries(trace)


@needs_iverilog
def test_adder(tmp_path):
    """Purely combinational: a 4-bit ripple-carry adder, no state at all."""
    differential.case(tmp_path, "adder4")


@needs_iverilog
def test_combinational_loop(tmp_path):
    """A two-inverter ring: the export keeps the loop, and both sides report X."""
    # A combinational loop is exported as the same gate loop; both sides report "no
    # stable level", but pijl says Z where iverilog says x, so X == Z here.
    differential.case(tmp_path, "ring", unknowns_equal=True)


@needs_iverilog
def test_sanitization(tmp_path):
    """Port names come from the pin labels, sanitized: ugly, reserved, empty, numeric, and
    a 2-lane bus. The expected names are hardcoded in tests/sv/names.py from the contract,
    never imported from the exporter's sanitizer."""
    text = names.check(tmp_path)
    names.compiles(TOOL, tmp_path / "build", text)


# ---- the reviewer's confirmed blockers (B1, B3, B4, B5, B6) --------------------------
#
# tests/sv/regressions.py holds the fixtures and the two shims a bus pin and an
# unsupported part need; the assertions below are the acceptance test.


@needs_iverilog
def test_nested_bus_macro(tmp_path):
    """B1: a placed sub-macro with a 2-lane bus pin. Pre-fix the export connected it as
    `.d[0](n1)`, which iverilog refuses ("Syntax error in instance port expression(s)");
    after the fix the traces for d=0,1,2,3 must match pijl's byte for byte."""
    regressions.bus_case(tmp_path, "buswrap")


@needs_iverilog
def test_unsupported_part(tmp_path):
    """B3: a project part script the exporter cannot map. Pre-fix it emitted
    `assign 1'bz = 1'bx;`, a syntax error.

    The two traces DIVERGE here, and the test says so: the script is loaded, so `pijl run`
    executes the part and reads its passthrough (`q=0`, `q=1`), while the export has no
    model for it -- one `// unmapped part CUSTOM u<uid>` comment, no driver, the OUT port
    reads an undriven named net (`assign q = w2;`), which is `z` in both vectors. That is
    the documented limit (docs/sv-export.md, "Unsupported parts have no driver, so they
    read `z`, not `x`": pijl runs the part, the export cannot, the traces may differ), not
    an equality. Measured -- see `regressions.unsupported_case`."""
    answers, sim_lines, text = regressions.unsupported_case(tmp_path)
    assert "pijl export-sv top=unsup" in text, text
    # pijl executes the project-local part; the export cannot drive it, so it reads z.
    assert [line.strip().lower() for line in answers] == ["q=0", "q=1"], answers
    assert [line.strip().lower() for line in sim_lines] == ["q=z", "q=z"], sim_lines
    assert [line.strip().lower() for line in answers] != [line.strip().lower() for line in sim_lines]


@needs_iverilog
def test_buf_floating_input(tmp_path):
    """B4: a BUF whose input pin is attached to nothing. pijl reads a Z gate input as X,
    so q=X; the export must read x too (`a & 1'b1`), not z. Exact comparison, no X == Z
    licence: the pre-fix export read `z` (a plain wire), and only an exact comparison can
    tell that apart from the `x` pijl reports."""
    differential.case(tmp_path, "buf_float")


@needs_iverilog
def test_inline_pullup(tmp_path):
    """B5: IN a -> PULLUP -> OUT q. A pull is inline and weak: a strong switch wins, so
    pijl reads q=a. Pre-fix the export drove q strongly to 1 (q=1 for both vectors)."""
    differential.case(tmp_path, "pull")


@needs_iverilog
def test_pin_label_collides_with_net_names(tmp_path):
    """B6: an IN labelled `n1`, which is also the exporter's first generated net name.
    Pre-fix the export redeclared the port (`wire n1;`) and iverilog refused it."""
    differential.case(tmp_path, "collide")


@needs_iverilog
def test_gate_rows_and_tri(tmp_path):
    """B2: one lane per exporter gate row -- AND, OR, XOR, NOT -- plus a TRI.

    Every other fixture builds its gates out of NAND (`fixtures.Board.nand`), so the AND,
    OR, XOR and NOT rows of the mapping and the TRI enable ternary were live but
    unmeasured: mutating `a & b` to `a | b`, `~a` to `!a`, `a | b` to `a & b`, `a ^ b` to
    `a | b`, or the TRI condition to `a ? en : 1'bz`, left the suite green. Here each row
    drives its own output pin, and the four (a, b) combinations are run with the TRI
    released and again with it enabled, so each mutation fails on its own lane. Exact
    comparison (pijl trace vs the SV trace, both from different code paths), no licence.

    The four traces can tell AND, OR, XOR and TRI apart. They cannot tell `~a` from `!a`:
    the two agree on 0, 1 and x and differ only on z, and pijl maps a z input to x before
    the gate sees it (so on a released-TRI lane pijl says x, iverilog says z for `~` and
    x for `!` -- the documented x/z spelling difference, never licensed here). That row is
    therefore pinned as the doc spells it: `regressions.gate_rows` asserts the emitted gate
    rows equal docs/sv-export.md's table rows, in fixture order.
    """
    differential.case(tmp_path, "gates")
    rows = regressions.gate_rows(tmp_path)
    assert len(rows) == 5, rows


@needs_iverilog
def test_nested_clock(tmp_path):
    """B2: a sub-macro that contains a CLK part. The wrapper must expose exactly one `clk`
    input, drive it into the sub-instance (`.clk(clk)`), and -- with the bench stepping
    that port at pijl's own tick rate -- trace identically. Pre-fix the export emitted
    `clkmod u2 (.q(n2));`: no clock port at all, a silently wrong netlist."""
    regressions.clock_case(tmp_path)


@needs_iverilog
def test_const(tmp_path):
    """CONST exports as `assign out = W'hV;`: a byte, one lane, and -1 cut to 4 lanes,
    the same on both sides (0x5a, 1, 0xf)."""
    trace = regressions.bus_case(tmp_path, "consts")
    assert trace == ["q8=01011010 q1=1 q4=1111"] * 2, trace  # (the bus lanes msb first)


@needs_iverilog
def test_wide_pulls(tmp_path):
    """An 8-lane PULLDOWN on a floating bus, and an 8-lane PULLUP on a bus driven only
    on lanes 0-3: the same per lane in pijl and in iverilog."""
    trace = regressions.bus_case(tmp_path, "wide_pulls")
    assert trace == ["q0=00000000 q1=11110000", "q0=00000000 q1=11111010", "q0=00000000 q1=11110101"], trace


@needs_iverilog
def test_split_pulls(tmp_path):
    """A merging SPLIT pulled down pads with 0s, pulled up with 1s: per lane, the same
    in pijl and in iverilog."""
    trace = regressions.bus_case(tmp_path, "split_pulls")
    assert trace == ["q0=00000000 q1=11110000", "q0=00001010 q1=11111010", "q0=00000101 q1=11110101"], trace
