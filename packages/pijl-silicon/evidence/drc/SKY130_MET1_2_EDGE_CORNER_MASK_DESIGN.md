# sky130 `met1.2`: paint-tile edge walk with oktypes / endpoint-corner-mask suppression — design

Status: sole-owner pre-product design on main `fefac5b238`; EVIDENCE-ONLY,
NOT READY. No stage, parity, convergence, freeze, benchmark, readiness or
sign-off claim. No Magic is launched; only the immutable cached observation
under `evidence/route/SKY130_INVERTER_0CC5/fresh/` is used. This is not a
replay of the rejected hierarchy, paint-tile-gap, cookie, maximal-plane,
sparse-neighbour, or radial prototypes.

## Cause hypothesis (cache-only inventory, this wake)

The transported `spacing_paint_tiles` for both met1.2 selectors contain,
in the affected region, only the m1 residue tiles

```
[1465,4505,1525,4675] [1465,4475,1755,4505] [1465,4675,1755,4705]
[1540,4440,1680,4475] [1540,4300,3680,4440]
```

plus the mcon cut `[1525,4505,1695,4675]`, with `m1`/`met1`/`metal1`
duplicated as synonyms (one DB paint type). Every edge of every cached
expected box derives from these tile edges and the 140 nm limit:

```
[1680,4335,1895,4440] [1755,4335,1895,4440]
[1680,4505,1695,4580] [1695,4505,1755,4580]
[1680,4475,1755,4505]
```

`1895 = 1755+140`, `4335 = 4475-140`, `4580 = 4440+140`, and the boxes are
split exactly at paint-tile boundaries (`x=1695` mcon right edge, `x=1755`
vertical-residue right edge, `y=4505` cut/residue boundary). The canonical
selector union erases all of these internal edges, so `check_spacing`
reports `[]`. The findings are `drcTile` edge searches whose search
rectangles are clipped per target paint tile (`areaCheck`), not pairwise
gaps between merged components.

Why earlier edge prototypes over-generated (93–137 boxes, per
`SKY130_MET1_2_PAINT_TILE_SPACING_RESULT.md`): they searched every
tile edge and extended every corner. Installed `DRCbasic.c` (traced in
`SKY130_MET1_2_DRCSLOW_CONTINUATION_RESULT.md`) instead (a) skips a maximal
edge when `drcc_oktypes` covers both the source tile and its immediate
neighbour, (b) suppresses the ordinary edge search when the immediate-
neighbour mask covers the whole shared segment, and (c) starts a corner
continuation only when the endpoint mask intersects `drcc_corner`
(otherwise the search is narrowed along the source edge, not extended).
The untried distinction is applying (a)–(c) per maximal edge segment
before any search, using the already-transported per-type paint tiles.

## One coherent approach

Implement `_touching_ok_paint_diagnostics` in `drc/engine.py` and wire
`paint_tiles` through the two-selector `touching_ok` spacing branch of
`check()` only (the dispatch already exists; the function does not).
Semantics, from the installed sources already traced:

1. De-duplicate paint names by identical tile sets (synonyms
   `m1`/`met1`/`metal1` are one type). `set1` = paint names of selector 1,
   `set2` = paint names of selector 2, `setR = all paint names - set1 - set2`
   (space/other is implicit: an edge facing uncovered area faces setR).
2. For each maximal tile edge segment (split at every neighbouring tile
   boundary), determine the immediate-neighbour paint name by sampling
   just outside the edge. Skip the segment entirely when the neighbour
   name is in `set1` or `set2` (oktypes covers both sides — same-plane
   paint, including the mcon cut against its m1 residues).
3. Otherwise build the search rectangle: offset `value` outward from the
   edge; extend along the edge by `value` at an endpoint only when the
   diagonal neighbour beyond that endpoint is in setR (endpoint mask
   intersects `drcc_corner`), otherwise keep the edge's own span.
   `touching_ok`: zero-distance (shared edge) segments are exempt.
4. Clip the search rectangle to each target paint tile whose name is in
   `set1 ∪ set2` (target mask `DBPlaneTypes[plane] - set2` for FORWARD,
   symmetrically for REVERSE; both directions are tried, identical
   diagnostics deduplicated). Emit each positive-area intersection,
   sorted and deduplicated exactly as `check_spacing` does today.
5. No coordinate special-casing, no deck/rule change, no change to
   canonical selector geometry, `derived.py`, hierarchy, or the area
   path (`met1.6`). If exactness fails, restore byte-identical and
   commit only this note plus a result note — no batch of variations.

Prototype first in `/tmp` against the transported paint tiles only
(cache-only, no Magic, no product edit), and only productize if the
prototype emits exactly the five boxes in order.

## Success evidence (all required, exact)

- `test_cached_sky130_met1_2_bothcorners_focused` passes: pijl met1.2
  exactly the five boxes above in order, met1.6 exactly its existing
  five, against the immutable cache.
- Full non-slow `tests/test_drc.py` shows no new failure vs. baseline
  (met1.2 currently the sole expected failure); focused test passes
  twice identically.
- Final handoff: exact SHA, commands, counts, retained Magic/pijl
  locations, remaining blocker if any.

## Existing tests that remain untouched

`test_cached_sky130_met1_2_bothcorners_focused` and its expected boxes,
the `met1.6` assertion, all per-PDK rule files and their tests,
`derived.py`, `hierarchy.py`, `magic.py`, `public.py`,
`source_cache.py`, frozen oracle fixtures, designs, scores,
`SKIPPED.md`, `RUN-LOG.md`, and the parked GF180 `inv_1`
`output_slew` investigation. No independent Magic launch.

Starting SHA256 (to be re-verified at commit time):
`engine.py`, `derived.py`, `test_drc.py` as on main `fefac5b238`.
