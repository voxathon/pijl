# IHP nand2/v2 seed23 M1.d bounded disposition — EVIDENCE ONLY, NOT READY

Base: main `b648b2b4940eff667e90bafc7acdd4864a4ccd0d`. Published generic A*
changes from `99ab1be886017b8eef234a8e68e8efa432dd7cc5` were applied without
editing the parked GF180 ripple_adder_4 series or any oracle/fixture/design.

## Exact baseline

From `packages/pijl-silicon`, with `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src
PDK_ROOT=/opt/pdks`, route `designs/nand2/v2/ihp-sg13g2.json` through
`place(..., seed=23, iterations=0)` and `route_file(..., seed=23)`; run the
installed `oracle/layout_verification.py` strict Magic DRC and `netgen-lvs`.
The unmodified GDS SHA256 was
`ba4d3bb282805ef3fed80b59bb5eefdbe84734c92190f4bd310f0d430788d7ca`.
Measured result: **8 M1.d**, LVS true, 5/5 nets. This supersedes only the
current-main count, not the preserved route/7aa5 four-error historical ledger.

Raw Magic M1.d boxes (internal units) were:
`(739,1196,797,1197)`, `(739,1156,748,1196)`,
`(739,1155,797,1156)`, `(752,1136,784,1155)`,
`(67,608,125,609)`, `(67,568,76,608)`, `(67,567,125,568)`,
`(80,560,112,567)`.

## Measured but rejected candidate

The first general LEF-AREA candidate emitted GDS SHA256
`ccc45f8f2bbd387d55368fd5abcae7779af68741f492dbcda425514c7ff2b200` and
measured **strict Magic DRC=0, LVS=true, 5/5 nets**, with unchanged centreline
paths, six vias, 24960 DBU centreline wirelength and five routed nets. However,
subsequent `_path_geometry` connectivity inspection proved that its Metal1
patches could be detached from final bend/via geometry. It is therefore NOT a
valid repair and must not be published as READY. DRC-clean alone is insufficient.

The same candidate also failed GDS/RC rectangle attribution for both IHP and
GF180 nand2 (`canonical rectangles are not attributed to segments/vias`). No
extraction code was edited to hide this mismatch.

## Current conservative WIP and blocker

The committed WIP computes connected components after final wire/via geometry
and tries to grow each sub-area component into one bounding rectangle, avoiding
detached fill. It preserves the no-AREA early return. On the exact IHP seed23
input it currently fails instead of routing:

```
RouteError: net __port/nand2/2/0 cannot reach its terminals without crossing
LEF OBS, another pin, or a prior net; constrained-order retry also failed:
net __port/nand2/3/0 has a sub-area Metal1 component with no clearance-legal
minimum-area growth
```

The focused new tests are consequently not all green and are retained as WIP,
not a passing regression claim. The correct next direction is to grow only the
actual final connected component with four-direction candidate search and to
validate both GDS connectivity and RC attribution; do not resurrect detached
fill merely because Magic area DRC becomes zero.

## Final branch disposition

The experimental product and new tests were removed after commit
`a543aa1d05b1c4b62da8c34698c80a04ee6dc335` so the handoff tip does not leave a
broken route implementation. Only this evidence file remains relative to
published main `99ab1be886017b8eef234a8e68e8efa432dd7cc5`. The non-slow route
selection on that restored tip is **58 passed, 25 deselected in 23.02 s**.
This is a clean evidence-only handoff, not a product increment and not READY.
