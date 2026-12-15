"""CONST: a fixed value, driven strongly. Tie an input high or low, or feed a bus a
number (an opcode, a mask, an address) without an IN switch that turns into a module
port when it's exported.

Right-click it to set the width and the value. The value is typed like a Python
number: 42, 0x2A, 0b101010, 0o52, with _ allowed between digits (0xDEAD_BEEF). A
negative value is two's complement (-1 is all ones), and bits past the width are
dropped. A bus shows its value as a column of cells, lane 0 on top (Flip bit order
puts the most significant bit there instead; Compact shows it as one block, in hex);
a one-lane CONST is lit while it's 1.

Unlike a PULLUP / PULLDOWN it drives strongly: another strong driver on its net is a
fight (X), not a quiet override. In SystemVerilog it's `assign out = 8'h2a;`.
"""

import numpy as np

from pijl.logic import Logic
from pijl.parts import MAX_WIDTH, Action, Look, Number, PartType, Text

API = 2


def value_of(text: str) -> int:
    """The number a value setting stands for (ValueError if it isn't one)."""
    try:
        return int(text.strip(), 0)
    except ValueError:
        raise ValueError(f"{text!r} isn't a number (42, 0x2A, 0b101010, -1)") from None


class Value(Text):
    """A Text setting that has to read as a number (see value_of)."""

    def parse(self, value) -> str:
        text = super().parse(value).strip()
        value_of(text)
        return text


def lanes(props) -> int:
    return props.get("width", 1)


def masked(props) -> int:
    """The value as the part drives it: cut to its width (two's complement if negative)."""
    return value_of(props.get("value", "0")) & ((1 << lanes(props)) - 1)


class Const(PartType):
    kind = "CONST"
    title = "K"  # (the narrow body has room for three letters, like CLK)
    outs = ("out",)
    widths = {"out": "width"}
    settings = {
        "width": Number(1, 1, MAX_WIDTH, unit="lanes", hint="lanes: 2 or more is a bus"),
        "value": Value(
            "0", max_len=24, hint="42, 0x2A, 0b101010, -1 (all ones); bits past the width are dropped"
        ),
    }
    actions = {
        "msb": Action("Flip bit order (MSB / LSB on top)"),
        "compact": Action("Compact: one hex block / a cell per lane"),
    }
    redraw = ("msb",)
    category = "WIRING"
    look = Look(
        narrow=True,
        label="left",
        lit=("CONST_OFF", "CONST_ON"),
        swatch="CONST_ON",
        pin_labels=False,
        cells="out",
        face_colors=("CONST_FACE_OFF", "CONST_FACE_ON"),
    )

    def eval(self, ctx):
        # (not pure: the output comes from props, which a pure eval mustn't read)
        width = lanes(ctx.parts[0].props)  # (one batch is one layout: one width)
        values = np.array([masked(p) for p in ctx.props], dtype=np.uint64)
        if width == 1:
            return values.astype(bool)
        return Logic.of_ints(values, width)

    def action(self, ctx, name) -> None:
        if name in self.actions:  # (kept only while it's on, like IN / OUT's)
            for part in ctx.parts:
                if part.props.pop(name, False) is not True:
                    part.props[name] = True

    def sv(self, props, ins, outs, name) -> list[str]:
        width = lanes(props)
        return [f"assign {outs[0]} = {width}'h{masked(props):x};"]


def register(reg):
    reg.add(Const())
