"""Deterministic final physical-conflict legalization.

This is a separate, optional pass after negotiated routing.  It never changes
spacing, endpoint, connectivity, or final-geometry acceptance.  A rectangle in
an actual conflict pair is a hard obstacle only while rerouting the *other*
net of that pair; all other emitted geometry remains negotiated soft geometry.
"""
from __future__ import annotations

from dataclasses import replace
from time import monotonic


def conflict_obstacles(candidates, layers, unit, *, path_geometry, conflict_pairs,
                       shapes_for):
    """Return exact per-net hard rectangles derived from current conflicts.

    LEF cut-layer names are normalized to their metal owner for A* indexing.
    The unchanged final validator still checks the complete original geometry.
    """
    geometry = {
        net.name: [shapes_for(box, layers, unit)
                   for box in path_geometry(net, layers, unit)]
        for net in candidates
    }
    pairs = conflict_pairs([shape for shapes in geometry.values() for shape in shapes])
    hard = {}
    for left, right in pairs:
        for offender, obstacle in ((left, right), (right, left)):
            if obstacle.layer is None or obstacle.layer >= len(layers):
                continue
            shape = replace(obstacle, net=obstacle.net, soft=False)
            hard.setdefault(offender.net, []).append(shape)
    return hard, pairs


def legalize_final_conflicts(doc, pdk, layers, via_defs, unit, candidates, *,
                             route_once, path_geometry, validate_candidates,
                             macro_geometry, blockers, access, pin_points,
                             max_rounds=2, reporter=None):
    """Try a bounded deterministic two-net rip-up and alternating detours.

    The first accepted complete candidate wins.  Every intermediate set is
    measured; every proposed final set goes through ``validate_candidates``.
    Failure raises ``RouteError`` from that unchanged gate.
    """
    from . import RouteError
    from .negotiate import conflict_pairs, shapes_for

    def geometry_for(nets):
        return [shapes_for(box, layers, unit)
                for net in nets
                for box in path_geometry(net, layers, via_defs, unit, doc.die_area)]

    def pairs_for(nets):
        return list(conflict_pairs(geometry_for(nets)))

    current = list(candidates)
    pairs = pairs_for(current)
    ledger = []
    if not pairs:
        return current, ledger
    macros = macro_geometry(pdk)
    # ``blockers`` and ``access`` are supplied by the production caller so the
    # exact same static pins/OBS/access model is used in every detour.
    for round_index in range(max_rounds):
        offending = sorted({shape.net for pair in pairs for shape in pair})
        if len(offending) != 2:
            break
        orders = (offending, list(reversed(offending)))
        for order in orders:
            trial = list(current)
            for name in order:
                started = monotonic()
                hard, current_pairs = conflict_obstacles(
                    trial, layers, unit,
                    path_geometry=lambda net, models, _unit: path_geometry(
                        net, models, via_defs, _unit, doc.die_area),
                    conflict_pairs=conflict_pairs, shapes_for=shapes_for)
                # Only this net's actual counterpart conflict rectangles are
                # hard.  Other nets stay soft through ``soft_routes``.
                soft = {
                    net.name: [shapes_for(box, layers, unit)
                               for box in path_geometry(net, layers, via_defs,
                                                        unit, doc.die_area)]
                    for net in trial if net.name != name
                }
                cache = {"blockers": (), "indices": None, "clear": {}}
                routed = route_once(
                    doc, pdk, seed=0, negotiation_costs={name: None},
                    routing_cache=cache, soft_routes=soft,
                    conflict_obstacles={name: hard.get(name, [])},
                    only_net=name).nets[0]
                trial = [routed if net.name == name else net for net in trial]
                trial_pairs = pairs_for(trial)
                ledger.append({"round": round_index + 1, "order": order,
                               "rerouted": name,
                               "hard_obstacles": len(hard.get(name, [])),
                               "overuse": 2 * len(trial_pairs),
                               "conflict_pairs": len(trial_pairs),
                               "elapsed_s": monotonic() - started})
                if reporter is not None:
                    reporter(ledger[-1])
            try:
                static = [shape for values in blockers.values() for shape in values]
                validate_candidates(trial, layers, via_defs, unit, doc.die_area,
                                    static, access, pin_points)
                return trial, ledger
            except RouteError:
                pass
            current = trial
            pairs = pairs_for(current)
    raise RouteError("final conflict-driven legalization did not produce a legal complete route")
