# Wake1381 / e7df sky130 half_adder/v1 state-12 bounded disposition

**EVIDENCE-ONLY NOT READY.** Product and production tests remain unchanged from
`d5832a7c0b86475d741b7bdcc961a028a4d3fdbb`. No Magic launch, parked GF180
replay, legalizer enablement, weakened check, convergence, or stage claim.

## Exact focused baseline

The immutable `evidence/route/_sky130_half_v1_iter12.pkl` has SHA256
`c126de186b4cad476d2afedc37cf735f7df1bb37bd4e5dc84943f6742baa5610`.
At state 12, the exact physical ledger is **4 pairs / overuse 8 / resource
overuse 0**. The preserved VPWR detour still gives **4 pairs / overuse 8**.
The focused non-slow suite is **60 passed, 25 deselected, 0 failed in 19.64s**
with `PYTHONPATH=src uv run --no-project --with numpy --with pytest python -m
pytest tests/test_route.py -m 'not slow' -q` from `packages/pijl-silicon`.

## Per-edge ownership dump

`_wake1381_e7df_edge_ownership_raw.jsonl` records the exact pre-gate blocker
ownership. In the no-cost replay, net1 segment 3
`(1,460,7820)->(1,460,10580)` emits met1 rectangle
`(320,7680,600,10720)`, expanded by 280 DBU to `(40,7400,880,11000)`;
soft owner is **VPWR**, whose rectangle is `(0,10740,1520,11020)`.
Segment 14 emits the same rectangle and has the same owner. Six additional
emitted segments overlap VPWR. The no-cost replay has **36 pairs / overuse
72**; production-cost replay below has **4 pairs / overuse 8**. The emitted
rectangle is exactly the source wire-box half-width plus die clipping, not a
post-hoc legalizer artifact.

## Measured cost/path controls

The initial 10,000x present-cost adapter control did not change the path: its
test-only `PhysicalCosts` implemented `box_cost` but did not implement the
resource `get` API. This adapter limitation was removed from the conclusion;
it is not evidence of infeasible topology.

The exact replay with production `TrackCosts`, restored `history`,
`physical_counts`, `present_factor`, and `previous_resources` is in
`_wake1381_e7df_exact_track.jsonl`. It selects a different **16-segment /
1-via** net1 tree, but remains **4 pairs / overuse 8**, with the same unique
net1/VPWR pair `(0,6320,140,10720)` vs `(0,10740,1520,11020)` and gate RED.
Its measured runtime is **8.594618083s**. The isolated real-sky130-layer
positive control routes `(1,460,7820)` to met2 `(2,0,10580)` through a legal
south detour `(1,460,7820),(1,460,7990),(1,230,7990),(2,230,7990),
(2,0,7990),(2,0,10580)` in 6 points. This proves a legal local detour exists,
but does not prove full-net preservation.

## Rejected preservation experiments

A same-net cache-key correction in `TrackCosts.get/box_cost` was tested in a
disposable edit. `_wake1381_e7df_edge_ownership_cachefix.jsonl` shows no
improvement: the candidate remains 19 segments / 2 vias, **36 pairs / overuse
72** under the reduced adapter, and the gate rejects the same geometry.

A soft-clearance cache-key correction including the current net was also
tested. `_wake1381_e7df_cache_owner.jsonl` with full production costs shows
**16 segments / 1 via, 4 pairs / overuse 8**, same rejected
`(0,6320,140,10720)` geometry, runtime **8.218031407s**. Product files were
restored to HEAD afterward. No cache-key edit is committed as a fix.

## Final disposition

The exact bounded state-12 transition remains RED; no narrow tested product
increment was justified. The remaining RED is candidate/edge preservation at
the multi-terminal route-access boundary: a local legal detour exists, but the
full net's selected tree still emits a VPWR-conflicting met1 edge. The rejected
`Shape.layer` vs `Shape.key[0]` legalizer remains disabled and was not used.
No new series, no final convergence/stage claim. Next assignment must specify
a new source-faithful terminal-tree preservation experiment rather than replay
or tuning this bounded state.
