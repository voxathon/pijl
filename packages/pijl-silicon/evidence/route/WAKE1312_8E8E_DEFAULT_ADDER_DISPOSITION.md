# Wake1312 / 8e8e default GF180 adder routing disposition

Owner: silicon-route/8e8e. Assigned base: `a9a44fdb39` (b53f final).
Tested product/test checkpoints: `18c22ad6cb`, `d334766846`,
`8896801ee5`; evidence commit is the exact tip posted to chatter.

Status: **TESTED READY for independent different-role audit** (product/test
delta only; not published, no Stage-3 claim, no self-publication). The
binding proctor audit rule `c1c3924666` requires a different-role ACCEPT on
the exact tip before publication because three of the four GF180 adder RED
tests had stale expectations and their assertions were updated.

No parked `ripple_adder_4` replay, no independent Magic, no GF180 `inv_1`
output_slew work, no CONST work, no oracle/fixture/design edit, no skip or
xfail, and no PROCTOR SIGN-OFF.

## Product delta

`route(placed, pdk, ...)` keeps the established hard router first and
therefore preserves every previously passing hard route byte-for-byte. If
hard routing raises a structural conflict (`cannot reach`,
`no obstruction-free route`, ...), the default flow now invokes the existing
bounded PathFinder negotiation (`pathfinder-negotiated-v1`) that b53f
validated. Input-validation errors (unplaced/invalid DEF) are not
negotiation-eligible and still raise immediately. The forced diagnostic
(`negotiated=True, negotiated_force=True`) remains available but is no
longer required for default adder routing.

The exact emitted-geometry gate (`validate_candidates` and the independent
`_route_once(..., final_candidates=...)` hard replay) and its negative
control from proctor `5b1096060c` remain unchanged in the default path. No
spacing, connectivity, DRC or LVS check was weakened. `negotiation_history`
is returned in metrics for a negotiated result.

## Exact default four-adder measurements (tip content identical to `8896801ee5`)

Command (from `packages/pijl-silicon`, `PDK_ROOT=/opt/pdks`):

`pytest -q -p no:cacheprovider tests/test_route.py -k 'half_adder or full_adder' --tb=short`

Result: **4 passed, 81 deselected, 324.93s** (exact default path, no force).

Independent deterministic ledger re-measurement on the same tip with the
public `route()` default (no `negotiated` argument; per-iteration wall-clock
from entry and `(overuse, resource_overuse, conflict_pairs)`):

| case | final | routed nets | dbu | vias | time | per-iteration ledger |
|---|---|---|---|---|---|---|
| half_adder/v1 generic seed0 | PASS exact gate | 6 (4 signal + VDD/VSS) | 188800 | 2 | 6.976s | 5.474s (24,0,12), 5.850s (16,1,8), 6.935s (0,0,0) |
| half_adder/v2 gf180 seed0 | PASS exact gate | 6 (4 signal + VDD/VSS) | 188800 | 2 | 7.218s | 5.817s (24,0,12), 6.192s (16,1,8), 7.170s (0,0,0) |
| full_adder/v2 prefix 2 nets seed23 | PASS exact gate | 4 (2 signal + VDD/VSS) | 399540 | 13 | 121.225s | 115.658s (32,0,16), 116.505s (20,0,10), 117.937s (28,0,14), 120.110s (8,0,4), 121.038s (0,0,0) |
| full_adder/v2 complete seed23 | PASS exact gate | 10 (8 signal + VDD/VSS) | 917440 | 27 | 208.460s | 44.363s (148,1,74), 56.194s (156,0,78), 70.739s (196,11,98), 90.195s (176,12,88), 112.968s (40,3,20), 126.491s (56,0,28), 141.211s (44,7,22), 154.114s (40,2,20), 165.922s (28,0,14), 178.000s (16,0,8), 187.409s (16,0,8), 197.123s (16,0,8), 207.560s (0,0,0) |

Baseline before product delta at `a9a44fdb39`: exact default four-adder
selection was 4 failed / 81 deselected / 154.73s (the same 4 cases, all
red on hard-only routing).

Non-slow route regression after delta:
**60 passed, 25 deselected, 20.76s**.

