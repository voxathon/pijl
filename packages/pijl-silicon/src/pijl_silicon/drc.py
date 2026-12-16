"""Deterministic, pure-Python + numpy design-rule checking for pijl-silicon.

Geometry is represented on a nanometre integer grid.  A layer is an iterable of
integer axis-aligned rectangles ``(x0, y0, x1, y1)``.  Rectangle and Manhattan
polygon edges are checked directly in numpy: no shapely / KLayout dependency.
The public ``check`` API accepts ``{layer_name: rectangles}`` and returns JSON
serialisable diagnostics with stable ordering.

Rule decks use pijl-silicon's readable text format (also JSON-compatible)::

    rule M1.1 width metal1 230
    rule M1.2 spacing metal1 metal1 230 touching_ok
    rule M1.3 area metal1 144400 230
    rule V1.3 surround v1 metal1 60 40
    rule M1.2 spacing metal1 metal1 230 touching_illegal allm1

Distances are in nanometres in the deck.  Values are converted from Magic in
the deck generator; the checker itself does not read PDK files.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
from typing import Any, Iterable, Mapping, Sequence

import numpy as np


@dataclass(frozen=True)
class Rule:
    """One DRC rule; fields are intentionally small and text-serialisable."""

    name: str
    kind: str
    layers: tuple[str, ...] = ()
    value: int = 0
    value2: int = 0
    qualifier: str = ""
    message: str = ""
    selectors: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "layers": list(self.layers),
            "value": self.value,
            "value2": self.value2,
            "qualifier": self.qualifier,
            "message": self.message,
            "selectors": list(self.selectors),
        }


@dataclass
class Deck:
    """A validated collection of rules with a stable name."""

    name: str
    rules: list[Rule] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "rules": [r.as_dict() for r in self.rules]}

    @classmethod
    def from_dict(cls, obj: Mapping[str, Any]) -> "Deck":
        return cls(
            name=str(obj.get("name", "")),
            rules=[
                Rule(
                    name=str(r["name"]),
                    kind=str(r["kind"]),
                    layers=tuple(r.get("layers", ())),
                    value=int(r.get("value", 0)),
                    value2=int(r.get("value2", 0)),
                    qualifier=str(r.get("qualifier", "")),
                    message=str(r.get("message", "")),
                    selectors=tuple(r.get("selectors", ())),
                )
                for r in obj.get("rules", ())
            ],
        )


def parse_rects(value: Any) -> np.ndarray:
    """Return an ``(N, 4)`` int64 rectangle array, dropping empty shapes."""
    a = np.asarray(value, dtype=np.int64)
    if a.size == 0:
        return np.empty((0, 4), dtype=np.int64)
    if a.ndim == 1 and a.size == 4:
        a = a.reshape(1, 4)
    if a.ndim != 2 or a.shape[1] != 4:
        raise ValueError("rectangles must have shape (N, 4) in nm")
    # Normalise reversed corners, then discard zero-area shapes.
    x0 = np.minimum(a[:, 0], a[:, 2])
    x1 = np.maximum(a[:, 0], a[:, 2])
    y0 = np.minimum(a[:, 1], a[:, 3])
    y1 = np.maximum(a[:, 1], a[:, 3])
    out = np.column_stack((x0, y0, x1, y1)).astype(np.int64, copy=False)
    keep = (out[:, 2] > out[:, 0]) & (out[:, 3] > out[:, 1])
    return out[keep]


def rectangles_from_polygons(polygons: Any) -> np.ndarray:
    """Orthogonal polygon rectangles -> rectangles.

    The input is a sequence of ``(layer, polygon)`` or a mapping layer ->
    polygons.  A polygon is an Nx2 vertex array.  Manhattan polygons are
    decomposed by the horizontal scanline strip method; non-Manhattan edges
    are rejected rather than silently rasterised.  This keeps the checker
    useful before the stage-0 GDS reader exists and is exact for the cell /
    layout geometry used by the PDKs.
    """
    result: list[tuple[str, tuple[int, int, int, int]]] = []

    def consume(layer: str, poly: Any) -> None:
        p = np.asarray(poly, dtype=np.int64)
        if p.size == 0:
            return
        if p.ndim == 2 and p.shape[1] == 4 and p.shape[0] == 1:
            result.append((layer, tuple(int(x) for x in p[0])))
            return
        if p.ndim != 2 or p.shape[1] != 2:
            raise ValueError("polygon must have shape (N, 2)")
        # Remove repeated closing vertex and consecutive duplicate vertices.
        if len(p) > 1 and np.array_equal(p[0], p[-1]):
            p = p[:-1]
        if len(p) == 0:
            return
        nxt = np.roll(p, -1, axis=0)
        dx = nxt[:, 0] - p[:, 0]
        dy = nxt[:, 1] - p[:, 1]
        if np.any((dx != 0) & (dy != 0)):
            raise ValueError("non-Manhattan polygon edge (nm integer grid required)")
        ys = np.unique(p[:, 1])
        for ya, yb in zip(ys[:-1], ys[1:]):
            if yb <= ya:
                continue
            # Horizontal edges at strip boundaries define crossings.  Use the
            # midpoint y to make the crossing selection unambiguous.
            ym = yb  # half-open strips [ya, yb)
            xs: list[int] = []
            for i in range(len(p)):
                x1, y1 = int(p[i, 0]), int(p[i, 1])
                x2, y2 = int(nxt[i, 0]), int(nxt[i, 1])
                if x1 == x2 and min(y1, y2) <= ya and max(y1, y2) >= yb:
                    xs.append(x1)
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                if xs[i + 1] > xs[i]:
                    result.append((layer, (xs[i], int(ya), xs[i + 1], int(yb))))

    if isinstance(polygons, Mapping):
        for layer, polys in polygons.items():
            # A mapping value can be a single Nx2 polygon or a list of them.
            arr = np.asarray(polys) if not isinstance(polys, (list, tuple)) else polys
            if len(arr) and isinstance(arr[0], (list, tuple, np.ndarray)):
                first = np.asarray(arr[0])
                if first.ndim == 2 and first.shape[1] == 2:
                    for poly in arr:
                        consume(str(layer), poly)
                else:
                    consume(str(layer), arr)
            else:
                consume(str(layer), arr)
    else:
        for item in polygons:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                raise ValueError("expected iterable of (layer, polygon)")
            consume(str(item[0]), item[1])
    if not result:
        return np.empty((0, 4), dtype=np.int64)
    return parse_rects([r for _, r in result])


def _merge_layer(rects: np.ndarray) -> np.ndarray:
    """Merge touching/overlapping Manhattan rectangles into disjoint pieces.

    A strip decomposition followed by run merging is exact for the DRC
    operations needed here.  Output rectangles are disjoint, which is what
    makes spacing checks independent of how a designer drew the shapes.
    """
    if len(rects) == 0:
        return np.empty((0, 4), dtype=np.int64)
    r = parse_rects(rects)
    xs = np.unique(np.concatenate((r[:, 0], r[:, 2])))
    ys = np.unique(np.concatenate((r[:, 1], r[:, 3])))
    if len(xs) < 2 or len(ys) < 2:
        return r
    pieces: list[tuple[int, int, int, int]] = []
    for yi in range(len(ys) - 1):
        y0, y1 = int(ys[yi]), int(ys[yi + 1])
        active = r[(r[:, 1] <= y0) & (r[:, 3] >= y1)]
        if len(active) == 0:
            continue
        xs_for_y = np.unique(np.concatenate((active[:, 0], active[:, 2])))
        intervals = []
        for xi in range(len(xs_for_y) - 1):
            xa, xb = int(xs_for_y[xi]), int(xs_for_y[xi + 1])
            if np.any((active[:, 0] <= xa) & (active[:, 2] >= xb)):
                if intervals and intervals[-1][1] == xa:
                    intervals[-1] = (intervals[-1][0], xb)
                else:
                    intervals.append((xa, xb))
        for xa, xb in intervals:
            pieces.append((xa, y0, xb, y1))
    out = np.asarray(pieces, dtype=np.int64)
    # Vertical merge identical x-intervals when adjacent in y.
    if len(out) < 2:
        return out
    out = out[np.lexsort((out[:, 1], out[:, 0], out[:, 2]))]
    merged: list[list[int]] = []
    for x0, y0, x1, y1 in out:
        if merged:
            p = merged[-1]
            if p[0] == x0 and p[2] == x1 and p[3] == y0:
                p[3] = int(y1)
                continue
        merged.append([int(x0), int(y0), int(x1), int(y1)])
    return np.asarray(merged, dtype=np.int64)


def _bbox(box: Sequence[int]) -> list[int]:
    return [int(v) for v in box]


def _diag(rule: Rule, box: Sequence[int], value: int | None = None,
          message: str | None = None) -> dict[str, Any]:
    v = int(rule.value if value is None else value)
    return {
        "rule": rule.name,
        "kind": rule.kind,
        "layers": list(rule.layers),
        "message": message or rule.message or f"{rule.kind} violation",
        "box": _bbox(box),
        "value": v,
        "limit": int(rule.value),
    }


def _pairs(a: np.ndarray, b: np.ndarray, same: bool) -> Iterable[tuple[int, int]]:
    """Candidate overlapping/touching-ish pairs from bounding boxes."""
    if len(a) == 0 or len(b) == 0:
        return
    for i in range(len(a)):
        if same:
            js = range(i + 1, len(b))
        else:
            js = range(len(b))
        extra = 100000000
        for j in js:
            # broad phase: cheap and exact box intersection expanded by max
            # possible spacing (26-bit nm makes this effectively unlimited but
            # still avoids all-pairs work on sparse layers).
            if a[i, 2] + extra <= b[j, 0] or b[j, 2] + extra <= a[i, 0]:
                continue
            if a[i, 3] + extra <= b[j, 1] or b[j, 3] + extra <= a[i, 1]:
                continue
            yield i, j


def _overlap_pair(a: np.ndarray, b: np.ndarray) -> tuple[int, int, int, int]:
    x0 = max(int(a[0]), int(b[0]))
    y0 = max(int(a[1]), int(b[1]))
    x1 = min(int(a[2]), int(b[2]))
    y1 = min(int(a[3]), int(b[3]))
    if x1 > x0 and y1 > y0:
        return (x0, y0, x1, y1)
    # For spacing diagonal corner, report the bridge box between nearest points.
    if x1 <= x0 and y1 <= y0:
        return (min(int(a[2]), int(b[2])), min(int(a[3]), int(b[3])),
                max(int(a[0]), int(b[0])), max(int(a[1]), int(b[1])))
    if x1 <= x0:
        return (min(int(a[2]), int(b[2])), y0,
                max(int(a[0]), int(b[0])), y1)
    return (x0, min(int(a[3]), int(b[3])), x1, max(int(a[1]), int(b[1])))


def _dist_rects(a: np.ndarray, b: np.ndarray) -> tuple[int, bool]:
    """Manhattan distance and whether interiors overlap/touch."""
    dx = max(int(a[0]) - int(b[2]), int(b[0]) - int(a[2]), 0)
    dy = max(int(a[1]) - int(b[3]), int(b[1]) - int(a[3]), 0)
    if dx == 0 and dy == 0:
        # touches or overlaps
        return 0, True
    if dx == 0 or dy == 0:
        return max(dx, dy), False
    # Euclidean corner distance is floored only for reporting; DRC compares
    # Manhattan spacing in this first slice (Magic spacing is box/edge based).
    return int(dx + dy), False


def _layer_rects(layers: Mapping[str, Any], selector: str) -> np.ndarray:
    """Resolve a deck selector against named layers or ``name:datatype`` keys.

    A bare name matches the exact name, ``name:<any>`` and an alias ending in
    ``__name`` or ``_name`` (except overly broad suffix matches).  ``*`` and
    ``suffix*``/``*prefix`` wildcards are supported.  Aliased layer groups are
    resolved by the deck translator; the checker does not hard-code a PDK.
    """
    names = [s.strip() for s in selector.split(",") if s.strip()]
    chunks = []
    for name in names:
        matched = False
        for key, val in layers.items():
            key_name = key.rsplit(":", 1)[0] if ":" in key else key
            base = key_name.rsplit("__", 1)[-1]
            hit = False
            if name == "*":
                hit = True
            elif name.endswith("*"):
                hit = key_name.startswith(name[:-1]) or base.startswith(name[:-1])
            elif name.startswith("*"):
                hit = key_name.endswith(name[1:]) or base.endswith(name[1:])
            elif key == name or key_name == name or base == name:
                hit = True
            elif ":" not in name and key_name == name:
                hit = True
            if hit:
                chunks.append(parse_rects(val))
                matched = True
        if not matched:
            # Strip a trailing slash suffix in deck expressions like v1/m1:
            # apply selector only to keys carrying that suffix is handled by
            # the deck translator; keep no false positive here.
            pass
    if not chunks:
        return np.empty((0, 4), dtype=np.int64)
    return _merge_layer(np.concatenate(chunks, axis=0))

def check_width(rule: Rule, layer: np.ndarray) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    lim = rule.value
    for r in layer:
        w = min(int(r[2] - r[0]), int(r[3] - r[1]))
        if w < lim:
            out.append(_diag(rule, r, w))
    return out


def check_area(rule: Rule, layer: np.ndarray) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    lim = rule.value
    for r in layer:
        area = int(r[2] - r[0]) * int(r[3] - r[1])
        if area < lim:
            out.append(_diag(rule, r, area))
    return out


def check_spacing(rule: Rule, a: np.ndarray, b: np.ndarray,
                  same: bool) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    lim = rule.value
    for i, j in _pairs(a, b, same):
        d, touch = _dist_rects(a[i], b[j])
        if touch:
            if rule.qualifier == "touching_ok":
                continue
            if rule.qualifier == "touching_illegal":
                out.append(_diag(rule, _overlap_pair(a[i], b[j]), 0))
                continue
            # default spacing: overlapping/touching is a violation
            out.append(_diag(rule, _overlap_pair(a[i], b[j]), 0))
            continue
        if d < lim:
            out.append(_diag(rule, _overlap_pair(a[i], b[j]), d))
    return out


def check_surround(rule: Rule, a: np.ndarray, b: np.ndarray,
                   same: bool) -> list[dict[str, Any]]:
    """Enclosure: every shape on the enclosed layer must be inside/overlapped by
    a shape on the enclosing layer with at least the given margin.  For
    directional rules the two values are compared against opposite sides."""
    out: list[dict[str, Any]] = []
    lim = rule.value
    lim2 = rule.value2
    for r in a:
        # find enclosing candidates
        cand = b[(b[:, 0] <= r[0]) & (b[:, 1] <= r[1]) &
                 (b[:, 2] >= r[2]) & (b[:, 3] >= r[3])] if len(b) else b
        if len(cand) == 0:
            if rule.qualifier in ("absence_illegal", "absence_ok", "absence_okay"):
                out.append(_diag(rule, r, 0, "shape is not enclosed by any target shape"))
            else:
                out.append(_diag(rule, r, 0, "shape is not enclosed by any target shape"))
            continue
        ok = False
        best = {}
        for c in cand:
            margins = (int(r[0] - c[0]), int(r[1] - c[1]),
                       int(c[2] - r[2]), int(c[3] - r[3]))
            need = [lim, lim, lim, lim]
            if lim2:
                # directional: one direction has lim2, the other/opposite lim.
                need = [lim, lim2, lim, lim2]
            if all(m >= n for m, n in zip(margins, need)):
                ok = True
                break
            best = dict(enumerate(margins))
        if not ok:
            out.append(_diag(rule, r, min(best.values()) if best else 0,
                             "insufficient enclosure"))
    return out


_KIND_ALIASES = {
    "width": "width",
    "spacing": "spacing",
    "area": "area",
    "surround": "surround",
    "enclosure": "surround",
}


def _parse_rule_line(line: str) -> Rule | None:
    """Parse one deck line: ``rule <name> <kind> [layers...] <value> ...``."""
    line = line.strip()
    if not line or line.startswith("#") or line.lower().startswith("format "):
        return None
    import shlex
    try:
        tok = shlex.split(line)
    except ValueError as exc:
        raise ValueError(f"bad deck line: {line}") from exc
    if tok[0].lower() == "rule":
        tok = tok[1:]
    if len(tok) < 4:
        raise ValueError(f"unrecognised rule line: {line}")
    name, kind = tok[0], _KIND_ALIASES.get(tok[1].lower(), tok[1].lower())
    rest = tok[2:]
    nlayers = 2 if kind in ("spacing", "surround") else 1
    layers: list[str] = []
    nums: list[int] = []
    qualifier = ""
    selectors: list[str] = []
    message = ""
    for t in rest:
        if t in ("touching_ok", "touching_illegal", "corner_ok", "surround_ok",
                 "absence_ok", "absence_okay", "absence_illegal", "directional"):
            qualifier = t
        elif len(layers) < nlayers:
            layers.append(t)
        elif t.isdigit() or (t.startswith("-") and t[1:].isdigit()):
            nums.append(int(t))
        elif nums:
            if t.startswith('"') or " " in t:
                message = t
            else:
                selectors.append(t)
        else:
            message = (message + " " + t).strip() if message else t
    value = nums[0] if nums else 0
    value2 = nums[1] if len(nums) > 1 else 0
    return Rule(name=name, kind=kind, layers=tuple(layers), value=value,
                value2=value2, qualifier=qualifier, message=message,
                selectors=tuple(selectors))

def parse_deck(text: str, name: str = "") -> Deck:
    """Parse pijl-silicon's readable text deck format."""
    stripped = text.lstrip()
    if stripped.startswith("{"):
        return Deck.from_dict(json.loads(stripped))
    rules: list[Rule] = []
    for raw in text.splitlines():
        r = _parse_rule_line(raw)
        if r is not None:
            rules.append(r)
    return Deck(name=name, rules=rules)


