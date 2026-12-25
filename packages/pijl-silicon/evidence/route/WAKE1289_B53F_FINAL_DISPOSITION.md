# Wake1289 / proctor 56494601f3 exact-geometry disposition

Owner: silicon-route/b53f. Product history before this handoff: salvaged
`75da4ed7ce`; WIP checkpoints `640341da71`, `becf0cd5db`; earlier evidence
restore `1d3bf65073`. No parked ripple4 run, oracle/fixture edit, Magic run,
Stage-3 claim, or PROCTOR SIGN-OFF.

## Exact acceptance gate

The negative-control regression constructs a zero-length candidate segment
whose own rectangle lies inside a foreign obstacle expanded by layer spacing.
Its endpoint *is* reachable: ordinary hard `route_two()` returns a detour at
`y=3000`. `validate_candidates()` nevertheless raises
`negotiated final emitted-geometry check failed`. Thus a successful A* route
cannot launder an illegal stored segment through the final gate.

The gate regenerates `_path_geometry()` from every candidate, including wire
boxes, every fixed-via metal/cut rectangle and access geometry; compares actual
same-layer foreign rectangles using detailed-routing spacing and same-net
ownership; retains hard endpoint/access/via replay; then runs `_connectivity()`
on the exact emitted segments/vias and requires every pin in its component.
The terminal access exemption is delegated to the existing hard `route_two()`
replay, not approximated in the pairwise shape check.

Focused negative-control and same-net tests after correction: **8 passed,
77 deselected, 0.70s**. Command:
`PDK_ROOT=/opt/pdks ... uv run --project ../.. --frozen --group dev python -m pytest -q -p no:cacheprovider tests/test_route.py -k 'pathfinder_history_survives or pathfinder_history_present or negotiation_wire_and_via or final_gate_rejects or same_net' --tb=short`.

## Corrected source-faithful defects

1. Negotiation used `resource_key=(layer, layer_name, box)`. Routed wires had
   an empty name while via pads carried their LEF layer name, so a wire and via
   pad on the same physical Metal2 layer were placed in different conflict
   groups. The exact gate exposed a Metal2 signal wire/via-pad overlap that
   negotiation had missed. Keys now share the routing index and retain names
   only for non-routing cuts. A regression proves a Metal2 wire/pad overlap is
   one conflict pair with two resource counts.
2. `_route_once()` had a no-op loop that consumed `_path_geometry()` before
   separately emitting blockers, without indexing anything. Removing it keeps
   every wire and every via metal rectangle in the ordinary emission index.
   Negotiated geometry is still checked directly from `_path_geometry()`.
3. Same-net LEF pin ownership is honored in the foreign shape filter; no
   geometry suppression, design hash, one-off bypass or weakened spacing was
   introduced.

## Numeric forced negotiated before/after

Before the physical-layer key correction (same final gate): full_adder failed
at about 180s with signal Metal2 `(9700,10920)-(10460,11480)` conflicting with
VSS via metal `(8680,9800)-(9240,22680)`. That via's Y extent overlaps the
wire by 560dbu, so this is not an edge-spacing false positive. Half_adder
v1/v2 had passed at 15.47s/8.46s (3 iterations each).

After the correction, deterministic forced runs (`negotiated=True`):

| design | iterations | overuse/resource-overuse ledger | final | metrics | time |
|---|---|---|---|---|---|
| half_adder/v1 generic seed0 | 3 | (24,0), (16,1), (0,0) | PASS exact gate | 188800dbu, 2 vias, 6 nets | 7.359819s |
| half_adder/v2 gf180 seed0 | 3 | same | PASS exact gate | same | 6.944155s |
| full_adder/v2 gf180 seed23 | 13 | (148,1), (156,0), (196,11), (176,12), (40,3), (56,0), (44,7), (40,2), (28,0), (16,0), (16,0), (16,0), (0,0) | PASS exact gate | 917440dbu, 27 vias, 10 nets | 178.212318s |

These forced runs include explicit supply nets. They do not establish the
same result for the default public `route()`/CLI behavior.

## Remaining exact RED and final status

Exact required default four-adder selection:
`pytest -q -p no:cacheprovider tests/test_route.py -k 'half_adder_orders_constrained_terminal_nets or full_adder' --tb=short`
=> **4 failed, 81 deselected, 220.45s**. The two half_adder tests fail on
`__port/half_adder/1/0`; the full_adder prefix test fails on
`__port/full_adder/2/0`; the complete full_adder fails in the old seed23 joint
path. Those tests intentionally call default hard-only `route()`; the new
algorithm remains opt-in `negotiated=True`. This is not a default four-adder
correction and no illegal geometry was accepted.

Full non-slow route suite after correction:
`PDK_ROOT=/opt/pdks ... uv run --project ../.. --frozen --group dev python -m pytest -q -p no:cacheprovider tests/test_route.py -m 'not slow' --tb=short`
=> **60 passed, 25 deselected, 23.41s**.

**EVIDENCE-ONLY NOT READY.** Preserve the tested physical-conflict correction
and exact gate for independent review, but do not treat the bounded vertical
slice as default-route/Stage-3 readiness. Smallest live RED: default
half_adder/v1 still fails at `__port/half_adder/1/0` in hard-only `route()`.
