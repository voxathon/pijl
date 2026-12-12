"""The editor's side of Host I/O: while the board has the keyboard, keys go to the Host
(parts.HOST) instead of the editor's shortcuts; and every CONSOLE's screen is drawn on
its body, in world-space text that zooms with the board.

Patched in by __init__.py once pijl.ui.editor is imported.
"""

from __future__ import annotations

from pyglet.window import key

from .parts import COLS, HOST, ROWS

TEXT = (140, 230, 160, 255)  # a CONSOLE's characters
PAD = 10.0  # world units between a CONSOLE's body edge and its text

# pyglet key names -> KEY's setting values (the rest are pyglet's own: "W", "UP", ...)
ALIASES = {"RETURN": "ENTER", "NUM_ENTER": "ENTER", "ENTER": "ENTER",
           "LSHIFT": "SHIFT", "RSHIFT": "SHIFT"}  # fmt: skip


def key_name(symbol: int) -> str:
    name = key.symbol_string(symbol)
    name = ALIASES.get(name, name)
    return name[1:] if len(name) == 2 and name[0] == "_" and name[1].isdigit() else name


def patch(Editor) -> None:
    init = Editor.__init__
    press, release = Editor.on_key_press, Editor.on_key_release
    on_text, on_motion = Editor.on_text, Editor.on_text_motion
    update, move_keys = Editor.update, Editor._move_keys

    def __init__(self, *a, **k):
        self._io_screens = {}  # CONSOLE part -> (screen version, [SDFLabel per line])
        init(self, *a, **k)

        def shown(on: bool) -> None:
            if on:
                self._notice("the circuit has the keyboard: KEYBOARD and KEY hear your keys"
                             " (Esc gives it back)")
            else:
                self._notice("keyboard back to the editor")

        HOST.on_capture = shown

    def on_key_press(self, symbol, modifiers):
        if HOST.captured:
            if symbol == key.ESCAPE:
                HOST.capture(False)
                return
            HOST.held.add(key_name(symbol))
            if symbol == key.BACKSPACE:
                HOST.type("\b")
            return  # (not a shortcut while the circuit has the keyboard)
        return press(self, symbol, modifiers)

    def on_key_release(self, symbol, modifiers):
        if HOST.captured:
            HOST.held.discard(key_name(symbol))
            return
        return release(self, symbol, modifiers)

    def on_text_(self, text):
        if HOST.captured:
            HOST.type(text)
            return
        return on_text(self, text)

    def on_text_motion(self, motion, select=False):
        if HOST.captured:
            return
        return on_motion(self, motion, select)

    def _move_keys(self, dt):
        if HOST.captured:
            return  # (WASD are the circuit's now, not the view's)
        return move_keys(self, dt)

    def update_(self, dt):
        update(self, dt)
        _draw_screens(self)

    Editor.__init__ = __init__
    Editor.on_key_press = on_key_press
    Editor.on_key_release = on_key_release
    Editor.on_text = on_text_
    Editor.on_text_motion = on_text_motion
    Editor._move_keys = _move_keys
    Editor.update = update_


def _draw_screens(editor) -> None:
    """Each live CONSOLE's lines, on its body: made when its screen changes, moved
    with it every frame (a handful of labels: cheap)."""
    screens = editor._io_screens
    live = {}
    for part, view in editor.part_views.items():
        if part.type.kind == "CONSOLE" and "screen" in part.state:
            live[part] = view
    for part in list(screens):
        if part not in live:
            for label in screens.pop(part)[1]:
                label.delete()
    text = editor.text
    for part, view in live.items():
        screen = part.state["screen"]
        size = _size(text, view.w)
        version, labels = screens.get(part, (None, []))
        if version != screen.version or len(labels) != ROWS:
            for label in labels:
                label.delete()
            lines = (screen.lines + [""] * ROWS)[:ROWS]
            labels = [text.label(line, 0.0, 0.0, size, TEXT, "left") for line in lines]
            screens[part] = (screen.version, labels)
        line_h = size * 96 / 72 * 1.2
        top = view.y + view.h - PAD - line_h / 2
        for i, label in enumerate(labels):
            label.move_to(view.x + PAD, top - i * line_h)
            if label.lifted != view.lifted:
                label.lifted = view.lifted


def _size(text, width: float) -> float:
    """The text size at which COLS characters fill a body `width` wide."""
    return 10.0 * (width - 2 * PAD) / text.width("M" * COLS, 10.0)
