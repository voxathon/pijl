"""Public source-backed selector and deterministic DRC metrics.

This is deliberately a *narrow* API: it accepts raw CALMA/CIF source names and
only the deck a caller supplies.  It never silently maps a whole cell GDS to a
DRC layer and never turns an unresolved selector into an empty success.  Route
can use ``resolve`` for width/enclosure rules and inspect ``metrics`` without
interpreting Magic technology files itself.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .derived import DerivedLayerResolver, source_spec
from .engine import Deck, parse_deck


@dataclass(frozen=True, slots=True)
class ResolvedLayers:
    """Resolved Manhattan rectangles plus source and rule coverage metadata."""

    family: str
    layers: Mapping[str, np.ndarray]
    metrics: Mapping[str, Any]
    unresolved: Mapping[str, str]

    def as_dict(self, *, include_geometry: bool = True) -> dict[str, Any]:
        result: dict[str, Any] = {
            "family": self.family,
            "metrics": dict(self.metrics),
            "unresolved": dict(self.unresolved),
        }
        if include_geometry:
            result["layers"] = {
                name: np.asarray(rectangles, dtype=np.int64).tolist()
                for name, rectangles in sorted(self.layers.items())
            }
        return result


def resolve(
    family: str,
    root: str | Path,
    raw_geometry: Mapping[str, Any],
    deck: Deck | str,
    *,
    selectors: tuple[str, ...] | list[str] | None = None,
) -> ResolvedLayers:
    """Resolve explicitly named deck selectors from raw rectangles in nm.

    Unknown selectors are reported, not treated as empty.  If any requested
    selector is unresolved, ``layers`` omits it and callers must not claim DRC
    coverage for its rules.  This makes a narrow route slice usable while
    retaining the full-deck blocker in the public metrics.
    """
    if isinstance(deck, str):
        deck = parse_deck(deck)
    requested = sorted(set(selectors if selectors is not None else {
        selector for rule in deck.rules for selector in rule.layers
    }))
    resolver = DerivedLayerResolver(source_spec(family, root), dict(raw_geometry))
    resolved: dict[str, np.ndarray] = {}
    unresolved: dict[str, str] = {}
    for selector in requested:
        try:
            resolved[selector] = resolver.selector(selector)
        except (ValueError, KeyError, TypeError) as exc:
            unresolved[selector] = str(exc)
    rule_counts: dict[str, int] = {}
    for rule in deck.rules:
        rule_counts[rule.kind] = rule_counts.get(rule.kind, 0) + 1
    layer_counts = {name: len(rectangles) for name, rectangles in resolved.items()}
    covered_rules = sum(
        1 for rule in deck.rules
        if all(selector in resolved for selector in rule.layers)
    )
    metrics: dict[str, Any] = {
        "grid": "integer nanometres",
        "dbu_per_um": 1000,
        "requested_selector_count": len(requested),
        "resolved_selector_count": len(resolved),
        "unresolved_selector_count": len(unresolved),
        "layer_counts": layer_counts,
        "layer_rectangles_nm": {
            name: np.asarray(rectangles, dtype=np.int64).tolist()
            for name, rectangles in sorted(resolved.items())
        },
        "rule_count": len(deck.rules),
        "covered_rule_count": covered_rules,
        "rule_counts_by_kind": dict(sorted(rule_counts.items())),
        "source_sha256": dict(sorted(resolver.source_hashes.items())),
    }
    return ResolvedLayers(family, resolved, metrics, unresolved)


def report(family: str, root: str | Path, deck: Deck | str) -> dict[str, Any]:
    """Return strict installed-source selector coverage without GDS I/O."""
    if isinstance(deck, str):
        deck = parse_deck(deck)
    resolver = DerivedLayerResolver(source_spec(family, root), {})
    report_data = resolver.report(deck)
    report_data.update({
        "rule_count": len(deck.rules),
        "resolved_selector_count": len(report_data["resolved"]),
        "unresolved_selector_count": len(report_data["unresolved"]),
    })
    return report_data


__all__ = ["ResolvedLayers", "resolve", "report"]
