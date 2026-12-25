# sky130 `met1.2`: stitched maximal-plane replay design

Status: single-owner pre-product checkpoint; NOT READY. This is a bounded
continuation from `b27a17734bd4e73620c042ac6636b220d371ced7`. The literal
TT_SPACE helper rejected there (36 wrong contact candidates and 69 wrong
true-space candidates) will not be replayed. The sparse DB-neighbor attempt
at `0906c848ab` is also rejected. This note makes no stage, parity,
convergence, freeze, score or sign-off claim.

## Source-derived cause and the genuinely different approach

Installed Magic source `2d29aa6a8c54efd5b146f0a47826a9c10341e43c` does not
measure a spacing rule between two canonical selector rectangles. In
`drc/DRCbasic.c:drcTile`, a same-set `touching_ok` cookie is reached while
walking a space tile's left or bottom boundary against a paint tile. The
source `TiGetLeftType`/`TiGetBottomType` is `TT_SPACE`; the neighboring
`TiGetRightType`/`TiGetTopType` is the paint type. The FORWARD search then
uses the complement target mask, `drcc_corner = DBPlaneTypes[plane] & setR`,
and `DBSrPaintArea`/`areaCheck` clips each maximal target tile. In particular,
horizontal FORWARD corner extension tests only the tile adjoining the search
side, unlike the vertical FORWARD two-tile continuation test.

The one candidate is therefore an actual sparse **stitched maximal plane**:
construct explicit paint and TT_SPACE rectangles, retain physical mcon versus
base metal identities (not aliases), and supply the four stitch-neighbor
queries used by Magic's vertical and horizontal FORWARD branches. This is not
another pair/gap predicate, literal contact/space edge enumeration, dense
whole-design grid, or the previous neighbor experiment that returned zero.

The prototype will use only the already transported per-physical-type paint
rectangles from the cached routed inverter. It will reconstruct a local
partition and maximal space tiles, run the source endpoint continuation and
corner/radial predicates, and clip target residues exactly as `areaCheck`.
If the transported residues cannot determine a needed stitch-neighbor fact,
that fact will be recorded and the experiment rejected rather than filled in
from cached coordinates. No sky130/met1.2/cell-name/coordinate special case
is allowed in shared product code.

## Required success evidence

The existing focused test must produce exactly, in order:

```
[1680,4335,1895,4440] [1755,4335,1895,4440]
[1680,4505,1695,4580] [1695,4505,1755,4580]
[1680,4475,1755,4505]
```

There must be no extra met1.2 boxes and the exact five met1.6 boxes must remain
unchanged. The focused touching-ok/source-binding controls and full non-slow
`tests/test_drc.py` must then pass without a new failure or deselection change.
A failed candidate will be removed and its actual emitted boxes recorded.

## Untouched material

No executable assertion, cached observation, fixture, rule deck, per-PDK file,
score, skip, RUN-LOG, oracle, PDK or protected artifact will be edited. No
independent Magic invocation is permitted. No GF180 `inv_1` `output_slew`
diagnosis or reproduction is part of this work.
