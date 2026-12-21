# sky130 `met1.2`: hierarchical interaction provenance design

Status: sole-owner pre-product design on main `9da641250a241119c2b2327313b54e0ba9169e45`; EVIDENCE-ONLY, NOT READY. No stage, parity, convergence, freeze, benchmark, readiness or sign-off claim. This is not another REVERSE, tile/cookie, target-filter, or radial-distance prototype.

## Cause and genuinely different hypothesis

All retained failed prototypes consume `flatten_gds(...)` and then synthesize one flat physical-type/TT_SPACE plane. Installed Magic does not simply check that representation at a hierarchical boundary. `DRCsubcell.c:DRCInteractionCheck` calls `DRCFindInteractions`, copies interacting child paint through `drcSubCopyFunc`/its temporary paint tables, and invokes `DRCBasicCheck` separately inside and outside interaction areas. Non-interacting child errors are copied up. Thus a flattened same-plane occupancy model can lose the source paint/residue state that exists when parent routing approaches child-cell MCON, even if its final rectangles are geometrically equivalent.

The sole hypothesis is that the five retained findings are hierarchical parent/child interaction diagnostics whose exact clipped boxes depend on Magic's interaction-copy path, not on another flat maximal-tile or cookie variation. The cached GDS contains an `inverter` top and `sky130_fd_sc_hd__inv_1`; the affected central MCON/routing region is a concrete candidate for that distinction.

## Exact accept/reject controls

First make a cache-only, read-only provenance inventory of the raw GDS hierarchy (no Magic): identify the owning cell, transform, datatype, and rectangles for every M1/MCON shape having positive overlap with the expanded affected region `[1400,4200,1950,4800]` nm. If the five locations do not straddle parent/child interaction geometry, reject this hypothesis without editing product.

Only if that gate passes, replay the installed `DRCInteractionCheck` copy/check ownership boundaries using the existing cached source binding. Do not retune tile construction, FORWARD/REVERSE logic, BOTHCORNERS, radial distances, or cached coordinates. Accept a product correction only if the unchanged focused control emits exactly these five boxes, in order, with no extras:

```
[1680,4335,1895,4440] [1755,4335,1895,4440]
[1680,4505,1695,4580] [1695,4505,1755,4580]
[1680,4475,1755,4505]
```

The unchanged `met1.6` control must remain its exact five. New generic hierarchy tests, if justified, must independently pin interacting-child versus non-interacting-child ownership and clipping. Run the focused control twice and the complete non-slow owned DRC tests with no unrelated new failure or lost deselection. Any missing/extra box, absence of hierarchical provenance, or unrelated regression closes the approach: restore owned product/tests byte-identically and commit only exact negative evidence.

## Untouched tests and protected material

`test_cached_sky130_met1_2_bothcorners_focused`, its expected boxes, `met1.6` assertion, source fixture, cached Magic observation, all per-PDK rules/tests, oracle, designs, scores, SKIPPED and RUN-LOG remain untouched. No independent Magic is launched; no PDK or protected file is edited. No GF180 `inv_1` `output_slew` diagnosis or reproduction is performed.

Starting SHA256: `engine.py=a5346a08e54a04f0c5c405fca8ecab8ceee187bb47eca46348d69ed270d99994`, `derived.py=a98b276278bc83ff9db27d39faf4161575dfb02a511c009a0741163c446f163e`, `test_drc.py=02670583add37a9e01127afabb8514e2faf945d50118f8ec3e11c83acd2cc4e4`.
