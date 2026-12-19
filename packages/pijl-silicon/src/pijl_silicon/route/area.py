"""Source-faithful minimum-area covers for final routed metal.

Only same-net, physically connected routing components are grown.  The
original centreline/via rectangles remain the authoritative RC geometry; the
cover is an additional manufacturing shape emitted by the GDS serializer.
"""
from __future__ import annotations

from fractions import Fraction
from math import ceil


def _positive(value: str) -> bool:
    try:
        return Fraction(value) > 0
    except (ValueError, ZeroDivisionError):
        return False


def minimum_areas(tech_lef_path: str, unit: int):
    """Read top-level routing LEF ``AREA`` values as integer DBU areas.

    LEF PROPERTYDEFINITIONS and VIARULE records contain indented LAYER
    statements; only a column-zero LAYER starts a technology layer.
    """
    lines = open(tech_lef_path, encoding="utf-8").read().splitlines()
    result = {}
    index = 0
    while index < len(lines):
        words = lines[index].strip().split()
        if lines[index][:1].isspace() or len(words) != 2 or words[0].upper() != "LAYER":
            index += 1
            continue
        name = words[1]
        body = []
        index += 1
        while index < len(lines):
            words = lines[index].strip().split()
            if (not lines[index][:1].isspace() and len(words) == 2
                    and words[0].upper() == "END" and words[1].rstrip(";") == name):
                break
            body.append(lines[index])
            index += 1
        if any(line.strip().split()[0].upper() == "TYPE"
               and "ROUTING" in line.upper() for line in body if line.strip()):
            value = next((line.rstrip(";").split()[1] for line in body
                          if line.split() and line.split()[0].upper() == "AREA"), None)
            if value is not None and _positive(value):
                result[name] = ceil(Fraction(value) * unit * unit)
        index += 1
    return result

def union_area(rectangles):
    """Exact union area of a small set of integer orthogonal rectangles."""
    total = 0
    xs = sorted({box[i] for box in rectangles for i in (0, 2)})
    for x0, x1 in zip(xs, xs[1:]):
        intervals = sorted((box[1], box[3]) for box in rectangles
                           if box[0] < x1 and box[2] > x0)
        if not intervals:
            continue
        lo, hi = intervals[0]
        for y0, y1 in intervals[1:]:
            if y0 > hi:
                total += (hi - lo) * (x1 - x0)
                lo, hi = y0, y1
            else:
                hi = max(hi, y1)
        total += (hi - lo) * (x1 - x0)
    return total


def touching(left, right):
    return not (left[2] <= right[0] or right[2] <= left[0]
                or left[3] <= right[1] or right[3] <= left[1])


def _components(rectangles):
    unseen = set(rectangles)
    while unseen:
        component = [unseen.pop()]
        changed = True
        while changed:
            changed = False
            for box in tuple(sorted(unseen)):
                if any(touching(box, member) for member in component):
                    unseen.remove(box)
                    component.append(box)
                    changed = True
        yield tuple(sorted(component))


def connected_area_covers(rectangles, target: int, obstacles=(), *,
                          spacing: int = 0, die=None, width: int = 1):
    """Return minimal vertical growth for deficient connected components.

    Candidates retain every original rectangle and grow only from the sides
    of its bounding interval.  No rectangle outside the component is removed
    or merged into an RC source rectangle.  Overlap is required for physical
    connectivity (a corner touch is not silently treated as connectivity).
    Obstacles include all foreign routing and source LEF pin/OBS rectangles.
    No legal connected growth returns no cover; serialization leaves the
    original geometry intact rather than emitting detached fill.
    """
    if target <= 0:
        return ()
    covers = []
    for component in _components(rectangles):
        if union_area(component) >= target:
            continue
        base = (min(r[0] for r in component), min(r[1] for r in component),
                max(r[2] for r in component), max(r[3] for r in component))
        component_width = base[2] - base[0]
        # Width growth is outside the via/wire landing's minimum-width
        # contract and is deliberately not attempted.  The vertical cover
        # can remain as narrow as the source component.
        height = max(1, ceil(Fraction(target - union_area(component),
                                  max(1, component_width))))
        # Try small centred expansions first, then deterministic one-sided
        # growth.  This is bounded by area and available die height.
        candidates = []
        for extra in range(height, height + 5001):
            for shift in range(extra + 1):
                grown = (base[0], base[1] - shift, base[2], base[3] + extra - shift)
                if die is not None and not (die[1] <= grown[1] and grown[3] <= die[3]):
                    continue
                if not any(touching(grown, source) for source in component):
                    continue
                if any(grown[0] < q[2] + spacing and q[0] < grown[2] + spacing
                       and grown[1] < q[3] + spacing and q[1] < grown[3] + spacing
                       for q in obstacles):
                    continue
                candidates.append((grown[1] + grown[3], grown[1], grown))
            if candidates:
                break
        if candidates:
            covers.append(min(candidates)[2])
    return tuple(covers)
