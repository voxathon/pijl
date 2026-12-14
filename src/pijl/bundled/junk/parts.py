"""The Junk Drawer's parts. No pyglet here, so headless pijl knows them too.

Every part has a `width` setting (lanes in its data pins) and an sv() hook, and its
unknowns follow SystemVerilog's, so a board exports to SV that simulates the same:

    BAND BOR BXOR   a, b -> out: & | ^ lane by lane (a 1-lane one is a plain gate)
    BNOT            a -> out: ~ lane by lane
    EXTEND  a -> out: `in` lanes to `out` lanes; the new top lanes are 0, or (Signed)
            copies of a's top lane. Fewer lanes out: the top ones are cut off
    ADD     a, b (and cin, from its settings) -> sum, cout. Any X or Z lane in: all X
    CMP     a, b -> eq, lt, gt (Signed: two's complement). eq is 0 if a known lane
            differs, else X if any lane is unknown; lt and gt are X if any lane is
    MUX     d0..dN-1, sel -> out (2, 4 or 8 ways). An unknown sel bit gives the lanes
            both of its sides agree on, and X where they don't (SV's ?:)
    DECODER sel -> out: 2^bits lanes, the one sel points at 1. Unknown sel: all X
    REG     d, clk (and, from its settings, en and rst) -> q. On a rising edge of clk:
            rst at 1 clears it, else en at 1 (or no en pin) takes d. Starts at 0
    COUNTER clk (and en, rst, load + d) -> q. On a rising edge of clk: rst clears it,
            else load takes d, else en (or no en pin) counts up or down, wrapping.
            Starts at 0. Counting from an unknown value stays unknown

"On a rising edge" means the clk pin went from not-1 to 1 since the last step; the
first time a clock is seen doesn't count (power-on is no edge). An en / rst / load
that's X or Z counts as off, as SV's `if` does.
"""

from __future__ import annotations

import math

import numpy as np

from pijl.logic import Logic, codes, where
from pijl.parts import MAX_WIDTH, Choice, Look, Mark, Number, PartType, Toggle

CATEGORY = "JUNK DRAWER"

Z_, ZERO_, ONE_, X_ = 0, 1, 2, 3  # (the engine's codes: see pijl.logic)

WIDTH = Number(1, 1, MAX_WIDTH, unit="lanes", hint="lanes in the data pins: 1, like IN / OUT / CONST, so fresh parts wire together")


# ---- lanes <-> numbers ----------------------------------------------------------------


def rows(level, n: int) -> np.ndarray:
    """A pin's codes as (instances, lanes), whatever its width."""
    return np.asarray(codes(level)).reshape(n, -1)


def out(c: np.ndarray, w: int) -> Logic:
    """(instances, lanes) codes as an output pin's value (a 1-lane pin has no lanes axis)."""
    c = np.asarray(c, np.uint8)
    return Logic.of_codes(c if w > 1 else c[:, 0])


def number(r: np.ndarray) -> int | None:
    """One instance's lanes as a number, or None if any lane isn't a known 0 / 1."""
    if not ((r == ZERO_) | (r == ONE_)).all():
        return None
    return sum(1 << i for i, c in enumerate(r.tolist()) if c == ONE_)


def lanes(v: int | None, w: int) -> np.ndarray:
    """A number as `w` lane codes (None: all X). Bits past w are dropped."""
    if v is None:
        return np.full(w, X_, np.uint8)
    return np.array([ONE_ if v >> i & 1 else ZERO_ for i in range(w)], np.uint8)


def signed(v: int, w: int) -> int:
    return v - (1 << w) if v >> (w - 1) & 1 else v


def width(ctx) -> int:
    return ctx.parts[0].props.get("width", 1)  # (one batch is one layout: one width)


def is_on(level, n: int) -> np.ndarray:
    """Per instance: is this 1-lane input a 1? (X and Z: no, like SV's `if`.)"""
    return np.asarray(rows(level, n)[:, 0] == ONE_)


