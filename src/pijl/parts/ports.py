"""IN and OUT: the two parts the engine itself defines.

Inside a macro they are its pins (the flattener removes them and joins the nets
on either side), so their meaning can't be up to a script. On the top-level
board they're a switch and an LED. No script may define a part with a `port`.

Both can be a bus: their width setting is how many lanes (and so is the macro pin
they make).
"""

from __future__ import annotations

from ..logic import ONE, ZERO, Logic
from .contract import MAX_WIDTH, Look, PartType
from .settings import Action, Number


WIDTH = Number(1, 1, MAX_WIDTH, hint="lanes: 2 or more is a bus")
# A bus shows a cell per lane. Lane 0 (bit 0, the least significant) is at the top by
# default, in pin order like a SPLIT's pins. The "msb" action flips that, so the cells
# read like the number does written down: the most significant bit on top. It's kept
# as props["msb"] = True only while it's on (an action, not a setting: a setting's
# default would be written into every IN / OUT of every saved board).
# "compact" (the same way: kept only while on) shows a bus as one block with its
# number in hex instead, its cells gone: shorter, and not clicked lane by lane.
ACTIONS = {
    "msb": Action("Flip bit order (MSB / LSB on top)"),
    "compact": Action("Compact: one hex block / a cell per lane"),
}


def flip(ctx, key: str) -> None:
    """Turn props[key] on where it's off and off where it's on (kept only while on)."""
    for part in ctx.parts:
        if part.props.pop(key, False) is not True:
            part.props[key] = True


class Switch(PartType):
    kind = "IN"
    outs = ("out",)
    settings = {"width": WIDTH}
    actions = ACTIONS
    redraw = ("msb",)

    def action(self, ctx, name) -> None:
        if name in ACTIONS:
            flip(ctx, name)
    widths = {"out": "width"}
    port = "in"
    category = "I/O"
    look = Look(
        narrow=True,
        label="left",
        lit=("SWITCH_OFF", "SWITCH_ON"),
        swatch="SWITCH_ON",
        pin_labels=False,
        cells="out",  # a bus: a switch per lane
    )  # one pin: a tag would only say "out"

    def click(self, part) -> None:
        # No eval: the output keeps whatever the user last set it to.
        pin = part.outputs[0]
        if pin.width == 1:
            pin.state = not pin.state

    def click_cell(self, part, lane: int) -> None:
        pin = part.outputs[0]
        lanes = pin.state.codes.copy()
        lanes[lane] = int(ZERO) if lanes[lane] == int(ONE) else int(ONE)  # (X, Z: on)
        pin.state = Logic.of_codes(lanes)


class Led(PartType):
    kind = "OUT"
    ins = ("in",)
    settings = {"width": WIDTH}
    actions = ACTIONS
    redraw = ("msb",)

    def action(self, ctx, name) -> None:
        if name in ACTIONS:
            flip(ctx, name)
    widths = {"in": "width"}
    port = "out"
    category = "I/O"
    look = Look(
        narrow=True,
        label="right",
        lit=("LED_OFF", "LED_ON"),
        swatch="LED_ON",
        pin_labels=False,
        cells="in",  # a bus: a light per lane
    )


PORTS: tuple[PartType, ...] = (Switch(), Led())
