"""Make macro from selection (Ctrl+G) and Explode (Ctrl+Shift+G) in the real editor (see
ui/macro_ops.py): the prompt, the board afterwards still computing the same, one
undo step each. Needs GL (a hidden window, see hidden_editor.py); skipped where
there's none. The cutting itself is tested without a window in test_extract.py."""

import itertools

import pytest
from hidden_editor import hidden_editor

from pijl.logic import ONE, ZERO
from pijl.snapshot import MACRO


@pytest.fixture(scope="module")
def ed(tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


@pytest.fixture
def board(ed):
    ed._cancel()
    ed._clear_board()
    ed.circuit.settle_ticks = 0
    ed._reset_history(None)
    return ed


def key_press(ed, symbol, modifiers=0):
    ed.dispatch_event("on_key_press", symbol, modifiers)


def type_text(ed, text):
    from pyglet.window import key

    for ch in text:
        ed.dispatch_event("on_text", ch)
    key_press(ed, key.ENTER)


def undo(ed, redo=False):
    from pyglet.window import key

    key_press(ed, key.Y if redo else key.Z, key.MOD_CTRL)


def adder(ed):
    """A full adder: three switches, five gates, two LEDs; the switches fan out
    through branches (junctions) as well as pin-to-pin wires."""
    a, b, c = (ed.add_part("IN", 0, y) for y in (200, 100, 0))
    x1, n1 = ed.add_part("XOR", 200, 200), ed.add_part("AND", 200, 100)
    x2, n2 = ed.add_part("XOR", 400, 200), ed.add_part("AND", 400, 100)
    o = ed.add_part("OR", 600, 100)
    s, co = ed.add_part("OUT", 800, 200), ed.add_part("OUT", 800, 100)
    P = lambda v, i=0: v.part.inputs[i]  # noqa: E731
    Q = lambda v: v.part.outputs[0]  # noqa: E731
    wa = ed.connect(Q(a), P(x1, 0), [(100, 230)])
    ed.connect(wa, P(n1, 0), [(100, 130)], (100, 230))
    wb = ed.connect(Q(b), P(x1, 1), [(120, 210)])
    ed.connect(wb, P(n1, 1), [(120, 110)], (120, 210))
    ed.connect(Q(x1), P(x2, 0))
    ed.connect(Q(x1), P(n2, 0))
    wc = ed.connect(Q(c), P(x2, 1), [(360, 20), (360, 210)])
    ed.connect(wc, P(n2, 1), [(360, 110)], (360, 110))
    ed.connect(Q(n1), P(o, 1))
    ed.connect(Q(n2), P(o, 0))
    ed.connect(Q(x2), P(s, 0))
    ed.connect(Q(o), P(co, 0))
    ed._record()
    return (a, b, c), (x1, n1, x2, n2, o), (s, co)


def truth(ed, ins, outs):
    rows = []
    for bits in itertools.product((0, 1), repeat=len(ins)):
        for v, bit in zip(ins, bits):
            v.part.outputs[0].state = bool(bit)
        for _ in range(30):
            ed.circuit.step()
        rows.append(tuple(v.part.inputs[0].state for v in outs))
    return rows


def kinds(ed):
    return sorted(v.part.kind for v in ed.part_views.values())


def test_ctrl_g_makes_a_macro_in_place(board):
    from pyglet.window import key

    ed = board
    ins, gates, outs = adder(ed)
    want = truth(ed, ins, outs)
    assert want[3] == (ZERO, ONE) and want[7] == (ONE, ONE)  # 0+1+1, 1+1+1
    before = kinds(ed)
    ed.selection.set(parts=gates[:2])
    key_press(ed, key.G, key.MOD_CTRL)
    assert ed.mode.name == "PROMPT"
    type_text(ed, "half adder")
    assert ed.mode.name == "IDLE"
    id = ed.store.find("half adder")
    assert id is not None
    (inst,) = [v for v in ed.part_views.values() if v.part.kind == MACRO + id]
    assert ed.selection.parts == {inst}
    assert kinds(ed).count("XOR") == 1 and kinds(ed).count("AND") == 1
    assert len(inst.part.inputs) == 2 and len(inst.part.outputs) == 2
    # centered where the two gates were (on the grid)
    assert abs((inst.x + inst.w / 2) - 240) <= 10
    assert truth(ed, ins, outs) == want
    # one undo step: the gates come back
    undo(ed)
    assert kinds(ed) == before
    assert truth(ed, ins, outs) == want
    undo(ed, redo=True)
    assert MACRO + id in kinds(ed)
    assert truth(ed, ins, outs) == want


def test_explode_puts_the_parts_back(board):
    from pyglet.window import key

    ed = board
    ins, gates, outs = adder(ed)
    want = truth(ed, ins, outs)
    before = kinds(ed)
    ed.selection.set(parts=gates[2:])
    key_press(ed, key.G, key.MOD_CTRL)
    type_text(ed, "tail")
    (inst,) = ed.selection.parts
    assert truth(ed, ins, outs) == want
    key_press(ed, key.G, key.MOD_CTRL | key.MOD_SHIFT)
    assert kinds(ed) == before
    assert len(ed.selection.parts) == 3
    assert truth(ed, ins, outs) == want
    undo(ed)
    assert MACRO + ed.store.find("tail") in kinds(ed)
    assert truth(ed, ins, outs) == want


def test_a_taken_name_is_refused_and_ports_cant_go_in(board):
    from pyglet.window import key

    ed = board
    ins, gates, _outs = adder(ed)
    ed.selection.set(parts=[gates[0]])
    key_press(ed, key.G, key.MOD_CTRL)
    type_text(ed, "one")
    ed.selection.set(parts=[gates[1]])
    key_press(ed, key.G, key.MOD_CTRL)
    type_text(ed, "One")
    assert ed.mode.name == "PROMPT"
    assert "already exists" in " ".join(h.text for h in ed.prompt.hints)
    key_press(ed, key.ESCAPE)
    assert ed.mode.name == "IDLE"
    ed.selection.set(parts=[ins[0], gates[1]])
    key_press(ed, key.G, key.MOD_CTRL)
    assert ed.mode.name == "IDLE" and "IN and OUT" in ed.status.text


def test_the_right_click_menus_have_it(board):
    ed = board
    _ins, gates, _outs = adder(ed)
    ed.selection.set(parts=gates[:3])
    v = gates[0]
    wx, wy = v.x + v.w / 2, v.y + v.h / 2
    ed._item_menu(*ed.camera.world_to_screen(wx, wy), wx, wy, 0)
    labels = [i.text for i in ed.menu.panels[0].items]
    assert "Make macro from selection..." in labels
    ed._close_menu()
