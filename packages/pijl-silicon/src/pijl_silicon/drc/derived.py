"""Source-driven Magic CIF/GDS derived-layer resolution.

The resolver is deliberately strict.  It implements Magic's sequential CIF
``layer``/``templayer`` Boolean operations and contact-residue expansion; it
never treats an unknown name as empty or invents a same-plane union.  CIF
operations requiring grow/shrink/copyup (and unsupported Magic aliases) are
reported as explicit failures.

Input and output rectangles use the engine's integer nanometre convention.
Raw inputs are Magic names with GDS identity ``(number, datatype)``.  ``None``
is a valid absent geometry, not a missing raw-layer declaration: every raw
source appearing in the selected tech must be declared by the caller.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import shlex
from typing import Any, Iterable, Mapping

import numpy as np

from .engine import UnresolvedSelectorError, parse_rects
from .magic import magic_aliases

Raw = tuple[int, int]


@dataclass(frozen=True)
class SourceSpec:
    """Read-only source files and the CIF input style for one PDK."""
    family: str
    root: Path
    tech: Path
    cifin: Path
    calma: Path
    style: str
    scalefactor_nm: int


def source_spec(family: str, root: str | Path) -> SourceSpec:
    """Return installed source paths; do not assume or modify $PDK_ROOT."""
    root = Path(root)
    if family in {"sky130", "sky130A"}:
        rel = "sky130A/libs.tech/magic"
        return SourceSpec("sky130", root / rel, root / rel / "sky130A.tech",
                          root / rel / "sky130A-cifin.tech", root / rel / "sky130A-GDS.tech",
                          "sky130", 10)
    if family in {"ihp-sg13g2", "ihp_sg13g2", "ihp_sg13g2"}:
        rel = "ihp-sg13g2/libs.tech/magic"
        return SourceSpec("ihp-sg13g2", root / rel, root / rel / "ihp-sg13g2.tech",
                          root / rel / "ihp-sg13g2-cifin.tech", root / rel / "ihp-sg13g2-GDS.tech",
                          "sg13g2", 1)
    if family in {"gf180mcu", "gf180mcuD"}:
        rel = "gf180mcuD/libs.tech/magic"
        return SourceSpec("gf180mcuD", root / rel, root / rel / "gf180mcuD.tech",
                          root / rel / "gf180mcuD-cifin.tech", root / rel / "gf180mcuD-GDS.tech",
                          "import", 50)
    raise ValueError(f"unsupported Magic derived-layer PDK: {family}")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _section(text: str, name: str) -> list[str]:
    """Extract a top-level section, respecting its first top-level end."""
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
            if active:
                break
        elif active:
            out.append(line)
    return out


def magic_contacts(text: str) -> dict[str, tuple[str, ...]]:
    """Return each contact name and residue layers from the contact section."""
    contacts: dict[str, tuple[str, ...]] = {}
    for line in _section(text, "contact"):
        words = shlex.split(line, comments=True)
        if not words or words[0] == "stackable":
            continue
        contacts[words[0]] = tuple(words[1:])
    return contacts


def _parse_calma(text: str) -> dict[str, Raw]:
    """Map every named raw GDS declaration; reject duplicates/conflicts."""
    result: dict[str, Raw] = {}
    current: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if line[:1].isspace() and stripped.startswith("layer "):
            words = stripped.split()
        elif line[:1].isspace() and stripped.startswith("calma "):
            words = stripped.split()
        else:
            continue
        if line[:1].isspace() and words[0] == "layer":
            current = words[1:]
        elif line[:1].isspace() and words[0] == "calma":
            if len(words) == 3:
                names, number, datatype = current, words[1], words[2]
            elif len(words) >= 4:
                names, number, datatype = words[1:-2], words[-2], words[-1]
            else:
                raise ValueError(f"GDS line {lineno}: expected calma names number datatype")
            if datatype == "*":
                # Magic accepts every datatype for boundary/annotation input.
                # It is not a concrete raw identity and cannot be requested
                # through core's exact (layer, datatype) mapping.
                current = []
                continue
            identity = (int(number), int(datatype))
            for name in names:
                # Multiple CIF styles may bind the same source to different
                # output layers. Retain that fact; CIF raw source identity is
                # never used to merge two raw sources.
                result.setdefault(name, identity)
            current = []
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
        self.text = text
        self.style = style
        self.definitions: dict[str, list[CifDefinition]] = {}
        self.styles: list[dict[str, list[CifDefinition]]] = []
        self.raw_sources: set[str] = set()
        self._parse()

    def _parse(self) -> None:
        active = False
        variant = False
        current: dict[str, Any] | None = None
        for lineno, line in enumerate(self.text.splitlines(), 1):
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
                if keyword not in {"layer", "templayer", "ignore", "labels", "and", "or", "and-not", "grow", "shrink", "copyup", "squares", "boundary", "tagged", "not-square", "mask-hints", "calma", "scalefactor", "gridlimit", "options"}:
                    active = False
                    variant = False
                if not active:
                    continue
            if not active or not words:
                continue
            if keyword == "variants":
                variant = True
                continue
            if keyword in {"layer", "templayer"}:
                if len(words) < 2:
                    raise ValueError(f"CIF line {lineno}: layer requires a name")
                current = {"name": words[1], "lineno": lineno,
                           "sources": tuple(words[2:]), "ops": [],
                           "temporary": keyword == "templayer", "variant": variant}
                self.definitions.setdefault(words[1], []).append(current)
                self.raw_sources.update(words[2:])
                continue
            if current is None:
                continue
            if keyword in {"labels", "ignore", "boundary", "mask-hints", "calma"}:
                continue
            if keyword == "not-square":
                current["ops"].append((keyword, ()))
            elif keyword == "tagged":
                current["ops"].append((keyword, tuple(words[1:])))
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
        """Select the base style, not fill/HV variants."""
        result: list[CifDefinition] = []
        for definitions in self.definitions.values():
            for d in definitions:
                if not d["variant"]:
                    result.append(CifDefinition(d["name"], d["lineno"], d["sources"],
                                                tuple(d["ops"]), d["temporary"], d["variant"]))
        return sorted(result, key=lambda d: d.lineno)


class DerivedLayerResolver:
    """Compile and execute a selected Magic CIF input style exactly in order."""

    def __init__(self, spec: SourceSpec, raw_geometry: Mapping[str, Any]):
        self.spec = spec
        tech_text = spec.tech.read_text(encoding="utf-8")
        cifin_text = spec.cifin.read_text(encoding="utf-8")
        calma_text = spec.calma.read_text(encoding="utf-8")
        self.source_hashes = {p.name: _sha(p) for p in (spec.tech, spec.cifin, spec.calma)}
        self.contacts = magic_contacts(tech_text)
        self.aliases = magic_aliases(tech_text)
        self.raw_identities = _parse_calma(calma_text)
        definitions = _CifParser(cifin_text, spec.style).base()
        self.definitions: dict[str, CifDefinition] = {}
        self.definition_order: list[str] = []
        for definition in definitions:
            self.definitions[definition.name] = definition
            self.definition_order.append(definition.name)
        self.operations = sorted({op for d in self.definitions.values() for op, _ in d.operations})
        self.raw_geometry: dict[str, np.ndarray] = {}
        self._pending_raw = dict(raw_geometry)
        self.geometry: dict[str, np.ndarray] = {}
        self.evaluating: set[str] = set()
        self.evaluated: set[str] = set()

    @property
    def raw_sources(self) -> tuple[str, ...]:
        """All names usable as CIF sources (raw declarations and definitions)."""
        return tuple(sorted(set(self.raw_identities) | set(self.definitions)))

    def _raw(self, name: str) -> np.ndarray:
        if name in self.raw_geometry:
            return self.raw_geometry[name]
        if name not in self._pending_raw:
            raise UnresolvedSelectorError(
                f"raw GDS layer {name!r} required by Magic CIF input was not declared")
        identity = self._pending_raw.pop(name)
        if not isinstance(identity, (tuple, list)) or len(identity) != 2:
            raise TypeError(f"raw layer {name!r} must map to (gds_number, datatype)")
        number, datatype = int(identity[0]), int(identity[1])
        if number < 0 or datatype < 0:
            raise ValueError(f"raw layer {name!r} has invalid GDS identity {(number, datatype)}")
        self.raw_geometry[name] = parse_rects([])
        return self.raw_geometry[name]

    def _source(self, name: str) -> np.ndarray:
        """CIF sources are definitions when named, otherwise raw GDS names."""
        if name in self.definitions:
            return self.evaluate(name)
        return self._raw(name)

    def _merge(self, rectangles: Iterable[np.ndarray]) -> np.ndarray:
        from .engine import _merge_layer
        pieces = [parse_rects(r) for r in rectangles if len(r)]
        if not pieces:
            return parse_rects([])
        return _merge_layer(np.concatenate(pieces))

    @staticmethod
    def _and(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        from .engine import _merge_layer
        a, b = parse_rects(a), parse_rects(b)
        if not len(a) or not len(b):
            return parse_rects([])
        pieces = []
        # Sweep b by x to avoid a full Cartesian product on real libraries.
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

    def evaluate(self, name: str) -> np.ndarray:
        if name in self.geometry:
            return self.geometry[name]
        definition = self.definitions.get(name)
        if definition is None:
            raise UnresolvedSelectorError(f"no base CIF definition for {name!r}")
        if name in self.evaluating:
            raise ValueError(f"cyclic CIF definition: {name}")
        self.evaluating.add(name)
        try:
            result = self._merge(self._source(s) for s in definition.sources)
            for operation, operand in definition.operations:
                if operation == "or":
                    result = self._merge([result, *(self._source(s) for s in operand)])
                elif operation == "and":
                    result = self._and(result, self._merge(self._source(s) for s in operand))
                elif operation == "and-not":
                    result = self._subtract(result, self._merge(self._source(s) for s in operand))
                else:
                    raise UnresolvedSelectorError(
                        f"CIF {operation} at line {definition.lineno} for {name} is not implemented")
            self.geometry[name] = result
            self.evaluated.add(name)
            return result
        finally:
            self.evaluating.remove(name)

    def expand(self, name: str) -> tuple[str, ...]:
        """Expand aliases and Magic's documented '*' contact residues."""
        if name.startswith("*"):
            base = name[1:]
            # Tech names may use a drawing alias, e.g. metal1/m1.  Normalize
            # those only through the types section, never by suffix matching.
            bases = self.type_synonyms.get(base, (base,))
            out = list(bases)
            for contact, residues in self.contacts.items():
                if any(r in bases for r in residues):
                    out.append(contact)
            return tuple(out)
        return self.aliases.get(name, (name,))

    @property
    def type_synonyms(self) -> dict[str, tuple[str, ...]]:
        # Plane declarations can contain comma-separated names.  They are
        # aliases of one Magic tile type, not derived geometry declarations.
        if hasattr(self, "_type_synonyms"):
            return self._type_synonyms
        result: dict[str, tuple[str, ...]] = {}
        in_types = False
        for line in self.spec.tech.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not line[:1].isspace():
                if stripped == "types":
                    in_types = True
                    continue
                if in_types:
                    break
            if in_types and stripped and not stripped.startswith("#"):
                words = shlex.split(stripped, comments=True)
                if len(words) >= 2:
                    names = tuple(words[1].split(","))
                    for name in names:
                        result[name] = names
        self._type_synonyms = result
        return result

    def selector(self, selector: str) -> np.ndarray:
        """Resolve one comma-separated DRC type-list without wildcard fallback."""
        chunks = []
        for part in (p.strip() for p in selector.split(",")):
            if not part:
                continue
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
            except DerivedLayerError as exc:
                unresolved[selector] = str(exc)
        return {"family": self.spec.family,
                "source_sha256": {"cifin": _sha(self.spec.cifin),
                                  "gds": _sha(self.spec.gds),
                                  "tech": _sha(self.spec.tech)},
                "cif_definitions": len(self.definitions),
                "raw_identities": len(self.raw_identities),
                "aliases": len(self.aliases), "contacts": len(self.contacts),
                "resolved": resolved, "unresolved": unresolved}

    def resolve_deck(self, deck: Any) -> dict[str, np.ndarray]:
        """Resolve every operand in a deck or raise on the first exact failure."""
        selectors = sorted({selector for rule in deck.rules for selector in rule.layers})
        result = {selector: self.selector(selector) for selector in selectors}
        # All raw declarations must have been consumed.  This catches aliases
        # accidentally supplied in place of actual CIF sources.
        if self._pending_raw:
            extra = sorted(self._pending_raw)
            if any(name in self.raw_identities for name in extra):
                raise ValueError(f"unused raw geometry declarations: {extra}")
        return result


def resolve_raw_layers(family: str, root: str | Path, raw_geometry: Mapping[str, Any], deck: Any,
                       *, report: bool = False) -> Any:
    """Convenience API for core/IO: raw identity map -> named DRC selectors."""
    resolver = DerivedLayerResolver(source_spec(family, root), raw_geometry)
    return resolver.report(deck) if report else resolver.resolve_deck(deck)
