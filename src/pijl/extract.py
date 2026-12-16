"""Make a macro out of part of a board, and unpack a placed macro back into its parts.

No pyglet in here: both work on Snapshots (see snapshot.py). The editor hands over
where things are on screen through a Geometry (pin positions, part rectangles),
since only it knows how big parts are drawn.

extract(board, picked, ...): the picked parts become the body of a new macro, and
one instance of it takes their place, wired up as they were.

  - A net that only touches picked parts (and wires) goes into the body as it is.
  - A net that touches no picked part stays on the board as it is.
  - A net that touches both is cut at the edge of the selection. It becomes one
    pin of the macro: an IN port in the body when nothing inside drives it, an OUT
    port when something does. (Ports join nets straight through, so this only
    decides which side the pin is drawn on, never what the circuit does.)

    On the board, the wires that ran to picked parts now run to that pin, keeping
    their bends. Where several of them did, one goes to the pin and the rest go
    (they only led to the same net); one that has branches hanging off it is kept,
    its end left free. A macro input takes a single wire, so a second group of wires
    on the board joins the first wire instead.

    In the body, the port is wired to each group of picked parts the net touched:
    one wire from the port, the others joining it at its first bend.

  - Pins are ordered top to bottom by where their wires on the board come from, so
    the instance's pins line up with what they're wired to. A port takes the label
    of a labeled IN / OUT on its net, else of a labeled part driving it (with one
    output), else none (numbered, as macros do).

  - IN and OUT parts can't be picked: inside a macro they would be its pins.

explode(board, uid, ...): the reverse for one placed instance. Its body's parts
come out (the ports don't: they were the pins), centered where the instance was,
and the wires meeting at each pin are joined: two of them become one wire running
through where the pin was, the rest join it there.

Both keep the board's wire order rule (a wire comes after the wires it's attached
to: see snapshot.py), renumbering wires that would break it.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Protocol

from .macros import Catalog, MacroType
from .parts.registry import layout_cached
from .snapshot import MACRO, EndRef, PartData, Point, Snapshot, WireData

PORT_KINDS = ("IN", "OUT")
OWN, FIRST = -1, -2  # (stand-ins in _wire_port's wires: the wire itself, the port's wire)


class ExtractError(ValueError):
    """Why the picked parts can't become a macro (or a macro can't be unpacked)."""


def _estimate(part: PartData, catalog: Catalog, sizes: Sizes) -> tuple[float, ...]:
    """About where a part is drawn (x0, y0, x1, y1), from its pin counts."""
    kind, _label, x, y, props = part
    try:
        lay = layout_cached(catalog.get(kind), props, {})
    except KeyError:
        lay = None
    n = max(len(lay.ins), len(lay.outs), 1) if lay is not None else 1
    w = sizes.io_width if kind in PORT_KINDS else sizes.part_width
    return x, y, x + w, y + (n + 1) * sizes.pin_spacing


class ExplodeError(ExtractError):
    """Why a placed macro can't be unpacked."""


class Geometry(Protocol):
    def pin(self, part: int, is_input: bool, index: int) -> Point:
        """Where a part's pin is on the board."""

    def rect(self, part: int) -> tuple[float, float, float, float]:
        """A part's x, y (bottom left), width, height on the board."""


@dataclass(frozen=True)
class Sizes:
    """How the editor draws things, as far as laying out new ports needs it."""

    grid: float = 10
    pin_spacing: float = 20
    io_width: float = 40
    part_width: float = 80


SIZES = Sizes()


@dataclass
class Extracted:
    body: Snapshot  # the new macro's board
    board: Snapshot  # the board with the instance in place of the picked parts
    instance: int  # the instance's uid on the board
    center: Point  # where the picked parts were (the editor centers the instance there)
    pins: int = 0  # how many pins the macro has


@dataclass
class Exploded:
    board: Snapshot
    parts: list[int] = field(default_factory=list)  # uids of the parts that came out
    wires: list[int] = field(default_factory=list)  # uids of wires that came out or changed


# ---- nets ---------------------------------------------------------------------------


class _Union:
    def __init__(self) -> None:
        self.up: dict = {}

    def find(self, a):
        up = self.up
        up.setdefault(a, a)
        root = a
        while up[root] != root:
            root = up[root]
        while up[a] != root:
            up[a], a = root, up[a]
        return root

    def join(self, a, b) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.up[ra] = rb


