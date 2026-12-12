"""Macro collapsing in the editor: the gear menu's toggle, what a collapsed macro looks
like and does when asked to show its insides, the status bar's count (see sim/collapse.py,
Editor._set_collapse). Needs a hidden window (see hidden_editor.py)."""

import pytest
from hidden_editor import hidden_editor

from pijl import prefs
from pijl.sim import config as engine_config
from pijl.sim.collapse import CollapsedMacro


@pytest.fixture(scope="module")
def ed(tmp_path_factory):
    before = engine_config.default()
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()
    engine_config.set_default(before)  # (the toggle sets the process-wide default)


def save_as(ed, title):
    ed._record()
    ed._save_as()
    ed.prompt.edit.select_all()
    ed.prompt.type_text(title)
    ed.prompt_enter(ed.prompt)


@pytest.fixture(scope="module")
def board(ed):
    """A half adder (combinational: collapses), an SR latch (feedback: doesn't), and a
    board using both, unsaved."""
    ed._clear_board()
    ed._reset_history(None)
    a, b = ed.add_part("IN", 0, 0), ed.add_part("IN", 0, -80)
    x, n = ed.add_part("XOR", 200, 0), ed.add_part("AND", 200, -80)
    s, c = ed.add_part("OUT", 400, 0), ed.add_part("OUT", 400, -80)
    for src, dst, k in ((a, x, 0), (b, x, 1), (a, n, 0), (b, n, 1)):
        ed.connect(src.part.outputs[0], dst.part.inputs[k])
    ed.connect(x.part.outputs[0], s.part.inputs[0])
    ed.connect(n.part.outputs[0], c.part.inputs[0])
    save_as(ed, "half")

    ed._clear_board()
    ed._reset_history(None)
    ed.doc = None
    s_, r_ = ed.add_part("IN", 0, 0), ed.add_part("IN", 0, -80)
    n1, n2 = ed.add_part("NAND", 200, 0), ed.add_part("NAND", 200, -80)
    q = ed.add_part("OUT", 400, 0)
    ed.connect(s_.part.outputs[0], n1.part.inputs[0])
    ed.connect(r_.part.outputs[0], n2.part.inputs[1])
    ed.connect(n1.part.outputs[0], n2.part.inputs[0])
    ed.connect(n2.part.outputs[0], n1.part.inputs[1])
    ed.connect(n1.part.outputs[0], q.part.inputs[0])
    save_as(ed, "sr latch")

    ed._clear_board()
    ed._reset_history(None)
    ed.doc = None
    i1, i2 = ed.add_part("IN", -300, 0), ed.add_part("IN", -300, -80)
    h = ed.add_part("macro:half", -100, -40)
    latch = ed.add_part("macro:sr latch", 150, -200)
    ed.connect(i1.part.outputs[0], h.part.inputs[0])
    ed.connect(i2.part.outputs[0], h.part.inputs[1])
    ed.connect(h.part.outputs[1], latch.part.inputs[0])
    ed.connect(i2.part.outputs[0], latch.part.inputs[1])
    o = ed.add_part("OUT", 300, -40)
    ed.connect(h.part.outputs[0], o.part.inputs[0])
    ed._record()
    return ed


def macro_types(ed):
    return {p.type.kind: type(p.type) for p in ed.circuit.parts if p.type.kind.startswith("macro:")}


def outputs(ed, a, b):
    """The half adder's sum on the board's OUT, with the INs set to a, b, settled."""
    ins = sorted((p for p in ed.circuit.parts if p.type.kind == "IN"), key=lambda p: p.uid)
    for p, v in zip(ins, (a, b)):
        p.outputs[0].state = v
    ed.circuit.run_until_stable(200)
    out = next(p for p in ed.circuit.parts if p.type.kind == "OUT")
    return str(out.inputs[0].state)


def test_the_toggle_collapses_what_can_be_and_keeps_the_board(board):
    ed = board
    state, steps = ed.history.state, len(ed.history.undo_stack)
    off = [outputs(ed, a, b) for a in (0, 1) for b in (0, 1)]
    assert macro_types(ed) == {"macro:half": type(ed.catalog.get("macro:half")),
                               "macro:sr latch": type(ed.catalog.get("macro:sr latch"))}

    ed._set_collapse(True)
    types = macro_types(ed)
    assert types["macro:half"] is CollapsedMacro  # combinational: one table
    assert types["macro:sr latch"] is not CollapsedMacro  # feedback: expanded
    assert ed.circuit.config.collapse == "macros"
    assert "1 macro on this board" in ed.status.text
    assert (ed.history.state, len(ed.history.undo_stack)) == (state, steps)  # not an edit
    assert [outputs(ed, a, b) for a in (0, 1) for b in (0, 1)] == off
    values, _ = prefs.load()
    assert values["engine.collapse"] == "macros"  # kept, like the launcher's setting

    ed._set_collapse(False)
    assert CollapsedMacro not in macro_types(ed).values()
    assert prefs.load()[0]["engine.collapse"] == "off"


def test_a_collapsed_macro_says_it_has_no_insides_instead_of_crashing(board):
    ed = board
    ed._set_collapse(True)
    try:
        view = next(v for p, v in ed.part_views.items() if p.type.kind == "macro:half")
        assert ed._collapsed(view)
        items = [i.text for i in ed._macro_items(view)]
        assert items[0] == "View (collapsed)"
        ed._view_inside(view)  # (crashed in build_scene: a collapsed macro has no body)
        assert not ed.inside and "lookup table" in ed.status.text
        latch = next(v for p, v in ed.part_views.items() if p.type.kind == "macro:sr latch")
        assert ed._macro_items(latch)[0].text == "View"
        ed._view_inside(latch)  # (an expanded one still opens)
        assert len(ed.inside) == 1
        ed._leave_inside(everything=True)
    finally:
        ed._set_collapse(False)


def test_collapsed_macros_look_different_and_are_counted(board):
    ed = board
    ed._set_collapse(True)
    try:
        view = next(v for p, v in ed.part_views.items() if p.type.kind == "macro:half")
        assert view.part.type.look.body == "COLLAPSED_BODY"
        assert ed.catalog.get("macro:half").look.body == "MACRO_BODY"  # (the macro's own)
        ed.stats.update(time=99.0, frames=1)
        ed._tally(0.0, 0.0, 0.0)
        assert any("1 collapsed" in text for _, text in ed.bar.fields)
    finally:
        ed._set_collapse(False)


def test_the_gear_menu_shows_the_setting(board):
    ed = board
    opened = []
    real = ed._open_menu
    ed._open_menu = lambda x, y, items: opened.append(items)
    try:
        ed._cog_menu()
        row = next(i for i in opened[0] if i.text == "Macro collapsing")
        assert not row.checked
        row.action()
        assert ed.circuit.config.collapse == "macros"
        ed._cog_menu()
        assert next(i for i in opened[1] if i.text == "Macro collapsing").checked
    finally:
        ed._open_menu = real
        ed._set_collapse(False)