def _rising(ctx, level) -> list[bool]:
    now = is_on(level, ctx.n).tolist()
    edges = []
    for part, high in zip(ctx.parts, now):
        edges.append(high and not part.state.get("clk_was", True))
        part.state["clk_was"] = high
    return edges


def _sv_vec(expr: str, w: int, name: str, what: str, lines: list[str]) -> str:
    """A name for a pin's SV expression that can be indexed ({a, b}[0] can't)."""
    lines.append(f"wire [{w - 1}:0] {name}_{what} = {expr};")
    return f"{name}_{what}"


# ---- the parts --------------------------------------------------------------------------


def _look(**kw) -> Look:
    return Look(body="JUNK_BODY", swatch="JUNK_BODY", **kw)


# ---- faces: the instrument panel -----------------------------------------------------
# Marks are capsules and dots in world units from the body's bottom left, y up (see
# pijl.parts.Mark). A mark with a pin follows it; one without is lit by face().

LAMPS = ("JUNK_LAMP_OFF", "JUNK_LAMP_ON")

# Hex digits 0..F as segments a..g lit (Displays & Stuff's HEX uses the same table)
GLYPHS = (
    "abcdef", "bc", "abdeg", "abcdg", "bcfg", "acdfg", "acdefg", "abc",
    "abcdefg", "abcdfg", "abcefg", "cdefg", "adef", "bcdeg", "adefg", "aefg",
)  # fmt: skip
SEGMENTS = np.array([[seg in g for seg in "abcdefg"] for g in GLYPHS])


def _digit(x0: float, y0: float, w: float, h: float, r: float = 2.2) -> tuple[Mark, ...]:
    """Segments a..g of a small upright digit in the box (x0, y0, w, h)."""
    x1, y1, ym, gap = x0 + w, y0 + h, y0 + h / 2, r + 1.0

    def seg(p, q):
        (ax, ay), (bx, by) = p, q
        d = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / d, (by - ay) / d
        return Mark((ax + ux * gap, ay + uy * gap), (bx - ux * gap, by - uy * gap), r)

    return (
        seg((x0, y1), (x1, y1)),  # a
        seg((x1, y1), (x1, ym)),  # b
        seg((x1, ym), (x1, y0)),  # c
        seg((x0, y0), (x1, y0)),  # d
        seg((x0, ym), (x0, y0)),  # e
        seg((x0, y1), (x0, ym)),  # f
        seg((x0, ym), (x1, ym)),  # g
    )


DIGITS = 4  # a readout shows the low 16 bits ...
MORE = 1  # ... and a dot that's lit while the bits above them aren't all 0


def _readout(x0: float, y0: float) -> tuple[Mark, ...]:
    """DIGITS hex digits from (x0, y0), most significant first, then the MORE dot to
    their left."""
    dw, dh, step = 14.0, 26.0, 21.0
    marks = ()
    for k in range(DIGITS):
        marks += _digit(x0 + k * step, y0, dw, dh)
    return marks + (Mark((x0 - 9.0, y0 + dh), radius=2.5),)


def _readout_values(q: list[np.ndarray]) -> list[np.ndarray]:
    """The readout's marks lit, for each instance's value (lane codes, lane 0 first):
    one array (an entry per instance) per mark. A digit past the value's width is dark;
    one with an unknown lane shows X on every segment, as Displays & Stuff's HEX does."""
    n = len(q)
    lit = np.zeros((n, DIGITS * 7 + MORE), np.uint8)
    for i, lanes_ in enumerate(q):
        for k in range(DIGITS):
            nib = lanes_[4 * (DIGITS - 1 - k) : 4 * (DIGITS - k)]
            if not len(nib):
                lit[i, 7 * k : 7 * k + 7] = ZERO_
                continue
            v = number(nib)
            lit[i, 7 * k : 7 * k + 7] = X_ if v is None else np.where(SEGMENTS[v], ONE_, ZERO_)
        rest = lanes_[4 * DIGITS :]
        unknown = not ((rest == ZERO_) | (rest == ONE_)).all()
        lit[i, -1] = X_ if unknown else ONE_ if (rest == ONE_).any() else ZERO_
    return [Logic.of_codes(lit[:, j]) for j in range(lit.shape[1])]


