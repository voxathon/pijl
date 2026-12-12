"""The waveform panel (Ctrl+T): a timing diagram of the board's PROBE parts, along the
bottom of the board, plus VCD export (vcd_text) for GTKWave and friends.

One row per probe, top to bottom as they sit on the board, named by its label and
drawn in its color (right-click -> Recolor). A one-lane signal is a line, high or low;
a bus is a band with its value written in where there's room. X is red, Z a yellow
line through the middle. Time runs left to right in ticks.

    scroll           zoom around the cursor
    drag             pan (and stop following the run)
    LIVE (header)    follow the run again: the right edge is now
    hover            a cursor: the tick, and every row's value there

Screen space (the HUD batch). This module lays out, draws and hit-tests; the editor
feeds it the probes every frame (update) and routes the mouse (see Editor).
"""

from __future__ import annotations

import bisect

import pyglet
from pyglet import gl, shapes

from ..vcd import Row, show_value, vcd_text  # noqa: F401  (vcd_text: for the editor)
from . import theme as T
from .picker import ClipGroup

S = T.UI_SCALE
HEADER_H = 24 * S
ROW_H = 28 * S
NAMES_W = 170 * S
PAD = 8 * S
FONT, SIZE, SMALL = "Consolas", 9 * S, 8 * S
MIN_H = 110 * S
MIN_SCALE, MAX_SCALE = 1 / 64, 4096.0  # ticks a pixel
LABELS_MAX = 400  # value labels drawn at once, at most

C_BG = T.PICKER_BG
C_HEADER = T.PICKER_HEADER
C_GRID = (255, 255, 255, 18)
C_TEXT = T.PART_TEXT
C_DIM = T.PICKER_DIM_TEXT
C_X = (235, 85, 85, 255)
C_Z = (225, 205, 90, 255)
C_CURSOR = (230, 230, 240, 120)
C_LIVE_ON = (120, 200, 140, 255)
DEFAULT_WAVE = (80, 210, 100)


def wave_color(props) -> tuple[int, int, int]:
    name = props.get("color")
    pair = T.WIRE_COLORS.get(name) if name else None
    return pair[1] if pair else DEFAULT_WAVE


class _LineGroup(pyglet.graphics.ShaderGroup):
    """The default shader, with blending (the grid and cursor are see-through)."""

    def set_state(self) -> None:
        super().set_state()
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)

    def unset_state(self) -> None:
        gl.glDisable(gl.GL_BLEND)
        super().unset_state()


class Lines:
    """A pile of colored line segments drawn as one vertex list (made again on flush)."""

    def __init__(self, batch, group) -> None:
        self.batch, self.group = batch, group
        self.pos: list[float] = []
        self.col: list[int] = []
        self.vlist = None

    def add(self, x0, y0, x1, y1, color) -> None:
        self.pos += (x0, y0, 0.0, x1, y1, 0.0)
        c = tuple(color) if len(color) == 4 else (*color, 255)
        self.col += c + c

    def flush(self) -> None:
        if self.vlist is not None:
            self.vlist.delete()
            self.vlist = None
        n = len(self.pos) // 3
        if n:
            program = pyglet.graphics.get_default_shader()
            self.vlist = program.vertex_list(n, gl.GL_LINES, batch=self.batch, group=self.group,
                                             position=("f", self.pos), colors=("Bn", self.col))  # fmt: skip
        self.pos, self.col = [], []

    def delete(self) -> None:
        if self.vlist is not None:
            self.vlist.delete()
            self.vlist = None


