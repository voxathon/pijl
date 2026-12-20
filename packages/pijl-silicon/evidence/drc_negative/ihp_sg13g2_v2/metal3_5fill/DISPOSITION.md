# IHP SG13G2 v2 Metal3--Metal5 fill disposition

Bound starting main: `ffb17b098b43ca0d694aa17530810f3ebec3287f`; append-only
parent batch: `ihp-sg13g2-v2-fill-spacing` at `502c44dbea`.

This successor adds eight deterministic controls without regenerating or
editing any predecessor, including all v1, v2, m1b, metal2_4, or fillspacing
artifacts. No shared DRC, product, PDK, oracle, score, SKIPPED.md, RUN-LOG.md,
or protected file is changed.

## Exact accepted observations

All geometries use the same deterministic rectangle patterns as fillspacing,
on the named layer. Width uses a 1000 nm long rectangle with 800 nm short side;
fresh Magic and pijl each report exactly one source MFil.a1 violation at
`[800,0,1000,2000]`. Fill-to-fill uses legal 1000 nm squares at x=0 and x=1300;
each tool reports exactly one MFil.b at `[1300,0,1420,1000]`. Fill-to-metal
uses the same fill square and a legal 1000-by-1700 nm metal rectangle at
x=1300; each tool reports exactly one MFil.c at `[1300,0,1420,1000]`.

| Fixture | Layer pair | pijl translated rule |
|---|---|---|
| M3FIL_A1_WIDTH | MET3FILL 30/22 | MFil.a1#3 |
| M3FIL_B_SPACING | two MET3FILL | MFil.b#3 |
| M3FIL_C_SPACING | MET3FILL and MET3 30/0 | MFil.c#3 |
| M4FIL_A1_WIDTH | MET4FILL 50/22 | MFil.a1#4 |
| M4FIL_B_SPACING | two MET4FILL | MFil.b#4 |
| M4FIL_C_SPACING | MET4FILL and MET4 50/0 | MFil.c#4 |
| M5FIL_A1_WIDTH | MET5FILL 67/22 | MFil.a1#5 |
| M5FIL_B_SPACING | two MET5FILL | MFil.b#5 |

Every fixture has only its intended Magic source class and only its intended
translated pijl class, with no extras. Manifest SHA-256 binds every GDS;
`evidence.json` binds every immutable Magic log. Fresh verification ran one
Magic process at a time in assigned slot 2 with `drc(full)`, 300-second child
timeout, and read-only PDK_ROOT=/opt/pdks. Cached verification reruns pijl only
and reuses those geometry-bound observations.

The manifest statements are new layer-qualified coverage: repeated Magic
MFil.a1/MFil.b/MFil.c names become pijl `#3`, `#4`, or `#5` according to layer.
M5 fill-to-metal MFil.c#5 remains uncovered in this batch. No stage, parity,
freeze, score, or PROCTOR SIGN-OFF claim is made.
