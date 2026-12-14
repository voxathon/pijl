"""The Junk Drawer bundled mod (bundled/junk): standard cells that behave, and export to
SystemVerilog that simulates the same (the differential test at the bottom drives one
board with every part through pijl and through iverilog)."""

import sys
from pathlib import Path

import numpy as np
import pytest
from hidden_editor import hidden_editor

from pijl import mods
from pijl.logic import ONE, X, ZERO, Logic, ints
from pijl.parts import TEMPLATES, fresh_props, registry
from pijl.sim import Circuit

SHIPPED = Path(mods.__file__).parent / "bundled"
KINDS = ("MUX", "DECODER", "ADD", "CMP", "BAND", "BOR", "BXOR", "BNOT", "EXTEND", "REG", "COUNTER")


@pytest.fixture(scope="module")
def junk(tmp_path_factory):
    """The mod, enabled and loaded; its registry patch is taken back."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(mods, "BUNDLED", SHIPPED)
        mp.setenv("PIJL_DATA", str(tmp_path_factory.mktemp("data")))
        mp.setenv("PIJL_MODS", "")
        mp.setenv("PIJL_SAFE", "")
        mp.setattr(registry.Registry, "load_folder", registry.Registry.load_folder)
        before = mods._report
        mods._report = None
        mods.plan()
        mods.enable("junk")
        rep = mods.load()
        assert [m.name for m in rep.loaded] == ["junk"] and not rep.problems, rep.problems
        yield sys.modules["pijl_mods.junk"]
        mods._report = before
        mods._hooks.clear()
        mods._tracebacks.clear()
        for name in [n for n in sys.modules if n == mods.PACKAGE or n.startswith(mods.PACKAGE + ".")]:
            del sys.modules[name]


def circuit():
    return Circuit(registry.load(TEMPLATES))


def add(c, kind, **props):
    t = c.registry.get(kind)
    return c.add_parts([t], [None], props=[fresh_props(t) | props])[0]


def src(c, width=1):
    """An IN to drive one input with."""
    return add(c, "IN", width=width)


def feed(c, part, *widths):
    """An IN on each of the part's inputs, in order; their output pins."""
    pins = []
    for pin, w in zip(part.inputs, widths):
        s = src(c, w)
        c.connect(s.outputs[0], pin)
        pins.append(s.outputs[0])
    return pins


def value(pin):
    st = pin.state
    if not isinstance(st, Logic) or st.codes.ndim == 0:  # (one lane)
        return 1 if st == ONE else 0 if st == ZERO else None
    v, known = ints(st)
    return int(v) if known else None


def settle(c):
    c.run_until_stable(50)


def pulse(c, clk):
    for level in (False, True, False):
        clk.state = level
        settle(c)


def test_every_part_reaches_the_registry_and_checks_out(junk):
    reg = registry.load(TEMPLATES)
    assert not reg.errors
    for kind in KINDS:
        assert reg.get(kind).category == "JUNK DRAWER"


@pytest.mark.parametrize("kind, op", [("BAND", np.bitwise_and), ("BOR", np.bitwise_or), ("BXOR", np.bitwise_xor)])
def test_bitwise_gates_work_lane_by_lane(junk, kind, op):
    c = circuit()
    g = add(c, kind, width=8)
    a, b = feed(c, g, 8, 8)
    a.state, b.state = 0b1100_1010, 0b1010_0110
    settle(c)
    assert value(g.outputs[0]) == op(0b1100_1010, 0b1010_0110)


def test_bnot(junk):
    c = circuit()
    g = add(c, "BNOT", width=4)
    (a,) = feed(c, g, 4)
    a.state = 0b0110
    settle(c)
    assert value(g.outputs[0]) == 0b1001


@pytest.mark.parametrize("x, y, cin, s, cout", [(200, 100, 0, 44, 1), (1, 2, 1, 4, 0), (255, 0, 1, 0, 1)])
def test_add(junk, x, y, cin, s, cout):
    c = circuit()
    g = add(c, "ADD", width=8, cin=True)
    a, b, ci = feed(c, g, 8, 8, 1)
    a.state, b.state, ci.state = x, y, bool(cin)
    settle(c)
    assert (value(g.outputs[0]), value(g.outputs[1])) == (s, cout)


def test_add_with_an_unknown_input_is_all_x(junk):
    c = circuit()
    g = add(c, "ADD", width=4, cin=True)
    a, b = feed(c, g, 4, 4)  # (cin left floating: Z)
    a.state, b.state = 1, 2
    settle(c)
    assert value(g.outputs[0]) is None and value(g.outputs[1]) is None