def _ring(cx: float, cy: float, rad: float, n: int) -> tuple[Mark, ...]:
    """n dots on a circle, the first at the top, then clockwise."""
    return tuple(
        Mark((cx + rad * math.sin(2 * math.pi * k / n), cy + rad * math.cos(2 * math.pi * k / n)), radius=3.2)
        for k in range(n)
    )


def _fan(hx: float, hy: float, length: float, n: int, spread: float = 1.05) -> tuple[Mark, ...]:
    """n lines from a hub at (hx, hy), fanned out to the right over `spread` radians
    each side, the first at the top."""
    marks = []
    for k in range(n):
        ang = spread - 2 * spread * k / (n - 1)
        marks.append(Mark((hx + 6.0 * math.cos(ang), hy + 6.0 * math.sin(ang)),
                          (hx + length * math.cos(ang), hy + length * math.sin(ang)), 2.2))  # fmt: skip
    return tuple(marks) + (Mark((hx, hy), radius=4.5),)


def _lit(n: int, which: list[int | None], count: int) -> list[Logic]:
    """`count` marks per instance, only mark which[i] lit (None: all X)."""
    c = np.full((n, count), ZERO_, np.uint8)
    for i, k in enumerate(which):
        if k is None:
            c[i] = X_
        else:
            c[i, k] = ONE_
    return [Logic.of_codes(c[:, j]) for j in range(count)]


class Bitwise(PartType):
    """BAND / BOR / BXOR / BNOT: a gate on every lane of a bus."""

    settings = {"width": WIDTH}
    category = CATEGORY
    pure = True

    def __init__(self, kind: str, op: str) -> None:
        self.kind, self.op = kind, op
        self.ins = ("a",) if op == "~" else ("a", "b")
        self.outs = ("out",)
        self.widths = {pin: "width" for pin in self.ins + self.outs}
        self.look = _look()

    def eval(self, ctx, a, b=None):
        if self.op == "~":
            return ~a
        return {"&": a & b, "|": a | b, "^": a ^ b}[self.op]

    def sv(self, props, ins, outs, name) -> list[str]:
        if self.op == "~":
            return [f"assign {outs[0]} = ~{ins[0]};"]
        return [f"assign {outs[0]} = {ins[0]} {self.op} {ins[1]};"]


class Add(PartType):
    """a + b (+ cin) -> sum, cout. The carry-in pin is a setting, off by default: a
    floating cin would be Z, and any unknown in makes the whole sum X (as in SV), which
    poisons whatever it feeds. Turn it on to chain adders."""

    kind = "ADD"
    ins = ("a", "b")
    outs = ("sum", "cout")
    widths = {"a": "width", "b": "width", "sum": "width"}
    settings = {
        "width": WIDTH,
        "cin": Toggle(False, label="Carry-in pin", hint="cin: adds 1 more while it's 1 (for chaining adders)"),
    }
    category = CATEGORY
    pure = True  # (the cin setting only changes its pins: a batch is one layout)
    look = _look()

    def layout(self, props):
        w = props.get("width", 1)
        ins = ("a", "b", "cin") if props.get("cin") else ("a", "b")
        return {"ins": ins, "outs": ("sum", "cout"), "widths": {"a": w, "b": w, "sum": w}}

    def eval(self, ctx, a, b, cin=None):
        n = ctx.n
        ra, rb = rows(a, n), rows(b, n)
        rc = rows(cin, n) if cin is not None else None
        w = ra.shape[1]  # (a pure eval reads its inputs only: no props)
        s, co = np.empty((n, w), np.uint8), np.empty((n, 1), np.uint8)
        for i in range(n):
            x, y = number(ra[i]), number(rb[i])
            c = 0 if rc is None else number(rc[i])
            total = None if None in (x, y, c) else x + y + c
            s[i] = lanes(total, w)
            co[i] = lanes(None if total is None else total >> w, 1)
        return out(s, w), out(co, 1)

    def sv(self, props, ins, outs, name) -> list[str]:
        # ({cout, sum} is one lane wider than a and b, so SV adds at that width: the
        # carry out of a + b is kept, cin or not)
        return [f"assign {{{outs[1]}, {outs[0]}}} = {' + '.join(ins)};"]


