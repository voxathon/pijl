"""The editor's side of Memory: the text on ROM and RAM bodies (what they are, how
big, and what's being read), the memory panel (panel.py) and the file prompts.

The panel follows one memory part, by uid (an undo may rebuild the part). While
its ASM editor has the keyboard (click in it; Esc or a click on the board gives it
back), keys type there instead of being the editor's shortcuts (Ctrl+S still
saves). A moment after the typing stops the source is assembled; the source is
always kept in the ROM's props, the words only when it assembled cleanly, so a
broken edit never stops a running board. One spell of typing is one undo step.

In HEX, click a word to type a new one (hex digits; it's written when the word is
full, or on Enter / Tab / an arrow key, which also move on; Esc drops it). A ROM's
words go into its props: one spell of editing is one undo step. A ROM written in
assembly isn't edited here (its words come from the program). A RAM's running
contents change, as a write would: "Keep contents" makes them its starting ones.

Patched in by __init__.py once pijl.ui.editor is imported.
"""

from __future__ import annotations

import time
from pathlib import Path

from pijl import asm, memfile

from . import pla
from .panel import C_ERROR, C_PC, MemPanel
from .parts import MEM, Ram, dbits_of, planes_of, size_of, stored, words_of

ROM_TEXT = (226, 196, 128, 255)  # gold lettering on the ceramic
RAM_TEXT = (214, 240, 222, 255)  # silkscreen white on the board
DIM = 0.62  # the readout, a little dimmer than the name
TITLE_SIZE, INFO_SIZE = 11.0, 8.5  # pt at zoom 1
ASSEMBLE_WAIT = 0.35  # seconds after the last keystroke
SOURCE_SUFFIXES = (".asm", ".s", ".pasm")
KINDS = ("ROM", "RAM", "DPRAM", "REGFILE", "PLA")
PLA_SUFFIXES = (".pla", ".txt")
PLA_TEXT = (232, 226, 214, 255)  # a PAL's white print
RF_TEXT = (255, 226, 190, 255)  # cream on burgundy
CELL_SIZE = 8.0

TEMPLATE = """\
; This ROM's program, in assembly. The instruction set is yours: each rule
; below is `pattern => bits`. Change them to match your CPU (pydoc pijl.asm).
; It assembles as you type; the line being run is marked while the board runs.

#ruledef {
    nop             => 0x00
    lda #{v: u8}    => 0x10 @ v      ; A = v
    lda {a: u8}     => 0x11 @ a      ; A = memory[a]
    sta {a: u8}     => 0x12 @ a      ; memory[a] = A
    add #{v: u8}    => 0x20 @ v
    sub #{v: u8}    => 0x21 @ v
    out             => 0x30          ; A to the output
    jmp {a: u8}     => 0x40 @ a
    jz {a: u8}      => 0x41 @ a      ; jump if A is 0
    hlt             => 0xFF
}

start:
    lda #10
loop:
    out
    sub #1
    jz done
    jmp loop
done:
    hlt
"""


def pla_template(ibits: int, obits: int) -> str:
    """A PLA's starter text: how a row reads, for its own sizes."""
    example = "1" + "-" * (ibits - 1) + " " + "1" + "0" * (obits - 1)
    return (f"# This PLA's table: {ibits} input bits, {obits} output bits.\n"
            "# One product term a line: the inputs, then the outputs it drives.\n"
            "#   inputs (msb first): 1 / 0 the term needs that bit, - don't care\n"
            "#   outputs (msb first): 1 the term drives it, 0 it doesn't\n"
            "# An output is 1 when any of its terms is. For example, uncomment:\n"
            f"# {example}\n")  # fmt: skip


def pla_sizes(props) -> tuple[int, int]:
    return int(props.get("ibits", 8)), int(props.get("obits", 8))


def pla_readout(part) -> str:
    """'t0 t3' for the terms that are 1 ('-': none); 'table X' if it doesn't read."""
    if not planes_of(part).ok:
        return "table X"
    fired = part.state.get("fired", ())
    if not fired:
        return "-"
    shown = " ".join(f"t{t}" for t in fired[:4])
    return shown + (f" +{len(fired) - 4}" if len(fired) > 4 else "")


def capacity(props) -> str:
    """'256x8', '4Kx16', '64Kx8'."""
    n, w = size_of(props), dbits_of(props)
    words = f"{n >> 10}K" if n >= 1024 else str(n)
    return f"{words}x{w}"


