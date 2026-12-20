# Wake1402 / 31bf bounded state-12 disposition

**EVIDENCE-ONLY NOT READY.** Base `36587da9b69349959929e80ab11874fe8a5c3892`.
Product and production tests are restored byte-identically. No Magic run,
convergence claim, legalizer, cost/weight experiment, or parked GF180 replay.

## Preserved exact state-12 evidence

The committed `c126de186b4cad476d2afedc37cf735f7df1bb37bd4e5dc84943f6742baa5610`
pickle and prior production probes remain the numeric baseline: 4 physical
conflict pairs, overuse 8, resource overuse 0. Production TrackCosts still emits
16 segments / 1 via in 8.594618083 s and fails only the VPWR met1 gate
`(320,7680,600,10720)` against `(0,10740,1520,11020)`.
This checkpoint makes no new whole-iteration numeric claim.

## Minimal failing control and rejected correction

`route_access` checks `prior_vias` when testing later edges, but its old A*
`cost`/`parent`/`seen` maps are keyed only by `(layer,x,y)`. A two-layer control
from `(m1,0,0)` to `(m1,2000,2000)` with blocker
`(1500,900,2400,1900)`, pitch 1000 and via half-size 100 deterministically loses
the legal predecessor-distinct path through `(m1,2000,0)`; the old search raises
`ValueError`. This is a source-level proof of predecessor-blind dominance, not a
claim that the exhaustive repair converges on state 12.

The rejected prototype is preserved in
`WAKE1402_31BF_REJECTED_PREDECESSOR_STATE.patch`. It retained every distinct
predecessor arrival. That unbounded expansion did not finish even the tiny
synthetic control within 120 s and was therefore not retained or used to claim
an old/new state-12 improvement.

## Regression and next bounded disposition

After restoration, run focused non-slow route regressions. A future correction
must use a bounded sufficient path-dependent state identity (not exhaustive
predecessor enumeration), prove the synthetic old failure/new success, then
measure exact state-12 physical pairs, overuse/resource, iterations and runtime
without regressing currently routing designs.

## Exact minimal control (run against old product before prototype)

```python
layers = (
    RoutingLayer("m1", 0, "HORIZONTAL", 1.0, 0.0, 0.2, 0.2),
    RoutingLayer("m2", 1, "VERTICAL", 1.0, 0.0, 0.2, 0.2),
)
via = ViaGeometry("V", "m1", "m2", "cut", (
    ("m1", (-0.1, -0.1, 0.1, 0.1)),
    ("m2", (-0.1, -0.1, 0.1, 0.1)),
))
path = route_two(Point(0, 0, 0), Point(0, 2000, 2000), layers,
                 {(0, 1): via}, 1000, (0, 0, 3000, 3000),
                 {0: [(1500, 900, 2400, 1900)]})
assert Point(0, 2000, 0) in path and path[-1] == Point(0, 2000, 2000)
```

Old product fails this assertion by raising `no obstruction-free route`
(`tests/test_route.py -k predecessor_distinct_via_state`: 1 failed). Restored
product/tests: focused non-slow `60 passed, 25 deselected in 22.28s`.
