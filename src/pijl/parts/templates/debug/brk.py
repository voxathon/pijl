"""BREAK: a breakpoint. Wire it to any signal; when the signal does what it's set to
watch for, the editor pauses the run after that tick and says which breakpoint and
why (Space resumes, . steps a tick). Headless runs don't stop for it.

What it watches for (right-click): the signal rising (becoming non-zero, for a
bus), falling (becoming 0), changing at all, or becoming a value you give. It fires
on the change, never just for staying that way, and not for the levels it powers on
with. Its lamp lights while the run is paused on it. Off: it never fires.
"""

import numpy as np

from pijl.logic import Logic, codes, ints
from pijl.parts import Choice, Look, Mark, Number, PartType, Toggle

API = 2

WHEN = ("rises", "falls", "changes", "becomes")


class Break(PartType):
    kind = "BREAK"
    ins = ("cond",)
    widths = {"cond": "width"}
    settings = {
        "when": Choice(values=WHEN, default="rises", label="Stop when it",
                       labels=("rises", "falls", "changes", "becomes the value...")),
        "value": Number(0, 0, 2**63 - 1, label="The value", slider=False,
                        hint='for "becomes the value"'),
        "width": Number(1, 1, 64, unit="lanes", hint="lanes in what it watches"),
        "on": Toggle(True, label="On"),
    }  # fmt: skip
    category = "DEBUG"
    look = Look(
        body="BREAK_BODY",
        swatch="BREAK_BODY",
        size=(100, 40),
        face=(Mark((88.0, 30.0), radius=4.0),),
        face_colors=("BREAK_OFF", "BREAK_ON"),
        pin_labels=False,
    )

    def eval(self, ctx, cond):
        c = codes(cond)  # (one lane: one value a part, not a bus of lanes)
        values, known = ints(Logic.of_codes(c.reshape(len(ctx.parts), -1)))
        for part, v, k in zip(ctx.parts, values.tolist(), known.tolist()):
            st = part.state
            now = (int(v), bool(k))
            was = st.get("was")
            st["was"] = now
            if was is None or was == now or not part.props.get("on", True):
                continue  # (its first look, nothing new, or switched off)
            why = _fires(part.props, was, now)
            if why:
                st["hit"] = ctx.tick
                part.stop(why)

    def sv(self, props, ins, outs, name) -> list[str]:
        return [f"// a breakpoint on {ins[0]}: the editor's, nothing in hardware"]

    def face(self, ctx, cond):
        return np.array([p.state.get("hit") == ctx.tick for p in ctx.parts], bool)


def _fires(props, was, now) -> str:
    """Why a change from `was` to `now` ((value, known)) stops the run, or ""."""
    when = props.get("when", "rises")
    w = int(props.get("width", 1))
    (v0, k0), (v1, k1) = was, now
    shown = (f"{v1:#x}" if w > 4 else str(v1)) if k1 else "unknown"
    if when == "rises" and k1 and v1 and not (k0 and v0):
        return "rose" if w == 1 else f"became {shown}"
    if when == "falls" and k1 and not v1 and not (k0 and not v0):
        return "fell" if w == 1 else "became 0"
    if when == "changes":
        return f"changed to {shown}"
    if when == "becomes" and k1 and v1 == int(props.get("value", 0)):
        return f"became {shown}"
    return ""


def register(reg):
    reg.add(Break())
