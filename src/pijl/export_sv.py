"""SystemVerilog export: one SV `module` per macro, purely structural (no pyglet).

    pijl export-sv <project/macro> -o out.sv      (see cli.py)

Every macro becomes a module whose ports are its IN / OUT ports, in pin order
(inputs top to bottom, then outputs). A placed macro becomes an instance of its
module, so the hierarchy is kept; the gates are zero-delay continuous assigns.
Nothing here changes the save format or the engine: the exporter only reads a
Snapshot and the catalog's part types.

The mapping, and what it cannot keep (pull strengths, combinational loops that
never settle), is written down in docs/sv-export.md.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .parts.contract import layout_of
from .snapshot import MACRO

if TYPE_CHECKING:
    from .engine import Engine
    from .macros import MacroType

# --- module / port names ----------------------------------------------------

RESERVED = frozenset(
    """
    alias always always_comb always_ff always_latch and assert assign assume automatic
    before begin bind bins binsof bit break buf bufif0 bufif1 byte case casex casez cell
    chandle checker class clocking cmos config const constraint context continue cover
    covergroup coverpoint cross deassign default defparam design disable dist do edge else
    end endcase endchecker endclass endclocking endconfig endfunction endgenerate endgroup
    endinterface endmodule endpackage endprimitive endprogram endproperty endspecify
    endsequence endtable endtask enum event eventually expect export extends extern final
    first_match for force foreach forever fork forkjoin function generate genvar global
    highz0 highz1 if iff ifnone ignore_bins illegal_bins implements implies import incdir
    include initial inout input inside instance int integer interconnect interface intersect
    join join_any join_none large let liblist library local localparam logic longint
    macromodule matches medium modport module nand negedge nettype new nexttime nmos nor
    noshowcancelled not notif0 notif1 null or output package packed parameter pmos posedge
    primitive priority program property protected pull0 pull1 pulldown pullup
    pulsestyle_ondetect pulsestyle_onevent pure rand randc randcase randsequence rcmos real
    realtime ref reg reject_on release repeat restrict return rnmos rpmos rtran rtranif0
    rtranif1 s_always s_eventually s_nexttime s_until s_until_with scalared sequence shortint
    shortreal showcancelled signed small soft solve specify specparam static string strong
    strong0 strong1 struct super supply0 supply1 sync_accept_on sync_reject_on table tagged
    task this throughout time timeprecision timeunit tran tranif0 tranif1 tri tri0 tri1 triand
    trior trireg type typedef union unique unique0 unsigned until until_with untyped use uwire
    var vectored virtual void wait wait_order wand weak weak0 weak1 while wildcard wire with
    within wor xnor xor
    """.split()
)

#: kinds the exporter maps to SV; anything else is "unsupported" (see docs).
SUPPORTED = frozenset(
    """
    IN OUT AND NAND OR XOR NOT BUF TRI CLK PULLUP PULLDOWN SPLIT
    """.split()
)


def sanitize(name: str, prefix: str = "m_") -> str:
    """An SV-safe identifier: lowercase, [^a-z0-9_] -> `_`, repeats collapsed."""
    s = re.sub(r"[^a-z0-9_]+", "_", (name or "").lower())
    s = re.sub(r"_+", "_", s).strip("_")
    if not s:
        s = "unnamed"
    if not s[0].isalpha() or s[0] == "_":
        s = prefix + s
    if s in RESERVED:
        s += "_"
    return s


class _Names:
    """Hands out unique names, appending `_2`, `_3`, ... on collisions."""

    def __init__(self) -> None:
        self.used: set[str] = set()

    def take(self, base: str) -> str:
        name = base
        n = 1
        while name in self.used:
            n += 1
            name = f"{base}_{n}"
        self.used.add(name)
        return name


def _port_name(label: str, number: str, side: str, names: _Names) -> str:
    """A port's name: its sanitized label, else its numbered name (in1, out2, ...)."""
    text = (label or "").strip()
    if not text or text.isdigit():
        base = sanitize(f"{side}{number}", "p_")
    else:
        base = sanitize(text, "p_")
    return names.take(base)


# --- nets ---------------------------------------------------------------------


