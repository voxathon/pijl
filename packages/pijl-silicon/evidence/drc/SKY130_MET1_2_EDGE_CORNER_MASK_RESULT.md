# sky130 `met1.2`: edge/corner-mask trigger design — result (REJECTED)

Status: EVIDENCE-ONLY, NOT READY. Design note `SKY130_MET1_2_EDGE_CORNER_MASK_DESIGN.md`
(committed `dd52448ade`, parent main `fefac5b238`). No stage, parity, convergence,
benchmark, freeze or sign-off claim. No Magic was launched; all geometry came
from the immutable cached evidence fixture
`evidence/route/SKY130_INVERTER_0CC5/fresh/routed.gds` via the existing
`gds_polygons` / `DrcLayerMapping.paint_tiles` path.

## What was tried (one coherent approach, 13 /tmp prototypes)

Per-edge-segment ±140 search windows over the cached `allm1,m1fill` /
`allm1,*obsm1,m1fill` paint tiles, with BOTHCORNERS corner extension only
when the diagonal cell is setR, radial-corner suppression, the
single-covering-tile skip, and reporting split at paint-tile boundaries.
Variants covered: global union-grid windows, maximal-tile plane, facing-pair
windows (overlap span, neighbor span, full trigger edge), local-split
reporting, and material/space reporting.

## Result

No variant reproduced the exact five boxes. Best partial results: 1/5 exact
(pair-anchored and maximal-tile variants); most variants over-generated
(17–254 boxes) or missed all five. Product and tests were never modified:
SHA256 engine `a5346a08e54a04f0c5c405fca8ecab8ceee187bb47eca46348d69ed270d99994`,
derived `a98b276278bc83ff9db27d39faf4161575dfb02a511c009a0741163c446f163e`,
test `02670583add37a9e01127afabb8514e2faf945d50118f8ec3e11c83acd2cc4e4`
(identical to main `fefac5b238`).

## Why no product change is justified

The five boxes include pure-space footprints (e.g. `[1695,4505,1755,4580]`
is covered by no cached layer) and material strips from two different
trigger edges, so their shape is determined by a Magic tile-plane state
(the mcon contact residue's paint class / subarea clipping) that the
immutable cache does not expose. Reconstructing it from coordinates would
be coordinate-fitting, which the design note forbids. The remaining
suppressions are not derivable from cached data alone.

## Focused RED (unchanged)

`PDK_ROOT=/opt/pdks pytest packages/pijl-silicon/tests/test_drc.py::test_cached_sky130_met1_2_bothcorners_focused -q`
→ 1 failed in 1.62s: pijl `[]` vs Magic's exact five
`[[1680,4335,1895,4440],[1755,4335,1895,4440],[1680,4505,1695,4580],
[1695,4505,1755,4580],[1680,4475,1755,4505]]`; met1.6 exact-five assertion
passes. No PDK, oracle, fixture, score, SKIPPED.md or RUN-LOG.md edit was made.
