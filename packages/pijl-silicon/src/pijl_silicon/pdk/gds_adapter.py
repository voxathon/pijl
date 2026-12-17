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
import re
from typing import TYPE_CHECKING, Mapping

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
    # Additive Magic residue images; raw source polygons are never replaced.
    contact_images: dict[str, tuple[tuple[int, int, int, int], ...]] = field(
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
    # Deck selectors contain projected residues, not necessarily the raw cut
    # needed to reconstruct all plane images.  Resolve each declared contact's
    # un-suffixed tile separately and leave both input/result mappings intact.
    contact_cuts = {name: resolver.selector(name).tolist() for name in resolver.contacts}
    contact_images = contact_plane_images(
        resolver.spec.tech.read_text(encoding="utf-8"), contact_cuts,
        dbu_per_um=float(target),
    )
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
        contact_images=contact_images,
    )


__all__ = [
    "GDSGeometry", "WiringContact", "WiringSpec", "contact_plane_images",
    "gds_polygons", "magic_plane_aliases", "magic_wiring",
]


# ---------------------------------------------------------------------------
# Magic wiring contact-plane images
#
# Magic's GDS representation contains a contact's cut geometry.  Its painted
# residue images can extend beyond that cut on either connected plane.  Keep
# this representation separate from ``polygons``: importing a bordered image
# into the raw layer union would fabricate source paint.

_MAGIC_INTEGER = re.compile(r"[+-]?[0-9]+\Z")


@dataclass(frozen=True)
class WiringContact:
    """One physical declaration from a Magic ``wiring`` section.

    Distances retain the source integer units.  ``extend1``/``extend2`` are
    route-direction extensions and deliberately do not affect a static
    contact-plane image.
    """

    contact: str
    size: int
    layer1: str
    surround1: int
    layer2: str
    surround2: int
    extend1: int = 0
    extend2: int = 0


@dataclass(frozen=True)
class WiringSpec:
    """Magic wiring declarations and their units-per-lambda scale."""

    contacts: tuple[WiringContact, ...]
    scalefactor: int


def _magic_section(text: str, wanted: str) -> tuple[int, list[tuple[int, str]]]:
    """Return one exact Magic tech section, rejecting duplicate declarations."""
    found: list[tuple[int, list[tuple[int, str]]]] = []
    current: list[tuple[int, str]] | None = None
    start = 0
    for lineno, original in enumerate(text.splitlines(), 1):
        stripped = original.strip()
        if not original[:1].isspace():
            if current is not None:
                found.append((start, current))
            current = [] if stripped == wanted else None
            start = lineno
            if stripped and stripped not in {"end", wanted} and current is not None:
                raise ValueError(f"Magic {wanted}: unexpected section content at line {lineno}")
        elif current is not None:
            # Tech comments and blank lines carry no declaration semantics.
            content = stripped.split("#", 1)[0].strip()
            if content:
                current.append((lineno, content))
    if current is not None:
        found.append((start, current))
    if len(found) != 1:
        raise ValueError(f"Magic tech must contain exactly one {wanted} section; found {len(found)}")
    return found[0]


def magic_wiring(text: str) -> WiringSpec:
    """Parse Magic ``wiring`` contact declarations without unit conversion.

    This is an independent parser for the documented seven/nine-field
    ``contact`` grammar, not a copy of Magic source.  Invalid declarations fail
    closed instead of silently becoming zero-border contacts.
    """
    _, lines = _magic_section(text, "wiring")
    scalefactor = 1
    contacts: list[WiringContact] = []
    for lineno, line in lines:
        words = line.split()
        if words[0] == "scalefactor":
            if len(words) != 2 or not _MAGIC_INTEGER.fullmatch(words[1]):
                raise ValueError(f"Magic wiring scalefactor at line {lineno} requires one integer")
            scalefactor = int(words[1])
            if scalefactor <= 0:
                raise ValueError(f"Magic wiring scalefactor at line {lineno} must be positive")
            continue
        if words[0] != "contact" or len(words) not in (7, 9):
            raise ValueError(f"Magic wiring line {lineno} must be contact with 7 or 9 fields")
        numeric = words[2:3] + words[4:5] + words[6:]
        if any(not _MAGIC_INTEGER.fullmatch(word) for word in numeric):
            raise ValueError(f"Magic wiring contact at line {lineno} has a non-integer dimension")
        has_extend = len(words) == 9
        contact = WiringContact(
            contact=words[1], size=int(words[2]), layer1=words[3],
            surround1=int(words[4]), layer2=words[5 + has_extend],
            surround2=int(words[6 + has_extend]),
            extend1=int(words[5]) if has_extend else 0,
            extend2=int(words[7]) if has_extend else 0,
        )
        if contact.size <= 0 or min(contact.surround1, contact.surround2,
                                    contact.extend1, contact.extend2) < 0:
            raise ValueError(f"Magic wiring contact at line {lineno} has an invalid dimension")
        contacts.append(contact)
    return WiringSpec(tuple(contacts), scalefactor)