def _cmp_face() -> tuple[Mark, ...]:
    """=, < and > beside the eq, lt and gt pins (20 apart, centered on an 80-tall
    body), each lit while its pin is 1."""
    x, r = 58.0, 2.2
    eq, lt, gt = 60.0, 40.0, 20.0
    return (
        Mark((x, eq + 3.5), (x + 12, eq + 3.5), r, "eq"),
        Mark((x, eq - 3.5), (x + 12, eq - 3.5), r, "eq"),
        Mark((x + 12, lt + 6), (x, lt), r, "lt"),
        Mark((x, lt), (x + 12, lt - 6), r, "lt"),
        Mark((x, gt + 6), (x + 12, gt), r, "gt"),
        Mark((x + 12, gt), (x, gt - 6), r, "gt"),
    )


class Cmp(PartType):
    kind = "CMP"
    ins = ("a", "b")
    outs = ("eq", "lt", "gt")
    widths = {"a": "width", "b": "width"}
    settings = {"width": WIDTH, "signed": Toggle(False, hint="two's complement: 0xFF < 0")}
    category = CATEGORY
    pure = False  # (its answer depends on the `signed` prop, which a pure eval mustn't read)
    look = _look(size=(80, 80), titled=False, face=_cmp_face(), face_colors=LAMPS)

    def eval(self, ctx, a, b):
        n, w = ctx.n, width(ctx)
        ra, rb = rows(a, n), rows(b, n)
        eq, lt, gt = (np.empty((n, 1), np.uint8) for _ in range(3))
        for i, props in enumerate(ctx.props):
            x, y = number(ra[i]), number(rb[i])
            known = ((ra[i] == ZERO_) | (ra[i] == ONE_)) & ((rb[i] == ZERO_) | (rb[i] == ONE_))
            differs = (known & (ra[i] != rb[i])).any()
            if x is None or y is None:
                eq[i] = ZERO_ if differs else X_  # (SV's ==: one known mismatch is enough)
                lt[i] = gt[i] = X_
                continue
            if props.get("signed"):
                x, y = signed(x, w), signed(y, w)
            eq[i], lt[i], gt[i] = (ONE_ if v else ZERO_ for v in (x == y, x < y, x > y))
        return out(eq, 1), out(lt, 1), out(gt, 1)

    def sv(self, props, ins, outs, name) -> list[str]:
        a, b = ins
        if props.get("signed"):
            a, b = f"$signed({a})", f"$signed({b})"
        return [f"assign {outs[0]} = {a} == {b};",
                f"assign {outs[1]} = {a} < {b};",
                f"assign {outs[2]} = {a} > {b};"]  # fmt: skip



class Mux(PartType):
    kind = "MUX"
    settings = {
        "width": WIDTH,
        "ways": Choice((2, 4, 8), 2, labels=("2 ways", "4 ways", "8 ways")),
    }
    category = CATEGORY
    pure = True  # (ways and width only change its pins: a batch is one layout)
    look = _look()

    def layout(self, props):
        ways, w = props.get("ways", 2), props.get("width", 1)
        sbits = ways.bit_length() - 1
        ins = tuple(f"d{k}" for k in range(ways)) + ("sel",)
        return {"ins": ins, "outs": ("out",),
                "widths": {**{f"d{k}": w for k in range(ways)}, "sel": sbits, "out": w}}  # fmt: skip

    def eval(self, ctx, *ins):
        *ds, sel = ins
        n = ctx.n
        s = rows(sel, n)
        wide = np.asarray(codes(ds[0])).ndim == 2  # (from the inputs: a pure eval reads no props)

        def pick(lo: int, count: int, bit: int):  # (the same tree as the SV ?: below)
            if count == 1:
                return ds[lo]
            half = count // 2
            cond = Logic.of_codes(s[:, bit])
            hi, low = pick(lo + half, half, bit - 1), pick(lo, half, bit - 1)
            if wide:
                return where(Logic.of_codes(s[:, bit][:, None]), hi, low)
            return where(cond, hi, low)

        return pick(0, len(ds), s.shape[1] - 1)

    def sv(self, props, ins, outs, name) -> list[str]:
        *ds, sel = ins
        sbits = len(ds).bit_length() - 1
        lines: list[str] = []
        s = _sv_vec(sel, sbits, name, "sel", lines)

        def pick(lo: int, count: int, bit: int) -> str:
            if count == 1:
                return ds[lo]
            half = count // 2
            return f"({s}[{bit}] ? {pick(lo + half, half, bit - 1)} : {pick(lo, half, bit - 1)})"

        lines.append(f"assign {outs[0]} = {pick(0, len(ds), sbits - 1)};")
        return lines

    # (the class attributes: an instance with the default settings, for the part picker)
    ins = ("d0", "d1", "sel")
    outs = ("out",)