class _Nets:
    """Union-find over pin lanes and wire lanes: one root per net."""

    def __init__(self) -> None:
        self.parent: dict[Any, Any] = {}

    def add(self, a: Any) -> None:
        self.parent.setdefault(a, a)

    def find(self, a: Any) -> Any:
        root = a
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[a] != root:
            self.parent[a], a = root, self.parent[a]
        return root

    def union(self, a: Any, b: Any) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[ra] = rb


def _pin(part: int, is_input: bool, index: int, lane: int) -> tuple:
    return ("p", part, is_input, index, lane)


def _wire(uid: int, lane: int) -> tuple:
    return ("w", uid, lane)


class _Shape:
    """A body's parts with their real pin widths (from the part types)."""

    def __init__(self, body, catalog) -> None:
        self.body = body
        self.types: dict[int, Any] = {}
        self.layouts: dict[int, Any] = {}  # uid -> the Layout the engine reads pins from
        self.widths: dict[int, tuple[int, ...]] = {}  # uid -> (ins widths + outs widths)
        self.kinds: dict[int, str] = {}
        for uid, data in body.parts.items():
            kind = data[0]
            self.kinds[uid] = kind
            try:
                t = catalog.get(kind)
            except KeyError:
                continue
            self.types[uid] = t
            try:
                lay = layout_of(t, data[4])
            except (ValueError, KeyError, TypeError):
                lay = None
            if lay is None:
                continue
            self.layouts[uid] = lay
            self.widths[uid] = tuple(lay.widths)

    def type_of(self, uid: int):
        return self.types.get(uid)

    def n_in(self, uid: int) -> int:
        lay = self.layouts.get(uid)
        if lay is not None:
            return len(lay.ins)
        t = self.types.get(uid)
        return len(t.ins) if t is not None else 0

    def n_out(self, uid: int) -> int:
        t = self.types.get(uid)
        return len(t.outs) if t is not None else 0

    def width(self, uid: int, is_input: bool, index: int) -> int:
        widths = self.widths.get(uid)
        if not widths:
            return 1
        at = index if is_input else self.n_in(uid) + index
        return widths[at] if 0 <= at < len(widths) else 1


def _junction_end(ref) -> tuple | None:
    """The ("w", uid) a wire end attaches to, if it is a junction / branch."""
    if isinstance(ref, tuple) and ref and ref[0] == "w":
        return ref
    return None


def _build_nets(shape: _Shape) -> _Nets:
    body = shape.body
    nets = _Nets()
    for uid, data in body.parts.items():
        for i in range(shape.n_in(uid)):
            for lane in range(shape.width(uid, True, i)):
                nets.add(_pin(uid, True, i, lane))
        for i in range(shape.n_out(uid)):
            for lane in range(shape.width(uid, False, i)):
                nets.add(_pin(uid, False, i, lane))

    # SPLIT: each bus lane is one net straight through to a fan lane (no gate).
    for uid, kind in shape.kinds.items():
        if kind != "SPLIT" or uid not in shape.types:
            continue
        t = shape.types[uid]
        n_in, n_out = len(t.ins), len(t.outs)
        if n_in == 1 and n_out >= 1:  # bus in, fans out
            _split_through(nets, uid, True, n_out, shape)
        elif n_out == 1 and n_in >= 1:  # fans in, bus out (flipped)
            _split_through(nets, uid, False, n_in, shape)

    # joins: pins a part joins are ONE net straight through it (PartType.joins), never a
    # gate. An inline PULLUP/PULLDOWN joins `in` and `out`, so its weak drive and a strong
    # driver land on the same net -- exactly as the engine resolves it.
    for uid in sorted(shape.layouts):
        _join_pins(nets, shape, uid)

    for uid, data in body.wires.items():
        src, dst = data[0], data[1]
        width = body.wire_widths.get(uid, 1) or 1
        width = max(width, _end_width(shape, src), _end_width(shape, dst), 1)
        for lane in range(width):
            nets.add(_wire(uid, lane))
        for ref in (src, dst):
            for lane in range(width):
                _join_end(nets, shape, uid, lane, ref)
    return nets


