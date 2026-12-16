"""Make macro from selection (Ctrl+G) and Explode macro (Ctrl+Shift+G): the editor's side
of pijl/extract.py, which does the actual cutting and joining on snapshots.

Make macro: the selected parts become a new macro, saved to the library under a
name you type, and one instance of it takes their place, centered where they were
and wired up as they were. Explode: a placed macro's parts come back out where it
was, its pins' wires joined straight through. Either is one undo step on the board
(undoing a Make macro leaves the new macro in the library: delete it there if
it's not wanted).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..extract import ExtractError, Sizes, explode, extract
from ..macros import MacroType
from ..snapshot import MACRO, Snapshot
from ..storage import NAME_MAX, check_name
from . import theme as T
from .document import capture, restore
from .prompt import Prompt
from .views import PartView, Touched

if TYPE_CHECKING:
    from .editor import Editor

SIZES = Sizes(T.GRID, T.PIN_SPACING, T.IO_WIDTH, T.PART_WIDTH)


class ViewGeometry:
    """Where things are drawn, for extract / explode (see extract.Geometry)."""

    def __init__(self, editor: Editor) -> None:
        self.editor = editor

    def _view(self, uid: int) -> PartView:
        ed = self.editor
        return ed.part_views[ed.circuit.part_by_uid[uid]]

    def pin(self, part: int, is_input: bool, index: int):
        view = self._view(part)
        pins = view.part.inputs if is_input else view.part.outputs
        return view.pin_pos(pins[index])

    def rect(self, part: int):
        v = self._view(part)
        return v.x, v.y, v.w, v.h


def apply(editor: Editor, target: Snapshot) -> None:
    """Make the board `target` as an edit: shown, and reported for the undo history."""
    now = capture(editor)
    parts = {u for u in now.parts.keys() | target.parts.keys() if now.parts.get(u) != target.parts.get(u)}
    wires = {
        u
        for u in now.wires.keys() | target.wires.keys()
        if now.wires.get(u) != target.wires.get(u)
        or now.wire_colors.get(u) != target.wire_colors.get(u)
        or now.wire_widths.get(u, 1) != target.wire_widths.get(u, 1)
    }
    restore(editor, target, only=(parts, wires))
    Touched.part_many(parts)
    Touched.wire_many(wires)


def start_make(editor: Editor, parts: list[PartView] | None = None) -> None:
    """Ask for a name, then make a macro of `parts` (default: the selected ones)."""
    ed = editor
    views = sorted(parts if parts is not None else ed.selection.parts, key=lambda v: v.part.uid)
    if not views:
        ed._notice("select the parts to make a macro of first")
        return
    uids = [v.part.uid for v in views]
    try:  # (check before asking for a name: an IN / OUT in the selection, say)
        extract(capture(ed), uids, "check", ed.catalog, ViewGeometry(ed), sizes=SIZES)
    except ExtractError as e:
        ed._report(f"can't make a macro of that: {e}")
        return
    p = Prompt(
        ed.hud,
        ed.width,
        ed.height,
        f"Make a macro of {len(views)} part{'' if len(views) == 1 else 's'}",
        text="",
        max_len=NAME_MAX,
        hint="Enter: make it   Esc: cancel",
    )

    def enter(p: Prompt) -> None:
        try:
            title = check_name(p.text)
        except ValueError as e:
            p.set_hint(str(e), danger=True)
            return
        if ed.store.find(title) is not None:
            p.set_hint(f"{title} already exists: pick another name", danger=True)
            return
        ed._close_prompt()
        make(ed, uids, title)

    ed._open_prompt(p, enter)


def make(editor: Editor, uids: list[int], title: str) -> bool:
    """Make macro `title` of the parts `uids`, and put an instance in their place."""
    ed = editor
    id = ed.store.new_id(title)
    board = capture(ed)
    try:
        ex = extract(
            board, uids, id, ed.catalog, ViewGeometry(ed), ed.circuit._next_uid, SIZES
        )
        ed.store.save(id, ex.body, ed.catalog, title)
    except (ExtractError, OSError, ValueError, KeyError) as e:
        ed._report(f"couldn't make {title}: {e}")
        return False
    ed.catalog.book.forget()
    ed._sync_library()
    ed._cancel()
    ed.selection.clear()
    ed.tiling = None
    apply(ed, ex.board)
    # centered where the parts were (its size is known now that it's drawn)
    view = ed.part_views[ed.circuit.part_by_uid[ex.instance]]
    g = T.GRID
    x = round((ex.center[0] - view.w / 2) / g) * g
    y = round((ex.center[1] - view.h / 2) / g) * g
    if (view.x, view.y) != (x, y):
        kind, label, _x, _y, props = ex.board.parts[ex.instance]
        parts = dict(ex.board.parts)
        parts[ex.instance] = (kind, label, x, y, props)
        apply(ed, Snapshot(parts, ex.board.wires, ex.board.wire_colors, ex.board.wire_widths, ex.board.boxes))
    ed._record()
    ed.selection.set(parts=[view])
    ed._notice(
        f"made {title}: {len(uids)} part{'' if len(uids) == 1 else 's'}, "
        f"{ex.pins} pin{'' if ex.pins == 1 else 's'} (Ctrl+Z puts them back)"
    )
    return True


def explode_views(editor: Editor, views: list[PartView]) -> bool:
    """Unpack these placed macros into their parts, as one undo step."""
    ed = editor
    views = [v for v in views if v.part.kind.startswith(MACRO)]
    if not views:
        ed._notice("select a placed macro to explode")
        return False
    ed._cancel()
    ed.selection.clear()
    ed.tiling = None
    new_parts: list[int] = []
    for view in sorted(views, key=lambda v: v.part.uid):
        t = view.part.type
        t = getattr(t, "macro", t)  # (a collapsed macro stands in for this one)
        try:
            ex = explode(
                capture(ed),
                view.part.uid,
                ed.catalog,
                ViewGeometry(ed),
                ed.circuit._next_uid,
                ed.circuit._next_wire_uid,
                SIZES,
                t if isinstance(t, MacroType) else None,
            )
        except ExtractError as e:
            ed._report(f"can't explode {view.part.type.title}: {e}")
            continue
        apply(ed, ex.board)
        new_parts += ex.parts
    ed._record()
    c = ed.circuit
    ed.selection.set(parts=[ed.part_views[c.part_by_uid[u]] for u in new_parts if u in c.part_by_uid])
    if new_parts:
        ed._notice(f"exploded into {len(new_parts)} part{'' if len(new_parts) == 1 else 's'}")
    return bool(new_parts)
