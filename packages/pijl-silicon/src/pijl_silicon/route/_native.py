"""Native (C++) core of the hard A* in :mod:`.grid`.

``_maze.cpp`` is a port of the main loop of ``grid._route_access_search``
and its clearance predicates.  It is compiled with the system C++ compiler
(``g++`` unless ``$CXX`` says otherwise) the first time it is needed and
cached under ``$PIJL_NATIVE_CACHE`` (default ``~/.cache/pijl-silicon``),
keyed by a hash of the source and the compiler command.

The native search only handles the calls it reproduces exactly: hard
searches (``negotiated=False``) with no negotiation cache, no track guide,
no soft costs or a plain dict of them, a region that is ``None``, a
:class:`~.globalroute.Corridor` or :class:`~.globalroute.Window` s around
one, and integer coordinates.  Everything else, and every call when the
library can't be built, runs the Python loop unchanged.  ``PIJL_NATIVE=0``
turns the native search off; ``PIJL_NATIVE=1`` makes a failed build an
error instead of a silent fallback.

Run ``python -m pijl_silicon.route._native`` to build it ahead of time.
"""
from __future__ import annotations

import ctypes
import hashlib
import math
import os
import subprocess
import sys
import tempfile
import weakref
from pathlib import Path

import numpy as np

_SOURCE = Path(__file__).with_name("_maze.cpp")
_FLAGS = ("-O2", "-std=c++17", "-shared", "-fPIC", "-ffp-contract=off")
_LIB = None
_TRIED = False
_ERROR: str | None = None

FOUND, EXHAUSTED, BUDGET = 1, 2, 3


def _cache_dir() -> Path:
    explicit = os.environ.get("PIJL_NATIVE_CACHE")
    if explicit:
        return Path(explicit)
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return Path(base) / "pijl-silicon"


def _compiler() -> list[str]:
    return (os.environ.get("CXX") or "g++").split()


def library_path() -> Path:
    source = _SOURCE.read_bytes()
    digest = hashlib.sha256(source + "\0".join((*_compiler(), *_FLAGS, sys.platform)).encode())
    suffix = ".dll" if sys.platform == "win32" else ".so"
    return _cache_dir() / f"_maze-{digest.hexdigest()[:16]}{suffix}"


def build() -> Path:
    """Compile the native search if its cached build is missing."""
    target = library_path()
    if target.is_file():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=target.stem + ".", suffix=target.suffix,
                                         dir=target.parent)
    os.close(handle)
    try:
        command = [*_compiler(), *_FLAGS, "-o", temporary, str(_SOURCE)]
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        if completed.returncode:
            raise OSError(f"{' '.join(command)} failed:\n{completed.stderr}")
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return target


def _load():
    global _LIB, _TRIED, _ERROR
    if _TRIED:
        return _LIB
    _TRIED = True
    try:
        lib = ctypes.CDLL(str(build()))
    except Exception as exc:  # no compiler, failed build, unloadable library
        _ERROR = str(exc)
        if os.environ.get("PIJL_NATIVE") == "1":
            raise
        return None
    pointer = ctypes.c_void_p
    lib.pijl_maze_search.restype = pointer
    lib.pijl_maze_search.argtypes = [pointer] * 25
    for name in ("pijl_maze_status", "pijl_maze_chain_len", "pijl_maze_pad_total"):
        getattr(lib, name).restype = ctypes.c_int64
        getattr(lib, name).argtypes = [pointer]
    lib.pijl_maze_fill.restype = None
    lib.pijl_maze_fill.argtypes = [pointer] * 4
    lib.pijl_maze_free.restype = None
    lib.pijl_maze_free.argtypes = [pointer]
    lib.pijl_maze_info.restype = ctypes.c_int64
    lib.pijl_maze_info.argtypes = [pointer, pointer]
    lib.pijl_maze_edge.restype = ctypes.c_int64
    lib.pijl_maze_edge.argtypes = [pointer] * 4
    lib.pijl_maze_via_model.restype = ctypes.c_int64
    lib.pijl_maze_via_model.argtypes = [pointer, ctypes.c_int64, pointer, pointer, pointer,
                                        ctypes.c_int64, pointer]
    lib.pijl_maze_via_choice.restype = ctypes.c_int64
    lib.pijl_maze_via_choice.argtypes = [pointer, pointer, pointer, pointer, ctypes.c_int64,
                                         pointer]
    _LIB = lib
    return lib