class WavePanel:
    def __init__(self, batch, left: float, right: float, bottom: float, win_h: int,
                 pixel_ratio: float = 1.0) -> None:
        self.batch, self.ratio = batch, pixel_ratio
        self.follow = True
        self.scale = 0.5  # ticks a pixel
        self.end = 0.0  # the tick at the right edge
        self.top_row = 0  # rows scrolled off the top
        self.hover_x: float | None = None
        self.rows: list[Row] = []
        self.now = 0
        self._key = None
        bg = pyglet.graphics.Group(order=15)
        head = pyglet.graphics.Group(order=17)
        head_text = pyglet.graphics.Group(order=18)
        self.clip = ClipGroup(order=16)
        self.line_group = _LineGroup(pyglet.graphics.get_default_shader(), order=0, parent=self.clip)
        self.text_group = pyglet.graphics.Group(order=1, parent=self.clip)
        self.panel = shapes.Rectangle(0, 0, 1, 1, color=C_BG, batch=batch, group=bg)
        self.names_bg = shapes.Rectangle(0, 0, 1, 1, color=C_HEADER, batch=batch, group=bg)
        self.edge = shapes.Rectangle(0, 0, 1, max(1, round(S)), color=T.PICKER_BORDER,
                                     batch=batch, group=head)  # fmt: skip
        self.header = shapes.Rectangle(0, 0, 1, HEADER_H, color=C_HEADER, batch=batch, group=head)

        def label(text="", size=SIZE, color=C_TEXT, group=head_text, **kw):
            return pyglet.text.Label(text, font_name=FONT, font_size=size, color=color,
                                     anchor_y="center", batch=batch, group=group, **kw)  # fmt: skip

        self._label = label
        self.title = label("WAVES", 10 * S, C_DIM)
        self.info = label("", SMALL, C_DIM)
        self.buttons = {name: label(text, SMALL, C_DIM, anchor_x="center")
                        for name, text in (("live", "LIVE"), ("clear", "clear"),
                                           ("vcd", "save .vcd"), ("close", "x"))}  # fmt: skip
        self.lines = Lines(batch, self.line_group)
        self.pool: list[pyglet.text.Label] = []  # value / name labels, reused
        self.used = 0
        self.place(left, right, bottom, win_h)

    # ---- layout -----------------------------------------------------------------------

    def place(self, left: float, right: float, bottom: float, win_h: int) -> None:
        h = max(MIN_H, round(win_h * 0.32))
        geo = (left, right, bottom, h)
        if getattr(self, "_geo", None) == geo:
            return
        self._geo = geo
        self.x, self.w, self.y, self.h = left, max(1.0, right - left), bottom, h
        self.top = bottom + h
        self.panel.position = (left, bottom)
        self.panel.width, self.panel.height = self.w, h
        self.names_bg.position = (left, bottom)
        self.names_bg.width, self.names_bg.height = NAMES_W, h - HEADER_H
        self.edge.position = (left, self.top - max(1, round(S)))
        self.edge.width = self.w
        self.header.position = (left, self.top - HEADER_H)
        self.header.width = self.w
        cy = self.top - HEADER_H / 2
        self.title.position = (left + PAD, cy, 0)
        self.info.position = (left + PAD + 70 * S, cy, 0)
        x = left + self.w - PAD
        self.hits = {}
        for name in ("close", "vcd", "clear", "live"):
            lab = self.buttons[name]
            bw = max(16 * S, len(lab.text) * 7 * S + 10 * S)
            lab.position = (x - bw / 2, cy, 0)
            self.hits[name] = (x - bw, x)
            x -= bw + 4 * S
        r = self.ratio
        self.clip.rect = (int(left * r), int(bottom * r), int(self.w * r),
                          max(0, int((h - HEADER_H) * r)))  # fmt: skip
        self._key = None

    @property
    def wave_x(self) -> float:
        return self.x + NAMES_W

    @property
    def wave_w(self) -> float:
        return max(1.0, self.w - NAMES_W - PAD)

    @property
    def visible_rows(self) -> int:
        return max(1, int((self.h - HEADER_H) // ROW_H))

    def tick_at(self, sx: float) -> float:
        return self.end - (self.wave_x + self.wave_w - sx) * self.scale

    def x_of(self, tick: float) -> float:
        return self.wave_x + self.wave_w - (self.end - tick) / self.scale

    # ---- input --------------------------------------------------------------------------

    def contains(self, sx: float, sy: float) -> bool:
        return self.x <= sx <= self.x + self.w and self.y <= sy <= self.top

    def hit(self, sx: float, sy: float) -> str | None:
        """"close", "vcd", "clear", "live" (header buttons), "wave", "names" or None."""
        if not self.contains(sx, sy):
            return None
        if sy >= self.top - HEADER_H:
            for name, (a, b) in self.hits.items():
                if a <= sx <= b:
                    return name
            return None
        return "wave" if sx >= self.wave_x else "names"

    def zoom_at(self, sx: float, notches: float) -> None:
        anchor = self.tick_at(sx)
        self.scale = min(MAX_SCALE, max(MIN_SCALE, self.scale * (0.8 ** notches)))
        if not self.follow:
            self.end = anchor + (self.wave_x + self.wave_w - sx) * self.scale
        self._key = None

    def pan_by(self, dx: float) -> None:
        self.follow = False
        self.end -= dx * self.scale
        self._key = None

    def scroll_rows(self, notches: float) -> None:
        most = max(0, len(self.rows) - self.visible_rows)
        self.top_row = int(max(0, min(most, self.top_row - notches)))
        self._key = None

    def hover(self, sx: float | None) -> None:
        if sx is not None and sx < self.wave_x:
            sx = None
        if sx != self.hover_x:
            self.hover_x = sx
            self._key = None

    def go_live(self) -> None:
        self.follow = True
        self._key = None

    # ---- drawing ------------------------------------------------------------------------

    def update(self, rows: list[Row], now: int) -> None:
        """This frame's probes (top to bottom) and the circuit's tick."""
        self.rows, self.now = rows, now
        if self.follow:
            self.end = float(now)
        key = (now, self.end, self.scale, self.hover_x, self.top_row, self._geo,
               tuple((r.name, r.color, len(r.ticks), r.values[-1] if r.values else None) for r in rows))
        if key == self._key:
            return
        self._key = key
        self._draw()

    def _text(self, text: str, x: float, y: float, color, size=SMALL, anchor_x="left") -> None:
        if self.used >= LABELS_MAX:
            return
        if self.used < len(self.pool):
            lab = self.pool[self.used]
            if lab.text != text:
                lab.text = text
            lab.position = (x, y, 0)
            lab.color = color
            lab.anchor_x = anchor_x
            lab.font_size = size
            lab.visible = True
        else:
            lab = self._label(text, size, color, group=self.text_group, anchor_x=anchor_x)
            lab.position = (x, y, 0)
            self.pool.append(lab)
        self.used += 1

    def _draw(self) -> None:
        self.used = 0
        L = self.lines
        x0, x1 = self.wave_x, self.wave_x + self.wave_w
        t0, t1 = self.tick_at(x0), self.end
        self.buttons["live"].color = C_LIVE_ON if self.follow else C_DIM
        cursor = None if self.hover_x is None else self.tick_at(self.hover_x)
        span = f"{t1 - t0:.0f} ticks shown"
        self.info.text = (f"tick {int(cursor)}   " if cursor is not None else f"tick {self.now}   ") + span
        # tick grid: a line every power-of-ten-ish step that leaves 60px or more apart
        step = 1
        while step / self.scale < 60 * S:
            step *= 5 if str(step)[0] == "2" else 2
        g = (int(t0) // step + 1) * step
        body_top = self.top - HEADER_H
        while g < t1:
            gx = self.x_of(g)
            L.add(gx, self.y, gx, body_top, C_GRID)
            g += step
        if not self.rows:
            self._text("no probes: put a PROBE (DEBUG) on a signal to see it here",
                       self.x + PAD, body_top - ROW_H / 2, C_DIM)  # fmt: skip
        for k, row in enumerate(self.rows[self.top_row : self.top_row + self.visible_rows]):
            ytop = body_top - k * ROW_H
            lo, hi = ytop - ROW_H + 6 * S, ytop - 6 * S
            mid = (lo + hi) / 2
            L.add(self.x, ytop - ROW_H, x1 + PAD, ytop - ROW_H, C_GRID)
            name = row.name if len(row.name) <= 16 else row.name[:15] + "~"
            self._text(name, self.x + PAD, mid, C_TEXT, SIZE)
            shown = row.at(cursor) if cursor is not None else (row.values[-1] if row.values else None)
            self._text(show_value(shown, row.width), self.x + NAMES_W - PAD, mid, C_DIM, SMALL, "right")
            self._wave(row, t0, t1, lo, hi, mid)
        if self.hover_x is not None:
            L.add(self.hover_x, self.y, self.hover_x, body_top, C_CURSOR)
        L.flush()
        for lab in self.pool[self.used :]:
            if lab.visible:
                lab.visible = False

    def _wave(self, row: Row, t0: float, t1: float, lo: float, hi: float, mid: float) -> None:
        ticks, values = row.ticks, row.values
        if not ticks:
            return
        color = (*row.color, 255)
        end = min(t1, float(self.now) + 1)
        i = max(0, bisect.bisect_right(ticks, t0) - 1)
        last_px = None
        prev = None  # the value drawn just before
        while i < len(ticks) and ticks[i] < end:
            a = max(ticks[i], t0)
            b = min(ticks[i + 1] if i + 1 < len(ticks) else end, end)
            v = values[i]
            xa, xb = self.x_of(a), self.x_of(b)
            if b <= t0:
                i += 1
                continue
            # (many changes inside one pixel: one vertical stroke for them all)
            px = int(xa)
            if last_px == px and xb - xa < 1:
                i += 1
                continue
            last_px = px
            if row.width == 1:
                self._bit(xa, xb, v, prev, lo, hi, mid, color, edge=ticks[i] >= t0)
            else:
                self._bus(xa, xb, v, lo, hi, mid, color, row.width, edge=ticks[i] >= t0)
            prev = v
            i += 1

    def _bit(self, xa, xb, v, prev, lo, hi, mid, color, edge) -> None:
        L = self.lines
        if v == -1:
            L.add(xa, hi, xb, hi, C_X)
            L.add(xa, lo, xb, lo, C_X)
            if xb - xa > 3:
                L.add(xa, lo, min(xb, xa + (hi - lo)), hi, C_X)
        elif v == -2:
            L.add(xa, mid, xb, mid, C_Z)
        else:
            y = hi if v else lo
            L.add(xa, y, xb, y, color)
        if edge and prev is not None and prev != v:
            L.add(xa, lo, xa, hi, color if v in (0, 1) and prev in (0, 1) else C_X)

    def _bus(self, xa, xb, v, lo, hi, mid, color, width, edge) -> None:
        L = self.lines
        if v == -2:
            L.add(xa, mid, xb, mid, C_Z)
            return
        c = C_X if v == -1 else color
        slant = min(3 * S, (xb - xa) / 2) if edge else 0
        L.add(xa + slant, hi, xb - (3 * S if xb - xa > 6 * S else 0), hi, c)
        L.add(xa + slant, lo, xb - (3 * S if xb - xa > 6 * S else 0), lo, c)
        if edge:  # (the crossing where the value changes)
            L.add(xa, mid, xa + slant, hi, c)
            L.add(xa, mid, xa + slant, lo, c)
        if xb - xa > 6 * S:
            L.add(xb - 3 * S, hi, xb, mid, c)
            L.add(xb - 3 * S, lo, xb, mid, c)
        text = show_value(v, width)
        if (xb - xa) > (len(text) * 6.2 * S + 10 * S):
            cx = (max(xa, self.wave_x) + min(xb, self.wave_x + self.wave_w)) / 2
            self._text(text, cx, mid, C_TEXT if v != -1 else C_X, SMALL, "center")

    def delete(self) -> None:
        self.lines.delete()
        for thing in (self.panel, self.names_bg, self.edge, self.header, self.title, self.info,
                      *self.buttons.values(), *self.pool):
            thing.delete()
