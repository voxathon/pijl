"""Running the simulation in the editor: pause (Space), step a tick (.), step a clock
cycle (Shift+.), speed (- / =), and breakpoints: the BREAK part, which asks the run
to stop (Part.stop) when what it watches rises, falls, changes or becomes a value."""

import numpy as np
import pytest
from hidden_editor import hidden_editor
from pyglet.window import key

from pijl.parts import TEMPLATES, fresh_props, registry
from pijl.sim import Circuit


def board():
    reg = registry.load(TEMPLATES)
    c = Circuit(reg)
    t = reg.get("BREAK")
    return c, reg, t


def watch(c, t, **props):
    b = c.add_parts([t], [None], props=[fresh_props(t) | props])[0]
    a = c.add_parts([c.registry.get("IN")], [None], props=[{"width": props.get("width", 1)}])[0]
    c.connect(a.outputs[0], b.inputs[0])
    c.run_until_stable(10)
    return a.outputs[0], b


@pytest.mark.parametrize(
    ("when", "seq", "fires"),
    [
        ("rises", [1, 0, 1], [True, False, True]),
        ("falls", [1, 0, 1], [False, True, False]),
        ("changes", [1, 0, 0], [True, True, False]),
    ],
)
def test_break_fires_on_the_change_it_watches_for(when, seq, fires):
    c, _reg, t = board()
    sw, _b = watch(c, t, when=when)
    assert c.stops == []  # (not for the level it powers on with)
    got = []
    for level in seq:
        sw.state = bool(level)
        c.run_until_stable(10)
        got.append(bool(c.stops))
        c.stops.clear()
    assert got == fires


def test_break_on_a_bus_value_and_off():
    c, _reg, t = board()
    sw, b = watch(c, t, when="becomes", value=5, width=8)
    for v in (3, 5, 5, 6, 5):
        sw.state = v
        c.run_until_stable(10)
    assert c.stops == ["BREAK: became 0x5", "BREAK: became 0x5"]
    c.stops.clear()
    b.props["on"] = False
    sw.state = 1
    c.run_until_stable(10)
    sw.state = 5
    c.run_until_stable(10)
    assert c.stops == []


def test_stops_dont_pile_up_headless():
    c, _reg, t = board()
    sw, _b = watch(c, t, when="changes")
    for v in range(40):
        sw.state = bool(v % 2)
        c.step()
        c.step()
    assert len(c.stops) == 8


def test_a_new_clock_doesnt_settle():
    """Settling noise (new parts take their outputs half the time, for a while) is for
    parts in loops; a CLK has no inputs, and noise made it skip edges for 64 ticks."""
    reg = registry.load(TEMPLATES)
    c = Circuit(reg, settle_ticks=64)
    clk = c.add_parts([reg.get("CLK")], [None], props=[{"period": 10}])[0]
    trace = ""
    for _ in range(40):
        c.step()
        trace += "1" if bool(clk.outputs[0].state) else "0"
    assert trace == "0000011111" * 4


# ---- the editor ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def ed(tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def fresh(ed):
    ed._clear_board()
    ed._reset_history(None)
    ed.running, ed.speed, ed.stopped_by = True, 0, ""
    ed.circuit.stops.clear()


def press(ed, symbol, mods=0):
    ed.dispatch_event("on_key_press", symbol, mods)


def test_space_pauses_and_dot_steps_one_tick(ed):
    fresh(ed)
    ed.update(0.016)
    t0 = ed.circuit.tick
    ed.update(0.016)
    assert ed.circuit.tick == t0 + 1 and ed.bar.run.text == "RUN 1x"
    press(ed, key.SPACE)
    t1 = ed.circuit.tick
    for _ in range(5):
        ed.update(0.016)
    assert ed.circuit.tick == t1 and ed.bar.run.text == "PAUSED"
    press(ed, key.PERIOD)
    press(ed, key.PERIOD)
    assert ed.circuit.tick == t1 + 2 and not ed.running
    press(ed, key.SPACE)
    ed.update(0.016)
    assert ed.running and ed.circuit.tick == t1 + 3


def test_speed_runs_more_ticks_a_frame(ed):
    fresh(ed)
    press(ed, key.EQUAL)
    press(ed, key.EQUAL)  # (1 -> 2 -> 5)
    t0 = ed.circuit.tick
    ed.update(0.016)
    assert ed.circuit.tick == t0 + 5 and ed.bar.run.text == "RUN 5x"
    press(ed, key.MINUS)
    ed.update(0.016)  # (the bar shows it next frame)
    assert ed.bar.run.text == "RUN 2x"


def test_shift_dot_steps_to_the_next_clock_edge(ed):
    fresh(ed)
    clk = ed.add_part("CLK", 0, 0)
    press(ed, key.SPACE)
    press(ed, key.PERIOD, key.MOD_SHIFT)
    assert bool(clk.part.outputs[0].state)  # (just rose)
    t = ed.circuit.tick
    press(ed, key.PERIOD, key.MOD_SHIFT)
    assert ed.circuit.tick - t == 32 and bool(clk.part.outputs[0].state)  # (one period)


def test_a_break_part_pauses_the_run_and_says_why(ed):
    fresh(ed)
    clk, brk = ed.add_parts([("CLK", 0, 0, None, "", None), ("BREAK", 200, 0, None, "tock", None)])
    ed.connect(clk.part.outputs[0], brk.part.inputs[0])
    ed._record()
    ed._set_speed(5)  # (50 ticks a frame: the stop is mid-frame)
    for _ in range(3):
        ed.update(0.016)
        if not ed.running:
            break
    assert not ed.running and ed.stopped_by == "tock: rose"
    assert ed.bar.run.text == "BREAK" and bool(clk.part.outputs[0].state)
    tick = ed.circuit.tick
    ed.update(0.016)
    assert ed.circuit.tick == tick  # (stays paused)
    lamp = ed.circuit.face_codes(brk.part.type, np.array([brk.part.slot]))
    assert lamp.tolist() == [[1]]  # (its lamp: lit while paused on it)
    press(ed, key.SPACE)
    ed.update(0.016)  # (50 ticks: past the next rise, a period later)
    assert not ed.running and ed.stopped_by == "tock: rose" and ed.circuit.tick > tick


def test_break_has_no_hardware(ed):
    from pijl.ui.sv_export import live

    fresh(ed)
    a, brk = ed.add_parts([("IN", 0, 0, None, "a", None), ("BREAK", 200, 0, None, "", None)])
    ed.connect(a.part.outputs[0], brk.part.inputs[0])
    ed._record()
    text = live(ed.catalog, ed.history.current, None).text
    assert "unmapped" not in text and "a breakpoint on" in text
