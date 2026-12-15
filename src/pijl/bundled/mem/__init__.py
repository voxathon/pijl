"""Memory: a bundled mod with ROM and RAM parts, and the editor's memory panel.

    ROM   addr in, data out; its words are saved in the board
    RAM   addr, din, we, clk in; dout out; writes on clk's rising edge
    DPRAM two such ports (a and b) on one memory and one clock
    REGFILE  registers: up to 4 read ports, 1 or 2 write ports, optional zero r0
    PLA   in, out: a programmable logic array, its product terms an espresso table

They're in the part picker under MEMORY; parts.py says exactly how each behaves.
"Show contents" (right-click) opens the memory panel along the right edge: a live
hex view of the words, with the address being read marked, and, for a ROM, its
program in assembly. The instruction set is defined in the source itself (#ruledef,
see pijl.asm); the panel assembles as you type and marks the line being run. Files
come in and go out with "Load from a file..." / "Save to a file..." (hex, Intel HEX,
Logisim, raw binary; see pijl.memfile). `pijl asm` assembles from the command line.

Like Displays & Stuff, the parts are added after the project's own part scripts (a
project's part of the same name wins). The looks' colors are added to the theme
here; ui.py is the rest of the editor's side.
"""

from __future__ import annotations

from pijl.mods import after_import

from .parts import MEM, PARTS  # noqa: F401  (MEM: for tests and other mods)

# (fill, edge) for bodies, single colors for face marks; theme.py style
COLORS = {
    "MEM_ROM_BODY": ((46, 42, 50), (186, 150, 72)),  # ceramic, with a gold edge
    "MEM_ROM_OFF": (64, 58, 92),  # the quartz window, dark
    "MEM_ROM_ON": (176, 118, 255),  # ... lit (UV)
    "MEM_RAM_BODY": ((24, 92, 58), (186, 150, 72)),  # a circuit board, gold edge
    "MEM_RAM_OFF": (20, 24, 26),  # its chips
    "MEM_RAM_ON": (100, 236, 150),  # ... the ones being touched
    "MEM_DPRAM_BODY": ((28, 62, 124), (186, 150, 72)),  # a blue board (video memory)
    "MEM_DPRAM_ON": (110, 200, 255),
    "MEM_RF_BODY": ((92, 30, 44), (186, 150, 72)),  # a CPU core: burgundy, gold edge
    "MEM_RF_OFF": (40, 18, 24),  # its register cells
    "MEM_RF_ON": (255, 176, 80),  # ... just written
    "MEM_PLA_BODY": ((30, 30, 34), (186, 150, 72)),  # black plastic, like a PAL
    "MEM_PLA_OFF": (58, 40, 52),  # its term lamps
    "MEM_PLA_ON": (255, 112, 160),  # ... the terms that are 1
}


@after_import("pijl.ui.theme")
def _(m):
    for name, value in COLORS.items():
        if not hasattr(m, name):
            setattr(m, name, value)


@after_import("pijl.parts.registry")
def _(m):
    old = m.Registry.load_folder

    def load_folder(self, root):
        old(self, root)
        for t in PARTS:
            if t.kind not in self:  # (the project's own part of that name wins)
                self.add(t)

    m.Registry.load_folder = load_folder


@after_import("pijl.ui.editor")
def _(m):
    from . import ui

    ui.patch(m.Editor)
