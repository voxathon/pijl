# IHP SG13G2 v2 TopMetal-fill disposition

Bound starting main: `ffb17b098b43ca0d694aa17530810f3ebec3287f`; append-only
parent: `ihp-sg13g2-v2-topmetal` at `6043e5b8b1`.

Six new source rules are admitted without modifying any predecessor artifact.
For both TopMetal1 fill 126/22 and TopMetal2 fill 134/22:

* width: fill `[0,0,4000,10000]`, one exact violation box
  `[4000,0,5000,10000]` under TM1Fil.a or TM2Fil.a;
* fill-to-fill spacing: legal 6000-by-10000 nm fill rectangles at x=0 and
  x=8000, one exact violation box `[8000,0,9000,10000]` under .b;
* fill-to-metal spacing: the first fill rectangle and a legal
  2000-by-10000 nm metal rectangle at x=8000, one exact violation box
  `[8000,0,9000,10000]` under .c (metal uses datatype 0).

Fresh Magic and fresh pijl report only the intended source rule with exact
integer-nm boxes and no extras in all six fixtures. Every GDS and immutable
log is SHA-256-bound. Fresh Magic ran sequentially in assigned slot 2 using
`drc(full)`, read-only PDK_ROOT=/opt/pdks, and the inherited 300-second child
timeout. Cached verification reruns pijl only against geometry-bound evidence.

No stage, parity, freeze, score, or PROCTOR SIGN-OFF claim is made.