def _is_pin(ref: EndRef) -> bool:
    return ref[0] == "p"


def _is_free(ref: EndRef, uid: int) -> bool:
    return ref[0] == "w" and ref[1] == uid


def _node(ref: EndRef, uid: int):
    """What a wire end joins its wire to (None: a free end)."""
    if _is_free(ref, uid):
        return None
    return ref if _is_pin(ref) else ("w", ref[1])


@dataclass
class _Net:
    wires: list[int] = field(default_factory=list)
    pins: set = field(default_factory=set)


def _nets(wires: dict[int, WireData]) -> list[_Net]:
    u = _Union()
    for uid, (src, dst, *_rest) in wires.items():
        me = ("w", uid)
        u.find(me)
        for ref in (src, dst):
            node = _node(ref, uid)
            if node is not None:
                u.join(me, node)
    nets: dict = {}
    for uid, (src, dst, *_rest) in sorted(wires.items()):
        net = nets.setdefault(u.find(("w", uid)), _Net())
        net.wires.append(uid)
        net.pins.update(r for r in (src, dst) if _is_pin(r))
    return list(nets.values())


def _children(wires: dict[int, WireData]) -> dict[int, set[int]]:
    """Wire uid -> the wires attached to it (its branches)."""
    out: dict[int, set[int]] = {}
    for uid, (src, dst, *_rest) in wires.items():
        for ref in (src, dst):
            if ref[0] == "w" and ref[1] != uid:
                out.setdefault(ref[1], set()).add(uid)
    return out


# ---- extract --------------------------------------------------------------------------


