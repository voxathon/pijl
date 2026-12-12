"""The Host I/O bundled mod (bundled/io): its parts reach every registry, the
handshakes work at any speed, and the editor gives the circuit the keyboard on a
click. The editor half needs GL (a hidden window, see hidden_editor.py) and is
skipped where there's none."""

import io as stdio_module
import sys
import time
from collections import deque
from pathlib import Path

import pytest
from hidden_editor import hidden_editor

from pijl import mods
from pijl.logic import Logic, ints
from pijl.parts import TEMPLATES, registry
from pijl.sim import Circuit

SHIPPED = Path(mods.__file__).parent / "bundled"
PATCHED = ("__init__", "on_key_press", "on_key_release", "on_text", "on_text_motion",
           "_move_keys", "update")  # fmt: skip


@pytest.fixture(scope="module")
def io(tmp_path_factory):
    """The mod, enabled and loaded; its registry and editor patches are taken back."""
    try:
        import pijl.ui.editor as editor_mod  # (before loading: the editor patch lands now)
    except Exception:  # noqa: BLE001 (no GL here: the editor half is skipped, the rest runs)
        editor_mod = None
    saved = {n: getattr(editor_mod.Editor, n) for n in PATCHED} if editor_mod else {}
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(mods, "BUNDLED", SHIPPED)
        mp.setenv("PIJL_DATA", str(tmp_path_factory.mktemp("data")))
        mp.setenv("PIJL_MODS", "")
        mp.setenv("PIJL_SAFE", "")
        mp.setattr(registry.Registry, "load_folder", registry.Registry.load_folder)
        before = mods._report  # (load() runs once per process: an earlier test's report
        mods._report = None  # would stand in for ours)
        mods.plan()
        mods.enable("io")
        rep = mods.load()
        assert [m.name for m in rep.loaded] == ["io"] and not rep.problems, rep.problems
        yield sys.modules["pijl_mods.io"]
        for n, f in saved.items():
            setattr(editor_mod.Editor, n, f)
        mods._report = before
        mods._hooks.clear()
        mods._tracebacks.clear()
        for name in [n for n in sys.modules if n == mods.PACKAGE or n.startswith(mods.PACKAGE + ".")]:
            del sys.modules[name]


@pytest.fixture
def host(io):
    h = io.HOST
    h.captured, h.on_capture = False, None
    h.held.clear()
    h.keyboards.clear()
    yield h
    h.captured, h.on_capture = False, None
    h.held.clear()
    h.keyboards.clear()


def circuit():
    return Circuit(registry.load(TEMPLATES))


def terminal(c):
    """KEYBOARD -> CONSOLE, with ready fed back to ack through a BUF: the echo loop."""
    kb, buf, con = c.add_part("KEYBOARD"), c.add_part("BUF"), c.add_part("CONSOLE")
    c.connect(kb.outputs[0], con.inputs[0])
    c.connect(kb.outputs[1], con.inputs[1])
    c.connect(kb.outputs[1], buf.inputs[0])
    c.connect(buf.outputs[0], kb.inputs[0])
    return kb, con


def run(c, ticks):
    for _ in range(ticks):
        c.step()


# ---- no GL ----------------------------------------------------------------------------


def test_every_registry_gets_the_io_parts(io, tmp_path):
    reg = registry.load(TEMPLATES)
    kinds = {"KEYBOARD", "CONSOLE", "KEY", "WALLCLOCK", "RTC", "RNG"}
    assert kinds <= {t.kind for t in reg} and not reg.errors
    assert {reg.get(k).category for k in kinds} == {"HOST I/O"}
    (tmp_path / "mine.py").write_text(
        "from pijl.parts import part\nAPI = 2\n"
        "def register(reg):\n    reg.add(part('RNG', ins=('a',), outs=('b',), eval=lambda a: a))\n"
    )
    assert registry.load(tmp_path).get("RNG").ins == ("a",)  # (the project's own wins)


def test_the_echo_terminal_types_everything_in_order(host):
    c = circuit()
    kb, con = terminal(c)
    host.type("Hello\nworld")
    run(c, 200)
    assert con.state["screen"].text() == "Hello\nworld" and not kb.state["queue"]


def test_backspace_tab_clear_and_the_screen_scrolls(host, io):
    c = circuit()
    _, con = terminal(c)
    host.type("abc\bd\tx")
    run(c, 200)
    assert con.state["screen"].text() == "abd x"
    host.type("\x0c" + "".join(f"{i}\n" for i in range(12)))  # clear, then 12 lines
    run(c, 600)
    lines = con.state["screen"].lines
    assert len(lines) == io.parts.ROWS and lines[0] == "5" and lines[-1] == ""
    host.type("y" * 40)  # wraps at COLS
    run(c, 600)
    assert con.state["screen"].lines[-2] == "y" * io.parts.COLS


