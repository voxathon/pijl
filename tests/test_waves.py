"""Waveforms: the PROBE part records a signal's changes, the editor's panel (Ctrl+T)
draws them, and vcd_text writes them for GTKWave."""

import pytest
from hidden_editor import hidden_editor
from pyglet.window import key

from pijl.parts import TEMPLATES, fresh_props, registry
from pijl.sim import Circuit


def circuit():
    reg = registry.load(TEMPLATES)
    return Circuit(reg), reg


def probe(c, reg, **props):
    t = reg.get("PROBE")
    return c.add_parts([t], [None], props=[fresh_props(t) | props])[0]


def test_a_probe_records_each_change_once():
    c, reg = circuit()
    clk = c.add_parts([reg.get("CLK")], [None], props=[{"period": 4}])[0]
    p = probe(c, reg)
    c.connect(clk.outputs[0], p.inputs[0])
    for _ in range(12):
        c.step()
    ticks, values = p.state["ticks"], p.state["values"]
    assert values[1:] == [0, 1, 0, 1, 0, 1]  # (after one tick of X: the wire's first carry)
    assert [b - a for a, b in zip(ticks[1:], ticks[2:])] == [2] * 5  # (half a period apart)


def test_a_probe_on_a_bus_and_unknowns():
    c, reg = circuit()
    sw = c.add_parts([reg.get("IN")], [None], props=[{"width": 8}])[0]
    p = probe(c, reg, width=8)
    loose = probe(c, reg)  # (nothing wired: Z)
    c.connect(sw.outputs[0], p.inputs[0])
    for v in (5, 5, 200):
        sw.outputs[0].state = v
        c.run_until_stable(10)
    assert p.state["values"][-2:] == [5, 200]
    assert loose.state["values"] == [-2]


def test_probes_keep_the_latest_changes():
    c, reg = circuit()
    clk = c.add_parts([reg.get("CLK")], [None], props=[{"period": 2}])[0]
    p = probe(c, reg)
    c.connect(clk.outputs[0], p.inputs[0])
    p.state["ticks"] = list(range(200_000))
    p.state["values"] = [i % 2 for i in range(200_000)]
    c.step()
    c.step()
    assert len(p.state["ticks"]) <= 100_002


def test_vcd_text_reads_back():
    from pijl.ui.waves import Row, vcd_text

    rows = [Row("clk", 1, [0, 2, 4], [0, 1, 0], (0, 0, 0)),
            Row("my bus", 4, [0, 3], [10, -1], (0, 0, 0)),
            Row("clk", 1, [1], [-2], (0, 0, 0))]  # fmt: skip
    text = vcd_text(rows, scope="my board", date="today")
    assert "$timescale 1ns $end" in text and "$scope module my_board $end" in text
    assert "$var wire 1 ! clk $end" in text and '$var wire 4 " my_bus $end' in text
    assert "$var wire 1 # clk_2 $end" in text  # (names made unique)
    body = text.split("$enddefinitions $end\n")[1].split("\n")
    assert body[:6] == ["#0", "$dumpvars", "0!", 'b1010 "', "$end", "#1"]
    assert "z#" in body and "#3" in body and 'bx "' in body and "1!" in body


# ---- the editor ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def ed(tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def fresh(ed):
    ed._clear_board()
    ed._reset_history(None)
    if ed.waves is not None:
        ed._toggle_waves()
    ed.running, ed.speed, ed.stopped_by = True, 0, ""


def test_ctrl_t_shows_the_boards_probes_top_to_bottom(ed):
    fresh(ed)
    cat = ed.catalog
    views = ed.add_parts([
        ("CLK", -300, 0, None, "", None),
        ("PROBE", 0, -100, None, "low", fresh_props(cat.get("PROBE"))),
        ("PROBE", 0, 100, None, "high", fresh_props(cat.get("PROBE"))),
    ])  # fmt: skip
    ed.connect(views[0].part.outputs[0], views[2].part.inputs[0])
    ed._record()
    ed.dispatch_event("on_key_press", key.T, key.MOD_CTRL)
    assert ed.waves is not None
    for _ in range(40):
        ed.update(0.016)
    rows = ed._wave_rows()
    assert [r.name for r in rows] == ["high", "low"]
    assert len(rows[0].ticks) >= 2 and ed.waves.end == ed.circuit.tick  # (live)
    assert ed.waves.lines.vlist is not None  # (it drew)
    ed.dispatch_event("on_key_press", key.T, key.MOD_CTRL)
    assert ed.waves is None


def test_the_panel_zooms_pans_and_goes_live_again(ed):
    fresh(ed)
    ed._toggle_waves()
    w = ed.waves
    ed.update(0.016)
    mx, my = w.wave_x + w.wave_w / 2, w.y + 20
    scale = w.scale
    ed.dispatch_event("on_mouse_scroll", mx, my, 0, 2)
    assert w.scale < scale and w.follow  # (zoomed in, still live)
    ed.dispatch_event("on_mouse_press", mx, my, 1, 0)
    ed.dispatch_event("on_mouse_drag", mx + 50, my, 50, 0, 1, 0)
    ed.dispatch_event("on_mouse_release", mx + 50, my, 1, 0)
    assert not w.follow and not ed._wave_drag
    end = w.end
    ed.update(0.016)
    assert w.end == end  # (panned: stays put while the run goes on)
    lx = (w.hits["live"][0] + w.hits["live"][1]) / 2
    ed.dispatch_event("on_mouse_press", lx, w.top - 5, 1, 0)
    ed.update(0.016)
    assert w.follow and w.end == ed.circuit.tick


def test_hover_reads_values_and_vcd_saves(ed, tmp_path):
    fresh(ed)
    sw, pr = ed.add_parts([("IN", -200, 0, None, "", {"width": 4}),
                           ("PROBE", 0, 0, None, "nib", fresh_props(ed.catalog.get("PROBE")) | {"width": 4})])  # fmt: skip
    ed.connect(sw.part.outputs[0], pr.part.inputs[0])
    ed._record()
    ed._toggle_waves()
    for v in (3, 9):
        sw.part.outputs[0].state = v
        for _ in range(5):
            ed.update(0.016)
    ed.running = False  # (so the time axis holds still)
    ed.update(0.016)
    row = ed._wave_rows()[0]
    t = row.ticks[row.values.index(3)]
    w = ed.waves
    ed.dispatch_event("on_mouse_motion", w.x_of(t + 0.5), w.y + 20, 0, 0)
    ed.update(0.016)
    assert w.info.text.startswith(f"tick {t}")
    shown = [lab.text for lab in w.pool[: w.used]]
    assert "nib" in shown and "3" in shown  # (the value at the cursor, in the names column)
    ed._save_vcd_dialog()
    for _ in range(len(ed.prompt.text)):  # (clear the suggested name)
        ed.prompt.motion(key.MOTION_BACKSPACE)
    ed.prompt.type_text(str(tmp_path / "out.vcd"))
    ed.dispatch_event("on_key_press", key.ENTER, 0)
    text = (tmp_path / "out.vcd").read_text()
    assert "$var wire 4 ! nib $end" in text and "b11 !" in text and "b1001 !" in text
