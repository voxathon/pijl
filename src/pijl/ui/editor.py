"""The editor window: input handling (a small state machine), sim ticking, drawing.

Design rule for carpal-tunnel friendliness: nothing *requires* holding a
mouse button. Placing parts and drawing wires are "click to start, click to
finish". The press that starts an action never finishes it on release, so
holding and dragging simply carries the thing along until the next click.

Controls
  part picker (left panel; its "«" button collapses it, see picker.py)
    click a part           pick it up; it follows the cursor (dragging it out of the panel does too)
      click                place it (shift+click: place and keep another)
      click another part   swap to that part instead
      click it again       one more of it, below the last: a column, spaced like Ctrl+D's
                           (each part's own height). Ctrl+scroll spaces it out; placed, it's a
                           Ctrl+D block: Ctrl+scroll still spaces it, Ctrl+D doubles it right
      right-click / Esc    cancel (so does a click anywhere else on the panel)
    click a collection     expand / collapse it (a quick second click is ignored: mouse bounce)
    drag a part            move it into another collection (drop on its header or between its
                           parts), or below everything to take it out of collections; the other
                           rows slide apart to show where it lands
    drag a collection      reorder the collections
    "+" button             new collection; type its name, Enter commits, Esc keeps the default
    refresh button         pick up macros added / renamed / removed on disk outside the editor
    search field (Ctrl+F)  type to filter the list by name (matching collections open up);
                           Enter picks up the top match, Esc clears it, a click elsewhere
                           stops typing but keeps the filter ("x" clears it)
  text fields (search, names, labels, prompts, numbers): Shift+arrows / Home / End select,
                           Ctrl+A all; click / Shift+click / drag, double-click: all;
                           Ctrl+arrows by word; Ctrl+C / X / V. Prefilled text starts
                           selected, so typing replaces it
    right-click            menus: rename / delete / collapse-or-expand-all collections, take a part
                           out of its collection or into a new one
    scroll                 scroll the list (smoothly; dragging near its edges scrolls too)
  click a pin              start a wire; it follows the cursor
  press+drag on a wire     start a branch from that spot, like from a pin (a plain click
                           selects the wire; double-click, Alt+click or right-click ->
                           Branch also work; Ctrl / Ctrl+Shift snap as usual)
    click empty space      add a bend point
    click a pin or wire    connect (green preview = valid target); ending on a wire
                           makes a junction. Wires joined this way form one net; if its
                           drivers disagree the net shows amber (conflict, see sim/circuit.py)
    right-click/Backspace  remove last bend point (or cancel if none)
    Esc / click start pin  cancel
  click a part / wire      select it (a plain click on an IN switch toggles it instead)
  shift+click              add to / remove from the selection (works on switches too)
  drag on empty space      box-select anything the box touches (shift: add to selection)
  click empty space / Esc  clear the selection;  Ctrl+A select all;  Del/Backspace delete it
  drag a part              move it; dragging a selected part moves the whole selection
  right-click part/wire    select just it + context menu (click outside or Esc closes)
    Delete (wires)         cuts the wire like Digital Logic Sim: from the nearest junction
                           before the spot you clicked, onward. See cut_wire.
    Label...               type in place; Enter commits, Esc reverts, clicking elsewhere commits
    Recolor                wires and IN/OUT parts: 8 colors, or Default (inherit). Colors blend
                           along wires, see paint.py. New branches take their wire's color
    (settings)             whatever settings a part's type offers (PartType.settings, e.g. a
                           pull's Priority) and its actions. On a part inside a selection of
                           parts all of one kind, the menu edits all of them ("mixed" where
                           their values differ); Ctrl+right-click: just the part clicked.
                           Numbers open a popover: drag the slider (the parts follow live;
                           each release is one undo step), or type + Enter. Esc takes back
                           a drag in progress; a click outside closes it. See popover.py.
    Edit (wires)           hold+drag square handles to move bends, "+" handles or the wire
                           itself to add one; right-click a square to remove it. Round handles
                           are junctions (its own ends and branches off it): drag to slide
                           them along their wire (Alt: grab a junction hidden under a bend).
                           Enter or a click elsewhere finishes, Esc reverts. See wire_edit.py.
  Boxes                   labeled rectangles behind the board (boxes.py): B boxes the
                           selection, or board menu -> New box and drag one out. A click
                           inside one selects what's in it (dragging there still box-
                           selects); drag its header to carry it all, its edges to resize;
                           double-click the header (or right-click) to label / recolor it
  Ctrl+C / Ctrl+X         copy / cut the selected parts (+ wires running between them)
  Ctrl+V                   paste: the copy follows the cursor like a new part; click to place
                           (shift+click: place and keep another copy), Esc/right-click cancels
  Ctrl+D                   duplicate into a block: each press doubles it, right then down
                           (1, 2x1, 2x2, 4x2...). While it's still selected, Ctrl+scroll spaces
                           it out along the last doubling, Ctrl+Shift+scroll the other way.
                           See duplicate.py.
  Ctrl+G                   make a macro of the selected parts: asks for a name, saves it to
                           the library and puts one of it where they were, wired up as they
                           were (also: right-click -> Make macro from selection). Nets cut at
                           the selection's edge become its pins. See macro_ops.py / extract.py.
  Ctrl+Shift+G             explode the selected placed macros: their parts come back out,
                           wired through (also: right-click a macro -> Explode into parts)
  Ctrl+S                   save the board as a macro: asks for a name, prefilled with the
                           current one (Enter keeps it; type another to save a copy;
                           Shift+Enter renames it instead)
  Ctrl+O                   open a macro: type to filter, arrows + Enter (or click); saved macros
                           are also in the picker's MACROS section: right-click -> Open
                           (or Rename..., which changes only its title: boards using it
                           keep working)
  Ctrl+N                   new, empty board
  Tab                      pin names on placed parts: hidden -> on hover -> always -> hidden.
                           Unless hidden, the part under the cursor also shows its pins' levels
                           (0 / 1 / X / Z) inside its body (inside.PinProbe)
  right-click a macro      View: look inside this instance, live and read-only (the board
                           behind it keeps running; a grey-blue board, a breadcrumb in the bar).
                           Inside, right-click a macro to go deeper; Esc / Backspace backs out
                           one level. The picker, Ctrl+S / O / N back out first; edits do
                           nothing. Open definition opens the macro itself. See inside.py.
                           (opening, new and closing the window ask first if there are unsaved changes)
  cogwheel (bottom right)  Controls (the short version of this list, see controls.py: keep them in
                           step), Open macro..., Projects: switch to another project or make a new one,
                           Open project folder (in the file manager),
                           Back to launcher (closes the editor; settings live in the launcher)
  Ctrl+Z / Ctrl+Y          undo / redo (also Ctrl+Shift+Z). During an action, Ctrl+Z cancels it.
                           Every finished edit is recorded automatically; see document.py.
  right-drag empty space   pan (middle-drag pans in any mode)
  W A S D                  move the view (slower than dragging; speed in theme.py)
  hold Ctrl                snap parts and wire bends to the grid (zoomed out: to the coarser
                           lines on screen; holding Ctrl draws exactly the snap lines)
  hold Ctrl+Shift          snap one level finer instead (at the pin grid: the subgrid)
  scroll                   zoom
  Home                     reset the camera
  Ctrl+Home                fit the camera to the parts (with a margin)
"""

from __future__ import annotations

import copy
import json
import logging
import math
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from dataclasses import replace as _replace
from enum import Enum, auto
from pathlib import Path

import numpy as np
import pyglet
from pyglet import shapes
from pyglet.math import Mat4
from pyglet.window import key, mouse

from .. import mods
from ..logic import ints
from ..macros import Catalog
from ..parts import MAX_WIDTH, Choice, Number, Toggle
from ..parts import load as load_parts
from ..project import (
    Project,
    data_root,
    last_project,
    open_folder,
    project_names,
    remember_project,
    write_atomic,
)
from ..sim import FREE, Circuit, Part, Pin, Wire
from ..snapshot import (
    MACRO,
)  # library entries (and part kinds) of saved macros: "macro:<name>"
from ..storage import NAME_MAX, FormatError, MacroStore, check_name
from . import theme as T
from .boxes import HEADER as BOX_HEADER
from .boxes import PAD as BOX_PAD
from .boxes import BoxView, resized
from .camera import MIN_LEVEL, Camera
from .canvas import Canvas
from .console import Console, Context, run_line
from .controls import ControlsSheet
from .document import (
    EMPTY,
    STAMPS,
    Change,
    History,
    Snapshot,
    capture,
    change_uids,
    changes,
    describe,
    free_tree,
    instantiate,
    instantiate_boxes,
    instantiate_keyed,
    internal_wires,
    redrawn,
    reshape,
    restore,
    rewire,
    set_wire_width,
)
from .duplicate import DOWN, RIGHT, Cell, Tiling, tiled
from .grid import Grid, snap_step
from .inside import Level, PinProbe, build_scene, free_scene, put_scene, take_scene
from .library import Library, LibraryHistory, Step
from .line_edit import LineEdit
from . import menus
from .menu import RAINBOW, ContextMenu, MenuItem
from .paint import paint
from .picker import PartPicker, Row
from .popover import NumberPopover
from .prompt import Prompt
from .sdf_text import SDFText
from .selection import Selection
from .spatial import SpatialIndex, ordered
from .status_bar import BAR_H, StatusBar
from ..vcd import Row as WaveRow
from ..vcd import vcd_text
from .waves import WavePanel, wave_color
from . import macro_ops, sv_export
from .. import prefs as user_prefs
from ..sim import config as engine_config
from ..sim.collapse import CollapsedMacro
from .sv_panel import SVPanel
from .sync import ViewSync
from .text_field import SELECTION_ALPHA, TextMouse, TextTarget, shortcut
from .views import (
    Layers,
    PartTable,
    PartView,
    Point,
    Polyline,
    Touched,
    WireTable,
    WireView,
    arc_length_at,
    cell_at,
    delete_views,
    lift,
    paused_gc,
    points_before,
    project_onto,
    put_down,
    set_pin_labels,
    theme_color,
)
from .wire_edit import WireEditSession

SIM_STEPS_PER_FRAME = 1  # (the starting speed)
# ticks a frame, slowest to fastest (- / =); None: as many as fit in MAX_SIM_MS
SPEEDS: tuple[int | None, ...] = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, None)
MAX_SIM_MS = 12.0
CYCLE_LIMIT = 1_000_001  # ticks Shift+. waits for a clock edge, at most
RUN_COLORS = {"run": (120, 200, 140, 255), "paused": (240, 190, 90, 255), "break": (240, 100, 100, 255)}
HOME = (400, 300)
LABEL_MAX = 32
PIN_LABELS_HIDDEN, PIN_LABELS_HOVER, PIN_LABELS_ALWAYS = 0, 1, 2
PIN_LABEL_MODES = ("hidden", "on hover", "always shown")
SETTLE_TICKS = 64  # settling noise for new parts, see sim/circuit.py
MACROS = "MACROS"  # the picker collection new macros land in
NOTICE_SECONDS = 4.0
SV_PREVIEW_WAIT = 0.15  # s: the SystemVerilog preview re-exports this long after the last edit
DOUBLE_CLICK = 0.4  # s: a second click on the same picker row within this is treated as mouse bounce
FIT_MARGIN, FIT_MARGIN_SHARE = (
    60,
    0.05,
)  # room around the board when fitting it: world units, or of its size
STATS_EVERY = 0.25  # s: how often the status bar's numbers are refreshed (averaged over that time)


log_app = logging.getLogger("pijl.app")
log_files = logging.getLogger("pijl.files")
log_edit = logging.getLogger("pijl.edit")
log_ui = logging.getLogger("pijl.ui")


class Mode(Enum):
    IDLE = auto()
    PRESSING_PART = (
        auto()
    )  # mouse down on a part, not moved yet: could become a click or a drag
    DRAGGING_PART = auto()  # moving the selection (or one part) with the mouse held
    PRESSING_WIRE = (
        auto()
    )  # mouse down on a wire: a click selects it, a drag starts a branch
    BOX_SELECTING = auto()  # dragging a selection rectangle over empty space
    PLACING_PART = auto()  # a new part follows the cursor until a click places it
    WIRING = (
        auto()
    )  # a wire follows the cursor from its start pin until a click on a pin
    MENU = auto()  # context menu open; the next click picks an item or closes it
    EDITING_LABEL = auto()  # typing a part's label in place
    EDITING_WIRE = auto()  # moving / adding / removing one wire's bend points
    DRAGGING_END = auto()  # carrying a wire's free end: dropped on a pin / wire, it plugs in
    PICKER_PRESS = (
        auto()
    )  # mouse down on a picker row: a click picks / toggles it, a drag moves it
    PICKER_DRAG = auto()  # carrying a picker row to another spot in the list
    RENAMING = auto()  # typing a collection's name in the picker
    SEARCHING = auto()  # typing in the picker's search field
    PROMPT = (
        auto()
    )  # a Prompt box is up (save as / open / unsaved changes); see _open_prompt
    POPOVER = auto()  # editing a Number setting in its popover; see _open_popover
    PRESSING_BOX = auto()  # mouse down on a box's header: a click selects it + contents, a drag carries them
    RESIZING_BOX = auto()  # dragging a box's edge or corner
    DRAWING_BOX = auto()  # New box: press + drag out its rectangle (DRAGGING once pressed)


# Modes where the keys belong to something else (typing, a list), or the board should
# hold still (a menu is open on it): no moving the view with them
KEYS_TYPE = frozenset(
    {
        Mode.EDITING_LABEL,
        Mode.RENAMING,
        Mode.SEARCHING,
        Mode.PROMPT,
        Mode.POPOVER,
        Mode.MENU,
    }
)


def _make_config() -> pyglet.gl.Config | None:
    """Ask for 4x multisampling (smooth shape edges); fall back to the default if unsupported."""
    screen = pyglet.display.get_display().get_default_screen()
    try:
        return screen.get_best_config(
            pyglet.gl.Config(double_buffer=True, sample_buffers=1, samples=4)
        )
    except pyglet.window.NoSuchConfigException:
        return None


def _direction(
    left: float, right: float, up: float, down: float, dt: float
) -> tuple[float, float] | None:
    """How far held direction keys go in dt, at speed 1 (diagonals no faster); None if
    they cancel out or none are held."""
    dx, dy = right - left, up - down
    if not (dx or dy):
        return None
    n = math.hypot(dx, dy)
    return dx / n * dt, dy / n * dt


