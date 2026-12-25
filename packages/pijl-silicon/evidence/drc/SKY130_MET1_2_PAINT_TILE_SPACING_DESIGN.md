# sky130 `met1.2`: per-paint-tile spacing design

Status: sole-owner pre-product design, EVIDENCE-ONLY, NOT READY. No stage,
parity, convergence, benchmark, freeze or sign-off claim. No Magic is launched
for this work; only the immutable cached routed-inverter observation under
`evidence/route/SKY130_INVERTER_0CC5/fresh/` is used. The prior
hierarchy-interaction design note (`SKY130_MET1_2_HIERARCHY_INTERACTION_DESIGN.md`,
commit `0b457771`) was audited and rejected before any product edit: raw GDS
inventory shows no child-cell m1/mcon paint in the affected region — all five
expected boxes involve top-cell paint only. Hierarchy provenance is therefore
not the cause for this fixture.

## Cause (cache-only, source-read)

1. Installed `sky130A.tech`: `allm1 = *m1,rm1`; `*m1` expands to the
   `metal1,m1,met1` type synonyms plus contacts having a selected residue
   (installed `mcon` contact residues include `metal1`), so `allm1` contains
   `mcon` paint. The met1.2 rule is the unequal two-selector rule
   `spacing allm1,m1fill allm1,*obsm1,m1fill 140 touching_ok`; Magic makes
   FORWARD and REVERSE cookies with BOTHCORNERS for it.
2. The resolver already derives the per-paint residue history Magic checks
   against: `DerivedLayerResolver.spacing_paint_tiles` /
   `contact_paint_tiles` split the m1 paint tile at the mcon cut, producing
   e.g. the m1 residue `[1465,4505,1525,4675]` and the mcon cut
   `[1525,4505,1695,4675]`, and `resolve_deck` transports these as
   `__spacing_paint_tiles__` records into `DrcLayerMapping.paint_tiles`.
3. The engine drops that history: `check()` calls
   `check_spacing(rule, la, lb, same)` without `paint_tiles`, so the
   canonical selector unions are checked as merged components. A contact
   residue edge (mcon cut inside m1) is not a union boundary, and
   `_positive_gap_deficits` is only ever evaluated between distinct merged
   components. `check_spacing` already contains the intended dispatch —
   when `paint_tiles` are supplied for both selectors it calls
   `_touching_ok_paint_diagnostics` — but that function does not exist and
   the dispatch is unreachable. The five cached boxes are exactly the
   paint-tile edges erased by the union.

## Approach (one coherent hypothesis)

Implement `_touching_ok_paint_diagnostics` in `drc/engine.py` and wire
`paint_tiles` through the two-selector `touching_ok` spacing branch of
`check()` only. Semantics, all from the installed sources already traced
(DRCbasic.c FORWARD/REVERSE, BOTHCORNERS, target mask
`DBPlaneTypes[plane] - set2`, radial/corner clipping):

- Iterate tile pairs from the two selectors' paint-tile maps, grouped by
  paint name. Same paint name never forms an edge (synonyms m1/met1/metal1
  are one tile type); only cross-paint-name tile pairs are candidates.
- Distance 0 (touching) is exempt (`touching_ok`); positive gaps below the
  limit emit deficit boxes on both tiles, reusing the dual-box shape of
  `_positive_gap_deficits` for orthogonal gaps and the corner bridge for
  diagonal (BOTHCORNERS) gaps, clipped to the source tile as Magic clips
  the target tile.
- Deduplicate and sort exactly as `check_spacing` does today. No
  coordinate special-casing, no new rule, no deck change, no geometry
  change: canonical selector geometry, `derived.py` and the area path
  (met1.6) are untouched unless a concrete transport defect is proven.

## Success evidence (all required, exact)

- `test_cached_sky130_met1_2_bothcorners_focused` passes: pijl met1.2
  exactly `[[1680,4335,1895,4440], [1755,4335,1895,4440],
  [1680,4505,1695,4580], [1695,4505,1755,4580], [1680,4475,1755,4505]]`
  and met1.6 exactly the existing five, against the immutable cache.
- The generic paint-tile contract tests
  (`test_touching_ok_distinct_paint_tiles_do_not_collapse_into_one_selector`
  and the reserved-transport test) pass, updated only where the RED
  expectation documented the missing function.
- Full owned non-slow suite shows no new failures vs. the current baseline
  (met1.2 test currently the sole expected failure).

## Rejection / restore rule

If the five boxes are not reproduced exactly (count and locations), or
met1.6 / other non-slow results regress, restore `engine.py` and
`test_drc.py` byte-identical to this branch's base and commit only this
design note plus a result note. No REVERSE-only, tile, cookie, or
hierarchy variants will be tried in this wake; if the per-paint-tile
diagnostic is rejected, the disposition is an exact bounded NOT READY
record, not a batch of small variations.

## Untouched

GF180/sky130/IHP rule files, `derived.py`, `hierarchy.py`, `magic.py`,
`public.py`, `source_cache.py`, frozen oracle fixtures, designs, scores,
`SKIPPED.md`, `RUN-LOG.md`, and the parked GF180 `inv_1` `output_slew`
investigation. No Magic launch without an orchestrator-assigned slot.
