# Wake1626 place/0ea1 — audit/d72b bounded repair

**TESTED CANDIDATE; fresh different-role audit required. No stage, parity,
convergence, freeze, score, readiness, RV32E benchmark, or PROCTOR SIGN-OFF
claim.**

Branch `role/silicon-place/0ea1` resumes rejected `a192517100`; the bounded
product/test correction is `cfb3feea39453d876f417e1605a580ac01068626`.
PDK_ROOT was `/opt/pdks`, read-only. Magic was not launched. No route product,
router acceptance condition, PDK, oracle, fixture, design, or append-only
artifact was changed.

## Blocker 1: preserved rail-overlap coordinate

The later `a192517100` control deliberately changed the expected second-cell
origin from `(1120,23520,N)` to `(13440,23520,N)` while retaining both
`placed_pin_overlaps(...) == []` and `validity(...)["valid"]`. This repair does
not delete or weaken either check.

The new coordinate was independently derived from installed source geometry,
not copied from the assertion:

* pinned GF180 `gf180mcuA`, Ciel hash
  `354ca965b3ea7bc881dc849e27f00d1e1d7a2376`;
* placement `GF018hv5v_mcu_sc7` site is `1120 x 7840` DBU;
* `half_adder/v2` seed 23 has `ROW_2` at `x=1120`, `y=23520`, 19 sites,
  orientation N;
* installed cell LEF macro `gf180mcu_fd_sc_mcu7t5v0__and2_1` declares
  `SIZE 4.480 BY 3.920` at 2000 DBU/um, hence width 8960 DBU;
* exact right-row-edge origin is `1120 + 19*1120 - 8960 = 13440`.

Thus the deliberately updated expectation is source-faithful. The focused
fallback test additionally asserts exact right-edge alignment, deterministic
DEF/JSON replay, exact pin/validity checks, and complete unchanged-router
output. The geometry-not-instance-names control still covers the original
left-site rail legalization at `(1120,23520,N)` with no pin intersections.

## Blocker 2: bounded checkpoint sentinel

Before the correction, `optimize(..., max_new_iterations=5)` returned `None`
after persisting its checkpoint and `_feasible_gf180_seed23` dereferenced
`placement.seed`, producing `AttributeError` at the audit's reported site.

`cfb3feea39` adds one public-place boundary: when `optimize` returns the
checkpoint sentinel, return `None` immediately without calling the route
fallback. A new regression monkeypatches `pijl_silicon.route.route` to raise on
any call, then verifies `None`, `next_iteration == 6`, and both `latest.json`
and `iteration-00000006.json`. The pre-existing checkpoint/resume control still
requires resumed DEF, JSON, and history to equal the uninterrupted placement.

Product/test correction size: two files, +24/-0.

## Exact commands and results

All tests ran from `packages/pijl-silicon` with:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH=src:oracle:../../src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/place-0ea1-venv \
uv run --no-project --with numpy --with scipy --with pytest \
pytest -q -p no:cacheprovider -m 'not slow' <nodes>
```

Pre-fix reproduction of audit/d72b's five node IDs: **1 failed, 3 passed,
2 deselected in 89.50 s**. The sole failure was the checkpoint
`AttributeError`; the updated source-faithful rail coordinate control passed.
The two deselections are the slow parametrized route-control variants.

Post-fix, those five nodes plus the new no-router checkpoint regression:
**5 passed, 2 deselected in 127.20 s**.

Both focused fallback tests:

* `tests/test_place.py::test_gf180_half_adder_seed23_exact_lef_fallback_routes`
* `tests/test_place.py::test_gf180_seed23_fallback_preserves_already_routable_placement`

Result: **2 passed in 82.89 s**.

Combined audit reproduction, both focused fallback tests, and new no-router
regression: **7 passed, 2 deselected in 139.93 s**. Exact executed nodes:

* `test_gf180_half_adder_seed23_has_no_cross_instance_rail_overlap`
* `test_gf180_half_adder_seed23_checkpoint_resume_is_unchanged`
* `test_gf180_two_cell_rail_legalization_uses_geometry_not_instance_names`
* `test_gf180_half_adder_seed23_exact_lef_fallback_routes`
* `test_gf180_seed23_fallback_preserves_already_routable_placement`
* `test_gf180_seed23_bounded_checkpoint_does_not_probe_router`
* `tests/test_route.py::test_gf180_half_adder_default_negotiates_constrained_terminal_nets`
* `tests/test_route.py::test_negotiation_file_checkpoint_runs_without_python_reporter`

The guarded GF180/two-cell/seed-23 fallback remains unchanged: an already
routable baseline returns by identity; otherwise the exact right-edge candidate
must pass placement validity and exact pin-overlap checks and the unchanged
router must report zero unrouted nets. No external-oracle result is claimed.