class Editor(pyglet.window.Window):
    def __init__(
        self,
        project: str | None = None,
        settle_ticks: int = SETTLE_TICKS,
        visible: bool = True,
    ) -> None:
        """`project`: the one to open (default: the one open last). `visible=False`: a
        window that never shows (the tests drive it with synthetic events)."""
        self.settle_ticks = settle_ticks
        self.relaunch = False  # closed with "Back to launcher" (see run)
        self.history: History | None = (
            None  # set up by _start_document; checked by dispatch_event
        )
        super().__init__(
            1280,
            720,
            caption="pijl",
            resizable=True,
            vsync=visible,
            visible=visible,
            config=_make_config(),
        )
        # the open document: a macro, or an untitled board (set early: the picker asks about it)
        self.doc: str | None = None  # its macro's id (see storage.py); None = untitled
        self.saved_state = 0  # history.state of what's on disk (dirty = it differs)
        self.load_problems: list[str] = [f"mod {m}" for m in mods.report().problems]
        try:
            project = Project.open(
                project or last_project()
            )  # created on first run (see project.py)
        except (OSError, ValueError) as e:
            self.load_problems.append(
                f"can't open project {project or last_project()!r} ({e}); opened the default one"
            )
            project = Project.open()
        self._bind_project(project)
        self.pin_label_mode = PIN_LABELS_HOVER  # Tab cycles it
        self.hover_view: PartView | None = None  # the part whose pin names hover shows
        self.probe = PinProbe()  # ... and its pin levels (see inside.py)
        # Looking inside placed macros (right-click -> View), outermost first: see inside.py
        self.inside: list[Level] = []
        self._pin_label_mode_shown: int | None = None  # what the tags were last set for
        self._wire_batch: dict | None = (
            None  # wires waiting for their views (see wire_batch)
        )
        self.camera = Camera()
        self.grid = Grid()
        self.keys = key.KeyStateHandler()  # live "is this key down?" lookups
        self.push_handlers(self.keys)

        self.world = Canvas(pyglet.graphics.Batch())  # parts and wires; see canvas.py
        self.layers = Layers()
        self.text = SDFText(self.world, self.layers.text_order)
        self.box_text = SDFText(self.world, self.layers.box_text_order)  # box labels
        self.hud = pyglet.graphics.Batch()
        self.library = self._load_library()
        self.picker = PartPicker(
            self.library,
            self.hud,
            self.height,
            self._pixel_ratio(),
            swatch=self._swatch,
            name_of=self._entry_title,
            disabled=self._unplaceable,
        )
        # Screen-space things that belong to the board, drawn over the HUD: the selection
        # box and the context menu
        self.overlay = pyglet.graphics.Batch()
        self.menu = ContextMenu(pyglet.graphics.Batch())
        # Problems (part scripts, files) in red; notices ("saved adder") in grey, for a few seconds
        self.status = pyglet.text.Label(
            "",
            font_name="Consolas",
            font_size=10,
            color=T.MENU_DANGER,
            x=self.picker.width + 8,
            y=self.height - 8,
            anchor_y="top",
            batch=self.hud,
        )
        self.bar = StatusBar(self.hud, self.width)
        # the console (` opens it: console.py)
        self.console = Console(self.hud, data_root() / "console_history.txt")
        self._console_at: tuple | None = None  # where it was laid out last
        self._console_box = None  # the box its lines are for, last time it looked
        # when ` opened / closed it: its own character comes right after as text (on
        # most layouts: a dead key sends none, so only text that quick is dropped)
        self._eat_text = 0.0
        # the width and value of the bus under the cursor (see _update_bus_readout)
        self._compact_labels: dict = {}  # compact bus part view -> (its text, SDFLabel)
        self.bus_readout = pyglet.text.Label(
            "",
            font_name="Consolas",
            font_size=10,
            color=T.HELP_TEXT,
            anchor_y="top",
            batch=self.hud,
        )
        # runtime numbers for the bar, summed over STATS_EVERY seconds
        self.stats = {
            "frames": 0,
            "time": 0.0,
            "sim": 0.0,
            "ui": 0.0,
            "steps": 0,
            "draw": 0.0,
        }
        self.view_sync = ViewSync()
        for msg in self.load_problems:
            self._report(msg)

        self.part_views: dict[Part, PartView] = {}
        self.wire_views: dict[Wire, WireView] = {}
        self.box_views: dict[int, BoxView] = {}  # by uid (boxes.py)
        self.next_box_uid = 1  # (never reused within a board's history)
        # Where every view is, for hit testing without looking at all of them (views keep it current)
        self.part_index = SpatialIndex()
        self.wire_index = SpatialIndex()
        self.wire_table = WireTable(self.world, self.layers, self.wire_index)
        self.part_table = PartTable(self.world, self.layers, self.text, self.part_index)

        # interaction state
        self.mode = Mode.IDLE
        self.panning = False  # orthogonal to mode: you can pan while carrying things
        self.mouse = (0, 0)  # last known cursor position, screen space
        self.mouse_in = False  # is it over the window at all?
        self.active: PartView | None = None  # part being pressed / dragged
        self.grab = (0.0, 0.0)  # part origin minus cursor, world units
        self.press_at = (0, 0)  # screen pos of the press on a part / wire / picker row
        self.picker_row: Row | None = None  # picker row pressed / being dragged
        self.text_mouse = TextMouse()  # clicking / dragging in whichever field is typed in
        self.picker_bounce = (
            False  # that press is a double-click's 2nd half: its click does nothing
        )
        self.last_picker_click: tuple = (
            None,
            0.0,
        )  # (row key, time) of the last click on a picker row
        self.pressed_wire: WireView | None = None
        self.press_world: Point = (0.0, 0.0)
        self.wire_start: Pin | Wire | None = None  # where the wire being drawn starts
        self.wire_start_pos: Point = (0.0, 0.0)
        self.wire_bends: list[Point] = []
        self.preview: Polyline | None = None
        # a free end being carried (DRAGGING_END): its wire's view and "src" / "dst",
        # what it would plug into where it is (or None), and whether a click drops it
        # (picked up from a menu) rather than letting go of the button
        self.end_drag: tuple[WireView, str] | None = None
        self.end_target: tuple[Pin | Wire, Point] | None = None
        self.end_drag_click = False
        self.end_from: tuple[Point, Pin | Wire | None] | None = None  # (spot, unplugged from)
        self.end_moved = False
        self.end_skip: set[Wire] = set()  # the carried wire and its branches: no targets
        self.end_hover = None  # the cursor shape set for what's under it (a free end, a box edge)
        # the last left press on empty board (time, screen point): a second one there
        # soon after is a double-click, which starts a wire from nothing
        self.empty_click: tuple[float, Point] = (0.0, (0.0, 0.0))
        # the same for a click on a wire: a double-click starts a branch from there
        self.wire_click: tuple[float, Point] = (0.0, (0.0, 0.0))
        # a right press on empty board (screen point, world point): let go without
        # dragging (that pans) and it opens the board menu
        self.empty_right: tuple[Point, Point] | None = None
        # label editing
        self.edit_view: PartView | None = None
        self.edit: LineEdit | None = None
        self.caret: shapes.Rectangle | None = None
        self.edit_sel: shapes.Rectangle | None = None  # its selected text
        self.wire_edit: WireEditSession | None = None
        # placing (new part or paste): ghosts that follow the cursor until a click
        self.placing_views: list[PartView] = []
        self.placing_wires: list[WireView] = []
        self.place_again = None  # shift+click: start another of the same
        self.placing_kind: str | None = (
            None  # the picker part on the cursor (None for a paste)
        )
        self.column: Tiling | None = (
            None  # the picker parts on the cursor, one below the other (see _stack)
        )
        self.clipboard: Snapshot | None = None
        self.tiling: Tiling | None = (
            None  # the Ctrl+D block being grown (see duplicate.py)
        )
        # selection
        self.selection = Selection()
        self.sv_panel: SVPanel | None = None  # the SystemVerilog preview (Ctrl+E)
        self.waves: WavePanel | None = None  # the waveform panel (Ctrl+T)
        self._wave_drag = False
        self.running = True  # the simulation steps every frame (Space pauses it)
        self.speed = SPEEDS.index(SIM_STEPS_PER_FRAME)  # into SPEEDS
        self.stopped_by = ""  # the breakpoint the run is paused on ("": paused by hand)
        self._sv_board = None  # which board / undo step the preview shows
        self._sv_due = 0.0  # when to re-export it (a short wait after the last change)
        self._sv_export: sv_export.Export | None = None
        # Moving a group (dragging, or carrying new parts / a paste): see _begin_move
        self.drag_group: list[PartView] = []  # parts moving
        self.drag_wires: list[WireView] = []  # wires inside the group
        self.drag_origin = (0.0, 0.0)  # start origin of the grabbed part
        self.drag_delta = (0.0, 0.0)  # how far the group has moved so far
        self.stretched: list[
            tuple[WireView, Point, Point, tuple[bool, bool]]
        ] = []  # see _begin_move
        self.stretched_tail: list[WireView] = []
        self.box_start: Point = (0.0, 0.0)  # world point where the box drag began
        self.box_base: tuple[set, set, set] = (
            set(),
            set(),
            set(),
        )  # selection to add to (shift) or empty
        self.box_shapes: tuple[shapes.Rectangle, shapes.Box] | None = None
        # boxes (boxes.py): the box whose inside a box-select started in (a plain click
        # there selects its contents), the one whose header is pressed / that's being
        # resized (with the grabbed edges and its rect when grabbed), and the boxes
        # moving with a drag or carried with a paste
        self.box_click: BoxView | None = None
        self.box_press: BoxView | None = None
        self.header_click: tuple[float, Point] = (0.0, (0.0, 0.0))  # (a double-click labels it)
        self.resizing: tuple[BoxView, tuple[int, int], tuple] | None = None
        self.draw_from: Point | None = None  # New box: where the drag started
        self.drag_boxes: list[BoxView] = []
        self.placing_boxes: list[BoxView] = []
        self.hud_box_group = pyglet.graphics.Group(order=8)  # below menus
        # prompt box (Mode.PROMPT)
        self.prompt: Prompt | None = None
        self.prompt_enter = (
            None  # what Enter (or clicking a list item) does: fn(prompt)
        )
        self.prompt_key = None  # other keys: fn(symbol) -> handled
        # Number setting popover (Mode.POPOVER)
        self.popover: NumberPopover | None = None
        self.pop_edit: _NumberEdit | None = None
        self._caption_for: tuple = ()

        self._start_document()
        pyglet.clock.schedule_interval(self.update, 1 / 60)

    # ======================================================================
    # model + view bookkeeping
    # ======================================================================

    def add_part(
        self, kind: str, x: float, y: float, uid: int | None = None, live: bool = True
    ) -> PartView:
        """`live=False`: a ghost, for carrying on the cursor (see _carry / _commit_placing)."""
        return self.add_parts([(kind, x, y, uid, "", None)], live)[0]

    def add_parts(self, specs: list[tuple], live: bool = True) -> list[PartView]:
        """add_part for each (kind, x, y, uid, label, props) -- label "" and props None
        leave the new part's own -- with the views made all at once (undo, loading, paste)."""
        c = self.circuit
        parts = []
        with paused_gc():
            types = []
            try:
                for spec in specs:
                    types.append(c.registry.get(spec[0]))  # (KeyError: no such kind)
            finally:  # (what did get added gets its view, even if a later kind was missing)
                # (props go in with the parts: they may decide pin widths)
                parts = c.add_parts(
                    types, [s[3] for s in specs[: len(types)]], live=False,
                    props=[s[5] for s in specs[: len(types)]],
                )
                for part, spec in zip(parts, specs):
                    if spec[4]:
                        part.label = spec[4]
                if live:  # (opened with their own props, not the defaults)
                    c.open_parts(parts)
                views = PartView.many(
                    [(p, s[1], s[2]) for p, s in zip(parts, specs)],
                    self.part_table,
                    pin_labels=self.pin_label_mode == PIN_LABELS_ALWAYS,
                )
                for part, view in zip(parts, views):
                    self.part_views[part] = view
        return views

    def remove_part(self, view: PartView) -> list[Wire]:
        """Returns the wires that went with it."""
        return self.remove_parts([view])

    def remove_parts(self, views: list[PartView], unplug: bool = False) -> list[Wire]:
        """Remove many parts at once (a big selection: one by one was seconds).
        Returns the wires that went with them.

        `unplug`: wires that still lead somewhere else stay, with the ends that were on
        these parts (or on wires going with them) left free where they were. Only wires
        attached to nothing else go."""
        if self.hover_view in views:
            self.hover_view = None
        if unplug:
            self._unplug_from({v.part for v in views})
        removed = self.circuit.remove_parts([v.part for v in views])
        for v in views:
            del self.part_views[v.part]
        self._drop_views(views, removed)
        return removed

    def _unplug_from(self, parts: set[Part]) -> None:
        """Free the ends of wires on `parts` (see remove_parts) that lead elsewhere too."""
        c = self.circuit
        on = {w for part in parts for pin in part.pins for w in c.ends_on(pin)}
        dead: set[Wire] = set()
        freed = []
        for w in sorted(on.union(c.descendants(*on)), key=lambda w: w.uid):  # parents first
            gone, stays = [], False
            for side, e in (("src", w.src), ("dst", w.dst)):
                if e is w:
                    continue
                if (e.part in parts) if isinstance(e, Pin) else (e in dead):
                    gone.append(side)
                else:
                    stays = True
            if not stays:
                dead.add(w)  # (removed with the parts, or as a branch of a wire that is)
            elif gone:
                for side in gone:
                    c.detach(w, side)
                freed.append(w)
        for w in freed:
            self._remake_wire_view(w)

    def _remake_wire_view(self, wire: Wire) -> WireView:
        """A new view for a wire whose ends changed kind (pin / junction / free: their
        shapes differ), drawn where the old one was."""
        old = self.wire_views[wire]
        spec = (wire, old.src, list(old.bends), old.dst)
        color, selected = old.color, old in self.selection.wires
        self._drop_views([], [wire])
        view = self.wire_views[wire] = WireView(*spec, self.wire_table, color)
        if selected:
            self.selection.add(view)
        return view

    def _drop_wire_view(self, wire: Wire) -> None:
        if self._wire_batch is not None and wire in self._wire_batch:
            del self._wire_batch[
                wire
            ]  # (connected and gone again in the same batch: no view yet)
            return
        self._drop_views([], [wire])

    @contextmanager
    def wire_batch(self):
        """Wires connected inside get their views when it ends, all at once (undo,
        loading, paste). Until then wire_views doesn't have them."""
        if self._wire_batch is not None:  # (nested: the outer one makes them)
            yield
            return
        self._wire_batch = {}
        try:
            with paused_gc():
                yield
        finally:
            pending, self._wire_batch = self._wire_batch, None
            with paused_gc():
                views = WireView.many(list(pending.values()), self.wire_table)
            for wire, view in zip(pending, views):
                self.wire_views[wire] = view

    def _drop_views(self, parts: list[PartView], wires: list[Wire]) -> None:
        """Forget and delete these part views and the views of these (removed) wires."""
        wire_views = [self.wire_views.pop(w) for w in wires]
        self.selection.parts.difference_update(
            parts
        )  # (their highlights go with the views)
        self.selection.wires.difference_update(wire_views)
        delete_views(parts, wire_views)

    def connect(
        self,
        a: Pin | Wire,
        b: Pin | Wire,
        bends: list[Point] = (),
        a_pos: Point | None = None,
        b_pos: Point | None = None,
        uid: int | None = None,
        color: str | None = None,
        check: bool = True,
        width: int | None = None,
    ) -> Wire | None:
        """Connect two endpoints (pins, wires or FREE); `bends` are ordered from a to b.
        `a_pos` / `b_pos` say where on a wire endpoint the junction sits (or where a
        free end is). `width`: lanes, for a wire with both ends free (else its ends say).
        `check=False`: rebuilding wiring that existed before (see Circuit.connect)."""
        wire, replaced = self.circuit.connect(a, b, uid, check, width)
        for old in replaced:
            self._drop_wire_view(old)
        if wire is not None:
            if not (
                wire.src is a or (a is FREE and wire.src is wire)
            ):  # the circuit put the output side first; flip our layout too
                bends, a_pos, b_pos = list(reversed(bends)), b_pos, a_pos
            src = self.pin_pos(wire.src) if isinstance(wire.src, Pin) else a_pos
            dst = self.pin_pos(wire.dst) if isinstance(wire.dst, Pin) else b_pos
            if self._wire_batch is not None:
                self._wire_batch[wire] = (wire, src, list(bends), dst, color)
            else:
                self.wire_views[wire] = WireView(
                    wire, src, list(bends), dst, self.wire_table, color
                )
        return wire

    def remove_wire(self, view: WireView) -> list[Wire]:
        """Returns the wires removed: this one and its branches."""
        return self.remove_wires([view])

    def remove_wires(self, views: list[WireView]) -> list[Wire]:
        removed = self.circuit.remove_wires([v.wire for v in views])
        self._drop_views([], removed)
        return removed

    def cut_wire(self, view: WireView, at: Point) -> None:
        """Delete a wire the way Digital Logic Sim does, from the spot `at` onward.

        Walk back from `at` toward the wire's source to the nearest junction J
        (a point where another wire attaches). Everything from J onward goes:
        the rest of this wire and whatever hangs off that part. What's left
        before J doesn't dangle -- it's spliced together with the wire attached
        at J into one wire: source -> ... -> J -> that wire's far end.
        No junction before `at` means the whole wire (and its branches) goes.
        """
        w, pts = view.wire, view.points
        eps = 1e-6
        s_cut = arc_length_at(pts, at)
        attached = [
            (arc_length_at(pts, self._attach_point(x, w)), x)
            for x in self.circuit.attachments(w)
        ]
        before = [s for s, _ in attached if s <= s_cut + eps]
        if not before:
            self.remove_wire(view)
            return
        s_j = max(before)
        after = [x for s, x in attached if s > s_j + eps]
        doomed = set(after)
        for x in after:
            doomed.update(self.circuit.descendants(x))
        # The wire at J to splice on. Its far end must survive the cut, of course.
        at_j = [x for s, x in attached if abs(s - s_j) <= eps]
        splice = next((x for x in at_j if self._far_end(x, w) not in doomed), None)
        if splice is None:
            self.remove_wire(view)
            return

        for x in after:
            if x in self.wire_views:
                self.remove_wire(self.wire_views[x])
        # geometry of the merged wire: our points up to J, then the spliced wire's from J outward
        j = self._attach_point(splice, w)
        sv = self.wire_views[splice]
        tail, far_pos = (
            (sv.bends, sv.dst)
            if splice.src is w
            else (list(reversed(sv.bends)), sv.src)
        )
        bends = [*points_before(pts, s_j)[1:], j, *tail]
        src_pos, color = view.src, view.color

        self.circuit.merge(
            w, splice
        )  # w keeps its identity (uid); splice's branches move to w
        for x in self.circuit.attachments(w):  # their ends now name w
            Touched.wire(x.uid)
        for gone in (w, splice):
            self._drop_wire_view(gone)
        dst_pos = far_pos if w.dst is w else self.end_pos(w.dst, far_pos)
        self.wire_views[w] = WireView(w, src_pos, bends, dst_pos, self.wire_table, color)
        self.refresh_wires([self.wire_views[w]])

    def _attach_point(self, x: Wire, parent: Wire) -> Point:
        """Where wire `x` touches `parent`."""
        xv = self.wire_views[x]
        return xv.src if x.src is parent else xv.dst

    @staticmethod
    def _far_end(x: Wire, parent: Wire):
        return x.dst if x.src is parent else x.src

    def delete_selection(self) -> None:
        # (in uid order, not the sets': what's freed first is reused last, see spatial.py)
        self.remove_wires(sorted(self.selection.wires, key=lambda v: v.wire.uid))
        self.remove_parts(
            sorted(self.selection.parts, key=lambda v: v.part.uid), unplug=True
        )
        self.remove_boxes(list(self.selection.boxes))
        self.selection.clear()

    # ---- boxes (boxes.py) ------------------------------------------------------

    def add_box(self, data: tuple, uid: int | None = None) -> BoxView:
        if uid is None:
            uid = self.next_box_uid
        self.next_box_uid = max(self.next_box_uid, uid + 1)
        view = self.box_views[uid] = BoxView(uid, data, self.world, self.layers, self.box_text)
        Touched.boxes.add(uid)
        return view

    def set_box_data(self, box: BoxView, key: str, value) -> None:
        """Keep `value` (plain JSON: dicts, lists, strings, numbers, bools, None) on
        `box` under `key` (a mod's name), or drop that key with None. It's saved with
        the box, goes along when it's copied, and the change is an undo step."""
        import json

        data = dict(box.mod_data)
        if value is None:
            data.pop(key, None)
        else:
            data[key] = json.loads(json.dumps(value))  # (a copy, and JSON or a TypeError)
        if data != box.mod_data:
            box.mod_data = data  # (a new dict: the history may hold the old one)
            Touched.boxes.add(box.uid)

    def remove_boxes(self, views: list[BoxView]) -> None:
        for view in views:
            self.selection.discard(view)
            view.delete()
            del self.box_views[view.uid]
            Touched.boxes.add(view.uid)

    def box_at(self, wx: float, wy: float) -> BoxView | None:
        """The box under this point: the smallest, if they overlap (nested boxes win)."""
        hits = [b for b in self.box_views.values() if b.contains(wx, wy)]
        return min(hits, key=lambda b: b.w * b.h) if hits else None

    def box_edge_at(self, wx: float, wy: float) -> tuple[BoxView, tuple[int, int]] | None:
        """A box edge or corner near this point, to resize by (the smallest box's)."""
        hits = [
            (b, edges)
            for b in self.box_views.values()
            if (edges := b.edges_at(wx, wy, self.slop * 0.6)) is not None
        ]
        return min(hits, key=lambda h: h[0].w * h[0].h) if hits else None

    def box_contents(self, box: BoxView) -> tuple[set, set, set]:
        """(parts, wires, boxes) inside `box`, itself included: parts whose middle is in
        it, wires and boxes wholly in it. What's in a box is only ever where things are."""
        x0, y0, x1, y1 = box.rect
        parts = {
            v
            for v in self.part_index.query(x0, y0, x1, y1)
            if x0 <= v.x + v.w / 2 <= x1 and y0 <= v.y + v.h / 2 <= y1
        }
        wires = {v for v in self.wire_index.query(x0, y0, x1, y1) if v.inside(x0, y0, x1, y1)}
        boxes = {b for b in self.box_views.values() if _within(b.rect, box.rect)}
        return parts, wires, boxes

    def _select_box(self, box: BoxView, add: bool = False) -> None:
        parts, wires, boxes = self.box_contents(box)
        if add:
            sel = self.selection
            parts, wires, boxes = sel.parts | parts, sel.wires | wires, sel.boxes | boxes
        self.selection.set(parts, wires, boxes)

    def _wrap_selection(self) -> None:
        """A new box around the selection (B), and type its label."""
        sel = self.selection
        rects = [(v.x, v.y, v.x + v.w, v.y + v.h) for v in sel.parts]
        rects += [b.rect for b in sel.boxes]
        for v in sel.wires:
            xs, ys = zip(*v.points)
            rects.append((min(xs), min(ys), max(xs), max(ys)))
        if not rects:
            return
        x0 = min(r[0] for r in rects) - BOX_PAD
        y0 = min(r[1] for r in rects) - BOX_PAD
        x1 = max(r[2] for r in rects) + BOX_PAD
        y1 = max(r[3] for r in rects) + BOX_PAD + BOX_HEADER
        step = T.GRID  # (on the grid, so it lines up with what's placed on it)
        x0, y0 = math.floor(x0 / step) * step, math.floor(y0 / step) * step
        x1, y1 = math.ceil(x1 / step) * step, math.ceil(y1 / step) * step
        box = self.add_box(("", x0, y0, x1 - x0, y1 - y0, None, {}))
        self.selection.set(sel.parts, sel.wires, sel.boxes | {box})
        self._start_edit(box)

    def _box_items(self, box: BoxView) -> list[MenuItem]:
        """Menu rows for a box (its header's menu; the board menu inside it)."""

        def recolor(c: str | None) -> None:
            box.set_color(c)
            Touched.boxes.add(box.uid)

        def delete_all() -> None:
            self._select_box(box)
            self.delete_selection()

        return [
            MenuItem("Label box...", lambda: self._start_edit(box)),
            MenuItem("Recolor box", submenu=self._recolor_items(box.color, recolor)),
            MenuItem("Select what's in it", lambda: self._select_box(box)),
            *menus.extra("box", self, box),
            MenuItem("Remove box (keep what's in it)", lambda: self.remove_boxes([box])),
            MenuItem("Delete box and what's in it", delete_all, danger=True),
        ]

    def pin_pos(self, pin: Pin) -> Point:
        return self.part_views[pin.part].pin_pos(pin)

    def wires_touching(self, parts: set[Part]) -> list[WireView]:
        wires = {
            w for part in parts for pin in part.pins for w in self.circuit.ends_on(pin)
        }
        return [self.wire_views[w] for w in wires]

    def refresh_wires_touching(self, parts: set[Part]) -> None:
        self.refresh_wires(self.wires_touching(parts))

    def refresh_wires(self, views) -> None:
        """Re-attach the ends of `views` -- and of every wire hanging off them -- to
        their pins / parent wires. Pin ends snap to the pin; junction ends slide to
        the nearest point on their parent wire. Parents go first (creation order)."""
        if not views:
            return
        wt, pt, ws = self.wire_table, self.part_table, self.circuit._wire_slots
        slots = self.circuit.with_descendants(
            wt.wslot[np.fromiter((v.row for v in views), np.intp, len(views))]
        )
        # Pin to pin: where both ends should be, all at once; the ones already there
        # (after a rigid move, nearly all) are left alone, as set_ends would.
        plain = ~ws.end_is_wire[slots].any(axis=1)
        pp = slots[plain]
        pins, rows = ws.end_slot[pp], wt.row_of[pp]
        known = (rows >= 0) & (pins < len(pt.pin_row)).all(axis=1)
        known[known] &= (pt.pin_row[pins[known]] >= 0).all(axis=1)
        there = np.zeros(len(pp), bool)
        there[known] = (
            pt.pin_xy(pins[known].ravel()).reshape(-1, 4) == wt.xy[rows[known]]
        ).all(axis=1)
        redo = [ws.wires[s] for s in slots[~plain].tolist() + pp[~there].tolist()]
        for wire in sorted(redo, key=lambda w: w.uid):  # parents first
            view = self.wire_views[wire]
            src, dst = wire.src, wire.dst
            view.set_ends(
                self.pin_pos(src) if type(src) is Pin else self.end_pos(src, view.src),
                self.pin_pos(dst) if type(dst) is Pin else self.end_pos(dst, view.dst),
            )

    def end_pos(self, end: Pin | Wire, near: Point) -> Point:
        """Where an end on `end` goes, from `near`: the pin, or the nearest point on the
        wire. (A free end is on its own wire: it stays at `near`.)"""
        if isinstance(end, Pin):
            return self.pin_pos(end)
        return project_onto(self.wire_views[end].points, near)

    def _build_demo(self) -> None:
        # Everything on grid points, so the wires come out straight.
        if "NAND" not in self.parts:
            return  # the project's part scripts no longer have one
        a = self.add_part("IN", 200, 360)  # output pin at (240, 380)
        b = self.add_part("IN", 200, 220)  # output pin at (240, 240)
        g = self.add_part(
            "NAND", 380, 280
        )  # inputs at y=320 / y=300, output at (460, 310)
        out = self.add_part("OUT", 580, 290)  # input pin at (580, 310)
        self.connect(a.part.outputs[0], g.part.inputs[0], [(320, 380), (320, 320)])
        self.connect(b.part.outputs[0], g.part.inputs[1], [(320, 240), (320, 300)])
        self.connect(g.part.outputs[0], out.part.inputs[0])

    # ======================================================================
    # hit testing (world coordinates)
    # ======================================================================

    @property
    def slop(self) -> float:
        """HIT_SLOP_PX converted to world units, so clicking feels the same at any zoom."""
        return T.HIT_SLOP_PX / self.camera.zoom

    @property
    def pins_clickable(self) -> bool:
        """Zoomed far out, pins are specks and their (screen-sized) reach would cover
        the whole part: clicks go to parts instead, and wires can't be started or ended."""
        return T.PIN_RADIUS * self.camera.zoom >= T.PIN_HIT_MIN_PX

    def pin_at(self, wx: float, wy: float) -> Pin | None:
        if not self.pins_clickable:
            return None
        for view in ordered(self.part_index.near(wx, wy, self.slop), newest_first=True):
            if self.mode is Mode.PLACING_PART and view in self.placing_views:
                continue  # parts on the cursor aren't targets
            if pin := view.pin_at(wx, wy, self.slop):
                return pin
        return None

    def part_at(self, wx: float, wy: float) -> PartView | None:
        hit = next(
            (
                v
                for v in ordered(self.part_index.near(wx, wy, 0), newest_first=True)
                if v.contains(wx, wy)
            ),
            None,
        )
        if hit is None and not self.pins_clickable:
            # Zoomed far out parts are a few px big: the nearest within reach will do
            # (only here, where pins don't claim the space around parts).
            near = (
                (v.distance_to(wx, wy), -v.seq, v)
                for v in self.part_index.near(wx, wy, self.slop)
            )
            d, _, hit = min(near, default=(math.inf, 0, None))
            hit = hit if d <= self.slop else None
        return hit

    def wire_at(self, wx: float, wy: float, skip=()) -> WireView | None:
        """The nearest wire within reach (the older one on a tie, e.g. right on a junction),
        other than the wires in `skip`."""
        limit = T.WIRE_THICKNESS / 2 + self.slop
        near = (
            (v.distance_to(wx, wy), v.seq, v)
            for v in self.wire_index.near(wx, wy, limit)
            if v.wire not in skip
        )
        d, _, best = min(near, default=(math.inf, 0, None))
        return best if d <= limit else None

    def wire_target(
        self, wx: float, wy: float, skip=()
    ) -> tuple[Pin | Wire, Point] | None:
        """What a wire being drawn would connect to here: a pin (preferred) or a
        point on another wire (not one in `skip`)."""
        if pin := self.pin_at(wx, wy):
            return pin, self.pin_pos(pin)
        if view := self.wire_at(wx, wy, skip):
            return view.wire, project_onto(view.points, self.snapped(wx, wy))
        return None

    def free_end_at(self, wx: float, wy: float) -> tuple[WireView, str] | None:
        """The free wire end (its view, "src" / "dst") whose square is here, if any:
        the nearest within reach (the newer wire on a tie)."""
        reach = max(T.FREE_END_HALF, self.slop)
        best, best_key = None, None
        for v in self.wire_index.near(wx, wy, reach):
            w = v.wire
            for side, p in (("src", v.src), ("dst", v.dst)):
                if getattr(w, side) is w:
                    d = max(abs(p[0] - wx), abs(p[1] - wy))  # (a square's distance)
                    if d <= reach and (best_key is None or (d, -v.seq) < best_key):
                        best, best_key = (v, side), (d, -v.seq)
        return best

    def can_rewire(self, wire: Wire, side: str, target: Pin | Wire) -> bool:
        """Can end `side` of `wire` (a free one) be plugged onto `target`?"""
        c = self.circuit
        other = wire.dst if side == "src" else wire.src
        family = {wire, *c.descendants(wire)}
        if target in family:
            return False  # onto itself or its own branch: a loop
        if other is not wire and not c.can_connect(other, target):
            return False  # two inputs, two outputs, one part to itself, ...
        if isinstance(target, Pin) and target.is_input:
            # Plugging into an input replaces its wire, and that wire's branches: not
            # one this wire hangs off (it would go too), nor one of this wire's own.
            on = c.wires_at(target)
            doomed = set(on).union(c.descendants(*on))
            up: set[Wire] = set()
            todo = [e for e in wire.ends if isinstance(e, Wire) and e is not wire]
            while todo:
                x = todo.pop()
                if x not in up:
                    up.add(x)
                    todo += [e for e in x.ends if isinstance(e, Wire) and e is not x]
            if doomed & (family | up):
                return False
        return True

    @staticmethod
    def width_clash(a, b) -> str | None:
        """Why a wire can't join `a` and `b`, if it's their widths (else None): wires
        are as wide as both their ends, so a 1-lane pin and an 8-lane one don't mix."""
        if a is FREE or b is FREE or a is None or b is None or a.width == b.width:
            return None

        def lanes(n: int) -> str:
            return f"{n} lane" if n == 1 else f"{n} lanes"

        return (
            f"can't wire {lanes(a.width)} to {lanes(b.width)}: both ends must be as "
            "wide (right-click a part to set its width)"
        )

    def can_wire_to(self, end: Pin | Wire | None) -> bool:
        return (
            end is not None
            and self.wire_start is not None
            and self.circuit.can_connect(self.wire_start, end)
        )

    # ======================================================================
    # input: the state machine
    # ======================================================================

    def on_mouse_press(self, x, y, button, modifiers):
        self.mouse = (x, y)
        target = self._text_target()
        if button == mouse.LEFT and target is not None and target.contains(x, y):
            self.text_mouse.press(target, x, y, bool(modifiers & key.MOD_SHIFT))
            return
        if self.mode is Mode.IDLE and self.console.contains(x, y):
            return  # (on the console: not the board under it)
        if self.mode is Mode.IDLE and self.sv_panel is not None and self.sv_panel.contains(x, y):
            if button == mouse.LEFT:
                self._sv_click(y)
            return  # (on the preview: not the board under it)
        if self.mode is Mode.IDLE and self.waves is not None and self.waves.contains(x, y):
            self._wave_press(x, y, button)
            return  # (on the waveforms: not the board under it)
        wx, wy = self.camera.screen_to_world(x, y)
        in_picker = self.picker.hit(x, y)  # None unless the cursor is over the picker
        tool = (
            in_picker.part
            if isinstance(in_picker, Row) and in_picker.what == "part"
            else None
        )

        if self.mode is Mode.POPOVER:
            self._popover_press(x, y, button)
            return

        if self.mode is Mode.PROMPT:
            item = self.prompt.item_at(x, y)
            if button == mouse.LEFT and item is not None:
                self.prompt.selected = item
                self.prompt_enter(self.prompt)
            elif not self.prompt.contains(x, y):
                self._close_prompt()  # a click outside is "never mind"
            return

        if self.mode is Mode.MENU:
            item = self.menu.item_at(x, y)
            if button == mouse.LEFT and item is not None and item.submenu:
                self.menu.hover(x, y)  # opens on hover already; a click just makes sure
                return
            inside = self.menu.contains(x, y)
            self._close_menu()
            if button == mouse.LEFT and item is not None:
                # Done: the cursor goes back to where you right-clicked (what the menu was
                # about), so e.g. Branch starts from there.
                # Only for board menus: the library's and the status bar's stay put.
                ax, ay = self.menu.anchor
                if not self.picker.contains(ax, ay) and not self.bar.contains(ax, ay):
                    self._warp(ax, ay)
                item.action()  # after closing: may start another mode (e.g. label editing)
                return
            if button == mouse.MIDDLE:
                self.panning = True
            if button != mouse.RIGHT or inside:
                return  # a click outside the menu only closes it
            # right-click elsewhere: fall through and open a menu there instead

        if self.mode is Mode.EDITING_LABEL:
            self._finish_edit(commit=True)  # clicking anywhere else commits
            return
        if self.mode is Mode.RENAMING:
            self._finish_rename(commit=True)  # same for collection names
            return
        if self.mode is Mode.SEARCHING:
            if in_picker == "search":
                return  # (a left press went to the text above)
            self._stop_search()  # the filter stays; the click goes on to do what it does

        if button == mouse.MIDDLE:
            self.panning = True
            return
        if self.inside:
            self._inside_press(x, y, wx, wy, button, modifiers, in_picker)
            return
        if self.bar.contains(x, y):
            if (
                button == mouse.LEFT
                and self.bar.cog_hit(x, y)
                and self.mode is Mode.IDLE
            ):
                self._cog_menu()
            elif button == mouse.LEFT and self.bar.run_hit(x, y) and self.mode is Mode.IDLE:
                self._toggle_run()
            return  # the bar isn't board: no placing, bends or selecting under it
        if self.mode is Mode.EDITING_WIRE and in_picker:
            self._finish_wire_edit(commit=True)  # like any click away from the wire
            return
        if self.mode is Mode.EDITING_WIRE:
            view = self.wire_edit.view
            hit = self.free_end_at(wx, wy) if button == mouse.LEFT else None
            if hit is not None and hit[0] is view:
                self._finish_wire_edit(commit=True)
                self._start_end_drag(*hit)
                return
            self._wire_edit_press(x, y, wx, wy, button)
            self.refresh_wires([view])  # branches slide along the edited wire
            return

        if self.mode is Mode.PLACING_PART:
            if button == mouse.LEFT and in_picker:
                # Pressing the part being carried adds one more below it (so does each half of
                # a double-click). Anywhere else on the panel: never mind, and the press acts
                # like any picker press (rows can be dragged right away; another part swaps in).
                if tool is not None and tool == self.placing_kind:
                    self._stack(1)
                    return
                self._cancel()
                self._picker_press(in_picker, x, y)
            elif button == mouse.LEFT:
                # Shift = "keep another", but Ctrl+Shift is subgrid snapping, not a request for more.
                again = bool(modifiers & key.MOD_SHIFT) and not modifiers & key.MOD_CTRL
                self._commit_placing(again=again)
            elif button == mouse.RIGHT:
                self._cancel()
            return

        if self.mode is Mode.WIRING:
            if button == mouse.LEFT and tool:
                self._cancel()
                self._start_placing(tool)
            elif button == mouse.LEFT and in_picker:
                pass  # no bend points under the panel
            elif button == mouse.LEFT:
                target = self.wire_target(wx, wy)
                end, end_pos = target if target else (None, None)
                if (
                    not isinstance(self.wire_start, Pin)
                    and not self.wire_bends
                    and math.dist(self.snapped(wx, wy), self.wire_start_pos) <= self.slop
                ):
                    pass  # (a third click of the double-click that started it)
                elif end is self.wire_start:
                    self._cancel()
                elif self.can_wire_to(end):
                    start_pos = (
                        None
                        if isinstance(self.wire_start, Pin)
                        else self.wire_start_pos
                    )
                    # a branch takes the color of the wire it comes off (or joins)
                    color = next(
                        (
                            self.wire_views[e].color
                            for e in (self.wire_start, end)
                            if isinstance(e, Wire) and self.wire_views[e].color
                        ),
                        None,
                    )
                    self.connect(
                        self.wire_start,
                        end,
                        self.wire_bends,
                        start_pos,
                        None if isinstance(end, Pin) else end_pos,
                        color=color,
                    )
                    self._cancel()  # clears the preview; the wire now exists
                elif end is None:
                    p = self.snapped(wx, wy)
                    if self.wire_bends and math.dist(p, self.wire_bends[-1]) <= self.slop:
                        self._end_wire_free()  # the same spot again: end it there
                    else:
                        self.wire_bends.append(p)
                        self._update_preview()
                elif why := self.width_clash(self.wire_start, end):
                    self._notice(why)  # (silently doing nothing reads as a broken click)
                # clicking any other invalid target (in->in pin, same part, ...) does nothing
            elif button == mouse.RIGHT:
                self._pop_bend_or_cancel()
            return

        if self.mode is Mode.DRAGGING_END:
            if button == mouse.LEFT and self.end_drag_click:
                self._drop_end()
            elif button == mouse.RIGHT:
                self._cancel()
            return

        if self.mode is Mode.DRAWING_BOX:
            if button == mouse.LEFT and not in_picker and self.draw_from is None:
                self.draw_from = self.snapped(wx, wy)
                box = self.add_box(("", *self.draw_from, 1.0, 1.0, None, {}))
                self.resizing = (box, (1, 1), (box.x, box.y, box.w, box.h))
                self._update_drawn_box()
            elif button == mouse.RIGHT:
                self._cancel()
            return

        if self.mode in (
            Mode.PRESSING_PART,
            Mode.DRAGGING_PART,
            Mode.BOX_SELECTING,
            Mode.PRESSING_WIRE,
            Mode.PICKER_PRESS,
            Mode.PICKER_DRAG,
            Mode.PRESSING_BOX,
            Mode.RESIZING_BOX,
        ):
            return  # another button while the left one is held down: ignore (middle already panned)

        # IDLE
        if in_picker:
            if button == mouse.LEFT:
                self._picker_press(in_picker, x, y)
            elif button == mouse.RIGHT:
                self._picker_menu(in_picker, x, y)
            return
        if button == mouse.LEFT:
            if hit := self.free_end_at(wx, wy):
                self._start_end_drag(*hit)
            elif pin := self.pin_at(wx, wy):
                self._start_wiring(pin, self.pin_pos(pin))
            elif modifiers & key.MOD_ALT and (view := self.wire_at(wx, wy)):
                self._start_wiring(
                    view.wire, project_onto(view.points, self.snapped(wx, wy))
                )
            elif view := self.part_at(wx, wy):
                if modifiers & key.MOD_SHIFT and not modifiers & key.MOD_CTRL:
                    self.selection.toggle(
                        view
                    )  # never toggles a switch; that's how you select one
                    return  # (Ctrl+Shift is subgrid snapping: press + drag as usual)
                self.active = view
                self.grab = (view.x - wx, view.y - wy)
                self.press_at = (x, y)
                self.mode = Mode.PRESSING_PART
            elif wire := self.wire_at(wx, wy):
                if modifiers & key.MOD_SHIFT and not modifiers & key.MOD_CTRL:
                    self.selection.toggle(wire)  # (Ctrl+Shift: subgrid snapping, as below)
                elif self._double_click_wire(x, y):
                    self._start_wiring(
                        wire.wire, project_onto(wire.points, self.snapped(wx, wy))
                    )
                else:
                    self.pressed_wire, self.press_world, self.press_at = (
                        wire,
                        (wx, wy),
                        (x, y),
                    )
                    self.mode = Mode.PRESSING_WIRE
            elif hit := self.box_edge_at(wx, wy):
                box, edges = hit
                self.resizing = (box, edges, (box.x, box.y, box.w, box.h))
                self.mode = Mode.RESIZING_BOX
            elif (box := self.box_at(wx, wy)) and box.in_header(wx, wy):
                if modifiers & key.MOD_SHIFT and not modifiers & key.MOD_CTRL:
                    self._select_box(box, add=True)
                    return
                self.box_press = box
                self.grab = (box.x - wx, box.y - wy)
                self.press_at = (x, y)
                self.mode = Mode.PRESSING_BOX
            elif self._double_click_empty(x, y) and not (
                modifiers & key.MOD_SHIFT and not modifiers & key.MOD_CTRL
            ):  # (Shift alone adds to the selection; Ctrl snaps, Ctrl+Shift to the subgrid)
                self._start_wiring(FREE, self.snapped(wx, wy))
            else:
                self.empty_click = (time.monotonic(), (x, y))
                shift = modifiers & key.MOD_SHIFT
                self.box_base = (
                    (
                        set(self.selection.parts),
                        set(self.selection.wires),
                        set(self.selection.boxes),
                    )
                    if shift
                    else (set(), set(), set())
                )
                if not shift:
                    self.selection.clear()  # a plain click on empty space ends here: cleared
                self.box_click = self.box_at(wx, wy)  # (let go without dragging: its contents)
                self.box_start = (wx, wy)
                self.press_at = (x, y)
                self.mode = Mode.BOX_SELECTING

        elif button == mouse.RIGHT and not self._item_menu(x, y, wx, wy, modifiers):
            self.panning = True
            self.empty_right = ((x, y), (wx, wy))  # a click, not a drag: the board menu

    def _double_click_empty(self, x: float, y: float) -> bool:
        """Is a left press on empty board here the second half of a double-click?"""
        t, (px, py) = self.empty_click
        double = (
            time.monotonic() - t < DOUBLE_CLICK
            and abs(x - px) + abs(y - py) < T.DRAG_THRESHOLD_PX
        )
        if double:
            self.empty_click = (0.0, (0.0, 0.0))  # (a third click starts afresh)
        return double

    def _double_click_wire(self, x: float, y: float) -> bool:
        """Is a left press on a wire here the second half of a double-click?"""
        t, (px, py) = self.wire_click
        double = (
            time.monotonic() - t < DOUBLE_CLICK
            and abs(x - px) + abs(y - py) < T.DRAG_THRESHOLD_PX
        )
        self.wire_click = (0.0, (0.0, 0.0))
        return double

    def _board_menu(self, x: float, y: float, wx: float, wy: float) -> None:
        """The context menu for empty board."""
        at = self.snapped(wx, wy)  # Ctrl held when it opens, or when the item is picked: snapped

        def new_wire() -> None:
            self._start_wiring(FREE, self.snapped(wx, wy) if self.snapping else at)

        def new_box() -> None:
            self.mode, self.draw_from = Mode.DRAWING_BOX, None
            self.set_mouse_cursor(self.get_system_mouse_cursor(self.CURSOR_CROSSHAIR))

        items = [MenuItem("New wire", new_wire), MenuItem("New box", new_box)]
        if self.selection:
            items.append(MenuItem("Box the selection", self._wrap_selection))
        if self.selection.parts:
            items.append(MenuItem("Make macro from selection...", lambda: macro_ops.start_make(self)))
        items += menus.extra("board", self, (wx, wy))
        if box := self.box_at(wx, wy):
            items += self._box_items(box)
        self._open_menu(x, y, items)

    def _item_menu(
        self, x: float, y: float, wx: float, wy: float, modifiers: int
    ) -> bool:
        """The context menu for what's at world point (wx, wy), opened at screen point
        (x, y); False if there's nothing there."""
        # Right-clicking narrows the selection to what the menu will act on, so the
        # highlight shows exactly that: the clicked item -- or, on a part inside a
        # selection of parts all of one kind, those parts (Ctrl: just the clicked one).
        if self.inside:  # read-only: only looking further in
            view = self.part_at(wx, wy)
            if view is None or not view.part.inner:
                return False
            self.selection.set(parts=[view])
            self._open_menu(x, y, self._macro_items(view))
            return True
        if view := self.part_at(wx, wy):
            sel = self.selection.parts
            # (the whole selection, before the menu narrows it: Make macro takes it all)
            whole = sorted(sel, key=lambda v: v.part.uid) if view in sel and len(sel) > 1 else []
            group = (
                sorted(sel, key=lambda v: v.part.uid)
                if view in sel
                and not modifiers & key.MOD_CTRL
                and len({v.part.type for v in sel}) == 1
                else [view]
            )
            self.selection.set(parts=group)
            items = (
                [MenuItem("Label...", lambda: self._start_edit(view))]
                if len(group) == 1
                else []
            )
            if len(group) == 1 and view.part.inner:
                items[:0] = [
                    *self._macro_items(view),
                    MenuItem("Explode into parts", lambda: macro_ops.explode_views(self, [view])),
                ]
            elif group[0].part.kind.startswith(MACRO):  # (several of one macro, or collapsed)
                items.append(
                    MenuItem(
                        f"Explode into parts{f' ({len(group)})' if len(group) > 1 else ''}",
                        lambda: macro_ops.explode_views(self, group),
                    )
                )
            # switches and LEDs are color sources (paint.py); faces are tinted
            if view.look.lit or view.look.face:
                items.append(
                    MenuItem(
                        "Recolor",
                        submenu=self._recolor_items(
                            _common(v.part.props.get("color") for v in group),
                            lambda c: [self._set_part_color(v, c) for v in group],
                        ),
                    )
                )
            items += self._settings_items(group)
            items.append(
                MenuItem(
                    "Make macro from selection..." if whole else "Make macro of this part...",
                    lambda: macro_ops.start_make(self, whole or [view]),
                )
            )
            items += menus.extra("part", self, group)
            items.append(
                MenuItem(
                    "Delete", lambda: self.remove_parts(group, unplug=True), danger=True
                )
            )
            self._open_menu(x, y, items)
        elif wire := self.wire_at(wx, wy):
            self.selection.set(wires=[wire])
            at = project_onto(wire.points, (wx, wy))
            w = wire.wire
            plugged = [  # the end nearest the click that's on something
                (math.dist(p, (wx, wy)), side)
                for side, p in (("src", wire.src), ("dst", wire.dst))
                if getattr(w, side) is not w
            ]
            unplug = (
                [MenuItem("Unplug end", lambda: self._unplug(wire, min(plugged)[1]))]
                if plugged
                else []
            )
            tree = free_tree(self.circuit, w)
            width = (  # (a tree on pins is as wide as they are)
                [MenuItem(f"Width: {w.width}...", lambda: self._wire_width_prompt(tree))]
                if tree
                else []
            )
            self._open_menu(
                x,
                y,
                [
                    MenuItem("Edit", lambda: self._start_wire_edit(wire)),
                    MenuItem("Branch", lambda: self._start_wiring(wire.wire, at)),
                    *unplug,
                    *width,
                    MenuItem(
                        "Recolor",
                        submenu=self._recolor_items(
                            wire.color, lambda c: setattr(wire, "color", c)
                        ),
                    ),
                    *menus.extra("wire", self, wire),
                    MenuItem("Delete", lambda: self.cut_wire(wire, at), danger=True),
                ],
            )
        elif (box := self.box_at(wx, wy)) and box.in_header(wx, wy):
            # (only on the header: inside, right-drag still pans, and a right-click
            # gets the board menu with the box's rows in it)
            self.selection.set(boxes=[box])
            self._open_menu(x, y, self._box_items(box))
        else:
            return False
        return True

    # ---- looking inside macros (see inside.py) ----------------------------------------

    def _macro_items(self, view: PartView) -> list[MenuItem]:
        """Menu rows for a placed macro: look inside this one, or open its definition."""
        return [
            MenuItem(
                "View (collapsed)" if self._collapsed(view) else "View",
                lambda: self._view_inside(view),
            ),
            MenuItem(
                "Open definition", lambda: self._request_open(view.part.type.name)
            ),
            *self._sv_items(view.part.type.name),
        ]

    @staticmethod
    def _collapsed(view: PartView) -> bool:
        """Is this placed macro running as one lookup table (collapse=macros)?"""
        return isinstance(view.part.type, CollapsedMacro)

    def _view_inside(self, view: PartView) -> None:
        """Show a placed macro's insides, live and read-only, in place of what's on
        screen (Esc / Backspace comes back out)."""
        if self._collapsed(view):
            # (no parts inside to show: its body was never built, a table answers for it)
            self._notice(
                f"{view.part.type.title} is collapsed into one lookup table: nothing inside"
                " to show (gear menu: Macro collapsing turns it off)"
            )
            return
        self._cancel()
        self._forget_hover()
        cam = self.camera
        level = Level(
            view.part,
            take_scene(self),
            {"x": cam.x, "y": cam.y, "level": cam.level},
        )
        with paused_gc():
            scene = build_scene(
                view.part, pin_labels=self.pin_label_mode == PIN_LABELS_ALWAYS
            )
        self.inside.append(level)
        put_scene(self, scene)
        self._fit_camera()
        self._update_pin_labels()
        self._notice(f"inside {_crumb(view.part)}: read-only   Esc: back out")

    def _leave_inside(self, everything: bool = False) -> None:
        """One level back out (`everything`: all the way to the board)."""
        if not self.inside:
            return
        self._cancel()
        self._forget_hover()
        while self.inside:
            level = self.inside.pop()
            free_scene(take_scene(self))
            put_scene(self, level.outer)
            if not everything:
                break
        cam = self.camera
        cam.x, cam.y, cam.level = level.camera["x"], level.camera["y"], level.camera["level"]
        self._update_zoom_floor(self._board_bounds())
        self._update_pin_labels()
        if not self.inside:
            self._clear_status()

    def _forget_hover(self) -> None:
        """Before the scene changes: the hovered part's tags and levels go, and pin
        tags get worked out again for the next scene (_update_pin_labels)."""
        self.probe.clear()
        if self.hover_view is not None and self.pin_label_mode == PIN_LABELS_HOVER:
            set_pin_labels([self.hover_view], False)
        self.hover_view = self._pin_label_mode_shown = None

    def _inside_press(self, x, y, wx, wy, button, modifiers, in_picker) -> None:
        """A press while inside a macro (IDLE): panning, the View menu, nothing else.
        Anything meant for the board (the picker, the cogwheel) leaves first."""
        if self.bar.contains(x, y):
            if button == mouse.LEFT and self.bar.cog_hit(x, y):
                self._cog_menu()
            elif button == mouse.LEFT and self.bar.run_hit(x, y):
                self._toggle_run()
            return
        if in_picker:
            self._leave_inside(everything=True)
            self.on_mouse_press(x, y, button, modifiers)
            return
        if button == mouse.RIGHT and not self._item_menu(x, y, wx, wy, modifiers):
            self.panning = True
        elif button == mouse.LEFT:
            self.selection.clear()

    def _inside_key(self, symbol, modifiers) -> None:
        """A key while inside a macro (IDLE or a menu): back out, look around, save,
        open or start over (those leave first, see _clear_board); edits do nothing."""
        ctrl = modifiers & key.MOD_CTRL
        if symbol in (key.LCTRL, key.RCTRL, key.LSHIFT, key.RSHIFT):
            return
        if self.mode is not Mode.IDLE:
            if symbol == key.ESCAPE:
                self._cancel()
            return
        if symbol in (key.ESCAPE, key.BACKSPACE):
            self._leave_inside()
        elif symbol == key.TAB:
            self.pin_label_mode = (self.pin_label_mode + 1) % len(PIN_LABEL_MODES)
            self._update_pin_labels()
            self._notice(f"pin names: {PIN_LABEL_MODES[self.pin_label_mode]}")
        elif symbol == key.HOME:
            self._home(fit=bool(ctrl))
        elif self._run_key(symbol, modifiers):
            pass
        elif ctrl and symbol == key.S:
            self._save_as()
        elif ctrl and symbol == key.O:
            self._open_dialog()
        elif ctrl and symbol == key.N:
            self._unsaved_then(self._new)
        elif symbol not in _LOOKING:
            self._notice(
                f"inside {_crumb(self.inside[-1].inst)}: read-only   Esc: back out"
            )

    def on_mouse_drag(self, x, y, dx, dy, buttons, modifiers):
        self.mouse = (x, y)
        if self._wave_drag and self.waves is not None:
            self.waves.pan_by(dx)
            self.waves.hover(x)
            return
        if self.text_mouse.dragging:
            if (target := self._text_target()) is not None:
                self.text_mouse.drag(target, x, y)  # selecting text in a field
            return
        if self.mode is Mode.POPOVER:
            self._popover_drag(x)
            return
        if self.panning:
            self.camera.pan(dx, dy)
        elif self.mode is Mode.PRESSING_PART:
            px, py = self.press_at
            if abs(x - px) + abs(y - py) >= T.DRAG_THRESHOLD_PX:
                self._begin_group_drag(self.active)
        elif self.mode is Mode.PRESSING_BOX:
            px, py = self.press_at
            if abs(x - px) + abs(y - py) >= T.DRAG_THRESHOLD_PX:
                self._begin_group_drag(self.box_press)
        elif self.mode is Mode.PRESSING_WIRE:
            px, py = self.press_at
            if abs(x - px) + abs(y - py) >= T.DRAG_THRESHOLD_PX:
                # Branch from where the press happened, not where the drag got to.
                view = self.pressed_wire
                self.pressed_wire = None
                self._start_wiring(
                    view.wire,
                    project_onto(view.points, self.snapped(*self.press_world)),
                )
        elif self.mode is Mode.PICKER_PRESS:
            px, py = self.press_at
            if abs(x - px) + abs(y - py) >= T.DRAG_THRESHOLD_PX:
                self.picker.begin_drag(self.picker_row, self.press_at)
                self.mode = Mode.PICKER_DRAG
        if self.mode is Mode.PICKER_DRAG:
            row = self.picker_row
            if row.what == "part" and not self.picker.contains(x, y):
                # Carried out of the panel: it becomes the part itself, on the cursor.
                self.picker.cancel_drag()
                self.mode, self.picker_row = Mode.IDLE, None
                self._start_placing(row.part)
            else:
                self.picker.drag_to(x, y)
        self._follow_cursor()

    def on_mouse_motion(self, x, y, dx, dy):
        self.mouse, self.mouse_in = (x, y), True
        if self.waves is not None:
            self.waves.hover(x if self.waves.contains(x, y) else None)
        self.bar.set_hover(self.mode is Mode.IDLE and self.bar.cog_hit(x, y))
        if self.mode is Mode.PROMPT:
            self.prompt.hover(x, y)
            return
        if self.mode is Mode.IDLE and not self.inside:
            wx, wy = self.camera.screen_to_world(x, y)
            over = None
            if self.free_end_at(wx, wy) is not None:
                over = self.CURSOR_HAND
            elif self.box_views and not self.part_at(wx, wy) and (hit := self.box_edge_at(wx, wy)):
                over = _RESIZE_CURSORS[hit[1]]
            if over != self.end_hover:
                self.end_hover = over
                self.set_mouse_cursor(
                    self.get_system_mouse_cursor(over) if over else None
                )
        hover_ok = self.mode in (
            Mode.IDLE,
            Mode.PLACING_PART,
            Mode.WIRING,
            Mode.SEARCHING,
        )
        self.picker.set_hover(self.picker.hit(x, y) if hover_ok else None)
        if self.mode is Mode.MENU:
            self.menu.hover(x, y)
        elif self.mode is Mode.EDITING_WIRE and self.wire_edit.set_hover(
            self._wire_edit_target(x, y)
        ):
            hand = self.get_system_mouse_cursor(self.CURSOR_HAND)
            self.set_mouse_cursor(hand if self.wire_edit.hover else None)
        self._follow_cursor()
        self._update_pin_labels()

    def on_mouse_enter(self, x, y):
        self.mouse, self.mouse_in = (x, y), True

    def on_mouse_leave(self, x, y):
        self.mouse_in = False

    def on_mouse_release(self, x, y, button, modifiers):
        if self._wave_drag:
            self._wave_drag = False
            return
        if button == mouse.LEFT and self.text_mouse.dragging:
            self.text_mouse.release()
            return
        if self.mode is Mode.POPOVER:
            if button == mouse.LEFT:
                self._popover_release()
            return
        # Releases never *finish* a click-to-place or click-to-wire action.
        # That is what makes press-and-hold on a picker part or pin harmless.
        if button in (mouse.MIDDLE, mouse.RIGHT) and self.panning:
            self.panning = False
            right, self.empty_right = self.empty_right, None
            if button == mouse.RIGHT and right is not None and self.mode is Mode.IDLE:
                (px, py), (wx, wy) = right
                if abs(x - px) + abs(y - py) < T.DRAG_THRESHOLD_PX:
                    self._board_menu(x, y, wx, wy)  # (wx, wy: where it was pressed)
        elif button == mouse.LEFT and self.mode is Mode.PRESSING_PART:
            # A click without movement: clickable parts (switches) get the click --
            # a bit cell (Look.cells) its own -- and everything else gets selected.
            lane = cell_at(self.active, *self.camera.screen_to_world(x, y))
            done = lane is not None and self.circuit.click_cell(self.active.part, lane)
            if not done and not self.circuit.click(self.active.part):
                self.selection.set(parts=[self.active])
            self.mode, self.active = Mode.IDLE, None
        elif button == mouse.LEFT and self.mode is Mode.BOX_SELECTING:
            if self.box_shapes is None and self.box_click is not None:
                # a click, not a drag, inside a box: what's in it
                self._select_box(self.box_click, add=bool(modifiers & key.MOD_SHIFT))
            self._end_box()
        elif button == mouse.LEFT and self.mode is Mode.PRESSING_BOX:
            box, self.box_press, self.mode = self.box_press, None, Mode.IDLE
            t, (px, py) = self.header_click
            if (
                time.monotonic() - t < DOUBLE_CLICK
                and abs(x - px) + abs(y - py) < T.DRAG_THRESHOLD_PX
            ):
                self.header_click = (0.0, (0.0, 0.0))
                self._start_edit(box)
            else:
                self.header_click = (time.monotonic(), (x, y))
                self._select_box(box)
        elif button == mouse.LEFT and self.mode is Mode.RESIZING_BOX:
            self._end_resize()
        elif button == mouse.LEFT and self.mode is Mode.DRAWING_BOX and self.resizing:
            box = self._end_resize()
            self.set_mouse_cursor(None)
            if box.w < 2 * T.GRID or box.h < 2 * T.GRID:  # a click: a box of a usual size
                box.set_rect(box.x, box.y - 80, 160, 80 + box.h)
            self.selection.set(boxes=[box])
            self._start_edit(box)
        elif button == mouse.LEFT and self.mode is Mode.PRESSING_WIRE:
            self.selection.set(wires=[self.pressed_wire])  # a click, not a drag: select
            self.wire_click = (time.monotonic(), (x, y))
            self.pressed_wire, self.mode = None, Mode.IDLE
        elif button == mouse.LEFT and self.mode is Mode.DRAGGING_PART:
            self._end_move()
            self.mode, self.active = Mode.IDLE, None
        elif button == mouse.LEFT and self.mode is Mode.EDITING_WIRE:
            self.wire_edit.end_drag()
        elif (
            button == mouse.LEFT
            and self.mode is Mode.DRAGGING_END
            and not self.end_drag_click
        ):
            self._drop_end()
        elif button == mouse.LEFT and self.mode is Mode.PICKER_PRESS:
            row, self.picker_row, self.mode = self.picker_row, None, Mode.IDLE
            self.last_picker_click = (row.key, time.monotonic())
            if self.picker_bounce:
                pass  # a quick second click on the same row: mouse bounce
            elif row.what == "part":
                self._start_placing(row.part)
            elif not self.picker.filtering:  # (searching: all show their matches)
                row.collection.open = not row.collection.open
                self.picker.refresh()
        elif button == mouse.LEFT and self.mode is Mode.PICKER_DRAG:
            self.picker.end_drag()
            self.mode, self.picker_row = Mode.IDLE, None

    def on_mouse_scroll(self, x, y, scroll_x, scroll_y):
        self.mouse = (x, y)
        if self.waves is not None and self.mode is not Mode.PROMPT and self.waves.contains(x, y):
            if scroll_y and self.waves.hit(x, y) == "names":
                self.waves.scroll_rows(scroll_y)
            elif scroll_y:
                self.waves.zoom_at(x, scroll_y)
            return
        if self.sv_panel is not None and self.mode is not Mode.PROMPT and self.sv_panel.contains(x, y):
            if scroll_y:
                self.sv_panel.scroll_by(scroll_y)
            return
        if self.mode is Mode.IDLE and self.console.contains(x, y):
            if scroll_y:
                self.console.page(1 if scroll_y > 0 else -1)
            return
        if self.mode is Mode.POPOVER:
            return  # (it's pinned to where it opened: don't let the board move away under it)
        if self.mode is Mode.PROMPT:
            if scroll_y:
                self.prompt.move(-1 if scroll_y > 0 else 1)
            return
        if self.mode is Mode.MENU and self.picker.contains(x, y):
            self._close_menu()  # (the picker would scroll away under a menu on it)
        if self.picker.contains(x, y):
            self.picker.scroll_by(
                scroll_y
            )  # eases there; a drag follows along (see PartPicker.update)
            if self.mode is not Mode.PICKER_DRAG:
                self.picker.set_hover(self.picker.hit(x, y))
            return
        if (
            scroll_y
            and self.snapping
            and self.mode is Mode.IDLE
            and self._tiling_active()
        ):
            self._space_tiling(scroll_y)
            return
        if (
            scroll_y
            and self.snapping
            and self.mode is Mode.PLACING_PART
            and self.column is not None
            and self.column.rows > 1
        ):
            self._space_column(scroll_y)
            return
        if (
            self.mode is Mode.MENU
        ):  # zoom around what the menu belongs to, so it stays on it
            self.camera.scroll(*self.menu.anchor, scroll_y)
            return
        self.camera.scroll(x, y, scroll_y)
        self._follow_cursor()

    def on_key_press(self, symbol, modifiers):
        # Deliberately NOT calling super(): pyglet's default closes the window on Esc.
        self._eat_text = 0.0
        target = self._text_target()
        if target is not None and shortcut(target, symbol, modifiers, self):
            return  # Ctrl+A / C / X / V in a text field
        if (
            symbol == key.GRAVE
            and self.mode is Mode.IDLE
            and not modifiers & (key.MOD_CTRL | key.MOD_ALT)
        ):
            self.console.toggle()
            self._eat_text = time.monotonic()
            return
        if self._console_typing():
            if symbol == key.ESCAPE:
                self.console.set_open(False)
            elif symbol in (key.ENTER, key.NUM_ENTER):
                self._console_enter()
            elif symbol in (key.UP, key.DOWN):
                self.console.walk(-1 if symbol == key.UP else 1)
            elif symbol in (key.PAGEUP, key.PAGEDOWN):
                self.console.page(1 if symbol == key.PAGEUP else -1)
            if not (modifiers & key.MOD_CTRL and symbol in (key.Z, key.Y)):
                return  # (the keys are the console's; undo / redo still reach the board)
        if self.mode is Mode.POPOVER:
            # Typing goes through on_text / on_text_motion. No editor shortcuts while it's up.
            if symbol in (key.ENTER, key.NUM_ENTER):
                if self.pop_edit.drag_old is None and self._popover_enter():
                    self._close_popover()
            elif symbol == key.ESCAPE:
                self._close_popover()
            return
        if self.mode is Mode.PROMPT:
            # Typing goes through on_text / on_text_motion. No editor shortcuts while it's up.
            if symbol in (key.ENTER, key.NUM_ENTER):
                self.prompt_enter(self.prompt)
            elif symbol == key.ESCAPE:
                self._close_prompt()
            elif symbol in (key.UP, key.DOWN):
                self.prompt.move(-1 if symbol == key.UP else 1)
            elif self.prompt_key is not None and not modifiers & (
                key.MOD_CTRL | key.MOD_ALT
            ):
                self.prompt_key(symbol)
            return
        if self.mode is Mode.EDITING_LABEL:
            # Text goes through on_text / on_text_motion; only Enter/Esc matter here.
            # Everything else (Home, Backspace, Ctrl...) must not trigger editor shortcuts.
            if symbol in (key.ENTER, key.NUM_ENTER):
                self._finish_edit(commit=True)
            elif symbol == key.ESCAPE:
                self._finish_edit(commit=False)
            return
        if self.mode is Mode.RENAMING:
            if symbol in (key.ENTER, key.NUM_ENTER):
                self._finish_rename(commit=True)
            elif symbol == key.ESCAPE:
                self._finish_rename(commit=False)
            return
        if self.mode is Mode.SEARCHING:
            if symbol in (key.ENTER, key.NUM_ENTER):
                part = self.picker.first_match()
                self._stop_search()
                if part is not None:
                    self._start_placing(part)
            elif symbol == key.ESCAPE:
                self._stop_search(clear=True)
            return
        if symbol == key.T and modifiers & key.MOD_CTRL and self.mode in (Mode.IDLE, Mode.MENU):
            self._toggle_waves()
            return
        if symbol == key.E and modifiers & key.MOD_CTRL:
            self._toggle_sv_panel()
            return
        if symbol == key.F and modifiers & key.MOD_CTRL:
            if self.inside:
                self._leave_inside(everything=True)
            elif self.mode is not Mode.IDLE:
                self._cancel()
            self._start_search()
            return
        if self.inside:
            self._inside_key(symbol, modifiers)
            return
        if symbol in (key.LCTRL, key.RCTRL, key.LSHIFT, key.RSHIFT):
            self._follow_cursor()  # (sub)snap whatever is on the cursor right away
        elif self.mode is Mode.EDITING_WIRE and symbol in (key.ENTER, key.NUM_ENTER):
            self._finish_wire_edit(commit=True)
        elif (
            self.mode is Mode.EDITING_WIRE
            and symbol in (key.DELETE, key.BACKSPACE)
            and self.wire_edit.hover
            and self.wire_edit.hover[0] == "bend"
        ):
            self.wire_edit.remove(self.wire_edit.hover[1])  # delete the hovered bend
            self.refresh_wires([self.wire_edit.view])
        elif symbol == key.ESCAPE:
            if self.mode is Mode.IDLE:
                self.selection.clear()
            else:
                self._cancel()
        elif symbol in (key.DELETE, key.BACKSPACE) and self.mode is Mode.IDLE:
            self.delete_selection()
        elif symbol == key.A and modifiers & key.MOD_CTRL and self.mode is Mode.IDLE:
            self.selection.set(
                self.part_views.values(), self.wire_views.values(), self.box_views.values()
            )
        elif symbol == key.S and modifiers & key.MOD_CTRL and self.mode is Mode.IDLE:
            self._save_as()  # prefilled with the current name: Enter just saves
        elif symbol == key.O and modifiers & key.MOD_CTRL and self.mode is Mode.IDLE:
            self._open_dialog()
        elif symbol == key.N and modifiers & key.MOD_CTRL and self.mode is Mode.IDLE:
            self._unsaved_then(self._new)
        elif modifiers & key.MOD_CTRL and symbol in (key.Z, key.Y):
            if self.mode is not Mode.IDLE:
                self._cancel()  # mid-action: undo means "never mind", not "and the step before"
            elif symbol == key.Y or modifiers & key.MOD_SHIFT:
                self._redo()
            else:
                self._undo()
        elif (
            modifiers & key.MOD_CTRL
            and symbol in (key.C, key.X)
            and self.mode is Mode.IDLE
        ):
            if self.selection:
                self.clipboard = capture(
                    self, self.selection.parts, self.selection.wires, self.selection.boxes
                )
                if symbol == key.X:
                    self.delete_selection()
        elif (
            modifiers & key.MOD_CTRL
            and symbol == key.V
            and self.mode is Mode.IDLE
            and self.clipboard
        ):
            self._start_paste()
        elif modifiers & key.MOD_CTRL and symbol == key.D and self.mode is Mode.IDLE:
            self._duplicate()
        elif symbol == key.B and not modifiers & key.MOD_CTRL and self.mode is Mode.IDLE:
            self._wrap_selection()
        elif symbol == key.G and modifiers & key.MOD_CTRL and self.mode is Mode.IDLE:
            if modifiers & key.MOD_SHIFT:
                macro_ops.explode_views(self, list(self.selection.parts))
            else:
                macro_ops.start_make(self)
        elif symbol == key.BACKSPACE and self.mode is Mode.WIRING:
            self._pop_bend_or_cancel()
        elif symbol == key.TAB:
            self.pin_label_mode = (self.pin_label_mode + 1) % len(PIN_LABEL_MODES)
            self._update_pin_labels()
            self._notice(f"pin names: {PIN_LABEL_MODES[self.pin_label_mode]}")
        elif symbol == key.HOME:
            self._home(fit=bool(modifiers & key.MOD_CTRL))
        elif self.mode is Mode.IDLE:
            self._run_key(symbol, modifiers)

    def on_key_release(self, symbol, modifiers):
        if symbol in (key.LCTRL, key.RCTRL, key.LSHIFT, key.RSHIFT):
            self._follow_cursor()  # un-snap / back to the normal grid

    def on_text(self, text):
        if self._eat_text:
            quick = time.monotonic() - self._eat_text < 0.05
            self._eat_text = 0.0
            if quick:
                return
        if self._console_typing():
            self.console.type_text(text)
            return
        if self.mode is Mode.POPOVER:
            self.popover.type_text(text)
        elif self.mode is Mode.PROMPT:
            self.prompt.type_text(text)
        elif self.mode is Mode.EDITING_LABEL:
            self.edit.insert(text)
            self._update_edit()
        elif self.mode is Mode.RENAMING:
            self.picker.rename_text(text)
        elif self.mode is Mode.SEARCHING:
            self.picker.search_input(text)

    def on_text_motion(self, motion, select=False):
        if self._console_typing():
            self.console.motion(motion, select)
            return
        if self.mode is Mode.POPOVER:
            self.popover.motion(motion, select)
        elif self.mode is Mode.PROMPT:
            self.prompt.motion(motion, select)
        elif self.mode is Mode.EDITING_LABEL:
            self.edit.motion(motion, select)
            self._update_edit()
        elif self.mode is Mode.RENAMING:
            self.picker.rename_motion(motion, select)
        elif self.mode is Mode.SEARCHING:
            self.picker.search_motion(motion, select)

    # pyglet sends a motion with Shift held (Shift+Backspace too) here instead.
    def on_text_motion_select(self, motion):
        self.on_text_motion(motion, select=True)

    def _text_target(self) -> TextTarget | None:
        """The text field being typed in, if any (see text_field.py)."""
        if self._console_typing():
            return self.console.target()
        if self.mode is Mode.SEARCHING:
            return self.picker.search_target()
        if self.mode is Mode.RENAMING:
            return self.picker.rename_target()
        if self.mode is Mode.PROMPT:
            target = getattr(self.prompt, "target", None)  # (a sheet with no field has none)
            return target() if target is not None else None
        if self.mode is Mode.POPOVER:
            return self.popover.target()
        if self.mode is Mode.EDITING_LABEL:
            return self._label_target()
        return None

    # ---- the console (console.py) -------------------------------------------

    def _console_typing(self) -> bool:
        """Keys and text go to the console: it's open and nothing else is going on."""
        return self.console.open and self.mode is Mode.IDLE

    def console_box(self) -> BoxView | None:
        """The box console lines are for: the one box in the selection, else the box
        under the cursor, else None (the whole board). While the cursor is on the
        console or the picker, the box it was over last."""
        boxes = self.selection.boxes
        if len(boxes) == 1:
            return next(iter(boxes))
        x, y = self.mouse
        if self.mouse_in and not self.console.contains(x, y) and not self.picker.contains(x, y):
            self._console_box = self.box_at(*self.camera.screen_to_world(x, y))
        if self._console_box is not None and self._console_box.uid not in self.box_views:
            self._console_box = None  # (deleted since)
        return self._console_box

    def _update_console(self, dt: float) -> None:
        c = self.console
        at = (self.picker.width, self.width, BAR_H)
        if at != self._console_at:
            self._console_at = at
            c.layout(*at)
        if c.open:
            c.tick(dt)
            box = self.console_box()
            c.set_scope("board" if box is None else box.label or "box")

    def _console_enter(self) -> None:
        line = self.console.take()
        if not line.strip():
            return
        if self.inside:
            self.console.say("leave the macro you're looking inside first", "error")
            return
        run_line(Context(self, self.console_box(), self.console.say), line)

    # ---- helpers -----------------------------------------------------------

    def _open_menu(self, x: float, y: float, items: list[MenuItem]) -> None:
        self.menu.open(x, y, items, self.width, self.height)
        self.menu.hover(x, y)
        self.mode = Mode.MENU

    @staticmethod
    def _recolor_items(current: str | None, set_color) -> list[MenuItem]:
        """The palette, then Default (inherit a color: paint.py), for a wire or an IN/OUT part."""
        return [
            *(
                MenuItem(
                    name.capitalize(),
                    lambda c=name: set_color(c),
                    swatch=on,
                    checked=current == name,
                )
                for name, (_, on) in T.WIRE_COLORS.items()
            ),
            MenuItem(
                "Default",
                lambda: set_color(None),
                swatch=RAINBOW,
                checked=current is None,
            ),
        ]

    def _settings_items(self, views: list[PartView]) -> list[MenuItem]:
        """Menu rows for the settings and actions of the parts' type (PartType.settings,
        .actions): all of `views` are of that one kind, and every row acts on all of them.
        Where their values differ, a row says "mixed" and nothing is checked."""
        t = views[0].part.type
        items = []
        for k, s in t.settings.items():
            value = _common(v.part.props.get(k) for v in views)
            shown = MIXED if value is MIXED else s.show(value)
            title = f"{s.title(k)}: {shown}"
            if isinstance(s, Choice):
                items.append(
                    MenuItem(
                        title,
                        submenu=[
                            MenuItem(
                                s.show(c),
                                lambda k=k, c=c: self._set_setting(views, k, c),
                                checked=value is not MIXED
                                and value == c
                                and type(value) is type(c),
                            )
                            for c in s.values
                        ],
                    )
                )
            elif isinstance(s, Toggle):  # (a mixed one turns on)
                items.append(
                    MenuItem(
                        title,
                        lambda k=k, on=value is not True: self._set_setting(
                            views, k, on
                        ),
                        checked=value is True,
                    )
                )
            elif isinstance(s, Number):
                items.append(
                    MenuItem(
                        title + "...",
                        lambda k=k, s=s, value=value: self._open_popover(
                            views, k, s, value
                        ),
                    )
                )
            else:  # Text: typed into a prompt
                items.append(
                    MenuItem(
                        title + "...",
                        lambda k=k, s=s, value=value: self._setting_prompt(
                            views, k, s, value
                        ),
                    )
                )
        for name, a in t.actions.items():
            items.append(
                MenuItem(
                    a.title(name),
                    lambda name=name: self._run_action(views, name),
                    danger=a.danger,
                )
            )
        return items

    def _set_setting(self, views: list[PartView], key: str, value) -> bool:
        """One finished edit of a setting on all of `views` (see Circuit.set_setting).
        False (and the reason reported) if the value doesn't parse."""
        try:
            self.circuit.set_setting([v.part for v in views], key, value)
        except ValueError as e:
            self._report(str(e))
            return False
        Touched.parts.update(
            v.part.uid for v in views
        )  # (settings don't change colors: no repaint)
        parts = self._reshape([v.part for v in views])
        if parts and key in parts[0].type.redraw:
            for p in parts:
                self.part_views[p].redraw()
        return True

    def _reshape(self, parts: list[Part]) -> list[Part]:
        """After a settings edit: rebuild the parts whose pins it changed (a width, a
        SPLIT pattern), dropping wires that don't fit any more -- all part of the same
        undo step. Returns the parts as they are now (rebuilt ones are new handles)."""
        c = self.circuit
        redo = [p for p in parts if c.reshaped(p, p.props)]
        if not redo:
            return parts
        return self._rebuild(parts, redo)

    def _rebuild(self, parts: list[Part], redo: list[Part]) -> list[Part]:
        """Rebuild `redo` (some of `parts`) as their props say now, keeping the
        selection. Returns `parts` as they are now (rebuilt ones are new handles)."""
        c = self.circuit
        selected = {v.part.uid for v in self.selection.parts}
        self.selection.clear()
        views = reshape(self, redo)
        Touched.parts.update(p.uid for p in redo)
        self.selection.set(
            parts=[self.part_views[c.part_by_uid[u]] for u in sorted(selected) if u in c.part_by_uid]
        )
        log_edit.info("rebuilt %d part(s) with new pins", len(views))
        return [c.part_by_uid[p.uid] for p in parts]

    def _wire_width_prompt(self, tree: list[Wire]) -> None:
        """Type how many lanes a free-floating wire tree is (see free_tree)."""
        p = Prompt(
            self.hud,
            self.width,
            self.height,
            "Wire width" + (f" ({len(tree)} wires)" if len(tree) > 1 else ""),
            text=str(tree[0].width),
            max_len=2,
            hint=f"lanes, 1 to {MAX_WIDTH}   Enter: set   Esc: cancel",
        )

        def enter(p: Prompt) -> None:
            text = p.text.strip()
            if not text.isdigit() or not 1 <= int(text) <= MAX_WIDTH:
                self._report(f"{text!r}: a wire is 1 to {MAX_WIDTH} lanes wide")
                return
            self.selection.clear()
            views = set_wire_width(self, tree, int(text))
            self.selection.set(wires=views)
            self._close_prompt()

        self._open_prompt(p, enter)

    def _setting_prompt(self, views: list[PartView], key: str, s, value) -> None:
        """Type a Text setting's new value (mixed values start out empty)."""
        hint = (
            f"{s.hint}   Enter: set   Esc: cancel"
            if s.hint
            else "Enter: set   Esc: cancel"
        )
        p = Prompt(
            self.hud,
            self.width,
            self.height,
            s.title(key) + _count(views),
            text="" if value is MIXED else value,
            max_len=s.max_len,
            hint=hint,
        )

        def enter(p: Prompt) -> None:
            if self._set_setting(views, key, p.text):
                self._close_prompt()

        self._open_prompt(p, enter)

    # ---- the Number popover: a slider and a typed field ---------------------------
    # Dragging the slider changes the props live (applied once a frame, in update());
    # the part's changed() hook runs on release, unless the setting is live. Every
    # release and every Enter is one undo step. Esc takes back a drag in progress and
    # closes; a click outside closes (taking a typed, valid value first).

    def _open_popover(self, views: list[PartView], key: str, s: Number, value) -> None:
        self._cancel()
        hint = s.hint or f"{s.show(s.min)} to {s.show(s.max)}"
        self.popover = NumberPopover(
            self.hud,
            self.width,
            self.height,
            self.mouse,
            s.title(key) + _count(views),
            s,
            None if value is MIXED else value,
            hint,
        )
        self.pop_edit = _NumberEdit([v.part for v in views], key, s)
        self.mode = Mode.POPOVER

    def _popover_press(self, x: float, y: float, button: int) -> None:
        pop, e = self.popover, self.pop_edit
        if not pop.contains(x, y):
            self._close_popover(
                take_typed=True
            )  # a click outside: done (the click goes no further)
        elif button == mouse.LEFT and pop.on_slider(x, y):
            e.drag_old = [p.props.get(e.key) for p in e.parts]
            e.pending = pop.value_at(x)

    def _popover_drag(self, x: float) -> None:
        if self.pop_edit.drag_old is not None:
            self.pop_edit.pending = self.popover.value_at(
                x
            )  # applied in update(): once a frame

    def _popover_apply(self) -> None:
        """Write the slider's latest value (at most once a frame)."""
        e = self.pop_edit
        if e is not None and e.pending is not None:
            value, e.pending = e.pending, None
            self.circuit.set_setting(
                e.parts, e.key, value, notify=False
            )  # (a live setting notifies)
            self.popover.set_value(value)

    def _popover_release(self) -> None:
        e = self.pop_edit
        if e.drag_old is None:
            return
        self._popover_apply()
        if not e.setting.live:  # (a live one heard about every frame already)
            self.circuit.settings_changed(e.parts, e.key, e.drag_old)
        e.drag_old = None
        self._record_setting(e.parts)

    def _popover_enter(self) -> bool:
        """Set the typed value. False (the reason in the hint line) if it isn't one."""
        e, pop = self.pop_edit, self.popover
        try:
            value = e.setting.parse_text(pop.text)
            self.circuit.set_setting(e.parts, e.key, value)
        except ValueError as err:
            pop.set_hint(str(err), danger=True)
            return False
        pop.set_value(value)
        self._record_setting(e.parts)
        return True

    def _record_setting(self, parts: list[Part]) -> None:
        """One undo step for a settings edit, now (the popover isn't idle, so the
        after-event recording in dispatch_event doesn't do it)."""
        Touched.parts.update(
            p.uid for p in parts
        )  # (no repaint: settings don't change colors)
        parts[:] = self._reshape(parts)  # (the popover keeps editing these)
        self._record()

    def _close_popover(self, take_typed: bool = False) -> None:
        e, pop = self.pop_edit, self.popover
        if e.drag_old is not None:  # Esc mid-drag: take it back
            e.pending = None
            self.circuit.put_setting(e.parts, e.key, e.drag_old, notify=e.setting.live)
        elif take_typed and pop.text.strip() and pop.text != pop.shown_text:
            if not self._popover_enter():
                return  # not a number: stay open, the hint says why
        pop.delete()
        self.popover = self.pop_edit = None
        self.mode = Mode.IDLE

    def _run_action(self, views: list[PartView], name: str) -> None:
        """Run a part action; whatever props it changed become an undo step."""
        before = [copy.deepcopy(v.part.props) for v in views]
        self.circuit.run_action([v.part for v in views], name)
        Touched.parts.update(
            v.part.uid for v, was in zip(views, before) if v.part.props != was
        )
        for v, was in zip(views, before):  # (an action that changes how it's drawn)
            if any(was.get(k) != v.part.props.get(k) for k in v.part.type.redraw):
                v.redraw()
        # (one that changes its body, compact or back: a new body, same pins and wires)
        redo = [v.part for v in views if v.part.live and redrawn(v, v.part.props)]
        if redo:
            self._rebuild(redo, redo)

    @staticmethod
    def _set_part_color(view: PartView, color: str | None) -> None:
        if color is None:
            view.part.props.pop("color", None)
        else:
            view.part.props["color"] = color
        Touched.part(view.part.uid)

    def _close_menu(self) -> None:
        self.menu.close()
        self.mode = Mode.IDLE

    def _start_wire_edit(self, view: WireView) -> None:
        self.selection.discard(view)  # one glow at a time
        self.mode = Mode.EDITING_WIRE
        parents = {
            end: self.wire_views[e]
            for end, e in zip(("src", "dst"), view.wire.ends)
            if isinstance(e, Wire) and e is not view.wire
        }
        branches = [
            (self.wire_views[w], end)
            for w in self.circuit.attachments(view.wire)
            for end, e in zip(("src", "dst"), w.ends)
            if e is view.wire
        ]
        self.wire_edit = WireEditSession(
            view, self.camera, self.world, self.layers, parents, branches
        )
        self.wire_edit.set_hover(self._wire_edit_target(*self.mouse))

    def _wire_edit_target(self, x: float, y: float):
        return self.wire_edit.target_at(
            x, y, prefer_junction=self.keys[key.LALT] or self.keys[key.RALT]
        )

    def _wire_edit_press(
        self, x: float, y: float, wx: float, wy: float, button: int
    ) -> None:
        s = self.wire_edit
        target = self._wire_edit_target(x, y)
        if button == mouse.LEFT:
            if target and target[0] in ("bend", "junction"):
                s.begin_drag(target, wx, wy)
            elif target:  # "+" handle: new bend at the midpoint
                s.begin_drag(
                    ("bend", s.insert(target[1], s.add_handle_pos(target[1]))), wx, wy
                )
            elif hit := s.segment_at(wx, wy):  # on the wire itself: split right there
                s.begin_drag(("bend", s.insert(*hit)), wx, wy)
            else:
                self._finish_wire_edit(commit=True)  # click elsewhere finishes
        elif button == mouse.RIGHT:
            if target and target[0] == "bend":
                s.remove(target[1])
            elif target and target[0] == "junction":
                pass  # nothing to remove; don't end the edit over a near miss
            else:
                self._finish_wire_edit(commit=True)

    def _finish_wire_edit(self, commit: bool) -> None:
        if not commit:
            self.wire_edit.revert()
            self.refresh_wires([self.wire_edit.view])
        self.wire_edit.close()
        self.wire_edit = None
        self.set_mouse_cursor(None)
        self.mode = Mode.IDLE

    def _start_edit(self, view: PartView | BoxView) -> None:
        self.mode = Mode.EDITING_LABEL
        self.edit_view = view
        label = view.label if isinstance(view, BoxView) else view.part.label
        self.edit = LineEdit(label, LABEL_MAX)
        self.edit.select_all()  # typing replaces the old label
        self.caret = shapes.Rectangle(
            0, 0, 1, 1, color=T.CARET, batch=self.world.batch, group=self.layers.overlay
        )
        self.edit_sel = shapes.Rectangle(
            0, 0, 0, 1, color=T.SELECT, batch=self.world.batch, group=self.layers.overlay
        )
        self.edit_sel.opacity = round(255 * SELECTION_ALPHA)
        self.text_mouse.forget()
        pyglet.clock.schedule_interval(self._blink_caret, 0.5)
        self._update_edit()

    def _update_edit(self) -> None:
        """Show the in-progress text and put the caret where the next character goes."""
        name = self.edit_view.name
        name.set_text(self.edit.text)
        name.move_to(*self.edit_view.name_pos())
        h = name.cap_height * 1.6
        self.caret.position = (name.caret_x(self.edit.caret) - 0.6, name.y - h / 2)
        self.caret.width, self.caret.height = 1.2, h
        self.caret.visible = True  # restart the blink so the caret shows while typing
        sel = self.edit.selection
        self.edit_sel.visible = sel is not None
        if sel is not None:
            x0, x1 = name.caret_x(sel[0]), name.caret_x(sel[1])
            self.edit_sel.position = (x0, name.y - h / 2)
            self.edit_sel.width, self.edit_sel.height = x1 - x0, h

    def _label_target(self) -> TextTarget:
        """The label being typed, for the mouse and Ctrl+A / C / X / V. Screen points
        in, like every field; it's on the board, so they're worked out in world units."""
        name = self.edit_view.name

        def contains(x: float, y: float) -> bool:
            wx, wy = self.camera.screen_to_world(x, y)
            h = name.cap_height * 1.6
            left, right = name.caret_x(0), name.caret_x(len(self.edit.text))
            return left - h / 2 <= wx <= right + h / 2 and abs(wy - name.y) <= h / 2

        def index_at(x: float, y: float) -> int:
            wx, _ = self.camera.screen_to_world(x, y)
            advance = name.caret_x(1) - name.caret_x(0)  # (monospace)
            return round((wx - name.caret_x(0)) / advance)  # (LineEdit clamps it)

        return TextTarget(lambda: self.edit, contains, index_at, self._update_edit)

    def _blink_caret(self, dt: float) -> None:
        if self.caret is not None:
            self.caret.visible = not self.caret.visible

    def _finish_edit(self, commit: bool) -> None:
        view = self.edit_view
        if isinstance(view, BoxView):
            view.set_label(self.edit.text.strip() if commit else view.label)
            Touched.boxes.add(view.uid)
        else:
            if commit:
                view.part.label = self.edit.text.strip()
            view.refresh_name()  # shows the committed label, or reverts to the old one
            view.name.move_to(*view.name_pos())
        pyglet.clock.unschedule(self._blink_caret)
        self.caret.delete()
        self.edit_sel.delete()
        self.caret = self.edit_sel = None
        self.edit_view, self.edit = None, None
        self.mode = Mode.IDLE

    def _picker_press(self, hit, x: float, y: float) -> None:
        if hit == "toggle":
            self.picker.toggle()
        elif hit == "new":
            self._start_rename(self.library.new_collection(), fresh=True)
        elif hit == "refresh":
            self._refresh_library()
        elif hit == "search":
            self._start_search()
            self.text_mouse.forget()
            self.text_mouse.press(self.picker.search_target(), x, y, False)
        elif hit == "clear":
            self.picker.clear_search()
        elif isinstance(hit, Row) and hit.what in ("part", "section"):
            last_key, last_time = self.last_picker_click
            bounce = last_key == hit.key and time.monotonic() - last_time < DOUBLE_CLICK
            self.picker_row, self.press_at, self.picker_bounce = (
                hit,
                (x, y),
                bounce,
            )
            self.mode = (
                Mode.PICKER_PRESS
            )  # a click or a drag; the release / movement decides

    def _picker_menu(self, hit, x: float, y: float) -> None:
        lib = self.library

        def new_collection(index=None):
            self._start_rename(lib.new_collection(index), fresh=True)

        def move(part, dest):
            lib.move_part(part, dest)
            self.picker.refresh()

        def into_new_collection(part, index):
            c = lib.new_collection(index)
            lib.move_part(part, c)
            self._start_rename(c, fresh=True)

        if isinstance(hit, Row) and hit.what in ("section", "empty"):
            c = hit.collection
            any_open = any(x.open for x in lib.collections)
            items = [
                MenuItem("Rename...", lambda: self._start_rename(c)),
                MenuItem(
                    "New collection",
                    lambda: new_collection(lib.collections.index(c) + 1),
                ),
                MenuItem(
                    "Collapse all" if any_open else "Expand all",
                    lambda: self.picker.set_all_open(not any_open),
                ),
            ]
            items.append(
                MenuItem(
                    "Delete", lambda: self._delete_collection_dialog(c), danger=True
                )
            )
        elif isinstance(hit, Row) and hit.what == "part":
            p, at = (
                hit.part,
                (lib.collections.index(hit.collection) + 1 if hit.collection else None),
            )
            items = [
                MenuItem("Move to new collection", lambda: into_new_collection(p, at))
            ]
            if p.startswith(MACRO):
                items[:0] = [
                    MenuItem("Open", lambda: self._request_open(p.removeprefix(MACRO))),
                    MenuItem(
                        "Rename...",
                        lambda: self._rename_macro_dialog(p.removeprefix(MACRO)),
                    ),
                    *self._sv_items(p.removeprefix(MACRO)),
                ]
            if hit.collection is not None:
                items.append(MenuItem("Remove from collection", lambda: move(p, None)))
            if p.startswith(MACRO):  # part scripts (shipped or the user's own) never
                items.append(
                    MenuItem(
                        "Delete",
                        lambda: self._delete_macros_dialog([p.removeprefix(MACRO)]),
                        danger=True,
                    )
                )
        else:
            items = [MenuItem("New collection", new_collection)]
        if items:
            self._open_menu(x, y, items)

    # ---- deleting macros and collections -------------------------------------------
    # Delete moves macro files to the project's trash folder (see Project.trash_dir),
    # undoably; Shift held while clicking Delete removes them for good. Part scripts
    # can't be deleted from here: a collection's are orphaned, whatever else goes.

    def _shift(self) -> bool:
        return self.keys[key.LSHIFT] or self.keys[key.RSHIFT]

    def _delete_macros_dialog(self, names: list[str]) -> None:
        forever = self._shift()
        what = self._title(names[0]) if len(names) == 1 else f"{len(names)} macros"
        self._confirm_delete(
            f"Delete {what}{' permanently' if forever else ''}?",
            [self._usage(names), _where_to(forever)],
            lambda: self._delete_macros(names, forever),
        )

    def _delete_collection_dialog(self, c) -> None:
        with_parts = self._shift()
        macros = [p.removeprefix(MACRO) for p in c.parts if p.startswith(MACRO)]
        others = len(c.parts) - len(macros)
        if with_parts and macros:
            lines = [
                f"Its {_n(len(macros), 'macro')} will be deleted too"
                + (
                    f"; its {_n(others, 'other part')} will be orphaned."
                    if others
                    else "."
                ),
                self._usage(macros),
                f"{'It goes' if len(macros) == 1 else 'They go'} to the trash folder.",
            ]
        elif c.parts:
            lines = [
                f"Its {_n(len(c.parts), 'part')} will be orphaned (become loose)."
                + (" Shift+Delete deletes its macros too." if macros else "")
            ]
        else:
            lines = ["It's empty."]
        self._confirm_delete(
            f"Delete collection {c.name}{' and its macros' if with_parts and macros else ''}?",
            lines,
            lambda: self._delete_collection(c, macros if with_parts else []),
        )

    def _confirm_delete(self, title: str, lines: list[str], then) -> None:
        def enter(p: Prompt) -> None:
            self._close_prompt()
            then()

        p = Prompt(
            self.hud,
            self.width,
            self.height,
            title,
            message="Are you sure? " + " ".join(line for line in lines if line),
            danger=True,
            hint="Enter: delete   Esc: cancel",
        )
        self._open_prompt(p, enter)

    def _usage(self, names: list[str]) -> str:
        """What else the macros `names` (ids) are in: other saved macros (at any depth)
        and the open board. "" if nothing."""
        gone = {n.casefold() for n in names}
        users = [
            self._title(outer)
            for outer in self.store.ids()
            if outer.casefold() not in gone
            and any(self.catalog.book.contains(outer, n) for n in names)
        ]
        they = "This macro is" if len(names) == 1 else "They are"
        out = []
        if users:
            out.append(
                f"{they} used in "
                f"{_n(len(users), 'other macro')}"
                + (f" ({', '.join(users)})" if len(users) <= 3 else "")
                + "; those lose their copies when next opened."
            )
        elif names:
            out.append(f"{they} not used in any other macro.")
        kinds = {MACRO + n for n in names}
        on_board = sum(d[0] in kinds for d in self.history.current.parts.values())
        if on_board and (self.doc is None or self.doc.casefold() not in gone):
            out.append(f"The open board has {_n(on_board, 'copy', 'copies')}.")
        return " ".join(out)

    def _delete_macros(self, names: list[str], forever: bool) -> bool:
        """Trash (or with `forever`, delete) those macros' files: one undo step,
        together with whatever the library went through since the last one."""
        trash = None if forever else self.project.trash_dir
        trashed = []
        titles = {name: self._title(name) for name in names}  # (before the files go)
        for name in names:
            try:
                where = self.store.remove(name, trash)
            except OSError as e:
                self._report(f"couldn't delete {titles[name]}: {e}")
                continue
            trashed.append([name, str(where)])
            log_files.info(
                "deleted %s [%s]%s", titles[name], name, "" if forever else f" (to the trash: {where})"
            )
        done = [name for name, _ in trashed]
        self._forget_doc(done)
        self.catalog.book.forget()
        self._sync_library(None if forever else trashed)
        if done and len(done) == len(names):
            what = titles[done[0]] if len(done) == 1 else _n(len(done), "macro")
            self._notice(
                f"deleted {what}"
                if forever
                else f"moved {what} to the trash (Ctrl+Z puts it back)"
            )
        return len(done) == len(names)

    def _forget_doc(self, names: list[str]) -> None:
        """If the open board's file is one of these (just deleted), it stays up as an
        unsaved untitled board (Ctrl+S brings it back)."""
        if self.doc is not None and self.doc.casefold() in {
            n.casefold() for n in names
        }:
            self.doc, self.saved_state = None, -1
            self.project.remember_open(None)

    def _delete_collection(self, c, macros: list[str]) -> None:
        self.library.delete_collection(c)  # orphans what's in it...
        if macros:
            self._delete_macros(macros, forever=False)  # ...then the macros go away
        else:
            self.picker.refresh()  # (the undo step is recorded after the key press)

    # ---- undo / redo: the board's and the library's, as one timeline ------------------
    # Each keeps its own steps; their stamps (document.STAMPS) say which came last.

    def _undo(self) -> None:
        board = self.history.undo_stack[-1][2] if self.history.undo_stack else 0
        lib = self.lib_history.undo_stack
        if lib and lib[-1].stamp > board:
            log_edit.info("undo (library)")
            self._apply_library(self.lib_history.undo(), undo=True)
        else:
            change = self.history.undo()
            if change is not None:
                log_edit.info("undo: %s", describe(change))
            self._apply(change)

    def _redo(self) -> None:
        board = self.history.redo_stack[-1][2] if self.history.redo_stack else None
        lib = self.lib_history.redo_stack
        if lib and (board is None or lib[-1].stamp < board):
            log_edit.info("redo (library)")
            self._apply_library(self.lib_history.redo(), undo=False)
        else:
            change = self.history.redo()
            if change is not None:
                log_edit.info("redo: %s", describe(change))
            self._apply(change)

    def _library_checkpoint(self) -> None:
        """Record what the user did to the library since the last step, if anything."""
        if self.lib_history.record(self.library.to_dict()):
            self.history.redo_stack.clear()  # (see _record_touched)

    def _apply_library(self, step: Step, undo: bool) -> None:
        """Take the library back to before `step` (or forward to after it), trashed
        macro files included."""
        moved = []
        for entry in step.trashed:
            name, where = entry
            try:
                if undo:
                    self.store.put_back(name, Path(where))
                    title = self._title(name)
                else:
                    title = self._title(name)
                    entry[1] = str(self.store.remove(name, self.project.trash_dir))
                    self._forget_doc([name])
            except OSError as e:
                self._report(f"couldn't {'put back' if undo else 'delete'} {name}: {e}")
                continue
            moved.append(title)
        renamed = self._retitle(
            [(id, old if undo else new) for id, old, new in step.retitled]
        )
        self.catalog.book.forget()
        if renamed:
            self._rebuild_macros(renamed)
        self.library.restore(
            step.before if undo else step.after, self._library_entries()
        )
        self.lib_history.rebase(self.library.to_dict())
        self.picker.refresh()
        self._save_library()
        if moved:
            what = moved[0] if len(moved) == 1 else _n(len(moved), "macro")
            self._notice(
                f"put {what} back" if undo else f"moved {what} to the trash again"
            )
        elif renamed:
            self._notice(
                f"renamed it back to {self._title(renamed[0])}"
                if undo
                else f"renamed it to {self._title(renamed[0])}"
            )

    # ---- renaming macros ----------------------------------------------------------
    # Only the title in the macro's file changes (see storage.py): nothing that uses
    # it needs rewriting. Undoable, as a library step.

    def _rename_macro_dialog(self, id: str) -> None:
        old = self._title(id)
        p = Prompt(
            self.hud,
            self.width,
            self.height,
            f"Rename {old}",
            text=old,
            max_len=NAME_MAX,
            hint="Enter: rename   Esc: cancel",
        )

        def enter(p: Prompt) -> None:
            try:
                title = check_name(p.text)
            except ValueError as e:
                p.set_hint(str(e), danger=True)
                return
            if self._title_taken(p, id, title):
                return
            self._close_prompt()
            self._rename_macro(id, title)

        self._open_prompt(p, enter)

    # ---- SystemVerilog export (see sv_export.py, export_sv.py) -------------------------

    def _sv_items(self, id: str) -> list[MenuItem]:
        """Menu rows for exporting macro `id` to SystemVerilog."""
        return [
            MenuItem("Export SystemVerilog...", lambda: self._export_sv_dialog(id)),
            MenuItem("Copy SystemVerilog", lambda: self._copy_sv(id)),
        ]

    def _sv_saved(self, id: str | None, then) -> None:
        """Call then(id) with a macro that's on disk as it is on screen: the open
        board's unsaved changes are saved (or discarded) first, an untitled board is
        named and saved. The export reads the saved file, like `pijl export-sv`."""
        if id is None or (self.doc is not None and id.casefold() == self.doc.casefold()):
            if self.doc is None and not self.dirty:
                self._notice("nothing to export yet: build something and save it (Ctrl+S)")
                return

            def go() -> None:
                if self.doc is None:
                    self._notice("export cancelled: the board was never saved")
                    return
                then(self.doc)

            self._unsaved_then(go)
            return
        then(id)

    def _make_sv(self, id: str) -> sv_export.Export | None:
        try:
            return sv_export.make(self.project.path, id)
        except Exception as e:  # a broken macro file, a part the engine can't load...
            log_ui.exception("export-sv %s", id)
            self._report(f"can't export {self._title(id)}: {type(e).__name__}: {e}")
            return None

    def _export_sv_dialog(self, id: str | None = None) -> None:
        """Ask where to write macro `id` (default: the open board) as SystemVerilog."""
        self._sv_saved(id, self._export_sv_prompt)

    def _export_sv_prompt(self, id: str) -> None:
        ex = self._make_sv(id)
        if ex is None:
            return
        where = f"{self.project.name}/{sv_export.EXPORTS}/"
        message = f"{ex.summary}\ninto {where} (or type a full path)"
        p = Prompt(
            self.hud,
            self.width,
            self.height,
            f"Export {self._title(id)} to SystemVerilog",
            text=sv_export.default_name(ex),
            max_len=200,
            message=message,
            warning=ex.warning,
            hint="Enter: export   Esc: cancel",
        )

        def enter(p: Prompt) -> None:
            try:
                path = sv_export.target(self.project.path, p.text)
                path.parent.mkdir(parents=True, exist_ok=True)
                from ..export_sv import write_sv

                write_sv(path, ex.text)
            except (OSError, ValueError) as e:
                p.set_hint(str(e), danger=True)
                return
            self._close_prompt()
            self._notice(
                f"exported {self._title(id)} to {sv_export.shown(self.project.path, path)}"
                f" ({ex.summary.split(',')[0]})"
            )

        self._open_prompt(p, enter)

    # ---- the SystemVerilog preview (see sv_panel.py) -----------------------------------

    # ---- macro collapsing (see sim/collapse.py) ----------------------------------------

    def _set_collapse(self, on: bool) -> None:
        """Turn Macro collapsing on or off: kept in the preferences (the same setting as
        the launcher's settings page) and applied now, by building the board again in a
        circuit that does it. (PIJL_ENGINE, if set, still wins at the next start.)"""
        value = "macros" if on else "off"
        engine_config.set_default(_replace(self.circuit.config, collapse=value))
        try:
            values, _ = user_prefs.load()
            values["engine.collapse"] = value
            user_prefs.save(values)
        except OSError as e:
            self._report(f"couldn't save the setting: {e}")
        self._rebuild_circuit()
        if not on:
            self._notice("macro collapsing off: every macro runs its own gates")
            return
        n = sum(1 for p in self.circuit.parts if isinstance(p.type, CollapsedMacro))
        self._notice(
            f"macro collapsing on: {n} macro{'' if n == 1 else 's'} on this board run as one"
            " lookup table each (the rest have state, a clock or too many inputs)"
        )

    def _rebuild_circuit(self) -> None:
        """Build what's on the board again in a fresh circuit with the current engine
        settings. The board (the snapshot), its undo history and the view stay."""
        snap = capture(self)
        self._cancel()
        self._leave_inside(everything=True)
        self.selection.clear()
        self.tiling = None
        restore(self, EMPTY)
        self.circuit = Circuit(self.catalog, settle_ticks=self.settle_ticks)
        self.wire_index.clear()
        self.part_index.clear()
        self.wire_table = WireTable(self.world, self.layers, self.wire_index)
        self.part_table = PartTable(self.world, self.layers, self.text, self.part_index)
        self.hover_view = None
        restore(self, snap)
        Touched.take()  # (nothing changed: the same board, built again)
        paint(self)

    def _toggle_sv_panel(self) -> None:
        if self.sv_panel is not None:
            self.sv_panel.delete()
            self.sv_panel = self._sv_board = self._sv_export = None
            return
        self.sv_panel = SVPanel(self.hud, self.width, self.height, BAR_H, self._pixel_ratio())
        self._sv_board, self._sv_due = None, 0.0  # (export right away)

    def _update_sv_panel(self) -> None:
        """Once a frame: re-export the board a moment after it last changed (each edit
        makes a new history.current), and highlight the selected parts' lines."""
        panel = self.sv_panel
        if panel is None or self.history is None:
            return
        # (history.current is updated in place: a step is told by the history's state)
        board = (id(self.history), self.history.state, self.doc)
        now = time.perf_counter()
        if board != self._sv_board:
            if self._sv_board is not None and self._sv_due == 0.0:
                self._sv_due = now + SV_PREVIEW_WAIT  # (wait for the edits to settle)
            if now >= self._sv_due:
                self._sv_board, self._sv_due = board, 0.0
                self._sv_refresh(self.history.current)
        if self._sv_export is not None:
            name = self.doc or "untitled"
            sel = {v.part.uid for v in self.selection.parts}
            panel.highlight({i for i, (m, uid) in self._sv_export.origins.items()
                             if m == name and uid in sel})

    def _sv_refresh(self, board) -> None:
        try:
            ex = sv_export.live(self.catalog, board, self.doc, self.doc_title)
        except Exception as e:  # (a part whose kind is gone, a broken macro...)
            log_ui.debug("sv preview", exc_info=True)
            self._sv_export = None
            self.sv_panel.set_text(f"{type(e).__name__}: {e}", "can't export this board", bad=True)
            return
        self._sv_export = ex
        summary = ex.summary + (f"  ({len(ex.unmapped)} unmapped)" if ex.unmapped else "")
        self.sv_panel.set_text(ex.text, summary, bad=False)

    def _sv_click(self, sy: float) -> None:
        """A click on a line of the preview selects the part it came from."""
        line = self.sv_panel.line_at(sy)
        ex = self._sv_export
        if line is None or ex is None or line not in ex.origins:
            return
        name, uid = ex.origins[line]
        if name != (self.doc or "untitled"):
            return  # (a sub-macro's module: its parts aren't on this board)
        view = next((v for p, v in self.part_views.items() if p.uid == uid), None)
        if view is not None:
            self.selection.set(parts=[view])

    def _copy_sv(self, id: str | None = None) -> None:
        """Put macro `id`'s SystemVerilog on the clipboard."""

        def copy(id: str) -> None:
            ex = self._make_sv(id)
            if ex is None:
                return
            self.set_clipboard_text(ex.text)
            self._notice(f"copied {self._title(id)} as SystemVerilog ({ex.summary.split(',')[0]})")

        self._sv_saved(id, copy)

    def _title_taken(self, p: Prompt, id: str, title: str) -> bool:
        """Is `title` another macro's than `id`'s? (Says so in the prompt if it is.)"""
        taken = self.store.find(title)
        if taken is not None and taken != id:
            p.set_hint(f"{self._title(taken)} already exists", danger=True)
            return True
        return False

    def _rename_macro(self, id: str, title: str) -> None:
        """Give macro `id` the (free, checked) title `title`, as an undo step."""
        old = self._title(id)
        if title == old:
            return
        if self._retitle([(id, title)]):
            self.catalog.book.forget()
            self._rebuild_macros([id])
            self.library.sync(self._library_entries())
            self.lib_history.record(self.library.to_dict(), retitled=[(id, old, title)])
            self.history.redo_stack.clear()  # (see _record_touched)
            self.picker.refresh()
            log_files.info("renamed %s to %s [%s]", old, title, id)
            self._notice(f"renamed {old} to {title}")

    def _retitle(self, titles: list[tuple[str, str]]) -> list[str]:
        """Give macros (id, title) those titles. Returns the ids that took it; the others
        are reported (can't write the file, or the title is someone else's by now)."""
        done = []
        for id, title in titles:
            taken = self.store.find(title)
            if taken is not None and taken != id:
                self._report(
                    f"can't rename {self._title(id)} to {title}: that's taken now"
                )
                continue
            try:
                self.store.retitle(id, title)
            except (OSError, FormatError) as e:
                self._report(f"couldn't rename {self._title(id)}: {e}")
                continue
            done.append(id)
        return done

    def _rebuild_macros(self, ids: list[str]) -> None:
        """Build the board's copies of these macros again, from their definitions now:
        a new title is drawn on them, and a longer one widens them. The board itself
        (the snapshot) doesn't change, so neither does its undo history."""
        kinds = {MACRO + id for id in ids}
        snap = capture(self)
        uids = [uid for uid, d in snap.parts.items() if d[0] in kinds]
        if not uids:
            return
        self._cancel()
        self.selection.clear()
        self.tiling = None
        # (no wires in `without`: only the parts' are looked at, and those all go)
        without = Snapshot(
            {u: d for u, d in snap.parts.items() if u not in set(uids)}, {}
        )
        restore(self, without, only=(uids, ()))  # (their wires go with them...)
        restore(self, snap, only=(uids, snap.wires.keys()))  # (...and come back)
        Touched.take()
        paint(self)

    def _start_rename(self, c, fresh: bool = False) -> None:
        self.picker.start_rename(c, fresh)
        self.mode = Mode.RENAMING

    def _finish_rename(self, commit: bool) -> None:
        self.picker.finish_rename(commit)
        self.mode = Mode.IDLE

    def _start_search(self) -> None:
        self.picker.start_search()
        self.mode = Mode.SEARCHING

    def _stop_search(self, clear: bool = False) -> None:
        self.picker.stop_search(clear)
        self.mode = Mode.IDLE

    def _warp(self, sx: float, sy: float) -> None:
        """Move the cursor to screen point (sx, sy), in window px (the OS wants physical px)."""
        r = self._pixel_ratio()
        self.set_mouse_position(round(sx * r), round(sy * r))
        self.mouse = (sx, sy)  # (before the OS's motion event arrives)

    def _pixel_ratio(self) -> float:
        fb_w, _ = self.get_framebuffer_size()
        return fb_w / self.width if self.width else 1.0

    def _start_placing(self, kind: str, count: int = 1, gap: int | None = None) -> None:
        """Put `kind` on the cursor; `count` of them in a column, `gap` grid cells apart
        (default: Ctrl+D's, the part's own height)."""
        if self._unplaceable(kind):
            self._notice(
                f"{self._entry_title(kind)} can't go in here: it contains {self.doc_title}"
                if kind != MACRO + self.doc
                else "a macro can't contain itself"
            )
            return
        try:
            self.catalog.get(kind)
        except KeyError as e:
            self._report(
                f"can't place {self._entry_title(kind)}: {e.args[0] if e.args else e}"
            )
            return
        self._carry(
            [self.add_part(kind, 0, 0, live=False)],
            [],
            again=lambda: self._start_placing(kind),
        )
        self.placing_kind = kind
        # A Ctrl+D block in the making: one column, the carried part its top cell. Its
        # unit is captured when it's placed (see _commit_placing).
        self.column = Tiling(None, list(self.placing_views), [])
        self.column.last = DOWN
        if gap is not None:
            self.column.gap[DOWN] = gap
        self._stack(count - 1)

    def _stack(self, n: int) -> None:
        """Add `n` more of the carried part to the bottom of its column."""
        t = self.column
        if t is None or n <= 0:
            return
        self._end_move()  # (lifted views keep their old coordinates: put them down first)
        top = t.cells[(0, 0)].parts[0]
        for _ in range(n):
            at = t.offset(0, t.rows)
            view = self.add_part(
                self.placing_kind, top.x + at[0], top.y + at[1], live=False
            )
            view.set_ghost(True)
            t.cells[(0, t.rows)] = Cell([view], [], at)
            t.rows += 1
        self._lift_column()

    def _space_column(self, scroll_y: float) -> None:
        t = self.column
        if not t.adjust(DOWN, 1 if scroll_y > 0 else -1):
            return
        self._end_move()
        t.layout()  # (ghost parts only: no wires to re-attach)
        self._lift_column()

    def _lift_column(self) -> None:
        """Pick the column back up where it was put down: its top part keeps its grab,
        so it stays under the cursor and the column hangs below it."""
        views = self.column.all_parts()
        self.drag_origin = (views[0].x, views[0].y)
        self._begin_move(views, [])
        self.placing_views = views
        self._follow_cursor()

    def _start_paste(self) -> None:
        views, wires = instantiate(self, self.clipboard, live=False)
        paint(
            self, {v.part.uid for v in views}, {w.wire.uid for w in wires}
        )  # ghosts show their colors too
        self._carry(views, wires, again=self._start_paste, boxes=instantiate_boxes(self, self.clipboard))
        self.placing_kind = None
        self.column = None

    def _selection_signature(self):
        """What the selection is and where it sits: a Ctrl+D block keeps growing only
        while this is unchanged since its last step."""
        parts = sorted(self.selection.parts, key=lambda v: v.row)
        t = self.part_table
        rows = np.fromiter((v.row for v in parts), np.intp, len(parts))
        return (
            tuple(parts),
            t.xy[rows].tobytes(),
            t.ints[rows].tobytes(),
            frozenset(self.selection.wires),
        )

    def _tiling_active(self) -> bool:
        return (
            self.tiling is not None
            and self.tiling.signature == self._selection_signature()
        )

    def _duplicate(self) -> None:
        if not (self.selection.parts or self.selection.wires):
            return
        if not self._tiling_active():
            unit = sorted(self.selection.parts, key=lambda v: v.part.uid)
            snap = capture(self, unit, self.selection.wires)
            by_uid = self.circuit.wire_by_uid
            wires = [self.wire_views[by_uid[uid]] for uid in sorted(snap.wires)]
            self.tiling = Tiling(snap, unit, wires)
        t = self.tiling
        t.grow(t.next_axis(), self._tile_cells)
        t.adjusting = (
            False  # this press is its own undo step (committed by dispatch_event)
        )
        # The new cells were made in place and the old ones haven't moved: no layout.
        self.selection.set(t.all_parts(), t.all_wires())
        t.signature = self._selection_signature()

    def _tile_cells(self, offsets: list[Point]) -> list[Cell]:
        """Copies of the Ctrl+D unit at these offsets, made in one batch."""
        unit = self.tiling.unit
        clip, stride = tiled(unit, offsets)
        parts, wires = instantiate_keyed(self, clip)
        return [
            Cell(
                [parts[k * stride + uid] for uid in unit.parts],
                [wires[k * stride + uid] for uid in sorted(unit.wires)],
                at,
            )
            for k, at in enumerate(offsets)
        ]

    def _space_tiling(self, scroll_y: float) -> None:
        t = self.tiling
        if t.last is None:
            return
        shift = self.keys[key.LSHIFT] or self.keys[key.RSHIFT]
        axis = t.last if not shift else (DOWN if t.last == RIGHT else RIGHT)
        if not t.adjust(axis, 1 if scroll_y > 0 else -1):
            return
        self._place_tiling()
        if t.adjusting:
            self._record(amend=True)  # a run of Ctrl+scroll notches undoes as one step
        else:
            t.adjusting = self._record()

    def _place_tiling(self) -> None:
        t = self.tiling
        wires = t.layout()
        self.refresh_wires(
            [*self.wires_touching({v.part for v in t.all_parts()}), *wires]
        )
        self.selection.set(t.all_parts(), t.all_wires())
        t.signature = self._selection_signature()

    def _carry(
        self, views: list[PartView], wires: list[WireView], again, boxes: list[BoxView] = ()
    ) -> None:
        """Attach new (ghost) parts + wires (+ boxes) to the cursor, centered on it, until a click."""
        self.selection.clear()
        for v in views:
            v.set_ghost(True)
        for w in wires:
            w.set_ghost(True)
        for b in boxes:
            b.set_ghost(True)
        pts = [p for w in wires for p in w.points]
        xs = [x for v in views for x in (v.x, v.x + v.w)] + [p[0] for p in pts]
        ys = [y for v in views for y in (v.y, v.y + v.h)] + [p[1] for p in pts]
        xs += [x for b in boxes for x in b.rect[::2]]
        ys += [y for b in boxes for y in b.rect[1::2]]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        # The first part is the anchor (wires alone: the first wire's start): Ctrl snaps
        # *its* origin, so a pasted layout that was on the grid lands on the grid again.
        if views:
            ax, ay = views[0].x, views[0].y
        else:
            ax, ay = wires[0].points[0] if wires else (boxes[0].x, boxes[0].y)
        self.grab = (ax - (x0 + x1) / 2, ay - (y0 + y1) / 2)
        self.drag_origin = (ax, ay)
        self._begin_move(views, wires, boxes)
        self.placing_views, self.placing_wires, self.place_again = views, wires, again
        self.placing_boxes = list(boxes)
        self.mode = Mode.PLACING_PART
        self._follow_cursor()

    def _commit_placing(self, again: bool) -> None:
        self._end_move()
        views, wires, place_again = (
            self.placing_views,
            self.placing_wires,
            self.place_again,
        )
        for v in views:
            v.set_ghost(False)
            self.circuit.open_part(v.part)
        for w in wires:
            w.set_ghost(False)
        boxes, self.placing_boxes = self.placing_boxes, []
        for b in boxes:
            b.set_ghost(False)
        self.placing_views, self.placing_wires, self.place_again = [], [], None
        kind, column = self.placing_kind, self.column
        self.placing_kind, self.column = None, None
        self.mode = Mode.IDLE
        if again and column is not None:
            self._start_placing(kind, column.rows, column.gap[DOWN])
        elif again:
            place_again()
        elif wires or boxes or len(views) > 1:
            self.selection.set(
                views, wires, boxes
            )  # a paste stays selected, ready to move/delete
            if column is not None:
                # A placed column is a Ctrl+D block: Ctrl+scroll keeps spacing it, Ctrl+D
                # doubles it to the right. Its cells kept their offsets from the top one.
                column.unit = capture(self, column.cells[(0, 0)].parts)
                self.tiling = column
                column.signature = self._selection_signature()

    def _apply(self, change: Change | None) -> None:
        """Show the board after an undo/redo step (history.current), which changed `change`."""
        if change is None:
            return
        self.selection.clear()
        restore(self, self.history.current, change_uids(change))
        # parts at the ends of wires that came or went: their pins' colors may change
        # (wires that only moved, change[1][2], went nowhere: their colors stay)
        for uid in _pin_part_uids((d,) for side in change[1][:2] for d in side.values()):
            Touched.part(uid)

    def _begin_group_drag(self, grabbed: PartView | BoxView) -> None:
        """Start moving the selection, or just `grabbed` if it isn't part of it (a box:
        with what's in it)."""
        if grabbed not in self.selection:
            if isinstance(grabbed, BoxView):
                self._select_box(grabbed)
            else:
                self.selection.set(parts=[grabbed])
        group = self.selection.parts
        self.drag_origin = (grabbed.x, grabbed.y)
        # Wires with BOTH ends in the group move rigidly with it, bends included.
        # Wires with one end outside keep their bends; only that end follows.
        # (Selected wires on no part at all go along too.)
        wires = set(internal_wires(self, group))
        wires.update(v for v in self.selection.wires if all(e is v.wire for e in v.wire.ends))
        self._begin_move(list(group), sorted(wires, key=lambda v: v.wire.uid), list(self.selection.boxes))
        self.box_press = None
        self.mode = Mode.DRAGGING_PART

    def _begin_move(
        self, views: list[PartView], wires: list[WireView], boxes: list[BoxView] = ()
    ) -> None:
        """Start moving `views` and the `wires` running inside the group. They're *lifted*
        (see canvas.py): until _end_move they're drawn shifted by the canvas's offset and
        keep their old coordinates, so a mouse move costs one offset change -- plus
        re-shaping the few wires stretched between the group and the rest of the board."""
        self.drag_group, self.drag_wires = list(views), list(wires)
        self.drag_boxes = list(boxes)
        self.drag_delta = (0.0, 0.0)
        lift(views, wires, True)
        for box in self.drag_boxes:
            box.set_lifted(True)
        c, parts, inside = (
            self.circuit,
            {v.part for v in views},
            {w.wire for w in wires},
        )
        # Stretched: an end on the group's pins or on one of its wires, the other end outside.
        # The ends on the group move along with it (junction ends too: their wire moves rigidly).
        stretched = {w for part in parts for pin in part.pins for w in c.ends_on(pin)}
        stretched.update(w for i in inside for w in c.ends_on(i))
        stretched -= inside
        self.stretched = [
            (
                self.wire_views[w],
                self.wire_views[w].src,
                self.wire_views[w].dst,
                tuple(
                    e.part in parts if isinstance(e, Pin) else e in inside
                    for e in w.ends
                ),
            )
            for w in sorted(stretched, key=lambda w: w.uid)
        ]
        # ... and whatever hangs off those, re-attached as they change shape
        self.stretched_tail = [
            self.wire_views[w]
            for w in c.descendants(*stretched)
            if w not in stretched and w not in inside
        ]

    def _move_group(self) -> None:
        wx, wy = self.camera.screen_to_world(*self.mouse)
        # Snap the grabbed part's origin; everything else moves by the same delta, so
        # the group keeps its shape (and snapped layouts stay snapped).
        ox, oy = self.snapped(wx + self.grab[0], wy + self.grab[1])
        dx, dy = ox - self.drag_origin[0], oy - self.drag_origin[1]
        if (dx, dy) == self.drag_delta:
            return
        self.drag_delta = self.world.offset = (dx, dy)
        for view, (sx, sy), (tx, ty), (src_moves, dst_moves) in self.stretched:
            view.set_ends(
                (sx + dx, sy + dy) if src_moves else (sx, sy),
                (tx + dx, ty + dy) if dst_moves else (tx, ty),
            )
        for (
            view
        ) in self.stretched_tail:  # parents first; their pins are all outside the group
            w = view.wire
            view.set_ends(self.end_pos(w.src, view.src), self.end_pos(w.dst, view.dst))

    def _end_move(self) -> None:
        """Put the lifted group down where it was dragged to, for real."""
        dx, dy = self.drag_delta
        self.world.offset = (0.0, 0.0)
        # (lifted, they kept their coordinates: from where they were picked up)
        put_down(self.drag_group, self.drag_wires, dx, dy)
        for box in self.drag_boxes:
            box.set_lifted(False)
            if dx or dy:
                box.move_by(dx, dy)
                Touched.boxes.add(box.uid)
        self.drag_boxes = []
        # exact final attachment, as if it had been moved step by step
        live = [v for v, *_ in self.stretched if v.wire in self.wire_views]
        self.refresh_wires([*live, *self.drag_wires])
        self.drag_group, self.drag_wires, self.stretched, self.stretched_tail = (
            [],
            [],
            [],
            [],
        )
        self.drag_delta = (0.0, 0.0)

    def _update_box(self) -> None:
        sx, sy = self.mouse
        px, py = self.press_at
        if (
            self.box_shapes is None
            and abs(sx - px) + abs(sy - py) < T.DRAG_THRESHOLD_PX
        ):
            return  # not a drag yet; a plain click just leaves the selection cleared
        # Anchor in world space so panning/zooming mid-drag keeps the start corner in place.
        ax, ay = self.camera.world_to_screen(*self.box_start)
        x0, x1 = sorted((ax, sx))
        y0, y1 = sorted((ay, sy))
        if self.box_shapes is None:
            self.box_shapes = (
                shapes.Rectangle(
                    0,
                    0,
                    1,
                    1,
                    color=T.SELECT_BOX_FILL,
                    batch=self.overlay,
                    group=self.hud_box_group,
                ),
                shapes.Box(
                    0,
                    0,
                    1,
                    1,
                    thickness=1,
                    color=T.SELECT,
                    batch=self.overlay,
                    group=self.hud_box_group,
                ),
            )
        for shape in self.box_shapes:
            shape.position = (x0, y0)
            shape.width, shape.height = max(x1 - x0, 1), max(y1 - y0, 1)
        (wx0, wy0), (wx1, wy1) = (
            self.camera.screen_to_world(x0, y0),
            self.camera.screen_to_world(x1, y1),
        )
        base_parts, base_wires, base_boxes = self.box_base
        box = (wx0, wy0, wx1, wy1)
        self.selection.set(
            base_parts
            | {
                v
                for v in self.part_index.query(wx0, wy0, wx1, wy1)
                if v.intersects(wx0, wy0, wx1, wy1)
            },
            base_wires
            | {
                v
                for v in self.wire_index.query(wx0, wy0, wx1, wy1)
                if v.inside(wx0, wy0, wx1, wy1)
            },
            base_boxes | {b for b in self.box_views.values() if _within(b.rect, box)},
        )

    def _end_box(self) -> None:
        if self.box_shapes is not None:
            for shape in self.box_shapes:
                shape.delete()
            self.box_shapes = None
        self.box_click = None
        self.mode = Mode.IDLE

    def _update_resize(self) -> None:
        box, edges, rect = self.resizing
        box.set_rect(*resized(rect, edges, self.snapped(*self.camera.screen_to_world(*self.mouse))))

    def _update_drawn_box(self) -> None:
        """New box: the rectangle from where the drag started to the cursor."""
        box = self.resizing[0]
        (ax, ay), (bx, by) = self.draw_from, self.snapped(*self.camera.screen_to_world(*self.mouse))
        box.set_rect(min(ax, bx), min(ay, by), max(abs(bx - ax), 1.0), max(abs(by - ay), 1.0))

    def _end_resize(self) -> BoxView:
        box = self.resizing[0]
        Touched.boxes.add(box.uid)
        self.resizing, self.draw_from, self.mode = None, None, Mode.IDLE
        return box

    @property
    def snapping(self) -> bool:
        return self.keys[key.LCTRL] or self.keys[key.RCTRL]

    @property
    def grid_divisions(self) -> int:
        """1 = normal grid; Ctrl+Shift switches to the subgrid."""
        shift = self.keys[key.LSHIFT] or self.keys[key.RSHIFT]
        return T.SUBGRID_DIVISIONS if self.snapping and shift else 1

    @property
    def snap_step(self) -> float:
        """World units between snap points right now: grows as you zoom out, following
        the grid lines on screen (see grid.snap_step). 0 while not snapping."""
        if not self.snapping:
            return 0.0
        return snap_step(self.camera.zoom, self.grid_divisions)

    def snapped(self, wx: float, wy: float) -> Point:
        """Round to the nearest snap point (see snap_step) while Ctrl is held."""
        step = self.snap_step
        if not step:
            return wx, wy
        return round(wx / step) * step, round(wy / step) * step

    def _follow_cursor(self) -> None:
        """Keep whatever is attached to the cursor under the cursor (also after pan/zoom)."""
        if self.mode in (Mode.DRAGGING_PART, Mode.PLACING_PART):
            self._move_group()
        elif self.mode is Mode.BOX_SELECTING:
            self._update_box()
        elif self.mode is Mode.RESIZING_BOX:
            self._update_resize()
        elif self.mode is Mode.DRAWING_BOX and self.resizing:
            self._update_drawn_box()
        elif self.mode is Mode.WIRING:
            self._update_preview()
        elif self.mode is Mode.DRAGGING_END:
            self._carry_end()
        elif self.mode is Mode.EDITING_WIRE:
            if self.wire_edit.dragging is not None:
                self.wire_edit.drag_to(
                    *self.camera.screen_to_world(*self.mouse), self.snapped
                )
                self.refresh_wires([self.wire_edit.view])
            else:
                self.wire_edit.refresh()  # zoom changes handle sizes

    def _start_wiring(self, start: Pin | Wire | object, start_pos: Point) -> None:
        """`start`: a pin, a wire (a branch) or FREE (a wire from nothing)."""
        self.selection.clear()
        self.mode = Mode.WIRING
        self.wire_start, self.wire_start_pos = start, start_pos
        self.wire_bends = []
        self.preview = Polyline([], T.WIRE_PREVIEW, self.world, self.layers.overlay)
        self._update_preview()

    def _update_preview(self) -> None:
        wx, wy = self.camera.screen_to_world(*self.mouse)
        target = self.wire_target(wx, wy)
        valid = target is not None and self.can_wire_to(target[0])
        end = target[1] if valid else self.snapped(wx, wy)  # valid targets always win
        self.preview.set_points([self.wire_start_pos, *self.wire_bends, end])
        self.preview.color = T.WIRE_PREVIEW_SNAP if valid else T.WIRE_PREVIEW

    def _pop_bend_or_cancel(self) -> None:
        if self.wire_bends:
            self.wire_bends.pop()
            self._update_preview()
        else:
            self._cancel()

    def _end_wire_free(self) -> None:
        """Finish the wire being drawn at its last bend point, attached to nothing."""
        *bends, last = self.wire_bends
        start = self.wire_start
        color = self.wire_views[start].color if isinstance(start, Wire) else None
        start_pos = None if isinstance(start, Pin) else self.wire_start_pos
        self.connect(start, FREE, bends, start_pos, last, color=color)
        self._cancel()  # clears the preview; the wire now exists

    # ---- carrying a free wire end -------------------------------------------------

    def _unplug(self, view: WireView, side: str) -> None:
        """Free that end of the wire and pick it up (a click puts it down)."""
        w = view.wire
        was = getattr(w, side)
        self.circuit.detach(w, side)
        view = self._remake_wire_view(w)
        self._start_end_drag(view, side, click=True, was=was)

    def _start_end_drag(
        self, view: WireView, side: str, click: bool = False, was=None
    ) -> None:
        """Carry a free end of `view`'s wire. `click`: it's dropped by a click, not by
        letting go of the button; `was`: what it was just unplugged from (Esc puts it
        back there)."""
        self.selection.clear()
        self.mode = Mode.DRAGGING_END
        self.end_drag, self.end_target, self.end_drag_click = (view, side), None, click
        self.end_from = (view.src if side == "src" else view.dst, was)
        self.end_moved = click  # (a press must move a little first: a click selects)
        self.end_skip = {view.wire, *self.circuit.descendants(view.wire)}
        self.press_at = self.mouse
        self.preview = Polyline([], T.WIRE_PREVIEW_SNAP, self.world, self.layers.overlay)
        self._carry_end()

    def _carry_end(self) -> None:
        """Move the carried end to the cursor -- or onto what it would plug into there."""
        view, side = self.end_drag
        if not self.end_moved:
            px, py = self.press_at
            x, y = self.mouse
            if abs(x - px) + abs(y - py) < T.DRAG_THRESHOLD_PX:
                return
            self.end_moved = True
        wx, wy = self.camera.screen_to_world(*self.mouse)
        target = self.wire_target(wx, wy, self.end_skip)
        if target is not None and not self.can_rewire(view.wire, side, target[0]):
            target = None
        self.end_target = target
        p = target[1] if target else self.snapped(wx, wy)
        self._set_end(view, side, p)
        pts = view.points
        self.preview.set_points(
            (pts[:2] if side == "src" else pts[-2:]) if target else []
        )

    def _set_end(self, view: WireView, side: str, p: Point) -> None:
        if side == "src":
            view.set_ends(p, view.dst)
        else:
            view.set_ends(view.src, p)
        self.refresh_wires([view])  # (its branches follow)

    def _drop_end(self) -> None:
        """Put the carried end down: plugged into what it's over, else free right there."""
        (view, side), target = self.end_drag, self.end_target
        moved = self.end_moved
        other = view.wire.dst if side == "src" else view.wire.src
        under = self.wire_target(*self.camera.screen_to_world(*self.mouse), self.end_skip)
        self._stop_carrying()
        if target is not None:
            rewire(self, view, side, *target)
        elif under is not None and other is not view.wire and (
            why := self.width_clash(other, under[0])
        ):
            self._notice(why)  # (it's left free there: say why it didn't plug in)
        elif not moved:
            self.selection.set(wires=[view])  # just a click on it

    def _put_end_back(self) -> None:
        """Never mind: the carried end goes back where it was (onto what it was
        unplugged from, if it was)."""
        view, side = self.end_drag
        p, was = self.end_from
        self._set_end(view, side, p)
        if was is not None:
            self.circuit.attach(view.wire, side, was)
            self._remake_wire_view(view.wire)
        self._stop_carrying()

    def _stop_carrying(self) -> None:
        if self.preview is not None:
            self.preview.delete()
            self.preview = None
        self.end_drag = self.end_target = self.end_from = None
        self.end_skip = set()
        self.mode = Mode.IDLE

    def _cancel(self) -> None:
        """Abort whatever is in progress and return to IDLE."""
        if self.mode is Mode.MENU:
            self._close_menu()
        elif self.mode is Mode.EDITING_LABEL:
            self._finish_edit(commit=False)
        elif self.mode is Mode.EDITING_WIRE:
            self._finish_wire_edit(commit=False)
        elif self.mode is Mode.BOX_SELECTING:
            self._end_box()
        elif self.mode is Mode.PICKER_DRAG:
            self.picker.cancel_drag()
        elif self.mode is Mode.RENAMING:
            self._finish_rename(commit=False)
        elif self.mode is Mode.SEARCHING:
            self._stop_search()
        elif self.mode is Mode.PROMPT:
            self._close_prompt()
        elif self.mode is Mode.POPOVER:
            self._close_popover()
        elif self.mode is Mode.RESIZING_BOX:
            box, _, rect = self.resizing
            box.set_rect(*rect)  # never mind: back as it was
            self.resizing = None
        elif self.mode is Mode.DRAWING_BOX:
            if self.resizing:
                self.remove_boxes([self.resizing[0]])
            self.resizing = self.draw_from = None
            self.set_mouse_cursor(None)
        self.box_press = None
        self.pressed_wire = None
        self.picker_row = None
        if self.mode is Mode.DRAGGING_END:
            self._put_end_back()
        if self.mode in (Mode.DRAGGING_PART, Mode.PLACING_PART):
            self._end_move()  # a drag stays where it got to (a paste is removed next)
        if self.mode is Mode.PLACING_PART:
            for view in self.placing_views:
                self.remove_part(view)  # takes the ghost wires with it ...
            left = [w for w in self.placing_wires if self.wire_views.get(w.wire) is w]
            if left:
                self.remove_wires(left)  # ... but not the ones on no part
            self.remove_boxes(self.placing_boxes)
            self.placing_boxes = []
            self.placing_views, self.placing_wires, self.place_again = [], [], None
            self.placing_kind, self.column = None, None
        if self.preview is not None:
            self.preview.delete()
            self.preview = None
        self.mode = Mode.IDLE
        self.active = None
        self.wire_start = None
        self.wire_bends = []

    # ======================================================================
    # history: every finished edit is recorded, automatically
    # ======================================================================

    _EDIT_EVENTS = frozenset({"on_mouse_press", "on_mouse_release", "on_key_press"})

    def dispatch_event(self, event_type, *args):
        """After any click/release/key that leaves the editor idle, snapshot the board
        and record it if it changed. So every action -- including ones added later --
        is undoable without writing inverse operations, and no-ops (a click on
        empty space, a switch toggle) don't clutter the history.

        Only what views say they changed gets looked at (see _record)."""
        result = super().dispatch_event(event_type, *args)
        if (
            event_type in self._EDIT_EVENTS
            and self.history is not None
            and self.mode is Mode.IDLE
            and not self.inside  # (nothing there is the board's)
            and (Touched.parts or Touched.wires or Touched.moved or Touched.boxes)
        ):
            self._record()
        if event_type in self._EDIT_EVENTS and self.history is not None:
            if self.mode is Mode.IDLE:  # (not halfway through naming a collection)
                self._library_checkpoint()
            self._save_library()  # picker rearrangements are saved as they happen (no-op if unchanged)
        return result

    # ======================================================================
    # tick + draw
    # ======================================================================

    def update(self, dt: float) -> None:
        t_start = time.perf_counter()
        self.picker.update(dt)
        if self.prompt is not None:
            self.prompt.tick(dt)
        if self.popover is not None:
            self._popover_apply()  # the slider's latest value, once a frame
            self.popover.tick(dt)
        self._update_caption()
        self.status.x = self.picker.width + 8  # follows the panel sliding in / out
        self.bar.place(self.picker.width, self.width)
        self._update_console(dt)
        self._update_sv_panel()
        self._move_keys(dt)
        self._update_zoom_floor(self._board_bounds())
        t0 = time.perf_counter()
        if self.running:
            self.circuit.frame()
            self._run_ticks(SPEEDS[self.speed])
        self._show_run_state()
        sim = time.perf_counter() - t0
        while self.circuit.errors:
            self._report(self.circuit.errors.pop(0))
        # Every pin, lit body and wire at once (see sync.py): view by view was ~80 ms a
        # frame on a board of oscillators, where nearly everything changes every tick.
        if self.inside and not self.inside[0].inst.live:
            self._leave_inside(everything=True)  # (its instance is gone)
        self.view_sync(self.circuit, self.world, self.part_table)
        self._update_waves()
        self._update_bus_readout()
        self._draw_compact()
        self.probe.update(
            self.hover_view if self.pin_label_mode != PIN_LABELS_HIDDEN else None
        )
        self._tally(dt, sim, time.perf_counter() - t_start - sim)

    # ---- waveforms (Ctrl+T) ---------------------------------------------------------

    def _toggle_waves(self) -> None:
        if self.waves is not None:
            self.waves.delete()
            self.waves = None
            return
        self.waves = WavePanel(self.hud, self.picker.width, self._board_right(), BAR_H,
                               self.height, self._pixel_ratio())  # fmt: skip
        self._update_waves()

    def _wave_rows(self) -> list[WaveRow]:
        """The board's probes as rows, top to bottom (then left to right) as placed."""
        probes = [(v, p) for p, v in self.part_views.items() if p.kind == "PROBE" and p.live]
        probes.sort(key=lambda vp: (-vp[0].y, vp[0].x))
        rows = []
        for v, p in probes:
            st = p.state
            name = p.label or f"probe u{p.uid}"
            rows.append(WaveRow(name, p.layout.widths[0], st.get("ticks", []), st.get("values", []),
                            wave_color(p.props)))  # fmt: skip
        return rows

    def _update_waves(self) -> None:
        if self.waves is None:
            return
        self.waves.place(self.picker.width, self._board_right(), BAR_H, self.height)
        self.waves.update(self._wave_rows(), self.circuit.tick)

    def _wave_press(self, x, y, button) -> None:
        what = self.waves.hit(x, y)
        if button != mouse.LEFT:
            return
        if what == "close":
            self._toggle_waves()
        elif what == "live":
            self.waves.go_live()
        elif what == "clear":
            for p in self.part_views:
                if p.kind == "PROBE":
                    p.state["ticks"], p.state["values"] = [], []
            self._notice("waveforms cleared: recording from now")
        elif what == "vcd":
            self._save_vcd_dialog()
        elif what == "wave":
            self._wave_drag = True

    def _save_vcd_dialog(self) -> None:
        rows = [r for r in self._wave_rows() if r.ticks]
        if not rows:
            self._notice("no waveforms to save: put a PROBE (DEBUG) on a signal first")
            return
        board = self.doc_title or "untitled"
        p = Prompt(
            self.hud, self.width, self.height, "Save waveforms as VCD",
            text="waves.vcd", max_len=300,
            message=f"{len(rows)} signal{'s' if len(rows) != 1 else ''}, one tick = 1 ns\n"
                    f"into {self.project.name}/ (or type a full path)",
            hint="Enter: save   Esc: cancel",
        )  # fmt: skip

        def enter(p: Prompt) -> None:
            from pathlib import Path

            name = p.text.strip()
            if not name:
                p.set_hint("type a file name", danger=True)
                return
            path = Path(name).expanduser()
            if not path.is_absolute():
                path = Path(self.project.path) / path
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(vcd_text(rows, scope=str(board)))
            except OSError as e:
                p.set_hint(str(e), danger=True)
                return
            self._close_prompt()
            self._notice(f"saved {len(rows)} waveform{'s' if len(rows) != 1 else ''} to {path.name}")

        self._open_prompt(p, enter)

    # ---- running: pause, step, speed, breakpoints ---------------------------------

    def _run_ticks(self, n: int | None) -> int:
        """Step the circuit n ticks (None: as many as fit in MAX_SIM_MS), stopping at a
        breakpoint (Part.stop). Returns how many ran."""
        c = self.circuit
        deadline = time.perf_counter() + MAX_SIM_MS / 1000 if n is None else None
        done = 0
        while n is None or done < n:
            c.step()
            done += 1
            if c.stops:
                self._stop_at(c.stops)
                break
            if deadline is not None and time.perf_counter() > deadline:
                break
        return done

    def _stop_at(self, stops: list[str]) -> None:
        why = "; ".join(dict.fromkeys(stops))  # (each reason once)
        stops.clear()
        self.running = False
        self.stopped_by = why
        self._notice(f"stopped at tick {self.circuit.tick}: {why}   (Space: run   .: step)")

    def _toggle_run(self) -> None:
        self.running = not self.running
        self.stopped_by = ""
        self.circuit.stops.clear()

    def _step(self, cycle: bool = False) -> None:
        """Pause, then one tick, or (cycle) up to the next rising edge of a CLK."""
        self.running = False
        self.stopped_by = ""
        c = self.circuit
        if not cycle:
            self._run_ticks(1)
            return
        clocks = [p for p in c.parts if p.kind == "CLK" and p.live]
        if not clocks:
            self._run_ticks(1)
            self._notice("no CLK on the board: stepped one tick")
            return
        before = [bool(p.outputs[0].state) for p in clocks]
        for _ in range(CYCLE_LIMIT):
            if self._run_ticks(1) == 1 and not self.running and self.stopped_by:
                return  # (a breakpoint came first)
            now = [bool(p.outputs[0].state) for p in clocks]
            if any(n and not b for b, n in zip(before, now)):
                return
            before = now

    def _set_speed(self, delta: int) -> None:
        self.speed = max(0, min(len(SPEEDS) - 1, self.speed + delta))
        n = SPEEDS[self.speed]
        self._notice("speed: as many ticks a frame as fit" if n is None
                     else f"speed: {n} tick{'s' if n != 1 else ''} a frame")  # fmt: skip

    def _show_run_state(self) -> None:
        if self.running:
            n = SPEEDS[self.speed]
            self.bar.set_run(f"RUN {'max' if n is None else f'{n}x'}", RUN_COLORS["run"])
        elif self.stopped_by:
            self.bar.set_run("BREAK", RUN_COLORS["break"])
        else:
            self.bar.set_run("PAUSED", RUN_COLORS["paused"])

    def _run_key(self, symbol, modifiers) -> bool:
        """Space / . / Shift+. / - / = (see controls.py). True if it was one of them."""
        if modifiers & (key.MOD_CTRL | key.MOD_ALT):
            return False
        if symbol == key.SPACE:
            self._toggle_run()
        elif symbol == key.PERIOD:
            self._step(cycle=bool(modifiers & key.MOD_SHIFT))
        elif symbol == key.MINUS:
            self._set_speed(-1)
        elif symbol == key.EQUAL:
            self._set_speed(1)
        else:
            return False
        return True

    def _draw_compact(self) -> None:
        """Each compact bus IN / OUT / CONST's number, in hex on its one block: world
        text, remade when the number changes, moved with the body every frame."""
        t = self.part_table
        rows = np.flatnonzero(t.compact[: t.n])
        labels = self._compact_labels
        live = {}
        for row in rows.tolist():
            view = t.view[row]
            if view is not None and view.part.live:
                live[view] = row
        for view in [v for v in labels if v not in live]:
            labels.pop(view)[1].delete()
        for view, row in live.items():
            lay = view.part.layout
            k = (lay.ins + lay.outs).index(view.part.type.look.cells)
            text = compact_text(view.part.pins[k].state, int(t.compact[row]))
            old = labels.get(view)
            if old is None or old[0] != text:
                if old is not None:
                    old[1].delete()
                old = labels[view] = (text, self.text.label(text, 0.0, 0.0, T.COMPACT_SIZE, T.COMPACT_TEXT))
            label = old[1]
            label.move_to(view.x + view.w / 2, view.y + view.h / 2)
            lifted = view.lifted
            if label.lifted != lifted:
                label.lifted = lifted

    def _update_bus_readout(self) -> None:
        """The bus under the cursor (a wire, a pin, or an IN / OUT showing bit cells):
        its width and value, next to the cursor. Every frame: the value moves."""
        text = ""
        if (
            self.mode in (Mode.IDLE, Mode.WIRING, Mode.PRESSING_WIRE)
            and self.mouse_in
            and not self.inside
            and not self.picker.contains(*self.mouse)
        ):
            wx, wy = self.camera.screen_to_world(*self.mouse)
            value = None
            pin = self.pin_at(wx, wy)
            if pin is not None:
                value = pin.state if pin.width > 1 else None
            elif (view := self.part_at(wx, wy)) is not None:
                cells = view.part.type.look.cells
                lay = view.part.layout
                if cells in lay.ins + lay.outs:
                    k = (lay.ins + lay.outs).index(cells)
                    p = view.part.pins[k]
                    value = p.state if p.width > 1 else None
            elif (wire := self.wire_at(wx, wy)) is not None and wire.wire.width > 1:
                value = self.circuit.wire_lanes(wire.wire)
            if value is not None:
                text = _bus_text(value)
        r = self.bus_readout
        if r.text != text:
            r.text = text
        if text:
            r.x, r.y = self.mouse[0] + 16, self.mouse[1] - 10

    def on_resize(self, width, height):
        super().on_resize(width, height)  # keeps the projection matrix in sync
        self.status.y = height - 8
        self.bar.place(self.picker.width, width)
        if self.prompt is not None:
            self.prompt.layout(width, height)
        if self.popover is not None:
            self.popover.layout(width, height)
        self.picker.resize(height, self._pixel_ratio())
        if self.sv_panel is not None:
            self.sv_panel.resize(width, height, BAR_H)
        if self.waves is not None:
            self.waves.place(self.picker.width, self._board_right(), BAR_H, height)

    def on_draw(self):
        t0 = time.perf_counter()
        self.clear()
        self.grid.draw(
            self,
            self.camera,
            snapping=self.snap_step,  # also paints the background
            inside=bool(self.inside),
        )
        self.view = self.camera.matrix()
        self.world.draw()
        self.view = Mat4()  # identity: HUD is in screen pixels
        self.hud.draw()
        self.overlay.draw()
        self.menu.batch.draw()
        self.stats["draw"] += (
            time.perf_counter() - t0
        )  # CPU side: issuing the draws, not the GPU's work

    def _board_center(self) -> tuple[float, float]:
        """The middle of the visible board (right of the picker, above the bar), screen px."""
        return (self.picker.width + self._board_right()) / 2, (BAR_H + self.height) / 2

    def _board_right(self) -> float:
        """The right edge of the visible board: the window's, or the preview's left."""
        return self.sv_panel.x if self.sv_panel is not None else self.width

    def _board_bounds(self) -> tuple[float, float, float, float] | None:
        """The box around every part and wire, or None for an empty board."""
        boxes = [b for b in (self.part_index.bounds(), self.wire_index.bounds()) if b]
        boxes += [b.rect for b in self.box_views.values()]
        if not boxes:
            return None
        return (
            min(b[0] for b in boxes),
            min(b[1] for b in boxes),
            max(b[2] for b in boxes),
            max(b[3] for b in boxes),
        )

    def _fit(self, board) -> tuple[tuple[float, float, float, float], int]:
        """`board` with a margin around it, and the level at which that fits the visible board."""
        x0, y0, x1, y1 = board
        m = max(FIT_MARGIN, FIT_MARGIN_SHARE * max(x1 - x0, y1 - y0))
        x0, y0, x1, y1 = x0 - m, y0 - m, x1 + m, y1 + m
        level = Camera.fit_level(
            x1 - x0, y1 - y0, self._board_right() - self.picker.width, self.height - BAR_H
        )
        return (x0, y0, x1, y1), level

    def _update_zoom_floor(self, board) -> None:
        """Zooming out goes as far as it takes to see the whole board (at least to MIN_LEVEL)."""
        self.camera.min_level = (
            MIN_LEVEL if board is None else min(MIN_LEVEL, self._fit(board)[1])
        )

    def _move_keys(self, dt: float) -> None:
        """Held keys: WASD move the view."""
        k = self.keys
        busy = (
            self.mode in KEYS_TYPE
            or self._console_typing()
            or k[key.LCTRL]
            or k[key.RCTRL]
            or k[key.LALT]
            or k[key.RALT]
        )
        if busy:
            return
        wasd = [float(k[s]) for s in (key.A, key.D, key.W, key.S)]
        if d := _direction(*wasd, dt):
            self.camera.pan(-d[0] * T.VIEW_KEY_SPEED, -d[1] * T.VIEW_KEY_SPEED)
            self._follow_cursor()

    def _tally(self, dt: float, sim: float, ui: float) -> None:
        """Add up one frame's numbers; every STATS_EVERY seconds, show their averages in the bar.
        `ui`: the rest of update() (input, panels, syncing views to the sim)."""
        st = self.stats
        st["frames"] += 1
        st["time"] += dt
        st["sim"] += sim
        st["ui"] += ui
        if st["time"] < STATS_EVERY:
            return
        n, c = st["frames"], self.circuit
        hidden = c.hidden_count
        collapsed = sum(1 for p in c.parts if isinstance(p.type, CollapsedMacro))
        inside = ", ".join(
            s for s in (f"+{hidden} in macros" if hidden else "",
                        f"{collapsed} collapsed" if collapsed else "") if s
        )
        self.bar.set_stats(
            [  # (rank, text): the bar leaves out the highest ranks first when short on room
                (0, f"{n / st['time']:.0f} fps"),
                (1, f"sim {1000 * st['sim'] / n:.2f} ms"),
                (2, f"ui {1000 * st['ui'] / n:.1f} ms"),
                (3, f"draw {1000 * st['draw'] / n:.1f} ms"),
                (7, f"tick {c.tick}"),
                (
                    4,
                    f"{len(c.parts)} parts" + (f" ({inside})" if inside else ""),
                ),
                (5, f"{len(c.wires)} wires"),
                (8, f"{len(c.net_value)} nets"),
                (6, f"zoom {100 * self.camera.zoom:.0f}%"),
            ]
        )
        self.stats = dict.fromkeys(st, 0)

    def on_close(self):
        # Not calling super() (it closes right away): unsaved changes get asked about first.
        if self.mode is Mode.PROMPT:
            return  # already asking something; answer that first
        self._cancel()
        self._unsaved_then(self._quit)

    def _quit(self) -> None:
        log_app.info("editor closing")
        self._save_library()
        self.circuit.close_all()  # every opened part gets its close()
        self.close()

    def _report(self, msg: str) -> None:
        """Show a problem at the top of the window (the newest one) and on stderr."""
        print(msg, file=sys.stderr)
        log_ui.warning("%s", msg)
        pyglet.clock.unschedule(self._clear_status)
        self.status.text, self.status.color = msg, T.MENU_DANGER

    def _notice(self, msg: str) -> None:
        """Show something worth knowing (not a problem) for a few seconds."""
        log_ui.debug("%s", msg)
        pyglet.clock.unschedule(self._clear_status)
        self.status.text, self.status.color = msg, T.HELP_TEXT
        pyglet.clock.schedule_once(self._clear_status, NOTICE_SECONDS)

    def _clear_status(self, dt: float = 0.0) -> None:
        self.status.text = ""

    # ======================================================================
    # documents: every board is a macro (see storage.py)
    # ======================================================================

    @property
    def dirty(self) -> bool:
        """Unsaved changes: the board isn't at the point in its history that was last saved or opened."""
        return self.history.state != self.saved_state

    def _start_document(self) -> None:
        """Reopen what was open last time. With nothing to reopen: an untitled board,
        with the demo on it if there are no macros at all yet (a first run)."""
        self.history = History(EMPTY)
        id = self.project.last_open()
        id = id and self.store.find_id(id)
        if id:
            self._load(id)
            if self.doc is not None:
                return
        if not self.store.ids():
            self._build_demo()
        self._reset_history(None)
        self.camera.center_on(*HOME, self.width, self.height)

    def _record(self, amend: bool = False) -> bool:
        """Write what views reported changed (views.Touched) into the undo history, as a
        new step (or folded into the last one), and rework the colors around it (paint.py).
        Returns whether there was a change to record."""
        with paused_gc():  # (a big edit is many entries: see paused_gc)
            return self._record_touched(amend)

    def _record_touched(self, amend: bool) -> bool:
        moves = Touched.take_moves()
        boxes = Touched.take_boxes()
        parts, wires, paint_parts, paint_wires = Touched.take()
        moves = self._move_steps(moves, parts, wires, amend)
        now = changes(self, parts, wires, boxes)
        # parts at the ends of a changed wire, before and after: their pins' colors may change
        # (before: from the history, so ask before recording updates it)
        before = self.history.current.wires
        ends = _pin_part_uids((before.get(uid), now[1][uid]) for uid in paint_wires)
        if amend:
            recorded = self.history.amend(*now)
        else:
            recorded = self.history.record(*now, moves=moves)
        if recorded:  # one timeline: something new done means nothing left to redo
            self.lib_history.redo_stack.clear()
            if log_edit.isEnabledFor(logging.DEBUG if amend else logging.INFO):
                step = describe(self.history.undo_stack[-1][0])
                if amend:
                    log_edit.debug("edit (folded into the last step): %s", step)
                else:
                    log_edit.info("edit: %s", step)
        if paint_parts or paint_wires:
            paint(self, paint_parts | ends, paint_wires)
        return recorded

    def _move_steps(self, moves: list, parts: set[int], wires: set[int], amend: bool):
        """Rigid moves (Touched.moved) as History.record takes them. A uid that changed
        some other way too, moved twice, or that the history doesn't have yet goes into
        `parts` / `wires` instead: recorded from its data, like any change. (So does
        everything when amending, which folds values.)"""
        cur = self.history.current
        out: tuple[list, list] = ([], [])
        seen: tuple[set, set] = (set(), set())
        twice: tuple[set, set] = (set(), set())
        for *uids, _, _ in moves:
            for k in (0, 1):
                twice[k].update(seen[k].intersection(uids[k]))
                seen[k].update(uids[k])
        for p_uids, w_uids, dx, dy in moves:
            for k, uids, touched, have in (
                (0, p_uids, parts, cur.parts),
                (1, w_uids, wires, cur.wires),
            ):
                if amend:
                    touched.update(uids)
                    continue
                keep = [
                    u for u in uids if u not in touched and u not in twice[k] and u in have
                ]
                touched.update(u for u in uids if u in twice[k] or u not in have)
                if keep:
                    out[k].append((keep, dx, dy))
        return out

    def _reset_history(self, doc: str | None) -> None:
        """A fresh undo timeline for what's on the board now, which counts as saved."""
        self.history = History(capture(self))
        Touched.take()  # all of it is in there now
        paint(self)
        self.saved_state = self.history.state
        self.doc = doc
        self.picker.refresh()  # what's greyed out depends on what's open

    def _clear_board(self) -> None:
        self._cancel()
        self._leave_inside(everything=True)
        self.selection.clear()
        self.tiling = None
        restore(self, EMPTY)  # removes (and closes) everything
        self.next_box_uid = 1
        # A fresh circuit and view tables: their slots are never reused (a stale handle
        # mustn't see a newer part), so without this every board opened since start
        # would still take up its rows.
        self.circuit = Circuit(self.catalog, settle_ticks=self.settle_ticks)
        self.wire_index.clear()
        self.part_index.clear()
        self.wire_table = WireTable(self.world, self.layers, self.wire_index)
        self.part_table = PartTable(self.world, self.layers, self.text, self.part_index)
        self.hover_view = None

    def _load(self, id: str) -> None:
        name = self._title(id)
        try:
            loaded = self.store.load(id, self.catalog)
        except (OSError, FormatError) as e:
            self._report(f"can't open {name}: {e}")
            return
        self._clear_board()
        restore(self, loaded.snapshot)
        # Undo starts at what was actually built, which is also what counts as saved:
        # if the file needed repairs, the board shows them and saving writes them.
        self._reset_history(id)
        self.project.remember_open(id)
        self._fit_camera()
        snap = loaded.snapshot
        log_files.info("opened %s [%s]: %d parts, %d wires", name, id, len(snap.parts), len(snap.wires))
        if loaded.warnings:
            for w in loaded.warnings:
                print(f"{name}: {w}", file=sys.stderr)
                log_files.warning("%s: %s", name, w)
            more = (
                f" (+{len(loaded.warnings) - 1} more, see the console)"
                if len(loaded.warnings) > 1
                else ""
            )
            self._report(f"{name}: {loaded.warnings[0]}{more}")
        else:
            self._notice(f"opened {name}")

    def _new(self) -> None:
        log_files.info("new board")
        self._clear_board()
        self._reset_history(None)
        self.project.remember_open(None)
        self.camera.set_level(0, 0, 0)
        self.camera.center_on(*HOME, self.width, self.height)

    def _save(self, then=None) -> None:
        """Save under the current title (asking for one if untitled), then call `then`."""
        if self.doc is None:
            self._save_as(then)
        elif self._write(self.doc) and then is not None:
            then()

    def _save_as(self, then=None) -> None:
        p = Prompt(
            self.hud,
            self.width,
            self.height,
            "Save macro as",
            text=self.doc_title or "",
            max_len=NAME_MAX,
            hint="Enter: save   Shift+Enter: rename   Esc: cancel"
            if self.doc is not None
            else "Enter: save   Esc: cancel",
        )
        confirmed = [None]  # the existing title the user already agreed to overwrite
        renaming = [None]  # the title Shift+Enter offered to rename this macro to

        def enter(p: Prompt) -> None:
            try:
                title = check_name(p.text)
            except ValueError as e:
                p.set_hint(str(e), danger=True)
                return
            # Shift+Enter: rename this macro instead (only its title: the board isn't
            # saved). Asks first; Enter again (with the same title) does it.
            if self.doc is not None and (self._shift() or renaming[0] == title):
                if self._title_taken(p, self.doc, title):
                    return
                if title == self.doc_title:
                    self._close_prompt()  # nothing to rename
                    return
                if renaming[0] != title:
                    renaming[0] = title
                    p.set_hint(
                        f"Enter again to rename {self.doc_title} to {title}"
                        + (" (unsaved changes stay unsaved)" if self.dirty else "")
                    )
                    return
                self._close_prompt()
                self._rename_macro(self.doc, title)
                return
            existing = self.store.find(title)  # (its id)
            mine = existing is not None and existing == self.doc
            if existing is not None and not mine and confirmed[0] != title:
                confirmed[0] = title
                p.set_hint(
                    f"{self._title(existing)} already exists. Enter again to overwrite it.",
                    danger=True,
                )
                return
            self._close_prompt()
            # Its own title (maybe recapitalized) or another macro's: into that file.
            # A new title: a new macro, and this one stays as it was on disk.
            id = existing if existing is not None else self.store.new_id(title)
            if self._write(id, title) and then is not None:
                then()

        self._open_prompt(p, enter)

    def _write(self, id: str, title: str | None = None) -> bool:
        """Save the board as macro `id` (titled `title`; None keeps its title)."""
        snap = self.history.current
        id = check_name(id)
        shown = title or self._title(id)
        for kind in {d[0] for d in snap.parts.values() if d[0].startswith(MACRO)}:
            inner = kind.removeprefix(MACRO)
            if inner.casefold() == id.casefold() or self.catalog.book.contains(
                inner, id
            ):
                self._report(
                    f"can't save as {shown}: the board has {self._title(inner)} on it, which would then contain itself"
                )
                return False
        try:
            self.store.save(id, snap, self.catalog, title)
        except (OSError, ValueError, KeyError) as e:
            self._report(f"couldn't save {shown}: {e}")
            return False
        self.catalog.book.forget()  # definitions changed; boards opened later see the new version
        self.doc, self.saved_state = id, self.history.state
        self.project.remember_open(self.doc)
        try:
            self.project.remember_mods(mods.active())
        except (OSError, ValueError):
            pass  # (only a record)
        self._sync_library()
        log_files.info(
            "saved %s [%s]: %d parts, %d wires", self.doc_title, id, len(snap.parts), len(snap.wires)
        )
        self._notice(f"saved {self.doc_title}")
        return True

    def _open_dialog(self) -> None:
        by_title = {t: id for id, t in self.store.titles().items()}
        names = list(by_title)
        p = Prompt(
            self.hud,
            self.width,
            self.height,
            "Open macro",
            text="",
            max_len=NAME_MAX,
            items=names,
            hint="Enter: open   Up/Down: choose   Esc: cancel",
            empty="no match"
            if names
            else "no saved macros yet (Ctrl+S saves this board)",
        )

        def enter(p: Prompt) -> None:
            if p.choice is not None:
                self._close_prompt()
                self._request_open(by_title[p.choice])

        self._open_prompt(p, enter)

    def _request_open(self, id: str) -> None:
        if (
            self.doc is not None
            and id.casefold() == self.doc.casefold()
            and not self.dirty
        ):
            self._notice(f"{self._title(id)} is already open")
            return
        self._unsaved_then(lambda: self._load(id))

    def _unsaved_then(self, then) -> None:
        """Run `then` -- right away, or once unsaved changes are saved or discarded."""
        if not self.dirty:
            then()
            return

        def discard(symbol: int) -> None:
            if symbol == key.D:
                self._close_prompt()
                then()

        def save(p: Prompt) -> None:
            self._close_prompt()
            self._save(then)

        p = Prompt(
            self.hud,
            self.width,
            self.height,
            f"Unsaved changes to {self.doc_title or 'the untitled board'}",
            hint="Enter: save them   D: discard them   Esc: cancel",
        )
        self._open_prompt(p, save, discard)

    def _open_prompt(self, prompt: Prompt, enter, on_key=None) -> None:
        self._cancel()  # also closes a prompt that's already up
        self.prompt, self.prompt_enter, self.prompt_key = prompt, enter, on_key
        self.picker.set_hover(None)
        self.mode = Mode.PROMPT

    def _close_prompt(self) -> None:
        if self.prompt is not None:
            self.prompt.delete()
        self.prompt = self.prompt_enter = self.prompt_key = None
        self.mode = Mode.IDLE

    def _update_caption(self) -> None:
        title = self.doc_title
        crumbs = "".join(f" > {_crumb(level.inst)}" for level in self.inside)
        state = (self.history.state, self.saved_state, title, self.project, crumbs)
        if state == self._caption_for:
            return  # nothing changed since last frame
        self._caption_for = state
        name = f"{title or 'untitled'}{' *' if self.dirty else ''}"
        self.set_caption(f"pijl - {name}")
        self.bar.set_doc(f"{self.project.name} / {name}{crumbs}")

    def _home(self, fit: bool) -> None:
        """Home: the camera back to the Home spot at 1:1, or (Ctrl) fitted to the parts."""
        if fit:
            self._fit_camera()
        else:
            self.camera.set_level(0, 0, 0)
            self.camera.center_on(*HOME, self.width, self.height)
        self._follow_cursor()

    def _fit_camera(self) -> None:
        """Show everything on the board, centered in the space right of the picker.
        Zooms out if it doesn't fit, never in past 1:1."""
        board = self._board_bounds()
        self._update_zoom_floor(board)
        if board is None:
            self.camera.set_level(0, 0, 0)
            self.camera.center_on(*HOME, self.width, self.height)
            return
        (x0, y0, x1, y1), level = self._fit(board)
        self.camera.level = max(self.camera.min_level, min(0, level))
        sx, sy = self._board_center()
        self.camera.x = (x0 + x1) / 2 - sx / self.camera.zoom
        self.camera.y = (y0 + y1) / 2 - sy / self.camera.zoom

    # ---- projects and the cogwheel menu ---------------------------------------------

    def _bind_project(self, project: Project) -> None:
        """Point everything at `project`: its part scripts, its macros, a fresh circuit.
        (Its picker library is loaded separately, see _load_library.)"""
        self.project = project
        log_files.info("project %s (%s)", project.name, project.path)
        try:
            remember_project(project.name)
        except OSError as e:
            self.load_problems.append(f"couldn't save settings.json: {e}")
        self.parts = load_parts(
            project.parts_dir
        )  # the project's part scripts (see pijl.parts)
        self.load_problems += self.project.mod_problems()
        self.load_problems += [f"part script {msg}" for msg in self.parts.errors]
        self.store = MacroStore(project.macros_dir)
        # Part scripts plus macros. A macro's definition is read from its file when first needed.
        self.catalog = Catalog(
            self.parts,
            lambda name: self.store.load(name, self.catalog).snapshot,
            self.store.title,
            self.store.uses,
        )
        self.circuit = Circuit(self.catalog, settle_ticks=self.settle_ticks)

    def _cog_menu(self) -> None:
        current = self.project.name
        projects = [
            MenuItem(
                name, lambda n=name: self._request_project(n), checked=name == current
            )
            for name in project_names()
        ]
        projects.append(MenuItem("New project...", self._new_project_dialog))
        self._open_menu(
            *self.bar.cog_anchor,
            [
                MenuItem("Controls", self._show_controls),
                MenuItem(
                    "Run",
                    submenu=[
                        MenuItem("Running (Space)", self._toggle_run, checked=self.running),
                        MenuItem("Step a tick (.)", self._step),
                        MenuItem("Step a clock cycle (Shift+.)", lambda: self._step(cycle=True)),
                        *(MenuItem("max ticks a frame" if n is None else f"{n} tick{'s' if n != 1 else ''} a frame",
                                   lambda i=i: self._set_speed(i - self.speed), checked=i == self.speed)
                          for i, n in enumerate(SPEEDS)),
                    ],
                ),
                MenuItem("Open macro...", self._open_dialog),
                MenuItem("Export SystemVerilog...", lambda: self._export_sv_dialog()),
                MenuItem(
                    "SystemVerilog preview",
                    self._toggle_sv_panel,
                    checked=self.sv_panel is not None,
                ),
                MenuItem("Waveforms (Ctrl+T)", self._toggle_waves, checked=self.waves is not None),
                MenuItem("Save waveforms as VCD...", self._save_vcd_dialog),
                MenuItem(
                    "Macro collapsing",
                    lambda: self._set_collapse(self.circuit.config.collapse == "off"),
                    checked=self.circuit.config.collapse == "macros",
                ),
                MenuItem("Projects", submenu=projects),
                MenuItem("Open project folder", self._open_project_folder),
                MenuItem("Back to launcher", self._back_to_launcher),
            ],
        )

    def _open_project_folder(self) -> None:
        """Show the open project's folder (macros/, parts/, ...) in the file manager."""
        try:
            open_folder(self.project.path)
        except OSError as e:
            self._report(f"couldn't open the project folder: {e}")
        else:
            self._notice(f"opened {self.project.path}")

    def _back_to_launcher(self) -> None:
        """Close the editor; run() then says to start a fresh pijl with the launcher
        (a fresh one, because settings like the UI scale only apply at startup)."""

        def go() -> None:
            self.relaunch = True
            self._quit()

        self._unsaved_then(go)

    def _show_controls(self) -> None:
        sheet = ControlsSheet(self.hud, self.width, self.height, self._pixel_ratio())

        def page(symbol: int) -> None:
            if symbol in (key.PAGEUP, key.PAGEDOWN):
                sheet.move(-8 if symbol == key.PAGEUP else 8)

        self._open_prompt(sheet, lambda _: self._close_prompt(), page)

    def _new_project_dialog(self) -> None:
        p = Prompt(
            self.hud,
            self.width,
            self.height,
            "New project",
            text="",
            max_len=NAME_MAX,
            hint="Enter: create it   Esc: cancel",
        )

        def enter(p: Prompt) -> None:
            try:
                name = check_name(p.text)
            except ValueError as e:
                p.set_hint(str(e), danger=True)
                return
            existing = next(
                (n for n in project_names() if n.casefold() == name.casefold()), None
            )
            if existing is not None:
                p.set_hint(f"{existing} already exists", danger=True)
                return
            self._close_prompt()
            self._request_project(name)

        self._open_prompt(p, enter)

    def _request_project(self, name: str) -> None:
        if name == self.project.name:
            self._notice(f"{name} is already open")
            return
        self._unsaved_then(lambda: self._switch_project(name))

    def _switch_project(self, name: str) -> None:
        """Close this project and open (or create) another, reopening what was open in it last."""
        try:
            project = Project.open(name)
        except (OSError, ValueError) as e:
            self._report(f"can't open project {name}: {e}")
            return
        self._save_library()
        self._clear_board()
        self.circuit.close_all()
        # the clipboard's parts may not exist over there
        self.clipboard, self.tiling = None, None
        self.load_problems = []
        self._bind_project(project)
        self.library = self._load_library()
        self.picker.set_library(self.library)
        self._clear_status()
        for msg in self.load_problems:
            self._report(msg)
        self._start_document()

    # ---- the picker's library ----------------------------------------------------

    def _library_entries(self) -> list[tuple[str, str]]:
        return [(t.kind, t.category) for t in self.parts] + [
            (MACRO + id, MACROS) for id in self.store.ids()
        ]

    def _title(self, id: str) -> str:
        """What macro `id` is called (see storage.py: ids vs titles)."""
        return self.store.title(id)

    def _entry_title(self, entry: str) -> str:
        """A library entry as the picker shows it: a macro's title, a part's kind."""
        return (
            self._title(entry.removeprefix(MACRO)) if entry.startswith(MACRO) else entry
        )

    @property
    def doc_title(self) -> str | None:
        return None if self.doc is None else self._title(self.doc)

    def _load_library(self) -> Library:
        entries = self._library_entries()
        lib = Library(entries)
        try:
            lib = Library.from_dict(
                json.loads(self.project.library_file.read_text(encoding="utf-8")),
                entries,
            )
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as e:
            # (too early to _report on start: the status line doesn't exist yet; the caller shows it)
            self.load_problems.append(
                f"library.json unreadable ({e}); using the default layout"
            )
        self._library_saved = lib.to_dict()
        self.lib_history = LibraryHistory(lib.to_dict(), lambda: next(STAMPS))
        return lib

    def _sync_library(self, trashed: list[list] | None = None) -> None:
        """After macros were added / renamed / deleted: bring the picker up to date.
        With `trashed` (see Step), that's an undo step; otherwise it's just how
        things are now."""
        self.library.sync(self._library_entries())
        if trashed:
            self.lib_history.record(self.library.to_dict(), trashed)
            self.history.redo_stack.clear()
        else:
            self.lib_history.rebase(self.library.to_dict())
        self.picker.refresh()
        self._save_library()

    def _refresh_library(self) -> None:
        """The picker's refresh button: catch up with macro files added, changed or
        removed outside the editor (another window, the headless tools, a copy).
        Part scripts stay as they were loaded: parts on the board are made from them."""
        lib = self.library
        before = {p for c in lib.collections for p in c.parts} | set(lib.loose)
        after = {entry for entry, _ in self._library_entries()}
        self.catalog.book.forget()
        self._sync_library()
        new, gone = len(after - before), len(before - after)
        if new or gone:
            self._notice(f"library refreshed: {new} new, {gone} gone")
        else:
            self._notice("library refreshed")

    def _save_library(self) -> None:
        data = self.library.to_dict()
        if data == self._library_saved:
            return
        try:
            write_atomic(self.project.library_file, json.dumps(data, indent=2) + "\n")
            self._library_saved = data
        except OSError as e:
            self._report(f"couldn't save library.json: {e}")

    def _update_pin_labels(self) -> None:
        """Pin name tags per the Tab mode. On hover: the part under the cursor (its body
        or one of its pins) shows them; ghosts on the cursor don't count."""
        mode = self.pin_label_mode
        hovered = None
        if (
            mode != PIN_LABELS_HIDDEN
            and self.mode is not Mode.PROMPT
            and not self.picker.contains(*self.mouse)
        ):
            wx, wy = self.camera.screen_to_world(*self.mouse)
            pin = self.pin_at(wx, wy)
            hovered = (
                self.part_views[pin.part] if pin is not None else self.part_at(wx, wy)
            )
            if hovered in self.placing_views:
                hovered = None
        if mode == self._pin_label_mode_shown and hovered is self.hover_view:
            return  # nothing changed (the common case: called on every mouse move)
        was, self._pin_label_mode_shown, self.hover_view = (
            self._pin_label_mode_shown,
            mode,
            hovered,
        )
        if mode == PIN_LABELS_ALWAYS:
            if was != mode:  # (only the hovered part changed: its levels, see PinProbe)
                set_pin_labels(list(self.part_views.values()), True)
            return
        # Only the views showing tags now, and the hovered one, can change. Oldest
        # first, as a pass over every view would go (what's freed before a new tag
        # is made decides its slots).
        off = [v for v in self.part_table.tagged() if v is not hovered]
        if hovered is None:
            set_pin_labels(off, False)
            return
        set_pin_labels([v for v in off if v.seq < hovered.seq], False)
        set_pin_labels([hovered], True)
        set_pin_labels([v for v in off if v.seq > hovered.seq], False)

    def _unplaceable(self, entry: str) -> bool:
        """Macros that can't go on the open board: itself, and anything containing it."""
        if not entry.startswith(MACRO) or self.doc is None:
            return False
        name = entry.removeprefix(MACRO)
        return name.casefold() == self.doc.casefold() or self.catalog.book.contains(
            name, self.doc
        )

    def _swatch(self, entry: str) -> tuple:
        if entry.startswith(MACRO):
            return T.MACRO_SWATCH
        return theme_color(self.parts.get(entry).look.swatch)


