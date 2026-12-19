# sky130 inverter/v2 seed0 — current-main bounded reproduction

Base main: `5b090660d84f76a1fb7dedd373dbfb9b0bcdef92`.
This checkpoint is **EVIDENCE-ONLY NOT READY**; product, tests, oracle,
fixtures, designs and PDK are unchanged. No stage, DRC/LVS-clean or sign-off
claim is made.

## Exact commands and fresh result

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`:

```
uv run --no-project --with numpy python -m pijl_silicon.cli route \
  designs/inverter/v2/sky130.json --pdk sky130 --seed 0 \
  --def evidence/route/SKY130_INVERTER_0CC5/fresh/routed.def \
  --json evidence/route/SKY130_INVERTER_0CC5/fresh/routed.json \
  --gds evidence/route/SKY130_INVERTER_0CC5/fresh/routed.gds
```

The generated GDS SHA256 is
`76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b`,
byte-identical to the integrated route/dff0 artifact. The routed DEF SHA256 is
`e3edeb38d6748d63d034a9aa9246044075870de0a6d927e535f979a4a428c5b0`.
Exact absolute-path oracle calls are recorded in `fresh/reproduction.json`:
`layout_verification.execute_magic`, `compare_cell_drc.magic(..., gds=...)`,
then `layout_verification.compare_netlists` with `/usr/bin/netgen-lvs`.
Magic raw logs and the frozen checked-in reference SPICE are retained.

Fresh fast DRC/extraction: 10 rectangles (5 `met1.2`, 5 `met1.6`), extraction
`valid=true`. Fresh full DRC: Magic completed and loaded `inverter`,
`valid=true`, but `drc_count=15`, reason total 8: 5 `met1.2`, 5 `met1.6`,
2 `LU.2`, 2 `LU.3`, 1 `nwell.4`. Exact boxes are in
`fresh/full-drc/result.json`; no zero from an unopened relative GDS is used.
Fresh extraction SHA256 is
`ae514cd791e29d09ae719533c2be3c5b605f99f02225279c9ab87f586ea1c8ed`.
Strict netgen completed with `LVS Done.` and unique circuit/netlist matches,
but **valid=false**, five top-pin mismatch rows; `comp.out` SHA256 is
`5563b8ee713407db9352059e90324033ec1194ac073ad82a79c5652a393fa5`.

The extracted hierarchy binds XU1 as `(a y VPWR VGND vpb vnb)` while the
frozen child declaration is `(A Y VGND VNW VNB VPWR)`. The frozen wrapper
positionally calls XU1 `(A Y VPWR VGND VNW VNB)`. Five top-level pin rows
mismatch despite unique device/netlist matching; this is an IO/reference-wrapper
caller issue, not a GDS text-order defect and not route-owned. Required owner:
silicon-io/reference-wrapper generation, with silicon-oracle validating the
unchanged frozen fixture. Do not edit the signed-off fixture to conceal this.

## Retained candidate test disposition

Exact current-main focused command:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
uv run --no-project --with numpy --with pytest python -m pytest -q \
  -p no:cacheprovider \
  tests/test_drc_sky130.py::test_sky130_routed_inverter_b0f67561_candidate_red_geometry \
  --tb=short
```

Result: **1 failed in 6.94s**, current `76c3da...` versus retained historical
`e2008dbc...`. The retained candidate is not a clean golden: its own test
preserves five inherited DRC findings, and prior evidence preserves strict
full-DRC RED. Current generation is source-faithful to the reviewed
layer-transition lower-bound A* change; it is not blessed merely because its
hash differs. The smallest stale-expectation owner is silicon-drc-sky130
(`tests/test_drc_sky130.py`), with independent different-role review before
any append-only/new-generation expectation. No test or hash is edited here.

## Smallest route-owned physical finding

The five `met1.6` findings and five `met1.2` residues are route geometry,
unlike the five inherited LU/nwell findings. The route-owned minimum-area
issue is local to short LI/mcon/met1 terminal access: e.g. an isolated mcon
met1 pad is 290 x 230 nm = 0.0667 um², below the 0.083 um² rule. A legal
connected continuation must be checked against existing route clearances and
full Magic DRC; no one-off coordinate patch, area-rule relaxation, or hash
re-anchoring is justified. This checkpoint does not yet implement or claim
that correction.