@pytest.mark.parametrize(
    "is_signed, x, y, want",
    [(False, 3, 3, (1, 0, 0)), (False, 0xFF, 1, (0, 0, 1)), (True, 0xFF, 1, (0, 1, 0)), (True, 0x80, 0x7F, (0, 1, 0))],
)
def test_cmp(junk, is_signed, x, y, want):
    c = circuit()
    g = add(c, "CMP", width=8, signed=is_signed)
    a, b = feed(c, g, 8, 8)
    a.state, b.state = x, y
    settle(c)
    assert tuple(value(p) for p in g.outputs) == want


def test_cmp_eq_is_0_on_a_known_mismatch_even_with_unknowns(junk):
    """SV's ==: 4'b1x00 == 4'b0000 is 0 (a known lane differs), not x."""
    c = circuit()
    g = add(c, "CMP", width=4)
    a, b = feed(c, g, 4, 4)
    a.state = Logic.of_codes(np.array([1, 1, 3, 2], np.uint8))  # lanes 0,1 = 0, lane 2 X, lane 3 = 1
    b.state = 0
    settle(c)
    assert [value(p) for p in g.outputs] == [0, None, None]


@pytest.mark.parametrize("ways", [2, 4, 8])
def test_mux_picks_by_sel(junk, ways):
    c = circuit()
    m = add(c, "MUX", width=8, ways=ways)
    sbits = ways.bit_length() - 1
    *ds, sel = feed(c, m, *([8] * ways), sbits)
    for k, d in enumerate(ds):
        d.state = 10 * (k + 1)
    for k in range(ways):
        sel.state = k
        settle(c)
        assert value(m.outputs[0]) == 10 * (k + 1)


def test_a_one_lane_mux(junk):
    c = circuit()
    m = add(c, "MUX", width=1)
    d0, d1, sel = feed(c, m, 1, 1, 1)
    d0.state, d1.state, sel.state = False, True, True
    settle(c)
    assert value(m.outputs[0]) == 1


def test_decoder(junk):
    c = circuit()
    d = add(c, "DECODER", bits=3)
    (sel,) = feed(c, d, 3)
    for k in range(8):
        sel.state = k
        settle(c)
        assert value(d.outputs[0]) == 1 << k


def test_reg_loads_on_the_rising_edge_only(junk):
    c = circuit()
    r = add(c, "REG", width=8)
    d, clk = feed(c, r, 8, 1)
    settle(c)
    assert value(r.outputs[0]) == 0  # (starts at 0)
    d.state = 42
    settle(c)
    assert value(r.outputs[0]) == 0
    pulse(c, clk)
    assert value(r.outputs[0]) == 42
    d.state = 7
    settle(c)
    assert value(r.outputs[0]) == 42


def test_reg_enable_and_reset_pins(junk):
    c = circuit()
    r = add(c, "REG", width=4, en=True, rst=True)
    assert r.layout.ins == ("d", "en", "rst", "clk")
    d, en, rst, clk = feed(c, r, 4, 1, 1, 1)
    d.state, en.state, rst.state = 9, False, False
    pulse(c, clk)
    assert value(r.outputs[0]) == 0  # (en low)
    en.state = True
    pulse(c, clk)
    assert value(r.outputs[0]) == 9
    rst.state = True
    pulse(c, clk)
    assert value(r.outputs[0]) == 0  # (rst wins)


def test_counter_counts_wraps_and_loads(junk):
    c = circuit()
    k = add(c, "COUNTER", width=3, load=True, rst=True)
    assert k.layout.ins == ("d", "load", "rst", "clk")
    d, load, rst, clk = feed(c, k, 3, 1, 1, 1)
    load.state = rst.state = False
    for want in (1, 2, 3, 4, 5, 6, 7, 0, 1):
        pulse(c, clk)
        assert value(k.outputs[0]) == want
    d.state, load.state = 6, True
    pulse(c, clk)
    assert value(k.outputs[0]) == 6
    load.state, rst.state = False, True
    pulse(c, clk)
    assert value(k.outputs[0]) == 0


def test_counter_counts_down(junk):
    c = circuit()
    k = add(c, "COUNTER", width=4, down=True)
    (clk,) = feed(c, k, 1)
    pulse(c, clk)
    assert value(k.outputs[0]) == 15


