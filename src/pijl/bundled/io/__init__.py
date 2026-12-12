"""Host I/O: a bundled mod with parts that reach out of the circuit.

    KEYBOARD   typed characters, one at a time (char + ready out, ack in)
    CONSOLE    a little text screen (char + write in)
    KEY        1 while a chosen key is held
    WALLCLOCK  a clock in real seconds, not ticks
    RTC        the time of day as buses
    RNG        real random bits on each rising edge of `next`

They're in the part picker under HOST I/O; parts.py says exactly how each behaves.
The board only hears the keyboard after you click a KEYBOARD or a KEY: keys are the
editor's shortcuts until then, and Esc gives them back. Headless, PIJL_IO=stdio
connects KEYBOARD to standard input and CONSOLE to standard error.

Like Displays & Stuff, the parts are added after the project's own part scripts (a
project's part of the same name wins). ui.py is the editor's side: keys go to the
Host while the board has them, and each CONSOLE's screen is drawn on its body.
"""

from __future__ import annotations

from pijl.mods import after_import

from .parts import HOST, PARTS  # noqa: F401  (HOST: for tests and other mods)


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
