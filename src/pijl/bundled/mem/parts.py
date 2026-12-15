"""The Memory parts. No pyglet here, so headless pijl knows them too (ui.py is the
editor's side: the text on their bodies, the memory panel, file prompts).

    ROM   addr (abits) in, data (dbits) out. Reading is immediate: data follows addr on
          the same step. An address with an X or Z lane reads all X. Its words are
          props["data"] (memfile.encode); a ROM written in assembly also keeps its
          source in props["source"] (the panel assembles it; see pijl.asm).
    RAM   addr, din, we, clk in; dout out. On a rising edge of clk with we at 1 it
          stores din at addr (before reading, so dout shows the new word at once);
          dout always reads addr. Words written while din had X or Z lanes read back
          as X, as does every word with "Start unknown" on. props["data"] are the
          words it starts with (and goes back to on Reset); what it holds while
          running is its own (part.state), not the board's, until "Keep contents".

Both have their sizes as settings (address and data bits); changing them keeps the
contents, cut or padded with zeros.

The looks are meant to read from across the board: the ROM is a UV-erasable EPROM
(ceramic body, gold edge, a quartz window whose die glows while idle and goes dark
in a lit window while it's being read), the RAM a green memory stick whose eight
chips light up for the eighth of memory being touched.
"""

from __future__ import annotations

import time

import numpy as np

from pijl import memfile
from pijl.logic import Logic, X, codes, where
from pijl.logic import ints as _ints_of
from pijl.parts import Action, Look, Mark, Number, PartType, Toggle

from . import pla

CATEGORY = "MEMORY"
GLOW = 0.15  # seconds a chip / window stays lit after an access


class Mem:
    """What the parts share with the editor: `ui(action, parts)` runs the actions that
    need a window (show, import, export); headless there's none and they do nothing."""

    def __init__(self) -> None:
        self.ui = None


MEM = Mem()


def ints(level) -> tuple[np.ndarray, np.ndarray]:
    """(values, known) a part, for a pin of any width: a 1-lane pin's array is one
    value a part, which logic.ints would read as one bus."""
    c = codes(level)
    return _ints_of(Logic.of_codes(c.reshape(c.shape[0], -1)))


def word_out(words, known: np.ndarray, w: int) -> Logic:
    """An output pin's value: a word a part, all X where `known` is False (a 1-lane
    pin's array has no lanes axis)."""
    data = Logic.of_ints(np.array(words, np.uint64), w)
    if not known.all():
        data = where(known[:, None], data, X)
    return Logic.of_codes(codes(data)[:, 0]) if w == 1 else data


def _rising(ctx, key: str, level) -> list[bool]:
    """Per instance: did this 1-lane input go from not-1 to 1 since the last step? (A
    line seen for the first time counts as already high: power-on noise is no edge.)"""
    now = np.asarray(level.is1, bool).reshape(-1)
    out = []
    for part, high in zip(ctx.parts, now.tolist()):
        out.append(high and not part.state.get(key, True))
        part.state[key] = high
    return out


def size_of(props) -> int:
    return 1 << int(props.get("abits", 8))


def dbits_of(props) -> int:
    return int(props.get("dbits", 8))


def stored(part) -> np.ndarray:
    """The words props["data"] says, decoded once per change (cached in part.state)."""
    props = part.props
    key = (props.get("data", ""), size_of(props), dbits_of(props))
    got = part.state.get("decoded")
    if got is not None and got[:3] == key:  # (the same string: an identity check, mostly)
        return got[3]
    try:
        words = memfile.decode(key[0], key[1], key[2])
    except ValueError:
        words = np.zeros(key[1], np.uint64)
    part.state["decoded"] = (*key, words)
    return words


def _break_lines(part) -> dict[int, int]:
    """A ROM's breakpoints: address -> source line (cached per props["breaks"] list)."""
    breaks = part.props.get("breaks") or []
    got = part.state.get("breaks")
    if got is None or got[0] is not breaks:
        got = part.state["breaks"] = (breaks, {int(a): int(n) for n, a in breaks if a >= 0})
    return got[1]


