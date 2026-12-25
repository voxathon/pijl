# IHP SG13G2 v2 fill-spacing disposition

Bound starting main: `ffb17b098b43ca0d694aa17530810f3ebec3287f`.

This new append-only successor adds four deterministic standalone controls.
It does not regenerate or edit any v1/v2 predecessor, including the accepted
M2.a v1 rejection, M1.b, or metal2_4. No shared DRC, product, PDK, oracle,
score, SKIPPED.md, RUN-LOG.md, or protected file is changed.

## Accepted geometry and exact observations

* `IHP_AFIL_C_POLY_SPACING_V2_FILLSPACING`: DIFFFILL 1/22 `[0,0,1000,1000]`
  and POLY 5/0 `[2000,0,3000,1000]`, a 1000 nm gap against the 1100 nm rule.
  Fresh Magic and fresh pijl each report exactly one AFil.c at
  `[2000,0,2100,1000]`, with no extra rule class.
* `IHP_GFIL_D_POLY_SPACING_V2_FILLSPACING`: POLYFILL 5/22 `[0,0,1000,1000]`
  and POLY 5/0 `[2000,0,3000,1000]`. Fresh Magic and pijl each report exactly
  one GFil.d at `[2000,0,2100,1000]`, with no extra rule class.
* `IHP_M2FIL_A1_WIDTH_V2_FILLSPACING`: MET2FILL 10/22 `[0,0,800,2000]`.
  Magic reports MFil.a1 and pijl its translated repeated-statement name
  MFil.a1#2, each exactly once at `[800,0,1000,2000]`, with no extras.
* `IHP_M2FIL_B_SPACING_V2_FILLSPACING`: legal MET2FILL rectangles
  `[0,0,1000,1000]` and `[1300,0,2300,1000]`. Magic MFil.b and pijl MFil.b#2
  each occur exactly once at `[1300,0,1420,1000]`, with no extras.

AFil.c and GFil.d are two newly covered source rules. MFil.a1 and MFil.b have
base-layer v2 controls, but these fixtures newly cover the translated Metal2
`#2` statements, not the already covered Metal1 statements. Each committed GDS
is SHA-256-bound in its own manifest. Immutable logs are bound by SHA-256 in
`evidence.json`; cached verification reruns pijl only. Fresh verification used
installed Magic sequentially under Magic slot 2, PDK_ROOT=/opt/pdks read-only,
`drc(full)`, and the inherited 300-second per-child timeout.

## Rejected probe geometry

An uncommitted AFil.d probe with DIFFFILL `[0,0,1000,1000]` and DNWELL
`[1900,0,3900,1000]` produced no Magic or pijl violation. An uncommitted PWB.c
probe with PWELLBLK `[0,0,1000,1000]` and NWELL `[1500,0,3500,1000]` produced
one pijl PWB.c box but two Magic PWB.c edge boxes (`[880,0,1000,1000]` and
`[1500,0,1620,1000]`). Both failed exact acceptance and are not admitted.

No stage, parity, freeze, score, or PROCTOR SIGN-OFF claim is made.
