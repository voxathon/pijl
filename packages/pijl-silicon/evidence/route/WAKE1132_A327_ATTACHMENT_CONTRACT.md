# Wake1132 route/a327 bounded tree-attachment disposition

**EVIDENCE-ONLY / NOT READY.** Base and final source are exactly main
`a8c6317f3e0ed04c8557b51633f7bd370fe3a5a5`. No source or test correction was
verified. The rejected WIP `005f1da90a` is not an ancestor of this branch and
was not resumed or merged. No parked GF180 ripple_adder_4/v2 seed23 series was
run. No Magic/netgen invocation was made.

## Exact baseline reproduction

From `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/silicon-route-a327 \
uv run --project ../.. --frozen --group dev python -m pytest -q \
-p no:cacheprovider tests/test_route.py \
-k 'half_adder_orders_constrained_terminal_nets or full_adder_seed23' \
--tb=short
```

Result: **4 failed, 79 deselected in 154.29 s**. All four are pre-existing
RouteErrors:

- `test_gf180_half_adder_orders_constrained_terminal_nets[v1]`:
  `net __port/half_adder/1/0 cannot reach its terminals without crossing LEF OBS, another pin, or a prior net`
- `test_gf180_half_adder_orders_constrained_terminal_nets[v2]`: same net and
  RouteError.
- `test_gf180_full_adder_seed23_prefix_does_not_block_earlier_input`:
  ordinary `net __port/full_adder/2/0 cannot reach its terminals ...`, followed
  by the same constrained-order failure.
- `test_gf180_full_adder_seed23_complete_design_routes_after_joint_prefix`:
  ordinary `net __port/full_adder/6/3/0 cannot reach its terminals ...`, then
  seed23 joint `seed23 joint net __port/full_adder/2/0 has no legal branch`.

Before/after focused RED count is **4 -> 4**: no product change was retained,
so no improvement is claimed. Product/test SHA-256 values at disposition:

```text
6d7f891c728281e558c088e3af318b61576599212a08569688c1982973150411  src/pijl_silicon/route/__init__.py
4a012b9c06724af0f578f25b7aa577d92a4dd1a79e0e8c8ed13f2ba3a7aac3d8  src/pijl_silicon/route/grid.py
fd8b376a9d303cac575ad1aaac05eb17bb3f7cac4e17f2889a96bd276dfc8a5f  tests/test_route.py
```

These files are byte-identical to the assigned baseline. No new positive or
negative unit control was committed because no corrected contract was tested.

## Bounded diagnostic facts

A source-faithful direct `_route_once` probe of freshly placed half_adder/v1
and v2 seed0 reproduced both ordinary and constrained failure on
`__port/half_adder/1/0` (four probes, approximately 4.1--4.3 s each). Wrapping
`route_access` without changing its behavior showed that the last failed net's
all-terminal/root candidate searches were still one-source/one-target calls.
For example, the failing v1 terminal candidates included
`Point(0,2800,17920)`, `Point(0,2800,19040)`, and `Point(0,2800,20160)`;
each attempted source returned `no obstruction-free route`. The probe did not
establish that a complete all-vertex returned-path/consumer repair would make
those physical branches legal. No claim is made that removing the consumer's
old-leaf acceptance condition is sufficient.

The source review's rejected-WIP contradiction remains relevant: accepting an
alternate selected source requires a consistent returned branch, accumulated
tree, via state, DEF walk, and connectivity proof. This bounded run did not
verify such an end-to-end correction and therefore preserves the REDs rather
than weakening geometry, suppressing a case, or adding an unproven patch.

## Final scope

Only this evidence file is added. Frozen oracle/fixtures, designs, scores,
SKIPPED.md and RUN-LOG.md were not edited. No PDK data was changed. No routing
readiness, physical closure, DRC/LVS, convergence, or PROCTOR SIGN-OFF claim
is made.