# ---- SystemVerilog ------------------------------------------------------------------


@pytest.fixture(scope="module")
def ed(junk, tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def _levels(pin) -> str:
    """A pin's lanes as $display("%b") prints them: MSB first, x unknown, z for Z."""
    c = np.asarray(pin.state.codes if isinstance(pin.state, Logic) else np.array(int(pin.state))).reshape(-1)
    return "".join({0: "z", 1: "0", 2: "1", 3: "x"}[int(v)] for v in c)[::-1]


def test_every_part_exports_to_sv_that_simulates_the_same(ed, tmp_path):
    """One board with every part, driven through the same vectors in pijl and (exported)
    in iverilog; the traces must match lane for lane, unknowns included."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from sv import regressions, testbench, toolchain

    from pijl.ui.sv_export import live

    tool = toolchain.find()
    if tool is None:
        pytest.skip(toolchain.why_not())
    ed._clear_board()
    ed._reset_history(None)
    ins = {"a": 8, "b": 8, "cin": 1, "sel": 2, "clk": 1, "en": 1, "rst": 1, "load": 1}
    outs = {"band": 8, "bor": 8, "bxor": 8, "bnot": 8, "sum": 8, "cout": 1, "sum2": 8, "cout2": 1, "eq": 1, "lt": 1,
            "gt": 1, "slt": 1, "mux": 8, "dec": 4, "q": 8, "qr": 8, "cnt": 4, "dn": 4,
            "ez": 12, "es": 12, "et": 4}  # fmt: skip

    def props(kind, **kw):
        return fresh_props(ed.catalog.get(kind)) | kw

    specs = [("IN", -600, 600 - 60 * i, None, n, {"width": w}) for i, (n, w) in enumerate(ins.items())]
    specs += [("OUT", 600, 600 - 60 * i, None, n, {"width": w}) for i, (n, w) in enumerate(outs.items())]
    parts = {
        "BAND": props("BAND", width=8), "BOR": props("BOR", width=8), "BXOR": props("BXOR", width=8),
        "BNOT": props("BNOT", width=8), "ADD": props("ADD", width=8, cin=True), "ADD2": props("ADD", width=8), "CMP": props("CMP", width=8),
        "SCMP": props("CMP", width=8, signed=True), "MUX": props("MUX", width=8, ways=4),
        "DECODER": props("DECODER", bits=2),
        "REG": props("REG", width=8), "REGR": props("REG", width=8, en=True, rst=True),
        "COUNTER": props("COUNTER", width=4, en=True, rst=True, load=True),
        "DOWN": props("COUNTER", width=4, down=True),
        "EXTEND": props("EXTEND", **{"in": 8, "out": 12}),
        "SEXT": props("EXTEND", **{"in": 8, "out": 12, "signed": True}),
        "TRUNC": props("EXTEND", **{"in": 8, "out": 4}),
    }  # fmt: skip
    kind_of = {"ADD2": "ADD", "SCMP": "CMP", "REGR": "REG", "DOWN": "COUNTER", "SEXT": "EXTEND", "TRUNC": "EXTEND"}
    specs += [(kind_of.get(k, k), 0, 600 - 120 * i, None, k, p) for i, (k, p) in enumerate(parts.items())]
    views = ed.add_parts(specs)
    by = {v.part.label: v.part for v in views}
    # (source, its output, sink, its input)
    wires = [("a", 0, "BAND", 0), ("b", 0, "BAND", 1), ("a", 0, "BOR", 0), ("b", 0, "BOR", 1),
             ("a", 0, "BXOR", 0), ("b", 0, "BXOR", 1), ("a", 0, "BNOT", 0),
             ("a", 0, "ADD", 0), ("b", 0, "ADD", 1), ("cin", 0, "ADD", 2), ("a", 0, "ADD2", 0), ("b", 0, "ADD2", 1),
             ("ADD2", 0, "sum2", 0), ("ADD2", 1, "cout2", 0),
             ("a", 0, "CMP", 0), ("b", 0, "CMP", 1), ("a", 0, "SCMP", 0), ("b", 0, "SCMP", 1),
             ("a", 0, "MUX", 0), ("b", 0, "MUX", 1), ("BAND", 0, "MUX", 2), ("ADD", 0, "MUX", 3),
             ("sel", 0, "MUX", 4), ("sel", 0, "DECODER", 0),
             ("a", 0, "REG", 0), ("clk", 0, "REG", 1),
             ("b", 0, "REGR", 0), ("en", 0, "REGR", 1), ("rst", 0, "REGR", 2), ("clk", 0, "REGR", 3),
             ("load", 0, "COUNTER", 1), ("en", 0, "COUNTER", 2), ("rst", 0, "COUNTER", 3),
             ("clk", 0, "COUNTER", 4), ("clk", 0, "DOWN", 0),
             ("BAND", 0, "band", 0), ("BOR", 0, "bor", 0), ("BXOR", 0, "bxor", 0), ("BNOT", 0, "bnot", 0),
             ("ADD", 0, "sum", 0), ("ADD", 1, "cout", 0), ("CMP", 0, "eq", 0), ("CMP", 1, "lt", 0),
             ("CMP", 2, "gt", 0), ("SCMP", 1, "slt", 0), ("MUX", 0, "mux", 0), ("DECODER", 0, "dec", 0),
             ("REG", 0, "q", 0), ("REGR", 0, "qr", 0), ("COUNTER", 0, "cnt", 0), ("DOWN", 0, "dn", 0),
             ("a", 0, "EXTEND", 0), ("a", 0, "SEXT", 0), ("a", 0, "TRUNC", 0),
             ("EXTEND", 0, "ez", 0), ("SEXT", 0, "es", 0), ("TRUNC", 0, "et", 0)]  # fmt: skip
    for s, i, d, j in wires:
        assert ed.connect(by[s].outputs[i], by[d].inputs[j]) is not None, (s, i, d, j)
    # the counter's d: lanes 0..3 of `a`, through a SPLIT
    split = ed.add_parts([("SPLIT", -300, -600, None, "", {"width": 8, "pattern": "4,4"})])[0].part
    assert ed.connect(by["a"].outputs[0], split.inputs[0]) is not None
    assert ed.connect(split.outputs[0], by["COUNTER"].inputs[0]) is not None
    ed._record()
    by = {k: ed.circuit.part_by_uid[p.uid] for k, p in by.items()}
    vectors = [
        {"a": 0xCA, "b": 0xA6, "cin": 0, "sel": 0, "clk": 0, "en": 0, "rst": 0, "load": 0},
        {"sel": 1}, {"sel": 2}, {"sel": 3}, {"cin": 1}, {"a": 0xFF, "b": 0x01},  # (signed: -1 < 1)
        {"a": 0x05, "b": 0x05},  # (eq)
        {"clk": 1}, {"clk": 0},  # REG takes a; REGR (en low) and COUNTER (en low) hold; DOWN counts
        {"en": 1}, {"clk": 1}, {"clk": 0},  # REGR takes b, COUNTER counts
        {"clk": 1}, {"clk": 0},
        {"load": 1, "a": 0x0B}, {"clk": 1}, {"clk": 0, "load": 0},  # COUNTER takes a's low 4 bits
        {"clk": 1}, {"clk": 0},
        {"rst": 1}, {"clk": 1}, {"clk": 0, "rst": 0},  # REGR and COUNTER clear
    ]
    ex = live(ed.catalog, ed.history.current, None)
    assert "unmapped" not in ex.text and "always_ff" in ex.text, ex.text
    ports = regressions.port_widths(ex.text, ex.top)
    assert {n for n, _w, _d in ports} == set(ins) | set(outs), ports
    pijl = []
    for vec in vectors:
        for name, v in vec.items():
            by[name].outputs[0].state = v
        ed.circuit.run_until_stable(50)
        pijl.append(" ".join(f"{n}={_levels(by[n].inputs[0])}" for n, _w, d in ports if d == "output"))
    tb = regressions._bus_tb(ex.top, ports, vectors)
    got, log = testbench.run(tool, tmp_path / "build", tb, ex.text, stem="junk")
    assert got == pijl, "\n".join(f"{a}\n{b}\n" for a, b in zip(pijl, got)) + "\n" + ex.text + log
    # (not a trivial pass: the values are what the parts are meant to give)
    first = dict(kv.split("=") for kv in pijl[0].split())
    assert first["band"] == "10000010" and first["sum"] == "01110000" and first["cout"] == "1"
    assert (first["sum2"], first["cout2"]) == ("01110000", "1")  # (0xCA + 0xA6, no cin)
    assert first["mux"] == "11001010" and first["dec"] == "0001"
    assert (first["ez"], first["es"], first["et"]) == ("000011001010", "111111001010", "1010")
    assert dict(kv.split("=") for kv in pijl[3].split())["mux"] == format(0xCA + 0xA6 & 0xFF, "08b")
    assert dict(kv.split("=") for kv in pijl[5].split())["slt"] == "1"
    after = [dict(kv.split("=") for kv in line.split()) for line in pijl]
    assert after[8]["q"] == "00000101" and after[8]["dn"] == "1111"
    assert after[11]["qr"] == "00000101" and after[13]["cnt"] == "0010"
    assert after[16]["cnt"] == "1011" and after[18]["cnt"] == "1100" and after[-1]["cnt"] == "0000"


# ---- faces --------------------------------------------------------------------------


def _shown(junk, lanes_codes):
    """The readout's digits as text, from _readout_values: 0-F, " " for a dark digit, X."""
    p = junk.parts
    marks = [np.asarray(m.codes).reshape(-1)[0] for m in p._readout_values([np.array(lanes_codes, np.uint8)])]
    out = ""
    for k in range(p.DIGITS):
        seg = marks[7 * k : 7 * k + 7]
        if all(c == 3 for c in seg):
            out += "X"
        elif not any(c == 2 for c in seg):
            out += " "
        else:
            lit = tuple(c == 2 for c in seg)
            out += "0123456789ABCDEF"[[tuple(r) for r in p.SEGMENTS.tolist()].index(lit)]
    return out, marks[-1]


def test_the_readout_shows_hex_and_the_more_dot(junk):
    def lanes(v, w):
        return [2 if v >> i & 1 else 1 for i in range(w)]

    assert _shown(junk, lanes(0x5A, 8)) == ("  5A", 1)  # (digits past the width: dark)
    assert _shown(junk, lanes(0xBEEF, 16)) == ("BEEF", 1)
    assert _shown(junk, lanes(0x1_0042, 20)) == ("0042", 2)  # (the dot: there's more)
    assert _shown(junk, [3] + lanes(0, 7)) == ("  0X", 1)


def test_the_decoder_fan_points_where_sel_does(junk):
    c = circuit()
    d = add(c, "DECODER", bits=2)
    (sel,) = feed(c, d, 2)
    t = d.type
    from pijl.parts import Ctx

    for v, line in ((0, 0), (1, 2), (2, 5), (3, 7)):
        sel.state = v
        settle(c)
        marks = t.face(Ctx([d]), d.inputs[0].state)
        lit = [k for k, m in enumerate(marks[:-1]) if np.asarray(m.codes).reshape(-1)[0] == 2]
        assert lit == [line], (v, lit)


def test_fresh_parts_are_one_lane_like_in_out_and_const(junk):
    """So a part fresh from the picker wires straight to a fresh IN / OUT / CONST."""
    reg = registry.load(TEMPLATES)
    for kind in KINDS:
        t = reg.get(kind)
        if "width" in t.settings:
            assert fresh_props(t)["width"] == 1, kind


@pytest.mark.parametrize(
    "w_in, w_out, is_signed, x, want",
    [(4, 16, False, 0b1010, 0b1010), (4, 16, True, 0b1010, 0xFFFA), (4, 16, True, 0b0101, 0b0101),
     (16, 4, False, 0xBEEF, 0xF), (8, 8, True, 0x80, 0x80)],
)  # fmt: skip
def test_extend(junk, w_in, w_out, is_signed, x, want):
    c = circuit()
    e = add(c, "EXTEND", **{"in": w_in, "out": w_out, "signed": is_signed})
    (a,) = feed(c, e, w_in)
    a.state = x
    settle(c)
    assert value(e.outputs[0]) == want


def test_extend_passes_unknowns_lane_by_lane(junk):
    c = circuit()
    e = add(c, "EXTEND", **{"in": 2, "out": 4, "signed": True})
    settle(c)  # (a floating: both lanes Z, and the copies of the top one too)
    assert np.asarray(e.outputs[0].state.codes).tolist() == [0, 0, 0, 0]


def test_add_has_no_carry_in_pin_unless_asked(junk):
    """A fresh ADD is a, b -> sum, cout: no cin to leave floating (a Z there would make
    the whole sum X). Its carry out still works."""
    c = circuit()
    g = add(c, "ADD", width=8)
    assert g.layout.ins == ("a", "b")
    a, b = feed(c, g, 8, 8)
    a.state, b.state = 200, 100
    settle(c)
    assert (value(g.outputs[0]), value(g.outputs[1])) == (44, 1)
    assert add(c, "ADD", cin=True).layout.ins == ("a", "b", "cin")
