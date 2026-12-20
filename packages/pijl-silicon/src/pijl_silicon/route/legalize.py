"""Deterministic final physical-conflict legalization.

Only rectangles participating in an actual measured conflict become hard for
its counterpart net. Other emitted rectangles remain negotiated soft geometry.
The production final geometry, endpoint and connectivity gate is unchanged.
"""
from __future__ import annotations

from dataclasses import dataclass
from time import monotonic
from . import RouteBox, RouteError


class LegalizationFailure(RouteError):
    """No complete candidate passed the unchanged production final gate."""


@dataclass(frozen=True)
class LegalizationResult:
    candidates: tuple
    ledger: tuple
    rounds: tuple = ()
    attempts: tuple = ()


def _pairs(candidates, layers, via_defs, unit, die, path_geometry, shapes_for,
           conflict_pairs):
    from .negotiate import overuse
    geometry = [shapes_for(box, layers, unit)
                for net in candidates
                for box in path_geometry(net, layers, via_defs, unit, die)]
    counts, pairs = overuse(geometry)
    return pairs


def conflict_obstacles(candidates, layers, via_defs, unit, die, path_geometry,
                       shapes_for, conflict_pairs):
    pairs = _pairs(candidates, layers, via_defs, unit, die, path_geometry,
                   shapes_for, conflict_pairs)
    hard = {}
    for left, right in pairs:
        for offender, obstacle in ((left, right), (right, left)):
            layer = obstacle.key[0]
            if layer < 0:
                continue
            hard.setdefault(offender.net, []).append(
                RouteBox(*obstacle.key[2], obstacle.net, layer))
    return hard, pairs


def legalize(doc, pdk, seed, candidates, layers, via_defs, unit, die, route_once,
             *, blockers=None, access=(), pin_points=None, rounds=2,
             reporter=None, validate=None):
    """Alternating two-net rip-up against only current counterpart conflicts."""
    from .negotiate import conflict_pairs, shapes_for
    from . import _path_geometry
    if pin_points is None:
        # The small synthetic control supplies no DEF terminal map.  Its A*
        # adapter reads the two endpoints directly from each candidate.
        pin_points = {}
    current = list(candidates)
    initial = _pairs(current, layers, via_defs, unit, die, _path_geometry,
                     shapes_for, conflict_pairs)
    if not initial:
        return LegalizationResult(tuple(current), ())
    ledger = []
    attempts = []
    used_rounds = []
    for round_index in range(rounds):
        pairs = _pairs(current, layers, via_defs, unit, die, _path_geometry,
                       shapes_for, conflict_pairs)
        offending = sorted({shape.net for pair in pairs for shape in pair})
        if len(offending) != 2:
            break
        used_rounds.append(round_index + 1)
        for order in (offending, list(reversed(offending))):
            trial = list(current)
            for name in order:
                started = monotonic()
                hard, before = conflict_obstacles(
                    trial, layers, via_defs, unit, die, _path_geometry,
                    shapes_for, conflict_pairs)
                selected = [shape for shape in hard.get(name, [])
                            if shape.layer is not None]
                soft = {
                    net.name: [shapes_for(box, layers, unit)
                               for box in _path_geometry(net, layers, via_defs,
                                                        unit, die)]
                    for net in trial if net.name != name
                }
                cache = {"blockers": (), "indices": None, "clear": {}}
                routed = route_once(
                    doc, pdk, seed=seed, negotiation_costs={name: None},
                    routing_cache=cache, soft_routes=soft,
                    conflict_obstacles={name: selected}, only_net=name).nets[0]
                trial = [routed if net.name == name else net for net in trial]
                after = _pairs(trial, layers, via_defs, unit, die, _path_geometry,
                               shapes_for, conflict_pairs)
                entry = {"round": round_index + 1, "order": tuple(order),
                         "rerouted": name, "hard_obstacles": len(selected),
                         "before_pairs": len(before), "after_pairs": len(after),
                         "overuse": 2 * len(after),
                         "elapsed_s": monotonic() - started}
                ledger.append(entry)
                attempts.append(name)
                if reporter is not None:
                    reporter(dict(entry))
            final_pairs = _pairs(trial, layers, via_defs, unit, die, _path_geometry,
                                 shapes_for, conflict_pairs)
            if not final_pairs:
                if validate is not None:
                    validate(trial)
                return LegalizationResult(tuple(trial), tuple(ledger),
                                          tuple(used_rounds), tuple(attempts))
            current = trial
    raise LegalizationFailure(
        f"final conflicts remain after {len(attempts)} per-net detours: "
        f"overuse={2 * len(final_pairs)}, pairs={len(final_pairs)}; ledger={ledger!r}")


def legalize_final_conflicts(doc, pdk, seed, candidates, layers, via_defs, unit,
                             die, route_once, **kwargs):
    return legalize(doc, pdk, seed, candidates, layers, via_defs, unit, die,
                    route_once, **kwargs).candidates
