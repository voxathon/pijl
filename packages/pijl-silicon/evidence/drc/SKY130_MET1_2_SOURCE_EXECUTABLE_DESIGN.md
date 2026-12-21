# sky130 `met1.2`: source-executable `DBSrPaintArea`/`areaCheck` differential

Status: sole-owner pre-product design on main `0a532bc6a78e32b9fa6639e83ef0b5e77b1e86aa`; EVIDENCE-ONLY, NOT READY. No stage, parity, convergence, freeze, score, readiness or sign-off claim. This is not a maximal-edge/contact-transport, source-prefilter-only, or DRCcontin-boundary replay.

## Cause and exact source question

The preserved focused control is RED: our `met1.2=[]`, while the immutable Magic observation has five boxes; `met1.6` is exact five (baseline command: 1 failed, 169 deselected, 2.17s). The current generic path collapses selector paint before checking and therefore has no target callbacks on the missing edges. Earlier approximate replays generated supersets, but did not establish which C branch admits the five real targets and rejects the others.

Installed Magic 8.3.717 source is `/home/agent/magic`, revision `2d29aa6a8c54efd5b146f0a47826a9c10341e43c`. `DRCbasic.c:drcTile` calls `DBSrPaintArea`; its direct callee `areaCheck` clips each visited maximal target tile first to the check clip and then to the one cookie constraint, rejects empty rectangles, optionally applies derived border and exact fixed-width radial corner tests, and only then invokes the diagnostic callback. `database/DBtiles.c:DBSrPaintArea` owns the actual tile visitation. No prior Python approximation is accepted as evidence for these branches.

## Sole approach: executable extracted C, then one traced correction

Build a temporary, uncommitted harness under `/tmp`. Copy the smallest source-faithful `DBSrPaintArea` search and direct `areaCheck` control flow into a standalone C translation unit, replacing only database allocation/linkage with fixed test records and instrumentation. Preserve signed/unsigned widths, comparisons, clipping order, radial masks and callback order. Feed it the exact cached inverter geometry at Magic's 5-nm internal units and explicit typed paint/space maximal tiles from the existing source binding. Instrument every visited candidate, clip rejection, corner eligibility/radial rejection and emitted callback. Trace only the constraints/targets corresponding to the five cached violations plus the current false-zero path; do not launch Magic or modify installed sources/PDK.

Compare that trace against the same inputs in the Python path. Derive at most ONE product correction from an observed C-versus-Python branch discrepancy, with generic synthetic controls for that branch. No coordinate/cell/hash predicates, parameter sweep, clip union, remote-target filter or alternate replay family is admitted. If the trace cannot isolate a faithful discrepancy, stop evidence-only rather than tune geometry.

## Success evidence and stop condition

The unchanged cached control must emit exactly these five `met1.2` boxes and no others, and retain the exact five `met1.6` boxes:

```
[1680,4335,1895,4440] [1755,4335,1895,4440]
[1680,4505,1695,4580] [1695,4505,1755,4580]
[1680,4475,1755,4505]
```

Run new generic controls, exact `sky130_unequal or cached_sky130`, and the complete non-slow owned focused regression. Preserve inherited failure/deselection accounting except the intended cached assertion. Any extra/missing box, met1.6 change or unrelated regression rejects the correction; restore product/tests and commit the trace and negative result. Exact cache reproduction alone is not parity and still requires different-role audit.

## Existing tests and protected material untouched

The focused assertion, cached observation, met1.6 control, fixture, all per-PDK rule/test files and existing RED evidence remain unchanged. Only new generic tests may be added to the owned original test file after a traced correction exists. No oracle/design/score/SKIPPED/RUN-LOG/PDK edits, independent Magic, GF180 work, or prohibited `inv_1` `output_slew` diagnosis/reproduction.
