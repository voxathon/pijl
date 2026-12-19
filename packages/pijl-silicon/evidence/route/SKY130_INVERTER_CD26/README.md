# sky130 inverter/v2 seed0 — bounded NOT-READY disposition

Base: main `b648b2b494` (the integrated-A* main `99ab1be886` changes the
candidate hash independently; see the audit note below).  The original exact
artifact is SHA256
`e2008dbc69a55e964905cbc7e7600a5c21fa0ae0ca17e103dc5285c41a4e013a`.
Strict Magic returned 0 and completed with **10 findings**: five route-region
`met1.2` findings plus LU.2 x2, LU.3 x2, nwell.4 x1.  The latter five are
identical to the untouched `sky130_fd_sc_hd__inv_1` frozen per-cell evidence;
they were not normalized away.

Candidate commit `93a46bad76` tried an exact same-net/same-layer disjoint
rectangle cover at GDS serialization.  It preserved occupied area and passed
6/7 focused route/GDS tests, but the seventh test failed because the
route-owned canonical-GDS verification wrapper did not preserve producer
rectangle winding/order for unchanged RC via-landing matching.  More
importantly, strict Magic on candidate GDS
`3be5f71895326f1d21c4b2ad4aa9313a66177aca7092e87f70a85c567afff106`
still reported the **same five met1.2 findings** at the same coordinates.
Thus the attempted cover is NOT READY and its product/test changes were
reverted after the experiment.  No claim that the five LU/nwell findings were
repaired is made.

## Exact commands

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks`,
`PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=src:oracle`, and
`uv run --no-project --with numpy python`:

1. Parse `designs/inverter/v2/sky130.json`, run
   `place(pdk, design, seed=0)`, DEF round-trip, then
   `route_file(..., seed=0, gds_output=<out>)`.
2. `compare_cell_drc.magic(Path('/opt/pdks'), 'sky130', 'inverter',
   <fresh-work>, gds=<out>)`.
3. `layout_verification.execute_magic` followed by `compare_netlists`.

Focused tests on candidate `93a46bad76` were:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
uv run --no-project --with numpy --with pytest python -m pytest -q \
-p no:cacheprovider tests/test_route.py -k 'gds and not slow' --tb=short
# 1 failed, 6 passed, 78 deselected
```

## LVS characterization (not a clean-LVS claim)

The first after-candidate netgen invocation incorrectly compared the routed
three-cell wrapper with an installed leaf-cell reference.  Its raw invalid
record is retained in `after/summary.json`.  The corrected scratch reference
contains only the installed `sky130_fd_sc_hd__inv_1` subcircuit and the
source-faithful wrapper `inverter(A,Y,VGND,VPWR,VNB,VPB)`.  The raw netgen log
in `after/lvs_corrected/comp.out` says `Netlists match uniquely` for both
child and top and `Result: Circuits match uniquely`.  The helper still returns
`valid=false`, `lvs_done=false`, and `pin_lists_equivalent_reported=false`
because this older netgen ends with a logging-procedure error and does not
emit the expected terminal sequence.  This is recorded exactly, not relabeled
as accepted clean LVS.

## Integrated-A* hash guard

The audit reports that current main `99ab1be886` independently regenerates
SHA256 `76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b`
rather than historical `e2008dbc...`.  That source-faithful A* change needs a
new candidate evidence series and guard reconciliation by its owner; this
failed cover must not be used to replace the historical expectation.

Reproducible GDS, Magic control, extracted SPICE, and the complete installed
cell-library reference are deliberately excluded from the commit.  Raw JSON,
netgen stdout/comparison log, and the corrected scratch reference are kept.
No oracle, fixture, design, DRC rule/test, RUN-LOG, or parked-series bytes were
edited.  Magic worker slot 2 is released with this NOT-READY handoff.
