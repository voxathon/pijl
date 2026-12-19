# IHP nand2/v2 seed23 connected-cover disposition — NOT READY

Base/evidence lineage: `dfed5976031426eae7d638c08816c8fd75c06873` (published
from main `f916939e0b90c3259c13358d79797045a41a5736`). Diagnostic product WIP:
`145aa3b4cd` (not publishable). Final product/tests are restored to the base;
this increment adds only this directory.

Command (from `packages/pijl-silicon`, `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`):

```
place(pdk, nand2/v2/ihp-sg13g2.json, seed=23, iterations=0)
route(placed_def, pdk, seed=23)
write_routed_gds(...)
python oracle/layout_verification.py ihp-sg13g2 --gds <GDS> --cell nand2 \
  --evidence-dir <evidence> --json <json> --no-negative-control
```

## Exact measurements

* Restored baseline GDS SHA256:
  `d650a4794aaaa93082a35890d57de486592b49c23c61ff936849969117d6c897`.
  Strict Magic `drc_count=4`, all `M1.d`; netgen positive LVS true, 5/5 nets.
* Final interval-cover candidate GDS SHA256:
  `88d8653b9a781fb6020afcbf918965bc1f2ea2123f75cb1d6251194e8d29500e`.
  It emitted three same-net, source-touching Metal1 rectangles:
  `(815,16905,1105,17686)`, `(7535,10990,7825,11440)`, and
  `(815,4701,1105,5685)` (the committed implementation used exact interval
  endpoints; the candidate is preserved by the GDS hash and raw JSON).
  Strict Magic **worsened to 15** findings: two `M1.a`, eight `M1.b`, and
  five `M1.d`; netgen positive LVS did not establish a unique match.
* `extract_routed_rc(...)` raised
  `RcExtractionError: routed GDS rectangles do not match RouteResult`.
  Therefore no RC-attribution-preservation claim is made.
* Earlier isolated manual 290x300 nm cover diagnostics had Magic zero, but
  were not accepted as a general legal/RC-preserving implementation.

The complete before/after oracle JSON is preserved byte-for-byte beside this
ledger. No frozen oracle/fixture/design, parked GF180 ripple4 series, or other
role-owned product was changed. Magic slot 1 is released. Do not publish WIP
`145aa3b4cd`; a successor needs a new connected-polygon model that preserves
both Magic connectivity/spacing and canonical RC source attribution.
