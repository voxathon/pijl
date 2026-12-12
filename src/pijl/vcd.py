"""Signal traces as rows of changes, and the Value Change Dump (VCD) format that
GTKWave, Surfer and every HDL simulator read. No pyglet: the editor's waveform panel
(ui/waves.py) and headless runs (`pijl run --vcd`) both use it.

A trace is two lists: ticks, and the value starting at each. A value is the number
the lanes make, -1 if any lane is X (or a mix of X and Z), -2 if every lane is Z
(what the PROBE part records; see parts/templates/debug/probe.py).
"""

from __future__ import annotations

import bisect
import re
import time


def show_value(v, width: int) -> str:
    if v is None:
        return ""
    if v == -1:
        return "X"
    if v == -2:
        return "Z"
    return str(v) if width == 1 else f"{v:0{max(1, -(-width // 4))}X}"


class Row:
    """One signal's trace: its name, lanes, changes and (for the editor) color."""

    __slots__ = ("name", "width", "ticks", "values", "color")

    def __init__(self, name, width, ticks, values, color=(80, 210, 100)) -> None:
        self.name, self.width, self.ticks, self.values, self.color = name, width, ticks, values, color

    def at(self, tick: float):
        i = bisect.bisect_right(self.ticks, tick) - 1
        return self.values[i] if i >= 0 else None


# ---- VCD ------------------------------------------------------------------------------------


def _vcd_id(n: int) -> str:
    chars = []
    n += 1
    while n:
        n, r = divmod(n - 1, 94)
        chars.append(chr(33 + r))
    return "".join(chars)


def _vcd_value(v, width: int) -> str:
    if width == 1:
        return {-1: "x", -2: "z"}.get(v, "1" if v else "0")
    if v == -1:
        return "bx "
    if v == -2:
        return "bz "
    return f"b{v:b} "


def vcd_text(rows: list[Row], scope: str = "pijl", date: str | None = None) -> str:
    """The rows as a Value Change Dump: one tick is one time unit (1 ns), one wire per
    row, named by its probe's label (made unique, spaces as _)."""
    seen: dict[str, int] = {}
    names = []
    for r in rows:
        base = re.sub(r"\s+", "_", r.name.strip()) or "probe"
        seen[base] = seen.get(base, 0) + 1
        names.append(base if seen[base] == 1 else f"{base}_{seen[base]}")
    ids = [_vcd_id(k) for k in range(len(rows))]
    lines = [
        f"$date {date or time.strftime('%Y-%m-%d %H:%M:%S')} $end",
        "$version pijl $end",
        "$comment one tick of the pijl simulation = 1 ns $end",
        "$timescale 1ns $end",
        f"$scope module {re.sub(r'[^A-Za-z0-9_]', '_', scope) or 'pijl'} $end",
    ]
    for r, n, i in zip(rows, names, ids):
        lines.append(f"$var wire {r.width} {i} {n} $end")
    lines += ["$upscope $end", "$enddefinitions $end"]
    changes: dict[int, list[str]] = {}
    for r, i in zip(rows, ids):
        for t, v in zip(r.ticks, r.values):
            changes.setdefault(t, []).append(_vcd_value(v, r.width) + i)
    first = True
    for t in sorted(changes):
        lines.append(f"#{t}")
        if first:
            lines.append("$dumpvars")
            lines += changes[t]
            lines.append("$end")
            first = False
        else:
            lines += changes[t]
    return "\n".join(lines) + "\n"
