# sky130 `met1.2`: individual-cookie / `areaCheck` replay design

Status: new sole-owner pre-product design on main `0773c47f91`; NOT READY.
No readiness, stage, parity, convergence, freeze, score or sign-off claim.
This note supersedes no historical evidence; it selects the one remaining
source-faithful continuation from a5e8, 85e0 and f0be.

## Cause

The existing canonical touching-ok spacing path unions source paint and cannot
represent Magic's typed maximal tiles. Prior probes established that neither
stitched planes, coarse TT_SPACE candidates, nor source-only contact metadata
implement the rule. The installed Magic 8.3.717 source creates four directed
BOTHCORNERS cookies for unequal selector sets: FORWARD set1 at `~set2`,
REVERSE set2 at `~set1`, FORWARD set2 at `~set1`, and REVERSE set1 at
`~set2`. Each cookie is evaluated for individual `(i,j)` source/space types;
`drcTile` suppresses immediate-neighbor coverage and `areaCheck` clips target
and TT_SPACE hits, including contact-derived border and radial corner tests.
The explicit MCON/metal1 residue is required source topology, but its CIF
`squares-grid` border is zero and must not be expanded again.

## Sole implementation approach

Implement one narrow shared replay for touching-ok spacing, using explicit
per-type source/contact-residue and space tiles. Compile all four unequal-set
cookies, traverse individual typed maximal edges in FORWARD/REVERSE order,
apply immediate orthogonal/diagonal neighbor suppression and BOTHCORNERS,
then reproduce `areaCheck` target/TT_SPACE clipping with exact integer radial
comparisons and the declared contact border. No pairwise-gap fallback,
cached-box predicate, cell/hash special case, coarse tile approximation, or
coordinate tuning is admitted. Product changes begin only after this note is
committed; rejected f0be prototype `2b6a4c2602` will not be restored as an
implementation.

## Exact success evidence and stop condition

First add hand-computed synthetic controls for individual source/space types,
both unequal-set directions, immediate-neighbor suppression and area clipping.
The unchanged cached routed-inverter control must preserve exactly its five
`met1.6` boxes and emit exactly these five `met1.2` boxes and no others:

```
[1680,4335,1895,4440] [1755,4335,1895,4440]
[1680,4505,1695,4580] [1695,4505,1755,4580]
[1680,4475,1755,4505]
```

Run the focused cached control and the complete non-slow owned DRC test file;
no existing failure may be hidden and no deselection count may change. If the
source facts cannot support exact replay, or a synthetic/cached counterexample
remains, stop with exact raw evidence and restore unvalidated product changes.
An exact cached result alone is not a parity claim; publication additionally
requires a fresh different-role audit.

## Existing tests and protected material untouched

`test_cached_sky130_met1_2_bothcorners_focused`, its five-box assertion,
met1.6 control, fixture and cached Magic observation remain byte-identical.
No per-PDK rule file, oracle, design, score, SKIPPED, RUN-LOG, PDK or other
protected artifact is edited. Existing RED evidence is preserved. No
independent Magic is needed for the initial replay (assigned slot 1 remains
unused unless genuinely required), and no GF180 `inv_1` `output_slew`
diagnosis or reproduction is performed.