def available() -> bool:
    """True when native searches will run (built, loadable, not disabled)."""
    return os.environ.get("PIJL_NATIVE") != "0" and _load() is not None


def _int(value):
    """``value`` as an int when it is an integer (int or integral float)."""
    if type(value) is int:
        return value
    if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


_CORRIDOR_CELLS: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()


def _region(region):
    """(AND'ed inclusive boxes, corridor) for a supported region, else None."""
    from .globalroute import Corridor, Window
    boxes = []
    corridor = None
    current = region
    while current is not None:
        if type(current) is Window:
            box = tuple(_int(v) for v in current.box)
            if len(box) != 4 or any(v is None for v in box):
                return None
            boxes.append(box)
            current = current.inner
        elif type(current) is Corridor:
            corridor = current
            break
        else:
            return None
    if corridor is not None:
        grid = corridor.grid
        values = [_int(v) for v in (grid.x0, grid.y0, grid.gx, grid.gy, grid.nx, grid.ny)]
        if any(v is None for v in values) or values[2] <= 0 or values[3] <= 0:
            return None
        cells = _CORRIDOR_CELLS.get(corridor)
        if cells is None:
            cells = np.zeros((values[4], values[5]), dtype=np.uint8)
            for ix, iy in corridor.cells:
                if 0 <= ix < values[4] and 0 <= iy < values[5]:
                    cells[ix, iy] = 1
            cells = np.ascontiguousarray(cells).reshape(-1)
            _CORRIDOR_CELLS[corridor] = cells
        corridor = (values, cells)
    return boxes, corridor


def _models(vias, layers, unit, by_name, variant_cost):
    """Flattened via masters and the per-lower-layer pair tables."""
    variants = getattr(vias, "variants", {})
    # grid.route_access tall_masters: not each pair's classic master.
    classic = getattr(vias, "classic", {})
    tall_masters = {model.name for pair, masters in variants.items() for model in masters
                    if model is not classic.get(pair, vias.get(pair))
                    and any(name.lower() in by_name and r[3] - r[1] > r[2] - r[0]
                            for name, r in model.rectangles)}
    index: dict[int, int] = {}
    models = []

    def add(model):
        found = index.get(id(model))
        if found is None:
            found = index[id(model)] = len(models)
            models.append(model)
        return found

    nl = len(layers)
    pair_default = np.full(nl, -1, dtype=np.int64)
    masters_off = [0]
    masters = []
    extra = np.zeros(nl, dtype=np.float64)
    for lower in range(nl):
        pair = (lower, lower + 1)
        default = vias.get(pair) if lower + 1 < nl else None
        if default is not None:
            pair_default[lower] = add(default)
            for model in variants.get(pair, (default,)):
                masters.append(add(model))
            extra[lower] = variant_cost * round(max(layers[lower].pitch,
                                                    layers[lower + 1].pitch) * unit)
        masters_off.append(len(masters))
    header, pad_layer, pad_off, pad_tall = [], [], [], []
    for model in models:
        pads = [(by_name[name.lower()], r) for name, r in model.rectangles
                if name.lower() in by_name]
        cut_name = getattr(model, "cut", None)
        cut = next((r for name, r in model.rectangles if name == cut_name), None)
        header.extend((len(pads), cut is not None,
                       round(cut[1] * unit) if cut is not None else 0,
                       round(cut[3] * unit) if cut is not None else 0,
                       model.name in tall_masters))
        for layer, (x0, y0, x1, y1) in pads:
            pad_layer.append(layer)
            pad_off.extend((round(x0 * unit), round(y0 * unit), round(x1 * unit), round(y1 * unit)))
            pad_tall.append(y1 - y0 > x1 - x0)
    return (np.asarray(header, dtype=np.int64), np.asarray(pad_layer, dtype=np.int64),
            np.asarray(pad_off, dtype=np.int64), np.asarray(pad_tall, dtype=np.uint8),
            pair_default, np.asarray(masters_off, dtype=np.int64),
            np.asarray(masters, dtype=np.int64), extra, models, index)


# id(obstacle) -> (obstacle, (x0, y0, x1, y1), box(obstacle), owner, soft) for
# immutable obstacles (frozen RouteBox, tuples).  The obstacle itself is kept
# so its id can't be reused while the entry exists.
_ROWS: dict = {}
_ROWS_LIMIT = 2_000_000


def _row(obstacle):
    from .grid import box, owner
    raw = box(obstacle)
    return (obstacle, tuple(raw)[:4], raw, owner(obstacle), bool(getattr(obstacle, "soft", False)))


