# sky130 half_adder/v1 e657 upper-layer boundary access checkpoint

**EVIDENCE-ONLY design checkpoint; no convergence, DRC/LVS, parity, stage,
score, freeze or sign-off claim.**  Target is explicitly **sky130
half_adder/v1**, not GF180 half_adder/v2 or the stopped GF180 ripple series.
Base: main `d4cfa74832e91470a94f3f0bdcb134596aa9b5f7`; committed access
experiment: `2d7be50cd0` on `role/silicon-route/e657`.

Current exact production ledger on sky130 is physical overuse
`72,28,16,24,28,16,16,16,16,16,16,8` and resource overuse zero except
iterations 2/3 (1/2).  At iteration 12 there are four duplicate pair reports
of the same distinct-net conflict: signal a met1 `(0,6320)-(140,10720)` vs
VPWR met1 `(0,10740)-(1520,11020)`.  `tests/test_route.py -m 'not slow'`
remains 61 passed/25 deselected/0 failed (21.13 s).  The first source-track
access implementation moved VPWR access onto met2/met3 but did not reduce
this exact residual.

## One source-faithful next approach

For the real sky130 half_adder/v1 boundary-pin LEF rectangles, permit an
upper-layer pin terminal to remain on met2/met3 instead of forcing a met1
horizontal branch to the same x=0 boundary.  The candidate must already be a
legal track-aligned point within an actual source rectangle; no off-grid
geometry, net/pin-name exception, terminal deletion, obstacle relaxation or
checker suppression is allowed.  Keep the existing met1 access as a candidate
and let A* choose the upper-layer access only when its complete path is legal.
The unchanged complete-set `validate_candidates`, distinct-net spacing gate,
finite positive area compliance and connectivity checker must approve the
whole result.

Success evidence is a numeric iteration ledger ending in zero physical and
resource overuse and a strict complete-set final gate, with every terminal
reached and zero regressions in existing routes/tests.  If no legal upper-layer
access path exists, preserve the exact residual and report EVIDENCE-ONLY NOT
READY; do not bypass the gate or continue a cost/present-factor sweep.
Existing tests and frozen sky130 placed DEF/state remain untouched.
