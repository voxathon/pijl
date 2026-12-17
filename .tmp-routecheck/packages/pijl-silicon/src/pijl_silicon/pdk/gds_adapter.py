"""Exact GDS-to-nanometre geometry adaptation at the PDK/DRC boundary.

This module consumes io.gds's hierarchy-aware flattening; it does not traverse
hierarchy itself. Every physical coordinate is scaled by an exact Fraction to
1000 DBU/um (integer nm). Raw CALMA streams are mapped by their installed
``(layer, datatype)`` identities, then the source-driven DRC resolver derives
Magic paint selectors. Unknown streams and unresolved selectors are errors;
annotation identities are inventoried, not guessed into layers.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from fractions import Fraction
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from . import Pdk


@dataclass(frozen=True, slots=True)
class GDSGeometry:
    """Mapped, Manhattan GDS polygons and explicit coverage diagnostics."""

    # Preserve the established six-positional-argument construction contract.
    # Physical labels were added later and remain optional; an independently
    # owned mapping avoids sharing mutable diagnostic state between instances.
    top: str
    dbu_per_um: Fraction
    polygons: dict[str, tuple[np.ndarray, ...]]
    layer_counts: dict[str, int]
    ignored_identities: tuple[tuple[int, int, int], ...]
    ignored_shapes: int = 0
    labels: dict[str, dict[str, tuple[tuple[int, int, int, int], ...]]] = field(
        default_factory=dict
    )

    def as_dict(self) -> dict:
        return {
            "top": self.top,
            "dbu_per_um": str(self.dbu_per_um),
            "grid": "integer nanometres",
            "label_counts": {
                source: sum(len(rectangles) for rectangles in by_text.values())
                for source, by_text in sorted(self.labels.items())
            },
            "layer_counts": self.layer_counts,
            "ignored_identities": [
                {"layer": layer, "datatype": datatype, "shapes": count}
                for layer, datatype, count in self.ignored_identities
            ],
            "ignored_shapes": self.ignored_shapes,
        }


def _raw_source_identities(pdk: "Pdk"):
    """Return the installed source declarations, without binding geometry."""
    from ..drc.derived import DerivedLayerResolver, source_spec

    resolver = DerivedLayerResolver(source_spec(pdk.name, pdk.pdk_root.parent), {})
    by_identity = defaultdict(list)
    for name, identity in resolver.raw_identities.items():
        if identity is not None:
            by_identity[identity].append(name)
    return resolver, by_identity


def _bind_sky130_coreli(resolver) -> None:
    """Bind CIF's uppercase core-LI operand to its existing paint definition.

    Installed CIF declares lowercase ``coreli`` from LI/LITXT/LIPIN minus
    LIRES/LISHORT, intersected with COREID.  Other expressions use the same
    Magic paint as uppercase ``CORELI``; it is not an independent CALMA stream.
    """
    if resolver.spec.family not in {"sky130", "sky130A"}:
        return
    if "CORELI" in resolver.definitions or "CORELI" in resolver.raw_identities:
        return
    definition = resolver.definitions.get("coreli")
    if definition is None or definition.name != "coreli":
        raise ValueError("installed sky130 core-LI CIF definition is missing")
    resolver.definitions["CORELI"] = definition
    resolver.definition_sequences["CORELI"] = (definition,)


def _flush_path_polygons(shape) -> tuple[np.ndarray, ...]:
    """Convert a finite-width, flush-ended Manhattan path to closed polygons.

    ``io.gds`` has already applied hierarchy transforms and exact unit scaling
    to both the centreline and width.  The pinned sky130 standard-cell paths
    have GDS's default flush ends (PATHTYPE absent or zero), so each segment
    contributes exactly its centreline extent plus half the width on either
    side.  Unsupported or fractional geometry remains a hard error.
    """
    where = f"raw source {shape.layer}/{shape.datatype} at {'/'.join(shape.path)}"
    if shape.width is None or shape.width <= 0:
        raise ValueError(f"GDS path on {where} has no positive finite width")
    half, remainder = divmod(int(shape.width), 2)
    if remainder:
        raise ValueError(
            f"GDS path on {where} has odd width {shape.width} in integer DBU"
        )
    points = np.asarray(shape.points, dtype=np.int64)
    if len(points) < 2:
        raise ValueError(f"GDS path on {where} has fewer than two points")

    polygons = []
    for start, end in zip(points[:-1], points[1:]):
        x0, y0 = (int(value) for value in start)
        x1, y1 = (int(value) for value in end)
        if x0 != x1 and y0 != y1:
            raise ValueError(f"GDS path on {where} has a non-Manhattan segment")
        if x0 == x1 and y0 == y1:
            raise ValueError(f"GDS path on {where} has a zero-length segment")
        if y0 == y1:
            left, right = sorted((x0, x1))
            bottom, top = y0 - half, y0 + half
        else:
            bottom, top = sorted((y0, y1))
            left, right = x0 - half, x0 + half
        polygons.append(np.asarray(
            [(left, bottom), (right, bottom), (right, top),
             (left, top), (left, bottom)], dtype=np.int64
        ))
    return tuple(polygons)


def gds_polygons(pdk: "Pdk", source, deck, *, top: str | None = None,
                 dbu_per_um: Fraction | int = 1000) -> GDSGeometry:
    """Resolve one deck against a GDS file/library and return exact nm polygons.

    Raw GDS shapes are supplied to every installed CIF source spelling with the
    same exact identity. The installed Magic CIF declarations, not this adapter,
    derive selectors such as ``alldiffmv``. An undeclared or unresolved selector
    remains a hard failure; it is never treated as an empty layer. Unreferenced
    annotation/label identities are counted in diagnostics. Finite-width,
    flush-ended Manhattan paths are converted to their exact physical polygons;
    other geometry kinds unsupported by the DRC engine are errors.
    """
    from ..io.gds import GDSLibrary, read
    convert_to_dbu = globals().get("convert_to_dbu")
    flatten_gds = globals().get("flatten_gds")
    if convert_to_dbu is None or flatten_gds is None:
        from ..io.gds import convert_to_dbu, flatten_gds
    from ..drc.engine import rectangles_from_polygons

    # Parse the installed source declarations before reading geometry. This is
    # deliberately separate from Pdk.deck_layers(), whose raw-only API is used
    # by callers that must reject derived selectors.
    resolver, source_names = _raw_source_identities(pdk)
    # The raw-only public mapping remains authoritative for annotation/ignored
    # classification. Physical collection additionally accepts every installed
    # CIF input identity: real cells contain source streams such as GF180 NPLUS
    # (32/0) and DUALGATE (55/0) even when the translated deck has no same-named
    # selector. Dropping those inputs would silently corrupt derived geometry.
    raw_identities = pdk.deck_layers()
    physical_identities = set(raw_identities.values()) | set(source_names)
    read_gds = globals().get("read", read)
    library = read_gds(source) if not isinstance(source, GDSLibrary) else source
    target = Fraction(dbu_per_um)
    if target <= 0:
        raise ValueError("target DBU/um must be positive")
    # GDS TEXT is physical evidence, not a drawn polygon.  Ask the I/O
    # flattener to retain it, then bind it only through installed CALMA text
    # declarations.  In particular, no text is inferred from net names or
    # fabricated for a tagged selector such as IHP's DIFF ``sub!``.
    layout = convert_to_dbu(flatten_gds(library, top, include_text=True), target)
    raw_rectangles: dict[tuple[int, int], list[np.ndarray]] = defaultdict(list)
    raw_labels: dict[str, dict[str, list[tuple[int, int, int, int]]]] = {}
    # Use the declarations' complete source-name inventory rather than layer
    # spelling to recognize annotation streams.  A CALMA identity may have a
    # primary name plus aliases (including ``text``/``noport`` modifiers).
    text_identities = {
        identity for identity, names in source_names.items()
        if any(name in resolver.label_sources for name in names)
    }
    ignored: Counter[tuple[int, int]] = Counter()
    for shape in layout.shapes:
        identity = (shape.layer, shape.datatype)
        if identity not in physical_identities:
            ignored[identity] += 1
            continue
        if shape.kind == "text":
            if shape.text is None:
                raise ValueError(f"GDS text on raw source {identity[0]}/{identity[1]} has no string")
            if len(shape.points) != 1:
                raise ValueError(f"GDS text on raw source {identity[0]}/{identity[1]} must have one anchor")
            if identity not in text_identities:
                ignored[identity] += 1
                continue
            x, y = (int(value) for value in shape.points[0])
            point = (x, y, x, y)
            for name in source_names[identity]:
                raw_labels.setdefault(name, {}).setdefault(shape.text, []).append(point)
            continue
        if shape.kind == "boundary":
            raw_rectangles[identity].append(np.asarray(shape.points, dtype=np.int64))
        elif shape.kind == "path":
            raw_rectangles[identity].extend(_flush_path_polygons(shape))
        elif shape.kind == "node":
            # Nodes have no rectangle or text string.  They are not Magic
            # labels and remain explicitly inventoried, never converted.
            ignored[identity] += 1
            continue
        else:
            raise ValueError(
                f"GDS {shape.kind} on raw source {identity[0]}/{identity[1]} "
                f"at {'/'.join(shape.path)} is not supported by the Manhattan "
                "DRC geometry adapter"
            )

    # One immutable set of exact rectangles per CALMA identity. All source names
    # for that identity receive the same arrays; DerivedLayerResolver copies the
    # mapping and never mutates caller-owned arrays.
    rectangles_by_identity = {}
    for identity, shapes in raw_rectangles.items():
        rectangles = rectangles_from_polygons({"raw": shapes})
        rectangles_by_identity[identity] = rectangles
    raw_geometry = {
        name: rectangles_by_identity.get(identity, np.empty((0, 4), dtype=np.int64))
        for identity, names in source_names.items()
        for name in names
    }
    labels = {
        source: {text: tuple(rectangles) for text, rectangles in sorted(by_text.items())}
        for source, by_text in sorted(raw_labels.items())
    }
    _bind_sky130_coreli(resolver)
    # A complete raw layout legitimately contains layers this particular deck
    # does not reference. This relaxes only the raw-stream completeness check:
    # resolve_deck still requires every requested selector to resolve exactly.
    resolved = resolver.with_geometry(raw_geometry, labels=labels).resolve_deck(
        deck, allow_unused=True
    )
    result = {
        selector: tuple(rectangles.tolist())
        for selector, rectangles in resolved.items()
    }
    counts = {name: len(rectangles) for name, rectangles in result.items()}
    return GDSGeometry(
        top=layout.top,
        dbu_per_um=target,
        polygons=result,
        labels=labels,
        layer_counts=counts,
        ignored_identities=tuple(
            (layer, datatype, count) for (layer, datatype), count in sorted(ignored.items())
        ),
        ignored_shapes=sum(ignored.values()),
    )


__all__ = ["GDSGeometry", "gds_polygons"]
