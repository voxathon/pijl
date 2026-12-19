# sky130 inverter/v2 seed23 — fresh Magic pin-order triage (in progress)

Base: main `104cf46686f31bc228d99421ce1d11a436b6b81e`. No product, test,
oracle, guard, fixture, design or PDK changes. Magic slot 1, sequential use.

## Checkpoint: exact reproduction and first fresh extraction attempt

From `packages/pijl-silicon`:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy \
  python -m pijl_silicon.cli route designs/inverter/v2/sky130.json \
  --pdk sky130 --seed 0 --def evidence/route/SKY130_INVERTER_DFF0/fresh/routed.def \
  --json evidence/route/SKY130_INVERTER_DFF0/fresh/routed.json \
  --gds evidence/route/SKY130_INVERTER_DFF0/fresh/routed.gds
```

Generated `fresh/routed.gds` is 4,195,806 bytes, SHA256
`76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b`, exactly
reproducing current main. The unchanged `layout_verification.execute_magic`
was called for family `sky130`, top `inverter`, this absolute GDS path, and
`fresh/magic` as workspace. Raw `drc.log`, `extract.log`, `inverter.ext`, the
child `.ext` and parsed `magic-result.json` are retained.

The DRC phase completed (returncode 0, explicit marker), `drc(fast)` count 10,
as in preserved route/8296 evidence; this is not strict full DRC. Extraction
completed Magic with `ORACLE_EXTRACT_END`, but `top_magic_extract.spice` was
not emitted: this checkpoint passed a relative workspace to the unchanged
helper, whose `ext2spice -o` path is resolved under Magic's workspace cwd.
The helper reports `extraction.valid=false`, `explicit_write=false`, and
`extracted_subcircuit=false`. No netgen comparison or pin-order conclusion was
made from this incomplete checkpoint. A corrected absolute-workspace rerun
and strict full DRC remain bounded next actions; the frozen oracle is not edited.

**NOT READY.**

## Wake1104 checkpoint: exact current GDS fresh extraction completed

`fresh/magic2/top_magic_extract.spice` SHA256
`ae514cd719f696b38b56bbf110cf87ef870e3cc866390c7215a43f546780ca0c` is
byte-identical to preserved route/670d baseline and route/8296 extraction.
`.subckt inverter A Y VGND VPWR VNB VPB` and `.ext` ports `VPB VGND VPWR A Y VNB`
reproduced. Unchanged `layout_verification.compare_netlists` using
`netgen-lvs` and `fresh/inverter.reference.spice` returns
`valid=false`, `pin_mismatch_reported=true`,
`circuits_match_uniquely=true`, `netlists_match_uniquely=true`,
`lvs_done=true`; `fresh/netgen/comp.out` SHA256
`5563b8ee059701a610cad10a95309da5c809ada5814695888d5f6ce4ba86c6da` and five
top pin mismatches. Therefore actual fresh GDS text order does NOT fix strict
LVS. No product fix is justified; product/tests remain main byte-identical.
Restored focused non-slow route: **58 passed, 25 deselected in 20.20s**.

Secondary actual seed23 artifact: `seed23/routed.gds` SHA256
`75947659b7267cf3c9540e7435251b0802bb5af353d480aaed83d90cf3402b19`
(4,195,806 bytes), not historical c1243e23. Its fresh extracted SPICE and
netgen comp.out are byte-identical to the seed0 strict-LVS result above;
seed23 fast DRC=5. Thus it shares the same unresolved top pin-table mismatch,
not a separate text-order failure.

DRC diagnostic discrepancy: my `fresh/full-drc-result.json` and raw
`fresh/full-drc2/magic.raw.log` show valid strict `drc(full)` count **15**
(5 met1.2, 1 nwell.4, 2 LU.3, 2 LU.2, 5 met1.6), not historical full=0. Raw
preserved 8296 `full1/magic.raw.log` itself shows its relative GDS path could
not be opened and `ORACLE_REASON_TOTAL 0` preceded `drc check` output ordering;
this preserved full=0 control is therefore suspect, not silently accepted.
This triage does not repair geometry, edit oracle, or make any DRC-clean claim.

## Fresh extraction raw verification (Wake1108 final)

- seed0 fresh `fresh/magic2/top_magic_extract.spice` and seed23 fresh
  `seed23/magic/top_magic_extract.spice` are BOTH byte-identical (SHA256
  `ae514cd719f696b38b56bbf110cf87ef870e3cc866390c7215a43f546780ca0c`) to
  preserved route/670d baseline and route/8296 extraction. Both `extract.log`
  files have SHA256 `96c207a563911b82278f6219b193a329f83f75aad5b9ce1ca3637fc00f107b63`
  and contain `exttospice finished.` plus the explicit end marker.
- Unchanged `layout_verification.compare_netlists` (`netgen-lvs`, installed
  sky130A setup, `fresh/inverter.reference.spice` copied byte-for-byte from
  route/670d baseline) produced `fresh/netgen/comp.out` and
  `seed23/netgen/comp.out` with SHA256
  `5563b8ee059701a610cad10a95309da5c809ada5814695888d5f6ce4ba86c6da`,
  identical to route/670d baseline and route/8296. Raw fields:
  `valid=false`, `pin_mismatch_reported=true`,
  `pin_lists_equivalent_reported=false`, `circuits_match_uniquely=true`,
  `netlists_match_uniquely=true`, `lvs_done=true`, and five top-level
  `** Mismatch **` rows for every pin except `A`.
- Direct check of the frozen reference wrapper:
  child declaration `.subckt sky130_fd_sc_hd__inv_1 A VGND VNB VPB VPWR Y`;
  reference wrapper instance `XU1 A Y VGND VNB VPB VPWR sky130_fd_sc_hd__inv_1`
  binds positionally to those child ports as child A=top A, child VGND=top Y,
  child VNB=top VGND, child VPB=top VNB, child VPWR=top VPB, child Y=top VPWR.
  Fresh Magic extraction instead binds each child terminal to the same-named
  top terminal: `Xsky130_fd_sc_hd__inv_1_0 VPB VNB VGND VPWR A Y`. Thus all
  five mismatched rows are explained by the reference wrapper's positional
  instance binding versus its own child declaration, NOT by GDS text order or
  fresh Magic port publication. This is reported as a reference-control
  observation only; no reference, comparator, oracle, guard, or fixture was
  edited, and no control result is claimed as acceptance evidence.
- My strict raw Magic DRC (both `fresh/full-drc-result.json` via unchanged
  `compare_cell_drc.magic` and a separate absolute-path invocation in
  `fresh/full-drc2/magic.raw.log`) is valid and reports `drc_count=15`: five
  met1.2, one nwell.4, two LU.3, two LU.2, five met1.6. Fast DRC reports 10
  (seed0) and 5 (seed23). Historical route/8296 full1/full2 raw logs are not a
  clean control: their printed command used a relative GDS path, Magic could
  not open it, and the zero total precedes/ignores the failed read. This is
  preserved as RED; no DRC-clean claim is made.
- Secondary seed23 slow test triage: `tests/test_gds.py::test_sky130_seed23_terminal_identity_preserves_distinct_magic_representatives`
  fails only on the historical GDS hash assertion at line 714
  (`c1243e23...` vs current `75947659...`); the generated current GDS itself
  fresh-extracts to the identical SPICE and identical strict netgen comp.out
  as seed0, so it shares the same unresolved reference-wrapper pin binding and
  is not a separate route/export regression. Test not weakened or edited.
- Restored product/tests are byte-identical to main `104cf46686...`; focused
  non-slow route control rerun: **58 passed, 25 deselected in 20.33s**. No
  product fix is retained because fresh extraction does not change top port
  publication or strict validity. All launched Magic/netgen processes have
  terminated; Magic slot 1 is released.

**EVIDENCE-ONLY NOT READY.** Do not bless the historical guard or historical
GDS hash; root cause is in the frozen reference wrapper's positional instance
binding and historical full-DRC control, outside route product scope.
