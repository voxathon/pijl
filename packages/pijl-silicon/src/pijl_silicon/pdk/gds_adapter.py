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
    # Additive Magic contact images. Raw paint in ``polygons`` is deliberately
    # unchanged: the DRC consumer opts into these exact selector bindings.
    contact_images: dict[str, tuple[tuple[int, int, int, int], ...]] = field(
        default_factory=dict
    )
    # Additive source-paint tiles used only by area diagnostics.  Canonical
    # selector geometry remains in ``polygons``; this auxiliary view preserves
    # contact-created U/L tile boundaries across the public I/O boundary.
    area_tiles: dict[str, tuple[tuple[int, int, int, int], ...]] = field(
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
            "contact_image_counts": {name: len(boxes) for name, boxes in sorted(self.contact_images.items())},
            "area_tile_counts": {
                name: len(boxes) for name, boxes in sorted(self.area_tiles.items())
            },
            "ignored_identities": [
                {"layer": layer, "datatype": datatype, "shapes": count}
                for layer, datatype, count in self.ignored_identities
            ],
            "ignored_shapes": self.ignored_shapes,
        }


def _raw_source_identities(pdk: "Pdk", resolver_binder=None):
    """Return installed source declarations, without binding geometry.

    A family owner may bind its source-derived declarations before the raw
    identity inventory is consumed.  The callback mutates the unbound resolver
    in place; ``with_geometry`` later carries those declarations to the clone.
    """
    from ..drc.derived import DerivedLayerResolver, source_spec

    resolver = DerivedLayerResolver(source_spec(pdk.name, pdk.pdk_root.parent), {})
    if resolver_binder is not None:
        resolver_binder(resolver)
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


_MAGIC_INTEGER = re.compile(r"[+-]?[0-9]+")


@dataclass(frozen=True, slots=True)
class WiringContact:
    """One installed Magic wiring contact, in source wiring units."""

    contact: str
    size: int
    layer1: str
    surround1: int
    layer2: str
    surround2: int
    extend1: int = 0
    extend2: int = 0


@dataclass(frozen=True, slots=True)
class WiringSpec:
    contacts: tuple[WiringContact, ...]
    scalefactor: int


def _magic_section(text: str, wanted: str) -> list[tuple[int, str]]:
    """Read a tech section without normalising its declaration grammar."""
    current: list[tuple[int, str]] | None = None
    found: list[list[tuple[int, str]]] = []
    for lineno, original in enumerate(text.splitlines(), 1):
        stripped = original.strip()
        # sky130 indents planes entries but writes wiring contacts at column
        # zero. A section name is a single bare token; declarations remain in
        # the active section regardless of their indentation.
        if not original[:1].isspace() and len(stripped.split()) == 1:
            if current is not None and stripped != "end":
                found.append(current)
                current = None
            if current is None:
                current = [] if stripped == wanted else None
        if current is not None and stripped not in {wanted, "end"}:
            content = stripped.split("#", 1)[0].strip()
            if content:
                current.append((lineno, content))
    if current is not None:
        found.append(current)
    if len(found) != 1:
        raise ValueError(f"Magic tech must contain exactly one {wanted} section")
    return found[0]


def magic_wiring(text: str) -> WiringSpec:
    """Parse Magic's documented 7/9-token wiring declarations exactly."""
    lines = _magic_section(text, "wiring")
    scalefactor = 1
    contacts: list[WiringContact] = []
    for lineno, line in lines:
        words = line.split()
        if words[0] == "scalefactor":
            if len(words) != 2 or not _MAGIC_INTEGER.fullmatch(words[1]):
                raise ValueError(f"invalid Magic wiring scalefactor at line {lineno}")
            scalefactor = int(words[1])
            if scalefactor <= 0:
                raise ValueError("Magic wiring scalefactor must be positive")
            continue
        if words[0] != "contact" or len(words) not in (7, 9):
            raise ValueError(f"Magic wiring line {lineno} must have 7 or 9 arguments")
        extended = len(words) == 9
        numeric_indices = (2, 4, 5, 7, 8) if extended else (2, 4, 6)
        if any(not _MAGIC_INTEGER.fullmatch(words[index]) for index in numeric_indices):
            raise ValueError(f"non-integer Magic wiring dimension at line {lineno}")
        contact = WiringContact(
            words[1], int(words[2]), words[3], int(words[4]),
            words[6] if extended else words[5], int(words[7] if extended else words[6]),
            int(words[5]) if extended else 0, int(words[8]) if extended else 0,
        )
        if contact.size <= 0 or min(contact.surround1, contact.surround2,
                                    contact.extend1, contact.extend2) < 0:
            raise ValueError(f"invalid Magic wiring dimension at line {lineno}")
        contacts.append(contact)
    return WiringSpec(tuple(contacts), scalefactor)