def extract(
    board: Snapshot,
    picked: Iterable[int],
    name: str,
    catalog: Catalog,
    geometry: Geometry,
    instance_uid: int | None = None,
    sizes: Sizes = SIZES,
) -> Extracted:
    """Make macro `name` (its id) out of the parts `picked` (uids) on `board`. Raises
    ExtractError if they can't be."""
    picked = set(picked)
    if not picked:
        raise ExtractError("select some parts first")
    missing = picked - board.parts.keys()
    if missing:
        raise ExtractError(f"no such parts: {sorted(missing)}")
    ports = [u for u in picked if board.parts[u][0] in PORT_KINDS]
    if ports:
        raise ExtractError(
            "IN and OUT parts can't go into a macro (inside one they'd be its pins): "
            "leave them out of the selection"
        )
    wires = board.wires
    children = _children(wires)

    body_wires: dict[int, WireData] = {}
    out_wires: dict[int, WireData] = dict(wires)  # what stays on the board (edited below)
    inside = lambda ref: _is_pin(ref) and ref[1] in picked

    def end_point(uid: int, side: int) -> Point:
        """Where end `side` (0 src, 1 dst) of the board's wire `uid` is."""
        ref, pt = wires[uid][side], wires[uid][3 + side]
        if _is_pin(ref):
            return geometry.pin(ref[1], ref[2], ref[3])
        return pt

    # (net, its direction, attachment y on the board) for each net that's cut
    crossing: list[dict] = []
    for net in _nets(wires):
        ins = {p for p in net.pins if p[1] in picked}
        outs = net.pins - ins
        if not ins:
            continue  # stays on the board as it is
        if not outs:  # all inside: into the body as it is
            for uid in net.wires:
                body_wires[uid] = out_wires.pop(uid)
            continue
        crossing.append(_cut(net, ins, wires, children, inside, end_point))

    for cut in crossing:  # wires of the inside groups go into the body
        for uid in cut["inner"]:
            body_wires[uid] = out_wires.pop(uid)

    # ---- the body: picked parts, their wires, and a port per cut net -----------
    body_parts: dict[int, PartData] = {u: board.parts[u] for u in sorted(picked)}
    rects = [geometry.rect(u) for u in sorted(picked)]
    x0 = min(r[0] for r in rects)
    y0 = min(r[1] for r in rects)
    x1 = max(r[0] + r[2] for r in rects)
    y1 = max(r[1] + r[3] for r in rects)
    g, sp = sizes.grid, sizes.pin_spacing

    _name_ports(crossing, board, catalog)
    next_part = max(board.parts) + 1
    for side in ("in", "out"):
        group = sorted(
            (c for c in crossing if c["dir"] == side), key=lambda c: (-c["y"], c["order"])
        )
        heights = [(max(1, c["width"]) + 1) * sp for c in group]
        total = sum(heights) + sp * max(0, len(group) - 1)
        top = _snap((y0 + y1) / 2 + total / 2, g)
        x = (
            _snap(x0 - 4 * g - sizes.io_width, g, math.floor)
            if side == "in"
            else _snap(x1 + 4 * g, g, math.ceil)
        )
        for k, (c, h) in enumerate(zip(group, heights)):
            c["column"] = k  # (each its own upright run beside the ports: see _wire_port)
            y = top - h
            uid = next_part
            next_part += 1
            props = {"width": c["width"]} if c["width"] > 1 else {}
            body_parts[uid] = ("IN" if side == "in" else "OUT", c["name"], x, y, props)
            c["port"] = uid
            c["port_pin"] = (x + sizes.io_width if side == "in" else x, y + h / 2)
            top = y - sp

    colors = {u: board.wire_colors[u] for u in body_wires if u in board.wire_colors}
    widths = {u: board.wire_widths[u] for u in body_wires if u in board.wire_widths}
    next_wire = max(wires, default=0) + 1
    for c in sorted(crossing, key=lambda c: (c["dir"], c["column"])):
        first = next_wire
        for src, dst, bends, src_pt, dst_pt in _wire_port(c, body_wires, geometry, g):
            fix = {("w", OWN): ("w", next_wire), ("w", FIRST): ("w", first)}
            body_wires[next_wire] = (fix.get(src, src), fix.get(dst, dst), bends, src_pt, dst_pt)
            if c["color"] is not None:
                colors[next_wire] = c["color"]
            if c["width"] > 1:
                widths[next_wire] = c["width"]
            next_wire += 1
    body = Snapshot(body_parts, dict(sorted(body_wires.items())), colors, widths)

    # ---- the board: the instance in place of the picked parts -------------------
    try:
        mtype = MacroType(name, body, catalog)
    except KeyError as e:  # (a part whose kind is gone)
        raise ExtractError(f"can't build the macro: {e.args[0] if e.args else e}") from None
    index = {uid: i for i, uid in enumerate(mtype.in_ids)}
    index.update({uid: i for i, uid in enumerate(mtype.out_ids)})
    inst = instance_uid if instance_uid is not None else max(board.parts) + 1
    if inst in board.parts and inst not in picked:
        raise ExtractError(f"part uid {inst} is taken")
    for c in crossing:
        c["box"] = (x0 - g, y0 - g, x1 + g, y1 + g)
        pin = ("p", inst, c["dir"] == "in", index[c["port"]])
        _attach_outside(c, pin, out_wires, end_point)

    parts = {u: d for u, d in board.parts.items() if u not in picked}
    parts[inst] = (MACRO + name, "", _snap(x0, g), _snap(y0, g), {})
    out_colors = {u: col for u, col in board.wire_colors.items() if u in out_wires}
    out_widths = {u: w for u, w in board.wire_widths.items() if u in out_wires}
    out = _renumber(Snapshot(parts, out_wires, out_colors, out_widths, dict(board.boxes)))
    return Extracted(
        body, out, inst, ((x0 + x1) / 2, (y0 + y1) / 2), len(mtype.in_ids) + len(mtype.out_ids)
    )


