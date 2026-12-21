# sky130 `met1.2`: individual `(i,j)` cookies and exact `areaCheck`

Status: single-owner pre-product design on main `45f0cbfc19`; NOT READY.
No stage, parity, convergence, freeze, score or sign-off claim. This continues
the explicit-MCON-residue design already committed on main, rather than opening
another coarse tile or maximal-plane approximation.

## Cause and sole approach

The previous checkpoint established the missing source edge but stopped before
an executable rule reconstruction. Installed Magic 8.3.717
`DRCtech.c:drcMaskSpacing` does not create one spacing predicate for a union of
paint. For each individual `(i,j)`, with `i` in the source set and `j` in
`~set1 & ~set2`, it creates FORWARD and REVERSE cookies on that pair's plane.
For FORWARD the search plane is the common `plane2` (the second operand's
plane) and target mask is `DBPlaneTypes[plane2] & ~set2`; for REVERSE the
search plane is the first operand's plane and target mask is
`DBPlaneTypes[plane] & ~set1`. These masks include TT_SPACE. `DRCbasic.c`
visits left/bottom maximal-tile edges, suppresses immediate one-tile coverage,
extends BOTHCORNERS, and calls `areaCheck` for clipped target and radial hits.

The sole approach is to replay that loop with explicit typed contact/source
residues and actual immediate-neighbor geometry. Each diagnostic must be an
intersection produced by the corresponding cookie's search, not a pairwise gap
or a maximal-plane target filter. MCON remains a contact type at its source
boundary; its declared metal image supplies the derived-border offset required
by `areaCheck`, without repainting M1 as MCON.

## Success evidence and bounded stop

The unchanged cached routed-inverter control must first preserve its exact five
`met1.6` findings and then produce exactly its five cached `met1.2` boxes, with
no other boxes. Focused synthetic controls will independently cover FORWARD
plane-set2, REVERSE plane-set1, immediate-neighbor suppression, BOTHCORNERS,
and clipped TT_SPACE/target emission. Full non-slow owned DRC tests must not
gain a failure or lose a deselection. If a required source-tile fact is absent,
or the replay produces a counterexample, the attempt stops with that exact
record; no coordinate tuning or batch of heuristic variants is admitted.

## Existing tests and protected material left untouched

`test_cached_sky130_met1_2_bothcorners_focused`, its cached observation and
fixture, all per-PDK rule files, oracle material, designs, scores, SKIPPED and
RUN-LOG remain unchanged. No independent Magic is launched and no PDK or other
protected file is edited. This assignment does not diagnose or reproduce GF180
`inv_1` `output_slew`. Any product candidate remains NOT READY until a
fresh different-role audit explicitly accepts it.
