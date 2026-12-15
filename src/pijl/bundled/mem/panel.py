"""The memory panel: along the right edge, for one ROM or RAM on the board.

    HEX  the words, live: the address being read is marked (and followed as it moves,
         unless you've just scrolled), and a RAM's last write flashes. Click a word to
         type a new one in (ui.py decides where it goes); `edit` is that word and the
         digits typed so far, drawn over it.
    ASM  a ROM's program: an editor with line numbers. The editor (ui.py) assembles a
         moment after you stop typing; the line that made the word being read is
         marked, and lines with errors are red.

A PLA's panel is the same text editor alone (text_only: no tabs), on its table: the
rows of the terms that are 1 are marked, and lines that don't read are red.

Screen space (the HUD batch). This module only lays out, draws, scrolls and
hit-tests; ui.py decides what to show and when (and owns the keyboard focus).
"""

from __future__ import annotations

import re
import time

import pyglet
from pyglet import shapes
from pyglet.text.caret import Caret
from pyglet.text.layout import IncrementalTextLayout

from pijl.ui import theme as T
from pijl.ui.picker import ClipGroup

S = T.UI_SCALE
PANEL_W = round(420 * S)
MIN_W = round(240 * S)
HEADER_H = 36 * S
SUB_H = 28 * S
PAD = 10 * S
FONT, SIZE, SMALL = "Consolas", 9.5 * S, 9 * S
SCROLL_STEP = 3
GUTTER_CH = 4  # line number digits
FOLLOW_PAUSE = 2.5  # seconds after a scroll before HEX follows the address again

C_TEXT = T.PART_TEXT
C_DIM = (120, 120, 135, 255)
C_ADDR = (110, 175, 255, 255)
C_ASCII = (150, 190, 150, 255)
C_X = (235, 100, 235, 255)
C_COMMENT = (120, 120, 135, 255)
C_DIRECTIVE = (190, 140, 235, 255)
C_LABEL = (110, 175, 255, 255)
C_NUMBER = (240, 150, 90, 255)
C_STRING = (140, 210, 140, 255)
C_RULE = (230, 200, 110, 255)
C_BAD = T.MENU_DANGER
C_ROW = (90, 170, 255, 34)  # HEX: the row being read
C_CELL = (90, 170, 255, 110)  # ... its word
C_WRITE = (100, 236, 150, 120)  # ... a RAM's last write
C_PC = (90, 170, 255, 46)  # ASM: the line being run
C_ERROR = (240, 90, 90, 52)  # ... lines with errors
C_TAB_ON = (58, 58, 72)
C_BREAK = (235, 70, 70)  # a breakpoint's dot in the line numbers
C_FOCUS = (90, 170, 255)
C_EDIT = (52, 98, 170, 255)  # HEX: the word being typed in

_ASM_TOKEN = re.compile(
    r"(?P<comment>;.*$|//.*$)|(?P<string>\"(?:\\.|[^\"\\])*\"?|'(?:\\.|[^'\\])')"
    r"|(?P<directive>#\w+)|(?P<label>^\s*\.?[A-Za-z_]\w*\s*:)"
    r"|(?P<number>\b0[xXbBoO][0-9a-fA-F_]+\b|\b\d[\d_]*\b)|(?P<rule>=>|\{[^}]*\})"
)


def asm_spans(line: str) -> list[tuple[int, int, tuple]]:
    out = []
    for m in _ASM_TOKEN.finditer(line):
        kind = m.lastgroup
        color = {"comment": C_COMMENT, "string": C_STRING, "directive": C_DIRECTIVE,
                 "label": C_LABEL, "number": C_NUMBER, "rule": C_RULE}[kind]  # fmt: skip
        out.append((m.start(), m.end(), color))
    return out


_PLA_TOKEN = re.compile(
    r"(?P<comment>#.*$|//.*$)|(?P<directive>^\s*\..*$)|(?P<one>1+)|(?P<loose>[-xX~]+)"
)


