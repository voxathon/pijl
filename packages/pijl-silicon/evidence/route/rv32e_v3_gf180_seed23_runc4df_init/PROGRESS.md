# RV32E v3 bounded route investigation — in-progress checkpoint

Base: `0a532bc6a78e32b9fa6639e83ef0b5e77b1e86aa`; signed placement
`placed.def` SHA256 `320d39e995f646bb7f9e71f4ec6b5567caabd876db7a5509e0bfc7caecec6bad`.
No route iteration has completed; this is not a route or convergence result.

The current grouped active-list supply-short validator took 146.402015519 s in
route/2018's ledger.  Restoring the packed rectangle-tree implementation took
99.791504336 s (`phases-spatial.jsonl`), so that alone is insufficient.
A phase-local breakdown (`breakdown.jsonl` / `breakdown.stdout`) isolated
94,572 rail construction to 147.790136537 s and the exact tree pair predicate
to 3.950867400 s under cProfile.  The hotspot is the repeated `next(...)` layer
lookup in `reject_supply_shorts`, not the short predicate.

The working source correction uses a direct integer-layer-name mapping and the
packed tree while retaining the exact strict overlap and original pair ordering.
`test_supply_short_sweep_exactly_matches_pairwise_specification` and
`test_supply_short_sweep_large_disjoint_case_returns` passed (2/2, 0.48 s) before
the direct mapping; both are rerun in the next step.  A full supply-filtered run
also exposed an inherited unrelated assertion expecting only signal nets in a
route that now explicitly includes VDD/VSS; this is recorded, not weakened.

After the direct layer-name mapping, both exact focused controls pass again
(2/2, 1.00 s).  The combined profile command hit the external 120 s tool
boundary during initialization; its output reaches only
`supply-short-rejection-start`, so it is an incomplete run and no new timing is
claimed from it.  The next independent run and bounded forced-negotiation
attempt remain outstanding.  No routed DEF, LVS result, DRC result, zero
physical count, or zero resource count exists yet.