def _cut(net: _Net, ins: set, wires, children, inside, end_point) -> dict:
    """Work out how to cut a net that runs both inside and outside the selection.

    The net's wires split into groups once the picked parts' pins are taken out:
    groups that reach a pin outside stay on the board, the rest go into the body.
    A board wire's end on a picked pin is a *cut end*: it has to go somewhere else."""
    u = _Union()
    for uid in net.wires:
        src, dst = wires[uid][:2]
        me = ("w", uid)
        u.find(me)
        for ref in (src, dst):
            node = _node(ref, uid)
            if node is not None and not inside(node):
                u.join(me, node)
    groups: dict = {}
    for uid in net.wires:
        groups.setdefault(u.find(("w", uid)), []).append(uid)
    outer, inner = [], []
    for g in groups.values():
        reaches = any(
            _is_pin(ref) and not inside(ref) for uid in g for ref in wires[uid][:2]
        )
        (outer if reaches else inner).append(sorted(g))
    outer.sort()
    cuts = [
        [(uid, side) for uid in g for side in (0, 1) if inside(wires[uid][side])] for g in outer
    ]

    def valid(uid: int, side: int, pin_is_input: bool) -> bool:
        """Can this cut end go onto a macro pin that's an input / output?"""
        other = wires[uid][1 - side]
        if not _is_pin(other) or inside(other):
            return True  # (a junction or a free end; or cut too, so not a pin then)
        return other[2] != pin_is_input

    drives_inside = any(not p[2] for p in ins)
    order = ("out", "in") if drives_inside else ("in", "out")
    for d in order:
        if all(any(valid(uid, s, d == "in") for uid, s in group) for group in cuts):
            break
    else:
        raise ExtractError(
            "a net is driven straight into the selection from both sides; "
            "join its wires with a junction first"
        )
    anchors = [next((uid, s) for uid, s in group if valid(uid, s, d == "in")) for group in cuts]
    ys = []
    for uid, s in anchors:
        ys.append(_near_end(wires[uid], s, end_point(uid, 1 - s))[1])
    return {
        "net": net,
        "ins": ins,
        "dir": d,
        "outer": outer,
        "inner": [uid for g in inner for uid in g],
        "cuts": cuts,
        "anchors": anchors,
        "children": children,
        "inside": inside,
        "y": sum(ys) / len(ys),
        "order": min(net.wires),
    }


def _near_end(data: WireData, side: int, other: Point) -> Point:
    """A point on the wire next to its end `side`: its nearest bend, else its other end."""
    bends = data[2]
    if bends:
        return bends[0] if side == 0 else bends[-1]
    return other


def _attach_outside(c: dict, pin: EndRef, out_wires: dict, end_point) -> None:
    """Point the cut ends of the board's wires on net `c` at the instance's `pin`."""
    wires_now = out_wires
    first: tuple[int, int] | None = None  # the wire on the pin, and its end there
    takes_one = pin[2]  # an input pin takes one wire
    for group, anchor in zip(c["cuts"], c["anchors"]):
        uid, side = anchor
        if takes_one and first is not None:
            # join the first wire instead, next to the pin
            fuid, fside = first
            at = _near_end(wires_now[fuid], fside, end_point(fuid, 1 - fside))
            _set_end(wires_now, uid, side, ("w", fuid), at)
        else:
            _set_end(wires_now, uid, side, pin, None)
            if not c["children"].get(uid):  # (else its branches' junctions may sit on them)
                _trim(wires_now, uid, side, c["box"])
            if first is None:
                first = anchor
        for ouid, oside in group:
            if (ouid, oside) == anchor:
                continue
            if ouid != uid and not c["children"].get(ouid) and ouid in wires_now:
                # only led to the same net: goes (nothing hangs off it)
                del wires_now[ouid]
                continue
            if ouid in wires_now:
                _set_end(wires_now, ouid, oside, ("w", ouid), end_point(ouid, oside))


def _trim(wires: dict, uid: int, side: int, box: tuple[float, ...]) -> None:
    """Drop the bends next to end `side` that are inside `box` (where the picked parts
    were: they led to pins that aren't there any more)."""
    src, dst, bends, sp, dp = wires[uid]
    x0, y0, x1, y1 = box
    inside = lambda b: x0 <= b[0] <= x1 and y0 <= b[1] <= y1
    bends = list(bends)
    if side == 0:
        while bends and inside(bends[0]):
            bends.pop(0)
    else:
        while bends and inside(bends[-1]):
            bends.pop()
    wires[uid] = (src, dst, tuple(bends), sp, dp)


def _set_end(wires: dict, uid: int, side: int, ref: EndRef, at: Point | None) -> None:
    src, dst, bends, sp, dp = wires[uid]
    if side == 0:
        wires[uid] = (ref, dst, bends, at, dp)
    else:
        wires[uid] = (src, ref, bends, sp, at)


