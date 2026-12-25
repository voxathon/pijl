# sky130 `met1.2`: individual-area replay checkpoint

Status: EVIDENCE-ONLY NOT READY; no product candidate and no different-role
audit. Design: `342af0896d`. This checkpoint preserves intermediate source
facts, not a passing implementation.

## Cache-only measurements

- Installed source binding on the cached routed inverter produces
  `mcon=[1525,4505,1695,4675]`.
- m1 residue around it is `[1465,4505,1525,4675]`,
  `[1465,4475,1755,4505]`, `[1465,4675,1755,4705]`, with separate below/wiring
  tiles. This confirms zero added MCON border.
- An isolated scratch replay is not a passing result. Its first empty result was
  traced to scratch space-tiling errors. After fixing those, it produced many
  raw forward candidates but no exact five-box result; no product file has been
  changed.
- Existing `test_drc.py` focused control has not yet been rerun in this
  instance: the local Python environment initially lacked pytest. Product RED
  remains untouched; do not infer a changed count from this note.

## Additional exact source fact

`DRCbasic.c:drcDerivedBorder` is required for the observed 90 nm endpoint. For
MCON, the contact border is 60 nm and its m1 residue is legal in the other set.
`drcRadialClear` compares `(sqx*bden+bnum)^2+(sqy*bden+bnum)^2` against
`(sdist*bden+bnum)^2`; this is not plain raw-tile spacing. The continuing
implementation must carry `DRC_DERIVED_EDGE/TARGET` per individual cookie and
apply this correction before clipped error generation.

No Magic process was launched. No PDK, protected fixture, other test, GF180
artifact, score or sign-off was changed. No readiness, stage, parity,
convergence or freeze claim is made.