def _layer_rows(obstacles, layer, net, soft_costs, rows_cache, cacheable):
    """One layer's blocker arrays in list order: (trunc, raw, skip, soft, cost)."""
    rows = []
    for obstacle in obstacles:
        row = rows_cache.get(id(obstacle))
        if row is None or row[0] is not obstacle:
            row = _row(obstacle)
            if type(obstacle) in cacheable:
                rows_cache[id(obstacle)] = row
        rows.append(row)
    n = len(rows)
    fours = [row[1] for row in rows]
    trunc = np.asarray(fours, dtype=np.int64).reshape(-1, 4)
    raw = np.asarray(fours, dtype=np.float64).reshape(-1, 4)
    if net is None:
        skip = np.zeros(n, dtype=np.uint8)
    else:
        owners = np.empty(n, dtype=object)
        owners[:] = [row[3] for row in rows]
        skip = (owners == net).astype(np.uint8)
    soft = np.zeros(n, dtype=np.uint8)
    cost = np.zeros(n, dtype=np.float64)
    if soft_costs is not None:
        price = getattr(soft_costs, "native_obstacle_cost", None)
        for i, row in enumerate(rows):
            if row[4]:
                soft[i] = 1
                cost[i] = (price(layer, tuple(row[2]), row[0]) if price is not None
                           else soft_costs.get((layer, row[2]), 0))
    return trunc, raw, skip, soft, cost


# A negotiated net's searches all see one fixed obstacle view plus its own
# growing tree (route._with_tree_wires marks that view as ``prefix``): its
# rows are built once per net, not once per pin.
_PREFIX: dict = {}


def _items(blockers, nl, net, soft_costs):
    """Per-layer blocker arrays in _ObstacleIndex order."""
    from . import RouteBox
    cacheable = (RouteBox, tuple)
    rows_cache = _ROWS
    if len(rows_cache) > _ROWS_LIMIT:
        rows_cache.clear()
    prefix = getattr(blockers, "prefix", None)
    offsets = [0]
    raws, truncs, skips, priced, costs = [], [], [], [], []
    for layer in range(nl):
        obstacles = blockers.get(layer, ())
        n = len(obstacles)
        if n:
            parts = None
            if prefix is not None:
                head = prefix.get(layer, ())
                key = (id(prefix), layer, len(head), net, id(soft_costs))
                cached = _PREFIX.get(key)
                if cached is None or cached[0] is not prefix or cached[1] is not soft_costs:
                    if len(_PREFIX) > 24:
                        _PREFIX.clear()
                    cached = (prefix, soft_costs, _layer_rows(
                        head, layer, net, soft_costs, rows_cache, cacheable))
                    _PREFIX[key] = cached
                if len(head) <= n:
                    tail = _layer_rows(obstacles[len(head):], layer, net, soft_costs,
                                       rows_cache, cacheable)
                    parts = tuple(np.concatenate((a, b)) for a, b in zip(cached[2], tail))
            if parts is None:
                parts = _layer_rows(obstacles, layer, net, soft_costs, rows_cache, cacheable)
            trunc, raw, skip, soft, cost = parts
            order = np.lexsort((np.arange(n), trunc[:, 0]))
            raws.append(raw[order])
            truncs.append(trunc[order])
            skips.append(skip[order])
            priced.append(soft[order])
            costs.append(cost[order])
        offsets.append(offsets[-1] + n)

    def cat(parts, shape, dtype):
        return (np.ascontiguousarray(np.concatenate(parts)) if parts
                else np.zeros(shape, dtype=dtype))
    return (np.asarray(offsets, dtype=np.int64), cat(raws, (0, 4), np.float64),
            cat(truncs, (0, 4), np.int64), cat(skips, (0,), np.uint8),
            cat(priced, (0,), np.uint8), cat(costs, (0,), np.float64))


def _ptr(array):
    return ctypes.c_void_p(array.ctypes.data) if array.size else ctypes.c_void_p(0)


