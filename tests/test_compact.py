"""A bus IN / OUT / CONST can be compact (right-click -> Compact): one block with its
number in hex instead of a cell per lane. Its body is a one-lane part's height, its
cells (and so clicks on them) are gone, and its wires stay put. Undo / redo and
reopening keep it with the props, which say it only while it's on."""

import pytest
from hidden_editor import hidden_editor

from pijl.logic import Logic
from pijl.ui.document import part_data
from pijl.ui.editor import compact_text
from pijl.ui.views import cell_at, cells_of, face_layout_of


@pytest.fixture(scope="module")
def ed(tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def fresh(ed):
    ed._clear_board()
    ed._reset_history(None)


def view(ed, uid):
    return ed.part_views[ed.circuit.part_by_uid[uid]]


def frames(ed, n=2):
    for _ in range(n):
        ed.update(0.016)


def shown(ed, uid) -> str:
    return ed._compact_labels[view(ed, uid)][0]


def test_compact_hex_text():
    Z, ZERO, ONE, X = 0, 1, 2, 3  # (lane 0 first)
    lanes = [ONE, ZERO, ONE, ONE] + [ZERO] * 4 + [X, ONE, ONE, ONE] + [Z] * 4
    assert compact_text(Logic.of_codes(lanes), 4) == "zx0D"
    assert compact_text(Logic.of_ints([0x2A], 6)[0], 2) == "2A"  # (a short top nibble)


def test_a_compact_bus_is_one_short_block_and_back(ed):
    fresh(ed)
    sw, led = ed.add_parts([("IN", 0, 0, None, "", {"width": 32}),
                            ("OUT", 300, 0, None, "", {"width": 32})])  # fmt: skip
    assert ed.connect(sw.part.outputs[0], led.part.inputs[0]) is not None
    ed._record()
    uid, lid = sw.part.uid, led.part.uid
    tall = view(ed, uid).h
    assert cells_of(view(ed, uid).part) == 32
    ed._run_action([view(ed, uid)], "compact")
    ed._run_action([view(ed, lid)], "compact")
    ed._record()
    v = view(ed, uid)
    assert (
        v.part.props["compact"] is True and v.h < tall and v.w > 40
    )  # (8 digits wide)
    assert cells_of(v.part) == 0 and face_layout_of(v.part).k == 0
    assert cell_at(v, v.x + v.w / 2, v.y + v.h / 2) is None  # (no lane to click)
    assert len(ed.circuit.wire_by_uid) == 1  # (its wire kept)
    v.part.outputs[0].state = Logic.of_ints([0xDEADBEEF], 32)[0]
    ed.circuit.run_until_stable(20)
    frames(ed)
    assert shown(ed, uid) == "DEADBEEF" and shown(ed, lid) == "DEADBEEF"
    # undo: cells again, the text gone; redo: compact again
    ed._undo()
    frames(ed)
    assert view(ed, uid).h == tall and cells_of(view(ed, uid).part) == 32
    assert not view(ed, uid).part.props.get("compact") and ed._compact_labels == {}
    ed._redo()
    frames(ed)
    assert view(ed, uid).h < tall and view(ed, uid) in ed._compact_labels
    # and the action takes it back
    ed._run_action([view(ed, uid)], "compact")
    frames(ed)
    assert "compact" not in view(ed, uid).part.props and view(ed, uid).h == tall
    assert list(ed._compact_labels) == [view(ed, lid)]


def test_a_compact_const_shows_its_value_and_is_kept_in_the_board(ed):
    fresh(ed)
    k = ed.add_parts(
        [("CONST", 0, 0, None, "", {"width": 12, "value": "0x2A", "compact": True})]
    )[0]
    ed.circuit.run_until_stable(5)
    frames(ed)
    assert shown(ed, k.part.uid) == "02A" and part_data(k)[4]["compact"] is True
    one = ed.add_parts([("IN", 0, 200, None, "", {"compact": True})])[
        0
    ]  # (one lane: as ever)
    frames(ed)
    assert one not in ed._compact_labels and one.h == view(ed, k.part.uid).h


def test_a_width_change_keeps_it_compact(ed):
    fresh(ed)
    sw = ed.add_parts([("IN", 0, 0, None, "", {"width": 8, "compact": True})])[0]
    ed._record()
    w8 = sw.w
    assert ed._set_setting([sw], "width", 32)
    frames(ed)
    v = view(ed, sw.part.uid)
    assert v.part.props["compact"] and v.w > w8 and shown(ed, v.part.uid) == "00000000"


def pin_xy(ed, uid):
    v = view(ed, uid)
    p = v.part.inputs[0] if v.part.inputs else v.part.outputs[0]
    return tuple(round(c, 6) for c in v.pin_pos(p))


def wire_end(ed):
    (wv,) = ed.wire_views.values()
    return tuple(round(c, 6) for c in wv.src), tuple(round(c, 6) for c in wv.dst)


@pytest.mark.parametrize("change", ["compact", "width"])
def test_compact_and_width_changes_keep_the_pin_where_it_was(ed, change):
    fresh(ed)
    sw, led = ed.add_parts([("IN", 0, 0, None, "", {"width": 8}),
                            ("OUT", 300, 0, None, "", {"width": 8})])  # fmt: skip
    assert ed.connect(sw.part.outputs[0], led.part.inputs[0]) is not None
    ed._record()
    uid, lid = sw.part.uid, led.part.uid
    before = pin_xy(ed, uid), pin_xy(ed, lid)
    ends = wire_end(ed)  # (a width change drops the wire: it doesn't fit any more)
    for u in (uid, lid):
        if change == "compact":
            ed._run_action([view(ed, u)], "compact")
        else:
            assert ed._set_setting([view(ed, u)], "width", 32)
    ed._record()
    assert view(ed, uid).h != 180  # (the body did change: 8 cells was (8 + 1) * 20)
    assert (pin_xy(ed, uid), pin_xy(ed, lid)) == before
    assert wire_end(ed) == ends if change == "compact" else not ed.wire_views
    assert isinstance(view(ed, uid).x, int)  # (still on the grid, as placed)
    ed._undo()
    assert (pin_xy(ed, uid), pin_xy(ed, lid)) == before and view(ed, uid).h == 180
    assert (view(ed, uid).x, view(ed, uid).y) == (0, 0)