def _wire_port(c: dict, body_wires: dict, geometry: Geometry, g: float) -> list[WireData]:
    """New body wires joining port `c["port"]` to every group of picked parts on its net."""
    port, (px, py) = c["port"], c["port_pin"]
    is_in = c["dir"] == "in"
    pp: EndRef = ("p", port, False, 0) if is_in else ("p", port, True, 0)
    # the port wire's upright run: a column of its own, so two nets never overlap
    step = (2 + c["column"]) * g
    bx = px + step if is_in else px - step
    # groups of picked pins and the body wires on them
    u = _Union()
    wired: set = set()  # picked pins with a body wire on them
    for uid in c["inner"]:
        src, dst = body_wires[uid][:2]
        u.find(("w", uid))
        for ref in (src, dst):
            node = _node(ref, uid)
            if node is not None:
                u.join(("w", uid), node)
                if _is_pin(ref):
                    wired.add(ref)
    for p in c["ins"]:
        u.find(p)
    groups: dict = {}
    for item in [*(("w", uid) for uid in c["inner"]), *sorted(c["ins"])]:
        groups.setdefault(u.find(item), []).append(item)

    def wire_point(uid: int) -> Point:
        src, dst, bends, sp, dp = body_wires[uid]
        if bends:
            return bends[0]
        a = geometry.pin(src[1], src[2], src[3]) if _is_pin(src) else sp
        b = geometry.pin(dst[1], dst[2], dst[3]) if _is_pin(dst) else dp
        return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)

    def options(items: list) -> list[tuple[str, EndRef, Point | None, Point]]:
        """Ways to attach to a group: (kind, ref, junction point, where)."""
        pins = sorted(i for i in items if i[0] == "p")
        ws = sorted(i[1] for i in items if i[0] == "w")
        out = []
        for p in pins:
            if not p[2]:
                out.append(("out", p, None, geometry.pin(p[1], p[2], p[3])))
            elif p not in wired:
                out.append(("in", p, None, geometry.pin(p[1], p[2], p[3])))
        for uid in ws[:1]:
            at = wire_point(uid)
            out.append(("wire", ("w", uid), at, at))
        return out

    ordered = [options(items) for items in groups.values()]
    # the first wire: the port straight to a pin it can take (else onto a wire)
    can = "in" if is_in else "out"
    first = None
    for i, opts in enumerate(ordered):
        for o in opts:
            if o[0] == can:
                first = (i, o)
                break
        if first:
            break
    if first is None:
        for i, opts in enumerate(ordered):
            for o in opts:
                if o[0] == "wire":
                    first = (i, o)
                    break
            if first:
                break
    hub = (bx, py)
    made: list[WireData] = []
    if first is None:  # (only outputs on an input port: a stub they all join)
        made.append((pp, ("w", OWN), (), None, hub))
    else:
        i, (_, ref, at, where) = first
        bends = _clean([hub, (bx, where[1])], (px, py), where)
        made.append((pp, ref, tuple(bends), None, at))
    for i, opts in enumerate(ordered):
        if first is not None and i == first[0]:
            continue
        _kind, ref, at, where = opts[0]
        bends = _clean([(bx, where[1])], where, hub)
        made.append((ref, ("w", FIRST), tuple(bends), at, hub))
    return made


def _clean(bends: list[Point], start: Point, end: Point) -> list[Point]:
    """Bends without repeats, and none sitting on an end."""
    out: list[Point] = []
    for b in bends:
        if b == start or b == end or (out and out[-1] == b):
            continue
        out.append(b)
    return out


def _snap(v: float, g: float, rounding=round) -> float:
    return rounding(v / g) * g


def _name_ports(crossing: list[dict], board: Snapshot, catalog: Catalog) -> None:
    """Each cut net's port label, and its width and color (see the module docstring)."""
    used: set[str] = set()
    for c in sorted(crossing, key=lambda c: c["order"]):
        net = c["net"]
        name = ""
        for p in sorted(net.pins):
            kind, label = board.parts[p[1]][:2]
            if kind in PORT_KINDS and label:
                name = label
                break
        if not name:
            for p in sorted(net.pins):
                if p[2]:
                    continue  # (drivers only)
                kind, label, *_r, props = board.parts[p[1]]
                if not label:
                    continue
                try:
                    lay = layout_cached(catalog.get(kind), props, {})
                except KeyError:
                    continue
                if lay is not None and len(lay.outs) == 1:
                    name = label
                    break
        base, n = name, 1
        while name and name.casefold() in used:
            n += 1
            name = f"{base}{n}"
        if name:
            used.add(name.casefold())
        c["name"] = name
        c["width"] = max((board.wire_widths.get(uid, 1) for uid in net.wires), default=1)
        c["color"] = next(
            (board.wire_colors[uid] for uid in net.wires if uid in board.wire_colors), None
        )


# ---- explode --------------------------------------------------------------------------


