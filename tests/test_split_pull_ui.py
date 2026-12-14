"""SPLIT's Pull in the editor: setting it rebuilds the part with its pins (and wires)
kept, the title says so (SPLIT=0 / SPLIT=1), and undo takes it back."""

import pytest
from hidden_editor import hidden_editor

from pijl.logic import ints


@pytest.fixture(scope="module")
def ed(tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def test_pull_shows_in_the_title_keeps_wires_and_undoes(ed):
    ed._clear_board()
    ed._reset_history(None)
    sw, s, led = ed.add_parts([
        ("IN", -200, 0, None, "", {"width": 4}),
        ("SPLIT", 0, 0, None, "", {"width": 8, "pattern": "4", "flip": True}),
        ("OUT", 200, 0, None, "", {"width": 8}),
    ])  # fmt: skip
    ed.connect(sw.part.outputs[0], s.part.inputs[0])
    ed.connect(s.part.outputs[0], led.part.inputs[0])
    ed._record()
    sw.part.outputs[0].state = 0b0101
    wires = len(ed.wire_views)

    def split():
        return next(v for v in ed.part_views.values() if v.part.kind == "SPLIT")

    def bus():
        out = next(v for v in ed.part_views.values() if v.part.kind == "OUT").part
        ed.circuit.run_until_stable(20)
        v, known = ints(out.inputs[0].state)
        return int(v) if known else None

    assert split().title == "SPLIT" and bus() is None  # (top lanes: Z)
    assert ed._set_setting([split()], "pull", "down")
    ed._record()  # (as the menu's edit ends: one undo step)
    assert split().title == "SPLIT=0" and len(ed.wire_views) == wires
    assert bus() == 0b0101
    assert ed._set_setting([split()], "pull", "up")
    ed._record()
    assert split().title == "SPLIT=1" and bus() == 0xF5
    ed._undo()
    assert split().title == "SPLIT=0" and bus() == 0b0101
    ed._undo()
    assert split().title == "SPLIT" and bus() is None
