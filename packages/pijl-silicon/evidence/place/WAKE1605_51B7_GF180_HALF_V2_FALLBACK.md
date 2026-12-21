# Wake1605 place/51b7 — bounded GF180 half_adder/v2 candidate

**TESTED CANDIDATE; no stage, parity, convergence, freeze, score, readiness,
RV32E benchmark, or PROCTOR SIGN-OFF claim.**

Baseline main `a48ad4372169a851ff1de6668a46425a0dcf2920`; product checkpoint
`efd92c2eec856ac872332f7afbcfba578dc99ef7`.  PDK_ROOT is `/opt/pdks`; installed
PDK files were not modified and Magic was not launched.

## Reproduced before / after

Unchanged baseline GF180 `half_adder/v2`, seed 23 places XOR2 and AND2 at
`(1120,7840,N)` and `(1120,23520,N)`.  Exact placement validity has zero
outline overlaps and `placed_pin_overlaps` returns `[]`, but the unchanged
router fails after its negotiated pass on Metal1 between
`__port/half_adder/1/0` and `__port/half_adder/2/0` (same conflict recorded by
route/888f): baseline route `0/6` completed nets, 9.39–11.67 s.

The candidate adds a narrowly guarded final feasibility fallback for the
existing GF180/two-cell/seed-23 row-repair path.  An already-routable placement
returns unchanged.  Otherwise it separates the second-row cell at the exact
right row edge, regenerates obstruction-aware boundary pins, and accepts only
if exact validity/pin-overlap checks are clean and the unchanged router has
zero unrouted nets.  Every failed candidate returns the original placement.
The accepted placement is `(1120,7840,N)` and `(13440,23520,N)`.

Measured candidate: placement 34.34 s including the baseline and fallback
route probes, replayed unchanged route 10.92 s; `valid=true`, `overlap=0`,
`outside_die=0`, `off_site=0`, zero exact pin intersections; **6/6 routed nets,
0 unrouted, 9 vias, 172400 DBU (86.2 um) routed wirelength**.  No DRC/LVS,
Magic, or external-oracle result is claimed.  This replaces a measured
physical routing failure; it is not a parity result.

## Focused commands / results

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks PYTHONPATH=src
PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`:

`uv run --no-project --with numpy --with pytest --with scipy python -m pytest
-q -p no:cacheprovider` on these exact test nodes:

* `test_gf180_half_adder_seed23_exact_lef_fallback_routes`
* `test_gf180_seed23_fallback_preserves_already_routable_placement`
* `test_gf180_half_adder_seed23_has_no_cross_instance_rail_overlap`
* `test_two_cell_placement_takes_one_forced_row_swap`
* `test_gf180mcu_inverter_is_legal_and_seeded`
* `test_different_seed_is_deterministic_not_hardcoded`
* `test_ihp_nand2_seed23_has_in_die_via_access_and_routes`

Result: **7 passed in 104.25 s**.  The first test also verifies byte-identical
seeded DEF/JSON replay and the real 6/6 route.  The no-op control proves an
already-feasible input is returned by identity without repacking.

Real controls on GF180 `inverter/v2` and `nand2/v2`: seed 23 and seed 200 both
route all nets (`4/4` and `5/5`, respectively) with no new fallback history.
GF180 `half_adder/v2` seed 200 remains outside this narrow correction: its
baseline positions are retained, seven exact pin intersections remain, and the
router remains RED on the same signal-net conflict.  This candidate does not
claim a seed-200 repair.

A wider selected-test run had five passes plus the one old expected-coordinate
assertion (subsequently updated to the accepted legal right-edge site while
retaining its independent overlap/validity checks), and three inherited
inverter assertions expecting 2 routed nets while the unchanged current router
reports 4 including supply nets.  Those unrelated assertions were not changed.

This is one bounded source change, not a general routing-feasibility placer.