def _arrays(starts, targets, anchor_points, terminal_points, xs, ys, layers, vias, unit,
            die_values, blockers, access, net, soft_costs, budget, edge_mode, region_boxes,
            corridor, wrong_way, edge_price_pitches, variant_cost, by_name):
    """The argument arrays of pijl_maze_search, in its order."""
    nl = len(layers)
    point_lists = (starts, targets, anchor_points, terminal_points)
    access_list = list(access)
    access_layer = np.asarray([l if type(l) is int else -1 for l, _ in access_list],
                              dtype=np.int64)
    access_rect = np.asarray([tuple(b)[:4] for _, b in access_list],
                             dtype=np.float64).reshape(-1, 4)
    (model_hdr, pad_layer, pad_off, pad_tall, pair_default, masters_off, masters,
     variant_extra, models, model_index) = _models(vias, layers, unit, by_name, variant_cost)
    n_models = len(models)
    item_off, item_raw, item_tr, item_skip, item_priced, item_cost = _items(
        blockers, nl, net, soft_costs)
    layer_i = np.asarray([(layer.direction == "HORIZONTAL",
                           max(0, round(layer.spacing * unit)),
                           round(2 * layer.pitch * unit),
                           round(layer.pitch * unit),
                           round(layer.pitch * unit),
                           round(layer.offset * unit)) for layer in layers],
                         dtype=np.int64).reshape(-1)
    layer_d = np.asarray([max(1, round(layer.width * unit)) / 2 for layer in layers],
                         dtype=np.float64)
    points = np.asarray([v for pts in point_lists for p in pts for v in p],
                        dtype=np.int64)
    xs_a = np.asarray(xs, dtype=np.int64)
    ys_a = np.asarray(ys, dtype=np.int64)
    rboxes = np.asarray(region_boxes, dtype=np.int64).reshape(-1)
    if corridor is not None:
        (cx0, cy0, cgx, cgy, cnx, cny), cells = corridor
    else:
        cx0 = cy0 = cnx = cny = 0
        cgx = cgy = 1
        cells = np.zeros(0, dtype=np.uint8)
    hdr = np.asarray([nl, len(xs), len(ys), *die_values, edge_mode, budget,
                      len(starts), len(targets), len(anchor_points), len(terminal_points),
                      len(access_list), n_models, len(region_boxes), corridor is not None,
                      cx0, cy0, cgx, cgy, cnx, cny,
                      int(__import__("pijl_silicon.route.geometry",
                                     fromlist=["x"]).OFFGRID_PIN_VIAS)], dtype=np.int64)
    dhdr = np.asarray([float(wrong_way), float(edge_price_pitches)], dtype=np.float64)
    arrays = (hdr, dhdr, xs_a, ys_a, layer_i, layer_d, points, item_off, item_raw, item_tr,
              item_skip, item_priced, item_cost, access_layer, access_rect, model_hdr,
              pad_layer, pad_off, pad_tall, pair_default, masters_off, masters,
              variant_extra, rboxes, cells)
    return arrays, models, model_index


