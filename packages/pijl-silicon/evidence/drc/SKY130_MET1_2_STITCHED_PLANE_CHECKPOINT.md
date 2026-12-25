# sky130 `met1.2`: stitched-plane source checkpoint

Status: bounded external cache-only prototype, NOT READY. Parent design:
`3972edc273`. No repository product/test code changed and no Magic was run.

## Source facts added

* Installed `sky130A-drc.tech:448` is
  `spacing allm1,m1fill allm1,*obsm1,m1fill 140 touching_ok`.
  The internal/checking corner distance is therefore 280, and existing cached
  observations are in nanometres after scale conversion.
* `DRCtech.c:drcMaskSpacing` emits FORWARD plus REVERSE|BOTHCORNERS halves for
  same-set touching-ok. REVERSE-only is not the whole rule.
* `DRCbasic.c:drcTile` searches FORWARD into `~set1 & ~set2` and REVERSE into
  `~set2` (same-set: `~set1`). `areaCheck` clips a violating target tile to
  the edge constraint and applies radial corner exclusion.
* `drcDerivedBorder` adjusts radial distance only for derived contact images;
  it does not move the source edge or the constraint rectangle.
* `DBpaint.c:CANMERGE_X/Y` confirms maximal horizontal strips and vertical
  merging only with equal x extents and type.

## Exact prototype mechanics

A single probe reconstructed all `allm1,*obsm1` source geometry in cached
`evidence/route/SKY130_INVERTER_0CC5/fresh/routed.gds`, including MCON residues,
then built a finite 3000x7200 plane at all source x/y coordinates. It merged
same-type horizontal cells, merged equal-width vertical strips, found each
left/bottom neighbor, and implemented DRCbasic corner extensions without any
cached-box coordinates in its control flow.

## Negative results

* REVERSE-only emitted 19 broad space-tile boxes and no cached box. Examples:
  `(1610,2480,1840,2650)`, `(145,3795,375,3840)`,
  `(1450,4440,1680,4475)`, and `(1525,4475,1755,4705)`. This is the expected
  wrong target: same-set REVERSE searches space itself.
* FORWARD ordinary-paint search emitted **zero** boxes. Every 230 nm search
  region either contained only space or was radial-clear. This rejects any
  claim that the maximal paint/space plane alone explains the cached five.
* The only remaining admissible part of this design is explicit typed contact
  image handling. The cached x=1540 endpoint is consistent with the known
  expanded MCON image 1495..1725 and its radial-border arithmetic, not with
  moving the raw edge by 140 nm.

The next and final check of this design is typed source-plane contact residues
plus exact area/radial clipping. No retry of the rejected flat TT_SPACE
candidate generator is permitted. Exact five cached boxes and preserved
met1.6 five remain mandatory; any non-exact result closes this approach.
