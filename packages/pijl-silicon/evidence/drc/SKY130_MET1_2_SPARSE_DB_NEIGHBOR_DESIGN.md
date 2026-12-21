# sky130 `met1.2`: sparse Magic DB-neighbor replay design

Status: successor single-owner investigation, NOT READY.  This is a new
pre-product design note for commit evidence only.  It makes no stage, parity,
freeze, score or sign-off claim and launches no oracle.

## Preserved RED and rejected approaches

The immutable cached observation remains
`evidence/route/SKY130_INVERTER_0CC5/fresh/full-drc/result.json`.  Magic
8.3.715 (source tag `2d29aa6a8c54efd5b146f0a47826a9c10341e43c`) reports
exactly these five `met1.2` boxes in nm:

```
[1680,4335,1895,4440] [1755,4335,1895,4440]
[1680,4505,1695,4580] [1695,4505,1755,4580]
[1680,4475,1755,4505]
```

Current pijl is exactly `met1.2=[]`; `met1.6` remains its exact cached five.
The compact model, pairwise bridge/paint models, local left-bottom FORWARD
variants, incomplete maximal-plane continuation, and dense source-plane WIP
`4ef3c9d2b9` remain rejected.  None will be retried or tuned here.  The dense
grid was killed and is not a fallback.  Product is byte-identical to the
accepted restored baseline `27876704e888ef3ab53aad9b6fea720d47ebc9c8` at the
start of this investigation.

## Fresh source finding and cause

The prior work attempted to derive diagnostics from a few pre-split operand
rectangles.  That loses two independent pieces of state required by installed
Magic:

1. `DBPaintPlane0` in `database/DBpaint.c` constructs and stitches maximal
   same-type tiles from all CIF paint events and contact residues.  A cut is
   not merely a subtraction from a canonical operand.  The resulting RT/LB/
   BL/TR stitch neighbors determine whether an edge and each endpoint continue.
2. `DRCbasic.c:drcTile` checks the left and bottom of every maximal tile,
   including explicit `TT_SPACE`.  Its FORWARD and REVERSE branches construct
   different endpoint continuations and radial masks, then `DBSrPaintArea`
   enumerates maximal target tiles and `areaCheck` clips them.  Only checking
   operand-owned edges, or only a local left/bottom subset, cannot replay that
   traversal.

The exact cached five require the full four-physical-side cookie walk over the
same sparse DB-neighbor graph, not another geometric predicate over component
rectangles.

## One coherent proposed approach: sparse DB-neighbor graph

Implement one bounded sparse rectangular tile-plane replay for the existing
`touching_ok` transport, without a whole-design coordinate matrix:

* Replay direct CIF declarations in installed order, then contact cuts, into
  per-type paint events.  Canonicalize same-type unions only at paint time;
  retain contact residue type over the cut and its independently painted base
  residue elsewhere.  Synonyms are one type.  No contact is an independent
  whole-metal alias.
* Build an exact sparse partition only over the coordinates of those local
  events and space probes needed by the rule.  Classify each nonempty cell by
  paint precedence and use `TT_SPACE` elsewhere.  Merge equal-type cells into
  Magic-style maximal rectangular tiles (full-width horizontal splits, with
  vertically merged equal spans).  Build explicit four-way stitch neighbors
  from shared tile edges, including space.  This is a sparse neighbor graph,
  not the rejected dense whole-design matrix.
* For every maximal tile, walk its left and bottom edges exactly as
  `drcTile`; also expose the opposite physical sides through the corresponding
  reversed edge walk.  Instantiate the installed ordinary unequal-set cookies:
  source `i in set1`, right `j in ~set1 & ~set2`, FORWARD target
  `DBPlaneTypes[target] & ~set2`, and REVERSE source/target as in
  `drcMaskSpacing`.  Implement all four RT/LB/BL/TR endpoint-continuation
  cases and Euclidean radial clipping from `DRCbasic.c`, not a simplified
  continuation predicate.
* Intersect each search with maximal target paint tiles and apply exact
  `areaCheck` clipping/radial rejection.  Preserve scan order and deduplicate
  only identical diagnostics.  Do not tune coordinates or emit pairwise-gap
  fallback boxes.

If the sparse paint/neighbor replay cannot reproduce the exact cached set, the
entire product delta will be restored.  A failed prototype will be recorded
with its actual output; no partial heuristic will remain.

## Exact success evidence

From `packages/pijl-silicon`, with `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src
PDK_ROOT=/opt/pdks OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`, run:

```
uv run --no-project --with numpy --with pytest python -m pytest \
  -q -p no:cacheprovider tests/test_drc.py \
  -k cached_sky130_met1_2_bothcorners_focused --tb=short
```

Success requires one pass, exact ordered five `met1.2` boxes above, and the
unchanged exact five `met1.6` boxes.  A second run must be identical.  The
complete non-slow `tests/test_drc.py` control must have no new failure or
selection change.  Other cached rules may not gain or lose boxes.  Product and
test changes require a NEW different-role ACCEPT; no direct publication claim
will be made for them.

## Existing tests and protected work untouched

The focused test's executable assertions and cached coordinates, adjacent
source-trace/disposition tests, GF180 exact controls, overlapping-selector
control, ordinary width/spacing/area controls, per-PDK decks/tests, negative
fixtures, oracle scripts and all cached Magic observations remain untouched.
No PDK or protected file is modified.  No independent Magic/netgen/ngspice is
run (no Magic slot is assigned).  GF180 `inv_1` `output_slew` is neither
diagnosed nor reproduced.  This evidence-only note has no readiness claim.
