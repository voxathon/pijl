"""The editor's SystemVerilog export: the dialog, the menus, the clipboard (see
ui/sv_export.py). The parsing and path rules run without GL; the editor tests need a
hidden window (see hidden_editor.py) and are skipped where there's none."""


import pytest
from hidden_editor import hidden_editor

from pijl.ui import sv_export

TEXT = """// pijl export-sv top=dl_top
// macro -> module:
//   d latch -> d_latch
//   dl top -> dl_top

module d_latch (
  input logic d,
  output logic q
);
  assign w1 = d;
  assign q = w1;
endmodule

module dl_top (
  input logic d,
  output logic q
);
  // unmapped part 7SEG u4: no driver, its output nets read z
  // unmapped macro gone u9: no driver, its output nets read z
  assign w1 = d;
  d_latch u3 (.d(w1), .q(q));
endmodule
"""


# ---- no GL --------------------------------------------------------------------------


def test_parse_sums_up_an_export():
    ex = sv_export.parse(TEXT)
    assert (ex.top, ex.modules, ex.assigns) == ("dl_top", 2, 3)
    assert ex.unmapped == ["7SEG u4", "gone u9"]
    assert ex.summary == "2 modules, 3 assigns, top module dl_top"
    assert "2 parts with no SystemVerilog (7SEG, gone)" in ex.warning
    assert sv_export.default_name(ex) == "dl_top.sv"


def test_a_clean_export_has_no_warning():
    ex = sv_export.parse(TEXT.replace("  // unmapped part 7SEG u4: no driver, its output nets read z\n", "")
                         .replace("  // unmapped macro gone u9: no driver, its output nets read z\n", ""))
    assert ex.unmapped == [] and ex.warning == ""


def test_where_a_typed_name_goes(tmp_path):
    proj = tmp_path / "proj"
    assert sv_export.target(proj, "top.sv") == proj / "exports" / "top.sv"
    assert sv_export.target(proj, "  top  ") == proj / "exports" / "top.sv"  # .sv added
    assert sv_export.target(proj, "hw/top.v") == proj / "exports" / "hw" / "top.v"
    elsewhere = tmp_path / "out" / "x.sv"
    assert sv_export.target(proj, str(elsewhere)) == elsewhere
    with pytest.raises(ValueError):
        sv_export.target(proj, "   ")
    assert sv_export.shown(proj, proj / "exports" / "top.sv") == "exports/top.sv"
    assert sv_export.shown(proj, elsewhere) == str(elsewhere)


# ---- the editor ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def ed(tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def saved_board(ed, title: str) -> str:
    """A small NOT board saved as macro `title`; returns its id."""
    ed._cancel()
    ed._clear_board()
    ed._reset_history(None)
    src, n, out = ed.add_part("IN", 0, 0), ed.add_part("NOT", 200, 0), ed.add_part("OUT", 400, 0)
    ed.connect(src.part.outputs[0], n.part.inputs[0])
    ed.connect(n.part.outputs[0], out.part.inputs[0])
    ed._record()
    ed._save_as()
    ed.prompt.edit.select_all()
    ed.prompt.type_text(title)
    ed.prompt_enter(ed.prompt)
    assert ed.doc is not None and not ed.dirty
    return ed.doc


def cli_text(ed, id: str) -> str:
    from pijl.engine import Engine
    from pijl.export_sv import export_sv

    engine = Engine(ed.project.path)
    return export_sv(engine, engine.macro(id))


def test_the_dialog_writes_what_the_cli_would(ed):
    id = saved_board(ed, "inverter")
    ed._export_sv_dialog()
    p = ed.prompt
    assert p is not None and p.text == "inverter.sv"
    assert "1 module" in " ".join(line.text for line in p.message)
    ed.prompt_enter(p)
    assert ed.prompt is None
    path = ed.project.path / "exports" / "inverter.sv"
    assert path.read_text(encoding="utf-8") == cli_text(ed, id)
    assert "exports/inverter.sv" in ed.status.text


def test_a_typed_name_and_a_bad_one(ed):
    saved_board(ed, "inv two")
    ed._export_sv_dialog()
    ed.prompt.edit.select_all()
    ed.prompt.type_text("hw/inv")
    ed.prompt_enter(ed.prompt)
    assert (ed.project.path / "exports" / "hw" / "inv.sv").is_file()

    ed._export_sv_dialog()
    ed.prompt.edit.select_all()
    ed.prompt.type_text("   ")
    ed.prompt_enter(ed.prompt)
    assert ed.prompt is not None  # stays up, saying why
    assert "name" in ed.prompt.hints[0].text
    ed._close_prompt()


def test_unsaved_changes_are_asked_about_first(ed):
    saved_board(ed, "inv three")
    ed.add_part("NOT", 200, 200)
    ed._record()
    assert ed.dirty
    ed._export_sv_dialog()
    assert ed.prompt.title.text.startswith("Unsaved changes")
    ed.prompt_enter(ed.prompt)  # Enter: save them, then the export dialog
    assert not ed.dirty and ed.prompt.title.text == "Export inv three to SystemVerilog"
    ed._close_prompt()


