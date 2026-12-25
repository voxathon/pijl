# sky130 `met1.2`: explicit MCON residue-edge checkpoint

Status: source investigation checkpoint; product candidate not yet written. No
readiness, parity, stage, convergence, freeze or sign-off claim. The pre-product
design is commit `ca21ffe687` (parent `50c1115c64`).

## Source facts that govern the approach

Magic 8.3.717 source under `/home/agent/magic` was read only:

- `drc/DRCtech.c:drcMaskSpacing` builds the `touching_ok` FORWARD and REVERSE
  rules from each pair `i,j`: `i` is in `set1`, `j` is in `~set1 & ~set2`.
  `drcc_edgeplane` is the plane of that `i,j` pair. `drcDerivedFlags(i,...)`
  sets `DRC_DERIVED_EDGE` when the residue of contact `i` on that plane is in
  `set1`. For MCON on metal1 this makes its FORWARD and REVERSE edge cookies
  derived-edge checks; there are no non-derived edge cookies for the MCON tile.
- `drc/DRCbasic.c:drcTile` traverses each *maximal tile* and its left/bottom
  boundaries. It skips same-type edges. `drcDerivedBorder` adds the contact
  border to a corner search only when the actual initial tile is a contact;
  the routine is not a request to replace a contact tile by its expanded image.
- `drc/DRCbasic.c:areaCheck` calls `drcDerivedBorder`, adjusts both rectangular
  and radial corner clips, and emits the clipped target/TT_SPACE intersection.
- `database/DBpaint.c:DBPaintPlane0` uses `CANMERGE_X`/`CANMERGE_Y`; maximal
  tile geometry therefore matters independently of source paint coverage.

Consequently the explicit image must contribute the MCON tile's own outer
edges, while existing M1 residue edges remain available on the same metal1
plane. Only maximal geometry, never two masks for one physical type, can
decide which outer edges are contact/M1 boundaries.

## Exact source and cached geometry facts

The current `spacing_paint_tiles('allm1,*obsm1', 'allm1,*obsm1,m1fill')`
returns MCON `[1525,4505,1695,4675]`. The already computed source-derived
`contact_plane_images()` value `mcon/m1` is `[1495,4445,1725,4735]`. The latter
is Magic's wiring surround image, not the MCON database tile. This distinction
is now explicit: the new direction is to retain the MCON tile and expose its
contact-to-residue edge interpretation, not to enlarge the database tile by 60
nm. The cache-only image-substitution diagnostic confirms that substitution
would also erase the existing M1 edges at x=1465/1755 in the affected region,
so it is not a faithful source-tile reconstruction.

The prior stitched maximal-plane rejection at `d84529aece` remains preserved.
No maximal-paint/TT_SPACE replay is reused as the product approach.

## Preserved focused control

Command, from `packages/pijl-silicon`:

    PYTHONDONTWRITEBYTECODE=1 PDK_ROOT=/opt/pdks PYTHONPATH=src \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
    uv run --no-project --with pytest --with numpy \
      pytest -q tests/test_drc.py -k cached_sky130_met1_2

Result: `1 failed, 148 deselected in 1.27s`. Current met1.2 is `[]` against the
cached exact five; met1.6 remains exactly five. No product or test file has
changed. No independent Magic was launched.

## Next coherent implementation boundary

In the owned shared source-binding layer, represent contact/source tile
identity alongside its plane residue only at touching-ok maximal-edge
construction. Emit the contact edge's own derived-border semantics without
painting the expanded image over M1. Replay all FORWARD and REVERSE maximal
edges with BOTHCORNERS/radial clipping and exact Magic box conventions. If this
cannot yield the cached five without other-rule changes, stop with the exact
counterexamples rather than tuning boxes.
