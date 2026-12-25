# Wake1405 / 5010 bounded path-dependent identity disposition

**EVIDENCE-ONLY NOT READY.** Base `bc75d4dd54161c8adea15fa0492a3fd1f4d02270`.
Product and production tests are byte-identical. No Magic, cost/weight tuning,
GF180 ripple4 replay, weakened gate, convergence, or stage claim.

## Exact state-12 control

Committed pickle SHA256 remains
`c126de186b4cad476d2afedc37cf735f7df1bb37bd4e5dc84943f6742baa5610`.
Fresh replay with production `TrackCosts` and the exact emitted-geometry gate:

- before: 4 physical conflict pairs, overuse 8, resource overuse 0;
- candidate: 16 segments / 1 via;
- runtime: 2.707796759 s;
- gate RED: net1 met1 `(0,6320,140,10720)` conflicts with VPWR
  `(0,10740,1520,11020)`.

Raw result: `_wake1405_5010_state12.jsonl`. The probe imports the preserved
source-faithful `_route_once` evidence hook with an empty extra-obstacle list;
all routing and final spacing checks are unchanged.

## Rejected predecessor-state premise and candidate

Independent old-product execution disproves the predecessor's minimal control:

1. Original m1 target `(2000,2000)` is inside the stated blocker's clearance;
   every final incident wire or via pad is blocked, so old failure is correct.
2. Moving the target to m2 routes successfully on the unmodified old product.
3. Supplying the omitted m1 terminal-access rectangle also routes successfully
   on the unmodified old product, entirely on m1. The asserted legal
   predecessor-distinct path through `(m1,2000,0)` is not demonstrated.

Raw old controls: `_wake1405_5010_bounded_identity.jsonl`.

A latest-via-location identity `(vertex,last_via_vertex)` was implemented as a
narrow experimental candidate. It is finite in vertex count but is not shown
sufficient: the post-search bend repair requires path-via history and the
rejected prototype's reconstruction/dominance bookkeeping is defective. It
still correctly rejects the historical blocked target. With no legal
old-failing control and no demonstrated sufficient state identity, it was
restored and is not a tested correction.

## Next actionable direction

Do not repeat exhaustive predecessor states or the invalid synthetic control.
First construct and independently validate a legal old-failing geometry with
explicit terminal access and exact final-edge/via checks, or instrument state12
edge acceptance directly. Only then evaluate a bounded identity that preserves
all history required by post-search repair, with a hard state/expansion cap and
old/new state12 gate measurements.
