"""IN / OUT buses can show their bits most significant first (right-click -> Flip bit
order): the cells flip, a click on one still toggles its own bit, and undo / redo and
reopening keep the order with the props, which say it only while it's on."""

import pytest
from hidden_editor import hidden_editor

from pijl.logic import ints
from pijl.ui.views import cell_at, face_layout_of


@pytest.fixture(scope="module")
def ed(tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def view(ed, uid):
    return ed.part_views[ed.circuit.part_by_uid[uid]]


def cell_point(v, lane):
    layout = face_layout_of(v.part)
    n = v.part.outputs[0].width if v.part.outputs else v.part.inputs[0].width
    (ax, ay), (bx, _) = layout.a[layout.k - n + lane], layout.b[layout.k - n + lane]
    return v.x + (ax + bx) / 2, v.y + ay


def top_lane(v) -> int:
    layout = face_layout_of(v.part)
    n = 4
    ys = [layout.a[layout.k - n + i][1] for i in range(n)]
    return max(range(n), key=lambda i: ys[i])


def test_msb_on_top_flips_the_cells_and_clicks_follow(ed):
    ed._clear_board()
    ed._reset_history(None)
    sw = ed.add_parts([("IN", 0, 0, None, "", {"width": 4})])[0]
    ed._record()
    uid = sw.part.uid
    assert top_lane(view(ed, uid)) == 0  # (default: lane 0, the least significant, on top)
    ed._run_action([view(ed, uid)], "msb")
    ed._record()
    assert view(ed, uid).part.props["msb"] is True
    v = view(ed, uid)
    assert top_lane(v) == 3
    # a click on a cell toggles that cell's own bit, wherever it's drawn
    wx, wy = cell_point(v, 0)
    assert cell_at(v, wx, wy) == 0
    ed.circuit.click_cell(v.part, cell_at(v, wx, wy))
    assert int(ints(v.part.outputs[0].state)[0]) == 1
    # undo takes the order back with the setting; redo brings it again
    ed._undo()
    assert top_lane(view(ed, uid)) == 0 and not view(ed, uid).part.props.get("msb")
    ed._redo()
    assert top_lane(view(ed, uid)) == 3


def test_the_order_is_kept_in_the_board(ed):
    from pijl.ui.document import part_data

    ed._clear_board()
    ed._reset_history(None)
    led = ed.add_parts([("OUT", 0, 0, None, "", {"width": 4, "msb": True})])[0]
    assert top_lane(led) == 3  # (made from props that say so: drawn so from the start)
    assert part_data(led)[4]["msb"] is True
