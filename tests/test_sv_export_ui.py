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