def dump_deck(deck: Deck) -> str:
    lines = [f"# pijl-silicon DRC deck: {deck.name}", "format pijl-drc 1"]
    for r in deck.rules:
        bits = ["rule", r.name, r.kind, *r.layers, str(r.value)]
        if r.value2:
            bits.append(str(r.value2))
        if r.qualifier:
            bits.append(r.qualifier)
        if r.selectors:
            bits.extend(r.selectors)
        if r.message:
            bits.append(json.dumps(r.message))
        lines.append(" ".join(bits))
    return "\n".join(lines) + "\n"


def check(deck: Deck | str, layers: Mapping[str, Any] | Iterable[tuple[str, Any]],
          *, allow_unresolved: bool = False) -> dict[str, Any]:
    """Run a deck and return deterministic JSON diagnostics.

    ``layers`` may map names to rectangles/polygons, or be an iterable of
    ``(layer_name, polygon_or_rect)``.  Absolute coordinates are nanometres.
    """
    if isinstance(deck, str):
        deck = parse_deck(deck)
    if not isinstance(layers, Mapping):
        by_layer: dict[str, list[Any]] = {}
        for lname, shape in layers:
            by_layer.setdefault(str(lname), []).append(shape)
        norm: dict[str, Any] = {}
        for lname, shapes in by_layer.items():
            ra = []
            for s in shapes:
                p = np.asarray(s)
                if p.ndim == 2 and p.shape[1] == 4 and p.shape[0] == 1:
                    ra.append(tuple(int(v) for v in p[0]))
                elif isinstance(s, (list, tuple)) and len(s) == 4 and all(
                        isinstance(v, (int, np.integer)) for v in s):
                    ra.append(tuple(int(v) for v in s))
                else:
                    ra.append(rectangles_from_polygons([(lname, s)]))
            chunks = []
            for x in ra:
                if isinstance(x, np.ndarray):
                    chunks.append(x)
                elif x:
                    chunks.append(parse_rects([x]))
            norm[lname] = np.concatenate(chunks, axis=0) if chunks else np.empty((0, 4), dtype=np.int64)
        layers = norm
    assert isinstance(layers, Mapping)
    prepared: dict[str, np.ndarray] = {}
    for key in layers:
        val = layers[key]
        if isinstance(val, np.ndarray) and val.ndim == 2 and val.shape[1] == 2:
            val = rectangles_from_polygons({str(key): val})
        prepared[str(key)] = _merge_layer(parse_rects(val))

    diagnostics: list[dict[str, Any]] = []
    metrics: list[dict[str, Any]] = []
    for rule in deck.rules:
        if rule.kind not in ("width", "spacing", "area", "surround"):
            if not allow_unresolved:
                raise ValueError(f"unsupported rule kind in deck: {rule.kind}")
            metrics.append({"rule": rule.name, "unsupported": rule.kind})
            continue
        la = _layer_rects(prepared, rule.layers[0]) if rule.layers else np.empty((0, 4), dtype=np.int64)
        found: list[dict[str, Any]] = []
        if rule.kind == "width":
            found = check_width(rule, la)
        elif rule.kind == "area":
            found = check_area(rule, la)
        elif rule.kind == "spacing":
            lb = _layer_rects(prepared, rule.layers[1]) if len(rule.layers) > 1 else la
            same = len(rule.layers) < 2 or rule.layers[0].split(",")[0] == rule.layers[1].split(",")[0]
            # same only when exactly one selector on each side is identical
            same = (len(rule.layers) > 1 and rule.layers[0] == rule.layers[1]) or len(rule.layers) < 2
            found = check_spacing(rule, la, lb, same)
        elif rule.kind == "surround":
            lb = _layer_rects(prepared, rule.layers[1]) if len(rule.layers) > 1 else np.empty((0, 4), dtype=np.int64)
            found = check_surround(rule, la, lb, False)
        diagnostics.extend(found)
        metrics.append({"rule": rule.name, "kind": rule.kind, "violations": len(found)})

    # Stable order: rule, then box, then value/message.
    diagnostics.sort(key=lambda d: (d["rule"], d["box"], d["value"], d["message"]))
    return {
        "format": "pijl-silicon-drc",
        "version": 1,
        "deck": deck.name,
        "ok": not diagnostics,
        "violations": diagnostics,
        "metrics": metrics,
    }


