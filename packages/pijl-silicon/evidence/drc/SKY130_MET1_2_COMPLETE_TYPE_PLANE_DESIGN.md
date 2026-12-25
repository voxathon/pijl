# sky130 `met1.2`: complete type-plane/synonym spacing replay design

Status: sole-owner pre-product design; EVIDENCE-ONLY, NOT READY.

## Frozen failure and cause to test

At main `31b09d505194b4e3feda7401570cac3dc56d6161`, the existing focused
`tests/test_drc.py::test_cached_sky130_met1_2_bothcorners_focused` reports pijl
`met1.2 == []` against the immutable cached Magic five boxes; its `met1.6`
control reaches the exact five-box assertion.  No new Magic run is permitted or
used.  The integrated drc/4b79 source-executable replay found that the previous
observable-record transport does not constitute Magic's complete paint plane:
`TT_SPACE`, maximal same-type tiles, type planes, and `DRCRulesTbl[to][tt]`
directional dispatch are missing.  In particular, synonym spellings
`metal1/m1/met1` must denote one physical tile, not an artificial edge, while
`mcon` must use its source residue/plane dispatch.  The historical per-paint
prototype returned zero because its guessed reverse-cookie construction is not
faithful to `drcMaskSpacing`/`drcTile`; that zero is not a solution and will not
be used as the algorithm.

## One coherent approach

Reconstruct the complete deterministic rectangular tile plane in shared owned
code: merge synonym paint before partitioning; preserve actual type identity,
contact residue, and contact border metadata; and include explicit `TT_SPACE`
tiles.  Execute only the unequal-set `touching_ok` spacing path for both
selector directions, following `DRCtech.c::drcMaskSpacing` and
`DRCbasic.c::drcTile`: source reverse masks are `~(set1|set2)`, the edge is
skipped for same-type synonyms, ordinary edges are FORWARD or REVERSE, and
BOTHCORNERS extends only when the source corner mask matches.  Search
nondegenerate positive-area overlaps of the source constraint against target
tiles (the exact finite equivalent of `DBSrPaintArea` plus `areaCheck`), apply
the source radial suppression and derived-border rules, and emit the exact
intersection box.  Do not add guessed reverse-target edges, fallback pairwise
paint findings, coordinate special cases, or per-cell logic.  This is one
replacement of the incomplete observable-record path, not another batch of
small variations.

## Success and rejection evidence

The existing focused test must produce exactly the cached five `met1.2` boxes
and preserve exact `met1.6`.  Existing generic touching-ok tests and the
non-forbidden sky130/DRC controls must remain unchanged.  If any exact box is
missing, extra, or shifted, revert all product changes byte-for-byte and retain
only this evidence note and a concise NOT-READY result.  No fixture, score,
RUN-LOG, protected GF180 slew, Magic, or PDK mutation is involved.  No stage,
parity, convergence, freeze, benchmark, or sign-off claim is made.
