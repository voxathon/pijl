"""Source-driven Magic CIF/GDS derived-layer resolution.

Raw geometry is keyed by individual Magic GDS names (``MET1``), never by a
whole comma-separated source list (``MET1,MET1TXT``).  A source list is the
union of those independently declared raw inputs.  The resolver implements
CIF Boolean operations, growth, contact residue expansion and sequential
same-name definitions.  Unknown names and unsupported operations are errors;
they are never treated as empty geometry.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import shlex
from typing import Any, Iterable, Mapping

import numpy as np

from .engine import DrcLayerMapping, UnresolvedSelectorError, _merge_layer, parse_rects
from .magic import magic_aliases

Raw = tuple[int, int]


@dataclass(frozen=True)
class SourceSpec:
    family: str
    root: Path
    tech: Path
    cifin: Path
    calma: Path
    style: str
    scalefactor_nm: int


def source_spec(family: str, root: str | Path) -> SourceSpec:
    """Return installed read-only source paths; never modify $PDK_ROOT."""
    root = Path(root)
    if family in {"sky130", "sky130A"}:
        variant = "sky130A"
        return SourceSpec("sky130", root / variant, *(root / variant / "libs.tech/magic" / f for f in
                          ("sky130A.tech", "sky130A-cifin.tech", "sky130A-GDS.tech")), "sky130", 10)
    if family in {"ihp-sg13g2", "ihp_sg13g2", "ihp_sg13g2"}:
        variant = "ihp-sg13g2"
        return SourceSpec("ihp-sg13g2", root / variant, *(root / variant / "libs.tech/magic" / f for f in
                          ("ihp-sg13g2.tech", "ihp-sg13g2-cifin.tech", "ihp-sg13g2-GDS.tech")), "sg13g2", 10)
    if family in {"gf180mcu", "gf180mcuD"}:
        variant = "gf180mcuD"
        return SourceSpec("gf180mcuD", root / variant, *(root / variant / "libs.tech/magic" / f for f in
                          ("gf180mcuD.tech", "gf180mcuD-cifin.tech", "gf180mcuD-GDS.tech")), "import", 50)
    raise ValueError(f"unsupported Magic derived-layer PDK: {family}")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _section(text: str, name: str) -> list[str]:
    out: list[str] = []
    active = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line[:1].isspace():
            if stripped == name:
                active = True
                continue
            if active and stripped == "end":
                break
            if active and line.strip() not in {"", "end"}:
                break
        elif active:
            out.append(line)
    return out


def magic_contacts(text: str) -> dict[str, tuple[str, ...]]:
    contacts: dict[str, tuple[str, ...]] = {}
    for line in _section(text, "contact"):
        words = shlex.split(line, comments=True)
        if not words or words[0] == "stackable":
            continue
        contacts[words[0]] = tuple(words[1:])
    return contacts


def _magic_type_planes(text: str) -> dict[str, str]:
    """Return the installed GDS ``types`` table's physical tile planes.

    Magic's synonym lines are aliases for one tile type, not independent
    residues.  The first spelling in each line is the canonical CIF name;
    keep the other names as exact aliases for source paint declarations.
    """
    result: dict[str, str] = {}
    for line in _section(text, "types"):
        words = shlex.split(line, comments=True)
        if len(words) < 2 or words[0] == "comment":
            continue
        for name in words[1:].copy() if False else words[1].split(","):
            result[name] = words[0]
    return result


def contact_paint_tiles(
    direct_paint: Mapping[str, Any],
    contacts: Mapping[str, tuple[str, ...]],
    contact_cuts: Mapping[str, Any],
    definitions: Mapping[str, Any] | None = None,
) -> dict[str, tuple[tuple[int, int, int, int], ...]]:
    """Split already-painted direct wiring tiles at later contact cuts.

    ``direct_paint`` contains each CIF declaration's ordinary evaluated paint
    before contact history is considered.  The caller deliberately excludes
    Boolean/growth-derived declarations.  Contacts and their cut rectangles
    likewise come from the ordinary evaluator.  Declaration order is the
    installed CIF paint order: only residues already present when a contact is
    painted can acquire its U/L tile boundaries.
    """
    split = {name: parse_rects(rects) for name, rects in direct_paint.items()}
    for destination, members in contacts.items():
        if destination not in contact_cuts:
            continue
        cuts = parse_rects(contact_cuts[destination])
        if not len(cuts):
            continue
        for residue in members:
            tile_name = (getattr(definitions.get(residue), "name", residue)
                         if definitions is not None else residue)
            if tile_name not in split:
                continue
            pieces = [tuple(map(int, rect)) for rect in split[tile_name]]
            for bx0, by0, bx1, by1 in (tuple(map(int, r)) for r in cuts):
                next_pieces = []
                for ax0, ay0, ax1, ay1 in pieces:
                    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
                    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
                    if ix0 >= ix1 or iy0 >= iy1:
                        next_pieces.append((ax0, ay0, ax1, ay1))
                        continue
                    if ax0 < ix0:
                        next_pieces.append((ax0, iy0, ix0, iy1))
                    if ay0 < iy0:
                        next_pieces.append((ax0, ay0, ax1, iy0))
                    if iy1 < ay1:
                        next_pieces.append((ax0, iy1, ax1, ay1))
                    # The later m1 declaration repaints the full raw wiring
                    # rectangle.  Its right-hand contact residue is therefore
                    # part of that new base tile, not an independent old-tile
                    # fragment; only the left/top/bottom U boundaries survive.
                pieces = next_pieces
            # CIF paint inserts the left residue before the top/bottom/right
            # fragments of the old tile.  Sorting would lose this observable
            # per-tile order, so retain the scan insertion order here.
            split[tile_name] = parse_rects(pieces)
    return {name: tuple(tuple(map(int, rect)) for rect in split[name]) for name in split}


def _parse_magic_type_names(text: str) -> set[str]:
    """Return every installed tile spelling from the technology types section."""
    names: set[str] = set()
    for line in _section(text, "types"):
        words = shlex.split(line, comments=True)
        if len(words) >= 2:
            names.update(word for word in words[1].split(",") if word)
    return names


def _parse_magic_type_synonyms(text: str) -> dict[str, tuple[str, ...]]:
    """Return Magic tile spellings grouped by each installed types row."""
    result: dict[str, tuple[str, ...]] = {}
    for line in _section(text, "types"):
        words = shlex.split(line, comments=True)
        if len(words) >= 2:
            names = tuple(word for word in words[1].split(",") if word)
            for name in names:
                result[name] = names
    return result


def _parse_gds_type_aliases(text: str) -> dict[str, tuple[str, ...]]:
    """Read GDS ``types`` rows as source-name aliases (never as geometry)."""
    result: dict[str, tuple[str, ...]] = {}
    active = False
    for line in text.splitlines():
        if not line[:1].isspace():
            if line.strip() == "types":
                active = True
                continue
            if active and line.strip() not in {"", "end"}:
                break
        elif active:
            words = line.strip().split()
            if len(words) >= 2 and words[0] not in {"#"}:
                for source in words[1].split(","):
                    if source:
                        result.setdefault(source, tuple())
                # One GDS source may be repeated with a second spelling.
                for source in words[1].split(","):
                    if source:
                        result[source] = tuple(sorted(set(result[source]) | set(words[1].split(","))))
    return result


def _parse_calma(text: str, section: str = "cifoutput", style: str | None = None) -> dict[str, Raw]:
    """Parse the first (base) variant of each installed GDS section.

    In addition to the primary ``layer`` name, its other names and ``labels``
    are CIF raw-source aliases.  Multiple aliases with the same datatype are
    expected; a different datatype for one alias is a hard source error.
    """
    result: dict[str, Raw] = {}
    names: list[str] = []
    aliases: list[str] = []
    in_style = False
    in_base = True
    target_section = section
    section = ""
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line[:1].isspace():
            if line.strip().startswith("style "):
                words = line.strip().split()
            else:
                if line.strip() in {"cifoutput", "cifinput"}:
                    section = line.strip()
                continue
        else:
            words = line.strip().split()
        if not words:
            continue
        keyword = words[0]
        if section != target_section:
            continue
        if keyword == "style":
            in_style = (not (len(words) > 1 and words[1] == "wafflefill") and
                        (style is None or words[1] == style))
            in_base = True
            names, aliases = [], []
        elif keyword == "variants":
            if not in_style:
                continue
            values = " ".join(words[1:])
            if values == "variants (),(tiled)":
                in_style = False
            in_base = values in {"*", "()"}
            names, aliases = [], []
        elif keyword in {"layer", "templayer"}:
            if not in_style:
                continue
            names = list(words[1:])
            # A trailing ``calma NAME ...`` maps the raw operand names,
            # never the temporary destination itself.  Do not inherit a
            # preceding layer's destination into such a mapping.
            aliases = []
        elif keyword == "labels":
            if not in_style:
                continue
            names.extend(word for word in words[1:] if word not in {"noport", "port", "text"})
        elif keyword == "calma":
            if not in_style or not in_base:
                names, aliases = [], []
                continue
            if len(words) == 3 and names:
                declared, number, datatype = names, words[1], words[2]
            elif len(words) >= 4:
                declared, number, datatype = words[1:-2], words[-2], words[-1]
            else:
                raise ValueError(f"GDS line {lineno}: expected calma names number datatype")
            if datatype == "*":
                for name in dict.fromkeys(declared + aliases):
                    result[name] = None
            else:
                identity = (int(number), int(datatype))
                for name in dict.fromkeys(declared + aliases):
                    if name in result and result[name] != identity:
                        raise ValueError(f"GDS line {lineno}: conflicting identities for {name}")
                    result[name] = identity
            names, aliases = [], []
    return result


@dataclass(frozen=True)
class CifDefinition:
    name: str
    lineno: int
    sources: tuple[str, ...]
    operations: tuple[tuple[str, Any], ...]
    temporary: bool
    variant: bool = False


class _CifParser:
    def __init__(self, text: str, style: str):
        self.style = style
        self.definitions: dict[str, list[CifDefinition]] = {}
        self.raw_sources: set[str] = set()
        self.ignored_sources: set[str] = set()
        self.label_sources: set[str] = set()
        # CIF operands parsed with newok=TRUE create an implicit read plane.
        # Keep that parser-internal namespace separate from raw GDS identities.
        self.implicit_read_planes: set[str] = set()
        self._parse(text)

    def _parse(self, text: str) -> None:
        active = False
        variant = False
        current: dict[str, Any] | None = None
        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            top = not line[:1].isspace()
            words = shlex.split(stripped, comments=True)
            keyword = words[0]
            if top:
                current = None
                if keyword == "style":
                    active = len(words) > 1 and words[1] == self.style
                    variant = False
                    continue
                if keyword == "variants":
                    variant = active
                    continue
                if keyword == "end":
                    active = False
                    variant = False
                    continue
                if keyword not in {"layer", "templayer", "ignore", "labels", "and", "or", "and-not",
                                   "grow", "shrink", "bloat-all", "copyup", "squares", "boundary", "tagged",
                                   "not-square", "mask-hints", "calma", "scalefactor", "gridlimit", "options"}:
                    active = False
                    variant = False
                if active and keyword == "ignore":
                    self.ignored_sources.update(s for word in words[1:] for s in word.split(",") if s)
                if not active:
                    continue
            if not active:
                continue
            if keyword == "ignore":
                self.ignored_sources.update(s for word in words[1:] for s in word.split(",") if s)
                continue
            if keyword == "variants":
                variant = "*" if len(words) > 1 and words[1] == "*" else True
                continue
            if keyword in {"layer", "templayer"}:
                if len(words) < 2:
                    raise ValueError(f"CIF line {lineno}: layer requires a name")
                sources = tuple(s for word in words[2:] for s in word.split(",") if s)
                current = {"name": words[1], "lineno": lineno, "sources": sources, "ops": [],
                           "temporary": keyword == "templayer", "variant": variant}
                self.definitions.setdefault(words[1], []).append(current)
                self.raw_sources.update(sources)
                continue
            if current is None:
                continue
            if keyword == "ignore":
                self.ignored_sources.update(s for word in words[1:] for s in word.split(",") if s)
                continue
            if keyword == "labels":
                if len(words) > 1:
                    self.label_sources.update(
                        source for word in words[1:] for source in word.split(",") if source
                    )
                continue
            if keyword == "mask-hints":
                current["ops"].append((keyword, words[1:2]))
                continue
            if keyword in {"boundary", "calma"}:
                continue
            if keyword == "not-square":
                current["ops"].append((keyword, ()))
            elif keyword == "tagged":
                current["ops"].append((keyword, tuple(words[1:])))
            elif keyword == "bloat-all":
                if len(words) != 3:
                    raise ValueError(f"CIF line {lineno}: bloat-all requires seed and target planes")
                operands = tuple(tuple(word.split(",")) for word in words[1:])
                current["ops"].append((keyword, operands))
                self.raw_sources.update(source for group in operands for source in group)
            elif keyword in {"and", "or", "and-not", "copyup"}:
                if len(words) < 2:
                    raise ValueError(f"CIF line {lineno}: {keyword} requires an operand")
                operands = tuple(s for s in words[1].split(",") if s)
                current["ops"].append((keyword, operands))
                self.raw_sources.update(operands)
            elif keyword in {"grow", "shrink"}:
                if len(words) < 2:
                    raise ValueError(f"CIF line {lineno}: {keyword} requires a value")
                current["ops"].append((keyword, int(words[1])))
            else:
                raise ValueError(f"CIF line {lineno}: unsupported operation {keyword}")

    def base(self) -> list[CifDefinition]:
        result: list[CifDefinition] = []
        for definitions in self.definitions.values():
            for d in definitions:
                if not d["variant"] or d.get("variant") == "*":
                    result.append(CifDefinition(d["name"], d["lineno"], d["sources"],
                                                tuple(d["ops"]), d["temporary"], d["variant"]))
        return sorted(result, key=lambda d: d.lineno)


class DerivedLayerResolver:
    """Compile and execute a selected Magic CIF input style exactly in order."""

    def __init__(self, spec: SourceSpec, raw_geometry: Mapping[str, Any],
                 labels: Mapping[str, Any] | None = None) -> None:
        self.spec = spec
        tech_text = spec.tech.read_text(encoding="utf-8")
        cifin_text = spec.cifin.read_text(encoding="utf-8")
        calma_text = spec.calma.read_text(encoding="utf-8")
        self.source_hashes = {p.name: _sha(p) for p in (spec.tech, spec.cifin, spec.calma)}
        self.contacts = magic_contacts(tech_text)
        self.aliases = magic_aliases(tech_text)
        self.magic_type_names = _parse_magic_type_names(tech_text)
        self.magic_type_planes = _magic_type_planes(spec.calma.read_text(encoding="utf-8"))
        self.output_identities = _parse_calma(calma_text, "cifoutput")
        self.raw_identities = _parse_calma(cifin_text, "cifinput", spec.style)
        self.wildcard_sources = {name for name, identity in self.raw_identities.items()
                                 if identity is None}
        self.raw_identities = {name: identity for name, identity in self.raw_identities.items()
                               if identity is not None}
        self.gds_type_aliases = _parse_gds_type_aliases(calma_text)
        # The GDS file explicitly declares all CIF sources on its types rows,
        # including names absent from the ``calma`` section (e.g. METnTXT).
        for source, spellings in self.gds_type_aliases.items():
            if source in self.raw_identities:
                continue
            for target in (source, *spellings):
                if target in self.raw_identities:
                    self.raw_identities[source] = self.raw_identities[target]
                    break
        if spec.family == "sky130":
            # sky130A-GDS.tech declares cap1/c1=CAPM and
            # cap2/c2=CAPM2,CAP2M.  Preserve just these DRC plane aliases;
            # importing every first-column GDS type would incorrectly turn
            # unrelated CIF temporaries and raw names into public aliases.
            for plane, raw_name in (("c1", "CAPM"), ("c2", "CAPM2")):
                if raw_name not in self.raw_identities:
                    continue
                self.raw_identities.setdefault(plane, self.raw_identities[raw_name])
                self.gds_type_aliases[plane] = (plane, raw_name)
                if raw_name in raw_geometry:
                    raw_geometry.setdefault(plane, raw_geometry[raw_name])
                if plane in raw_geometry:
                    raw_geometry.setdefault(raw_name, raw_geometry[plane])

        # GF180 CIF uses short source names while its GDS section names the
        # corresponding vendor layers COMP/METALn.  Bind only those exact
        # source aliases; all other unknown names remain hard errors.
        if spec.family == "gf180mcuD":
            for alias, vendor in (("DIFF", "COMP"), ("POLY", "POLY2"),
                                  ("CONT", "CONTACT"),
                                  *(('MET%d' % n, 'METAL%d' % n) for n in range(1, 6)),
                                  *(('VIA%d' % n, 'VIA%d' % n) for n in range(1, 6))):
                if vendor in self.raw_identities:
                    self.raw_identities.setdefault(alias, self.raw_identities[vendor])
                # CALMA input names are DIFF/POLY/MET1 while the GDS output
                # names are COMP/POLY2/METAL1.  Both spellings refer to the
                # same source identity; preserve the caller's geometry.
                if vendor in raw_geometry:
                    raw_geometry.setdefault(alias, raw_geometry[vendor])
                if alias in raw_geometry:
                    raw_geometry.setdefault(vendor, raw_geometry[alias])
        parser = _CifParser(cifin_text, spec.style)
        if spec.family == "sky130":
            # Parse only the installed DRC-style planes used by the four LU
            # error-plane blocks and their private reach operands.  These
            # temporaries are not raw GDS streams or Magic public types.
            # Other CIF-output styles contain unrelated fill operations and
            # same-named paint recipes and are not valid input declarations.
            output_text = spec.tech.with_name("sky130A-cifout.tech").read_text(encoding="utf-8")
            lines = output_text.splitlines()
            for name in ("pwell_in_dnwell", "ptap_reach", "ntap_reach",
                         "nwell_with_tap", "nwell_missing_tap",
                         "dptap_reach", "dptap_missing", "ptap_missing",
                         "ntap_missing"):
                start = next(i for i, line in enumerate(lines)
                             if line.strip().split()[:2] == ["templayer", name])
                stop = next((i for i in range(start + 1, len(lines))
                             if not lines[i][:1].isspace()), len(lines))
                block = ["style drc", *lines[start:stop], "end"]
                extra = _CifParser("\n".join(block), "drc")
                for definition in extra.base():
                    parser.definitions.setdefault(name, []).append({
                        "name": definition.name, "lineno": definition.lineno,
                        "sources": definition.sources, "ops": definition.operations,
                        "temporary": definition.temporary, "variant": definition.variant,
                    })
                    parser.raw_sources.update(definition.sources)
        # Magic CIFrdtech.c parses layer/templayer sources and and/or/and-not
        # operands through CIFParseReadLayers(..., TRUE).  CIFReadNameToType
        # creates an initially empty read plane when such a name is new.
        # Without a CALMA identity or a layer declaration, GDS cannot paint
        # that plane (IHP's LI in pdiccopy is the installed example).  This is
        # CIF-parser state, not a public Magic selector or a guessed raw alias.
        declared = set(parser.definitions) | set(self.raw_identities)
        self.implicit_read_planes = {
            name for name in parser.raw_sources - declared
            if any(name in definition["sources"]
                   or any(operation in {"and", "or", "and-not"}
                          and name in operands
                   for operation, operands in definition["ops"])
                   for definitions in parser.definitions.values()
                   for definition in definitions
                   if not definition["variant"] or definition["variant"] == "*")
        }
        # Magic ``active`` declarations are in its compose section.  They
        # spell the same physical paint type, not independent source layers.
        # Bind only alternatives with an installed CIF input definition.
        self.derived_synonyms: dict[str, str] = {}
        # Magic active spellings identify the same physical CIF paint.
        for line in _section(tech_text, "types"):
            words = shlex.split(line, comments=True)
            # ``-active`` is Magic's alternate plane declaration for a
            # derived paint type, not a different alias namespace.  IHP uses
            # it for the ESD FET spellings; their aliases still share the
            # ordinary CIF recipe (hvnmosesd -> hvnfetesd).
            if not words or words[0] not in {"active", "-active"}:
                continue
            names = words[1].split(",")
            for alias in names:
                for target in names:
                    if alias != target and target in parser.definitions:
                        self.derived_synonyms.setdefault(alias, target)
                        break
        # GDS ``types`` rows declare the short CIF source aliases explicitly.
        # Bind each short spelling to the same raw geometry as its first
        # canonical name, retaining every supplied spelling for diagnostics.
        # GDS ``types`` rows declare short CIF source aliases explicitly.
        # Use the already parsed mapping, not a second ad-hoc line parser.
        for source, spellings in self.gds_type_aliases.items():
            target = spellings[0]
            if target == source and len(spellings) > 1:
                target = spellings[1]
            if target in raw_geometry:
                raw_geometry.setdefault(source, raw_geometry[target])
            if source in raw_geometry:
                for alias in spellings:
                    raw_geometry.setdefault(alias, raw_geometry[source])
            for alias in spellings:
                if alias in raw_geometry:
                    raw_geometry.setdefault(source, raw_geometry[alias])
            if target in self.raw_identities:
                self.raw_identities.setdefault(source, self.raw_identities[target])
        definitions = parser.base()
        self.definitions: dict[str, CifDefinition] = {}
        self.definition_sequences: dict[str, tuple[CifDefinition, ...]] = {}
        self.definition_order: list[str] = []
        for definition in definitions:
            # Repeated CIF layer declarations contribute additional paint to
            # the same Magic type. They are not overrides. Keep source order
            # and evaluate each declaration independently before unioning.
            self.definition_sequences.setdefault(definition.name, []).append(definition)  # type: ignore[union-attr]
            self.definitions[definition.name] = definition
            if definition.name not in self.definition_order:
                self.definition_order.append(definition.name)
        self.definition_sequences = {name: tuple(seq) for name, seq in self.definition_sequences.items()}
        if spec.family in {"gf180mcuD", "sky130", "ihp-sg13g2"}:
            # Installed Magic types spell physical paint names such as
            # metal5/m5/met5 while CIF declares only m5.  Bind these exact
            # spellings to the compiled source declaration and its complete
            # sequence.  Adding parser keys cannot work: parser.base() was
            # already materialized and retains each declaration's own name.
            for source_name, spellings in {
                "ndiff": ("ndif",), "pdiff": ("pdif",),
                "mvndiff": ("mvndif",), "mvpdiff": ("mvpdif",),
                "m1": ("met1", "metal1"), "m2": ("met2", "metal2"),
                "m3": ("met3", "metal3"), "m4": ("met4", "metal4"),
                "m5": ("met5", "metal5"), "poly": ("poly",),
                "locali": ("li",),
            }.items():
                if source_name in self.definition_sequences:
                    for spelling in spellings:
                        self.definition_sequences.setdefault(
                            spelling, self.definition_sequences[source_name]
                        )
                        self.definitions.setdefault(spelling, self.definitions[source_name])
        self.contact_cif_sources: dict[str, str] = {}
        if spec.family == "sky130":
            for contact, target in (("via2", "m3c"), ("v2", "m3c"),
                                    ("via1", "m2c"), ("v1", "m2c")):
                if contact in self.contacts and target in self.definition_sequences:
                    self.definition_sequences[contact] = self.definition_sequences[target]
                    self.definitions[contact] = self.definitions[target]
        if spec.family == "ihp-sg13g2":
            # The technology's types table declares v1/via1, v2/via2, ... as
            # spellings of the same Magic contact.  The corresponding CALMA
            # source is VIA1/VIA2; retain that source identity for /mN image
            # selection, rather than treating vN as a new contact definition.
            for line in _section(tech_text, "types"):
                words = shlex.split(line, comments=True)
                if len(words) != 2:
                    continue
                spellings = words[1].split(",")
                for candidate in spellings:
                    if candidate not in self.contacts:
                        continue
                    for spelling in spellings:
                        raw_name = ("VIA" + spelling[1:]
                                    if spelling.startswith("v") and spelling[1:].isdigit() else "")
                        if (spelling not in self.contacts and raw_name
                                and raw_name in self.raw_identities):
                            self.contacts[spelling] = self.contacts[candidate]
                            self.definition_sequences[spelling] = self.definition_sequences.get(raw_name, ())
                            self.contact_cif_sources[spelling] = raw_name
        for contact in self.contacts:
            sequence = self.definition_sequences.get(contact, ())
            sources = {source for definition in sequence for source in definition.sources}
            if len(sources) == 1:
                self.contact_cif_sources[contact] = next(iter(sources))
        if spec.family == "sky130" and "obsmcon" in self.contacts:
            # No installed CIF/GDS input declares an obsmcon cut.  Retain the
            # declared contact with empty geometry instead of borrowing MCON.
            self.definition_sequences.setdefault("obsmcon", ())
        if spec.family == "sky130":
            # sky130A-GDS.tech:129 explicitly declares v1 VIA1.  The m2c CIF
            # recipe above is output paint; /m1 and /m2 must use imported VIA1.
            for alias in ("v1", "via1"):
                if "VIA1" in self.raw_identities:
                    if alias not in self.contacts and "via1" in self.contacts:
                        self.contacts[alias] = self.contacts["via1"]
                    if alias not in self.definition_sequences:
                        self.definition_sequences[alias] = self.definition_sequences.get("via1", ())
                    self.contact_cif_sources[alias] = "VIA1"
        # CIF contact names can be referenced by Magic's type aliases even
        # when no standalone CIF layer declaration exists.
        for alias, target in {"via1": "m1c", "via2": "m2c", "via3": "m3c", "via4": "m4c"}.items():
            if alias not in self.definitions and target in self.definitions:
                self.definitions[alias] = self.definitions[target]
        self.operations = sorted({op for d in self.definitions.values() for op, _ in d.operations})
        # ``copyup`` has two operand forms in Magic.  ``copyup foo`` in a
        # declaration with no sources copies the accumulated paint of foo;
        # this is how x...check forwarders work.  In a sourced declaration it
        # copies the current local result into foo.  A self-copy therefore
        # contributes the pre-copy result once, not the copied plane twice.
        # CALMA destinations alter a parent raw plane and require hierarchy.
        self.check_copyups: dict[str, tuple[tuple[str, int, int, bool], ...]] = {}
        self.copyup_declarations: list[tuple[str, int, int, tuple[str, ...], bool]] = []
        self.check_definitions: dict[str, CifDefinition] = {}
        self.copyup_declarations: list[tuple[str, int, int, tuple[str, ...], bool]] = []
        for definition in definitions:
            for index, (operation, operands) in enumerate(definition.operations):
                if operation != "copyup":
                    continue
                bare_operand = not definition.sources
                for operand in operands:
                    if operand not in self.raw_identities:
                        self.check_definitions.setdefault(operand, CifDefinition(
                            operand, definition.lineno, (), (), True
                        ))
                    self.check_copyups.setdefault(operand, tuple())
                    self.check_copyups[operand] += ((definition.name, definition.lineno, index, bare_operand),)
                    self.copyup_declarations.append((definition.name, definition.lineno, index,
                                                     tuple(operands), bare_operand))
        self.check_copyups = {name: tuple(entries) for name, entries in self.check_copyups.items()}
        self.implicit_read_planes.difference_update(self.check_copyups)
        # GDS input does not create ldndiff/ldpdiff or ldndc/ldpdc.
        # The installed CIF-input stream has no definitions for these four
        # Magic types.  They are *drawn* LDD paints whose only installed
        # source recipe is CIF-output generation (ldbreak/ldbreak1/ldbreak2
        # and MVNSD/MVPSD).  Do not manufacture them by intersecting CONTACT
        # with ordinary active check paint: that invents tiny active pieces
        # under every ordinary contact and turns a DRC-clean cell into a
        # diffusion violation.  They remain unresolved until an independent
        # source-faithful LDD input derivation is implemented.
        self.contact_residues: dict[str, str] = {}
        self.contact_cuts: dict[str, str] = {}
        # These GF180 paints are drawn Magic types with no CIF-input layer,
        # templayer, or CALMA input declaration.  GDS import therefore starts
        # with an empty plane for each one.  Their only installed recipes are
        # CIF-output ldbreak operations, which describe export from Magic
        # paint and cannot be inverted into GDS geometry.  In particular,
        # CONTACT is not evidence of ldndc/ldpdc paint.  Keep this inventory
        # explicit: unrelated unknown Magic types must still fail closed.
        self.drawn_only_input_layers: set[str] = set()
        if spec.family == "gf180mcuD":
            drawn_only = {"ldndiff", "ldpdiff", "ldndiffc", "ldpdiffc"}
            for line in _section(tech_text, "types") + _section(tech_text, "contact"):
                words = shlex.split(line, comments=True)
                if not words or words[0] != "active":
                    continue
                names = tuple(words[1].split(","))
                if names and names[0] in drawn_only:
                    if any(name in parser.definitions or name in self.raw_identities
                           or name in self.output_identities for name in names):
                        raise ValueError(
                            f"drawn-only GF180 input declaration unexpectedly has geometry: {names}"
                        )
                    self.drawn_only_input_layers.update(names)
            if not drawn_only.issubset(self.drawn_only_input_layers):
                raise ValueError("installed GF180 LDD type declarations are incomplete")
        self.ignored_sources = parser.ignored_sources
        self.label_sources = parser.label_sources
        # Magic's aliases table uses physical type names; these are aliases of
        # CIF output definitions, not raw GDS labels.  Only exact explicit
        # installed aliases are accepted, never prefix-based inference.
        if spec.family == "sky130":
            aliases = {"li": "locali", "met1": "m1", "met2": "m2", "met3": "m3",
                       "met4": "m4", "met5": "m5", "poly": "poly",
                       "metal1": "m1", "metal2": "m2", "metal3": "m3"}
            for alias, target in aliases.items():
                if alias not in self.definitions and target in self.definitions:
                    self.definitions[alias] = self.definitions[target]
        elif spec.family == "ihp-sg13g2":
            # DRC plane suffixes use short mN names while Magic contact
            # declarations use metalN.  These are plane-name synonyms only;
            # they do not invent a tile or a contact.
            for index in range(1, 8):
                self.derived_synonyms[f"m{index}"] = f"metal{index}"
            # Derived well-check planes are CIF temporaries; both source names
            # are documented by the installed copyup statements.
            for target in ("nwelcheck", "hvcheck"):
                if target not in self.definitions:
                    self.definitions[target] = CifDefinition(target, 0, ("NWELL" if target == "nwelcheck" else "THKOX",), (), True)

        if spec.family == "gf180mcuD":
            for alias, target in (("ndif", "ndiff"), ("pdif", "pdiff"),
                                  ("mvndif", "mvndiff"), ("mvpdif", "mvpdiff"),
                                  
                                  ("met1", "m1"), ("met2", "m2"),
                                  ("met3", "m3"), ("met4", "m4"), ("met5", "m5")):
                self.derived_synonyms[alias] = target
            # The DRC deck calls the via/contact paint by its GDS name. The
            # CIF contact name differs (m1c for v1, m2c for v2, etc.).
            for alias, target in (("via1", "m2c"), ("via2", "m3c")):
                self.derived_synonyms[alias] = target
        self.raw_geometry: dict[str, np.ndarray] = {}
        self._pending_raw = dict(raw_geometry)
        self.labels: dict[str, list[tuple[str, np.ndarray]]] | None = None
        self.set_labels(labels)
        self.geometry: dict[str, np.ndarray] = {}
        # While a CIF declaration is executing, its named plane contains the
        # result accumulated so far.  Operations later in that declaration
        # (including copyup forwarding) read this plane rather than restarting
        # the declaration.  Keep it separate from the completed-result cache.
        self.partial_geometry: dict[str, np.ndarray] = {}
        self.evaluating: set[str] = set()
        self.evaluated: set[str] = set()
        self.hierarchical = False
        self.incoming_copyups: set[str] = set()

    def with_geometry(self, raw_geometry: Mapping[str, Any],
                      labels: Mapping[str, Any] | None = None) -> "DerivedLayerResolver":
        """Reuse parsed installed declarations with a fresh geometry binding.

        The source parser is deterministic and immutable after construction;
        all per-cell arrays, evaluation caches and pending declarations belong
        to the returned resolver. This is used by ``source_cache``.
        """
        clone = object.__new__(DerivedLayerResolver)
        clone.spec = self.spec
        clone.contacts = self.contacts
        clone.contact_cif_sources = self.contact_cif_sources
        clone.aliases = self.aliases
        clone.magic_type_names = self.magic_type_names
        clone.magic_type_planes = self.magic_type_planes
        clone.raw_identities = self.raw_identities
        clone.wildcard_sources = self.wildcard_sources
        clone.gds_type_aliases = self.gds_type_aliases
        clone.definitions = self.definitions
        clone.definition_sequences = self.definition_sequences
        clone.definition_order = self.definition_order
        clone.check_copyups = self.check_copyups
        clone.copyup_declarations = self.copyup_declarations
        clone.check_definitions = self.check_definitions
        clone.contact_residues = self.contact_residues
        clone.contact_cuts = self.contact_cuts
        clone.drawn_only_input_layers = self.drawn_only_input_layers
        clone.implicit_read_planes = self.implicit_read_planes
        clone.ignored_sources = self.ignored_sources
        clone.output_identities = self.output_identities
        clone.label_sources = self.label_sources
        clone.derived_synonyms = self.derived_synonyms
        clone.source_hashes = self.source_hashes
        clone.raw_geometry = {}
        clone._pending_raw = dict(raw_geometry)
        clone.labels = None
        clone.set_labels(labels)
        clone.geometry = {}
        clone.partial_geometry = {}
        clone.evaluating = set()
        clone.evaluated = set()
        clone.hierarchical = False
        clone.incoming_copyups = set()
        return clone

    @property
    def raw_sources(self) -> tuple[str, ...]:
        return tuple(sorted(set(self.raw_identities) | set(self.definitions)))

    def _raw(self, name: str) -> np.ndarray:
        # Magic aliases describe derived paint; raw CIF names are only their
        # own CALMA streams.  Never expand ``nwell`` to NPLUS here.
        if name in self.ignored_sources or (name in self._pending_raw and self._pending_raw[name] is None):
            return parse_rects([])
        if name in self.wildcard_sources:
            supplied = self.raw_geometry.get(name, self._pending_raw.get(name, ()))
            if len(supplied):
                raise UnresolvedSelectorError(
                    f"wildcard GDS layer {name!r} has no unique datatype; "
                    "supplying geometry is ambiguous")
            self._pending_raw[name] = None
            self.raw_geometry[name] = parse_rects([])
            return self.raw_geometry[name]
        if name in self.raw_geometry:
            return self.raw_geometry[name]
        if name not in self._pending_raw and name in self.raw_identities:
            # A declared CALMA stream absent from a particular cell is empty.
            # This does not declare syntax such as METnRES that has no CALMA.
            self._pending_raw[name] = self.raw_identities[name]
        if name in getattr(self, "implicit_read_planes", ()):
            # This name was created by Magic's CIF read parser, not by CALMA.
            # It remains empty under GDS input and cannot be supplied directly.
            result = parse_rects([])
            self.raw_geometry[name] = result
            return result
        if name not in self._pending_raw:
            # CIF ``labels`` can name an optional stream not present in the
            # installed GDS ``calma`` inventory.  With no declared identity it
            # cannot match a GDS shape, so its empty plane is deterministic.
            if name in self.label_sources:
                return parse_rects([])
            raise UnresolvedSelectorError(f"raw GDS layer {name!r} required by Magic CIF input was not declared")
        geometry = self._pending_raw.pop(name)
        if geometry is None:
            result = parse_rects([])
        elif isinstance(geometry, (tuple, list)) and len(geometry) == 2 and all(
                isinstance(v, (int, np.integer)) for v in geometry):
            # Identity-only declarations are accepted for a no-geometry
            # selector report, never mistaken for actual geometry.
            number, datatype = int(geometry[0]), int(geometry[1])
            if number < 0 or datatype < 0:
                raise ValueError(f"raw layer {name!r} has invalid GDS identity {geometry}")
            result = parse_rects([])
        else:
            result = parse_rects(geometry)
        self.raw_geometry[name] = result
        return result

    def set_labels(self, labels: Mapping[str, Any] | None) -> None:
        """Bind exact Magic label text and rectangles by CIF source.

        ``None`` means that labels were not transported and is intentionally
        different from an empty mapping.  A ``tagged`` operation cannot safely
        treat missing label evidence as an empty plane.
        """
        if labels is None:
            self.labels = None
            return
        bound: dict[str, list[tuple[str, np.ndarray]]] = {}
        for source, by_text in labels.items():
            if not isinstance(by_text, Mapping):
                raise TypeError("CIF labels must map each source to text -> rectangles")
            records: list[tuple[str, np.ndarray]] = []
            for text, rectangles in by_text.items():
                raw = np.asarray(rectangles, dtype=np.int64)
                if raw.size == 0:
                    continue
                if raw.ndim == 1:
                    raw = raw.reshape(1, 4)
                if raw.ndim != 2 or raw.shape[1] != 4:
                    raise ValueError("CIF label geometry must be one rectangle or an Nx4 array")
                records.extend((str(text), np.asarray(rect, dtype=np.int64)) for rect in raw)
            bound[str(source)] = records
        self.labels = bound

    def _tagged(self, tag: str, drawn: np.ndarray, source: str) -> np.ndarray:
        """Magic CIF ``tagged tag source`` on connected source paint.

        Magic's CIFgen.c finds exact, case-sensitive labels whose rectangles
        overlap source paint, then propagates through connected source paint.
        No other layer is allowed to supply tag connectivity.
        """
        if self.labels is None:
            raise UnresolvedSelectorError(
                f"CIF tagged {tag!r} on {source!r} requires Magic text labels; "
                "none were supplied to the geometry adapter"
            )
        drawn = parse_rects(drawn)
        if len(drawn) == 0:
            return drawn
        records = list(self.labels.get(source, ()))
        alias = self.aliases.get(source)
        if alias is not None and alias != source:
            records.extend(self.labels.get(alias, ()))
        if not any(text == tag for text, _ in records):
            return parse_rects([])
        from .engine import _components
        selected: list[np.ndarray] = []
        for component in _components(drawn):
            for text, label_rect in records:
                if text != tag:
                    continue
                # CIFgen's overlap test is inclusive, including point labels.
                if np.any((component[:, 0] <= label_rect[2])
                          & (component[:, 2] >= label_rect[0])
                          & (component[:, 1] <= label_rect[3])
                          & (component[:, 3] >= label_rect[1])):
                    selected.append(component)
                    break
        if not selected:
            return parse_rects([])
        return parse_rects(np.concatenate(selected, axis=0))

    @staticmethod
    def _bloat_all(seeds: np.ndarray, target: np.ndarray) -> np.ndarray:
        """Return target paint connected to any seed (Magic ``bloat-all``).

        CIFgen.c seeds an unbounded flood at every overlap of the seed and
        target planes, then paints the whole connected target region.  Target
        components not reached by a seed remain absent.  Connectivity uses
        Magic tile edge/corner contact, exactly as ``tagged`` below.
        """
        from .engine import _components
        seeds, target = parse_rects(seeds), parse_rects(target)
        if not len(seeds) or not len(target):
            return parse_rects([])
        selected: list[np.ndarray] = []
        for component in _components(target):
            if np.any((component[:, 0, None] <= seeds[:, 2])
                      & (component[:, 2, None] >= seeds[:, 0])
                      & (component[:, 1, None] <= seeds[:, 3])
                      & (component[:, 3, None] >= seeds[:, 1])):
                selected.append(component)
        return (parse_rects(np.concatenate(selected, axis=0))
                if selected else parse_rects([]))

    def _source(self, name: str) -> np.ndarray:
        if name.startswith("*"):
            # CIF-output DRC temporaries can consume Magic wildcard paint
            # selectors (sky130 ntap_missing: *pdiff,*mvpdiff).  A star does
            # not name a CALMA wildcard stream here: DBtechname expands it to
            # the painted residue types and their stacking contacts.  Use the
            # same selector semantics as DRC instead of the empty raw plane.
            return self.selector(name)
        if name in self.check_definitions:
            definition = self.check_definitions[name]
            if name in self.evaluating and not definition.sources and not definition.operations:
                # Parser-created copyup destinations model Magic's initially
                # empty cifCurReadPlanes entry.  Ordinary CIF operations read
                # this accumulated plane; they do not recursively generate all
                # of its copyup contributors.  Explicit selector resolution
                # still calls _evaluate_check(name) and assembles them.
                return self.partial_geometry.get(name, parse_rects([]))
            return self._evaluate_check(name)
        if name in self.definitions:
            return self.evaluate(name)
        # Check that a raw name really has a CALMA declaration; Magic alias
        # expansion is applied by selector(), never by this raw lookup.
        return self._raw(name)

    def _merge(self, rectangles: Iterable[np.ndarray]) -> np.ndarray:
        from .engine import _merge_layer
        pieces = [parse_rects(r) for r in rectangles if len(r)]
        return _merge_layer(np.concatenate(pieces)) if pieces else parse_rects([])

    @staticmethod
    def _and(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        from .engine import _merge_layer
        a, b = parse_rects(a), parse_rects(b)
        if not len(a) or not len(b):
            return parse_rects([])
        pieces = []
        order = np.argsort(b[:, 0], kind="stable")
        for ar in a:
            for bi in order:
                br = b[bi]
                if br[0] >= ar[2]:
                    break
                if br[2] <= ar[0] or br[1] >= ar[3] or br[3] <= ar[1]:
                    continue
                pieces.append((max(int(ar[0]), int(br[0])), max(int(ar[1]), int(br[1])),
                               min(int(ar[2]), int(br[2])), min(int(ar[3]), int(br[3]))))
        return _merge_layer(np.asarray(pieces, dtype=np.int64)) if pieces else parse_rects([])

    @staticmethod
    def _subtract(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        from .engine import _merge_layer
        pieces = [tuple(map(int, r)) for r in parse_rects(a)]
        for br in parse_rects(b):
            next_pieces: list[tuple[int, int, int, int]] = []
            bx0, by0, bx1, by1 = map(int, br)
            for ax0, ay0, ax1, ay1 in pieces:
                ix0, iy0 = max(ax0, bx0), max(ay0, by0)
                ix1, iy1 = min(ax1, bx1), min(ay1, by1)
                if ix0 >= ix1 or iy0 >= iy1:
                    next_pieces.append((ax0, ay0, ax1, ay1))
                    continue
                if ay0 < iy0:
                    next_pieces.append((ax0, ay0, ax1, iy0))
                if iy1 < ay1:
                    next_pieces.append((ax0, iy1, ax1, ay1))
                if ax0 < ix0:
                    next_pieces.append((ax0, iy0, ix0, iy1))
                if ix1 < ax1:
                    next_pieces.append((ix1, iy0, ax1, iy1))
            pieces = next_pieces
            if not pieces:
                break
        return _merge_layer(np.asarray(pieces, dtype=np.int64)) if pieces else parse_rects([])

    def _grow(self, rectangles: np.ndarray, distance: int) -> np.ndarray:
        """Magic CIF Manhattan grow: exact integer nm at CIF scale."""
        # CIF input ``scalefactor 50 nanometers`` defines the source
        # distance unit; grow/shrink operands are not multipliers of it.
        # Geometry and DRC values are both represented in integer nm.
        amount = int(distance)
        rects = parse_rects(rectangles)
        if not amount or not len(rects):
            return rects.copy()
        if amount > 0:
            return self._merge(rects + np.array([-amount, -amount, amount, amount]))
        amount = -amount
        # Magic CIF shrink grows the *space* tiles by ``amount`` and keeps the
        # complement.  A solid tile narrower than ``2 * amount`` in either axis
        # is therefore completely overgrown and vanishes; it must not be
        # re-normalised into a sliver.  Drop collapsed rectangles explicitly
        # before intersecting with the original geometry.
        inset = rects - np.array([-amount, -amount, amount, amount])
        keep = (inset[:, 2] > inset[:, 0]) & (inset[:, 3] > inset[:, 1])
        inset = inset[keep]
        if not len(inset):
            return parse_rects([])
        return self._and(inset, rects)

    def _evaluate_check(self, name: str, *, export: bool = False) -> np.ndarray:
        """Evaluate a flattened copyup check plane from its local operand.

        The x-forwarder has no ordinary CIF sources.  The synthetic definition
        therefore evaluates its own operations (normally none) over the local
        result of the copyup statement, then merges all direct contributors.
        This is not a hierarchy claim: only flattened local geometry is used.
        """
        if name in self.geometry:
            return self.geometry[name]
        if self.hierarchical and not export:
            return parse_rects([])
        if name in self.evaluating:
            if name in self.incoming_copyups:
                return parse_rects([])
            raise ValueError(f"cyclic Magic copyup check plane: {name}")
        definition = self.check_definitions.get(name)
        if definition is None and self.hierarchical and name in self.check_copyups:
            definition = CifDefinition(name, 0, (), (), True)
        if definition is None:
            raise UnresolvedSelectorError(f"copyup check plane {name!r} has no local source definition")
        self.evaluating.add(name)
        try:
            # Forwarders have no sources; their source is the preceding
            # temporary's result.  Find the actual copyup contributor and
            # execute the source declaration up to (not including) copyup.
            pieces: list[np.ndarray] = []
            for source_name, lineno, index, bare_operand in self.check_copyups.get(name, ()):
                source_definition = self.definitions[source_name]
                for current in self.definition_sequences.get(source_name, (source_definition,)):
                    if current.lineno != lineno:
                        continue
                    if name in current.sources:
                        # ``templayer xfoo foo; copyup foo`` forwards foo's
                        # accumulated paint to the parent.  It is not a new
                        # local contribution to foo itself.
                        continue
                    if bare_operand:
                        # A bare forwarder exports accumulated source paint,
                        # including child copyups received by this cell.
                        pieces.append(self._source(source_name))
                        continue
                    result = self._merge(self._source(s) for s in current.sources)
                    for operation, operand in current.operations[:index]:
                        result = self._apply_operation(result, operation, operand, current)
                    if self.hierarchical:
                        # Magic paints the generated plane into the parent,
                        # not into this cell.  Keep this only in the private
                        # generator view, never in the cell's check view.
                        self.geometry[source_name] = parse_rects([])
                    pieces.append(result)
            if not pieces:
                # A check plane populated only by ``copyup`` can legitimately
                # be empty in a flattened layout.  Unknown selectors are still
                # rejected before reaching this source-backed definition; do
                # not turn that distinction into fabricated child geometry.
                result = parse_rects([])
                self.geometry[name] = result
                self.evaluated.add(name)
                return result
            result = self._merge(pieces)
            self.geometry[name] = result
            self.evaluated.add(name)
            return result
        finally:
            self.evaluating.remove(name)

    def _apply_operation(self, result: np.ndarray, operation: str, operand: Any,
                         current: CifDefinition) -> np.ndarray:
        if operation == "tagged":
            tag, source = operand
            return self._tagged(str(tag), self._source(str(source)), str(source))
        if operation == "or":
            return self._merge([result, *(self._source(s) for s in operand)])
        if operation == "and":
            return self._and(result, self._merge(self._source(s) for s in operand))
        if operation == "and-not":
            return self._subtract(result, self._merge(self._source(s) for s in operand))
        if operation == "grow":
            return self._grow(result, int(operand))
        if operation == "shrink":
            return self._grow(result, -int(operand))
        if operation == "copyup":
            return result
        raise UnresolvedSelectorError(
            f"CIF {operation} at line {current.lineno} for {current.name} is not implemented")

    def evaluate(self, name: str) -> np.ndarray:
        if name in self.check_definitions:
            return self._evaluate_check(name)
        if name in self.ignored_sources:
            return parse_rects([])
        if name in self.geometry:
            return self.geometry[name]
        definition = self.definitions.get(name)
        if definition is None and name.startswith("MASKHINTS_"):
            # Property planes are published by CIF mask-hints directives.
            # Selecting one explicitly forces all such source declarations;
            # a name with no producer is an absent (empty) Magic property.
            for source_name, sequence in self.definition_sequences.items():
                if any(operation == "mask-hints" and tuple(operands) == (name.removeprefix("MASKHINTS_"),)
                       for definition in sequence for operation, operands in definition.operations):
                    self.evaluate(source_name)
                    break
            if name in self.geometry:
                return self.geometry[name]
            result = parse_rects([])
            self.geometry[name] = result
            return result
        if definition is None and name in self.drawn_only_input_layers:
            # No installed input stream can carry this drawn-only Magic paint.
            result = parse_rects([])
            self.geometry[name] = result
            self.evaluated.add(name)
            return result
        if definition is None and name in self.derived_synonyms:
            target = self.derived_synonyms[name]
            result = self.evaluate(target)
            self.geometry[name] = result
            return result
        if definition is None:
            if name in self.aliases:
                # Aliases are unions of Magic paint types, not CIF sources.
                # Expand them recursively (including * type/contact synonyms)
                # exactly as a DRC selector does.
                if name in self.evaluating:
                    raise ValueError(f"cyclic Magic alias: {name}")
                self.evaluating.add(name)
                try:
                    result = self._merge(
                        self.evaluate(expanded)
                        for alias in self.aliases[name]
                        for expanded in self.expand(alias)
                    )
                    self.geometry[name] = result
                    self.evaluated.add(name)
                    return result
                finally:
                    self.evaluating.remove(name)
            if name in getattr(self, "magic_type_names", ()):
                # A declared Magic tile type exists in the technology database
                # even when no CIF declaration paints it on GDS input.  IHP's
                # obstruction types are the installed example.  This is not a
                # raw alias and unknown spellings remain hard errors.
                result = parse_rects([])
                self.geometry[name] = result
                self.evaluated.add(name)
                return result
            raise UnresolvedSelectorError(f"no base CIF definition or Magic alias for {name!r}")
        if name in self.evaluating:
            # Magic CIF declarations operate on an accumulated named plane.
            # A later operation may legally read that plane (IHP ptaparea does
            # so through ptapcheck before copying its result back).  Only an
            # already-started declaration has this value; a dependency cycle
            # with no accumulated paint remains a hard error.
            if name in self.partial_geometry:
                return self.partial_geometry[name]
            raise ValueError(f"cyclic CIF definition: {name}")
        self.evaluating.add(name)
        missing = object()
        previous_partial = self.partial_geometry.get(name, missing)
        try:
            contributions = []
            for current in self.definition_sequences.get(name, (definition,)):
                result = self._merge(self._source(s) for s in current.sources)
                self.partial_geometry[name] = result
                for operation, operand in current.operations:
                    if operation == "tagged":
                        tag, source = operand
                        result = self._tagged(str(tag), self._source(str(source)), str(source))
                    elif operation == "or":
                        result = self._merge([result, *(self._source(s) for s in operand)])
                    elif operation == "bloat-all":
                        seed_names, target_names = operand
                        seeds = self._merge(self._source(s) for s in seed_names)
                        target = self._merge(self._source(s) for s in target_names)
                        result = self._bloat_all(seeds, target)
                    elif operation == "and":
                        result = self._and(result, self._merge(self._source(s) for s in operand))
                    elif operation == "and-not":
                        result = self._subtract(result, self._merge(self._source(s) for s in operand))
                    elif operation == "not-square":
                        # CIFgen.c:cifNotSquareFunc removes each square tile,
                        # retaining non-square (bar) geometry.  Normalize
                        # touching CIF rectangles into their connected paint
                        # components first: three abutting square contacts are
                        # one non-square CONTBAR, not three square contacts.
                        if len(result):
                            from .engine import _components
                            components = [comp for comp in _components(result)
                                          if (int(comp[:, 2].max() - comp[:, 0].min())
                                              != int(comp[:, 3].max() - comp[:, 1].min()))]
                            result = (np.concatenate(components) if components else
                                      np.empty((0, 4), dtype=np.int64))
                    elif operation == "mask-hints":
                        # CIFOP_MASKHINTS publishes this plane under the
                        # property name for DRC; it does not alter paint.
                        hint = "MASKHINTS_" + str(operand[0])
                        self.geometry[hint] = result.copy()
                        self.evaluated.add(hint)
                    elif operation == "grow":
                        result = self._grow(result, int(operand))
                    elif operation == "shrink":
                        result = self._grow(result, -int(operand))
                    elif operation == "copyup":
                        # Keep local source paint.  Raw destinations require
                        # hierarchy, but their operands are still source-backed
                        # local contributions to this declaration.  Parent-cell
                        # copies cannot be fabricated in a flattened resolver;
                        # the report lists every such destination explicitly.
                        pass
                    else:
                        raise UnresolvedSelectorError(
                            f"CIF {operation} at line {current.lineno} for {name} is not implemented")
                    self.partial_geometry[name] = result
                contributions.append(result)
            result = self._merge(contributions)
            self.geometry[name] = result
            self.evaluated.add(name)
            return result
        finally:
            if previous_partial is missing:
                self.partial_geometry.pop(name, None)
            else:
                self.partial_geometry[name] = previous_partial
            self.evaluating.remove(name)

    def expand(self, name: str) -> tuple[str, ...]:
        if name.startswith("*"):
            # DBtechname.c: '*' includes Magic types having the named type as
            # a residue, then stacking contacts having any selected residue.
            # It does NOT include every paint type on the same plane.  The
            # installed three-PDK technology files express these generated
            # residues as contact declarations; keeping the expansion here
            # avoids turning (for example) psc/psd into *pdiff enclosure.
            base = name[1:]
            bases = self.type_synonyms.get(base, (base,))
            out = list(bases)
            for contact, residues in self.contacts.items():
                if any(r in bases for r in residues):
                    out.append(contact)
            return tuple(dict.fromkeys(out))
        if name in self.aliases:
            expanded: list[str] = []
            seen: set[str] = set()
            def visit(alias: str) -> None:
                if alias in seen:
                    return
                seen.add(alias)
                if alias.startswith("*") or alias not in self.aliases:
                    expanded.extend(self.expand(alias))
                else:
                    for child in self.aliases[alias]:
                        visit(child)
            visit(name)
            return tuple(expanded)
        return (name,)

    @property
    def type_synonyms(self) -> dict[str, tuple[str, ...]]:
        if hasattr(self, "_type_synonyms"):
            return self._type_synonyms
        self._type_synonyms = _parse_magic_type_synonyms(
            self.spec.tech.read_text(encoding="utf-8")
        )
        return self._type_synonyms

    def selector(self, selector: str) -> np.ndarray:
        chunks = []
        for part in (p.strip() for p in selector.split(",")):
            if not part:
                continue
            if "/" in part:
                name, plane = part.rsplit("/", 1)
                # Parentheses select a list of contact types; the /plane
                # suffix applies to every member, not just the last one.
                members = name.split(",") if "," in name else [name]
                if len(members) > 1 and all(m in self.contacts for m in members):
                    chunks.append(self.selector(",".join(
                        m + "/" + plane for m in members)))
                    continue
                if name.lstrip("*") in self.magic_type_names and self.derived_synonyms.get(plane) == name.lstrip("*"):
                    # DRC plane suffixes also occur on ordinary paint (IHP
                    # *metal5/m5).  Unlike /a, this is the contact-independent
                    # image on that plane, so it is exactly the CIF mN plane.
                    chunks.append(self.evaluate(plane))
                    continue
                if (self.spec.family == "sky130" and name.lstrip("*") in self.magic_type_names
                        and name.lstrip("*") not in self.contacts
                        and plane in self.definitions):
                    # DRC selectors such as *metal3/m3 name a paint type and
                    # its CIF plane.  This is the plane's connected image,
                    # not a contact declaration lookup (via3 is a different
                    # sky130 tile type).  The installed mN definition is the
                    # authoritative geometry.
                    chunks.append(self.evaluate(plane))
                    continue
                if plane == "a" and name not in self.contacts and (name in self.aliases or name in self.definitions):
                    # A selector suffix restricts generated paint to one Magic
                    # plane.  It is not a CIF layer rename.  This also covers
                    # ordinary operation-defined paint such as IHP gec/a;
                    # contact types retain their residue-specific handling.
                    chunks.append(self.evaluate(name))
                    continue
                name = name.lstrip("*")
                contact_planes = set(self.contacts[name]) if name in self.contacts else set()
                cap_planes = ({"mimcc": "c1", "mim2cc": "c2"}
                              if self.spec.family == "sky130" else {})
                if name in self.contacts and cap_planes.get(name) == plane:
                    # The installed GDS types table declares cap1/c1=CAPM and
                    # cap2/c2=CAPM2,CAP2M.  Magic's /cN contact image is this
                    # capacitor plane, not an active residue or a metal cut.
                    if plane not in self.raw_identities:
                        raise UnresolvedSelectorError(
                            f"contact image {part!r} has no installed capacitor-plane declaration")
                    chunks.append(self._source(plane))
                    continue
                if self.spec.family == "sky130":
                    contact_planes.update({"m2", "m3", "m4", "m5", "metal2", "metal3", "metal4", "metal5"})
                    # Magic's DRC plane suffix is the CIF plane spelling;
                    # locali is declared on both the ``locali`` and ``li``
                    # planes in the installed ``planes`` table.
                    if plane == "li":
                        contact_planes.add("locali")
                if name in self.contacts and (
                        plane in {"m1", "metal1", "li", *contact_planes}
                        or self.derived_synonyms.get(plane) in contact_planes):
                    # GDS CALMA contact imports are drawn contact tiles, not
                    # CIF-output grow/shrink rectangles.  Magic preserves the
                    # connected cut region on the metal plane; its /a residue
                    # classification is the same contact's poly image.  The
                    # CIF pc grow 145 / shrink 140 sequence is export paint
                    # and must not be used as an imported contact enclosure.
                    if (name not in self.definition_sequences
                            and name not in self.contact_cif_sources):
                        raise UnresolvedSelectorError(
                            f"contact image {part!r} has no CIF declaration")
                    residues = self.contacts[name][:-1]
                    if len(residues) != 1:
                        raise UnresolvedSelectorError(
                            f"contact image {part!r} has no unique residue plane")
                    raw_name = self.contact_cif_sources.get(name, name)
                    if self.spec.family == "sky130" and name == "obsmcon":
                        # sky130A.tech declares obsmcon as contact(obsli, metal1),
                        # but neither the CIF-input nor GDS-input section declares
                        # an obsmcon cut.  Its obsli residue is LIBLOCK and-not LI.
                        # Do not reuse MCON: a via obstruction is not a contact.
                        chunks.append(self._and(self.evaluate("obsmcon"),
                                                self.selector("*" + residues[0])))
                    elif (self.spec.family == "sky130" and name in {"v1", "via1"}
                            and raw_name == "VIA1" and plane in {"m1", "metal1"}):
                        chunks.append(self._raw(raw_name))
                    else:
                        chunks.append(self._and(self._source(raw_name),
                                                self.selector("*" + residues[0])))
                    continue
                # Magic's /a image is the contact's residue on the active
                # plane, not an unclassified GDS cut.  The installed CIF
                # sequence materializes each residue by classifying its cut
                # with the corresponding check layer (for GF180 pc, the
                # result is *poly).  Keeping every raw CONT as pc/a would
                # invent poly contacts inside diffusion.
                name, plane = part.rsplit("/", 1)
                if name in self.contacts and plane in {"a", "active"}:
                    residues = self.contacts[name][:-1]
                    if len(residues) != 1:
                        raise UnresolvedSelectorError(
                            f"contact image {part!r} has no unique active-plane residue")
                    raw_name = self.contact_cif_sources.get(name, name)
                    chunks.append(self._and(self._source(raw_name),
                                            self.selector("*" + residues[0])))
                    continue
                raise UnresolvedSelectorError(
                    f"contact image {part!r} is not an active-plane drawn tile")
            for name in self.expand(part):
                chunks.append(self.evaluate(name))
        return self._merge(chunks)

    def report(self, deck: Any | None = None) -> dict[str, Any]:
        selectors = sorted({s for r in deck.rules for s in r.layers}) if deck is not None else []
        resolved, unresolved = [], {}
        for selector in selectors:
            try:
                self.selector(selector)
                resolved.append(selector)
            except (ValueError, KeyError, TypeError) as exc:
                unresolved[selector] = str(exc)
        hierarchy_copyups = sorted(
            name for name in self.check_copyups if name not in self.check_definitions
        )
        return {"family": self.spec.family, "source_sha256": dict(self.source_hashes),
                "cif_definitions": len(self.definitions), "raw_identities": len(self.raw_identities),
                "aliases": len(self.aliases), "contacts": len(self.contacts),
                "copyup_check_planes": sorted(self.check_definitions),
                "copyup_hierarchy_destinations": hierarchy_copyups,
                "contact_residues": dict(sorted(self.contact_residues.items())),
                "contact_cuts": dict(sorted(self.contact_cuts.items())),
                "resolved": resolved, "unresolved": unresolved}

    def _paint_magic_contacts(self) -> None:
        """Apply installed Magic paint records to CIF contact residues.

        CIF input supplies residues; DBStdPaintTbl resolves the painted tile.
        Restrict this final pass to declared single-plane contact classes;
        multi-plane stacked contacts are deliberately not synthesized.
        """
        if self.spec.family != "ihp-sg13g2":
            return
        import shlex
        in_paint = False
        rules = []
        for line in self.spec.tech.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not line[:1].isspace():
                if stripped == "compose":
                    in_paint = True
                    continue
                if in_paint:
                    break
            if in_paint and stripped and not stripped.startswith("#"):
                words = shlex.split(stripped, comments=True)
                if len(words) >= 4 and words[0] == "paint":
                    rules.append((words[1], words[2], words[3]))
        # IHP's classified contact classes share the active plane.  Select
        # each final contact by the residue type produced at its rectangle.
        active = {"ndiff", "pdiff", "nsd", "psd"}
        names = [name for name, residues in self.contacts.items()
                 if len(residues) == 2 and residues[0] in active]
        bases = {name: self.evaluate(name) for name in active}
        painted = {name: [] for name in names}
        for name in names:
            for rect in (self.geometry[name] if name in self.geometry else self.evaluate(name)):
                present = [base for base, rects in bases.items()
                           if any(max(int(rect[0]), int(b[0])) < min(int(rect[2]), int(b[2]))
                                  and max(int(rect[1]), int(b[1])) < min(int(rect[3]), int(b[3]))
                                  for b in rects)]
                if len(present) != 1:
                    continue
                base = present[0]
                for new, over, result in rules:
                    if new == base and over in self.geometry:
                        if any(max(int(rect[0]), int(b[0])) < min(int(rect[2]), int(b[2]))
                               and max(int(rect[1]), int(b[1])) < min(int(rect[3]), int(b[3]))
                               for b in self.geometry[over]):
                            base = result
                residues = self.contacts[name]
                matches = [other for other in names
                           if self.contacts[other][0] == base
                           and self.contacts[other][1] == residues[1]]
                if len(matches) == 1:
                    painted[matches[0]].append(tuple(map(int, rect)))
        for name in names:
            self.geometry[name] = parse_rects(painted[name])

    def area_selector(self, selector: str, canonical: np.ndarray) -> np.ndarray:
        """Resolve the auxiliary contact-paint view of one DRC selector.

        Direct raw declarations are the only base planes with a recoverable
        paint history.  Their contacts come from the normal CIF evaluator, so
        grow/shrink contact cuts remain source-faithful.  Magic aliases retain
        their operand boundaries: direct raw ``m1`` can carry contact splits
        while generated contacts and unrelated canonical paint still union
        into the same connected component for the area measurement.
        """
        direct: dict[str, np.ndarray] = {}
        seen_definitions: set[str] = set()
        for name, definition in self.definitions.items():
            if definition.name in seen_definitions:
                continue
            seen_definitions.add(definition.name)
            if (definition.sources
                    and all(source in self.raw_identities for source in definition.sources)
                    and all(operation in {"and-not", "or", "labels"}
                            for operation, _ in definition.operations)):
                # Hierarchy may already expose several abutting rectangles
                # for one paint declaration.  Canonicalize that contribution
                # once before replaying CIF contact cuts; otherwise an existing
                # U tile is split a second time into nine diagnostics.
                direct[definition.name] = _merge_layer(self.evaluate(definition.name))
        cuts = {contact: self.evaluate(contact) for contact in self.contacts
                if contact in self.definitions}
        tiled = contact_paint_tiles(direct, self.contacts, cuts, self.definitions)
        pieces = []
        for part in (item.strip() for item in selector.split(",") if item.strip()):
            expanded = self.expand(part)
            if not expanded:
                continue
            for name in expanded:
                tile_name = self.definitions[name].name if name in self.definitions else name
                if tile_name in tiled:
                    pieces.append(parse_rects(tiled[tile_name]))
                elif name in self.contacts:
                    # Magic's area rule paints the deficient base tile, not
                    # an independently generated contact tile.  The contact
                    # still belongs to ordinary allm1 selector geometry.
                    continue
                elif name in self.definitions or name in self.magic_type_names:
                    pieces.append(self.evaluate(name))
                else:
                    return canonical
        if not pieces:
            return canonical
        # Do not canonicalize across source paint records.  _shape_geometry
        # still computes exact connected area/boundaries, but its per-tile
        # diagnostic rectangles retain the contact-created splits.
        # Synonyms (metal1/m1/met1) denote the same paint, not separate
        # tiles.  Dedup only exact rectangles; distinct contact-created U
        # tiles remain observable.
        unique = list(dict.fromkeys(tuple(map(int, rect)) for piece in pieces for rect in piece))
        return parse_rects(unique)

    @staticmethod
    def _paint_overlaps(rect: tuple[int, int, int, int], cuts: Any) -> bool:
        x0, y0, x1, y1 = rect
        return any(max(x0, int(cut[0])) < min(x1, int(cut[2]))
                   and max(y0, int(cut[1])) < min(y1, int(cut[3]))
                   for cut in cuts)

    def spacing_paint_tiles(self, selector: str, other_selector: str = "") -> dict[str, tuple[tuple[int, int, int, int], ...]]:
        """Return the distinct Magic paint records contributing to a selector.

        Experimental evidence-only paint records, not a complete Magic tile
        plane or a substitute for spacing-cookie traversal.  ``allm1``
        includes ``mcon`` and ``metal1``/``m1``/``met1`` are one tile type,
        so those identities alone do not establish a paint/~set edge.  Keep
        this auxiliary view without changing canonical selector geometry.
        """
        direct: dict[str, Any] = {}
        seen: set[int] = set()
        for sequence in self.definition_sequences.values():
          for definition in sequence:
            if id(definition) in seen:
                continue
            seen.add(id(definition))
            if (definition.sources
                    and all(source in self.raw_identities for source in definition.sources)
                    and (definition.name in self.contacts
                         or all(operation in {"and-not", "or", "labels"}
                                for operation, _ in definition.operations))):
                direct[definition.name] = _merge_layer(self.evaluate(definition.name))
        cuts = {contact: self.evaluate(contact) for contact in self.contacts
                if contact in self.definitions}
        tiled = contact_paint_tiles(direct, self.contacts, cuts, self.definitions)
        result: dict[str, tuple[tuple[int, int, int, int], ...]] = {}
        for part in (item.strip() for item in selector.split(",") if item.strip()):
            if part.startswith("*"):
                # DRCtech.c excludes a star member explicitly present in the
                # other set; DRCbasic.c then treats its edge as synthetic.
                # Do not merge the equivalent m1/met1/metal1 synonyms here:
                # they are the same DB paint type and must not form an edge.
                bases = set(self.expand(part[1:]))
                expanded = tuple(name for name in self.expand(part)
                                 if name not in bases)
            else:
                expanded = self.expand(part)
            for name in expanded:
                if name in result:
                    continue
                tile_name = self.definitions[name].name if name in self.definitions else name
                if tile_name in tiled:
                    result[name] = tuple(tuple(map(int, rect))
                                         for rect in parse_rects(tiled[tile_name]))
                elif name in self.contacts:
                    # contact_paint_tiles replays cuts into every residue
                    # base.  Select the plane residue present in this rule;
                    # this is Magic's mcon/m1 paint, not an independent cut.
                    residues = self.contacts[name]
                    other_bases = {base for part in other_selector.split(",")
                                   for base in self.expand(part.strip().lstrip("*"))}
                    other_residues = {base for base in other_bases
                                      if base not in self.contacts}
                    ordered = sorted(residues, key=lambda residue: residue not in other_residues)
                    for residue in ordered:
                        if residue in result:
                            result[name] = tuple(rect for rect in result[residue]
                                                 if self._paint_overlaps(rect, cuts.get(name, ())))
                            break
                    else:
                        result[name] = tuple()
                elif name in self.definitions or name in self.magic_type_names:
                    result[name] = tuple(tuple(map(int, rect))
                                         for rect in parse_rects(self.evaluate(name)))
        return result

    def _magic_spacing_plane(self, selector: str, other: str) -> dict[str, Any] | None:
        """Build a source-faithful Magic plane and one operand's set mask.

        ``spacing_paint_tiles`` is the established CIF residue replay.  Group
        those physical type tiles by the CALMA plane of their CIF declaration;
        do not substitute selector union geometry for the plane.
        """
        def membership(text: str) -> tuple[set[str], set[str], bool]:
            required: set[str] = set()
            synthetic: set[str] = set()
            has_star = False
            for item in (part.strip() for part in text.split(",") if part.strip()):
                has_star |= item.startswith("*")
                names = self.expand(item)
                if item.startswith("*"):
                    bases = set(self.expand(item[1:]))
                    synthetic.update(name for name in names if name not in bases)
                required.update(name for name in names if name not in synthetic)
            return required, synthetic, has_star

        required, _, _ = membership(selector)
        other_required, _, _ = membership(other)
        shared = required & other_required
        # Resolve metal1/m1/met1 aliases to their declaration name.
        canonical: dict[str, str] = {}
        for name, definition in self.definitions.items():
            canonical[name] = definition.name
        for name in shared:
            canonical.setdefault(name, name)
        shared_canonical = {canonical[name] for name in shared}
        if not shared_canonical:
            return None
        # Prefer a non-contact, non-star residue with a CALMA source.  Its
        # physical plane is common to both rule operands by construction.
        candidates = sorted(shared_canonical, key=lambda name: (
            name in self.contacts, name not in self.definitions, name))
        plane = None
        for name in candidates:
            definition = self.definitions.get(name)
            if definition is None:
                continue
            planes = {self.magic_type_planes[source] for source in definition.sources
                      if source in self.magic_type_planes}
            if len(planes) == 1:
                plane = next(iter(planes))
                break
        if plane is None:
            return None

        paints = self.spacing_paint_tiles(selector, other)
        universe = set(paints)
        def declaration_plane(name: str, seen: frozenset[str] = frozenset()) -> str | None:
            if name in seen:
                return None
            seen = seen | {name}
            definition = self.definitions.get(name)
            if definition is not None:
                planes = {self.magic_type_planes[source] for source in definition.sources
                          if source in self.magic_type_planes}
                if len(planes) == 1:
                    return next(iter(planes))
            if name in self.contacts:
                for residue in self.contacts[name][:-1]:
                    residue_plane = declaration_plane(residue)
                    if residue_plane == plane:
                        return plane
            # A raw logical name can itself be a CALMA plane alias (m1).
            if self.magic_type_planes.get(name) == plane:
                return plane
            return None
        tiles = {name: parse_rects(rects) for name, rects in paints.items()
                 if declaration_plane(name) == plane}
        if not tiles:
            return None
        return {"plane": plane, "tiles": tiles, "universe": set(tiles),
                "sets": membership(selector)}

    def _spacing_cookies(self, selector: str, other: str,
                         distance: int) -> np.ndarray:
        """Materialize drcMaskSpacing's four source-plane edge cookies."""
        from .engine import _magic_touching_ok_diagnostics
        first = self._magic_spacing_plane(selector, other)
        second = self._magic_spacing_plane(other, selector)
        if first is None or second is None:
            return parse_rects([])
        return _magic_touching_ok_diagnostics(first, second, distance)

    def resolve_deck(self, deck: Any, *, allow_unused: bool = False) -> DrcLayerMapping:
        self._paint_magic_contacts()
        selectors = sorted({selector for rule in deck.rules for selector in rule.layers})
        result = DrcLayerMapping({selector: self.selector(selector) for selector in selectors})
        spacing_tiles: dict[str, Mapping[str, Any]] = {}
        for rule in deck.rules:
            if rule.kind == "area" and rule.layers:
                selector = rule.layers[0]
                result.area_tiles[selector] = self.area_selector(selector, result[selector])
            if (rule.kind == "spacing" and rule.qualifier == "touching_ok"
                    and len(rule.layers) == 2 and rule.layers[0] != rule.layers[1]):
                for index, selector in enumerate(rule.layers):
                    spacing_tiles[selector] = self.spacing_paint_tiles(
                        selector, rule.layers[1 - index])
        # The existing GDS auxiliary transport arrayifies every value.  Use
        # reserved keys with JSON-encoded selector/paint identities and normal
        # Nx4 arrays; DrcLayerMapping removes these keys before area checks.
        if spacing_tiles:
            import json
            for selector, paints in spacing_tiles.items():
                for name, rects in paints.items():
                    key = "__spacing_paint_tiles__:" + json.dumps(
                        [selector, name], separators=(",", ":"))
                    result.area_tiles[key] = parse_rects(rects)
        for rule in deck.rules:
            if (rule.kind == "spacing" and rule.qualifier == "touching_ok"
                    and len(rule.layers) == 2 and rule.layers[0] != rule.layers[1]):
                diagnostics = self._spacing_cookies(*rule.layers, rule.value)
                if len(diagnostics):
                    key = "__spacing_magic_cookies__:" + json.dumps(
                        [rule.name, *rule.layers], separators=(",", ":"))
                    result.area_tiles[key] = diagnostics
        # CIF ``mask-hints NAME`` creates a DRC-visible property plane.  It is
        # not a rule operand, so force evaluation of every CIF declaration.
        # A declared hint must come from its source directive, never from an
        # inferred square/bar shape or an absent saved-cell property.
        for name, sequence in self.definition_sequences.items():
            if any(operation == "mask-hints"
                   for definition in sequence for operation, _ in definition.operations):
                self.evaluate(name)
        for rule in deck.rules:
            if rule.scope[0] not in {"exception", "exemption"}:
                continue
            for hint in getattr(rule, "mask_hint_regions", ()):
                if hint not in result:
                    # No CIF producer means Magic has no property paint.  Keep
                    # the established empty-plane semantics for SRAMID etc.
                    result[hint] = self.geometry.get(hint, parse_rects([]))
        if self._pending_raw and not allow_unused:
            extra = sorted(self._pending_raw)
            if any(name in self.raw_identities for name in extra):
                raise ValueError(f"unused raw geometry declarations: {extra}")
        return result


def resolve_raw_layers(family: str, root: str | Path, raw_geometry: Mapping[str, Any], deck: Any,
                       *, report: bool = False) -> Any:
    """Convenience API for core/IO: raw GDS names -> DRC selectors."""
    resolver = DerivedLayerResolver(source_spec(family, root), raw_geometry)
    return resolver.report(deck) if report else resolver.resolve_deck(deck)


__all__ = ["CifDefinition", "DerivedLayerResolver", "SourceSpec", "magic_contacts",
           "resolve_raw_layers", "source_spec"]
