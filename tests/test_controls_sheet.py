"""The Controls sheet (cogwheel -> Controls) takes keys, text and clicks like any
prompt, and Esc closes it. (It once had no text field to report, and every key or
click while it was open raised, so it couldn't be closed.)"""

import pytest
from hidden_editor import hidden_editor
from pyglet.window import key, mouse


@pytest.fixture(scope="module")
def ed(tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def test_the_controls_sheet_takes_input_and_closes_on_esc(ed):
    from pijl.ui.controls import ControlsSheet
    from pijl.ui.editor import Mode

    ed._show_controls()
    assert ed.mode is Mode.PROMPT and isinstance(ed.prompt, ControlsSheet)
    ed.dispatch_event("on_key_press", key.A, 0)
    ed.dispatch_event("on_text", "a")
    ed.dispatch_event("on_text_motion", key.MOTION_DOWN)
    ed.dispatch_event("on_key_press", key.PAGEDOWN, 0)
    ed.dispatch_event("on_mouse_scroll", ed.width / 2, ed.height / 2, 0, -1)
    ed.dispatch_event("on_mouse_motion", ed.width / 2, ed.height / 2, 0, 0)
    ed.dispatch_event("on_mouse_press", ed.width / 2, ed.height / 2, mouse.LEFT, 0)
    ed.dispatch_event("on_mouse_release", ed.width / 2, ed.height / 2, mouse.LEFT, 0)
    ed.update(0.016)
    assert ed.mode is Mode.PROMPT  # (a click on it keeps it open)
    ed.dispatch_event("on_key_press", key.ESCAPE, 0)
    assert ed.mode is Mode.IDLE and ed.prompt is None