MIXED = "mixed"  # what a menu row shows when the edited parts' values differ

# Keys that only look around (WASD: see _move_keys): no read-only notice inside a macro
_LOOKING = frozenset({key.W, key.A, key.S, key.D, key.LALT, key.RALT})


def _crumb(part: Part) -> str:
    """An instance in the breadcrumb: its title, and its label if it has one."""
    name = part.type.title
    return f"{name} ({part.label})" if part.label else name


def compact_text(value, digits: int) -> str:
    """A bus's lanes as `digits` hex digits, most significant first: a nibble with an
    unknown lane is x (z if all four float)."""
    lanes = np.asarray(value.codes).reshape(-1).tolist()
    out = []
    for d in range(digits - 1, -1, -1):
        nib = lanes[4 * d : 4 * d + 4]
        if all(c in (1, 2) for c in nib):  # (ZERO, ONE: see pijl.logic)
            out.append("0123456789ABCDEF"[sum(1 << i for i, c in enumerate(nib) if c == 2)])
        else:
            out.append("z" if all(c == 0 for c in nib) else "x")
    return "".join(out)


def _bus_text(value) -> str:
    """A bus's value for the readout: its lanes and number, or (some lane not 0 or 1)
    its lanes, most significant first."""
    lanes = value.codes.tolist()
    n, known = ints(value)
    shown = "".join("Z01X"[c] for c in reversed(lanes))
    if not known:
        return f"{len(lanes)} lanes  {shown}"
    v = int(n)
    return f"{len(lanes)} lanes  0x{v:0{(len(lanes) + 3) // 4}X}  {v}  {shown}"


