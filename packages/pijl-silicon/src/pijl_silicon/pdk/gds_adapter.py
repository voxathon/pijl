"""Exact GDS-to-nanometre geometry adaptation at the PDK/DRC boundary.

This module consumes io.gds's hierarchy-aware flattening; it does not traverse
hierarchy itself. Every physical coordinate is scaled by an exact Fraction to
1000 DBU/um (integer nm), and every deck selector must resolve before geometry
is returned. Annotation identities are inventoried, not guessed into layers.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from . import Pdk


@dataclass(frozen=True, slots=True)
class GDSGeometry:
    """Mapped, Manhattan GDS polygons and explicit coverage diagnostics."""

    top: str
    dbu_per_um: Fraction
    polygons: dict[str, tuple[np.ndarray, ...]]
    layer_counts: dict[str, int]
    ignored_identities: tuple[tuple[int, int, int], ...]
    ignored_shapes: int

    def as_dict(self) -> dict:
        return {
            "top": self.top,
            "dbu_per_um": str(self.dbu_per_um),
            "grid": "integer nanometres",
            "layer_counts": self.layer_counts,
            "ignored_identities": [
                {"layer": layer, "datatype": datatype, "shapes": count}
                for layer, datatype, count in self.ignored_identities
            ],
            "ignored_shapes": self.ignored_shapes,
        }


def gds_polygons(pdk: "Pdk", source, deck, *, top: str | None = None,
                 dbu_per_um: Fraction | int = 1000) -> GDSGeometry:
    """Resolve one deck against a GDS file/library and return exact nm polygons.

    Selector resolution happens first: in particular, gf180 ``comp_mv`` and
    other Magic-derived selectors cannot accidentally become raw ``comp``.
    Unreferenced annotation/label identities are counted in diagnostics.
    Geometry kinds unsupported by the DRC engine (including paths) are errors.
    """
    from ..io.gds import GDSLibrary, read
    convert_to_dbu = globals().get("convert_to_dbu")
    flatten_gds = globals().get("flatten_gds")
    if convert_to_dbu is None or flatten_gds is None:
        from ..io.gds import convert_to_dbu, flatten_gds
    from ..drc.engine import rectangles_from_polygons

    # Validate every selector even if its layer happens to contain no shapes.
    identities = pdk.deck_layers(deck)
    read_gds = globals().get("read", read)
    library = read_gds(source) if not isinstance(source, GDSLibrary) else source
    target = Fraction(dbu_per_um)
    if target <= 0:
        raise ValueError("target DBU/um must be positive")
    layout = convert_to_dbu(flatten_gds(library, top), target)
    inverse = {identity: name for name, identity in identities.items()}
    polygons: dict[str, list[np.ndarray]] = {name: [] for name in identities}
    ignored: Counter[tuple[int, int]] = Counter()
    for shape in layout.shapes:
        name = inverse.get((shape.layer, shape.datatype))
        if name is None:
            ignored[(shape.layer, shape.datatype)] += 1
            continue
        if shape.kind != "boundary":
            raise ValueError(
                f"GDS {shape.kind} on deck layer {name} at {'/'.join(shape.path)} "
                "is not supported by the Manhattan DRC geometry adapter"
            )
        polygons[name].append(np.asarray(shape.points, dtype=np.int64))
    result: dict[str, tuple[np.ndarray, ...]] = {}
    counts: dict[str, int] = {}
    for name, shapes in polygons.items():
        # Exact Manhattan scanline decomposition; non-90-degree edges hard fail.
        rects = rectangles_from_polygons({name: shapes}) if shapes else np.empty((0, 4), dtype=np.int64)
        result[name] = tuple(rects.tolist())  # JSON-friendly immutable rectangles
        counts[name] = len(result[name])
    return GDSGeometry(
        top=layout.top,
        dbu_per_um=target,
        polygons=result,
        layer_counts=counts,
        ignored_identities=tuple(
            (layer, datatype, count) for (layer, datatype), count in sorted(ignored.items())
        ),
        ignored_shapes=sum(ignored.values()),
    )


__all__ = ["GDSGeometry", "gds_polygons"]
