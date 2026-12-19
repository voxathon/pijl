# sky130 inverter/v2 seed0 pin-order investigation

Current base: main `1453862c6318ca5705ddcf0172c9e7c2116588e3`; route/8296 final evidence `80e92ec164e56414f64a4e9a4d3ffc24b0ced63f`.

The exact route command reproduced GDS SHA256 `76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b`:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy python -m pijl_silicon.cli route designs/inverter/v2/sky130.json --pdk sky130 --seed 0 --def evidence/route/SKY130_INVERTER_670D/baseline/routed.def --json evidence/route/SKY130_INVERTER_670D/baseline/routed.json --gds evidence/route/SKY130_INVERTER_670D/baseline/routed.gds
```

GDS text order is `A Y VGND VPWR VNB VPB`; installed LEF/CDL order is `A VGND VNB VPB VPWR Y`. This explains all five strict netgen top-pin mismatch rows without changing connectivity. Work in progress: source-backed single-macro GDS text ordering and regression, followed by a fresh Magic extraction by an authorized slot owner. No Magic run was launched here; no LVS/readiness/stage claim.