def magic_plane_aliases(text: str) -> dict[str, tuple[str, ...]]:
    """Map each Magic tile-plane alias to its canonical first name and aliases."""
    _, lines = _magic_section(text, "planes")
    result: dict[str, tuple[str, ...]] = {}
    for lineno, line in lines:
        names = tuple(name.strip() for name in line.split(",") if name.strip())
        if not names:
            raise ValueError(f"Magic planes line {lineno} has no layer name")
        for name in names:
            if name in result:
                raise ValueError(f"Magic plane alias {name!r} is declared more than once")
            result[name] = names
    return result


def _nm_ceil(value: int, scalefactor: int, dbu_per_um: float) -> int:
    """Ceiling source wiring units to Magic lambda, then exact integer nm."""
    if dbu_per_um <= 0:
        raise ValueError("dbu_per_um must be positive")
    lambda_units = -(-value // scalefactor)
    # A wiring scalefactor of N means N source units per Magic internal unit.
    # Magic's sky130 internal unit is 10 nm; source unit conversion is supplied
    # explicitly by the tech's DRC scalefactor (not the GDS DBU precision).
    # This helper's public dimensions are source units per lambda, converted by
    # the caller-provided internal-unit size through ``dbu_per_um`` only when
    # it denotes source units per micron.  For sky130, 100 source units/um and
    # 10 units/lambda therefore make 40 -> 40 nm and 80 -> 80 nm.
    precision = Fraction(str(dbu_per_um)).limit_denominator(1_000_000_000)
    return int((Fraction(value * 1000, scalefactor) / precision).__ceil__())


def contact_plane_images(
    tech_text: str,
    polygons: Mapping[str, object],
    *,
    dbu_per_um: float,
) -> dict[str, tuple[tuple[int, int, int, int], ...]]:
    """Return Magic contact residue images, keyed by ``contact/plane``.

    ``polygons`` remains unchanged.  Raw cut boxes are expanded independently
    by each wiring declaration's two surround distances.  Both canonical plane
    names (``ndc/li``) and declared aliases (``ndc/locali``) address the same
    immutable boxes.  Optional route-direction extensions are not applied to
    static images.  A contact with no imported cut geometry yields no image.
    """
    wiring = magic_wiring(tech_text)
    aliases = magic_plane_aliases(tech_text)
    images: dict[str, set[tuple[int, int, int, int]]] = {}
    for contact in wiring.contacts:
        source = polygons.get(contact.contact)
        if source is None:
            continue
        cuts = np.asarray(source, dtype=np.int64).reshape(-1, 4)
        for layer, surround in ((contact.layer1, contact.surround1),
                                (contact.layer2, contact.surround2)):
            plane = aliases.get(layer)
            if plane is None:
                raise ValueError(f"Magic wiring contact {contact.contact!r} uses unknown plane {layer!r}")
            border_nm = _nm_ceil(surround, wiring.scalefactor, dbu_per_um)
            boxes = {(int(box[0]) - border_nm, int(box[1]) - border_nm,
                      int(box[2]) + border_nm, int(box[3]) + border_nm)
                     for box in cuts}
            for name in plane:
                images.setdefault(f"{contact.contact}/{name}", set()).update(boxes)
    return {name: tuple(sorted(boxes)) for name, boxes in sorted(images.items())}