def test_an_empty_untitled_board_has_nothing_to_export(ed):
    ed._cancel()
    ed._clear_board()
    ed._reset_history(None)
    ed.doc = None
    ed._export_sv_dialog()
    assert ed.prompt is None and "nothing to export" in ed.status.text


def test_copy_puts_the_export_on_the_clipboard(ed, monkeypatch):
    id = saved_board(ed, "inv four")
    got = []
    monkeypatch.setattr(ed, "set_clipboard_text", got.append)
    ed._copy_sv(id)
    assert got == [cli_text(ed, id)] and "copied inv four" in ed.status.text


def test_the_menus_offer_it(ed):
    id = saved_board(ed, "inv five")
    opened = []
    real = ed._open_menu
    ed._open_menu = lambda x, y, items: opened.append([i.text for i in items])
    try:
        ed._cog_menu()
        rows = [r for r in ed.picker.rows if r.what == "part" and r.part == "macro:" + id]
        ed._picker_menu(rows[0], 10, 10)
    finally:
        ed._open_menu = real
    assert "Export SystemVerilog..." in opened[0]
    assert {"Export SystemVerilog...", "Copy SystemVerilog"} <= set(opened[1])
    labels = [i.text for i in ed._sv_items(id)]
    assert labels == ["Export SystemVerilog...", "Copy SystemVerilog"]


# ---- the live preview (Ctrl+E, see sv_panel.py) ---------------------------------------


def test_origins_point_at_each_parts_lines(ed):
    from pijl.engine import Engine
    from pijl.export_sv import export_sv

    id = saved_board(ed, "inv six")
    engine = Engine(ed.project.path)
    origins: dict = {}
    text = export_sv(engine, engine.macro(id), origins=origins)
    assert text == export_sv(engine, engine.macro(id))  # asking for them changes nothing
    lines = text.split("\n")
    kinds = {p.uid: p.type.kind for p in ed.part_views}
    by_kind = {kinds[uid]: lines[i].strip() for i, (m, uid) in origins.items()}
    assert by_kind["NOT"].startswith("assign ") and "~" in by_kind["NOT"]
    assert all(m == id for m, _ in origins.values())


def test_the_live_export_of_a_saved_board_is_the_saved_export(ed):
    id = saved_board(ed, "inv seven")
    ex = sv_export.live(ed.catalog, ed.history.current, ed.doc, ed.doc_title)
    assert ex.text == cli_text(ed, id)


_n = [0]


@pytest.fixture
def panel(ed, monkeypatch):
    from pyglet.window import key

    import pijl.ui.editor as editor_mod

    monkeypatch.setattr(editor_mod, "SV_PREVIEW_WAIT", 0.0)
    _n[0] += 1
    saved_board(ed, f"preview {_n[0]}")
    ed.dispatch_event("on_key_press", key.E, key.MOD_CTRL)
    assert ed.sv_panel is not None
    ed._update_sv_panel()
    yield ed.sv_panel
    if ed.sv_panel is not None:
        ed.dispatch_event("on_key_press", key.E, key.MOD_CTRL)
    assert ed.sv_panel is None


def test_the_preview_follows_edits(ed, panel):
    before = len(panel.text_lines)
    assert f"module preview_{_n[0]} (" in panel.text_lines
    ed.add_part("NOT", 200, 200)
    ed._record()
    ed._update_sv_panel()  # (a step: it waits SV_PREVIEW_WAIT, 0 here)
    ed._update_sv_panel()
    assert len(panel.text_lines) > before and "2 assigns" not in panel.summary.text


def test_selecting_a_part_highlights_its_lines_and_clicking_a_line_selects(ed, panel):
    not_view = next(v for p, v in ed.part_views.items() if p.type.kind == "NOT")
    ed.selection.set(parts=[not_view])
    ed._update_sv_panel()
    assert panel.highlit and all("~" in panel.text_lines[i] for i in panel.highlit)
    in_view = next(v for p, v in ed.part_views.items() if p.type.kind == "IN")
    ed.selection.set(parts=[in_view])
    ed._update_sv_panel()
    line = min(panel.highlit)

    ed.selection.set()
    sy = panel.body_top - 5 - (line - panel.scroll + 0.5) * panel.line_h
    ed._sv_click(sy)
    assert ed.selection.parts == {in_view}


def test_the_wheel_over_the_preview_scrolls_it_not_the_board(ed, panel):
    panel.set_text("\n".join(f"// line {i}" for i in range(400)), "long")
    cam = (ed.camera.x, ed.camera.y, ed.camera.level)
    ed.dispatch_event("on_mouse_scroll", panel.x + 20, ed.height / 2, 0, -2)
    assert panel.scroll > 0 and (ed.camera.x, ed.camera.y, ed.camera.level) == cam


def test_a_board_that_cant_export_says_why(ed, panel, monkeypatch):
    def broken(*a, **k):
        raise KeyError("GONE")

    monkeypatch.setattr(sv_export, "live", broken)
    ed._sv_refresh(ed.history.current)
    assert "can't export" in panel.summary.text and "GONE" in panel.text_lines[0]
