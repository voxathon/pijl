"""Fanout buffering: split high-fanout nets into local buffer trees.

A net with hundreds of loads spread over the whole die is one tree for the
detailed router to find in a single search, and the analytic placer ignores
it altogether (nets above its ``max_degree`` aren't modelled).  RV32E's
instruction bits reach 915 pins and its reset 514; the hard router left
every net of 20 or more pins unrouted.

:func:`buffer_fanout` rewrites the cell netlist (generic or mapped, the same
format it was given) so that no driver sees more than ``limit`` loads.  The
loads are grouped by where a first placement put them: recursive bisection
along the longer side of their bounding box, each group no heavier than
``limit``.  Every group of two or more loads gets a buffer that drives it,
and the buffers are grouped again the same way until the original driver
drives at most ``limit`` of them.  A buffer only repeats its input, so the
logic is unchanged; the netlist gains cells, and LVS compares against the
buffered netlist.

A load on every lane of a bused REG (its ``en``, ``clk`` or ``rst``) is one
endpoint here but one pin per lane after register expansion, so it weighs
its width and always stays whole: on a split net it gets a buffer of its
own, which makes its lanes one local net (a reset also gets one inverter
per such buffer when the registers are expanded).  Nets that clock a REG are left alone
unless ``clocks`` is set: a clock tree wants balanced delays, which this
grouping doesn't attempt.

Nets that share an endpoint are one physical net after placement (a cell
netlist may hold one wire as many nets, each with the same driver), so
they are counted, and if need be buffered, as one.
"""
from __future__ import annotations

from .geometry import corner_for_origin
from .model import PlacedCell


def _positions(placement):
    """Centre of every placed cell and top-level pin, by name."""
    where = {}
    for placed in placement.cells:
        cell = placed.cell
        x0, y0, x1, y1 = corner_for_origin(placed.x, placed.y, cell.width, cell.height,
                                           placed.orientation)
        where[cell.name] = ((x0 + x1) / 2, (y0 + y1) / 2)
    for pin in placement.pins:
        where["PIN:" + pin["name"]] = (float(pin["x"]), float(pin["y"]))
    return where


def _groups(items, limit):
    """Split ``items`` (name, x, y, weight) into nearby groups of weight <= limit."""
    total = sum(item[3] for item in items)
    if total <= limit or len(items) == 1:
        return [items]
    xs = [item[1] for item in items]
    ys = [item[2] for item in items]
    axis = 1 if max(xs) - min(xs) >= max(ys) - min(ys) else 2
    ordered = sorted(items, key=lambda item: (item[axis], item[3 - axis], item[0]))
    running, cut = 0, 1
    for index, item in enumerate(ordered[:-1]):
        running += item[3]
        cut = index + 1
        if running * 2 >= total:
            break
    return _groups(ordered[:cut], limit) + _groups(ordered[cut:], limit)


def _endpoint(end):
    if "cell" in end:
        return ("cell", end["cell"], int(end.get("lane", 0)), end["pin"])
    return ("PIN", end["pin"])