def magic_plane_aliases(text: str) -> dict[str, tuple[str, ...]]:
    """Return every Magic tile-plane spelling and its canonical peer names."""
    result: dict[str, tuple[str, ...]] = {}
    for lineno, line in _magic_section(text, "planes"):
        names = tuple(word.strip() for word in line.split(",") if word.strip())
        if not names:
            raise ValueError(f"empty Magic plane declaration at line {lineno}")
        for name in names:
            if name in result:
                raise ValueError(f"duplicate Magic plane alias {name!r}")
            result[name] = names
    return result


def magic_type_planes(text: str) -> dict[str, tuple[str, ...]]:
    """Map each tile type to the canonical plane declared in ``types``."""
    planes = magic_plane_aliases(text)
    result: dict[str, tuple[str, ...]] = {}
    for lineno, line in _magic_section(text, "types"):
        words = line.split()
        if len(words) < 2:
            raise ValueError(f"invalid Magic type declaration at line {lineno}")
        plane_name = words[0].lstrip("-")
        if plane_name not in planes:
            raise ValueError(f"Magic type {plane_name!r} has no declared plane")
        for name in words[1].split(","):
            if name in result and result[name] != planes[plane_name]:
                raise ValueError(f"Magic tile type {name!r} has multiple planes")
            result[name] = planes[plane_name]
    # A wiring layer can itself be a plane name (rather than a tile type).
    for name, peer_names in planes.items():
        result.setdefault(name, peer_names)
    return result


