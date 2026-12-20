# IHP SG13G2 v2 M5 fill disposition

Bound starting main: `ffb17b098b43ca0d694aa17530810f3ebec3287f`; append-only
parent: `ihp-sg13g2-v2-top-metal-fill` at `6ced7e219c`.

The one admitted fixture completes the previously started Metal5-fill
statement set. MET5FILL 67/22 `[0,0,1000,1000]` is 300 nm from legal MET5
67/0 `[1300,0,3000,1000]`. Fresh Magic reports only MFil.c at
`[1300,0,1420,1000]`; fresh pijl reports only the layer-qualified translated
MFil.c#5 at the identical box. GDS and immutable log are SHA-256-bound.
Magic ran sequentially in assigned slot 2 with `drc(full)`, read-only
PDK_ROOT=/opt/pdks, and the inherited 300-second child timeout. Cached
verification reruns pijl only. No predecessor bytes are changed.

## Rejected pre-finalization MiM probes

No MiM GDS or rejected Magic log is admitted:

* MIM.a and MIM.b candidates produced additional Magic MIM.h cap-contact
  classes, violating one-rule isolation.
* MIM.c with a 500 nm Metal5 surround produced 16 Magic MIM.c edge/corner
  boxes versus four pijl boxes, plus Magic MIM.h.
* MIM.f using 1140-by-1000 nm cap produced additional MIM.a and MIM.h; exact
  width 1140 is still below Magic's strict width threshold. No area-only
  candidate was accepted.

No stage, parity, freeze, score, or PROCTOR SIGN-OFF claim is made.
