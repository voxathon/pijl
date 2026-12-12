"""PROBE: records a signal for the waveform panel (Ctrl+T in the editor). Wire it to
anything; its label is the signal's name there (and in a VCD file). Every change is
kept, from when it was placed or the board opened: the last 200,000 of them.

Its trace is in part.state (kept by the part, never saved): "ticks" and "values",
two lists of the same length, the value starting at each tick. A value is the number
the lanes make, -1 if any lane is X (or a mix of X and Z), -2 if every lane is Z.
"""

import numpy as np

from pijl.logic import ONE, ZERO, Z, codes
from pijl.parts import Look, Mark, Number, PartType

API = 2

KEEP = 200_000  # changes a probe keeps; past it, the oldest half go
X_VALUE, Z_VALUE = -1, -2

# a little square wave on its face, lit while the signal is 1
_WAVE = ((14, 13), (26, 13), (26, 27), (40, 27), (40, 13), (54, 13), (54, 27), (66, 27))


class Probe(PartType):
    kind = "PROBE"
    ins = ("sig",)
    widths = {"sig": "width"}
    settings = {"width": Number(1, 1, 64, unit="lanes", hint="lanes in what it watches")}
    category = "DEBUG"
    look = Look(
        body="PROBE_BODY",
        swatch="PROBE_BODY",
        size=(80, 40),
        titled=False,
        face=tuple(Mark(a, b, radius=2.0, pin="sig") for a, b in zip(_WAVE, _WAVE[1:])),
        face_colors=("PROBE_OFF", "PROBE_ON"),
        pin_labels=False,
    )

    def open(self, part) -> None:
        part.state["ticks"], part.state["values"] = [], []

    def eval(self, ctx, sig):
        c = codes(sig).reshape(len(ctx.parts), -1)
        known = ((c == ZERO) | (c == ONE)).all(axis=1)
        weights = np.uint64(1) << np.arange(c.shape[1], dtype=np.uint64)
        nums = np.bitwise_or.reduce(np.where(c == ONE, weights, np.uint64(0)), axis=1)
        allz = (c == Z).all(axis=1)
        values = np.where(known, nums.astype(object), np.where(allz, Z_VALUE, X_VALUE))
        tick = ctx.tick
        for part, v in zip(ctx.parts, values.tolist()):
            st = part.state
            ticks, vals = st.setdefault("ticks", []), st.setdefault("values", [])
            if vals and vals[-1] == v:
                continue
            ticks.append(tick)
            vals.append(int(v))
            if len(ticks) > KEEP:
                del ticks[: KEEP // 2], vals[: KEEP // 2]

    def sv(self, props, ins, outs, name) -> list[str]:
        return [f"// a probe on {ins[0]}: the editor's waveforms, nothing in hardware"]


def value_at(part, tick: int):
    """A probe's value at `tick` (None before its first)."""
    import bisect

    ticks = part.state.get("ticks") or []
    i = bisect.bisect_right(ticks, tick) - 1
    return part.state["values"][i] if i >= 0 else None


def register(reg):
    reg.add(Probe())