def _end_width(shape: _Shape, ref) -> int:
    if isinstance(ref, tuple) and ref and ref[0] == "p" and len(ref) >= 4:
        return shape.width(ref[1], bool(ref[2]), int(ref[3]))
    return 1


def _join_end(nets: _Nets, shape: _Shape, uid: int, lane: int, ref) -> None:
    """Join lane `lane` of wire `uid` to whatever its end attaches to."""
    junction = _junction_end(ref)
    if junction is not None:
        other = junction[1]
        if other != uid:  # a free end (the wire's own uid) attaches to nothing
            other_width = shape.body.wire_widths.get(other, 1) or 1
            nets.add(_wire(other, min(lane, other_width - 1)))
            nets.union(_wire(uid, lane), _wire(other, min(lane, other_width - 1)))
        return
    if not isinstance(ref, tuple) or not ref or ref[0] != "p" or len(ref) < 4:
        return
    part, is_input, index = int(ref[1]), bool(ref[2]), int(ref[3])
    if part not in shape.types:
        return
    width = shape.width(part, is_input, index)
    nets.union(_wire(uid, lane), _pin(part, is_input, index, min(lane, width - 1)))


def _pin_at(shape: _Shape, uid: int, k: int, lane: int) -> tuple:
    """The pin node for pin `k` (ins, then outs) of `uid`, lane `lane`."""
    is_input = k < shape.n_in(uid)
    return _pin(uid, is_input, k if is_input else k - shape.n_in(uid), lane)


def _join_pins(nets: _Nets, shape: _Shape, uid: int) -> None:
    """Union the lanes of every joined pin group of `uid` (one net, no gate)."""
    for group in shape.layouts[uid].joins:
        k0, first0, _ = group[0]
        for k, first, lanes in group[1:]:
            for i in range(lanes):
                a = _pin_at(shape, uid, k0, first0 + i)
                b = _pin_at(shape, uid, k, first + i)
                nets.add(a)
                nets.add(b)
                nets.union(a, b)


def _split_through(nets: _Nets, uid: int, bus_in: bool, fans: int, shape: _Shape) -> None:
    """SPLIT lanes run straight through: bus lane k joins fan lane j."""
    bus_pin = 0 if bus_in else 0  # (one pin on the bus side)
    bus_width = shape.width(uid, bus_in, bus_pin)
    total = 0
    for fan in range(fans):
        size = shape.width(uid, not bus_in, fan)
        for j in range(size):
            k = total + j
            if k >= bus_width:
                return
            if bus_in:
                nets.union(_pin(uid, True, 0, k), _pin(uid, False, fan, j))
            else:
                nets.union(_pin(uid, True, fan, j), _pin(uid, False, 0, k))
        total += size


# --- one module -----------------------------------------------------------------


def _clock_uids(shape: _Shape) -> list[int]:
    return sorted(uid for uid, kind in shape.kinds.items() if kind == "CLK")


def _needs_clock(engine: "Engine", macro: "MacroType", seen: set[str] | None = None) -> bool:
    """True if `macro` has a CLK part itself, or a sub-macro that does.

    Every CLK part in pijl ticks on one global circuit tick, so one `clk` port per
    module that needs a clock is enough (and instances pass their own `clk` down).
    """
    seen = set() if seen is None else seen
    if macro.name in seen:
        return False
    seen.add(macro.name)
    for data in macro.body.parts.values():
        kind = data[0]
        if kind == "CLK":
            return True
        if kind.startswith(MACRO):
            try:
                sub = engine.catalog.get(kind)
            except (KeyError, OSError, ValueError):
                continue
            if _needs_clock(engine, sub, seen):
                return True
    return False


def _clk_port(names: _Names) -> str:
    """The module's single clock port (`clk`, or `clk_2` if a pin is labelled `clk`)."""
    return names.take("clk")


def _decl(port: str, direction: str, width: int) -> str:
    rng = "" if width <= 1 else f" [{width - 1}:0]"
    return f"  {direction} logic{rng} {port}"


