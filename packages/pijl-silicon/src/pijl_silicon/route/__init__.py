"""Deterministic, gridded routing for placed DEF.

The router consumes the lossless DEF model from :mod:`pijl_silicon.io.def` and
LEF technology data from the selected pinned PDK.  It routes Manhattan paths
on routing layers, inserts explicit vias at layer changes, and checks that
both ends of every net are electrically reachable.  A net which cannot be
routed is reported as an error; no zero-length or dangling path is presented
as a completed connection.

This is a routing implementation, not a DRC/LVS oracle.  ``metrics`` reports
wire length and via count from the emitted geometry only; DRC and LVS remain
null until independently run by their respective owners.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import copy
import json
import os
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from importlib import import_module

def_io = import_module("pijl_silicon.io.def")
from ..io import lef as lef_io


class RouteError(ValueError):
    """An unroutable or malformed placed-DEF input."""


@dataclass(frozen=True, slots=True)
class RoutingLayer:
    name: str
    index: int
    direction: str
    pitch: float
    offset: float
    width: float
    spacing: float


@dataclass(frozen=True, slots=True, order=True)
class Point:
    layer: int
    x: int
    y: int


@dataclass(frozen=True, slots=True)
class Via:
    name: str
    lower: str
    upper: str
    cut: str
    x: int
    y: int


@dataclass(slots=True)
class RoutedNet:
    name: str
    connections: tuple[tuple[str, str], ...]
    points: tuple[Point, ...] = ()
    vias: tuple[Via, ...] = ()


@dataclass(slots=True)
class RouteResult:
    document: def_io.DEFDocument
    pdk: str
    seed: int
    nets: tuple[RoutedNet, ...]
    layers: tuple[RoutingLayer, ...]
    metrics: dict[str, object]

    def json(self) -> str:
        """Canonical, human-readable routing report (LF line endings)."""
        return json.dumps(self.as_dict(), indent=2, sort_keys=True,
                          ensure_ascii=False, allow_nan=False) + "\n"

    def as_dict(self) -> dict[str, object]:
        return {
            "design": self.document.design,
            "pdk": self.pdk,
            "seed": self.seed,
            "units_per_micron": self.document.units_per_micron,
            "layers": [{"name": x.name, "index": x.index,
                        "direction": x.direction, "pitch_um": x.pitch,
                        "offset_um": x.offset, "width_um": x.width,
                        "spacing_um": x.spacing} for x in self.layers],
            "nets": [{"name": n.name,
                      "connections": [list(c) for c in n.connections],
                      "points": [{"layer": self.layers[p.layer].name,
                                  "x": p.x, "y": p.y} for p in n.points],
                      "vias": [{"name": v.name, "x": v.x, "y": v.y,
                                "lower": v.lower, "upper": v.upper,
                                "cut": v.cut} for v in n.vias]}
                     for n in self.nets],
            "metrics": dict(self.metrics),
        }


def _statement_text(keyword: str, *args: object) -> def_io.Statement:
    """Build one statement using the shared DEF token representation."""
    from ..io.syntax import Token
    values = [keyword, *(str(x) for x in args), ";"]
    return def_io.Statement(items=[Token(x) for x in values])


def _replace_net(doc: def_io.DEFDocument, net: def_io.DEFNet,
                 points: Sequence[Point], layers: Sequence[RoutingLayer],
                 vias: Sequence[Via] = ()) -> None:
    """Replace only ROUTED/SHIELD/NEW routing on a net, retaining its pins.

    Existing routing is not silently combined with a newly generated route.
    A placed input with existing routes is rejected by :func:`route` instead;
    this helper consequently handles ordinary unrouted DEF nets only.
    """
    statement = net.statement
    old = statement.tokens
    cut = len(old)
    words = def_io.DEFDocument._words(statement)
    for i, word in enumerate(words):
        if word in {"ROUTED", "FIXED", "COVER", "SHIELD"}:
            # Token indices differ only by the trailing semicolon, so find the
            # exact token rather than guessing at source formatting.
            for j, token in enumerate(old):
                if token.text == word:
                    cut = j
                    break
            break
    prefix = [t for t in old[:cut] if t.text != ";"]
    items: list[object] = list(prefix)
    if points:
        # Emit one continuous orthogonal path, switching layers with a NEW
        # via.  ``*`` retains the preceding coordinate in DEF.
        items.extend([def_io.Token("+"), def_io.Token("ROUTED"),
                      def_io.Token(layers[points[0].layer].name)])
        previous = points[0]
        items.extend(_point_tokens(previous, previous, layers))
        for point in points[1:]:
            if point.layer != previous.layer:
                via = next((v for v in vias if v.x == point.x and v.y == point.y
                            and v.upper == layers[max(point.layer, previous.layer)].name), None)
                if via is None:
                    raise RouteError(f"missing via model at {point}")
                # DEF route syntax puts the fixed via master after the shared
                # coordinate and starts the following layer with NEW.
                items.extend([def_io.Token(via.name), def_io.Token("+"),
                              def_io.Token("NEW"), def_io.Token(layers[point.layer].name)])
            items.extend(_point_tokens(point, previous, layers))
            previous = point
    items.append(def_io.Token(";"))
    statement.items = items  # type: ignore[assignment]


def _point_tokens(point: Point, previous: Point,
                  layers: Sequence[RoutingLayer]) -> list[object]:
    from ..io.syntax import Token
    x = "*" if point.x == previous.x else str(point.x)
    y = "*" if point.y == previous.y else str(point.y)
    return [Token("("), Token(x), Token(y), Token(")")]


def _layer_models(pdk) -> tuple[RoutingLayer, ...]:
    """Read routing pitches/directions from the actual technology LEF.

    The LEF parser is intentionally reused for macro/pin geometry, while the
    small technology scanner below also handles its non-macro layer blocks.
    Only explicit ROUTING layers are accepted; no process is guessed.
    """
    text = Path(pdk.tech_lef_path).read_text(encoding="utf-8")
    lines = text.splitlines()
    models: list[RoutingLayer] = []
    i = 0
    while i < len(lines):
        raw = lines[i].strip()
        fields = raw.split()
        # Technology LEF has bare ``LAYER name`` blocks, but property
        # declarations also start with LAYER (e.g. ``LAYER X STRING ;``).
        # Only the former is a layer definition.
        if raw.startswith("LAYER ") and len(fields) == 2:
            name = fields[1]
            body: list[str] = []
            j = i + 1
            while j < len(lines) and lines[j].strip() != "END " + name:
                body.append(lines[j].strip())
                j += 1
            if any(x.split()[:2] == ["TYPE", "ROUTING"] for x in body):
                def value(key: str, default: str | None = None) -> str | None:
                    for line in body:
                        bits = line.split()
                        if bits and bits[0] == key and len(bits) > 1:
                            return bits[1]
                    return default
                direction = value("DIRECTION")
                pitches = _technology_values(body, "PITCH")
                offsets = _technology_values(body, "OFFSET") or ["0"]
                width = value("WIDTH", value("MINWIDTH"))
                spacing = value("SPACING", "0")
                if (direction not in {"HORIZONTAL", "VERTICAL"} or not pitches
                        or width is None):
                    raise RouteError(f"incomplete routing layer {name} in {pdk.tech_lef_path}")
                # LEF permits separate X and Y values (IHP uses both).  A
                # horizontal layer's tracks vary in Y, hence its Y pitch is
                # the second value; a vertical layer uses the X pitch.
                axis = 1 if direction == "HORIZONTAL" else 0
                pitch = pitches[min(axis, len(pitches) - 1)]
                offset = offsets[min(axis, len(offsets) - 1)]
                models.append(RoutingLayer(name, len(models), direction,
                                           float(pitch), float(offset), float(width),
                                           float(spacing)))
            i = j
        i += 1
    if len(models) < 2:
        raise RouteError(f"technology {pdk.tech_lef_path} has fewer than two routing layers")
    return tuple(models)


def _technology_values(body: Sequence[str], key: str) -> list[str]:
    """Values of one simple technology-LEF statement, without its semicolon."""
    for line in body:
        bits = line.rstrip(";").split()
        if bits and bits[0].upper() == key:
            return bits[1:]
    return []


def _macro_geometry(pdk) -> dict[str, object]:
    return {m.name: m for m in lef_io.read(pdk.cell_lef_path).macros}


def _transform(x: float, y: float, orientation: str) -> tuple[float, float]:
    # DEF orientation is the placement transform, not a post-placement extra
    # rotation.  These formulas agree with the I/O/render convention.
    return {
        "N": (x, y), "S": (-x, -y), "E": (-y, x), "W": (y, -x),
        "FN": (x, -y), "FS": (-x, y), "FE": (y, x), "FW": (-y, -x),
    }[orientation]


def _pin_rectangles(pdk, doc: def_io.DEFDocument,
                    macros: Mapping[str, object]) -> dict[tuple[str, str], list[tuple[int, tuple[int, int, int, int], int]]]:
    """Return ``(instance,pin) -> [(layer_index, absolute_dbu_box, area)]``."""
    unit = doc.units_per_micron
    if not unit or unit <= 0:
        raise RouteError("placed DEF requires a positive UNITS DISTANCE MICRONS value")
    out: dict[tuple[str, str], list] = {}
    layer_names = {x.name: x.index for x in _layer_models(pdk)}
    for comp in doc.components:
        place = comp.placement
        if place is None or place.status == "UNPLACED":
            raise RouteError(f"component {comp.name} is not placed")
        try:
            macro = macros[comp.macro]
        except KeyError as exc:
            raise RouteError(f"component {comp.name} references absent LEF macro {comp.macro}") from exc
        orientation = place.orientation or "N"
        if orientation not in {"N", "S", "E", "W", "FN", "FS", "FE", "FW"}:
            raise RouteError(f"unsupported orientation {orientation} for {comp.name}")
        for pin in macro.pins:  # type: ignore[attr-defined]
            rects: list = []
            for port in pin.ports:
                for layer in port.layers:
                    if layer.name not in layer_names:
                        continue
                    for shape in layer.shapes:
                        if shape.kind != "RECT":
                            continue
                        nums = shape.numbers()
                        if len(nums) < 4:
                            continue
                        corners = [_transform(nums[k], nums[k + 1], orientation)
                                   for k in (0, 2)]
                        x0 = min(v[0] for v in corners) + (place.x / unit)
                        x1 = max(v[0] for v in corners) + (place.x / unit)
                        y0 = min(v[1] for v in corners) + (place.y / unit)
                        y1 = max(v[1] for v in corners) + (place.y / unit)
                        dbu = tuple(int(round(v * unit)) for v in (x0, y0, x1, y1))
                        rects.append((layer_names[layer.name], dbu,
                                      max(1, int(round((dbu[2] - dbu[0]) * (dbu[3] - dbu[1]))))))
            if rects:
                out[(comp.name, pin.name)] = rects
    return out


def _grid_nearest(value: int, pitch: float, offset: float, unit: int) -> int:
    step = pitch * unit
    base = offset * unit
    if step <= 0:
        raise RouteError("routing pitch must be positive")
    return int(round(base + round((value - base) / step) * step))


def _grid_values(x0: int, x1: int, pitch: float, offset: float, unit: int,
                 vertical: bool) -> list[int]:
    """Exact integer DBU track coordinates contained in a rectangle axis."""
    del vertical  # documents which preferred-direction axis is being sampled
    step = pitch * unit
    base = offset * unit
    if step <= 0:
        raise RouteError("routing pitch must be positive")
    import math
    first = math.ceil((x0 - base) / step)
    last = math.floor((x1 - base) / step)
    return [int(round(base + index * step)) for index in range(first, last + 1)]


def _interleave(a: int, b: int) -> range:
    step = 1 if b >= a else -1
    return range(a, b + step, step)


def _candidate_points(rects: Sequence[tuple[int, tuple[int, int, int, int], int]],
                      layers: Sequence[RoutingLayer], unit: int) -> list[Point]:
    """Grid candidates in pin rectangles, ordered deterministically by area."""
    out: list[Point] = []
    for layer_index, box, area in sorted(rects, key=lambda x: (x[0], -x[2], x[1])):
        layer = layers[layer_index]
        x0, y0, x1, y1 = box
        if layer.direction == "HORIZONTAL":
            tracks = _grid_values(y0, y1, layer.pitch, layer.offset, unit, False)
            if not tracks:
                # A pin too narrow for a centre track is not silently routed
                # off-grid.  An upper-layer access may resolve this later.
                continue
            y = tracks[len(tracks) // 2]
            x = (x0 + x1) // 2
        else:
            tracks = _grid_values(x0, x1, layer.pitch, layer.offset, unit, True)
            if not tracks:
                continue
            x = tracks[len(tracks) // 2]
            y = (y0 + y1) // 2
        out.append(Point(layer_index, x, y))
    return out


@dataclass(frozen=True, slots=True)
class ViaGeometry:
    name: str
    lower: str
    upper: str
    cut: str
    rectangles: tuple[tuple[str, tuple[float, float, float, float]], ...]


def _via_models(pdk, layers: Sequence[RoutingLayer]) -> dict[tuple[int, int], ViaGeometry]:
    """Parse actual fixed ``VIA ... DEFAULT`` definitions from technology LEF.

    Via rule *generators* are not fixed via masters and are deliberately not
    used here.  Selecting the smallest default master is deterministic and
    avoids arbitrarily selecting a large multi-cut default.
    """
    lines = Path(pdk.tech_lef_path).read_text(encoding="utf-8").splitlines()
    routing = {x.name for x in layers}
    found: dict[tuple[int, int], list[ViaGeometry]] = {}
    i = 0
    while i < len(lines):
        bits = lines[i].strip().split()
        if len(bits) < 3 or bits[0].upper() != "VIA" or "DEFAULT" not in [b.upper() for b in bits[2:]]:
            i += 1
            continue
        name = bits[1]
        body: list[str] = []
        j = i + 1
        while j < len(lines) and lines[j].strip() != "END " + name:
            body.append(lines[j].strip())
            j += 1
        rects: list[tuple[str, tuple[float, float, float, float]]] = []
        current = ""
        for line in body:
            words = line.split()
            if words and words[0].upper() == "LAYER":
                current = words[1]
            elif words and words[0].upper() == "RECT" and current:
                nums = tuple(float(x) for x in words[1:5])
                rects.append((current, nums))  # type: ignore[arg-type]
        cuts = {r[0] for r in rects} - routing
        metal = [n for n in {r[0] for r in rects} if n in routing]
        if len(metal) == 2 and len(cuts) == 1 and all(r[2] > r[0] and r[3] > r[1] for _, r in rects):
            low, high = sorted(metal, key=lambda n: next(x.index for x in layers if x.name == n))
            li, hi = low, high
            key = (next(x.index for x in layers if x.name == li), next(x.index for x in layers if x.name == hi))
            # Area in integer nanometres avoids float ordering surprises.
            area = sum(round((r[2]-r[0])*1e6) * round((r[3]-r[1])*1e6) for _, r in rects)
            model = ViaGeometry(name, low, high, next(iter(cuts)), tuple(rects))
            found.setdefault(key, []).append((area, model))  # type: ignore[arg-type]
        i = j + 1
    result = {}
    for key, candidates in found.items():
        result[key] = min(candidates, key=lambda item: (item[0], item[1].name))[1]
    return result


def _orthogonal_path(start: Point, end: Point, layers: Sequence[RoutingLayer],
                     bend: int = 0) -> tuple[list[Point], list[Point]]:
    """Return a shortest two-bend Manhattan path and its via locations."""
    if start.layer == end.layer:
        if start.layer == 0:
            mid = Point(start.layer, end.x, start.y) if bend == 0 else Point(start.layer, start.x, end.y)
        else:
            mid = Point(start.layer, start.x, end.y) if bend == 0 else Point(start.layer, end.x, start.y)
        path = [start]
        if mid != start:
            path.append(mid)
        if end != mid:
            path.append(end)
        return path, []
    # Use the lower layer for its preferred-direction leg, then climb one
    # adjacent layer at a time at the bend, and finish on the upper layer.
    # This also handles a direct pin-to-pin span of several layers without
    # inventing a non-existent skip via.
    low, high = sorted((start, end), key=lambda p: p.layer)
    if layers[low.layer].direction == "HORIZONTAL":
        cross_low = Point(low.layer, high.x, low.y)
    else:
        cross_low = Point(low.layer, low.x, high.y)
    low_path = [low] if cross_low == low else [low, cross_low]
    ladder = [Point(layer, cross_low.x, cross_low.y)
              for layer in range(low.layer + 1, high.layer + 1)]
    high_path = [] if ladder[-1] == high else [high]
    path = low_path + ladder + high_path
    if start is high:
        path = list(reversed(path))
    vias = ladder
    return path, vias


def _merge_path(a: Sequence[Point], b: Sequence[Point]) -> list[Point]:
    out = list(a)
    for p in b:
        if out and p == out[-1]:
            continue
        out.append(p)
    return out


def _route_two(start: Point, end: Point, layers: Sequence[RoutingLayer]) -> tuple[list[Point], list[Point]]:
    path, vias = _orthogonal_path(start, end, layers)
    # Coalesce collinear same-layer runs and remove duplicate points.
    clean: list[Point] = []
    for p in path:
        if clean and p == clean[-1]:
            continue
        if len(clean) >= 2:
            q, r = clean[-2], clean[-1]
            if q.layer == r.layer == p.layer and ((q.x == r.x == p.x) or (q.y == r.y == p.y)):
                clean[-1] = p
                continue
        clean.append(p)
    return clean, vias


def _connectivity(nets: Iterable[RoutedNet], pin_points: Mapping[tuple[str, str], Sequence[Point]]) -> None:
    """Prove terminal connectivity in the emitted segment/via graph.

    Merely appearing somewhere in a net's point list is not sufficient: a
    disconnected path fragment could otherwise pass.  Every same-layer edge
    and every explicit via joins a union-find component, and all terminals
    must finish in the source terminal's component.
    """
    for net in nets:
        expected = {c for c in net.connections if c in pin_points}
        if not expected:
            continue
        if not net.points:
            raise RouteError(f"net {net.name} has no routed path")
        parent: dict[Point, Point] = {p: p for p in net.points}

        def find(p: Point) -> Point:
            root = p
            while parent[root] != root:
                root = parent[root]
            while parent[p] != p:
                parent[p], p = root, parent[p]
            return root

        def union(a: Point, b: Point) -> None:
            if a not in parent or b not in parent:
                raise RouteError(f"net {net.name} references an absent route vertex")
            ra, rb = find(a), find(b)
            if ra != rb:
                # Point has a total deterministic ordering; always attach the
                # larger root so diagnostics do not depend on set iteration.
                if rb < ra:
                    ra, rb = rb, ra
                parent[rb] = ra

        for a, b in zip(net.points, net.points[1:]):
            if a.layer == b.layer:
                if a.x != b.x and a.y != b.y:
                    raise RouteError(f"net {net.name} has a diagonal route edge")
                union(a, b)
        for via in net.vias:
            # Layer numbers are not serialized in Via; derive them from the
            # upper endpoint used by the path, which is unique at each via.
            transitions = [(a, b) for a, b in zip(net.points, net.points[1:])
                           if a.layer != b.layer and a.x == via.x and a.y == via.y]
            if not transitions:
                raise RouteError(f"net {net.name} has no path transition for via {via.name}")
            for a, b in transitions:
                union(a, b)
        represented: dict[tuple[str, str], Point] = {}
        for connection in sorted(expected):
            for point in pin_points[connection]:
                if point in parent:
                    represented[connection] = point
                    break
        missing = sorted(expected - represented.keys())
        if missing:
            raise RouteError(f"net {net.name} is open at {missing}")
        roots = {find(point) for point in represented.values()}
        if len(roots) != 1:
            raise RouteError(f"net {net.name} has disconnected terminals")


def route(placed: def_io.DEFDocument | os.PathLike[str] | str, pdk, *, seed: int = 0) -> RouteResult:
    """Route a placed DEF document using the selected real PDK.

    ``placed`` may be a parsed document or a path accepted by the existing
    DEF reader.  Every component must have a placement and every routed net
    must have at least two known pin connections.  ``seed`` is recorded and
    used only as a deterministic tie-break rotation; it never changes PDK
    versions or silently drops a net.
    """
    if not isinstance(placed, def_io.DEFDocument):
        placed = def_io.read(placed)
    doc = copy.deepcopy(placed)
    if doc.design is None:
        raise RouteError("placed DEF has no DESIGN statement")
    if not doc.components:
        raise RouteError("placed DEF has no COMPONENTS")
    unit = doc.units_per_micron
    if not unit:
        raise RouteError("placed DEF has no distance units")
    layers = _layer_models(pdk)
    macros = _macro_geometry(pdk)
    pin_rects = _pin_rectangles(pdk, doc, macros)
    # DEF PINS may carry their own LEF-like geometry, but standard-cell DEF
    # usually has only NET/DIRECTION.  Such pins are explicit blockers, not
    # implicit coordinates at the die origin.
    pin_points: dict[tuple[str, str], list[Point]] = {}
    for key, rects in pin_rects.items():
        candidates = _candidate_points(rects, layers, unit)
        if candidates:
            pin_points[key] = candidates
    for pin in doc.pins:
        # Support ``+ PLACED (x y)`` as a deterministic pin anchor.  A pin
        # without a placement is unroutable and must be reported.
        words = def_io.DEFDocument._words(pin.statement)
        if "PLACED" not in words and "FIXED" not in words:
            raise RouteError(f"top-level pin {pin.name} lacks PLACED/FIXED geometry")
        try:
            i = words.index("(", words.index("PLACED") if "PLACED" in words else words.index("FIXED"))
            x, y = int(words[i + 1]), int(words[i + 2])
        except (ValueError, IndexError) as exc:
            raise RouteError(f"bad top-level pin placement {pin.name}") from exc
        layer_name = pin.value("LAYER") or layers[0].name
        layer_by_name = {layer.name: layer.index for layer in layers}
        if layer_name not in layer_by_name:
            raise RouteError(f"top-level pin {pin.name} uses unknown routing layer {layer_name}")
        pin_points[("PIN", pin.name)] = [Point(layer_by_name[layer_name], x, y)]
    nets: list[RoutedNet] = []
    total_length = 0
    total_vias = 0
    for net in doc.nets:
        if net.routed_layers:
            raise RouteError(f"net {net.name} already contains routing; route expects placed DEF")
        connections = tuple(net.connections)
        if len(connections) < 2:
            raise RouteError(f"net {net.name} has fewer than two connections")
        unknown = [c for c in connections if c not in pin_points]
        if unknown:
            raise RouteError(f"net {net.name} has no routing pin geometry for {unknown}")
        # Stable terminal order: source DEF order is semantic and deterministic;
        # seed selects a rotation without making a process-randomized choice.
        ordered = list(connections)
        if len(ordered) > 1:
            shift = seed % len(ordered)
            ordered = ordered[shift:] + ordered[:shift]
        start = pin_points[ordered[0]][0]
        path: list[Point] = []
        vias: list[Point] = []
        for connection in ordered[1:]:
            candidates = pin_points[connection]
            best = None
            for candidate in candidates:
                trial, tv = _route_two(start, candidate, layers)
                score = (sum(abs(b.x - a.x) + abs(b.y - a.y)
                             for a, b in zip(trial, trial[1:])), len(tv), candidate.layer,
                         candidate.x, candidate.y)
                if best is None or score < best[0]:
                    best = (score, trial, tv)
            assert best is not None
            path = _merge_path(path, best[1])
            vias.extend(best[2])
            start = best[1][-1]
        # Every layer transition must be represented by a via; this catches
        # future changes to the path constructor rather than hiding them.
        for a, b in zip(path, path[1:]):
            if a.layer != b.layer and a.x == b.x and a.y == b.y:
                if not any(v.x == a.x and v.y == a.y for v in vias):
                    vias.append(Point(max(a.layer, b.layer), a.x, a.y))
        via_models: list[Via] = []
        via_defs = _via_models(pdk, layers)
        for v in sorted(set(vias), key=lambda p: (p.layer, p.x, p.y)):
            lower = layers[v.layer - 1]
            upper = layers[v.layer]
            try:
                via_def = via_defs[(v.layer - 1, v.layer)]
            except KeyError as exc:
                raise RouteError(f"no fixed DEFAULT via for {lower.name}/{upper.name}") from exc
            via_models.append(Via(via_def.name, lower.name, upper.name, via_def.cut, v.x, v.y))
            total_vias += 1
        total_length += sum(abs(b.x - a.x) + abs(b.y - a.y)
                            for a, b in zip(path, path[1:]) if a.layer == b.layer)
        routed = RoutedNet(net.name, connections, tuple(path), tuple(via_models))
        nets.append(routed)
        _replace_net(doc, net, path, layers, via_models)
    result = RouteResult(doc, pdk.name, seed, tuple(nets), layers,
                         {"wirelength_um": total_length / unit,
                          "wirelength_dbu": total_length,
                          "via_count": total_vias,
                          "routed_nets": len(nets),
                          "unrouted_nets": 0,
                          "drc": {"ours": None, "oracle": None, "agree": None},
                          "lvs": {"pass": None},
                          "routing_algorithm": "deterministic-gridded-manhattan-v1"})
    _connectivity(result.nets, pin_points)
    return result


def route_file(placed: os.PathLike[str] | str, pdk, *, seed: int = 0,
               def_output: os.PathLike[str] | str | None = None,
               json_output: os.PathLike[str] | str | None = None,
               gds_output: os.PathLike[str] | str | None = None) -> RouteResult:
    """Convenience file adapter used by the CLI owner and integration tests."""
    result = route(placed, pdk, seed=seed)
    if def_output is not None:
        def_io.write(result.document, def_output)
    if gds_output is not None:
        from .gds import write_routed_gds
        write_routed_gds(result, gds_output, pdk)
        result.metrics["gds_output"] = Path(gds_output).name
    if json_output is not None:
        Path(json_output).write_text(result.json(), encoding="utf-8", newline="\n")
    return result


__all__ = ["RouteError", "RoutingLayer", "Point", "Via", "RoutedNet",
           "RouteResult", "route", "route_file"]
