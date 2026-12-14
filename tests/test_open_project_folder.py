"""cogwheel -> Open project folder hands the project's folder to the file manager,
and says so in the bar if that can't be done."""

import pytest
from hidden_editor import hidden_editor

import pijl.ui.editor as editor_mod


@pytest.fixture(scope="module")
def ed(tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def _cog_rows(ed):
    opened = []
    real = ed._open_menu
    ed._open_menu = lambda x, y, items: opened.append(items)
    try:
        ed._cog_menu()
    finally:
        ed._open_menu = real
    return opened[0]


def test_the_cog_menu_opens_the_project_folder(ed, monkeypatch):
    got = []
    monkeypatch.setattr(editor_mod, "open_folder", got.append)
    row = next(i for i in _cog_rows(ed) if i.text == "Open project folder")
    row.action()
    assert got == [ed.project.path]


def test_a_failure_is_reported_not_raised(ed, monkeypatch):
    def boom(path):
        raise OSError("no file manager")

    monkeypatch.setattr(editor_mod, "open_folder", boom)
    ed._open_project_folder()
    assert "couldn't open the project folder" in ed.status.text


def test_open_folder_refuses_a_missing_folder(tmp_path):
    from pijl.project import open_folder

    with pytest.raises(OSError):
        open_folder(tmp_path / "nope")
