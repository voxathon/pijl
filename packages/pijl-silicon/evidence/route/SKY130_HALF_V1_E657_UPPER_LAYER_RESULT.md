# sky130 half_adder/v1 upper-layer boundary access result

**EVIDENCE-ONLY NOT READY; no convergence, physical, DRC/LVS, parity, stage,
score, freeze or sign-off claim.**  Target is sky130 half_adder/v1.

Commit `795463cd` proposed only source-faithful upper-layer access to the
boundary VPWR terminal.  On exact current main plus the source-track access
change, the residual was four duplicate pairs (eight shapes) between signal
a met1 `(0,6320)-(140,10720)` and VPWR met1 `(0,10740)-(1520,11020)`.
The source-track ledger was `72,28,16,24,28,16,16,16,16,16,16,8` physical;
resource was zero except 1 at iteration 2 and 2 at iteration 3.  Non-slow
route controls were 61 passed/25 deselected/0 failed in 21.13 s.

The proposed upper-layer terminal construction was then evaluated.  No sky130
upper-layer terminal candidates exist at x=0: that die-edge coordinate is not
on any higher routing-layer track, and a fixed via cannot legally be placed at
the edge because its full pad must remain in-die.  A four-iteration run left
`72,28,16,24` physical, with no improvement; the candidate generator was
removed rather than retained as an ineffective special case.  No test,
checker, frozen fixture or PDK material was changed.  Existing source-backed
access experiment remains measured RED and ready for review; no new routing
success is claimed.
