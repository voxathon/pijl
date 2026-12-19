# sky130 inverter/v2 seed0 physical pin-order investigation — NOT READY

Base main: `15ebda0278a5cccdd3cf696b0e1cc7b0f8dd4646`. Product and tests are
restored byte-identically to main. This evidence-only handoff makes no Magic,
LVS-clean, stage, or sign-off claim. No Magic process was launched.

## Exact reproduction and source facts

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks` and `PYTHONPATH=src`:

```
uv run --no-project --with numpy python -m pijl_silicon.cli route \
  designs/inverter/v2/sky130.json --pdk sky130 --seed 0 \
  --def evidence/route/SKY130_INVERTER_670D/baseline/routed.def \
  --json evidence/route/SKY130_INVERTER_670D/baseline/routed.json \
  --gds evidence/route/SKY130_INVERTER_670D/baseline/routed.gds
```

This reproduced route/8296's exact GDS SHA256
`76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b`
(4,195,806 bytes). `baseline/pin-order.json` records the labels/positions.

The six GDS texts are `A`, `Y`, `VGND`, `VPWR`, `VNB`, `VPB`; the installed
sky130 LEF/CDL macro pin order is `A`, `VGND`, `VNB`, `VPB`, `VPWR`, `Y`.
The preserved Magic `.ext` port records are `VPB`, `VGND`, `VPWR`, `A`, `Y`,
`VNB`, and the preserved reference/extracted wrapper declarations BOTH say
`.subckt inverter A Y VGND VPWR VNB VPB`; nevertheless `baseline/comp.out`
reports five top-level `**Mismatch**` rows while circuits/netlists match
uniquely and child pin lists are equivalent. Thus the mismatch is not explained
by wrapper declaration order: netgen's top-level pin-table pairing remains
unresolved (its internal pairing/order cannot be changed by reordering only the
GDS texts in an evidence-only control).

## Controls and why no product change is retained

A source-candidate GDS text reorder to the installed macro order (`e06f152a72`)
left the extracted `.ext` and `.spice` port order and the strict mismatch
unchanged; the exact baseline GDS SHA `76c3da...` was reproduced again
(`after/routed.gds`) because the candidate ordering did not reflect Magic's
actual port publication. A single-change control on the preserved Magic
extraction (`after/`) changed only the wrapper declaration to
`.subckt inverter A VGND VNB VPB VPWR Y` (keeping the child instance bindings
unchanged); netgen still reported `valid=false`, `pin_mismatch_reported=true`,
`lvs_done=true`, unique circuit/netlist match, and a different five-row pin
mismatch (`after/comp.out`, `after/lvs.json`). A first control that also
reordered child positional bindings was rejected as unfaithful and its raw
output is preserved in `reorder-check/` (only `netgen.log` and result JSON;
it is not acceptance evidence).

The candidate product/test change was reverted; `src/pijl_silicon/route/gds.py`
and `tests/test_route.py` are byte-identical to main. Restored non-slow control:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest \
python -m pytest -q -p no:cacheprovider tests/test_route.py -k 'not slow' --tb=short
```

Result: **58 passed, 25 deselected in 22.51s**.

## Remaining blocker / next bounded action

Top-level pin-table mismatch is not a source-faithful GDS text-order bug
demonstrable without a fresh Magic extraction (which this assignment forbids).
An authorized fresh route → GDS → Magic extraction → netgen comparison is
required to determine whether the new GDS port publication/order fixes the
strict pin table; do not weaken the comparator or bless the guard.
**NOT READY.**