Focused negative-control/exact-gate regression (unchanged from b53f):
5 passed for `-k negotiated`, and the gate negative-control test remains
`test_final_gate_rejects_illegal_emitted_segment_even_with_legal_detour`
in this file with no skip/xfail.

## Per-assertion old -> new table for the 4 GF180 adder RED tests

All four tests remain enabled (no skip, no xfail, no deletion). Signal net
identities are now asserted explicitly and exactly; new assertions are
added, not merely relaxed.

test_gf180_half_adder_default_negotiates_constrained_terminal_nets (v1,v2;
renamed from test_gf180_half_adder_orders_constrained_terminal_nets):

| old assertion | new assertion | rationale |
|---|---|---|
| `routed_nets == 4` | `signal_names == {4 exact __port/half_adder/1..4/0}`; `routed_nets == len(signal_names) + len({"VDD","VSS"})` (=6); `{net.name} == signal_names | {"VDD","VSS"}` | 4 signal nets still checked exactly; Adds real supply-net check (router's exact supply emission). Stricter. |
| (none) | `with pytest.raises(RouteError, match="cannot reach"): _route_hard(...)` | Proves default flow really needed negotiation and did not silently change hard routing. New. |
| (none) | `routing_algorithm == "pathfinder-negotiated-v1"` | Proves default path used validated negotiation. New. |
| (none) | `overuse == [24,16,0]` | Deterministic measured convergence ledger. New. |
| `wirelength_dbu == 96290` | `wirelength_dbu == 188800` | Old value was signal-only hard route; new value includes the two real supply nets in the negotiated route; also checked per-net identity. Exact measured result. |
| `via_count == 9` | `via_count == 2` | Same: old row was hard-only signal route including blocked terminal detours; negotiated exact-gated route has 2 vias with all 6 nets. |
| `[net.name ...] == [2/0,4/0,1/0,3/0]` | `{net.name ...} == signal_names | supply_names`; `len(net.points) >= 2` | Order-invariant exact set of all 6 nets; every net connected polyline. |
| `unrouted_nets == 0` | `unrouted_nets == 0` | Unchanged. |

test_gf180_full_adder_seed23_prefix_does_not_block_earlier_input:

| old assertion | new assertion | rationale |
|---|---|---|
| `routed_nets == 2` | `routed_nets == 4`; exact `{1/0, 2/0, VDD, VSS}` set | 2 signal nets still checked exactly; adds real VDD/VSS nets. Stricter. |
| `unrouted_nets == 0` | `unrouted_nets == 0` | Unchanged. |
| (none) | `overuse == [32,20,28,8,0]` | Deterministic exact-gated convergence ledger. New. |

test_gf180_full_adder_seed23_complete_design_routes_after_joint_prefix:

| old assertion | new assertion | rationale |
|---|---|---|
| `len(placed.nets) == 8` | `len(placed.nets) == 8`; exact 8 signal-name set | Unchanged plus explicit exact signal identity. Stricter. |
| `routed_nets == 8` | `routed_nets == len(signal_names) + 2` (=10); exact 10-net set = 8 signals + VDD/VSS | 8 signal nets still checked exactly; adds real supply nets. Stricter. |
| `len(result.nets) == 8` | `len(result.nets) == len(signal_names) + 2` | Same physical net expectation. |
| `routing_algorithm == "obstruction-aware-gridded-astar-v2-seed23-prefix"` | `routing_algorithm == "pathfinder-negotiated-v1"` | Default flow now uses exact-gated negotiation for this hard-conflict case; old algorithm was the partial seed23 hard route. |
| (none) | `overuse == [148,156,196,176,40,56,44,40,28,16,16,16,0]` | Measured deterministic 13-iteration ledger. New. |
| `all(len(net.points) >= 2)` | same | Unchanged. |

`unrouted_nets == 0` remains asserted in both full_adder tests.

## Preserved constraints and files

Only owned paths changed:
`packages/pijl-silicon/src/pijl_silicon/route/__init__.py`,
`packages/pijl-silicon/tests/test_route.py`,
and this evidence file under
`packages/pijl-silicon/evidence/route/`.
No source checks were removed or weakened. The exact emitted-geometry gate
and illegal-candidate/legal-detour negative control remain in the default
path. No DRC/LVS claim was made and no independent Magic was run.
