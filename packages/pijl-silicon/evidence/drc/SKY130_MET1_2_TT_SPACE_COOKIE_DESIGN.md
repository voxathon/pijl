# sky130 `met1.2`: same-set `TT_SPACE` cookie reconstruction design

Status: single-owner, pre-product design checkpoint; NOT READY.  This is a new
bounded continuation from `0906c848abdf59f117da61d8d29ef3706eae9abb`.  The
sparse DB-neighbor experiment recorded at that commit is rejected and will not
be repeated.  This note makes no stage, parity, convergence, freeze or sign-off
claim.

## Exact source path and semantics

Installed Magic is 8.3.717, upstream commit
`2d29aa6a8c54efd5b146f0a47826a9c10341e43c`.  No independent Magic run is
permitted in this investigation.  The installed-source identities already
recorded in `SKY130_XOR2_EVIDENCE.md` and the cached observations are the only
oracle evidence.  Read-only upstream source for that exact commit was inspected
in `drc/DRCtech.c` and `drc/DRCbasic.c` (no source is copied into the package).

For the installed sky130 source line

```
spacing allm1,*obsm1 allm1,*obsm1 140 touching_ok "met1.2"
```

`DRCtech.c:drcSpacing()` resolves both operands to the same set and calls
`drcMaskSpacing()` once on the coincident plane.  The relevant construction is
not a generic pairwise-spacing check:

1. `drcMaskSpacing()` sets `touchingok = TRUE`, computes
   `setR = setRreverse = ~(set1) & ~(set2)`, and intersects `pmask1/pmask2`.
   Since `set1 == set2`, `needReverse` remains false.  The ordinary cookies are
   FORWARD; BOTHCORNERS is not set by `needReverse` in this same-set case.
2. The forward branch uses `i in set1`, `j in setR`, `i != j`, with
   `DBTypesOnSamePlane(i,j) & pmask1` nonzero.  `TT_SPACE` is therefore the
   ordinary exterior edge operand, alongside non-space members of `setR` on
   that plane.  These edges are not optional aliases or a complete pair model.
3. For each `(i,j)`, `drcc_mask = DBPlaneTypes[plane2] - set2` and
   `drcc_corner = DBPlaneTypes[plane] & setR`; `drcc_plane=plane2` and
   `drcc_edgeplane=plane`.  Thus the target search is the plane's complement of
   `set2`, and corners extend only where `setR` material terminates.
4. `DRCbasic.c:drcTile()` examines left and bottom boundaries of each maximal
   paint tile.  For FORWARD, it searches to the right/above, tests the exact
   edge continuation condition before extending either corner, and skips an
   edge when the source tile already covers the complete search and is in
   `drcc_mask`.  `areaCheck()` clips each matched maximal target tile to that
   search and emits its residual; exact-boundary clearance is legal.
5. The target plane is the same Magic plane as the edge plane here.  In
   particular, an exterior `TT_SPACE` edge still searches non-`set2` tiles on
   that plane; it is not replaced by a global union gap and not discarded
   because the initiating edge is space.

This narrows the unresolved semantic to the same-set `(paint,TT_SPACE)` and
other `setR` cookies actually installed by `drcMaskSpacing`, with their exact
FORWARD corner/search behavior.  It does not justify reconstructing pairwise
rectangles, a dense grid, or another sparse neighbor graph.

## Proposed reconstruction

Implement one source-only cookie replay in shared DRC infrastructure:

* retain per-paint maximal tiles (including explicit exterior `TT_SPACE`
  partitions needed by the source boundary walk), rather than selector-union
  tiles;
* generate the same-set FORWARD cookie cases from `set1`, `set2`, and `setR`
  exactly as above, including the previously omitted `i=paint,j=TT_SPACE`
  case;
* use `DRCbasic.c`'s source boundary continuation, corner-mask, source-skip,
  complement-target clipping and radial predicates to emit each residual once
  at the clipped target tile;
* transport only per-rule source paint history; do not key on sky130, met1.2,
  cell names or cached coordinates.

The experiment will stay narrow enough to revert atomically.  If the required
exterior tile partition or continuation cannot be reconstructed faithfully from
the available per-paint tiles, that missing source fact will be recorded and
the product restored rather than approximated.

## Success evidence

The existing `test_cached_sky130_met1_2_bothcorners_focused` command must
produce exactly these five met1.2 boxes, no more and no fewer:

```
[1680,4335,1895,4440] [1755,4335,1895,4440]
[1680,4505,1695,4580] [1695,4505,1755,4580]
[1680,4475,1755,4505]
```

It must retain the exact five met1.6 boxes.  The complete focused source-binding
selection must pass, including distinct paint-tile overlap, touching-ok control
and contact-residue controls.  `python -m pytest -q tests/test_drc.py
-m 'not slow'` must have zero failures, with command, count and elapsed time
recorded.  Anything less is RED, not a partial/parity claim.

## Untouched tests and protected material

No test will be weakened, skipped, rewritten to expect candidate output, or
removed.  In particular, the cached five-box acceptance, generic touching-ok
controls, source-derived contact splitting, met1.6 assertions, all existing
non-slow tests, the GDS fixture and `full-drc/result.json` remain untouched.
No per-PDK rule file, evidence ledger/score, SKIPPED/RUN-LOG, proctor material
or `$PDK_ROOT` file will be edited.  No independent Magic invocation and no
GF180 `inv_1` output-slew diagnosis/reproduction are part of this work.