def _module(engine: "Engine", macro: "MacroType", names: dict[str, str],
            origins: dict[int, int] | None = None) -> list[str]:
    """The SV lines for one macro's module. `origins`, if given, gets {index in the
    returned list: part uid} for the entries each part becomes."""
    body = macro.body
    shape = _Shape(body, engine.catalog)
    nets = _build_nets(shape)
    clk_uids = _clock_uids(shape)
    has_clk = _needs_clock(engine, macro)

    # port names, in the pinned order: inputs top->bottom, the clock, then outputs
    in_names: list[str] = []
    seen = _Names()
    for i, label in enumerate(macro.ins):
        in_names.append(_port_name(label, str(i + 1), "in", seen))
    clk_name = _clk_port(seen) if has_clk else ""
    out_names: list[str] = []
    for i, label in enumerate(macro.outs):
        out_names.append(_port_name(label, str(i + 1), "out", seen))

    in_of_uid = dict(zip(macro.in_ids, in_names))
    out_of_uid = dict(zip(macro.out_ids, out_names))

    # Every net a part drives gets a wire name (deterministic: parts by uid, pins in
    # order). The names are drawn from the same registry as the ports so a pin labelled
    # like a generated net cannot collide with it (`wire w1;` next to `input logic w1`).
    wires: dict[Any, str] = {}
    net_names = _Names()
    net_names.used = seen.used  # one namespace: ports and nets

    def name_net(node) -> str:
        root = nets.find(node)
        name = wires.get(root)
        if name is None:
            name = wires[root] = net_names.take(f"w{len(wires) + 1}")
        return name

    def expr(node) -> str:
        return wires.get(nets.find(node), "1'bz")

    drivers: list[tuple[int, bool, int, int]] = []  # uid, is_input, index, lane
    for uid in sorted(body.parts):
        kind = shape.kinds[uid]
        for i in range(shape.n_out(uid)):
            for lane in range(shape.width(uid, False, i)):
                if kind == "SPLIT" or kind == "OUT":
                    continue
                drivers.append((uid, False, i, lane))
    for uid, _is_input, index, lane in drivers:
        name_net(_pin(uid, _is_input, index, lane))

    lines: list[str] = []
    lines.append(f"module {names[macro.name]} (")
    ports: list[str] = []
    for i, label in enumerate(macro.ins):
        ports.append(_decl(in_of_uid[macro.in_ids[i]], "input", macro._widths[i]))
    if has_clk:
        ports.append(_decl(clk_name, "input", 1))
    for i, label in enumerate(macro.outs):
        ports.append(_decl(out_of_uid[macro.out_ids[i]], "output", macro._widths[len(macro.ins) + i]))
    lines.append(",\n".join(ports))
    lines.append(");")
    for root, name in wires.items():
        lines.append(f"  wire {name};")
    lines.append("")

    gate_ops = {
        "AND": lambda a, b: f"{a} & {b}",
        "NAND": lambda a, b: f"~({a} & {b})",
        "OR": lambda a, b: f"{a} | {b}",
        "XOR": lambda a, b: f"{a} ^ {b}",
        "NOT": lambda a: f"~{a}",
        "BUF": lambda a: f"{a} & 1'b1",
    }

    _mark, _uid = -1, -1  # where the part before this one started, and which it was
    for uid in sorted(body.parts):
        if origins is not None and _mark >= 0:
            # (the lines the previous part made: everything since it started)
            for k in range(_mark, len(lines)):
                origins[k] = _uid
        _mark, _uid = len(lines), uid
        kind = shape.kinds[uid]
        label = body.parts[uid][1]
        where = f"  // {kind} u{uid}" + (f" ({label})" if label and kind in ("IN", "OUT") else "")
        if kind == "IN" and uid in in_of_uid:
            name = in_of_uid[uid]
            width = shape.width(uid, False, 0)
            for lane in range(width):
                target = expr(_pin(uid, False, 0, lane))
                net = name if width <= 1 else f"{name}[{lane}]"
                lines.append(f"  assign {target} = {net};")
            continue
        if kind == "OUT" and uid in out_of_uid:
            name = out_of_uid[uid]
            width = shape.width(uid, True, 0)
            for lane in range(width):
                net = name if width <= 1 else f"{name}[{lane}]"
                lines.append(f"  assign {net} = {expr(_pin(uid, True, 0, lane))};")
            continue
        if kind == "CLK":
            # every CLK part ticks on the circuit's one global tick: one clk port.
            for lane in range(shape.width(uid, False, 0)):
                lines.append(f"  assign {expr(_pin(uid, False, 0, lane))} = {clk_name};")
            continue
        lay = shape.layouts.get(uid)
        if lay is not None and lay.pull is not None:
            # a part that pulls its joined nets (a SPLIT's Pull): one weak pull per net
            prim = "pullup" if lay.pull == "up" else "pulldown"
            for group in lay.joins:
                k, first, lanes = group[0]
                for i in range(lanes):
                    net = name_net(_pin_at(shape, uid, k, first + i))
                    lines.append(f"  {prim} ({net});  // weak: a strong driver wins, as in pijl")
        if kind == "SPLIT":
            continue
        if kind in gate_ops:
            ins = [expr(_pin(uid, True, i, 0)) for i in range(shape.n_in(uid))]
            out = expr(_pin(uid, False, 0, 0))
            lines.append(f"  assign {out} = {gate_ops[kind](*ins)};")
            continue
        if kind == "TRI":
            a, en = (expr(_pin(uid, True, i, 0)) for i in range(2))
            lines.append(f"  assign {expr(_pin(uid, False, 0, 0))} = {en} ? {a} : 1'bz;")
            continue
        if kind in ("PULLUP", "PULLDOWN"):
            # pijl's pull joins in and out into ONE net and drives it weakly (`weak`),
            # so a strong driver on that net wins. SV keeps the net and the weak drive.
            prim = "pullup" if kind == "PULLUP" else "pulldown"
            for lane in range(shape.width(uid, False, 0)):
                net = name_net(_pin(uid, False, 0, lane))
                lines.append(f"  {prim} ({net});  // weak: a strong driver wins, as in pijl")
            continue
        if kind.startswith(MACRO):
            sub_id = kind[len(MACRO) :]
            sub = engine.catalog.get(kind)
            if sub_id not in names:
                # The exporter cannot map this part (the catalog/snapshot has no such type,
                # or a project-local part script the exporter never loaded), so it has no
                # driver here: whatever net reads its output floats at z. `pijl run` still
                # executes such a part, so the two traces may differ -- a documented limit.
                lines.append(f"  // unmapped macro {sub_id} u{uid}: no driver, its output nets read z")
                continue
            sub_in, sub_out = _sub_ports(engine, sub)
            connects = []

            def connect(pin: str, width: int, is_input: bool, index: int) -> None:
                # A multi-lane pin is connected as ONE vector expression, lane 0 last
                # (LSB): `.d({n2, n1})`. `.d[0](n1)` is not legal in a port list.
                lanes = [expr(_pin(uid, is_input, index, lane)) for lane in range(width)]
                if all(n == "1'bz" for n in lanes):
                    return
                text = lanes[0] if width <= 1 else "{" + ", ".join(reversed(lanes)) + "}"
                connects.append(f".{pin}({text})")

            for i, pin in enumerate(sub_in):
                connect(pin, shape.width(uid, True, i), True, i)
            for i, pin in enumerate(sub_out):
                connect(pin, shape.width(uid, False, i), False, i)
            if _needs_clock(engine, sub):
                connects.append(f".clk({clk_name})")  # B2: clocks tick together
            lines.append(f"  {names[sub_id]} u{uid} ({', '.join(connects)});")
            continue
        t = shape.type_of(uid)
        hook = getattr(t, "sv", None) if t is not None else None
        if callable(hook) and uid in shape.layouts:
            # A part type that writes its own SV (see sv_vector and docs/sv-export.md):
            # it gets each pin as one vector expression, lane 0 last (LSB), inputs to
            # read and outputs to drive with continuous assigns, and a name of its own.
            def vec(is_input: bool, index: int) -> str:
                width = shape.width(uid, is_input, index)
                lanes = [expr(_pin(uid, is_input, index, lane)) for lane in range(width)]
                return lanes[0] if width <= 1 else "{" + ", ".join(reversed(lanes)) + "}"

            ins = [vec(True, i) for i in range(shape.n_in(uid))]
            outs = [vec(False, i) for i in range(shape.n_out(uid))]
            own = net_names.take(sanitize(f"{kind}_u{uid}", "p_"))
            lines.append(where + (f" ({label})" if label and kind not in ("IN", "OUT") else ""))
            lines.extend(f"  {line}" for line in hook(body.parts[uid][4] or {}, ins, outs, own))
            continue
        # Unmapped part (a display, a part script the exporter does not know): no driver,
        # so its output nets float at z. See the doc's unsupported-part limit.
        lines.append(f"  // unmapped part {kind} u{uid}: no driver, its output nets read z")

    if origins is not None and _mark >= 0:
        for k in range(_mark, len(lines)):
            origins[k] = _uid
    lines.append("endmodule")
    return lines


