# sky130 inverter/v2 source-identity disposition

**Disposition: EVIDENCE-ONLY BLOCKER; no product correction validated.**

On exact main `0b6c959f1dae400edc796d0002646e89fafc25f2`, a fresh
`inverter/v2/sky130.json`, placement/route seed 0 run reproduced GDS SHA256
`d882c31e765b4383279c607e8e8672405005f318e08eadd255ad1daa5286d814`.
`extract_routed_rc` failed closed with:

```
physical pin inverter/3/VGND:met1:0: placed LEF rectangle is not fully present in routed GDS or its exact LI/mcon/met1-PIN source composite
```

The installed sky130 `inv_1` LEF abstracts VGND/VPWR as met1 rectangles.  Its
GDS instead contains LI rails, MCON cuts, and met1 PIN text/contact pads; the
source PIN text centre is not the abstract rail centre.  Consequently the
reported coincident `(1150,2720,m1)` route and physical-pin vertices are the
same abstract LEF access, while Magic's representative need not identify an
abstract LEF centre as an independent physical vertex.

## Rejected correction

WIP `7025bc0d70` was reverted, not validated.  It selected a different legal
LEF route track and moved the top-level supply label to the abstract rail
centre.  The unchanged pijl extractor then passed, but the resulting GDS
`aee0f4ce235da7f6f03613819bfd527b12408859f41ce17c45c97dd5ebb9243a`
manufactured met1 drawing over the source LI abstraction and relocated a PIN
witness without a source-geometry justification.  That is not an acceptable
route correction.  Three focused candidate controls were run and failed
(3 failed, 69 deselected); none was retained or weakened.

This branch's final route implementation and `test_route.py` are byte-identical
to exact main `0b6c959f1d`.  The earlier independent route disposition
`evidence/route/SKY130_VGND_SOURCE_GEOMETRY_EVIDENCE.md` records the source
polygons and independent Magic evidence, and explicitly prohibits adding met1
or weakening coverage.  The remaining boundary is a fail-closed extraction
source-composite/identity issue, not a demonstrated disconnected route.

## Reproduction

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks`, place the v2 design at
seed 0 using `place(pdk, design, seed=0)`, serialize with `place.defout.text`,
parse through `pijl_silicon.io.def`, and call `route_file(..., seed=0,
gds_output=...)`.  Hash the output and call
`extract_routed_rc(result, gds_output, pdk)`.  The exact baseline produces the
hash and error above.  No Magic run, PDK edit, extraction/oracle/tolerance
change, or DRC/LVS/parity/stage claim is made by this disposition.
