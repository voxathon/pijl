"""The Host I/O parts, and the Host they talk to. No pyglet here, so headless pijl
knows them too (ui.py is the editor's side).

Timing: the circuit runs many ticks per frame (and far faster headless) while the
outside world is slow and irregular, so the parts that move data talk in handshakes,
not levels. A circuit then works the same at any simulation speed:

    KEYBOARD  char (8) + ready out, ack in: while a typed character waits, `char` holds
              it and `ready` is 1; a rising edge on `ack` takes it. `ready` is 0 while
              `ack` is high, so `ready` fed back to `ack` (through a BUF: a part's output
              can't be wired to its own input) and to a CONSOLE's `write` echoes
              every key: the simplest terminal is a KEYBOARD, a BUF and a CONSOLE.
    CONSOLE   char (8) + write in: a rising edge on `write` puts `char` on the screen.
              10 = new line, 8 = backspace, 12 = clear, 9 = tab; 32..126 print; other
              codes show as a middle dot. X or Z on `char` prints nothing.
    RNG       next in, value (width) out: a rising edge on `next` draws fresh random
              bits from the operating system (secrets); `value` holds them.

The others are levels:

    KEY       down out: 1 while its key (a setting) is held, while the board has the
              keyboard (see Host.captured).
    WALLCLOCK clk out: a square wave in real time (a setting, in Hz), not ticks: a
              blinker blinks at the same speed however fast the simulation runs.
    RTC       h (5), m (6), s (6) out: the local time of day.

Keyboard focus: keys on the board are the editor's shortcuts, so KEYBOARD and KEY only
hear keys once the board has them: click either part (Esc gives them back). Headless,
with PIJL_IO=stdio in the environment, KEYBOARD reads standard input and CONSOLE also
writes to standard error (pijl run's own output stays on standard output).
"""

from __future__ import annotations

import os
import secrets
import sys
import threading
import time
from collections import deque

import numpy as np

from pijl.logic import Logic, ints
from pijl.parts import Action, Choice, Look, Mark, Number, PartType

CATEGORY = "HOST I/O"
COLS, ROWS = 32, 8  # a CONSOLE's screen, in characters
QUEUE_MAX = 4096  # typed characters a KEYBOARD keeps before dropping the oldest


class Host:
    """What the parts share with the outside world: who has the keyboard, which keys
    are held, and the KEYBOARD queues typed characters go to. One per process
    (HOST); the editor's side (ui.py) feeds it, headless stdin can too."""

    def __init__(self) -> None:
        self.captured = False  # does the board have the keyboard (KEYBOARD / KEY hear keys)?
        self.held: set[str] = set()  # names of the keys held down, while captured
        self.keyboards: list = []  # live KEYBOARD instances (their part.state has "queue")
        self.on_capture = None  # fn(on: bool): the editor shows it
        self.lock = threading.Lock()
        self._stdin: threading.Thread | None = None

    # ---- keyboard focus ------------------------------------------------------------------

    def capture(self, on: bool) -> None:
        if on == self.captured:
            return
        self.captured = on
        if not on:
            self.held.clear()
        if self.on_capture is not None:
            self.on_capture(on)

    def type(self, text: str) -> None:
        """Characters typed: each KEYBOARD gets them, as bytes (non-ASCII as '?')."""
        codes = [10 if c in "\r\n" else (ord(c) if ord(c) < 128 else 63) for c in text]
        with self.lock:
            for part in self.keyboards:
                q = part.state.setdefault("queue", deque(maxlen=QUEUE_MAX))
                q.extend(codes)

    # ---- headless ------------------------------------------------------------------------

    @property
    def stdio(self) -> bool:
        return os.environ.get("PIJL_IO", "").strip().lower() == "stdio"

    def start_stdin(self) -> None:
        """Headless, with PIJL_IO=stdio: a thread that types what arrives on stdin."""
        if self._stdin is not None or not self.stdio:
            return

        def read() -> None:
            for line in sys.stdin:
                self.type(line)

        self._stdin = threading.Thread(target=read, name="pijl-io-stdin", daemon=True)
        self._stdin.start()


HOST = Host()


def _rising(ctx, key: str, level) -> list[bool]:
    """Per instance: did this 1-lane input go from not-1 to 1 since the last step?"""
    now = np.asarray(level.is1 if isinstance(level, Logic) else level, bool).reshape(-1)
    out = []
    for part, high in zip(ctx.parts, now.tolist()):
        # (a line seen for the first time counts as already high: a part that wakes up
        # to a 1, or to power-on noise, doesn't take that as an edge)
        out.append(high and not part.state.get(key, True))
        part.state[key] = high
    return out