FAN = 8  # lines in a DECODER's fan


class Decoder(PartType):
    """Its face is a fan of lines out of a hub: the lit one points where sel does, out
    of its range (exactly, up to 3 sel bits; with more, the nearest line)."""

    kind = "DECODER"
    settings = {"bits": Number(2, 1, 6, unit="bits", hint="sel bits: 2^bits outputs")}
    category = CATEGORY
    pure = True
    look = _look(size=(80, 60), titled=False, face=_fan(20.0, 30.0, 40.0, FAN, 0.6), face_colors=LAMPS)

    def face(self, ctx, sel):
        s = rows(sel, ctx.n)
        top = (1 << s.shape[1]) - 1
        which = []
        for i in range(ctx.n):
            v = number(s[i])
            which.append(None if v is None else round(v * (FAN - 1) / top))
        return tuple(_lit(ctx.n, which, FAN)) + (True,)  # (the hub: always lit)
    ins = ("sel",)
    outs = ("out",)

    def layout(self, props):
        bits = props.get("bits", 2)
        return {"ins": ("sel",), "outs": ("out",), "widths": {"sel": bits, "out": 1 << bits}}

    def eval(self, ctx, sel):
        n = ctx.n
        s = rows(sel, n)
        w = 1 << s.shape[1]
        o = np.empty((n, w), np.uint8)
        for i in range(n):
            k = number(s[i])
            o[i] = lanes(None if k is None else 1 << k, w)
        return out(o, w)

    def sv(self, props, ins, outs, name) -> list[str]:
        w = 1 << props.get("bits", 2)
        return [f"assign {outs[0]} = {w}'b1 << {ins[0]};"]


class Extend(PartType):
    """A bus resized: `in` lanes in, `out` lanes out. Lanes 0.. go straight through;
    the extra lanes are 0, or (Signed) copies of the input's top lane, so a negative
    number stays negative. Narrower out: the top lanes are cut off. Like SPLIT, it
    passes Z and X through lane by lane."""

    kind = "EXTEND"
    ins = ("a",)
    outs = ("out",)
    settings = {
        "in": Number(1, 1, MAX_WIDTH, unit="lanes", hint="lanes coming in"),
        "out": Number(8, 1, MAX_WIDTH, unit="lanes", hint="lanes going out (fewer: the top ones are cut off)"),
        "signed": Toggle(False, label="Signed", hint="fill with the top lane, not 0: -1 stays -1"),
    }
    category = CATEGORY
    pure = False  # (its output depends on the `signed` prop, which a pure eval mustn't read)
    look = _look()

    def layout(self, props):
        return {"ins": ("a",), "outs": ("out",),
                "widths": {"a": props.get("in", 1), "out": props.get("out", 8)}}  # fmt: skip

    def eval(self, ctx, a):
        n = ctx.n
        r = rows(a, n)
        w_in, w_out = r.shape[1], ctx.parts[0].props.get("out", 8)
        o = np.full((n, w_out), ZERO_, np.uint8)
        keep = min(w_in, w_out)
        o[:, :keep] = r[:, :keep]
        if w_out > w_in:
            for i, props in enumerate(ctx.props):
                if props.get("signed"):
                    o[i, w_in:] = r[i, w_in - 1]
        return out(o, w_out)

    def sv(self, props, ins, outs, name) -> list[str]:
        w_in, w_out = props.get("in", 1), props.get("out", 8)
        if w_out == w_in:
            return [f"assign {outs[0]} = {ins[0]};"]
        lines: list[str] = []
        a = _sv_vec(ins[0], w_in, name, "a", lines)
        if w_out < w_in:
            lines.append(f"assign {outs[0]} = {a}[{w_out - 1}:0];")
        else:
            fill = f"{a}[{w_in - 1}]" if props.get("signed") else "1'b0"
            lines.append(f"assign {outs[0]} = {{{{{w_out - w_in}{{{fill}}}}}, {a}}};")
        return lines


