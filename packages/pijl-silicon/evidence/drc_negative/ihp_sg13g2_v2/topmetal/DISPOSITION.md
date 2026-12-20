# IHP SG13G2 v2 TopMetal disposition

Bound starting main: `ffb17b098b43ca0d694aa17530810f3ebec3287f`; append-only
parent: `ihp-sg13g2-v2-metal3-5-fill` at `dabf3400ae`.

Four new source rules are admitted as deterministic standalone controls. No
predecessor GDS, generator, manifest, test, or immutable evidence is changed.

* `TM1.a`: TopMetal1 126/0 `[0,0,1000,5000]`; each tool reports exactly one
  TM1.a at `[1000,0,1640,5000]`.
* `TM1.b`: legal 2000-by-5000 nm TopMetal1 rectangles at x=0 and x=3000;
  each tool reports exactly two TM1.b edge boxes at `[3000,0,3640,5000]`
  and `[1360,0,2000,5000]`.
* `TM2.a`: TopMetal2 134/0 `[0,0,1000,5000]`; each tool reports exactly one
  TM2.a at `[1000,0,2000,5000]`.
* `TM2.b`: legal 2000-by-5000 nm TopMetal2 rectangles at x=0 and x=3000;
  each tool reports exactly two TM2.b edge boxes at `[3000,0,4000,5000]`
  and `[1000,0,2000,5000]`.

There are no additional Magic or pijl rule classes. GDS and immutable log
SHA-256 values are bound in the new manifest/evidence. Fresh verification ran
installed Magic sequentially in slot 2, `drc(full)`, read-only PDK_ROOT=/opt/pdks,
with the inherited 300-second child timeout. Cached verification reruns pijl
only and reuses geometry-bound Magic observations.

## Rejected pre-finalization via probes

No via GDS or rejected Magic log is admitted. Earlier uncommitted candidates
failed exact acceptance and were discarded before this TopMetal checkpoint:

* M1.c/M2.c/M3.c/M4.c missing-lower-metal geometries produced multiple M*.d,
  enclosure, and derived rule classes in one or both tools.
* 180-by-190 nm Via1--Via4 geometries produced M*.d metal-area extras (and
  pijl derived-width classes on Via2--Via4), so no single via-width violation
  could be isolated. Larger legal enclosures would be required for a retry.
* Two 190 nm Via1--Via4 rectangles at a 200 nm gap produced one pijl derived
  spacing report but no Magic report, even with common metal enclosures.

No stage, parity, freeze, score, or PROCTOR SIGN-OFF claim is made.
