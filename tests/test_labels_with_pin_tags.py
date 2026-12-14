"""Parts with a user label, drawn while pin name tags show (Tab, or "always"): a board
like that used to crash its load (views.py reused one name for a part's pin count and
its label's first glyph, so the tags after a label were counted wrong)."""

import pytest
from hidden_editor import hidden_editor

from pijl.ui import editor as E


@pytest.fixture(scope="module")
def ed(tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def test_labeled_parts_with_pin_tags_shown(ed, monkeypatch):
    from pijl.ui import views as V

    drawn = []  # (pin names, the tag texts drawn for them), per add
    real = V._store_tags

    def spy(views, specs, *rest):
        names = [(v.part.layout.ins if p.is_input else v.part.layout.outs)[p.index]
                 for v in views for p in v.part.pins]  # fmt: skip
        drawn.append((names, [sp[0] for sp in specs]))
        return real(views, specs, *rest)

    monkeypatch.setattr(V, "_store_tags", spy)
    ed._clear_board()
    before, ed.pin_label_mode = ed.pin_label_mode, E.PIN_LABELS_ALWAYS
    try:
        specs = [("AND", 100 * i, 0, None, f"g{i}" if i % 2 else "", None) for i in range(12)]
        specs += [("SPLIT", 0, -300, None, "fan", {"width": 8, "pattern": "2,2,4"})]
        views = ed.add_parts(specs)  # (raised IndexError, or mislabeled tags, before)
        assert len(views) == 13 and all(v in ed.part_views.values() for v in views)
        assert drawn and all(names == texts for names, texts in drawn), drawn  # (each pin: its name)
        assert [v.part.label for v in views[:3]] == ["", "g1", ""]
    finally:
        ed.pin_label_mode = before
