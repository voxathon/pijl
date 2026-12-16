"""Path-aware Magic CIF source resolution and ``copyup`` propagation.

Coordinates in every input path are already placed in the top cell's nm frame.
Each child contributes generated CIF planes to exactly its immediate parent.
No second geometry engine is used: the installed CIF declarations are executed
by :class:`DerivedLayerResolver` independently for every placed cell.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from .derived import DerivedLayerResolver, source_spec
from .engine import parse_rects

CellSources = Mapping[tuple[str, ...], Mapping[str, Any]]


@dataclass(frozen=True)
class CellResolution:
    path: tuple[str, ...]
    selectors: Mapping[str, np.ndarray]
    copyups: Mapping[str, np.ndarray]
    unresolved: Mapping[str, str]

    def as_dict(self, *, geometry: bool = False) -> dict[str, Any]:
        result: dict[str, Any] = {
            "path": list(self.path),
            "selector_rectangles": {k: len(v) for k, v in sorted(self.selectors.items())},
            "copyup_destinations": sorted(self.copyups),
            "copyup_rectangles": {k: len(v) for k, v in sorted(self.copyups.items())},
            "unresolved": dict(sorted(self.unresolved.items())),
        }
        if geometry:
            result["copyups"] = {k: v.tolist() for k, v in sorted(self.copyups.items())}
        return result


@dataclass(frozen=True)
class HierarchicalResolution:
    family: str
    source_sha256: Mapping[str, str]
    layers: Mapping[str, np.ndarray]
    raw: Mapping[str, np.ndarray]
    cells: tuple[CellResolution, ...]
    copyup_hierarchy_destinations: tuple[str, ...]
    unresolved: Mapping[str, str]

    def as_dict(self, *, geometry: bool = False) -> dict[str, Any]:
        result: dict[str, Any] = {
            "family": self.family,
            "source_sha256": dict(self.source_sha256),
            "copyup_hierarchy_destinations": list(self.copyup_hierarchy_destinations),
            "unresolved": dict(self.unresolved),
            "cells": [cell.as_dict(geometry=geometry) for cell in self.cells],
        }
        if geometry:
            result["layers"] = {k: v.tolist() for k, v in sorted(self.layers.items())}
            result["raw"] = {k: v.tolist() for k, v in sorted(self.raw.items())}
        return result


def _merge(values: Sequence[np.ndarray]) -> np.ndarray:
    from .engine import _merge_layer
    present = [parse_rects(v) for v in values if len(v)]
    return _merge_layer(np.concatenate(present)) if present else parse_rects([])


def resolve_hierarchy(
    family: str,
    root: str | Path,
    cells: CellSources,
    *,
    selectors: Sequence[str],
    top: str | None = None,
) -> HierarchicalResolution:
    """Resolve deck selectors at every placed cell and propagate copyups.

    ``cells`` maps complete instance paths (including the top name) to local
    raw CIF/CALMA geometry in top-frame nm. Missing intermediate/leaf entries
    denote cells with no raw paint and are inferred from child paths. Exactly
    one root is accepted. Unresolved selectors are recorded per cell and never
    replaced with empty geometry.
    """
    paths: set[tuple[str, ...]] = set()
    local_sources: dict[tuple[str, ...], dict[str, Any]] = {}
    for path, sources in cells.items():
        if not path or not all(isinstance(part, str) and part for part in path):
            raise ValueError(f"invalid hierarchical cell path {path!r}")
        if path in local_sources:
            raise ValueError(f"duplicate hierarchical cell path {'/'.join(path)!r}")
        for index in range(1, len(path) + 1):
            paths.add(path[:index])
        local_sources[path] = dict(sources)
    if not paths:
        raise ValueError("hierarchical resolution requires at least one cell")
    roots = sorted(path for path in paths if len(path) == 1)
    root_path = roots[0] if top is None else (top,)
    if root_path not in roots or len(roots) != 1:
        raise ValueError(f"expected exactly one hierarchy root, found {roots!r}")
    if any(path[:1] != root_path for path in paths):
        raise ValueError("hierarchy contains geometry outside the selected top")
    requested = tuple(dict.fromkeys(selectors))
    if not requested:
        raise ValueError("at least one selector is required")
    template = DerivedLayerResolver(source_spec(family, root), {})
    outgoing: dict[tuple[str, ...], dict[str, np.ndarray]] = {}
    results: list[CellResolution] = []
    aggregate: dict[str, list[np.ndarray]] = {name: [] for name in requested}
    raw_planes: dict[str, list[np.ndarray]] = {}
    destinations: set[str] = set()

    for path in sorted(paths, key=lambda p: (-len(p), p)):
        sources = dict(local_sources.get(path, {}))
        for name, rectangles in sources.items():
            if not isinstance(name, str) or not name:
                raise ValueError(f"invalid raw source name {name!r}")
            value = parse_rects(rectangles)
            if len(value):
                raw_planes.setdefault(name, []).append(value)
        children = [outgoing[p] for p in paths if len(p) == len(path) + 1 and p[:-1] == path]
        incoming = {
            name: _merge([child[name] for child in children if name in child])
            for child in children
            for name in child
        }
        # Raw destinations (DIFF, MET1, ...) arrive as additional raw input.
        # Check planes (ndifcheck, nwelcheck, ...) are already-derived paint.
        for name, value in incoming.items():
            if name in template.check_definitions:
                continue
            sources[name] = _merge([parse_rects(sources.get(name, [])), value])
        generator = template.with_geometry(sources)
        generator.hierarchical = True
        generator.incoming_copyups = set(incoming)
        for name, value in incoming.items():
            if name in generator.check_definitions:
                generator.geometry[name] = value
        painted = template.with_geometry(sources)
        painted.hierarchical = True
        painted.incoming_copyups = set(incoming)
        for name, value in incoming.items():
            if name in painted.check_definitions:
                painted.geometry[name] = value
                # Child paint is pre-seeded, not a local definition cycle.
                painted.evaluating.discard(name)
        cell_copyups: dict[str, np.ndarray] = {}
        for name in sorted(template.check_copyups):
            value = generator._evaluate_check(name, export=True)
            if len(value):
                cell_copyups[name] = value
                destinations.add(name)
        outgoing[path] = cell_copyups
        resolved: dict[str, np.ndarray] = {}
        unresolved: dict[str, str] = {}
        for selector in requested:
            try:
                value = painted.selector(selector)
                resolved[selector] = value
                aggregate[selector].append(value)
            except (ValueError, KeyError, TypeError) as exc:
                unresolved[selector] = str(exc)
        results.append(CellResolution(path, resolved, cell_copyups, unresolved))

    all_unresolved: dict[str, str] = {}
    for cell in results:
        for selector, reason in cell.unresolved.items():
            all_unresolved.setdefault(selector, f"{'/'.join(cell.path)}: {reason}")
    return HierarchicalResolution(
        family=template.spec.family,
        source_sha256=dict(template.source_hashes),
        # An unresolved selector is not an empty plane.  Omitting it makes
        # partial-deck selection fail closed instead of silently checking an
        # empty geometry array.  A genuinely resolved empty selector remains
        # present with shape (0, 4).
        layers={name: _merge(values) for name, values in aggregate.items()
                if name not in all_unresolved},
        raw={name: _merge(values) for name, values in sorted(raw_planes.items())},
        cells=tuple(sorted(results, key=lambda cell: cell.path)),
        copyup_hierarchy_destinations=tuple(sorted(set(template.check_copyups) | destinations)),
        unresolved=dict(sorted(all_unresolved.items())),
    )


__all__ = ["CellResolution", "CellSources", "HierarchicalResolution", "resolve_hierarchy"]
