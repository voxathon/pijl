# sky130 `met1.2`: paint-tile spacing dispatch — result (REJECTED)

Status: EVIDENCE-ONLY, NOT READY. Design note `SKY130_MET1_2_PAINT_TILE_SPACING_DESIGN.md`
(committed `af4e8a2c55`, parent `0b457771`). No product or test file was modified at any
point; owned SHA-256 values remain those recorded in the design note
(engine `a5346a08...`, derived `a98b2762...`, test `02670583...`).

## What the cache gate actually showed

- `gds_polygons(..., top='inverter')` transports `spacing_paint_tiles` for
  `allm1,m1fill` and `allm1,*obsm1,m1fill` (20 `m1` + 8 `mcon` tiles, de-duplicated
  across `m1`/`met1`/`metal1` aliases). All five expected boxes touch only
  top-cell `m1`/`mcon` paint (confirmed by raw-GDS flattening: no child-cell
  `m1`/`mcon` geometry exists in the affected region). This rules out the
  hierarchy-interaction design (`0b457771`) and the child-paint hypotheses.
- `DerivedLayerResolver.expand` shows `allm1` includes `mcon` (contact-residue
  stacking via `*m1`), so both met1.2 sets are identical here.
- `check()` never passes `paint_tiles` to `check_spacing`, and
  `_touching_ok_paint_diagnostics` does not exist — the dispatch is genuinely
  dormant.

## Why the hypothesis was rejected

A faithful edge-trigger prototype (`drcTile`/`areaCheck` model: trigger on
set1↔setR edges, search `dist` into the setR side with BOTHCORNERS corner
extension, clip set2 tiles) produced **93–137 error boxes versus the cached
five** under every mask variant tried (mask = {space}, mask = set2 types,
mask = both). The five expected boxes are not the full set of such clips:
the remaining suppression in Magic comes from the interaction between
`areaCheck`'s Euclidean radial-corner exclusion (`drcRadialClear`),
`drcDerivedBorder` contact-cut borders, and `DRCInteractionCheck`'s
clip/erasebox handling, none of which is pinned by the cached observation
alone (the five boxes are a post-clipping sample, not a raw dump).

## RED preserved

Focused check (run before any product work, product untouched):

    PYTHONPATH=packages/pijl-silicon/src PDK_ROOT=/opt/pdks \
      $XDG_CACHE_HOME/drcvenv/bin/python -m pytest \
      packages/pijl-silicon/tests/test_drc.py::test_cached_sky130_met1_2_bothcorners_focused -x -q

Result: 1 failed in 1.31s — pijl reports 0 `met1.2` boxes; Magic's five are
`[1680,4335,1895,4440]`, `[1755,4335,1895,4440]`, `[1680,4505,1695,4580]`,
`[1695,4505,1755,4580]`, `[1680,4475,1755,4505]` (first pijl box
`[1680,4335,1895,4440]` in the bothcorners variant). `met1.6` remains exact.
No Magic was launched; no PDK file was edited; no stage/parity/sign-off claim.