def test_the_console_prints_on_rising_edges_of_known_chars_only(host):
    from pijl.logic import X

    c = circuit()
    con = c.add_part("CONSOLE")
    char = c.add_parts([c.registry.get("IN")], [None], props=[{"width": 8}])[0]
    write = c.add_part("IN")
    c.connect(char.outputs[0], con.inputs[0])
    c.connect(write.outputs[0], con.inputs[1])
    char.outputs[0].state = Logic.of_ints(65, 8)
    for level in (0, 1, 1, 0, 1, 0, 0, 1, 0):
        write.outputs[0].state = bool(level)
        run(c, 3)
    assert con.state["screen"].text() == "AAA"  # 3 rising edges; nothing while it stays high
    char.outputs[0].state = X  # (an unknown char prints nothing)
    write.outputs[0].state = True
    run(c, 3)
    assert con.state["screen"].text() == "AAA"


def test_key_is_down_only_while_the_board_has_the_keyboard(host):
    c = circuit()
    k = c.add_part("KEY")
    k.props["key"] = "W"
    host.held.add("W")
    run(c, 2)
    assert str(k.outputs[0].state) == "0"  # (not captured: keys are the editor's)
    host.capture(True)
    host.held.add("W")
    run(c, 2)
    assert str(k.outputs[0].state) == "1"
    host.capture(False)  # (Esc) -- held keys are forgotten
    run(c, 2)
    assert str(k.outputs[0].state) == "0" and not host.held


def test_the_wallclock_follows_real_time_not_ticks(host, io, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(io.parts.time, "monotonic", lambda: now[0])
    c = circuit()
    clk = c.add_part("WALLCLOCK")
    clk.props["hz"] = 2.0  # a full cycle every 0.5 s: low for 0.25, then high
    seen = []
    for t in (0.0, 0.1, 0.3, 0.45, 0.55, 0.8):
        now[0] = 100.0 + t
        run(c, 50)  # (any number of ticks: only time counts)
        seen.append(str(clk.outputs[0].state))
    assert seen == ["0", "0", "1", "1", "0", "1"]


def test_the_rtc_shows_the_time_of_day(host, io, monkeypatch):
    monkeypatch.setattr(io.parts.time, "localtime", lambda: time.struct_time((2026, 12, 11, 23, 7, 42, 4, 345, 0)))
    c = circuit()
    rtc = c.add_part("RTC")
    run(c, 2)
    assert [int(ints(p.state)[0]) for p in rtc.outputs] == [23, 7, 42]


def test_the_rng_draws_on_rising_edges_only(host, io, monkeypatch):
    draws = iter(range(1, 100))
    monkeypatch.setattr(io.parts.secrets, "randbits", lambda w: next(draws))
    c = circuit()
    rng, nxt = c.add_part("RNG"), c.add_part("IN")
    c.connect(nxt.outputs[0], rng.inputs[0])
    run(c, 3)
    first = int(ints(rng.outputs[0].state)[0])
    for level in (1, 1, 1, 0, 0, 1):
        nxt.outputs[0].state = bool(level)
        run(c, 3)
    assert int(ints(rng.outputs[0].state)[0]) == first + 2  # two rising edges, two draws
    assert rng.outputs[0].width == 8


def test_headless_stdio_reads_stdin_and_writes_stderr(host, io, monkeypatch, capsys):
    monkeypatch.setenv("PIJL_IO", "stdio")
    monkeypatch.setattr(sys, "stdin", stdio_module.StringIO("hi\nthere\n"))
    monkeypatch.setattr(host, "_stdin", None)
    c = circuit()
    kb, con = terminal(c)  # (open() starts the stdin reader)
    host._stdin.join(timeout=5)
    run(c, 200)
    assert con.state["screen"].text() == "hi\nthere\n"
    assert capsys.readouterr().err == "hi\nthere\n"
    assert isinstance(kb.state["queue"], deque)


# ---- the editor ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def ed(io, tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def test_clicking_a_keyboard_gives_the_circuit_the_keyboard(ed, host):
    from pyglet.window import key

    ed._clear_board()
    ed._reset_history(None)
    kb = ed.add_part("KEYBOARD", 0, 0)
    shown = []
    host.on_capture = shown.append  # (the editor's own shows a notice)
    ed.circuit.click(kb.part)
    assert host.captured
    cam = (ed.camera.x, ed.camera.y)
    ed.dispatch_event("on_key_press", key.A, 0)
    ed.dispatch_event("on_text", "hi")
    ed._move_keys(0.5)  # (WASD don't move the view while the circuit has the keyboard)
    assert (ed.camera.x, ed.camera.y) == cam
    assert "A" in host.held and list(kb.part.state["queue"]) == [104, 105]
    ed.dispatch_event("on_key_release", key.A, 0)
    assert "A" not in host.held
    ed.dispatch_event("on_key_press", key.ESCAPE, 0)
    assert not host.captured and shown == [True, False]


def test_a_console_draws_its_screen_on_its_body(ed, host):
    ed._clear_board()
    ed._reset_history(None)
    con = ed.add_part("CONSOLE", 0, 0)
    con.part.state["screen"].put(ord("O"))
    con.part.state["screen"].put(ord("K"))
    ed.update(0.016)
    _, labels = ed._io_screens[con.part]
    assert labels[0].text == "OK" and len(labels) == 8
    x0, y0 = labels[0].x, labels[0].y
    con.move_to(100, 100)
    ed.update(0.016)
    assert (labels[0].x, labels[0].y) != (x0, y0)  # (the text moves with the body)
    ed._clear_board()
    ed.update(0.016)
    assert con.part not in ed._io_screens  # (and goes with it)
