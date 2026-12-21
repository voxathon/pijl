# sky130 `met1.2`: TT_SPACE / plane-residue design note

Status: assigned single-owner investigation; NOT READY. This note is the design
checkpoint required before the next product-code attempt. It makes no stage,
parity, freeze, score or sign-off claim and does not run an independent oracle.

## Preserved evidence and precise cause

The immutable cached observation is
`evidence/route/SKY130_INVERTER_0CC5/fresh/full-drc/result.json`, for the
retained `routed.gds` in that directory. Magic 8.3.715 reports exactly five
`met1.2` locations (nm):

```
[1680,4335,1895,4440] [1755,4335,1895,4440]
[1680,4505,1695,4580] [1695,4505,1755,4580]
[1680,4475,1755,4505]
```

Current pijl reports `met1.2=[]`; its `met1.6` result is already the exact five
cached locations. The focused command is, from `packages/pijl-silicon`:

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
uv run --no-project --with numpy --with pytest python -m pytest \
-q -p no:cacheprovider tests/test_drc.py -k cached_sky130_met1_2_bothcorners_focused
```

The inherited selector-wide `touching_ok` removal is the wrong abstraction.
Installed `DRCtech.c:drcMaskSpacing` constructs `setR = ~set1 & ~set2` and
performs FORWARD and REVERSE BOTHCORNERS checks. `DRCbasic.c`/`DRCcontin.c`
walk individual DB paint tiles, continue only along qualifying tile edges,
test TT_SPACE and endpoint corner masks, then `areaCheck` clips the maximal
target paint tile. A canonical operand union has already discarded the
individual type/residue and tile-edge information needed by that walk. In
particular, `allm1` includes both ordinary metal and MCON, so treating MCON as
an independent whole-metal alias or painting pairwise bridge rectangles is not
source-faithful. The previously tried paired-paint (44 boxes), forward-only
(22 boxes), same-type pairwise (37 boxes), elementary-cell and incomplete
maximal-plane attempts are rejected evidence, not fallbacks.

## One coherent proposed approach

Replace only the shared ordinary `touching_ok` spacing transport/check path
with a source-faithful **maximal same-DB-plane residue representation**:

1. Resolve each physical Magic paint identity on the rule's DB plane, including
   the contact/base residues produced by installed CIF paint order. Classify
   every uncovered elementary region as the single `TT_SPACE` identity; do not
   model space as another operand's metal and do not merge distinct physical
   residues merely because their selector unions overlap.
2. Merge coplanar elementary cells only into maximal tiles having one physical
   identity (the same rectangle-partition contract used by Magic's tile
   neighbors). Preserve per-type boundaries, including MCON versus its base
   residue, while suppressing synonym-created duplicate identities.
3. For each tile edge, form the installed per-tile set masks and execute the
   FORWARD/REVERSE BOTHCORNERS continuation rules. A qualifying segment uses
   the actual neighboring identity (`TT_SPACE` or other same-plane residue),
   exact edge-distance search rectangle, endpoint continuation tests and
   radial corner mask. REVERSE supplies the opposite-direction search required
   for unequal operand sets; no OUTSIDE shift or pairwise metal-only bridge is
   introduced.
4. Intersect a triggered search with the maximal target paint tiles on the
   target plane and emit the clipped target-area rectangles in Magic scan
   order, with deterministic deduplication only for the identical FORWARD /
   REVERSE diagnostic. Keep canonical selector geometry unchanged for width,
   area, enclosure, all non-`touching_ok` spacing and other rule kinds.

This is one implementation of the installed algorithm, not a batch of tuned
geometric variations. If its residue partition or continuation trace does not
produce the preserved evidence, the discrepancy will be recorded and the
candidate restored rather than weakened to five hard-coded boxes.

## Exact success evidence

On the retained cache, without launching Magic, the focused test must change
from one preserved failure to one pass: pijl `met1.2` equals the five boxes
above in the same order and count, while the preceding `met1.6` assertion still
equals its exact five boxes. No extra `met1.2` boxes and no change to any other
cached rule count/location are acceptable. The focused test must remain a real
comparison against the cached Magic JSON, not a relaxed assertion.

The complete non-slow `tests/test_drc.py` selection must then pass with no new
failure or deselection change. A second run of the focused test must produce
identical results. The final handoff will include the exact commit SHA,
commands, counts, retained Magic/pijl locations and any remaining blocker.

## Existing tests that remain untouched

In particular, this investigation will not edit the executable assertions or
cached locations in `test_cached_sky130_met1_2_bothcorners_focused`, the
adjacent preserved source-trace/disposition tests, the GF180 exact spacing and
width location controls, `test_overlapping_selector_lists_keep_both_directional_spacing_tiles`,
the ordinary width/spacing/area tests, or any per-PDK negative-corpus test,
fixture, oracle script or cached Magic observation. The existing +14-line
source-trace delta on `tests/test_drc.py` is retained for normal different-role
review; it is not claimed to be evidence/-fast-path eligible. No PDK file is
modified and no GF180 `inv_1` `output_slew` investigation is performed.

## Source trace refinement (Wake1415 / installed 8.3.715)

The cached retained-RED trace in `test_drc.py` is more specific than the
initial FORWARD+REVERSE proposal: all five Magic boxes are FORWARD emissions.
Magic scans physical edges in both horizontal and vertical directions; the two
sides of one vertical residue edge account for findings (3) and (4), not a
second REVERSE cookie.  The maximal corner tile is `[1540,4300,3680,4440]`,
not a component rectangle split at x=1680.  The implementation will therefore
replay FORWARD in the four physical scan directions, with DRCbasic's
endpoint-continuation and corner-mask conditions and maximal-target clipping.
No REVERSE-only emission or pairwise-gap fallback is justified.

A dense whole-design reconstruction was tried in WIP `4ef3c9d2b9` and rejected
in `8439a360f8`: it was process-killed by its coordinate grid and its plane
aliases were unnecessarily fragile.  It is not retained as product code.  The
local implementation will use the existing per-type paint records and local
coordinate bounds only.

### Scan invariant

`drcTile` checks the left and bottom edge of each maximal tile; the opposite
physical side is encountered by the opposite scan direction.  Initial
left/right continuation tests are evaluated before `drcSpacing`; the
FORWARD/REVERSE flag selects the source/target masks for those cookies.  A
candidate is rejected if it uses only component bounding boxes, treats synonym
spellings as different tiles, emits pairwise-gap rectangles, or requires a
whole-design dense coordinate matrix.  These are implementation constraints,
not assertions of Magic equivalence.

### Wake1483 closeout

The local compact model was also rejected before product integration.  Its
first predicate incorrectly treated setR as non-metal-only, and its simplified
continuation logic did not reproduce the source trace.  No cookie output was
accepted and no product code from that model was retained.  The final product
baseline remains the preserved RED: met1.2=[] versus Magic's exact five;
met1.6 remains exact five.  The next owner should start from the retained
source trace, not from any rejected dense-grid or compact-model prototype.