class _Clocked(PartType):
    """REG and COUNTER: state that changes on a rising edge of clk. Optional pins come
    from Toggle settings; the value is part.state["q"] (codes), 0 at the start."""

    category = CATEGORY

    def open(self, part) -> None:
        part.state["q"] = np.full(part.props.get("width", 1), ZERO_, np.uint8)

    @staticmethod
    def _q(part, w: int) -> np.ndarray:
        q = part.state.get("q")
        if q is None or len(q) != w:  # (not opened yet, or resized: start over)
            q = part.state["q"] = np.full(w, ZERO_, np.uint8)
        return q

    def _values(self, ctx) -> list[np.ndarray]:
        return [self._q(part, part.props.get("width", 1)) for part in ctx.parts]

    def pins(self, ctx, ins) -> dict:
        return dict(zip(ctx.parts[0].layout.ins, ins))

    def _sv_state(self, props, ins, name, w: int, body: list[str]) -> list[str]:
        clk = ins[-1]
        lines = [f"logic [{w - 1}:0] {name}_q = '0;"]
        if clk == "1'bz":
            lines.append("// clk isn't connected: it never changes")
        else:
            lines.append(f"always_ff @(posedge {clk}) begin")
            lines += ["  " + line for line in body]
            lines.append("end")
        return lines


class Reg(_Clocked):
    """Its face is a hex readout of what it holds (the low 16 bits, and a dot that's
    lit while the bits above them aren't all 0)."""

    kind = "REG"
    look = _look(size=(120, 100), titled=False, face=_readout(26.0, 37.0), face_colors=LAMPS)

    def face(self, ctx, *ins):
        return tuple(_readout_values(self._values(ctx)))
    settings = {
        "width": WIDTH,
        "en": Toggle(False, label="Enable pin", hint="en: loads only while it's 1"),
        "rst": Toggle(False, label="Reset pin", hint="rst: clears it on the edge"),
    }

    def layout(self, props):
        w = props.get("width", 1)
        ins = ("d",) + (("en",) if props.get("en") else ()) + (("rst",) if props.get("rst") else ())
        return {"ins": ins + ("clk",), "outs": ("q",), "widths": {"d": w, "q": w}}

    def eval(self, ctx, *ins):
        n, w = ctx.n, width(ctx)
        pin = self.pins(ctx, ins)
        edges = _rising(ctx, pin["clk"])
        d = rows(pin["d"], n)
        en = is_on(pin["en"], n) if "en" in pin else np.ones(n, bool)
        rst = is_on(pin["rst"], n) if "rst" in pin else np.zeros(n, bool)
        q = np.empty((n, w), np.uint8)
        for i, part in enumerate(ctx.parts):
            now = self._q(part, w)
            if edges[i]:
                if rst[i]:
                    now[:] = ZERO_
                elif en[i]:
                    now[:] = d[i]
            q[i] = now
        return out(q, w)

    def sv(self, props, ins, outs, name) -> list[str]:
        w = props.get("width", 1)
        names = self.layout(props)["ins"]
        pin = dict(zip(names, ins))
        take = f"{name}_q <= {pin['d']};"
        if "en" in pin:
            take = f"if ({pin['en']}) " + take
        body = [f"if ({pin['rst']}) {name}_q <= '0;", "else " + take] if "rst" in pin else [take]
        return self._sv_state(props, ins, name, w, body) + [f"assign {outs[0]} = {name}_q;"]

    ins = ("d", "clk")
    outs = ("q",)


