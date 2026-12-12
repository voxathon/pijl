"""The SystemVerilog preview: a panel along the right edge showing what the board on
screen exports to, as it is now (unsaved), kept up to date as you edit (see
sv_export.live). Ctrl+E, or the gear menu, opens and closes it.

Screen space (HUD batch). The text is one FormattedDocument with simple syntax
colours, laid out once per change and scrolled by moving it under a clip. The
lines a selected part became are highlighted (sv_export.Export.origins), and the
first of them is scrolled into view. This module only lays out, draws, scrolls
and hit-tests; the editor decides when to refresh it (Editor._update_sv_panel).
"""

from __future__ import annotations

import re

import pyglet
from pyglet import shapes

from . import theme as T
from .picker import ClipGroup

S = T.UI_SCALE
PANEL_W = round(380 * S)
HEADER_H = 36 * S
SUB_H = 22 * S  # the summary line under the header
PAD = 10 * S
FONT, SIZE, SMALL = "Consolas", 9.5 * S, 9 * S
SCROLL_STEP = 3  # lines per wheel notch
MIN_W = round(200 * S)

# colours: picked to sit with the theme (keywords like the selection blue, numbers
# like a lit pin, comments like help text)
C_TEXT = T.PART_TEXT
C_KEYWORD = (110, 175, 255, 255)
C_TYPE = (190, 140, 235, 255)
C_NUMBER = (240, 150, 90, 255)
C_COMMENT = (120, 120, 135, 255)
C_BAD = T.MENU_DANGER
C_HIGHLIGHT = (90, 170, 255, 46)

KEYWORDS = {"module", "endmodule", "assign", "wire", "input", "output", "pullup",
            "pulldown"}
TYPES = {"logic"}
_TOKEN = re.compile(r"//.*$|\d+'[bBhHdDoO][0-9a-fA-FxXzZ_]+|\b\w+\b")


def spans(line: str) -> list[tuple[int, int, tuple]]:
    """(start, end, colour) for the coloured runs in one SV line (the rest is text)."""
    out = []
    for m in _TOKEN.finditer(line):
        tok = m.group(0)
        if tok.startswith("//"):
            bad = tok.startswith("// unmapped")
            out.append((m.start(), m.end(), C_BAD if bad else C_COMMENT))
        elif "'" in tok:
            out.append((m.start(), m.end(), C_NUMBER))
        elif tok in KEYWORDS:
            out.append((m.start(), m.end(), C_KEYWORD))
        elif tok in TYPES:
            out.append((m.start(), m.end(), C_TYPE))
    return out


