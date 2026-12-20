# IHP SG13G2 v2 metal2_4 disposition

Bound starting main: `4cbb322576775be6514f421d2d3ff772522c7b6c`.

This new append-only successor adds four isolated fixtures for four previously
uncovered source rules. It does not regenerate or edit the 22-fixture v2 batch,
the M1.b batch, any v1 artifact, shared DRC code, PDK files, or oracle files.

## Inventory and geometry

The installed translated IHP deck contains 222 supported rule statements. The
historical six v1 controls are NW.a, NW.b, Gat.a, Gat.b, M1.a, and M2.a; prior
v2 covers 21 distinct source rules (22 base fixtures plus M1.b). This batch adds
**M5.b, M2.b, M3.b, and M4.b**, giving 31 distinct covered source rules across
v1 and v2 (27 total fixtures).

* `IHP_M5_B_SPACING_V2_METAL2_4`: two 1000 x 1000 nm MET5 67/0 rectangles,
  100 nm gap. Magic and pijl: M5.b only, boxes `[890,0,1000,1000]` and
  `[1100,0,1210,1000]`; no extras.
* `IHP_M2_B_SPACING_V2_METAL2_4`: same legal geometry on MET2 10/0. Magic and
  pijl: M2.b only, the same two boxes; no extras.
* `IHP_M3_B_SPACING_V2_METAL2_4`: same legal geometry on MET3 30/0. Magic and
  pijl: M3.b only, the same two boxes; no extras.
* `IHP_M4_B_SPACING_V2_METAL2_4`: same legal geometry on MET4 50/0. Magic and
  pijl: M4.b only, the same two boxes; no extras.

The spacing controls intentionally expect Magic's two same-rule edge records,
as in the established M1.b control. The verifier compares the complete sorted
integer-nm box multisets and rejects any additional rule class. This is not a
one-rectangle assertion.

## Immutable evidence and geometry-only resolution

`evidence.json` and `logs/*.magic.log` record fresh installed Magic runs using
`PDK_ROOT=/opt/pdks` read-only, `drc(full)`, one sequential bounded worker,
and a 300-second per-child timeout. Cached verification reruns pijl and checks
committed log SHA-256 values; it never overwrites Magic observations. Running
with `--fresh` explicitly refreshes observations in the same bounded mode.

An initial uncommitted M2.a width candidate was rejected because v1 already
covers M2.a; it was removed before commit and replaced by M5.b. The four
committed geometries each passed fresh Magic and pijl independently, with
identical boxes and no extras. The verifier's initial one-record and nested-box
typing assumptions were corrected to the established edge-record semantics
before acceptance; no check was weakened to accommodate a mismatch.

No stage, parity, freeze, score, or PROCTOR SIGN-OFF claim is made.