def _border_nm(value: int, wiring_scale: int, internal_nm: int) -> int:
    """Convert source units through Magic's ceil-to-internal-unit operation."""
    if internal_nm <= 0:
        raise ValueError("CIF internal scale must be positive")
    # WireSurround uses WireUnits/source-units per internal unit, rounding up.
    # Convert the resulting exact rational to nm without binary float error.
    border = Fraction(-(-value // wiring_scale) * internal_nm)
    if border.denominator != 1:
        raise ValueError("contact border is not integral on the nanometre grid")
    return int(border)


def contact_plane_images(
    resolver,
    tech_text: str,
) -> dict[str, tuple[tuple[int, int, int, int], ...]]:
    """Derive Magic contact/plane images from classified CIF cut residues.

    The contact selector (for example ``ndc``) resolves through the installed
    CIF declarations to its classified cut (``ndcbase``), not a guessed raw
    ``CONT`` identity. Each cut is expanded independently by the two wiring
    surrounds and the declared vertical extension envelope. Magic's wiring
    operation applies ``extend`` along the route direction and ``surround``
    across it; the canonical static image uses the vertical (y) extension,
    leaving x bounded by the surround. No raw LI or other paint is unioned.
    """
    wiring = magic_wiring(tech_text)
    aliases = magic_type_planes(tech_text)
    images: dict[str, set[tuple[int, int, int, int]]] = {}
    for declaration in wiring.contacts:
        # A type-table alias (notably sky130 v4) resolves to the CIF contact.
        contact = declaration.contact
        try:
            cuts = resolver.selector(contact)
        except (KeyError, ValueError):
            if contact in resolver.aliases:
                for candidate in resolver.aliases[contact]:
                    if candidate in resolver.contacts:
                        contact = candidate
                        cuts = resolver.selector(contact)
                        break
                else:
                    continue
            else:
                continue
        if contact not in resolver.contacts:
            continue
        for layer, surround, extend in (
            (declaration.layer1, declaration.surround1, declaration.extend1),
            (declaration.layer2, declaration.surround2, declaration.extend2),
        ):
            plane = aliases.get(layer)
            if plane is None:
                raise ValueError(f"Magic wiring contact {contact!r} uses unknown plane {layer!r}")
            surround_nm = _border_nm(surround, wiring.scalefactor, resolver.spec.scalefactor_nm)
            extend_nm = _border_nm(extend, wiring.scalefactor, resolver.spec.scalefactor_nm)
            for cut in cuts:
                x0, y0, x1, y1 = (int(value) for value in cut)
                box = (x0 - surround_nm, y0 - max(surround_nm, extend_nm),
                       x1 + surround_nm, y1 + max(surround_nm, extend_nm))
                for name in plane:
                    images.setdefault(f"{contact}/{name}", set()).add(box)
    return {name: tuple(sorted(boxes)) for name, boxes in sorted(images.items())}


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
                 dbu_per_um: Fraction | int = 1000,
                 resolver_binder=None) -> GDSGeometry:
    """Resolve one deck against a GDS file/library and return exact nm polygons.

    Raw GDS shapes are supplied to every installed CIF source spelling with the
    same exact identity. The installed Magic CIF declarations, not this adapter,
    derive selectors such as ``alldiffmv``. An undeclared or unresolved selector
    remains a hard failure; it is never treated as an empty layer. Unreferenced
    annotation/label identities are counted in diagnostics. Finite-width,
    flush-ended Manhattan paths are converted to their exact physical polygons;
    other geometry kinds unsupported by the DRC engine are errors.

    ``resolver_binder`` is an optional family-local source-declaration hook.
    When omitted, an optional ``deck.resolver_binder`` supplies the hook; an
    explicit non-``None`` argument takes precedence. It receives the unbound
    ``DerivedLayerResolver`` once, before raw source identities are mapped and
    before ``with_geometry`` clones it.  The hook mutates declarations in place
    and its return value is ignored; exceptions propagate.  Omitting both hooks
    preserves the established geometry, diagnostics, and all PDK-family behavior.
    """
    from ..io.gds import GDSLibrary, read
    convert_to_dbu = globals().get("convert_to_dbu")
    flatten_gds = globals().get("flatten_gds")
    if convert_to_dbu is None or flatten_gds is None:
        from ..io.gds import convert_to_dbu, flatten_gds
    from ..drc.engine import rectangles_from_polygons

    # Parse the installed source declarations before reading geometry. This is
    # deliberately separate from Pdk.deck_layers(), whose raw-only API is used
    # by callers that must reject derived selectors. Decks may carry a family
    # hook for shared entry points; an explicit argument remains the override.
    if resolver_binder is None:
        resolver_binder = getattr(deck, "resolver_binder", None)
    if resolver_binder is None:
        resolver, source_names = _raw_source_identities(pdk)
    else:
        resolver, source_names = _raw_source_identities(pdk, resolver_binder)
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
    bound = resolver.with_geometry(raw_geometry, labels=labels)
    contact_images = contact_plane_images(bound, resolver.spec.tech.read_text(encoding="utf-8"))
    # A complete raw layout legitimately contains layers this particular deck
    # does not reference. This relaxes only the raw-stream completeness check:
    # resolve_deck still requires every requested selector to resolve exactly.
    resolved = bound.resolve_deck(
        deck, allow_unused=True
    )
    result = {
        selector: tuple(rectangles.tolist())
        for selector, rectangles in resolved.items()
    }
    counts = {name: len(rectangles) for name, rectangles in result.items()}
    # ``resolve_deck`` may attach an area-only source-paint view to its normal
    # mapping.  Preserve that view instead of reducing the result to a plain
    # dict; ordinary resolvers and mappings retain the established empty view.
    area_tiles = {
        selector: tuple(rectangles.tolist())
        for selector, rectangles in getattr(resolved, "area_tiles", {}).items()
        # A family declaration hook can add contact aliases that contribute an
        # empty named member to a touching_ok spacing-paint transport view.
        # Such a member carries no boxes and must not create a new diagnostic
        # key: geometry and DRC inputs are identical, and the established
        # auxiliary diagnostic view remains stable across binder choices.
        if not (selector.startswith("__spacing_paint_tiles__:")
                and len(rectangles) == 0)
    }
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
        area_tiles=area_tiles,
    )


__all__ = ["GDSGeometry", "WiringContact", "WiringSpec", "contact_plane_images",
           "gds_polygons", "magic_plane_aliases", "magic_type_planes", "magic_wiring"]
