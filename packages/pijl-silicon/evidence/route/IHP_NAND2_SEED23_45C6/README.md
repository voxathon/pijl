# IHP nand2/v2 seed23 minimal-cover investigation — checkpoint

## Bounded assignment and preserved evidence

Base: `1453862c6318ca5705ddcf0172c9e7c2116588e3` plus evidence-only
publications.  Historical route/00fe disposition is
`33d168661c8030d35469c358a886502a843f43586`; its baseline
`d650a4794aaaa93082a35890d57de486592b49c23c61ff936849969117d6c897` and rejected
connected-cover `88d8653b9a781fb6020afcbf918965bc1f2ea2123f75cb1d6251194e8d29500e`
remain unchanged and are not replayed here.

## Reproduction and exact invariant

Command (run from `packages/pijl-silicon`):

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
  uv run --no-project --with numpy python <bounded diagnostic>
```

The diagnostic performs `place(pdk, design, seed=23, iterations=0).def_document()`,
`route(document, pdk, seed=23)`, then `write_routed_gds`.  Reproduction times
were 0.56 s placement and 1.01 s route.  The generated GDS is byte-identical
to the prior baseline: `d650a4794aaaa93082a35890d57de486592b49c23c61ff936849969117d6c897`.
Historical strict Magic reports exactly four M1.d findings.

For DEF units 2000 DBU/um, Metal1 width 160 DBU and AREA 0.09 um2, the exact
area threshold is 360000 DBU2.  The deficient physical connected components are:

* `__port/nand2/2/0`: isolated M1 via enclosure
  `(800,16160,1120,16960)`, 256000 DBU2.  Its tight x/y cover (not replayed)
  must be at least 360000 DBU2 and source-connected to the enclosure.
* `__port/nand2/1/0`: wire `(670,5600,1250,5760)` plus touching via landing
  `(670,5670,1250,6090)` has union area 391000 DBU2, but Magic identifies the
  same deficiency.  A **bounding rectangle is not the physical component**;
  growing only that bounding box is therefore not a valid general invariant.
  Its tight diagnostic cover is x=670..1250, y=5600..6090, union area
  621500 DBU2 (290 x 300 nm).

The new bounded candidate under test grows individual canonical source
wire/via rectangles on closed intervals (area endpoint and anchored/centred
extents only), checks all foreign-net spacing, then emits those attributed
rectangles through the canonical GDS/RC path.  It does not use per-DBU
enumeration, detached fill, DRC finding suppression, or PDK/name geometry
special cases.  The implementation remains a `/tmp`-style sandbox diagnostic;
product and tests have not been modified.

Status at this checkpoint: **NOT READY**.  Strict Magic, netgen and canonical
RC on the candidate remain to be run; if the interval candidate is not clean
end-to-end, the final disposition will preserve this invariant as evidence
only.

## Final bounded result — NOT READY

No candidate GDS was exported: current `net_gds_boxes` consumes only source
points/vias, so the diagnostic growth was not emitted (the reported candidate
hash remained the baseline `d650a479…`).  More importantly, adding the
rectangle would violate canonical RC's exact source wire/landing/cut partition.
The proposed growth was therefore rejected before Magic/netgen; no invalid
artifact is being presented as validated.

The exact baseline was run with:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
uv run --no-project --with numpy python oracle/layout_verification.py \
  ihp-sg13g2 --gds <baseline.gds> --cell sg13g2_nand2_1 \
  --evidence-dir <baseline-oracle> --json <baseline-oracle.json> \
  --no-negative-control
```

This cell-only control (not the historical top-level `nand2` oracle) returned
strict `drc_count=0`, Magic extraction valid, netgen unique circuit/netlist
match, equivalent cell pin lists and LVS Done (`valid=true`).  It establishes
that the installed child cell and tool chain are healthy; it does **not**
change or contradict the historical top-level generated-layout result of four
M1.d violations and top-level LVS true.  The earlier attempted nonexistent
fixture path failed before launching Magic and is not a validation result.

Product and tests were never modified in this assignment.  The general
connected-cover candidate `88d8653b…` was not replayed.  Magic slot 1 is
released.  Exact blocker: current route export/RC has no source-faithful
representation for the required connected minimum-area growth; a product
change requires a new canonical-geometry representation and fresh end-to-end
validation, not another fill patch.
