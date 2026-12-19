# sky130 inverter/v2 seed0 — evidence-only NOT READY

Base and product/test state: current main
`1453862c6318ca5705ddcf0172c9e7c2116588e3`.  Product and tests are
byte-identical to that main.  In particular, `route/grid.py` is byte-identical
to reviewed `99ab1be886` (file SHA256
`4a012b9c06724af0f578f25b7aa577d92a4dd1a79e0e8c8ed13f2ba3a7aac3d8`).
No guard, expected hash, design, oracle, fixture, PDK, or other-owner file was
edited.  This is not a Stage-3, LVS-clean, readiness, or sign-off claim.

## Exact current result

The unchanged source generates `inverter.current.gds` with SHA256
`76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b`
(4,195,806 bytes).  `current-summary.json` records all routed points/vias,
metrics, independent-oracle results and raw log references.  The GDS is kept
so the result is reproducible without relying on an unrecorded temporary file.

Two fresh-workspace executions of `compare_cell_drc.magic(..., gds=...)` using
`/usr/local/bin/magic -dnull -noconsole`, the installed sky130A magicrc,
`drc style drc(full)`, `drc check`, `drc catchup`, and explicit completion
markers both returned `valid=true`, `returncode=0`, loaded cell `inverter`,
and **`drc_count=0`**.  See `full1/`, `full2/`, and the two `magic.raw.log`
files.  This is strict full Magic evidence for this exact current GDS, not a
claim that the historical artifact is clean.

The separate `layout_verification.execute_magic` fast-DRC/extraction run is
also preserved without filtering.  Its fast DRC reports ten rectangles (five
`met1.2`, five `met1.6`); extraction completed validly.  The difference between
the full and fast DRC modes is retained as raw evidence and has not been hidden
or converted into a clean-LVS claim.

`compare_netlists` completed netgen-lvs with `LVS Done.` and unique circuit and
netlist matches.  Nevertheless the top-level pin table in `lvs/comp.out` has
five `**Mismatch**` rows, so the established strict predicate remains
**`valid=false`, `pin_mismatch_reported=true`**.  No clean-LVS claim is made.
The reference SPICE is retained byte-for-byte in `lvs/`.

## Upstream differential (not a GDS cover)

A clean archive of historical `b648b2b494` source reproduced the historical
GDS SHA256
`e2008dbc69a55e964905cbc7e7600a5c21fa0ae0ca17e103dc5285c41a4e013a` and the
already-preserved strict full Magic DRC=10: five route-region `met1.2` plus the
five inherited LU/nwell findings.  Current and historical output-net geometry
is identical.  Input-net routing differs only at the LI/mcon/met1 transition:

| field | historical | current |
|---|---:|---:|
| met1 horizontal end / via x (database units) | 1380 | 460 |
| met1 horizontal rectangle x1 (nm) | 760 | 300 |
| LI/mcon via enclosure x0 (nm) | 605 | 145 |
| met1 via enclosure x0 (nm) | 545 | 85 |

The y coordinate remains 7820 database units and the remaining input-net LI
path is unchanged.  Thus the reviewed layer-transition lower-bound A* change
selects an equal-Manhattan-cost via 460 nm earlier, changing path and via
geometry before GDS serialization.  The old output-net `met1.2` residues are
still present in the current fast-DRC result, so the full-DRC=0 observation is
reported exactly without asserting that those old residues were geometrically
repaired.  No post-serialization cover was implemented or retained.

## Reproduction and bounded disposition

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks` and `PYTHONPATH=src`
(plus `:oracle` for oracle helpers), the focused non-slow route command was:

```
uv run --no-project --with numpy --with pytest python -m pytest -q \
  -p no:cacheprovider tests/test_route.py -k 'not slow' --tb=short
```

Result after adding only this evidence: **58 passed, 25 deselected in 22.42s**.
The same command on `tests/test_drc_sky130.py` gives **1 failed, 14 passed in
39.20s**.  The sole failure remains
`test_sky130_routed_inverter_b0f67561_candidate_red_geometry`: current
`76c3da...` versus unchanged historical `e2008dbc...`.

**EVIDENCE-ONLY NOT READY.**  The historical guard was deliberately neither
updated nor weakened.  Any stale-guard disposition requires independent
review by a different role, using these semantic Magic/LVS results and the
preserved historical evidence.  No further product correction is claimed.