def search(*, starts, targets, anchor_points, terminal_points, xs, ys, layers, vias, unit,
           die, blockers, access, net, soft_costs, region, max_expansions, edge_runs,
           wrong_way, edge_price_pitches, variant_cost, by_name):
    """Run the A* main loop natively.

    Returns ``None`` when this call isn't one the native loop reproduces (the
    caller then runs the Python loop), else ``(status, chain, pads,
    result)``: ``chain`` is the parent chain from the popped target back to
    a source, ``pads`` maps each chain vertex to its ``path_vias`` tuple and
    ``result`` is the :class:`Result`, open when a target was found.
    """
    if os.environ.get("PIJL_NATIVE") == "0":
        return None
    lib = _load()
    if lib is None:
        return None
    nl = len(layers)
    if any(layer.index != i or layer.direction not in ("HORIZONTAL", "VERTICAL")
           for i, layer in enumerate(layers)):
        return None
    if (soft_costs is not None and type(soft_costs) is not dict
            and not hasattr(soft_costs, "native_obstacle_cost")):
        return None
    if max_expansions is None:
        budget = -1
    else:
        if isinstance(max_expansions, float):
            if math.isinf(max_expansions) and max_expansions > 0:
                budget = -1
            elif math.isnan(max_expansions):
                return None
            else:
                budget = math.floor(max_expansions)
        else:
            budget = _int(max_expansions)
            if budget is None:
                return None
        if budget < 0:
            return None
    die_values = [_int(v) for v in die]
    if any(v is None for v in die_values):
        return None
    flat = _region(region) if region is not None else ([], None)
    if flat is None:
        return None
    region_boxes, corridor = flat
    point_lists = (starts, targets, anchor_points, terminal_points)
    for points in point_lists:
        for p in points:
            if any(type(v) is not int for v in p):
                return None
    if any(type(v) is not int for v in xs) or any(type(v) is not int for v in ys):
        return None
    edge_mode = 0 if edge_runs is True else (1 if edge_runs == "ban" else 2)

    try:
        arrays, models, model_index = _arrays(
            starts, targets, anchor_points, terminal_points, xs, ys, layers, vias, unit,
            die_values, blockers, access, net, soft_costs, budget, edge_mode, region_boxes,
            corridor, wrong_way, edge_price_pitches, variant_cost, by_name)
    except Exception:
        # Anything these arrays can't hold (odd blocker or via shapes) is left
        # to the Python loop, which reports it exactly as before.
        return None
    handle = lib.pijl_maze_search(*(_ptr(a) for a in arrays))
    result = Result(lib, handle, arrays, models, model_index)
    status = lib.pijl_maze_status(handle)
    goal_cost = ctypes.c_double(0)
    result.expansions = lib.pijl_maze_info(handle, ctypes.byref(goal_cost))
    result.cost = goal_cost.value
    if status != FOUND:
        result.close()
        return status, None, None, result
    length = lib.pijl_maze_chain_len(handle)
    total = lib.pijl_maze_pad_total(handle)
    chain = np.zeros(3 * length, dtype=np.int64)
    counts = np.zeros(length, dtype=np.int64)
    pads = np.zeros(5 * max(total, 1), dtype=np.int64)
    lib.pijl_maze_fill(handle, _ptr(chain), _ptr(counts), _ptr(pads))
    vertices = [tuple(v) for v in chain.reshape(-1, 3).tolist()]
    flat_pads = pads.reshape(-1, 5).tolist()
    snapshot = {}
    offset = 0
    for vertex, count in zip(vertices, counts.tolist()):
        snapshot[vertex] = tuple((p[0], tuple(p[1:])) for p in flat_pads[offset:offset + count])
        offset += count
    return status, vertices, snapshot, result


class Result:
    """A finished native search, kept open so the code after the search
    (bend repair, via master choice) asks the same predicates natively.
    Each method returns ``NotImplemented`` for a query it can't answer; the
    caller then uses the Python predicate."""

    def __init__(self, lib, handle, arrays, models, model_index):
        self._lib = lib
        self._handle = handle
        self._arrays = arrays  # the C++ side points into these
        self._models = models
        self._index = model_index
        self._penalty = ctypes.c_double(0)

    def close(self):
        if self._handle is not None:
            self._lib.pijl_maze_free(self._handle)
            self._handle = None

    def __del__(self):
        self.close()

    @staticmethod
    def _vertex(v):
        if len(v) != 3 or any(type(c) is not int for c in v):
            return None
        return np.asarray(v, dtype=np.int64)

    @staticmethod
    def _pads(prior):
        flat = []
        for layer, box in prior:
            box = tuple(box)
            if type(layer) is not int or len(box) != 4 or any(type(c) is not int for c in box):
                return None
            flat.extend((layer, *box))
        return np.asarray(flat, dtype=np.int64)

    def edge(self, a, b):
        va, vb = self._vertex(a), self._vertex(b)
        if va is None or vb is None:
            return NotImplemented
        found = self._lib.pijl_maze_edge(self._handle, _ptr(va), _ptr(vb),
                                         ctypes.byref(self._penalty))
        if found == -2:
            return NotImplemented
        return self._penalty.value if found == 1 else None

    def via_model(self, model, a, b, prior):
        index = self._index.get(id(model))
        va, vb, pads = self._vertex(a), self._vertex(b), self._pads(prior)
        if index is None or va is None or vb is None or pads is None:
            return NotImplemented
        found = self._lib.pijl_maze_via_model(self._handle, index, _ptr(va), _ptr(vb),
                                              _ptr(pads), len(pads) // 5,
                                              ctypes.byref(self._penalty))
        if found == -2:
            return NotImplemented
        return self._penalty.value if found == 1 else None

    def via_choice(self, a, b, prior):
        va, vb, pads = self._vertex(a), self._vertex(b), self._pads(prior)
        if va is None or vb is None or pads is None:
            return NotImplemented
        found = self._lib.pijl_maze_via_choice(self._handle, _ptr(va), _ptr(vb), _ptr(pads),
                                               len(pads) // 5, ctypes.byref(self._penalty))
        if found == -2:
            return NotImplemented
        return None if found < 0 else (self._penalty.value, self._models[found])


if __name__ == "__main__":
    path = build()
    _load()
    print(path)