RING = 8  # dots in a COUNTER's ring


class Counter(_Clocked):
    """Its face is a hex readout, like a REG's, and a ring of dots that steps round by
    one each count (the lit dot is the value mod 8), so you see it tick."""

    kind = "COUNTER"
    look = Look(
        body="JUNK_COUNTER_BODY",
        swatch="JUNK_COUNTER_BODY",
        size=(160, 120),
        titled=False,
        face=_ring(32.0, 60.0, 15.0, RING) + _readout(62.0, 47.0),
        face_colors=LAMPS,
    )

    def face(self, ctx, *ins):
        values = self._values(ctx)
        ring = _lit(ctx.n, [None if (v := number(q)) is None else v % RING for q in values], RING)
        return tuple(ring + _readout_values(values))
    settings = {
        "width": WIDTH,
        "down": Toggle(False, label="Count down"),
        "en": Toggle(False, label="Enable pin", hint="en: counts only while it's 1"),
        "rst": Toggle(False, label="Reset pin", hint="rst: clears it on the edge"),
        "load": Toggle(False, label="Load pins", hint="load + d: takes d on the edge"),
    }

    def layout(self, props):
        w = props.get("width", 1)
        ins = (("d", "load") if props.get("load") else ())
        ins += (("en",) if props.get("en") else ()) + (("rst",) if props.get("rst") else ())
        widths = {"q": w} | ({"d": w} if props.get("load") else {})
        return {"ins": ins + ("clk",), "outs": ("q",), "widths": widths}

    def eval(self, ctx, *ins):
        n, w = ctx.n, width(ctx)
        pin = self.pins(ctx, ins)
        edges = _rising(ctx, pin["clk"])
        en = is_on(pin["en"], n) if "en" in pin else np.ones(n, bool)
        rst = is_on(pin["rst"], n) if "rst" in pin else np.zeros(n, bool)
        load = is_on(pin["load"], n) if "load" in pin else np.zeros(n, bool)
        d = rows(pin["d"], n) if "d" in pin else None
        q = np.empty((n, w), np.uint8)
        for i, part in enumerate(ctx.parts):
            now = self._q(part, w)
            if edges[i]:
                if rst[i]:
                    now[:] = ZERO_
                elif load[i]:
                    now[:] = d[i]
                elif en[i]:
                    v = number(now)
                    step = -1 if part.props.get("down") else 1
                    now[:] = lanes(None if v is None else (v + step) % (1 << w), w)
            q[i] = now
        return out(q, w)

    def sv(self, props, ins, outs, name) -> list[str]:
        w = props.get("width", 1)
        pin = dict(zip(self.layout(props)["ins"], ins))
        count = f"{name}_q <= {name}_q {'-' if props.get('down') else '+'} 1'b1;"
        if "en" in pin:
            count = f"if ({pin['en']}) " + count
        steps = []
        if "rst" in pin:
            steps.append((pin["rst"], f"{name}_q <= '0;"))
        if "load" in pin:
            steps.append((pin["load"], f"{name}_q <= {pin['d']};"))
        body, kw = [], "if"
        for cond, then in steps:
            body.append(f"{kw} ({cond}) {then}")
            kw = "else if"
        body.append(("else " if steps else "") + count)
        return self._sv_state(props, ins, name, w, body) + [f"assign {outs[0]} = {name}_q;"]

    ins = ("clk",)
    outs = ("q",)


PARTS: tuple[PartType, ...] = (
    Mux(),
    Decoder(),
    Add(),
    Cmp(),
    Bitwise("BAND", "&"),
    Bitwise("BOR", "|"),
    Bitwise("BXOR", "^"),
    Bitwise("BNOT", "~"),
    Extend(),
    Reg(),
    Counter(),
)