def explode(
    board: Snapshot,
    uid: int,
    catalog: Catalog,
    geometry: Geometry,
    part_uid: int | None = None,
    wire_uid: int | None = None,
    sizes: Sizes = SIZES,
    macro: MacroType | None = None,
) -> Exploded:
    """Unpack the placed macro `uid` into its parts (see the module docstring). New
    uids start at `part_uid` / `wire_uid` (default: past the board's). `macro`: the
    definition it was placed from, if that's not the one in `catalog` now."""
    if uid not in board.parts or not board.parts[uid][0].startswith(MACRO):
        raise ExplodeError("that isn't a placed macro")
    t = macro
    if t is None:
        try:
            t = catalog.get(board.parts[uid][0])
        except KeyError as e:
            raise ExplodeError(f"can't unpack it: {e.args[0] if e.args else e}") from None
    if not isinstance(t, MacroType):
        raise ExplodeError("that isn't a placed macro")
    body = t.body
    ports = set(t.in_ids) | set(t.out_ids)
    inner = sorted(u for u in body.parts if u not in ports)
    # where: the body's parts centered on the instance, on the grid
    g = sizes.grid
    x, y, w, h = geometry.rect(uid)
    if inner:
        boxes = [_estimate(body.parts[u], catalog, sizes) for u in inner]
        bx0, by0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        bx1, by1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        dx = _snap(x + w / 2 - (bx0 + bx1) / 2, g)
        dy = _snap(y + h / 2 - (by0 + by1) / 2, g)
    else:
        dx = dy = 0.0
    next_part = part_uid if part_uid is not None else max(board.parts) + 1
    next_wire = wire_uid if wire_uid is not None else max(board.wires, default=0) + 1
    pmap = {u: next_part + i for i, u in enumerate(inner)}
    wmap = {u: next_wire + i for i, u in enumerate(sorted(body.wires))}

    # the meeting point of each pin: ("pin", port uid). (Board and body uids are
    # separate: the instance's pins and the ports' can look alike.)
    outer_node: dict[tuple, tuple] = {}
    inner_node: dict[tuple, tuple] = {}
    where: dict[tuple, Point] = {}
    for ids, is_in in ((t.in_ids, True), (t.out_ids, False)):
        for i, port in enumerate(ids):
            node = ("pin", port)
            outer_node[("p", uid, is_in, i)] = node
            inner_node[("p", port, not is_in, 0)] = node
            where[node] = geometry.pin(uid, is_in, i)

    def shift(p: Point | None) -> Point | None:
        return None if p is None else (p[0] + dx, p[1] + dy)

    def body_ref(ref: EndRef) -> EndRef:
        if ref in inner_node:
            return inner_node[ref]
        if _is_pin(ref):
            return ("p", pmap[ref[1]], ref[2], ref[3])
        return ("w", wmap[ref[1]])

    wires: dict[int, WireData] = {}
    for wuid, (src, dst, bends, sp, dp) in board.wires.items():
        wires[wuid] = (outer_node.get(src, src), outer_node.get(dst, dst), bends, sp, dp)
    colors = dict(board.wire_colors)
    widths = dict(board.wire_widths)
    for wuid in sorted(body.wires):
        src, dst, bends, sp, dp = body.wires[wuid]
        new = wmap[wuid]
        wires[new] = (
            body_ref(src),
            body_ref(dst),
            tuple(shift(b) for b in bends),
            shift(sp),
            shift(dp),
        )
        if wuid in body.wire_colors:
            colors[new] = body.wire_colors[wuid]
        if wuid in body.wire_widths:
            widths[new] = body.wire_widths[wuid]

    touched: set[int] = set(wmap.values())
    for node in sorted(where, key=lambda n: n[1]):
        touched |= _join_at(wires, colors, widths, node, where[node])

    parts = {u: d for u, d in board.parts.items() if u != uid}
    for u in inner:
        kind, label, px, py, props = body.parts[u]
        parts[pmap[u]] = (kind, label, px + dx, py + dy, dict(props))
    out, renamed = _renumber_map(Snapshot(parts, wires, colors, widths, dict(board.boxes)))
    touched = {renamed.get(u, u) for u in touched if renamed.get(u, u) in out.wires}
    return Exploded(out, [pmap[u] for u in inner], sorted(touched))