# ---- KEYBOARD -----------------------------------------------------------------------------


class Keyboard(PartType):
    """Typed characters, one at a time: `char` and `ready` while one waits; a rising edge
    on `ack` takes it. Click it to give the board the keyboard (Esc gives it back)."""

    kind = "KEYBOARD"
    ins = ("ack",)
    outs = ("char", "ready")
    widths = {"char": 8}
    category = CATEGORY
    actions = {"clear": Action("Forget what's typed")}
    look = Look(
        body="PART_BODY",
        swatch="LED_ON",
        size=(120, 80),
        face=(
            Mark((20.0, 18.0), radius=5.0),  # lit while the board has the keyboard
            Mark((40.0, 18.0), radius=5.0, pin="ready"),
        ),
    )

    def open(self, part) -> None:
        part.state["queue"] = deque(maxlen=QUEUE_MAX)
        with HOST.lock:
            HOST.keyboards.append(part)
        HOST.start_stdin()

    def close(self, part) -> None:
        with HOST.lock:
            if part in HOST.keyboards:
                HOST.keyboards.remove(part)

    def eval(self, ctx, ack):
        took = _rising(ctx, "ack_was", ack)
        chars, ready = [], []
        with HOST.lock:
            for part, t in zip(ctx.parts, took):
                q = part.state.setdefault("queue", deque(maxlen=QUEUE_MAX))
                if t and q:
                    q.popleft()
                chars.append(q[0] if q else 0)
                # (low while ack is high: so `ready` fed back to `ack` still makes a
                # fresh rising edge for every character)
                ready.append(bool(q) and not part.state["ack_was"])
        return Logic.of_ints(np.array(chars, np.int64), 8), np.array(ready, bool)

    def click(self, part) -> None:
        HOST.capture(True)

    def action(self, ctx, name) -> None:
        if name == "clear":
            with HOST.lock:
                for part in ctx.parts:
                    part.state.get("queue", deque()).clear()

    def face(self, ctx, ack):
        return HOST.captured


# ---- CONSOLE ------------------------------------------------------------------------------


class Screen:
    """A CONSOLE's text: ROWS lines of up to COLS characters, the last one being typed on."""

    def __init__(self) -> None:
        self.lines: list[str] = [""]
        self.version = 0  # bumped on every change (the editor redraws on a new one)

    def put(self, code: int) -> str:
        """Show one byte; returns what it means as text (for stderr), or ""."""
        self.version += 1
        if code == 12:
            self.lines = [""]
            return "\f"
        if code == 10:
            self._newline()
            return "\n"
        if code == 8:
            self.lines[-1] = self.lines[-1][:-1]
            return "\b"
        if code == 9:
            for _ in range(4 - len(self.lines[-1]) % 4):
                self._char(" ")
            return "\t"
        if code == 13:
            return ""
        ch = chr(code) if 32 <= code <= 126 else "·"
        self._char(ch)
        return ch

    def _char(self, ch: str) -> None:
        if len(self.lines[-1]) >= COLS:
            self._newline()
        self.lines[-1] += ch

    def _newline(self) -> None:
        self.lines.append("")
        del self.lines[:-ROWS]

    def text(self) -> str:
        return "\n".join(self.lines)


class Console(PartType):
    """A text screen: a rising edge on `write` shows `char` (10 new line, 8 backspace,
    12 clear). Headless with PIJL_IO=stdio it also goes to standard error."""

    kind = "CONSOLE"
    ins = ("char", "write")
    widths = {"char": 8}
    category = CATEGORY
    actions = {"clear": Action("Clear the screen")}
    look = Look(body="LED_OFF", swatch="LED_ON", size=(280, 160), titled=False, pin_labels=True)

    def open(self, part) -> None:
        part.state["screen"] = Screen()

    def eval(self, ctx, char, write):
        wrote = _rising(ctx, "write_was", write)
        if not any(wrote):
            return ()
        values, known = ints(char)
        out = []
        for part, w, v, k in zip(ctx.parts, wrote, values.tolist(), known.tolist()):
            if w and k:
                out.append(part.state.setdefault("screen", Screen()).put(int(v)))
        if HOST.stdio and out:
            sys.stderr.write("".join(out))
            sys.stderr.flush()
        return ()

    def action(self, ctx, name) -> None:
        if name == "clear":
            for part in ctx.parts:
                part.state.setdefault("screen", Screen()).put(12)


