"""PULLUP / PULLDOWN: what a net reads when nothing else drives it (all Z).

A pull sits inline: `in` and `out` are the same net straight through it (no delay,
either direction), and the pull drives that net weakly. Set its width to pull every
lane of a bus at once (each lane is pulled on its own: a strong driver on some lanes
wins there, the rest read the pull). Any other driver wins over
a pull. Several pulls on one net: only the ones with the highest `priority` count,
and if those disagree it's a conflict (X). Raise one's priority to settle it
(right-click it: Priority).
"""

import numpy as np

from pijl.logic import ONE, ZERO, Logic, codes
from pijl.parts import MAX_WIDTH, Choice, Number, PartType

API = 2


class Pull(PartType):
    ins = ("in",)
    outs = ("out",)
    joins = (("in", "out"),)  # one net through the part...
    weak = ("out",)  # ...which it drives weakly
    widths = {"in": "width", "out": "width"}
    # (the part's context menu) The strongest pull on a net wins; equally strong ones that disagree fight
    settings = {
        "width": Number(1, 1, MAX_WIDTH, unit="lanes", hint="lanes: 2 or more pulls a whole bus"),
        "priority": Choice(
            range(10),
            0,
            labels=("0 (weakest)", *map(str, range(1, 9)), "9 (strongest)"),
        )
    }
    pure = True
    category = "WIRING"

    def __init__(self, kind, level):
        self.kind, self.level = kind, level

    def eval(self, ctx, net):  # (net: what the net reads; a pull doesn't care)
        shape = np.shape(codes(net))
        if len(shape) < 2:  # (one lane)
            return self.level
        return Logic.of_codes(np.full(shape, codes(self.level), np.uint8))  # (every lane)


def register(reg):
    reg.add(Pull("PULLUP", ONE))
    reg.add(Pull("PULLDOWN", ZERO))