def _join_at(wires: dict, colors: dict, widths: dict, node: tuple, at: Point) -> set[int]:
    """Join the wires whose ends are at pin `node` (see explode). Returns the wires changed."""
    ends = [(u, s) for u in sorted(wires) for s in (0, 1) if wires[u][s] == node]
    if not ends:
        return set()
    if len(ends) == 1:
        u, s = ends[0]
        _set_end(wires, u, s, ("w", u), at)
        return {u}

    def far(u: int, s: int) -> EndRef:
        return wires[u][1 - s]

    def can_merge(a: tuple[int, int], b: tuple[int, int]) -> bool:
        (ua, sa), (ub, sb) = a, b
        if ua == ub:
            return False
        fa, fb = far(ua, sa), far(ub, sb)
        if fa == ("w", ub) or fb == ("w", ua):
            return False  # (one hangs off the other)
        if _is_pin(fa) and _is_pin(fb):
            return fa[2] != fb[2] and fa[1] != fb[1]
        return True

    pair = next(
        ((a, b) for i, a in enumerate(ends) for b in ends[i + 1 :] if can_merge(a, b)), None
    )
    changed: set[int] = set()
    if pair is None:
        keep, s = ends[0]
        _set_end(wires, keep, s, ("w", keep), at)
        rest = ends[1:]
        changed.add(keep)
    else:
        (ua, sa), (ub, sb) = pair
        a, b = wires[ua], wires[ub]
        # a runs far end -> the pin; b runs the pin -> its far end
        a_far, a_pt, a_bends = (a[0], a[3], a[2]) if sa == 1 else (a[1], a[4], a[2][::-1])
        b_far, b_pt, b_bends = (b[1], b[4], b[2]) if sb == 0 else (b[0], b[3], b[2][::-1])
        if b_far == ("w", ub):  # (b's free end becomes the merged wire's)
            b_far = ("w", ua)
        bends = tuple(_clean([*a_bends, at, *b_bends], (), ()))
        wires[ua] = (a_far, b_far, bends, a_pt, b_pt)
        del wires[ub]
        if ua not in colors and ub in colors:
            colors[ua] = colors[ub]
        colors.pop(ub, None)
        widths.pop(ub, None)
        for u in list(wires):  # b's branches hang off the merged wire now
            src, dst, bs, sp, dp = wires[u]
            if src == ("w", ub):
                src = ("w", ua)
            if dst == ("w", ub):
                dst = ("w", ua)
            wires[u] = (src, dst, bs, sp, dp)
        keep = ua
        rest = [e for e in ends if e not in pair]
        changed.add(ua)
    for u, s in rest:
        if u in wires:
            _set_end(wires, u, s, ("w", keep), at)
            changed.add(u)
    return changed


# ---- wire order -----------------------------------------------------------------------


def _renumber(snap: Snapshot) -> Snapshot:
    return _renumber_map(snap)[0]


def _renumber_map(snap: Snapshot) -> tuple[Snapshot, dict[int, int]]:
    """Give wires that come before a wire they're attached to new uids, past every other
    (and so on down their branches), so each wire comes after its parents again."""
    wires = snap.wires
    parents = {
        u: {r[1] for r in d[:2] if r[0] == "w" and r[1] != u} for u, d in wires.items()
    }
    kids = _children(wires)
    final: dict[int, int] = {}
    fresh = max(wires, default=0) + 1
    waiting = {u: len(ps) for u, ps in parents.items()}
    ready = [u for u, n in waiting.items() if n == 0]
    heapq.heapify(ready)
    while ready:
        u = heapq.heappop(ready)
        top = max((final[p] for p in parents[u]), default=0)
        if u > top:
            final[u] = u
        else:
            final[u] = fresh
            fresh += 1
        for k in kids.get(u, ()):
            waiting[k] -= 1
            if waiting[k] == 0:
                heapq.heappush(ready, k)
    if len(final) != len(wires):
        raise ExtractError("the wires would hang off each other in a loop")
    renamed = {u: n for u, n in final.items() if u != n}
    if not renamed:
        return snap, {}

    def ref(r: EndRef) -> EndRef:
        return ("w", final[r[1]]) if r[0] == "w" else r

    out = {
        final[u]: (ref(src), ref(dst), bends, sp, dp)
        for u, (src, dst, bends, sp, dp) in wires.items()
    }
    colors = {final[u]: c for u, c in snap.wire_colors.items()}
    widths = {final[u]: w for u, w in snap.wire_widths.items()}
    return (
        Snapshot(dict(snap.parts), dict(sorted(out.items())), colors, widths, dict(snap.boxes)),
        renamed,
    )