# ---- KEY ----------------------------------------------------------------------------------

KEYS = ("W", "A", "S", "D", "UP", "DOWN", "LEFT", "RIGHT", "SPACE", "ENTER",
        "Z", "X", "C", "Q", "E", "R", "F", "1", "2", "3", "4", "SHIFT")  # fmt: skip
KEY_LABELS = tuple(
    {"UP": "Up arrow", "DOWN": "Down arrow", "LEFT": "Left arrow", "RIGHT": "Right arrow",
     "SPACE": "Space", "ENTER": "Enter", "SHIFT": "Shift"}.get(k, k)
    for k in KEYS
)  # fmt: skip


class Key(PartType):
    """1 while its key is held (once the board has the keyboard: click a KEY or a
    KEYBOARD; Esc gives it back)."""

    kind = "KEY"
    outs = ("down",)
    category = CATEGORY
    settings = {"key": Choice(KEYS, "SPACE", labels=KEY_LABELS, label="Key")}
    look = Look(narrow=True, label="left", lit=("LED_OFF", "LED_ON"), swatch="LED_ON",
                pin_labels=False)

    def eval(self, ctx):
        held = HOST.held if HOST.captured else ()
        return np.array([p["key"] in held for p in ctx.props], bool)

    def click(self, part) -> None:
        HOST.capture(True)


# ---- WALLCLOCK ----------------------------------------------------------------------------


class WallClock(PartType):
    """A clock in real time: `hz` full cycles a second, low for the first half of each,
    however fast or slow the simulation runs. (CLK counts ticks instead.)"""

    kind = "WALLCLOCK"
    title = "WALL CLK"
    outs = ("clk",)
    category = CATEGORY
    settings = {
        "hz": Number(1.0, 0.05, 1000.0, unit="Hz", log=True, label="Frequency",
                     hint="full cycles per second, in real time"),
    }
    look = Look(lit=("LED_OFF", "LED_ON"), swatch="LED_ON", pin_labels=False)

    def open(self, part) -> None:
        part.state["t0"] = time.monotonic()

    def eval(self, ctx):
        now = time.monotonic()
        out = []
        for part in ctx.parts:
            t = now - part.state.setdefault("t0", now)
            out.append((t * float(part.props["hz"])) % 1.0 >= 0.5)
        return np.array(out, bool)


# ---- RTC ----------------------------------------------------------------------------------


class Rtc(PartType):
    """The local time of day: hours (0..23), minutes and seconds, as buses."""

    kind = "RTC"
    outs = ("h", "m", "s")
    widths = {"h": 5, "m": 6, "s": 6}
    category = CATEGORY
    look = Look(swatch="LED_ON")

    def eval(self, ctx):
        t = time.localtime()
        n = ctx.n
        return (
            Logic.of_ints(np.full(n, t.tm_hour), 5),
            Logic.of_ints(np.full(n, t.tm_min), 6),
            Logic.of_ints(np.full(n, min(t.tm_sec, 59)), 6),
        )


# ---- RNG ----------------------------------------------------------------------------------


class Rng(PartType):
    """Real randomness: a rising edge on `next` draws `width` fresh bits from the
    operating system; `value` holds them until the next one."""

    kind = "RNG"
    ins = ("next",)
    outs = ("value",)
    widths = {"value": "width"}
    category = CATEGORY
    settings = {"width": Number(8, 1, 64, unit="bits", label="Width")}
    look = Look(swatch="LED_ON")

    def open(self, part) -> None:
        part.state["value"] = secrets.randbits(int(part.props["width"]))

    def eval(self, ctx, nxt):
        drew = _rising(ctx, "next_was", nxt)
        values = []
        for part, d in zip(ctx.parts, drew):
            w = int(part.props["width"])
            if d or "value" not in part.state:
                part.state["value"] = secrets.randbits(w)
            values.append(part.state["value"])
        w = int(ctx.parts[0].props["width"])  # (one batch = one layout = one width)
        return Logic.of_ints(np.array(values, np.uint64), w)


PARTS: tuple[PartType, ...] = (Keyboard(), Console(), Key(), WallClock(), Rtc(), Rng())