class SVPanel:
    def __init__(self, batch: pyglet.graphics.Batch, win_w: int, win_h: int,
                 bottom: float, pixel_ratio: float = 1.0) -> None:
        """`bottom`: where the panel's lower edge is (the status bar's top), screen px."""
        self.batch = batch
        self.ratio = pixel_ratio
        self.bottom = bottom
        self.w = PANEL_W
        self.text_lines: list[str] = []
        self.scroll = 0  # first line shown
        self.highlit: set[int] = set()
        bg = pyglet.graphics.Group(order=11)
        self.clip = ClipGroup(order=12)
        hl = pyglet.graphics.Group(order=0, parent=self.clip)
        text_g = pyglet.graphics.Group(order=1, parent=self.clip)
        head_g = pyglet.graphics.Group(order=13)
        self.hl_group = hl
        self.panel = shapes.Rectangle(0, 0, 1, 1, color=T.PICKER_BG, batch=batch, group=bg)
        self.edge = shapes.Rectangle(0, 0, max(1, round(S)), 1, color=T.PICKER_BORDER,
                                     batch=batch, group=head_g)
        self.header = shapes.Rectangle(0, 0, 1, HEADER_H, color=T.PICKER_HEADER, batch=batch,
                                       group=head_g)
        head_text = pyglet.graphics.Group(order=14)
        self.title = pyglet.text.Label("SYSTEMVERILOG", font_name=FONT, font_size=11 * S,
                                       color=T.PICKER_DIM_TEXT, anchor_y="center",
                                       batch=batch, group=head_text)
        self.hint = pyglet.text.Label("Ctrl+E", font_name=FONT, font_size=SMALL,
                                      color=T.PICKER_DIM_TEXT, anchor_x="right",
                                      anchor_y="center", batch=batch, group=head_text)
        self.summary = pyglet.text.Label("", font_name=FONT, font_size=SMALL,
                                         color=T.HELP_TEXT, anchor_y="center",
                                         batch=batch, group=head_text)
        self.doc = pyglet.text.document.FormattedDocument("")
        self.layout = pyglet.text.layout.TextLayout(
            self.doc, width=4000, height=None, multiline=True, wrap_lines=False,
            batch=batch, group=text_g,
        )
        self.line_h = self._measure_line_h()
        self.marks: list[shapes.Rectangle] = []
        self.resize(win_w, win_h)

    # ---- content ---------------------------------------------------------------------

    def _measure_line_h(self) -> float:
        probe = pyglet.text.document.FormattedDocument("a\nb\nc\nd")
        probe.set_style(0, len(probe.text), {"font_name": FONT, "font_size": SIZE})
        lay = pyglet.text.layout.TextLayout(probe, width=400, multiline=True, wrap_lines=False)
        h = lay.content_height / 4
        lay.delete()
        return h

    def set_text(self, text: str, summary: str, bad: bool = False) -> None:
        """Show `text` (an export, or why there's none) with `summary` above it."""
        self.summary.text = summary
        self.summary.color = C_BAD if bad else T.HELP_TEXT
        if text.rstrip("\n").split("\n") == self.text_lines:
            return  # (the same text: keep the scroll, skip the layout)
        self.text_lines = text.rstrip("\n").split("\n")
        body = "\n".join(self.text_lines)
        self.layout.begin_update()
        self.doc.text = body
        self.doc.set_style(0, len(body), {"font_name": FONT, "font_size": SIZE,
                                          "color": C_BAD if bad else C_TEXT})
        if not bad:
            at = 0
            for line in self.text_lines:
                for a, b, color in spans(line):
                    self.doc.set_style(at + a, at + b, {"color": color})
                at += len(line) + 1
        self.layout.end_update()
        self.scroll = min(self.scroll, self.max_scroll)
        self._place_text()

    def highlight(self, lines: set[int], reveal: bool = True) -> None:
        """Mark these lines (a selected part's); with `reveal`, scroll the first into
        view if it's off screen."""
        if lines == self.highlit:
            return
        self.highlit = set(lines)
        if reveal and lines:
            first, last = min(lines), max(lines)
            if first < self.scroll or last >= self.scroll + self.visible_lines:
                self.scroll = max(0, min(first - 2, self.max_scroll))
                self._place_text()
        self._place_marks()

    # ---- layout ----------------------------------------------------------------------

    @property
    def top(self) -> float:
        return self.win_h

    @property
    def body_top(self) -> float:
        return self.win_h - HEADER_H - SUB_H

    @property
    def visible_lines(self) -> int:
        return max(1, int((self.body_top - self.bottom - PAD) / self.line_h))

    @property
    def max_scroll(self) -> int:
        return max(0, len(self.text_lines) - self.visible_lines + 1)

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
        self.title.position = (x + PAD, win_h - HEADER_H / 2, 0)
        self.hint.position = (x + w - PAD, win_h - HEADER_H / 2, 0)
        self.summary.position = (x + PAD, win_h - HEADER_H - SUB_H / 2, 0)
        r = self.ratio
        clip_h = self.body_top - PAD / 2 - self.bottom  # (text starts PAD/2 under it)
        self.clip.rect = (int(x * r), int(self.bottom * r), int(w * r), max(0, int(clip_h * r)))
        self.scroll = min(self.scroll, self.max_scroll)
        self._place_text()
        self._place_marks()

    def _place_text(self) -> None:
        # the layout's top-left at the body's top, moved up by the lines scrolled past
        self.layout.anchor_y = "top"
        self.layout.position = (self.x + PAD, self.body_top - PAD / 2 + self.scroll * self.line_h, 0)
        self._place_marks()

    def _place_marks(self) -> None:
        for m in self.marks:
            m.delete()
        self.marks = []
        for i in sorted(self.highlit):
            if not (self.scroll <= i < self.scroll + self.visible_lines + 1):
                continue
            y = self.body_top - PAD / 2 - (i - self.scroll + 1) * self.line_h
            self.marks.append(shapes.Rectangle(self.x + max(1, round(S)), y, self.w, self.line_h,
                                               color=C_HIGHLIGHT, batch=self.batch,
                                               group=self.hl_group))

    # ---- input -----------------------------------------------------------------------

    def contains(self, sx: float, sy: float) -> bool:
        return sx >= self.x and sy >= self.bottom

    def scroll_by(self, notches: float) -> None:
        self.scroll = int(max(0, min(self.max_scroll, self.scroll - notches * SCROLL_STEP)))
        self._place_text()

    def line_at(self, sy: float) -> int | None:
        """The text line under screen y, or None."""
        if sy > self.body_top or sy < self.bottom:
            return None
        i = self.scroll + int((self.body_top - PAD / 2 - sy) / self.line_h)
        return i if 0 <= i < len(self.text_lines) else None

    def delete(self) -> None:
        for m in self.marks:
            m.delete()
        for thing in (self.panel, self.edge, self.header, self.title, self.hint, self.summary,
                      self.layout):
            thing.delete()
