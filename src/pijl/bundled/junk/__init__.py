"""Junk Drawer: a bundled mod of standard cells, for when you can't be bothered to
build them out of NANDs this time.

    MUX DECODER          picking things
    ADD CMP              arithmetic
    BAND BOR BXOR BNOT   gates across a whole bus
    REG COUNTER          state, on a rising edge of clk

They're in the part picker under JUNK DRAWER; parts.py says exactly how each
behaves. Each has an sv() hook, so a board using them still exports to
SystemVerilog, and its X / Z follow SV's so the export simulates the same.

Like Displays & Stuff, the parts are added after the project's own part scripts (a
project's part of the same name wins), and its one color is added to the theme here.
"""

from __future__ import annotations

from pijl.mods import after_import

from .parts import PARTS


@after_import("pijl.ui.theme")
def _(theme):
    if not hasattr(theme, "JUNK_BODY"):
        theme.JUNK_BODY = ((96, 84, 72), (58, 50, 42))  # (fill, edge): a worn wooden drawer


@after_import("pijl.parts.registry")
def _(m):
    old = m.Registry.load_folder

    def load_folder(self, root):
        old(self, root)
        for t in PARTS:
            if t.kind not in self:  # (the project's own part of that name wins)
                self.add(t)

    m.Registry.load_folder = load_folder
