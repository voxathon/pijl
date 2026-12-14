"""Wiring two pins of different widths is refused, as before, but no longer silently:
the click says why (it used to do nothing, which reads as a broken click)."""

import pytest
from hidden_editor import hidden_editor
from pyglet.window import mouse


@pytest.fixture(scope="module")
def ed(tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def click_wire(ed, a, b):
    """Click pin a, then pin b, as a person would."""
    for pin in (a, b):
        x, y = ed.camera.world_to_screen(*ed.pin_pos(pin))
        ed.on_mouse_motion(x, y, 0, 0)
        ed.on_mouse_press(x, y, mouse.LEFT, 0)
        ed.on_mouse_release(x, y, mouse.LEFT, 0)


def test_a_width_clash_is_refused_and_says_why(ed):
    ed._clear_board()
    ed.camera.center_on(0, 0, ed.width, ed.height)
    src, dst = ed.add_parts([("IN", -100, 0, None, "", {"width": 1}), ("OUT", 100, 0, None, "", {"width": 8})])
    before = len(ed.wire_views)
    click_wire(ed, src.part.outputs[0], dst.part.inputs[0])
    assert len(ed.wire_views) == before
    assert "can't wire 1 lane to 8 lanes" in ed.status.text
    ed._cancel()


def test_equal_widths_still_wire(ed):
    ed._clear_board()
    ed.camera.center_on(0, 0, ed.width, ed.height)
    src, dst = ed.add_parts([("IN", -100, 0, None, "", {"width": 8}), ("OUT", 100, 0, None, "", {"width": 8})])
    before = len(ed.wire_views)
    click_wire(ed, src.part.outputs[0], dst.part.inputs[0])
    assert len(ed.wire_views) == before + 1


def test_width_clash_message():
    from pijl.ui.editor import Editor

    class E:
        def __init__(self, width):
            self.width = width

    assert Editor.width_clash(E(4), E(4)) is None
    assert Editor.width_clash(E(8), E(1)).startswith("can't wire 8 lanes to 1 lane:")
