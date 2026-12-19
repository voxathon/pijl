# IHP nand2/v2 seed23 canonical connected-area disposition — NOT READY

## Scope and product restoration

Bounded assignment on `role/silicon-route/5509`, with Magic slot 2.  The final
product source is restored byte-identically to the pre-experiment checkpoint
`ed391c1816`; no product/test changes are included.  The only delta is this
new evidence directory.  No DRC/LVS-clean or stage claim is made.

## Reproduced numeric baseline

From `packages/pijl-silicon`, the real flow is
`place(pdk, design, seed=23, iterations=0).def_document()`, then
`route(document, pdk, seed=23)`, then `write_routed_gds`.  The design is
`designs/nand2/v2/ihp-sg13g2.json` and `PDK_ROOT=/opt/pdks`.

The generated baseline is exactly
`d650a4794aaaa93082a35890d57de486592b49c23c61ff936849969117d6c897`,
matching route/00fe and route/45c6.  Its file is preserved as
`baseline.gds`.

Command (installed Magic, read-only PDK, scratch evidence directory):

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
uv run --no-project --with numpy python oracle/layout_verification.py \
  ihp-sg13g2 --gds evidence/route/IHP_NAND2_SEED23_5509/baseline.gds \
  --cell nand2 --evidence-dir evidence/route/IHP_NAND2_SEED23_5509/baseline \
  --json evidence/route/IHP_NAND2_SEED23_5509/baseline-layout-verification.json \
  --no-negative-control
```

This completed in approximately 206 seconds, with
`drc_style=drc(fast)`, `drc_count=4`, `drc_clean=false`.  All four are Metal1
minimum area `< 0.09um^2 (M1.d)`; there are no other violations in this run.
The exact Magic internal boxes are:

* `(67,608,125,609)`
* `(67,568,76,608)`
* `(67,567,125,568)`
* `(80,560,112,567)`

An independent installed-Magic `drc(full)` run on the same GDS reported two
message groups and exactly four boxes (`COUNT 2`, message `Metal1 minimum
area < 3600 (M1.d)`), with the same four internal boxes.  The full raw log is
in `baseline-full/drc.log`.

## Baseline component ledger

For DEF units 2000 DBU/um and Metal1 width 160 DBU, the exact LEF minimum area
is 360000 DBU2.  The two deficient connected components remain:

* `__port/nand2/2/0`: isolated M1 via enclosure
  `(800,16160,1120,16960)`, area 256000 DBU2.
* `__port/nand2/1/0`: wire `(800,5600,1120,6040)` and touching via landing
  `(670,5670,1250,6090)`.  Their union area is 391000 DBU2, yet Magic reports
  the physical connected-area deficiency.  A bounding-box fill is not a
  source-faithful repair.

The child-cell control `sg13g2_nand2_1` was already established by route/45c6
as strict Magic DRC=0 and netgen valid=true.  This run intentionally used the
historical top-level `nand2` oracle.  Its `self_match` returned valid=false;
that no-reference comparison is a failed/invalid control, not evidence that
LVS fails after a repair.  The prior valid top-level reference result remains
in route/00fe's preserved evidence.

## Canonical-source experiment and precise blocker

The only tested product delta was a partial, unvalidated representation:
`RoutedNet.shapes`, emitting explicit DEF `+ NEW <layer> (x y) RECT (...)` on
a net, plus inclusion in `_path_geometry` (and therefore `net_gds_boxes` and
GDS output).  This was intended to make added connected-area metal canonical
in DEF/GDS rather than detached GDS-only fill.

No general minimum-area candidate was emitted or validated.  In particular,
canonical RC still consumes exactly the original centreline wire boxes and
via landings/cuts.  Added rectangles leave its `unused` rectangle multiset
nonempty, causing `RcExtractionError` rather than silently dropping geometry.
A correct implementation must also attach each explicit rectangle to a real
same-net connected component and account for union area/perimeter (not add
an independent overlapping box's full capacitance), preserve terminal/LVS
identity, and test no new spacing/width violations.  None of those were
established here.  The partial source delta and the exploratory RC edit were
therefore discarded before commit, not hidden in an artifact.

Do not replay detached cover `88d8653b…` or treat an added GDS-only boundary
as a solution.  Historical baseline/candidate hashes and all RED evidence
remain unchanged.

## Final status and cleanup

**NOT READY.**  No candidate GDS hash, after-DRC count, after-LVS count, or
clean result is claimed.  No focused test suite was run against the discarded
partial implementation.  Magic/netgen child processes were terminated and
Magic slot 2 is released at exit.  Product and tests are restored; the exact
remaining blocker is canonical RC's exact rectangle partition plus the need
for a validated connected-component minimum-area geometry policy.