def readout(part) -> str:
    """'@1F 7E' for the address being read and its word; '@?' while it's unknown. A
    DPRAM: both ports' addresses, 'a@1F b@20'."""
    if part.type.kind == "DPRAM":
        ad = max(1, -(-int(part.props.get("abits", 8)) // 4))
        both = [part.state.get(k) for k in ("addr", "addr_b")]
        return " ".join(f"{p}@{'?' if a is None else f'{a:0{ad}X}'}" for p, a in zip("ab", both))
    a = part.state.get("addr")
    if a is None:
        return "@?"
    words, known = words_of(part)
    ad = max(1, -(-int(part.props.get("abits", 8)) // 4))
    dd = max(1, -(-dbits_of(part.props) // 4))
    if a >= len(words):
        return "@?"
    if known is not None and not known[a]:
        return f"@{a:0{ad}X} {'X' * dd}"
    return f"@{a:0{ad}X} {int(words[a]):0{dd}X}"


def resolve(project_path, text: str) -> Path:
    """A typed path: relative ones are in the project's folder."""
    if not text.strip():
        raise ValueError("type a file name")
    p = Path(text.strip()).expanduser()
    return p if p.is_absolute() else Path(project_path) / p


class Session:
    """The panel's state that isn't drawing: which part, the last assembly."""

    def __init__(self, panel: MemPanel, uid: int) -> None:
        self.panel = panel
        self.uid = uid
        self.seen = None  # the editor text as of the last frame
        self.due = 0.0  # when to assemble (0: nothing pending)
        self.recorded = False  # this spell of typing has its undo step already
        self.template = False  # the editor shows the starter text, untouched
        self.result: asm.Result | pla.Planes | None = None
        self.result_for = None  # (source, dbits) the result is for
        self.dragging = False
        self.hex_recorded = False  # this spell of HEX editing has its undo step already


def patch(Editor) -> None:
    from pyglet.window import key, mouse

    import pijl.ui.editor as E

    Mode = E.Mode
    init, update = Editor.__init__, Editor.update
    press, on_text, on_motion = Editor.on_key_press, Editor.on_text, Editor.on_text_motion
    m_press, m_drag, m_release = Editor.on_mouse_press, Editor.on_mouse_drag, Editor.on_mouse_release
    m_scroll, move_keys, resize = Editor.on_mouse_scroll, Editor._move_keys, Editor.on_resize
    board_right, toggle_sv = Editor._board_right, Editor._toggle_sv_panel

    def typing(self) -> bool:
        s = self._mem
        return s is not None and s.panel.focused and self.mode is not Mode.PROMPT

    def hex_typing(self) -> bool:
        s = self._mem
        return s is not None and s.panel.edit is not None and self.mode is not Mode.PROMPT

    def __init__(self, *a, **k):
        self._mem_labels = {}  # part -> (its texts, [SDFLabel, ...])
        self._mem: Session | None = None
        init(self, *a, **k)
        MEM.ui = lambda name, parts: _action(self, name, parts)

    def update_(self, dt):
        update(self, dt)
        _draw_labels(self)
        _update_panel(self)

    def on_key_press(self, symbol, modifiers):
        if hex_typing(self):
            panel = self._mem.panel
            ctrl = modifiers & (key.MOD_CTRL | key.MOD_COMMAND)
            step = {key.RETURN: 1, key.ENTER: 1, key.NUM_ENTER: 1, key.RIGHT: 1, key.LEFT: -1,
                    key.DOWN: panel.per_row, key.UP: -panel.per_row}.get(symbol)  # fmt: skip
            if symbol == key.TAB:
                step = -1 if modifiers & key.MOD_SHIFT else 1
            if symbol == key.ESCAPE:
                end_edit(self, write=False)
            elif step is not None:
                move_edit(self, step)
            elif symbol == key.BACKSPACE:
                a, text = panel.edit
                panel.edit = (a, text[:-1])
            elif symbol == key.DELETE:
                panel.edit = (panel.edit[0], "")
            elif ctrl and symbol == key.S:
                end_edit(self)
                return press(self, symbol, modifiers)
            panel._place_marks()
            return True  # (not a shortcut while a word is being typed in)
        if typing(self):
            panel = self._mem.panel
            ctrl = modifiers & (key.MOD_CTRL | key.MOD_COMMAND)
            if symbol == key.ESCAPE:
                panel.focus(False)
            elif symbol == key.TAB:
                panel.caret.on_text("    ")
                panel.after_edit()
            elif ctrl and symbol == key.A:
                panel.caret.select_all()
            elif ctrl and symbol == key.S:
                return press(self, symbol, modifiers)
            return True  # (not a shortcut while the editor has the keyboard)
        return press(self, symbol, modifiers)

    def on_text_(self, text):
        if hex_typing(self):
            for ch in text:
                type_digit(self, ch)
            return
        if typing(self):
            self._mem.panel.caret.on_text(text)
            self._mem.panel.after_edit()
            return
        return on_text(self, text)

    def on_text_motion(self, motion, select=False):
        if hex_typing(self):
            return  # (on_key_press moved it)
        if typing(self):
            self._mem.panel.caret.on_text_motion(motion, select)
            self._mem.panel.after_edit()
            return
        return on_motion(self, motion, select)

    def on_mouse_press(self, x, y, button, modifiers):
        s = self._mem
        if s is not None and self.mode is Mode.IDLE and s.panel.contains(x, y):
            what = s.panel.hit(x, y)
            if button == mouse.LEFT:
                if what == "close":
                    _close(self)
                elif what and what.startswith("tab:"):
                    end_edit(self)
                    s.panel.set_mode(what[4:])
                elif what == "gutter":
                    toggle_break(self, s.panel.line_at(y) + 1)
                elif what == "text" and s.panel.mode == "hex":
                    a = s.panel.word_at(x, y)
                    if a is None:
                        end_edit(self)
                    else:
                        start_edit(self, a)
                elif what == "text" and s.panel.mode == "asm":
                    if not s.panel.focused:
                        s.panel.focus(True)
                        s.recorded = False
                    s.panel.caret.on_mouse_press(x, y, button, modifiers)
                    s.dragging = True
                    s.panel.after_edit()
            return
        if s is not None and s.panel.focused:
            s.panel.focus(False)
        if s is not None and s.panel.edit is not None:
            end_edit(self)  # (a click on the board: what was typed is written)
        return m_press(self, x, y, button, modifiers)

    def on_mouse_drag(self, x, y, dx, dy, buttons, modifiers):
        s = self._mem
        if s is not None and s.dragging:
            s.panel.caret.on_mouse_drag(x, y, dx, dy, buttons, modifiers)
            s.panel.after_edit()
            return
        return m_drag(self, x, y, dx, dy, buttons, modifiers)

    def on_mouse_release(self, x, y, button, modifiers):
        s = self._mem
        if s is not None and s.dragging:
            s.dragging = False
            return
        return m_release(self, x, y, button, modifiers)

    def on_mouse_scroll(self, x, y, scroll_x, scroll_y):
        s = self._mem
        if s is not None and self.mode is not Mode.PROMPT and s.panel.contains(x, y):
            if scroll_y:
                s.panel.scroll_by(scroll_y)
            return
        return m_scroll(self, x, y, scroll_x, scroll_y)

    def _move_keys(self, dt):
        if typing(self) or hex_typing(self):
            return  # (WASD are letters now)
        return move_keys(self, dt)

    def _board_right(self):
        right = board_right(self)
        return min(right, self._mem.panel.x) if self._mem is not None else right

    def on_resize(self, width, height):
        resize(self, width, height)
        if self._mem is not None:
            self._mem.panel.resize(width, height, E.BAR_H)

    def _toggle_sv_panel(self):
        if self.sv_panel is None and self._mem is not None:
            _close(self)  # (one panel on the right at a time)
        return toggle_sv(self)

    Editor.__init__ = __init__
    Editor.update = update_
    Editor.on_key_press = on_key_press
    Editor.on_text = on_text_
    Editor.on_text_motion = on_text_motion
    Editor.on_mouse_press = on_mouse_press
    Editor.on_mouse_drag = on_mouse_drag
    Editor.on_mouse_release = on_mouse_release
    Editor.on_mouse_scroll = on_mouse_scroll
    Editor._move_keys = _move_keys
    Editor._board_right = _board_right
    Editor.on_resize = on_resize
    Editor._toggle_sv_panel = _toggle_sv_panel


PATCHED = ("__init__", "update", "on_key_press", "on_text", "on_text_motion", "on_mouse_press",
           "on_mouse_drag", "on_mouse_release", "on_mouse_scroll", "_move_keys",
           "_board_right", "on_resize", "_toggle_sv_panel")  # fmt: skip


# ---- actions ------------------------------------------------------------------------------


def _action(editor, name: str, parts: list) -> None:
    if not parts:
        return
    if name == "show":
        open_panel(editor, parts[0])
    elif name == "import":
        (_pla_import_prompt if parts[0].type.kind == "PLA" else _import_prompt)(editor, parts)
    elif name == "export":
        (_pla_export_prompt if parts[0].type.kind == "PLA" else _export_prompt)(editor, parts[0])


def _label_of(part) -> str:
    return getattr(part, "label", "") or ""


def open_panel(editor, part) -> None:
    import pijl.ui.editor as E

    if editor.sv_panel is not None:
        editor._toggle_sv_panel()
    if editor._mem is None:
        panel = MemPanel(editor.hud, editor, editor.width, editor.height, E.BAR_H,
                         editor._pixel_ratio())  # fmt: skip
        editor._mem = Session(panel, part.uid)
    s = editor._mem
    s.uid = part.uid
    s.result, s.result_for, s.due = None, None, 0.0
    s.panel.edit = None
    s.panel.focus(False)
    if part.type.kind == "PLA":
        s.panel.set_title(_title(part), can_asm=True, text_only=True)
        source = _pla_source(part)
        s.template = not source
        s.panel.set_source(source or pla_template(*pla_sizes(part.props)))
        s.seen = s.panel.source
        return
    rom = part.type.kind == "ROM"
    s.panel.set_title(_title(part), can_asm=rom)
    source = part.props.get("source", "") if rom else ""
    s.template = rom and not source
    s.panel.set_source(source or (TEMPLATE if rom else ""))
    s.seen = s.panel.source
    s.panel.set_mode("asm" if rom and (source or not part.props.get("data")) else "hex")


def _close(editor) -> None:
    if editor._mem is not None:
        editor._mem.panel.delete()
        editor._mem = None


def _title(part) -> str:
    label = _label_of(part)
    if part.type.kind == "PLA":
        i, o = pla_sizes(part.props)
        return f"PLA {i} in, {o} out" + (f"  {label}" if label else "")
    return f"{part.type.kind} {capacity(part.props)}" + (f"  {label}" if label else "")


def _part(editor):
    s = editor._mem
    part = editor.circuit.part_by_uid.get(s.uid) if s is not None else None
    if part is None or not part.live or part.type.kind not in KINDS:
        return None
    return part


def toggle_break(editor, line: int) -> None:
    """Set or clear the breakpoint on source line `line` (1-based) of the panel's ROM:
    the run stops when the ROM's address moves to that line's first word."""
    s, part = editor._mem, _part(editor)
    if part is None or part.type.kind != "ROM":
        return
    breaks = [list(b) for b in part.props.get("breaks") or []]
    if any(n == line for n, _a in breaks):
        breaks = [b for b in breaks if b[0] != line]
        editor._notice(f"breakpoint on line {line} cleared")
    else:
        addr = _first_address(s.result, line) if s.result is not None else None
        if addr is None:
            editor._notice(f"line {line} makes no words: nothing to stop at")
            return
        breaks.append([line, addr])
        editor._notice(f"breakpoint on line {line} (address {addr:#x})")
    part.props["breaks"] = sorted(breaks)
    _record(editor, part)


# ---- HEX editing ------------------------------------------------------------------------


def hex_editable(part) -> str | None:
    """Why this part's words can't be typed in HEX (None: they can)."""
    if part.type.kind == "ROM" and part.props.get("source", ""):
        return "this ROM's words come from its program: change them in ASM"
    return None


def start_edit(editor, a: int) -> None:
    """Start typing word `a` (the word typed so far is written first)."""
    s, part = editor._mem, _part(editor)
    if part is None:
        return
    why = hex_editable(part)
    if why:
        editor._notice(why)
        return
    if s.panel.edit is not None:
        if not end_edit(editor):
            return
    else:
        s.hex_recorded = False  # (a new spell of editing: a new undo step)
    s.panel.edit = (a, "")
    s.panel.reveal(a)
    s.panel._place_marks()


def type_digit(editor, ch: str) -> None:
    """One typed character: a hex digit goes in; a full word is written, on to the next."""
    panel = editor._mem.panel
    if ch not in "0123456789abcdefABCDEF" or panel.edit is None:
        return
    a, text = panel.edit
    if len(text) < panel.digits:
        panel.edit = (a, text + ch.upper())
    if len(panel.edit[1]) >= panel.digits:
        move_edit(editor, 1)
    panel._place_marks()


def move_edit(editor, step: int) -> None:
    """Write the word being typed (if any digits were) and type the one `step` away."""
    panel = editor._mem.panel
    a = panel.edit[0]
    if not end_edit(editor):
        return
    b = a + step
    if 0 <= b < panel.n_words:
        panel.edit = (b, "")
        panel.reveal(b)
    else:
        panel.edit = (a, "")  # (at an end: stay on it)
    panel._place_marks()


def end_edit(editor, write: bool = True) -> bool:
    """Stop typing in HEX, writing the digits typed (unless `write` is off). False, and
    still typing, if they don't fit the word."""
    s = editor._mem
    if s is None or s.panel.edit is None:
        return True
    a, text = s.panel.edit
    part = _part(editor)
    if write and text and part is not None:
        bits, v = dbits_of(part.props), int(text, 16)
        if v >> bits:
            editor._report(f"{text} doesn't fit in {bits} bits")
            return False
        write_word(editor, part, a, v)
    s.panel.edit = None
    s.panel._place_marks()
    return True


def write_word(editor, part, a: int, v: int) -> None:
    """Word `a` of a memory part is `v` now: a ROM's in its props (one undo step a spell
    of editing), a RAM's while it runs (as if written)."""
    s = editor._mem
    if isinstance(part.type, Ram):
        mem, known = Ram._memory(part)
        mem[a], known[a] = v, True
        return
    words = stored(part).copy()
    if int(words[a]) == v:
        return
    words[a] = v
    part.props["data"] = memfile.encode(words, dbits_of(part.props))
    part.props["source"] = ""
    _record(editor, part, amend=s is not None and s.hex_recorded)
    if s is not None:
        s.hex_recorded = True


def _first_address(res: asm.Result, line: int) -> int | None:
    starts = [a for a, n, no in res.listing if no == line and n]
    return min(starts) if starts else None


def _rebreak(part, res: asm.Result) -> None:
    """After a clean assembly: the breakpoints' addresses again (lines that make no
    words any more keep their dot, with no address to stop at)."""
    old = part.props.get("breaks") or []
    new = [[n, a if (a := _first_address(res, n)) is not None else -1] for n, _ in old]
    if new != [list(b) for b in old]:
        part.props["breaks"] = new


def _record(editor, part, amend: bool = False) -> None:
    from pijl.ui.views import Touched

    Touched.part(part.uid)
    editor._record(amend=amend)


def _import_prompt(editor, parts: list) -> None:
    from pijl.ui.prompt import Prompt

    part = parts[0]
    rom = part.type.kind == "ROM"
    kinds = "hex, Intel HEX, Logisim or raw binary" + (", or assembly (.asm)" if rom else "")
    p = Prompt(
        editor.hud, editor.width, editor.height,
        f"Load {_title(part)} from a file",
        text="", max_len=300,
        message=f"{kinds}\nfrom {editor.project.name}/ (or type a full path)",
        hint="Enter: load   Esc: cancel",
    )  # fmt: skip

    def enter(p) -> None:
        try:
            path = resolve(editor.project.path, p.text)
            if rom and path.suffix.lower() in SOURCE_SUFFIXES:
                note = load_source(editor, parts, path.read_text())
            else:
                note = load_words(editor, parts, path)
        except (OSError, ValueError) as e:
            p.set_hint(str(e), danger=True)
            return
        editor._close_prompt()
        editor._notice(f"loaded {path.name}: {note}")

    editor._open_prompt(p, enter)


def load_words(editor, parts, path) -> str:
    """Load a words file into memory parts (one undo step each)."""
    notes = set()
    for part in parts:
        bits, size = dbits_of(part.props), size_of(part.props)
        words, fmt = memfile.read_words(path, bits)
        cut = len(words) > size
        part.props["data"] = memfile.encode(words[:size], bits)
        if part.type.kind == "ROM":
            part.props["source"] = ""  # (the source doesn't say these words any more)
        notes.add(f"{min(len(words), size)} words ({fmt})"
                  + (f", {len(words) - size} past the end left out" if cut else ""))  # fmt: skip
        _record(editor, part)
    _reopen(editor, parts)
    return "; ".join(sorted(notes))


def load_source(editor, parts, source: str) -> str:
    """Load assembly into ROMs: kept as their source, and their words if it assembles."""
    note = ""
    for part in parts:
        res = _assemble(editor, source, dbits_of(part.props))
        problems = _problems(res, part)
        part.props["source"] = source
        if not problems:
            part.props["data"] = memfile.encode(res.array(size_of(part.props)),
                                                dbits_of(part.props))  # fmt: skip
            _rebreak(part, res)
            note = f"assembled, {res.size} words"
        else:
            line, msg = problems[0]
            note = f"kept the source; it doesn't assemble yet (line {line}: {msg})"
        _record(editor, part)
    _reopen(editor, parts)
    return note


def _reopen(editor, parts) -> None:
    s = editor._mem
    if s is not None and s.uid in {p.uid for p in parts}:
        part = _part(editor)
        if part is not None:
            open_panel(editor, part)


def _export_prompt(editor, part) -> None:
    from pijl.ui.prompt import Prompt

    rom = part.type.kind == "ROM"
    source = part.props.get("source", "") if rom else ""
    base = (_label_of(part) or part.type.kind.lower()).replace(" ", "_")
    p = Prompt(
        editor.hud, editor.width, editor.height,
        f"Save {_title(part)} to a file",
        text=f"{base}.hex", max_len=300,
        message=(".hex: plain hex   .bin: raw binary" + ("   .asm: its source" if source else "")
                 + f"\ninto {editor.project.name}/ (or type a full path)"),
        hint="Enter: save   Esc: cancel",
    )  # fmt: skip

    def enter(p) -> None:
        try:
            path = resolve(editor.project.path, p.text)
            fmt = save_to(part, path)
        except (OSError, ValueError) as e:
            p.set_hint(str(e), danger=True)
            return
        editor._close_prompt()
        editor._notice(f"saved {_title(part)} to {path.name} ({fmt})")

    editor._open_prompt(p, enter)


def save_to(part, path: Path) -> str:
    """Write a memory part's words (or a ROM's source, for .asm) to `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() in SOURCE_SUFFIXES:
        source = part.props.get("source", "")
        if not source:
            raise ValueError("this memory has no source: save .hex or .bin")
        path.write_text(source)
        return "assembly"
    words, _ = words_of(part)
    return memfile.write_words(path, words, dbits_of(part.props))


def _pla_import_prompt(editor, parts: list) -> None:
    from pijl.ui.prompt import Prompt

    p = Prompt(
        editor.hud, editor.width, editor.height,
        f"Load {_title(parts[0])} from a file",
        text="", max_len=300,
        message=f"an espresso .pla table\nfrom {editor.project.name}/ (or type a full path)",
        hint="Enter: load   Esc: cancel",
    )  # fmt: skip

    def enter(p) -> None:
        try:
            path = resolve(editor.project.path, p.text)
            note = load_table(editor, parts, path.read_text())
        except (OSError, ValueError, UnicodeDecodeError) as e:
            p.set_hint(str(e), danger=True)
            return
        editor._close_prompt()
        editor._notice(f"loaded {path.name}: {note}")

    editor._open_prompt(p, enter)


def load_table(editor, parts, text: str) -> str:
    """Load a table into PLAs (one undo step): a .i / .o it declares sets their sizes."""
    if "\0" in text:
        raise ValueError("that's not a text file")
    want = dict(zip(("ibits", "obits"), pla.declared(text)))
    uids = [p.uid for p in parts]
    for key, n in want.items():
        if n is None:
            continue
        top = parts[0].type.settings[key].max
        if not 1 <= n <= top:
            what = "input" if key == "ibits" else "output"
            raise ValueError(f"the table has {n} {what} bits: a PLA has 1 to {top}")
        views = [editor.part_views[p] for p in parts if p.props.get(key) != n and p in editor.part_views]
        if views and not editor._set_setting(views, key, n):
            raise ValueError(f"couldn't make it {n} {key}")
        parts = [editor.circuit.part_by_uid[u] for u in uids]
    note = ""
    for part in parts:
        res = pla.parse(text, *pla_sizes(part.props))
        part.props["source"] = text
        if res.ok:
            part.props["planes"] = text
            note = f"{res.terms} term{'' if res.terms == 1 else 's'}"
        else:
            line, msg = res.errors[0]
            note = f"kept the text; it doesn't read yet ({f'line {line}: ' if line else ''}{msg})"
        _record(editor, part)
    _reopen(editor, parts)
    return note


def _pla_export_prompt(editor, part) -> None:
    from pijl.ui.prompt import Prompt

    base = (_label_of(part) or "pla").replace(" ", "_")
    p = Prompt(
        editor.hud, editor.width, editor.height,
        f"Save {_title(part)} to a file",
        text=f"{base}.pla", max_len=300,
        message=f"an espresso .pla table\ninto {editor.project.name}/ (or type a full path)",
        hint="Enter: save   Esc: cancel",
    )  # fmt: skip

    def enter(p) -> None:
        try:
            path = resolve(editor.project.path, p.text)
            save_table(part, path)
        except (OSError, ValueError) as e:
            p.set_hint(str(e), danger=True)
            return
        editor._close_prompt()
        editor._notice(f"saved {_title(part)} to {path.name}")

    editor._open_prompt(p, enter)


def save_table(part, path: Path) -> None:
    """Write a PLA's table to `path`: its text as written (comments kept), with .i / .o
    put first if it doesn't say them, so espresso (and a load here) reads it."""
    text = part.props.get("planes", "")
    if not planes_of(part).ok:
        raise ValueError("this PLA's table doesn't read: fix it first")
    i, o = pla_sizes(part.props)
    said = pla.declared(text)
    head = ("" if said[0] is not None else f".i {i}\n") + ("" if said[1] is not None else f".o {o}\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(head + text + ("" if text.endswith("\n") or not text else "\n"))


def _assemble(editor, text: str, bits: int) -> asm.Result:
    """Assemble a ROM's source; #include reads files in the project's folder only."""
    return asm.assemble(text, bits, include=asm.file_includes(str(editor.project.path)))


# ---- the panel, every frame -----------------------------------------------------------------


def _problems(res: asm.Result, part) -> list[tuple[int, str]]:
    out = list(res.errors)
    size = size_of(part.props)
    if res.ok and res.size > size:
        out.append((0, f"the program is {res.size} words; this ROM holds {size}"))
    return out


def _update_panel(editor) -> None:
    s = editor._mem
    if s is None:
        return
    part = _part(editor)
    if part is None:
        _close(editor)
        return
    panel = s.panel
    # (a lone selected memory part, while not typing: the panel follows it)
    sel = list(editor.selection.parts)
    if len(sel) == 1 and not panel.focused and sel[0].part.type.kind in KINDS \
            and sel[0].part.uid != s.uid:  # fmt: skip
        open_panel(editor, sel[0].part)
        part = sel[0].part
    if part.type.kind == "PLA":
        panel.set_title(_title(part), can_asm=True, text_only=True)
        _update_table(editor, s, part)
        _table_summary(s, part)
        return
    rom = part.type.kind == "ROM"
    panel.set_title(_title(part), can_asm=rom)
    words, known = words_of(part)
    addr = part.state.get("addr")
    if addr is not None and addr >= len(words):
        addr = None
    if rom:
        _update_source(editor, s, part)
    if panel.mode == "hex":
        wrote_t = part.state.get("wrote", 0.0)
        wrote = addr if time.monotonic() - wrote_t < 0.5 else None
        panel.show_words(words, known, int(part.props.get("abits", 8)), dbits_of(part.props),
                         addr, wrote)  # fmt: skip
        if panel.edit is not None:
            ad = max(1, -(-int(part.props.get("abits", 8)) // 4))
            what = "running contents: Keep contents to start with them" if isinstance(part.type, Ram) \
                else "Enter / Tab: write, next   Esc: cancel"  # fmt: skip
            panel.set_summary(f"@{panel.edit[0]:0{ad}X}: type hex   {what}")
        elif addr is None:
            panel.set_summary(f"{len(words)} words of {dbits_of(part.props)} bits"
                              "   (no address being read)")  # fmt: skip
        else:
            panel.set_summary(f"{readout(part)}   ({int(words[addr])})   of {len(words)} words")
    else:
        _asm_summary(s, part, addr)


def _update_source(editor, s: Session, part) -> None:
    panel = s.panel
    text = panel.source
    stored_source = part.props.get("source", "")
    if not panel.focused and text != stored_source and not s.template and s.due == 0.0:
        panel.set_source(stored_source)  # (an undo, a load: the board's source wins)
        if not stored_source:
            panel.set_source(TEMPLATE)
            s.template = True
        text = panel.source
        s.seen = text
        s.result_for = None
    if text != s.seen:
        s.seen = text
        s.template = False
        s.due = time.monotonic() + ASSEMBLE_WAIT
        panel.color_source()
    dbits = dbits_of(part.props)
    if s.due and time.monotonic() >= s.due:
        s.due = 0.0
        res = _assemble(editor, text, dbits)
        s.result, s.result_for = res, (text, dbits)
        problems = _problems(res, part)
        changed = part.props.get("source", "") != text
        if not problems:
            data = memfile.encode(res.array(size_of(part.props)), dbits)
            changed = changed or part.props.get("data", "") != data
            part.props["data"] = data
            before = part.props.get("breaks")
            _rebreak(part, res)
            changed = changed or part.props.get("breaks") is not before
        part.props["source"] = text
        if changed:
            _record(editor, part, amend=s.recorded)
            s.recorded = True
    if s.result_for != (text, dbits) and s.due == 0.0:
        s.result = _assemble(editor, text, dbits)
        s.result_for = (text, dbits)


def _pla_source(part) -> str:
    """The table text a PLA shows: as typed, or (loaded without it) its planes."""
    return part.props.get("source", "") or part.props.get("planes", "")


def _update_table(editor, s: Session, part) -> None:
    """A PLA's table, as ROM source is: read a moment after the typing stops; the text
    is always kept (props["source"]), the planes only when it reads cleanly."""
    panel = s.panel
    text = panel.source
    stored_source = _pla_source(part)
    sizes = pla_sizes(part.props)
    starter = s.template and not stored_source
    if not panel.focused and text != stored_source and not starter and s.due == 0.0:
        panel.set_source(stored_source or pla_template(*sizes))  # (an undo, a load)
        s.template = not stored_source
        text = panel.source
        s.seen = text
        s.result_for = None
    if s.template and not panel.focused and text != pla_template(*sizes):
        panel.set_source(pla_template(*sizes))  # (its sizes changed)
        text = s.seen = panel.source
    if text != s.seen:
        s.seen = text
        s.template = False
        s.due = time.monotonic() + ASSEMBLE_WAIT
        panel.color_source()
    if s.due and time.monotonic() >= s.due:
        s.due = 0.0
        res = pla.parse(text, *sizes)
        s.result, s.result_for = res, (text, sizes)
        changed = part.props.get("source", "") != text
        if res.ok:
            changed = changed or part.props.get("planes", "") != text
            part.props["planes"] = text
        part.props["source"] = text
        if changed:
            _record(editor, part, amend=s.recorded)
            s.recorded = True
    if s.result_for != (text, sizes) and s.due == 0.0:
        s.result, s.result_for = pla.parse(text, *sizes), (text, sizes)


def _table_summary(s: Session, part) -> None:
    panel, res = s.panel, s.result
    if not isinstance(res, pla.Planes):
        panel.set_summary("")
        panel.set_line_marks({})
        return
    marks = {line - 1: C_ERROR for line, _ in res.errors if line > 0}
    live = not s.template and not s.due and res.ok and part.props.get("planes", "") == s.seen
    fired = [res.lines[t] for t in part.state.get("fired", ()) if t < res.terms] if live else []
    for line in fired:
        marks[line - 1] = C_PC
    if s.template:
        panel.set_summary("a starter: type rows in it to make this PLA's table")
    elif res.errors:
        line, msg = res.errors[0]
        more = f"  (+{len(res.errors) - 1} more)" if len(res.errors) > 1 else ""
        panel.set_summary((f"line {line}: " if line else "") + msg + more, bad=True)
    else:
        lit = f"   1 now: line{'s' if len(fired) > 1 else ''} {', '.join(map(str, fired))}" \
            if fired else "   none 1 now"  # fmt: skip
        panel.set_summary(f"{res.terms} term{'' if res.terms == 1 else 's'}{lit}")
    panel.set_line_marks(marks, reveal=fired[0] - 1 if fired else None)
    panel.set_breaks(set())


def _asm_summary(s: Session, part, addr) -> None:
    panel, res = s.panel, s.result
    if res is None:
        panel.set_summary("")
        panel.set_line_marks({})
        return
    problems = _problems(res, part)
    marks = {line - 1: C_ERROR for line, _ in problems if line > 0}
    live = not s.template and not s.due and not problems
    pc_line = res.line_at(addr) if addr is not None and live else None
    if pc_line is not None:
        marks[pc_line - 1] = C_PC
    if s.template:
        panel.set_summary("a starter: type in it to make it this ROM's program")
    elif problems:
        line, msg = problems[0]
        more = f"  (+{len(problems) - 1} more)" if len(problems) > 1 else ""
        panel.set_summary((f"line {line}: " if line else "") + msg + more, bad=True)
    else:
        rules = f", {res.rules} rule{'' if res.rules == 1 else 's'}"
        panel.set_summary(f"assembled: {res.size} of {size_of(part.props)} words{rules}")
    panel.set_line_marks(marks, reveal=pc_line - 1 if pc_line is not None else None)
    panel.set_breaks({n - 1 for n, _a in part.props.get("breaks") or []})


# ---- body text ------------------------------------------------------------------------------


def _label_specs(part, view) -> list[tuple]:
    """The text on a memory part's body: (text, x, y, size, color, align), x and y
    from the body's bottom left."""
    kind = part.type.kind
    title = f"{kind} {capacity(part.props)}"
    w, h = view.w, view.h
    if kind == "ROM":  # (centered: the name over the window, the readout under it)
        return [(title, w / 2, h - 25, TITLE_SIZE, ROM_TEXT, "center"),
                (readout(part), w / 2, 25, INFO_SIZE, _dim(ROM_TEXT), "center")]  # fmt: skip
    if kind == "PLA":
        i, o = pla_sizes(part.props)
        terms = planes_of(part).terms
        return [(f"PLA {i}:{o}", w / 2, h - 25, TITLE_SIZE, PLA_TEXT, "center"),
                (f"{terms} term{'' if terms == 1 else 's'}  {pla_readout(part)}", w / 2, 25,
                 INFO_SIZE, _dim(PLA_TEXT), "center")]  # fmt: skip
    if kind == "REGFILE":
        from .parts import RF_CELLS, rf_ports

        reads, writes = rf_ports(part.props)
        n = size_of(part.props)
        title = f"REGS {n}x{dbits_of(part.props)}" + (" r0=0" if part.props.get("zero") else "")
        out = [(title, 20, h - 19, TITLE_SIZE, RF_TEXT, "left"),
               (f"{reads}R {writes}W", w - 20, h - 19, INFO_SIZE, _dim(RF_TEXT), "right")]  # fmt: skip
        words, known = words_of(part)
        digits = max(1, -(-dbits_of(part.props) // 4))
        size = min(CELL_SIZE, 30.0 / (0.62 * digits))
        for i, (cx, cy) in enumerate(RF_CELLS[:n]):
            zero = part.props.get("zero") and i == 0
            text = "0" * digits if zero else (f"{int(words[i]):0{digits}X}" if known is None or known[i]
                                               else "X" * digits)  # fmt: skip
            out.append((text, cx, cy, size, RF_TEXT, "center"))
            out.append((f"r{i}", cx - 17, cy + 15, 6.0, _dim(RF_TEXT), "left"))
        if n > len(RF_CELLS):
            out.append((f"+{n - len(RF_CELLS)} more", w / 2, 18, INFO_SIZE, _dim(RF_TEXT), "center"))
        return out
    return [(title, 20, h - 19, TITLE_SIZE, RAM_TEXT, "left"),  # (the fingers have the bottom)
            (readout(part), w - 20, h - 19, INFO_SIZE, _dim(RAM_TEXT), "right")]  # fmt: skip


def _dim(color) -> tuple:
    return tuple(round(c * DIM) for c in color[:3]) + (255,)


def _draw_labels(editor) -> None:
    """Each memory part's name, capacity and readout (a REGFILE's registers too), in
    world-space text (zooms with the board). Remade when the text changes, moved with
    the body every frame."""
    labels = editor._mem_labels
    live = {p: v for p, v in editor.part_views.items() if p.type.kind in KINDS
            and p.type.look.titled is False and p.live}  # fmt: skip
    for part in list(labels):
        if part not in live:
            for label in labels.pop(part)[1]:
                label.delete()
    text = editor.text
    for part, view in live.items():
        specs = _label_specs(part, view)
        key = tuple(spec[0] for spec in specs)
        old = labels.get(part)
        if old is None or old[0] != key:
            if old is not None:
                for label in old[1]:
                    label.delete()
            made = [text.label(t, 0.0, 0.0, size, color, align)
                    for t, _x, _y, size, color, align in specs]  # fmt: skip
            labels[part] = old = (key, made)
        for label, (_t, x, y, *_rest) in zip(old[1], specs):
            label.move_to(view.x + x, view.y + y)
            if label.lifted != view.lifted:
                label.lifted = view.lifted
