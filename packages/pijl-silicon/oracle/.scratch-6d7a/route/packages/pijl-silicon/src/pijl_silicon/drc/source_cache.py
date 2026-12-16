"""Bounded, source-keyed cache for read-only Magic selector declarations.

The cache contains parsed definitions only; caller geometry is never cached.
It therefore cannot turn one cell's empty source into another cell's geometry.
Source identity includes every input path and its stat tuple. Callers may still
instantiate ``DerivedLayerResolver`` directly when explicit isolation is needed.
"""
from __future__ import annotations

from collections import OrderedDict
from pathlib import Path
from typing import Any, Mapping

from .derived import DerivedLayerResolver, SourceSpec

_CACHE: OrderedDict[tuple[Any, ...], DerivedLayerResolver] = OrderedDict()
_LIMIT = 32


def key(spec: SourceSpec, selectors: tuple[str, ...]) -> tuple[Any, ...]:
    return (
        spec.family, str(spec.tech), str(spec.cifin), str(spec.calma), spec.style,
        tuple((str(path), path.stat().st_size, path.stat().st_mtime_ns)
              for path in (spec.tech, spec.cifin, spec.calma)),
        selectors,
    )


def resolve(
    spec: SourceSpec,
    raw_geometry: Mapping[str, Any],
    selectors: tuple[str, ...] | list[str],
) -> DerivedLayerResolver:
    """Return a resolver with source syntax cached, geometry freshly bound."""
    requested = tuple(sorted(set(selectors)))
    cache_key = key(spec, requested)
    cached = _CACHE.get(cache_key)
    if cached is not None:
        _CACHE.move_to_end(cache_key)
        return cached.with_geometry(raw_geometry)
    resolver = DerivedLayerResolver(spec, raw_geometry)
    for selector in requested:
        resolver.selector(selector)
    # Store a geometry-free clone, not the live cell resolver.
    _CACHE[cache_key] = resolver.with_geometry({})
    _CACHE.move_to_end(cache_key)
    while len(_CACHE) > _LIMIT:
        _CACHE.popitem(last=False)
    return resolver


def clear() -> None:
    _CACHE.clear()


__all__ = ["clear", "key", "resolve"]