def _note(part, address: int, wrote: bool = False, key: str = "addr") -> None:
    """Remember an access (to `key`'s port), for the face and the readout."""
    st = part.state
    if wrote or st.get(key) != address:
        hot = st.setdefault("hot", [0.0] * 8)
        hot[address * 8 // size_of(part.props)] = time.monotonic()
        st["touched"] = time.monotonic()
    st[key] = address
    if wrote:
        st["wrote"] = time.monotonic()


def _settings(abits: int = 8, dbits: int = 8) -> dict:
    return {
        "abits": Number(abits, 1, 16, unit="bits", label="Address bits",
                        hint="how many words: 2 to the power of this"),
        "dbits": Number(dbits, 1, 64, unit="bits", label="Data bits", hint="bits in a word"),
    }  # fmt: skip


# ---- ROM ----------------------------------------------------------------------------------

ROM_W, ROM_H = 160, 120
WX, WY = ROM_W / 2, 60.0  # the window's middle
# a DIP package's legs, along the top and bottom edges (drawn dark, never lit)
LEGS = tuple(Mark((x, y - 2.5), (x, y + 2.5), radius=2.5)
             for y in (7.0, ROM_H - 7.0) for x in range(22, ROM_W - 21, 13))  # fmt: skip


class Rom(PartType):
    """Read-only memory: data shows the word at addr. Its words are part of the board.
    "Show contents" opens the memory panel, where it can be written in assembly, with
    breakpoints on lines (props["breaks"]: [line, address] pairs; the run stops when
    the address read moves to one of them)."""

    kind = "ROM"
    ins = ("addr",)
    outs = ("data",)
    widths = {"addr": "abits", "data": "dbits"}
    category = CATEGORY
    props = {"data": "", "source": "", "breaks": []}
    settings = _settings()
    actions = {
        "show": Action("Show contents / program..."),
        "import": Action("Load from a file..."),
        "export": Action("Save to a file..."),
        "clear": Action("Erase", danger=True),
    }
    look = Look(
        body="MEM_ROM_BODY",
        swatch="MEM_ROM_BODY",
        size=(ROM_W, ROM_H),
        titled=False,
        face=(
            Mark((WX - 16, WY), (WX + 16, WY), radius=19.0),  # the quartz window
            Mark((WX - 6, WY), (WX + 6, WY), radius=7.0),  # the die under it
        ) + LEGS,
        face_colors=("MEM_ROM_OFF", "MEM_ROM_ON"),
    )

    def eval(self, ctx, addr):
        values, known = ints(addr)
        words = []
        for part, a, k in zip(ctx.parts, values.tolist(), known.tolist()):
            if not k:
                part.state["addr"] = None
                words.append(0)
                continue
            words.append(int(stored(part)[a]))
            before = part.state.get("addr", -1)
            _note(part, a)
            if before != a and before is not None and before >= 0:
                line = _break_lines(part).get(a)
                if line is not None:
                    part.stop(f"line {line}, address {a:#x}")
        return word_out(words, known, dbits_of(ctx.parts[0].props))

    def face(self, ctx, addr):
        now = time.monotonic()
        busy = np.array([now - p.state.get("touched", 0.0) < GLOW for p in ctx.parts])
        legs = (False,) * len(LEGS)
        return (busy, ~busy) + legs  # (a lit window shows the die dark; idle, the die glows)

    def action(self, ctx, name) -> None:
        if name == "clear":
            for part in ctx.parts:
                part.props["data"] = ""
                part.props["source"] = ""
        elif MEM.ui is not None:
            MEM.ui(name, list(ctx.parts))

    def sv(self, props, ins, outs, name) -> list[str]:
        n, w = size_of(props), dbits_of(props)
        return [f"logic [{w - 1}:0] {name} [0:{n - 1}];",
                *_sv_init(name, _decoded(props), w),
                f"assign {outs[0]} = {name}[{ins[0]}];"]  # fmt: skip


# ---- RAM ----------------------------------------------------------------------------------

RAM_W, RAM_H = 200, 120
DP_H = 160  # (a DPRAM: seven inputs down its left side)


def _chips(height: float, rows: tuple[float, float], radius: float) -> tuple:
    """A memory stick's eight chips, 4 by 2, each an eighth of the address space."""
    return tuple(Mark((x - 7, y), (x + 7, y), radius=radius)
                 for y in rows for x in (40.0, 80.0, 120.0, 160.0))  # fmt: skip


# a memory stick's contact fingers along the bottom, with the key notch in the middle
FINGERS = tuple(Mark((x, 9.0), (x, 15.0), radius=3.0)
                for x in range(26, RAM_W - 25, 11) if abs(x - RAM_W / 2) > 8)  # fmt: skip


class Ram(PartType):
    """Read / write memory: a rising edge of clk with we at 1 stores din at addr; dout
    reads addr. It starts with the words it was given (props), and keeps what it's
    written while it runs."""

    kind = "RAM"
    ports = 1  # read / write ports: addr, din, we each (then clk); a dout each
    ins = ("addr", "din", "we", "clk")
    outs = ("dout",)
    widths = {"addr": "abits", "din": "dbits", "dout": "dbits"}
    category = CATEGORY
    props = {"data": ""}
    settings = {
        **_settings(),
        "unknown": Toggle(False, label="Start unknown",
                          hint="every word reads X until it's written"),
    }  # fmt: skip
    actions = {
        "show": Action("Show contents..."),
        "import": Action("Load starting contents from a file..."),
        "export": Action("Save contents to a file..."),
        "keep": Action("Keep these contents (start with them)"),
        "reset": Action("Reset to its starting contents"),
        "clear": Action("Clear", danger=True),
    }
    look = Look(
        body="MEM_RAM_BODY",
        swatch="MEM_RAM_BODY",
        size=(RAM_W, RAM_H),
        titled=False,
        face=_chips(RAM_H, (76.0, 48.0), 10.0) + FINGERS,
        face_colors=("MEM_RAM_OFF", "MEM_RAM_ON"),
    )

    def open(self, part) -> None:
        self._reset(part)

    @staticmethod
    def _reset(part) -> None:
        part.state["mem"] = stored(part).copy()
        part.state["known"] = np.full(size_of(part.props), not part.props.get("unknown", False))
        part.state["from"] = part.state["decoded"][:3]

    @staticmethod
    def _memory(part) -> tuple[np.ndarray, np.ndarray]:
        """Its words now. Resized with its settings; started again if props["data"]
        changed (an import, an undo)."""
        st, props = part.state, part.props
        n = size_of(props)
        if "mem" not in st or st.get("from", (None,))[0] != props.get("data", ""):
            Ram._reset(part)
        elif len(st["mem"]) != n:
            mem, known = np.zeros(n, np.uint64), np.ones(n, bool)
            k = min(n, len(st["mem"]))
            mem[:k], known[:k] = st["mem"][:k], st["known"][:k]
            st["mem"], st["known"] = mem & memfile.mask(dbits_of(props)), known
        return st["mem"], st["known"]

    def eval(self, ctx, *ins):
        edges = _rising(ctx, "clk_was", ins[-1])
        ports = []
        for k in range(self.ports):
            addr, din, we = ins[3 * k : 3 * k + 3]
            ports.append((*ints(addr), *ints(din), np.asarray(we.is1, bool).reshape(-1)))
        w = dbits_of(ctx.parts[0].props)
        m = memfile.mask(w)
        out = [([], []) for _ in range(self.ports)]
        for i, part in enumerate(ctx.parts):
            mem, known = self._memory(part)
            if edges[i]:  # (writes first, in port order: the last port wins a clash)
                for k, (av, ak, dv, dk, writing) in enumerate(ports):
                    if writing[i] and ak[i]:
                        a = int(av[i])
                        mem[a] = dv[i] & m
                        known[a] = bool(dk[i])
                        _note(part, a, wrote=True, key=_ADDR[k])
            for k, (av, ak, _dv, _dk, _w) in enumerate(ports):
                words, oks = out[k]
                if not ak[i]:
                    part.state[_ADDR[k]] = None
                    words.append(0)
                    oks.append(False)
                    continue
                a = int(av[i])
                _note(part, a, key=_ADDR[k])
                words.append(int(mem[a]))
                oks.append(bool(known[a]))
        results = [word_out(words, np.array(oks, bool), w) for words, oks in out]
        return results[0] if len(results) == 1 else tuple(results)

    def changed(self, ctx, key, old) -> None:
        if key == "unknown":  # (as if it had just started)
            for part in ctx.parts:
                self._reset(part)

    def face(self, ctx, *ins):
        now = time.monotonic()
        chips = [[now - t < GLOW for t in p.state.get("hot", (0.0,) * 8)] for p in ctx.parts]
        return tuple(np.array(c, bool) for c in zip(*chips)) + (False,) * len(FINGERS)

    def action(self, ctx, name) -> None:
        if name == "reset":
            for part in ctx.parts:
                self._reset(part)
        elif name == "keep":
            for part in ctx.parts:
                mem, _ = self._memory(part)
                part.props["data"] = memfile.encode(mem, dbits_of(part.props))
                self._reset(part)
        elif name == "clear":
            for part in ctx.parts:
                part.props["data"] = ""
                self._reset(part)
                part.state["mem"][:] = 0
        elif MEM.ui is not None:
            MEM.ui(name, list(ctx.parts))

    def sv(self, props, ins, outs, name) -> list[str]:
        n, w = size_of(props), dbits_of(props)
        lines = [f"logic [{w - 1}:0] {name} [0:{n - 1}];"]
        if props.get("unknown"):
            lines[0] += "  // starts unknown: every word x until it's written"
        else:
            lines += _sv_init(name, _decoded(props), w)
        clk = ins[-1]
        if clk == "1'bz":
            lines.append("// clk isn't connected: it's never written")
        else:
            lines.append(f"always_ff @(posedge {clk}) begin" + ("  // the last port wins a clash"
                                                                if self.ports > 1 else ""))  # fmt: skip
            for k in range(self.ports):
                addr, din, we = ins[3 * k : 3 * k + 3]
                lines.append(f"  if ({we}) {name}[{addr}] <= {din};")
            lines.append("end")
        for k in range(self.ports):
            lines.append(f"assign {outs[k]} = {name}[{ins[3 * k]}];")
        return lines


class DualRam(Ram):
    """Dual-port memory, one clock: ports a and b each have their own addr, din, we
    and dout, and both can read and write on the same edge (if they write the same
    address, b's word is the one kept). Two readers of one memory: a register file,
    video memory a display reads while a CPU writes, a FIFO."""

    kind = "DPRAM"
    ports = 2
    ins = ("addr_a", "din_a", "we_a", "addr_b", "din_b", "we_b", "clk")
    outs = ("dout_a", "dout_b")
    widths = {"addr_a": "abits", "din_a": "dbits", "dout_a": "dbits",
              "addr_b": "abits", "din_b": "dbits", "dout_b": "dbits"}  # fmt: skip
    look = Look(
        body="MEM_DPRAM_BODY",
        swatch="MEM_DPRAM_BODY",
        size=(RAM_W, DP_H),
        titled=False,
        face=_chips(DP_H, (94.0, 56.0), 13.0) + FINGERS,
        face_colors=("MEM_RAM_OFF", "MEM_DPRAM_ON"),
    )


_ADDR = ("addr", "addr_b")  # (part.state keys: the address each port reads)


# ---- register file ------------------------------------------------------------------------

RF_W, RF_H = 220, 240  # (room for the most pins: 2 write ports, 4 reads and clk)
RF_COLS, RF_ROWS = 4, 4
RF_CELLS = tuple((50.0 + 40.0 * (i % RF_COLS), 166.0 - 40.0 * (i // RF_COLS))
                 for i in range(RF_COLS * RF_ROWS))  # fmt: skip


def rf_ports(props) -> tuple[int, int]:
    """(read ports, write ports)."""
    return int(props.get("reads", 2)), int(props.get("writes", 1))


def rf_pins(reads: int, writes: int) -> tuple[tuple[str, ...], tuple[str, ...]]:
    w = [("wa", "wd", "we")] if writes == 1 else [(f"wa{k}", f"wd{k}", f"we{k}") for k in range(writes)]
    ins = tuple(n for port in w for n in port) + tuple(f"ra{k}" for k in range(reads)) + ("clk",)
    return ins, tuple(f"rd{k}" for k in range(reads))


class RegFile(Ram):
    """A CPU's registers: up to 4 read ports that read at once (rdN shows register
    raN, on the same step) and 1 or 2 write ports that write on a rising edge of clk
    (wd into register wa while we is 1; with two, the second wins a clash). With
    "r0 is always 0" on, register 0 reads 0 and writes to it are dropped (RISC-V's
    x0, MIPS's $zero). Its body shows the first 16 registers' values."""

    kind = "REGFILE"
    ins, outs = rf_pins(2, 1)
    widths = {}
    props = {"data": ""}
    settings = {
        "abits": Number(4, 1, 6, unit="bits", label="Register bits",
                        hint="how many registers: 2 to the power of this"),
        "dbits": Number(8, 1, 64, unit="bits", label="Data bits", hint="bits in a register"),
        "reads": Number(2, 1, 4, label="Read ports"),
        "writes": Number(1, 1, 2, label="Write ports"),
        "zero": Toggle(False, label="r0 is always 0"),
    }  # fmt: skip
    actions = {
        "show": Action("Show contents..."),
        "import": Action("Load starting contents from a file..."),
        "export": Action("Save contents to a file..."),
        "keep": Action("Keep these contents (start with them)"),
        "reset": Action("Reset to its starting contents"),
        "clear": Action("Clear", danger=True),
    }
    look = Look(
        body="MEM_RF_BODY",
        swatch="MEM_RF_BODY",
        size=(RF_W, RF_H),
        titled=False,
        face=tuple(Mark((x - 5, y), (x + 5, y), radius=12.0) for x, y in RF_CELLS),
        face_colors=("MEM_RF_OFF", "MEM_RF_ON"),
    )

    def layout(self, props):
        ins, outs = rf_pins(*rf_ports(props))
        ab, db = int(props.get("abits", 4)), int(props.get("dbits", 8))
        widths = {n: (ab if n[:2] in ("wa", "ra") else db if n[:2] in ("wd", "rd") else 1)
                  for n in ins + outs}  # fmt: skip
        return {"ins": ins, "outs": outs, "widths": widths}

    @staticmethod
    def _reset(part) -> None:
        Ram._reset(part)
        if part.props.get("zero"):
            part.state["mem"][0] = 0

    def changed(self, ctx, key, old) -> None:
        if key == "zero":
            for part in ctx.parts:
                self._reset(part)

    def eval(self, ctx, *ins):
        props = ctx.parts[0].props
        reads, writes = rf_ports(props)
        edges = _rising(ctx, "clk_was", ins[-1])
        wports = []
        for k in range(writes):
            wa, wd, we = ins[3 * k : 3 * k + 3]
            wports.append((*ints(wa), *ints(wd), np.asarray(we.is1, bool).reshape(-1)))
        raddrs = [ints(a) for a in ins[3 * writes : 3 * writes + reads]]
        w = dbits_of(props)
        m = memfile.mask(w)
        out = [([], []) for _ in range(reads)]
        for i, part in enumerate(ctx.parts):
            mem, known = Ram._memory(part)
            zero = bool(part.props.get("zero"))
            hot = part.state.setdefault("cells", [0.0] * len(RF_CELLS))
            if edges[i]:
                for av, ak, dv, dk, writing in wports:
                    if writing[i] and ak[i] and not (zero and av[i] == 0):
                        a = int(av[i])
                        mem[a], known[a] = dv[i] & m, bool(dk[i])
                        _note(part, a, wrote=True)
                        hot[a % len(hot)] = time.monotonic()
            for k, (av, ak) in enumerate(raddrs):
                words, oks = out[k]
                if not ak[i]:
                    words.append(0)
                    oks.append(False)
                    continue
                a = int(av[i])
                if k == 0:
                    _note(part, a)
                words.append(0 if zero and a == 0 else int(mem[a]))
                oks.append(True if zero and a == 0 else bool(known[a]))
        results = [word_out(words, np.array(oks, bool), w) for words, oks in out]
        return results[0] if len(results) == 1 else tuple(results)

    def face(self, ctx, *ins):
        now = time.monotonic()
        cells = [[now - t < GLOW for t in p.state.get("cells", (0.0,) * len(RF_CELLS))]
                 for p in ctx.parts]  # fmt: skip
        return tuple(np.array(c, bool) for c in zip(*cells))

    def sv(self, props, ins, outs, name) -> list[str]:
        n, w = size_of(props), dbits_of(props)
        reads, writes = rf_ports(props)
        zero = bool(props.get("zero"))
        words = _decoded(props)
        if zero:
            words[0] = 0
        lines = [f"logic [{w - 1}:0] {name} [0:{n - 1}];" + ("  // r0 stays 0" if zero else ""),
                 *_sv_init(name, words, w)]  # fmt: skip
        clk = ins[-1]
        if clk == "1'bz":
            lines.append("// clk isn't connected: it's never written")
        else:
            lines.append(f"always_ff @(posedge {clk}) begin"
                         + ("  // the second port wins a clash" if writes > 1 else ""))  # fmt: skip
            for k in range(writes):
                wa, wd, we = ins[3 * k : 3 * k + 3]
                cond = f"{we} && {wa} != 0" if zero else we
                lines.append(f"  if ({cond}) {name}[{wa}] <= {wd};")
            lines.append("end")
        for k in range(reads):
            lines.append(f"assign {outs[k]} = {name}[{ins[3 * writes + k]}];")
        return lines


# ---- PLA ----------------------------------------------------------------------------------

PLA_W, PLA_H = 160, 120
PLA_LAMPS = tuple((26.0 + 15.4 * (i % 8), 68.0 - 16.0 * (i // 8)) for i in range(16))
ZERO_C, ONE_C, X_C = 1, 2, 3  # (the engine's codes: see pijl.logic)


def planes_of(part) -> pla.Planes:
    """A PLA's planes, from props["planes"] (cached in part.state per text and size)."""
    props = part.props
    key = (props.get("planes", ""), int(props.get("ibits", 8)), int(props.get("obits", 8)))
    got = part.state.get("planes")
    if got is None or got[0] != key:
        p = pla.parse(*key)
        arrays = _plane_arrays(p)
        got = part.state["planes"] = (key, p, arrays)
    return got[1]


def _plane_arrays(p: pla.Planes) -> tuple[np.ndarray, ...]:
    """(care, want, drive) as bool arrays, (terms, lanes): lane b is bit b."""
    def bits(masks, n):
        return np.array([[m >> b & 1 for b in range(n)] for m in masks], bool).reshape(-1, n)

    return bits(p.care, p.ibits), bits(p.want, p.ibits), bits(p.drive, p.obits)


def pla_terms(part, c: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For one instance's input lane codes: (terms at 1, terms at X), bool a term."""
    planes_of(part)
    care, want, _drive = part.state["planes"][2]
    is1, is0 = c == ONE_C, c == ZERO_C
    unknown = ~(is1 | is0)
    miss = (care & ((want & is0) | (~want & is1))).any(axis=1)
    vague = (care & unknown).any(axis=1)
    return ~miss & ~vague, ~miss & vague


class Pla(PartType):
    """Programmable logic array: in, out; out follows in on the same step. Its table
    (props["planes"], espresso .pla text, see pla.py) is product terms over in (the
    AND plane), each driving some outputs (the OR plane): an output is 1 when any of
    its terms is. A table that doesn't read drives every output X. "Show table" edits
    it in the memory panel, with the terms that are 1 marked."""

    kind = "PLA"
    ins = ("in",)
    outs = ("out",)
    widths = {"in": "ibits", "out": "obits"}
    category = CATEGORY
    props = {"planes": "", "source": ""}
    settings = {
        "ibits": Number(8, 1, 32, unit="bits", label="Input bits"),
        "obits": Number(8, 1, 64, unit="bits", label="Output bits"),
    }  # fmt: skip
    actions = {
        "show": Action("Show table..."),
        "import": Action("Load from a .pla file..."),
        "export": Action("Save to a .pla file..."),
        "clear": Action("Erase", danger=True),
    }
    look = Look(
        body="MEM_PLA_BODY",
        swatch="MEM_PLA_BODY",
        size=(PLA_W, PLA_H),
        titled=False,
        face=tuple(Mark((x, y), (x, y), radius=4.5) for x, y in PLA_LAMPS) + LEGS,
        face_colors=("MEM_PLA_OFF", "MEM_PLA_ON"),
    )

    def eval(self, ctx, din):
        n = len(ctx.parts)
        obits = int(ctx.parts[0].props.get("obits", 8))
        c = np.asarray(codes(din)).reshape(n, -1)
        out = np.full((n, obits), ZERO_C, np.uint8)
        for i, part in enumerate(ctx.parts):
            p = planes_of(part)
            if not p.ok:
                out[i] = X_C
                part.state["fired"] = ()
                continue
            on, vague = pla_terms(part, c[i])
            drive = part.state["planes"][2][2]
            o1, ox = drive[on].any(axis=0), drive[vague].any(axis=0)
            out[i] = np.where(o1, ONE_C, np.where(ox, X_C, ZERO_C))
            fired = tuple(np.flatnonzero(on).tolist())
            if fired != part.state.get("fired"):
                part.state["fired"] = fired
                if fired:
                    part.state["touched"] = time.monotonic()
        return Logic.of_codes(out if obits > 1 else out[:, 0])

    def face(self, ctx, din):
        n = len(ctx.parts)
        lamps = np.zeros((n, len(PLA_LAMPS)), bool)
        for i, part in enumerate(ctx.parts):
            for t in part.state.get("fired", ()):
                lamps[i, t % len(PLA_LAMPS)] = True
        return tuple(lamps.T) + (False,) * len(LEGS)

    def action(self, ctx, name) -> None:
        if name == "clear":
            for part in ctx.parts:
                part.props["planes"] = ""
                part.props["source"] = ""
        elif MEM.ui is not None:
            MEM.ui(name, list(ctx.parts))

    def sv(self, props, ins, outs, name) -> list[str]:
        p = pla.parse(props.get("planes", ""), int(props.get("ibits", 8)), int(props.get("obits", 8)))
        if not p.ok:
            line, msg = p.errors[0]
            return [f"// this PLA's table doesn't read ({f'line {line}: ' if line else ''}{msg})",
                    f"assign {outs[0]} = 'x;"]  # fmt: skip
        return pla.sv(p, ins[0], outs[0], name)


def _decoded(props) -> np.ndarray:
    try:
        return memfile.decode(props.get("data", ""), size_of(props), dbits_of(props))
    except ValueError:
        return np.zeros(size_of(props), np.uint64)


def _sv_init(name: str, words: np.ndarray, w: int) -> list[str]:
    """An initial block giving a memory its words (zeros, then the ones that aren't)."""
    lines = ["initial begin", f"  for (int i = 0; i < {len(words)}; i++) {name}[i] = '0;"]
    lines += [f"  {name}[{a}] = {w}'h{int(words[a]):x};" for a in np.flatnonzero(words).tolist()]
    lines.append("end")
    return lines


def words_of(part) -> tuple[np.ndarray, np.ndarray | None]:
    """What a memory part holds right now: (words, known or None)."""
    if isinstance(part.type, Ram):
        mem, known = Ram._memory(part)
        return mem, known
    return stored(part), None


PARTS: tuple[PartType, ...] = (Rom(), Ram(), DualRam(), RegFile(), Pla())