def pla_spans(line: str) -> list[tuple[int, int, tuple]]:
    """A PLA table's colors: 1s bright, don't-cares dim, directives and comments."""
    out = []
    for m in _PLA_TOKEN.finditer(line):
        color = {"comment": C_COMMENT, "directive": C_DIRECTIVE, "one": C_NUMBER,
                 "loose": C_DIM}[m.lastgroup]  # fmt: skip
        out.append((m.start(), m.end(), color))
    return out


def _label(text, size, color, batch, group, **kw):
    return pyglet.text.Label(text, font_name=FONT, font_size=size, color=color,
                             anchor_y="center", batch=batch, group=group, **kw)  # fmt: skip


def _show(layout, on: bool) -> None:
    """layout.visible = on, for an IncrementalTextLayout too. pyglet (2.1) hides a
    layout's glyphs through its _boxes, which an IncrementalTextLayout never fills:
    the lines it has laid out stay drawn. So hide (or show) those lines' boxes here;
    `visible` still decides for the ones it lays out later (they're placed with it)."""
    layout.visible = on
    for line in getattr(layout, "lines", ()):
        for box in line.boxes:
            box.update_visibility(on)


class MemPanel:
    def __init__(self, batch: pyglet.graphics.Batch, window, win_w: int, win_h: int,
                 bottom: float, pixel_ratio: float = 1.0) -> None:
        self.batch, self.window, self.ratio, self.bottom = batch, window, pixel_ratio, bottom
        self.mode = "hex"
        self.can_asm = False
        self.text_only = False  # a PLA: its table, no HEX
        self.spans = asm_spans  # (the text's colors)
        self.focused = False
        self.rows: list[str] = []
        self.scroll = 0  # HEX: first row shown
        self.scrolled_at = 0.0
        self.marks: list[shapes.Rectangle] = []
        self.hex_key = None
        bg = pyglet.graphics.Group(order=11)
        self.clip = ClipGroup(order=12)
        self.hl_group = pyglet.graphics.Group(order=0, parent=self.clip)
        text_g = pyglet.graphics.Group(order=1, parent=self.clip)
        self.dot_group = pyglet.graphics.Group(order=2, parent=self.clip)
        edit_g = pyglet.graphics.Group(order=3, parent=self.clip)  # (over the words)
        edit_text = pyglet.graphics.Group(order=4, parent=self.clip)
        self.edit: tuple[int, str] | None = None  # HEX: (address, digits typed so far)
        self.n_words = 0
        self.edit_bg = shapes.Rectangle(0, 0, 1, 1, color=C_EDIT, batch=batch, group=edit_g)
        self.edit_bg.visible = False
        # (laid out as the HEX rows are, anchored at its row's top: on their baseline)
        self.edit_doc = pyglet.text.document.FormattedDocument(" ")
        self.edit_label = pyglet.text.layout.TextLayout(
            self.edit_doc, width=400, height=None, multiline=True, wrap_lines=False,
            batch=batch, group=edit_text,
        )
        self.edit_label.anchor_y = "top"
        self.edit_label.visible = False
        head_g = pyglet.graphics.Group(order=13)
        head_text = pyglet.graphics.Group(order=14)
        self.panel = shapes.Rectangle(0, 0, 1, 1, color=T.PICKER_BG, batch=batch, group=bg)
        self.edge = shapes.Rectangle(0, 0, max(1, round(S)), 1, color=T.PICKER_BORDER,
                                     batch=batch, group=head_g)
        self.header = shapes.Rectangle(0, 0, 1, HEADER_H, color=T.PICKER_HEADER, batch=batch,
                                       group=head_g)
        self.tab_bg = shapes.Rectangle(0, 0, 1, 1, color=C_TAB_ON, batch=batch, group=head_g)
        self.title = _label("MEMORY", 11 * S, T.PICKER_DIM_TEXT, batch, head_text)
        self.tab_hex = _label("HEX", SMALL, T.PART_TEXT, batch, head_text, anchor_x="center")
        self.tab_asm = _label("ASM", SMALL, T.PICKER_DIM_TEXT, batch, head_text,
                              anchor_x="center")
        self.close_x = _label("x", 11 * S, T.PICKER_DIM_TEXT, batch, head_text,
                              anchor_x="center")
        self.summary = _label("", SMALL, T.HELP_TEXT, batch, head_text)
        # HEX: rows of text, only the ones on screen
        self.hex_doc = pyglet.text.document.FormattedDocument("")
        self.hex_layout = pyglet.text.layout.TextLayout(
            self.hex_doc, width=4000, height=None, multiline=True, wrap_lines=False,
            batch=batch, group=text_g,
        )
        # ASM: an editable layout, a caret and line numbers
        self.asm_doc = pyglet.text.document.FormattedDocument("")
        self.asm_layout = IncrementalTextLayout(
            self.asm_doc, width=100, height=100, multiline=True, wrap_lines=False,
            batch=batch, group=text_g,
        )
        self.caret = Caret(self.asm_layout, color=(230, 230, 240, 255), window=window)
        self.caret.visible = False
        self.gutter_doc = pyglet.text.document.FormattedDocument("")
        self.gutter = pyglet.text.layout.TextLayout(
            self.gutter_doc, width=400, height=None, multiline=True, wrap_lines=False,
            batch=batch, group=text_g,
        )
        self.gutter_lines = 0
        self.asm_marks: dict[int, tuple] = {}  # line (0-based) -> color
        self.breaks: set[int] = set()  # lines (0-based) with a breakpoint
        self.dots: list[shapes.Circle] = []
        self.line_h = self._measure_line_h()
        self.char_w = self._measure_char_w()
        self.resize(win_w, win_h)
        self.set_mode("hex")

    # ---- measuring --------------------------------------------------------------------

    def _measure_line_h(self) -> float:
        probe = pyglet.text.document.FormattedDocument("a\nb\nc\nd")
        probe.set_style(0, len(probe.text), {"font_name": FONT, "font_size": SIZE})
        lay = pyglet.text.layout.TextLayout(probe, width=400, multiline=True, wrap_lines=False)
        h = lay.content_height / 4
        lay.delete()
        return h

    def _measure_char_w(self) -> float:
        probe = pyglet.text.document.FormattedDocument("M" * 40)
        probe.set_style(0, 40, {"font_name": FONT, "font_size": SIZE})
        lay = pyglet.text.layout.TextLayout(probe)
        w = lay.content_width / 40
        lay.delete()
        return w

    # ---- layout -----------------------------------------------------------------------

    @property
    def body_top(self) -> float:
        return self.win_h - HEADER_H - SUB_H

    @property
    def visible_rows(self) -> int:
        return max(1, int((self.body_top - self.bottom - PAD) / self.line_h))

    def resize(self, win_w: int, win_h: int, bottom: float | None = None) -> None:
        self.win_w, self.win_h = win_w, win_h
        if bottom is not None:
            self.bottom = bottom
        self.w = max(MIN_W, min(PANEL_W, win_w // 3))
        self.x = win_w - self.w
        x, w = self.x, self.w
        self.panel.position = (x, self.bottom)
        self.panel.width, self.panel.height = w, win_h - self.bottom
        self.edge.position = (x, self.bottom)
        self.edge.height = win_h - self.bottom
        self.header.position = (x, win_h - HEADER_H)
        self.header.width = w
        cy = win_h - HEADER_H / 2
        self.title.position = (x + PAD, cy, 0)
        self.close_x.position = (x + w - PAD - 6 * S, cy, 0)
        tab_w = 44 * S
        self.tabs = {
            "hex": (x + w - PAD - 20 * S - 2 * tab_w, tab_w),
            "asm": (x + w - PAD - 20 * S - tab_w, tab_w),
        }
        for name, label in (("hex", self.tab_hex), ("asm", self.tab_asm)):
            tx, tw = self.tabs[name]
            label.position = (tx + tw / 2, cy, 0)
        self.summary.position = (x + PAD, win_h - HEADER_H - SUB_H / 2 - 1 * S, 0)
        r = self.ratio
        clip_h = self.body_top - PAD / 2 - self.bottom
        self.clip.rect = (int(x * r), int(self.bottom * r), int(w * r), max(0, int(clip_h * r)))
        # ASM: the editor right of the line numbers
        gx = x + PAD
        ex = gx + (GUTTER_CH + 1) * self.char_w
        self.asm_layout.position = (ex, self.bottom + PAD / 2, 0)
        self.asm_layout.width = max(10, int(x + w - PAD - ex))
        self.asm_layout.height = max(10, int(self.body_top - PAD / 2 - self.bottom - PAD / 2))
        self.gutter.anchor_y = "top"
        self._place_gutter()
        self._place_tab_bg()
        self.hex_key = None  # (lay out again)
        self._place_hex()
        self._place_marks()

    def _place_tab_bg(self) -> None:
        tx, tw = self.tabs[self.mode]
        self.tab_bg.position = (tx, self.win_h - HEADER_H + 6 * S)
        self.tab_bg.width, self.tab_bg.height = tw, HEADER_H - 12 * S
        tabs = self.can_asm and not self.text_only
        self.tab_bg.visible = tabs
        self.tab_asm.visible = tabs
        self.tab_hex.visible = tabs

    def set_mode(self, mode: str) -> None:
        if mode == "asm" and not self.can_asm:
            mode = "hex"
        if self.text_only:
            mode = "asm"
        self.mode = mode
        hexing = mode == "hex"
        if not hexing:
            self.edit = None
        self.hex_layout.visible = hexing
        _show(self.asm_layout, not hexing)
        self.gutter.visible = not hexing
        self.tab_hex.color = T.PART_TEXT if hexing else T.PICKER_DIM_TEXT
        self.tab_asm.color = T.PICKER_DIM_TEXT if hexing else T.PART_TEXT
        if hexing:
            self.focus(False)
            self.hex_key = None  # (lay its rows out again: see below)
        else:
            # pyglet skips a hidden layout's updates: the text set while HEX showed
            # would stay unlaid (blank) until the next edit. Lay it out now.
            self.color_source()
        self._place_tab_bg()
        self._place_marks()

    def set_title(self, text: str, can_asm: bool, text_only: bool = False) -> None:
        """`can_asm`: an ASM tab; `text_only`: only the text editor (a PLA's table),
        colored as a table, no tabs."""
        self.title.text = text
        if text_only != self.text_only:
            self.text_only = text_only
            self.spans = pla_spans if text_only else asm_spans
            self.color_source()
            self.set_mode("asm" if text_only else "hex")
        if can_asm != self.can_asm:
            self.can_asm = can_asm
            if not can_asm:
                self.set_mode("hex")
            self._place_tab_bg()

    def set_summary(self, text: str, bad: bool = False) -> None:
        if self.summary.text != text:
            self.summary.text = text
        self.summary.color = C_BAD if bad else T.HELP_TEXT

    # ---- HEX --------------------------------------------------------------------------

    def show_words(self, words, known, abits: int, dbits: int, addr: int | None,
                   wrote: int | None) -> None:
        """Lay out the rows on screen (when anything in them changed) and mark `addr`'s
        word (following it, unless the user just scrolled) and `wrote`'s."""
        n = len(words)
        d = max(1, -(-dbits // 4))
        per = 1
        while per * 2 * (d + 1) <= 40 and per < 16:
            per *= 2
        self.per_row, self.digits = per, d
        total_rows = -(-n // per)
        self.total_rows = total_rows
        ad = max(1, -(-abits // 4))
        self.n_words = n
        following = self.edit is None  # (not while a word is being typed in)
        if following and addr is not None and time.monotonic() - self.scrolled_at > FOLLOW_PAUSE:
            row = addr // per
            if not self.scroll <= row < self.scroll + self.visible_rows - 1:
                self.scroll = max(0, min(row - self.visible_rows // 3, self.max_scroll))
        self.scroll = min(self.scroll, self.max_scroll)
        first, last = self.scroll, min(total_rows, self.scroll + self.visible_rows + 1)
        lo, hi = first * per, min(n, last * per)
        chunk = words[lo:hi].tolist()
        kchunk = None if known is None else known[lo:hi].tolist()
        key = (first, last, per, d, ad, tuple(chunk), None if kchunk is None else tuple(kchunk))
        if key != self.hex_key:
            self.hex_key = key
            self._lay_out_hex(chunk, kchunk, lo, per, d, ad, dbits)
        self.cursor = (addr, wrote)
        self._place_marks()

    def _lay_out_hex(self, chunk, kchunk, lo, per, d, ad, dbits) -> None:
        lines, spans = [], []  # spans: (line, start, end, color)
        for r in range(0, len(chunk), per):
            a = lo + r
            cells, text = [], []
            for k in range(per):
                if r + k >= len(chunk):
                    break
                v = chunk[r + k]
                ok = kchunk is None or kchunk[r + k]
                cells.append(f"{v:0{d}X}" if ok else "X" * d)
                if dbits == 8:
                    text.append(chr(v) if ok and 32 <= v < 127 else ".")
            line = f"{a:0{ad}X}: " + " ".join(cells)
            i = len(lines)
            spans.append((i, 0, ad + 1, C_ADDR))
            col = ad + 2
            for c in cells:
                if c.startswith("X"):
                    spans.append((i, col, col + d, C_X))
                elif set(c) == {"0"}:
                    spans.append((i, col, col + d, C_DIM))
                col += d + 1
            if text:
                start = len(line) + 2
                line += "  " + "".join(text)
                spans.append((i, start, len(line), C_ASCII))
            lines.append(line)
        body = "\n".join(lines)
        self.hex_layout.begin_update()
        self.hex_doc.text = body
        self.hex_doc.set_style(0, len(body), {"font_name": FONT, "font_size": SIZE,
                                              "color": C_TEXT})
        starts, at = [], 0
        for line in lines:
            starts.append(at)
            at += len(line) + 1
        for i, a, b, color in spans:
            self.hex_doc.set_style(starts[i] + a, starts[i] + b, {"color": color})
        self.hex_layout.end_update()
        self._place_hex()

    def _place_hex(self) -> None:
        self.hex_layout.anchor_y = "top"
        self.hex_layout.position = (self.x + PAD, self.body_top - PAD / 2, 0)

    @property
    def max_scroll(self) -> int:
        return max(0, getattr(self, "total_rows", 0) - self.visible_rows + 1)

    # ---- ASM --------------------------------------------------------------------------

    @property
    def source(self) -> str:
        return self.asm_doc.text

    def set_source(self, text: str) -> None:
        """Replace the editor's text (not while it's being typed in)."""
        if text == self.asm_doc.text:
            return
        pos = self.caret.position
        self.asm_doc.text = text
        self.caret.position = min(pos, len(text))
        self.caret.mark = None
        self.color_source()

    def color_source(self) -> None:
        doc, text = self.asm_doc, self.asm_doc.text
        if not text:
            return
        self.asm_layout.begin_update()
        doc.set_style(0, len(text), {"font_name": FONT, "font_size": SIZE, "color": C_TEXT})
        at = 0
        for line in text.split("\n"):
            for a, b, color in self.spans(line):
                doc.set_style(at + a, at + b, {"color": color})
            at += len(line) + 1
        self.asm_layout.end_update()
        self.caret.set_style({"font_name": FONT, "font_size": SIZE, "color": C_TEXT})

    def set_line_marks(self, marks: dict[int, tuple], reveal: int | None = None) -> None:
        """Color whole source lines (0-based); scroll `reveal` into view."""
        if reveal is not None and not self.focused:
            self.asm_layout.ensure_line_visible(reveal)
        if marks != self.asm_marks:
            self.asm_marks = dict(marks)
        self._place_gutter()
        self._place_marks()

    def _place_gutter(self) -> None:
        n = self.asm_doc.text.count("\n") + 1
        if n != self.gutter_lines:
            self.gutter_lines = n
            text = "\n".join(f"{i:>{GUTTER_CH}}" for i in range(1, n + 1))
            self.gutter_doc.text = text
            self.gutter_doc.set_style(0, len(text), {"font_name": FONT, "font_size": SIZE,
                                                     "color": C_DIM})
        top = self.asm_layout.y + self.asm_layout.height
        self.gutter.position = (self.x + PAD, top - self.asm_layout.view_y, 0)

    def line_top(self, i: int) -> float:
        """ASM: the screen y of the top of source line i."""
        return self.asm_layout.y + self.asm_layout.height - self.asm_layout.view_y - i * self.line_h

    # ---- marks ------------------------------------------------------------------------

    def set_breaks(self, lines: set[int]) -> None:
        """The lines (0-based) to show a breakpoint dot on."""
        if lines != self.breaks:
            self.breaks = set(lines)
            self._place_marks()

    def line_at(self, sy: float) -> int:
        """ASM: the source line (0-based) at a screen y."""
        top = self.asm_layout.y + self.asm_layout.height - self.asm_layout.view_y
        return int((top - sy) // self.line_h)

    def _place_marks(self) -> None:
        for m in self.marks:
            m.delete()
        for d in self.dots:
            d.delete()
        self.marks, self.dots = [], []
        x0 = self.x + max(1, round(S))
        self.edit_bg.visible = self.edit_label.visible = False

        def rect(x, y, w, h, color):
            self.marks.append(shapes.Rectangle(x, y, w, h, color=color, batch=self.batch,
                                               group=self.hl_group))

        if self.mode == "hex":
            addr, wrote = getattr(self, "cursor", (None, None))
            key = self.hex_key
            if key is None:
                return
            ad = key[4]
            for a, color in ((wrote, C_WRITE), (addr, C_CELL)):
                if a is None:
                    continue
                row = a // self.per_row - self.scroll
                if not 0 <= row <= self.visible_rows:
                    continue
                y = self.body_top - PAD / 2 - (row + 1) * self.line_h
                if color is C_CELL:
                    rect(x0, y, self.w, self.line_h, C_ROW)
                cx = self.x + PAD + (ad + 2 + (a % self.per_row) * (self.digits + 1)) * self.char_w
                rect(cx - self.char_w * 0.25, y, (self.digits + 0.5) * self.char_w, self.line_h, color)
            self._place_edit(ad)
            return
        for i, color in sorted(self.asm_marks.items()):
            top = self.line_top(i)
            if top < self.bottom or top - self.line_h > self.body_top:
                continue
            rect(x0, top - self.line_h, self.w, self.line_h, color)
        if self.mode == "asm":
            for i in sorted(self.breaks):
                top = self.line_top(i)
                if top - self.line_h < self.bottom or top > self.body_top:
                    continue
                self.dots.append(shapes.Circle(self.x + PAD + 0.6 * self.char_w, top - self.line_h / 2,
                                               min(4.5 * S, self.line_h * 0.32), color=C_BREAK,
                                               batch=self.batch, group=self.dot_group))  # fmt: skip
        if self.focused:
            rect(self.x, self.bottom, max(2, round(2 * S)), self.body_top - self.bottom, C_FOCUS)

    def _place_edit(self, ad: int) -> None:
        """The word being typed in: a box over it, the digits so far and a _ for the next."""
        if self.edit is None:
            return
        a, text = self.edit
        row = a // self.per_row - self.scroll
        if not 0 <= row < self.visible_rows:
            return
        y = self.body_top - PAD / 2 - (row + 1) * self.line_h
        cx = self.x + PAD + (ad + 2 + (a % self.per_row) * (self.digits + 1)) * self.char_w
        self.edit_bg.position = (cx - self.char_w * 0.25, y)
        self.edit_bg.width, self.edit_bg.height = (self.digits + 0.5) * self.char_w, self.line_h
        shown = (text + "_")[: self.digits] if len(text) < self.digits else text
        if self.edit_doc.text != shown:
            self.edit_label.begin_update()
            self.edit_doc.text = shown
            self.edit_doc.set_style(0, len(shown), {"font_name": FONT, "font_size": SIZE,
                                                    "color": (255, 255, 255, 255)})
            self.edit_label.end_update()
        self.edit_label.position = (cx, y + self.line_h, 0)
        self.edit_bg.visible = self.edit_label.visible = True

    def word_at(self, sx: float, sy: float) -> int | None:
        """HEX: the address of the word under a screen point (None: no word there)."""
        if self.mode != "hex" or self.hex_key is None or sy > self.body_top - PAD / 2:
            return None
        row = int((self.body_top - PAD / 2 - sy) // self.line_h)
        if not 0 <= row < self.visible_rows:
            return None
        ad = self.hex_key[4]
        col = (sx - self.x - PAD) / self.char_w - (ad + 2)
        if col < -0.25:
            return None
        k, within = divmod(col + 0.25, self.digits + 1)
        if k >= self.per_row or within > self.digits + 0.5:
            return None
        a = (self.scroll + row) * self.per_row + int(k)
        return a if a < self.n_words else None

    def reveal(self, a: int) -> None:
        """HEX: scroll word `a` into view (and hold off following the address a while)."""
        row = a // self.per_row
        if not self.scroll <= row < self.scroll + self.visible_rows - 1:
            self.scroll = max(0, min(row - self.visible_rows // 3, self.max_scroll))
        self.scrolled_at = time.monotonic()

    # ---- input ------------------------------------------------------------------------

    def contains(self, sx: float, sy: float) -> bool:
        return sx >= self.x and sy >= self.bottom

    def hit(self, sx: float, sy: float) -> str | None:
        """What's under a screen point: "close", "tab:hex", "tab:asm", "gutter" (ASM's
        line numbers), "text" or None."""
        if not self.contains(sx, sy):
            return None
        if sy >= self.win_h - HEADER_H:
            if sx >= self.x + self.w - PAD - 16 * S:
                return "close"
            if self.can_asm:
                for name, (tx, tw) in self.tabs.items():
                    if tx <= sx <= tx + tw:
                        return f"tab:{name}"
            return None
        if sy <= self.body_top:
            if self.mode == "asm" and sx < self.asm_layout.x - self.char_w / 2:
                return "gutter"
            return "text"
        return None

    def focus(self, on: bool) -> None:
        if on and self.mode != "asm":
            return
        self.focused = on
        self.caret.visible = on
        if not on:
            self.caret.mark = None
        self._place_marks()

    def scroll_by(self, notches: float) -> None:
        if self.mode == "hex":
            self.scroll = int(max(0, min(self.max_scroll, self.scroll - notches * SCROLL_STEP)))
            self.scrolled_at = time.monotonic()
        else:
            self.asm_layout.view_y += int(notches * SCROLL_STEP * self.line_h)
            self._place_gutter()
            self._place_marks()

    def after_edit(self) -> None:
        """The caret moved or the text changed: keep the gutter and marks in step."""
        self._place_gutter()
        self._place_marks()

    def delete(self) -> None:
        for m in self.marks + self.dots:
            m.delete()
        self.caret.delete()
        for thing in (self.panel, self.edge, self.header, self.tab_bg, self.title, self.tab_hex,
                      self.tab_asm, self.close_x, self.summary, self.hex_layout, self.asm_layout,
                      self.gutter, self.edit_bg, self.edit_label):
            thing.delete()