def _physical_groups(nets):
    """Nets that share an endpoint, in groups (each sorted by name).

    A cell netlist can hold one wire as several nets: RV32E's editor export
    gives a gate output that feeds 209 gates 209 one-load nets with that
    output as their driver.  Placement joins them into one physical net
    (``connectivity.normalize_components``), so a net is only as big as its
    group.
    """
    parent = list(range(len(nets)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen = {}
    for index, net in enumerate(nets):
        for end in list(net.get("drivers", ())) + list(net.get("loads", ())):
            key = _endpoint(end)
            other = seen.setdefault(key, index)
            if other != index:
                a, b = find(index), find(other)
                if a != b:
                    parent[max(a, b)] = min(a, b)
    groups = {}
    for index in range(len(nets)):
        groups.setdefault(find(index), []).append(nets[index])
    return sorted((sorted(group, key=lambda n: n["name"]) for group in groups.values()),
                  key=lambda group: group[0]["name"])


def buffer_fanout(netlist: dict, placement, limit: int, pdk, *, clocks: bool = False):
    """Return ``(buffered netlist, stats)``; see the module docstring.

    ``placement`` is a placement of ``netlist`` (its cell names), used only
    to group the loads.  A netlist mapped to ``pdk`` gets the library's
    smallest buffer in the same mapped form as its other cells.
    """
    from .engine import GENERIC_CELLS, _parts
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 2:
        raise ValueError("fanout limit must be an integer of at least 2")
    macro_family, pin_map = GENERIC_CELLS[pdk.name]["BUF"]
    mapped = netlist.get("pdk") == pdk.name
    if mapped:
        part = _parts(pdk).get("comb:" + macro_family)
        if part is None:
            raise ValueError(f"{pdk.name}: no {macro_family!r} cell for fanout buffers")
        variant = min(part["variants"], key=lambda v: (v["drive"], v["cell"]))
        macro, drive = variant["cell"], variant["drive"]
        in_pin, out_pin = pin_map["a"], pin_map["out"]
    else:
        in_pin, out_pin = "a", "out"
    where = _positions(placement)
    cells = {raw["id"]: raw for raw in netlist.get("cells", ())}
    widths = {cid: int(raw.get("width", 1)) for cid, raw in cells.items()
              if raw.get("kind") == "REG"}
    used_names = set(cells)
    used_nets = {net["name"] for net in netlist.get("nets", ())}

    def endpoint_weight_and_place(end):
        cell = end.get("cell")
        if cell is None:
            return 1, where.get("PIN:" + end["pin"])
        width = widths.get(cell, 1)
        if width > 1:
            if end.get("pin") in ("d", "q"):
                return 1, where.get(f"{cell}[{int(end.get('lane', 0))}]")
            spots = [where[f"{cell}[{lane}]"] for lane in range(width)
                     if f"{cell}[{lane}]" in where]
            if not spots:
                return width, None
            return width, (sum(p[0] for p in spots) / len(spots),
                           sum(p[1] for p in spots) / len(spots))
        return 1, where.get(cell)

    def buffer_cell(name):
        if mapped:
            return {"cell": macro, "id": name, "kind": macro,
                    "physical": {"drive": drive, "family": macro_family,
                                 "pin_map": dict(pin_map)},
                    "pins": {"ins": [in_pin], "outs": [out_pin]},
                    "source_generic_kind": "BUF"}
        return {"id": name, "kind": "BUF", "pins": {"ins": [in_pin], "outs": [out_pin]}}

    def fresh(base, taken):
        name, k = base, 1
        while name in taken:
            name, k = f"{base}_{k}", k + 1
        taken.add(name)
        return name

    new_cells, new_nets = [], []
    stats = {"limit": limit, "buffered_nets": 0, "buffers": 0, "largest_net": 0,
             "skipped_clock_nets": 0, "largest_after": 0}
    stats["merged_nets"] = 0
    if clocks:
        stats["buffered_clock_nets"] = 0
    for group in _physical_groups(list(netlist.get("nets", ()))):
        if len(group) == 1:
            net = group[0]
        else:
            # One physical net held as several: count and buffer it whole,
            # under its first name.  An endpoint is listed once, and a
            # driver isn't also a load.
            drivers, loads, taken = [], [], set()
            for member in group:
                for end in member.get("drivers", ()):
                    if _endpoint(end) not in taken:
                        taken.add(_endpoint(end))
                        drivers.append(end)
            for member in group:
                for end in member.get("loads", ()):
                    if _endpoint(end) not in taken:
                        taken.add(_endpoint(end))
                        loads.append(end)
            net = {**group[0], "drivers": drivers, "loads": loads}
        loads = list(net.get("loads", ()))
        weights = [endpoint_weight_and_place(end) for end in loads]
        weight = sum(w for w, _ in weights)
        stats["largest_net"] = max(stats["largest_net"], weight)
        clock = any(str(end.get("pin", "")).lower() == "clk" and "cell" in end for end in loads)
        if weight <= limit or len(net.get("drivers", ())) != 1 or (clock and not clocks):
            if clock and not clocks and weight > limit:
                stats["skipped_clock_nets"] += 1
            new_nets.extend(group)
            continue
        if len(group) > 1:
            stats["merged_nets"] += len(group) - 1
        if clock:
            stats["buffered_clock_nets"] += 1
        known = [p for _, p in weights if p is not None]
        centre = ((sum(p[0] for p in known) / len(known), sum(p[1] for p in known) / len(known))
                  if known else (0.0, 0.0))
        # (key, x, y, weight, endpoint)
        level = [(f"{i:08d}", *(p if p is not None else centre), w, end)
                 for i, (end, (w, p)) in enumerate(zip(loads, weights))]
        serial = 0
        while len(level) > 1 and sum(item[3] for item in level) > limit:
            groups = _groups([item[:4] for item in level], limit)
            by_key = {item[0]: item for item in level}
            following = []
            for group in groups:
                members = [by_key[g[0]] for g in group]
                if len(members) == 1 and members[0][3] == 1:
                    following.append(members[0])
                    continue
                serial += 1
                cell_name = fresh(f"__fanout/{net['name']}/{serial}", used_names)
                net_name = fresh(f"{net['name']}/__fanout{serial}", used_nets)
                new_cells.append(buffer_cell(cell_name))
                new_nets.append({"name": net_name,
                                 "drivers": [{"cell": cell_name, "lane": 0, "pin": out_pin}],
                                 "loads": [m[4] for m in members]})
                stats["largest_after"] = max(stats["largest_after"],
                                             sum(m[3] for m in members))
                x = sum(m[1] * m[3] for m in members) / sum(m[3] for m in members)
                y = sum(m[2] * m[3] for m in members) / sum(m[3] for m in members)
                following.append((f"{len(following):08d}b{serial}", x, y, 1,
                                  {"cell": cell_name, "lane": 0, "pin": in_pin}))
            level = following
        stats["buffered_nets"] += 1 if serial else 0
        stats["buffers"] += serial
        stats["largest_after"] = max(stats["largest_after"], sum(item[3] for item in level))
        new_nets.append({**net, "loads": [item[4] for item in level]})
    result = dict(netlist)
    result["cells"] = list(netlist.get("cells", ())) + new_cells
    result["nets"] = new_nets
    return result, stats


def _legal_spot(free, rows, site, width, target):
    """Nearest free row interval for a cell of ``width`` around ``target``."""
    tx, ty = target
    best = None
    for index in sorted(range(len(rows)), key=lambda i: abs(rows[i].y - ty)):
        row = rows[index]
        dy = abs(row.y - ty)
        if best is not None and dy >= best[0]:
            break
        want = tx - width / 2
        for g0, g1 in free[index]:
            if g1 - g0 < width:
                continue
            left = min(max(want, g0), g1 - width)
            left = g0 + int(round((left - g0) / site)) * site
            left = min(max(left, g0), g0 + ((g1 - width - g0) // site) * site)
            cost = abs(left - want) + dy
            if best is None or cost < best[0]:
                best = (cost, index, left)
    if best is None:
        raise ValueError("no row has room for a fanout buffer")
    return best[1], best[2]


def _take(free, index, left, width):
    intervals = free[index]
    for k, (g0, g1) in enumerate(intervals):
        if g0 <= left and left + width <= g1:
            pieces = [(g0, left), (left + width, g1)]
            intervals[k:k + 1] = [p for p in pieces if p[1] > p[0]]
            return
    raise ValueError("internal fanout buffer placement error")


def strip_buffers(placement, pdk, netlist: dict):
    """``placement`` without the cells that ``netlist`` itself doesn't have.

    Removes the buffers (and reset inverters) of an earlier buffering, so a
    placement of a buffered netlist can be buffered again from scratch.
    """
    from dataclasses import replace
    from .engine import _expand_registers, _nets, cells_for
    expanded = _expand_registers(pdk, netlist)
    cells = cells_for(pdk, expanded)
    names = {cell.name for cell in cells}
    return replace(placement, cells=tuple(p for p in placement.cells if p.cell.name in names),
                   nets=_nets(expanded, cells, placement.pins))


def insert_buffers(placement, pdk, netlist: dict, limit: int, *, clocks: bool = False):
    """Buffer ``netlist`` by ``placement`` and add the buffers to it in place.

    Every cell of ``placement`` keeps its position; the buffers (and any
    reset inverters the buffered register expansion asks for) go to the
    nearest free sites at the centre of what they connect.  Returns
    ``(placement, buffered netlist, stats)``.
    """
    from dataclasses import replace
    from .engine import _expand_registers, _nets, cells_for, metrics
    from .geometry import origin_for_corner
    buffered, stats = buffer_fanout(netlist, placement, limit, pdk, clocks=clocks)
    if not stats["buffers"]:
        return placement, buffered, stats
    expanded = _expand_registers(pdk, buffered)
    cells = cells_for(pdk, expanded)
    names = {cell.name for cell in cells}
    kept = [p for p in placement.cells if p.cell.name in names]
    have = {p.cell.name for p in kept}
    new = [cell for cell in cells if cell.name not in have]
    nets = _nets(expanded, cells, placement.pins)
    where = _positions(placement)
    pin_xy = {("PIN", pin["name"]): where["PIN:" + pin["name"]] for pin in placement.pins}
    members = {}
    for net in nets:
        for terminal in net["connections"]:
            members.setdefault(terminal[0], []).append(net["connections"])
    site = placement.site_width
    rows = placement.rows
    occupied = [[] for _ in rows]
    row_of_y = {row.y: i for i, row in enumerate(rows)}
    for placed in kept:
        x0, y0, x1, _ = corner_for_origin(placed.x, placed.y, placed.cell.width,
                                          placed.cell.height, placed.orientation)
        if y0 in row_of_y:
            occupied[row_of_y[y0]].append((x0, x1))
    free = []
    for row, spans in zip(rows, occupied):
        cursor, end, gaps = row.x, row.x + row.count * site, []
        for x0, x1 in sorted(spans):
            if x0 > cursor:
                gaps.append((cursor, x0))
            cursor = max(cursor, x1)
        if end > cursor:
            gaps.append((cursor, end))
        free.append(gaps)
    placed_xy = {name: xy for name, xy in where.items() if name in have}
    added = []
    pending = sorted(new, key=lambda c: c.name)
    while pending:
        progress = []
        for cell in pending:
            points = []
            for connections in members.get(cell.name, ()):
                for terminal in connections:
                    if terminal[0] == "PIN":
                        points.append(pin_xy[terminal])
                    elif terminal[0] in placed_xy:
                        points.append(placed_xy[terminal[0]])
            if not points:
                continue
            target = (sum(p[0] for p in points) / len(points),
                      sum(p[1] for p in points) / len(points))
            index, left = _legal_spot(free, rows, site, cell.width, target)
            _take(free, index, left, cell.width)
            row = rows[index]
            origin = origin_for_corner(left, row.y, cell.width, cell.height, row.orientation)
            added.append(PlacedCell(cell, *origin, row.orientation))
            placed_xy[cell.name] = (left + cell.width / 2, row.y + cell.height / 2)
            progress.append(cell)
        if not progress:
            raise ValueError("fanout buffers with nothing placed to attach to")
        pending = [cell for cell in pending if cell not in progress]
    result = replace(placement, cells=tuple(sorted(kept + added, key=lambda p: p.cell.name)),
                     nets=nets)
    analytic = placement.metrics.get("analytic")
    result.metrics = metrics(result)
    if analytic is not None:
        result.metrics["analytic"] = analytic
    stats = {**stats, "placed_cells": len(added)}
    return result, buffered, stats