def _sub_ports(engine: "Engine", macro: "MacroType") -> tuple[list[str], list[str]]:
    """A sub-module's port names (must match what _module emits)."""
    seen = _Names()
    ins = [_port_name(label, str(i + 1), "in", seen) for i, label in enumerate(macro.ins)]
    if _needs_clock(engine, macro):
        _clk_port(seen)  # the module's single `clk`
    outs = [_port_name(label, str(i + 1), "out", seen) for i, label in enumerate(macro.outs)]
    return ins, outs


# --- the whole file ---------------------------------------------------------------


def _order(engine: "Engine", top: "MacroType") -> list["MacroType"]:
    """Macros dependency first, the top last, deterministic."""
    out: list[MacroType] = []
    seen: set[str] = set()

    def visit(macro: MacroType) -> None:
        if macro.name in seen:
            return
        seen.add(macro.name)
        for uid in sorted(macro.uses):
            try:
                visit(engine.catalog.get(MACRO + uid))
            except (KeyError, OSError, ValueError):
                pass
        out.append(macro)

    visit(top)
    return out


def export_sv(project: Any, macro: str, top_only: bool = False,
              origins: dict[int, tuple[str, int]] | None = None) -> str:
    """The SystemVerilog for `macro` in `project` (an Engine, a project name or path,
    or anything with an Engine's `catalog`, like the editor's).

    The named macro is the top: its module comes last; `macro` may also be a
    MacroType (the editor's board, unsaved). With `top_only`, only the top module
    is written (sub-macro modules are left out; the instances stay, so it is meant
    for peeking, not for compiling on its own). `origins`, if given, gets
    {line number in the text, from 0: (macro name, part uid)} for every line a part
    becomes (the editor highlights a selected part's lines with it).
    """
    from .engine import Engine

    engine = project if isinstance(project, Engine) or hasattr(project, "catalog") else Engine(project)
    top = macro if hasattr(macro, "body") else engine.macro(macro)
    macros = _order(engine, top)

    names: dict[str, str] = {}
    taken = _Names()
    for m in macros:
        names[m.name] = taken.take(sanitize(m.title or m.name))

    lines = [f"// pijl export-sv top={names[top.name]}"]
    lines.append("// macro -> module:")
    for m in macros:
        lines.append(f"//   {m.name} -> {names[m.name]}" + (f"  ({m.title})" if m.title != m.name else ""))
    lines.append("//")
    lines.append("// Purely structural: zero-delay continuous assigns, 4-state logic.")
    lines.append("// See docs/sv-export.md for the mapping and for what it cannot keep.")
    lines.append("")
    for m in macros:
        if top_only and m is not top:
            continue
        local: dict[int, int] | None = {} if origins is not None else None
        mod = _module(engine, m, names, local)
        if origins is not None:
            # an entry of `mod` can hold several text lines (the port list): count them
            at = sum(1 + e.count("\n") for e in lines)
            for k, entry in enumerate(mod):
                if k in local:
                    for j in range(1 + entry.count("\n")):
                        origins[at + j] = (m.name, local[k])
                at += 1 + entry.count("\n")
        lines.extend(mod)
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def write_sv(path: str | Path, text: str) -> None:
    """Write an export to `path` (UTF-8, newline at the end)."""
    Path(path).write_text(text, encoding="utf-8", newline="\n")