@dataclass
class _NumberEdit:
    """The popover's edit: which parts and setting, and the slider drag in progress."""

    parts: list[Part]
    key: str
    setting: Number
    drag_old: list | None = (
        None  # each part's value when the drag started; None: not dragging
    )
    pending: object = None  # the slider's latest value, not written yet (see update)


def _n(n: int, one: str, many: str | None = None) -> str:
    """ "1 macro", "3 macros"."""
    return f"{n} {one if n == 1 else many or one + 's'}"


def _where_to(forever: bool) -> str:
    return (
        "This can't be undone."
        if forever
        else "It goes to the trash folder (Shift+Delete: permanently)."
    )


def _count(views) -> str:
    return f" ({len(views)} parts)" if len(views) > 1 else ""


def _common(values):
    """The one value all of them have, or MIXED."""
    values = iter(values)
    first = next(values)
    return (
        first if all(v == first and type(v) is type(first) for v in values) else MIXED
    )


def _pin_part_uids(wire_data) -> set[int]:
    """The uids of parts that wires end on, from (before, after) pairs of wire data."""
    return {
        ref[1]
        for pair in wire_data
        for data in pair
        if data
        for ref in data[:2]
        if ref[0] == "p"
    }


def run(project: str | None = None, settle_ticks: int = SETTLE_TICKS) -> bool:
    """Open the editor until it's closed. True: it asked for the launcher back."""
    editor = Editor(project, settle_ticks)
    log_app.info("editor up")
    mods.settled()  # (it's up: no crash to blame on the mods)
    pyglet.app.run()
    return editor.relaunch


def _within(inner: tuple, outer: tuple) -> bool:
    """Is rect `inner` (x0, y0, x1, y1) wholly in `outer`?"""
    return (
        outer[0] <= inner[0]
        and outer[1] <= inner[1]
        and inner[2] <= outer[2]
        and inner[3] <= outer[3]
    )


# the cursor over a box's edges (boxes.BoxView.edges_at)
_RESIZE_CURSORS = {
    (-1, 0): pyglet.window.Window.CURSOR_SIZE_LEFT_RIGHT,
    (1, 0): pyglet.window.Window.CURSOR_SIZE_LEFT_RIGHT,
    (0, -1): pyglet.window.Window.CURSOR_SIZE_UP_DOWN,
    (0, 1): pyglet.window.Window.CURSOR_SIZE_UP_DOWN,
    (-1, -1): pyglet.window.Window.CURSOR_SIZE_DOWN_LEFT,
    (1, -1): pyglet.window.Window.CURSOR_SIZE_DOWN_RIGHT,
    (-1, 1): pyglet.window.Window.CURSOR_SIZE_UP_LEFT,
    (1, 1): pyglet.window.Window.CURSOR_SIZE_UP_RIGHT,
}