__all__ = [
    "Rule", "Deck", "parse_rects", "rectangles_from_polygons", "parse_deck",
    "dump_deck", "check", "check_width", "check_spacing", "check_surround",
    "check_area",
]



def check_layers(deck: Deck | str, shapes: Mapping[Any, Any] | Iterable[Any],
                 *, allow_unresolved: bool = False) -> dict[str, Any]:
    """Stage-1 CLI/PDK handoff: check layer/datatype-keyed geometry.

    ``shapes`` accepts the core contract's mapping (keys are layer names,
    ``(layer, datatype)`` pairs or layer objects) and also a list of shape
    records.  Records may be ``(layer, polygon_or_rect)``, dictionaries with
    ``layer``/``datatype``/``points`` (or ``rect``/``bbox``), or ``(layer,
    datatype, polygon_or_rect)``.  Coordinates are integer database units;
    ``dbu_um`` and ``deck_unit_um`` (default 0.001) scale the rule values to
    that grid explicitly.  No global PDK or I/O import is required.
    """
    if not isinstance(shapes, Mapping):
        by_layer: dict[str, list[Any]] = {}
        for item in shapes:
            if isinstance(item, Mapping):
                name = item.get("layer", item.get("name", ""))
                dt = item.get("datatype")
                geom = item.get("rect", item.get("bbox", item.get("points", item.get("polygon"))))
                if isinstance(name, (tuple, list)):
                    name = name[0]
                key = f"{name}:{dt}" if dt is not None else str(name)
                by_layer.setdefault(key, []).append(geom)
            elif isinstance(item, (tuple, list)) and len(item) == 3:
                by_layer.setdefault(f"{item[0]}:{item[1]}", []).append(item[2])
            else:
                name, geom = item
                by_layer.setdefault(str(name), []).append(geom)
    else:
        by_layer = {}
        for key, geom in shapes.items():
            if isinstance(key, (tuple, list)):
                key = f"{key[0]}:{key[1]}"
            elif hasattr(key, "name"):
                key = str(key.name)
            by_layer[str(key)] = list(geom) if isinstance(geom, (list, tuple)) and not isinstance(geom, np.ndarray) else geom
    # Resolve a selector against named layer/datatype keys.  ``layer:dt`` is
    # exact; a bare layer matches all its datatypes and common ``layer__dt``.
    normalized = {}
    for key, value in by_layer.items():
        if isinstance(value, np.ndarray) and value.ndim == 2 and value.shape[1] == 2:
            value = rectangles_from_polygons({key: value})
        elif isinstance(value, (list, tuple)) and value and isinstance(value[0], (list, tuple, np.ndarray)):
            # list of polygon vertices vs list of shapes
            try:
                arr = np.asarray(value)
                if arr.ndim == 2 and arr.shape[1] == 2:
                    value = rectangles_from_polygons({key: value})
                else:
                    chunks = [rectangles_from_polygons({key: [v]}) if np.asarray(v).ndim == 2 and np.asarray(v).shape[1] == 2 else parse_rects(v) for v in value]
                    value = np.concatenate(chunks, axis=0) if chunks else np.empty((0, 4), dtype=np.int64)
            except (ValueError, IndexError):
                pass
        normalized[key] = value
    return check(deck, normalized, allow_unresolved=allow_unresolved)
