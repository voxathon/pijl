# Wake1486 — bounded post-rejection initialization design

**Disposition before experiment: EVIDENCE-ONLY NOT READY.** This note precedes
any product-code attempt. It proposes profiling only; it is not an RV32E route,
convergence, physical acceptance, DRC/LVS/parity, benchmark, stage, score,
freeze, or sign-off claim. No `_route_once` or negotiated routing is allowed.

## Measured cause

The exact signed RV32E-v3 GF180 placed DEF is SHA256
`320d39e995f646bb7f9e71f4ec6b5567caabd876db7a5509e0bfc7caecec6bad`.
run2018 isolated the earlier pre-routing timeout to supply-short rejection and
made one narrow source-faithful correction. Its final exact full-DEF run
returned in 151.554867503 s: DEF read 1.106318441 s, layers 0.000534718 s,
macros 0.347513031 s, explicit supplies 3.149560196 s, and rejection
146.402015519 s. The profile stopped there; the subsequent physical graph and
grid-state preparation is unmeasured. Therefore the next actionable cause, if
any, must be identified by continuing that same public initialization sequence
from the rejection return point, not by re-optimizing `supplies.py`.

## One bounded approach

Resume role/silicon-route/2018 exact tip
`9bcf219d7c66a7d8486be50e50023208cde3ef0c`. Add an evidence-only profiler
which verifies the placed/generic/macro/manifest hashes, repeats the measured
public initialization phases, then instruments physical macro geometry, source
access witnesses, physical pin geometry, terminal ownership, blocker and access
construction, top-pin geometry, via models, and graph/grid preparation in their
existing source order. Flush one JSON record per completed phase or bounded
subphase with exact seconds, elapsed time, and structure counts. Run once under
an external 300 s cap. Stop before importing or invoking routing search and
before `_route_once`; a timeout is retained as RED evidence.

Only a newly measured, distinct source-faithful defect can justify a subsequent
product/test correction. Do not alter `supplies.py` merely because its measured
146.40 s remains expensive. Do not weaken geometry, connectivity, errors,
checks, or deterministic ordering.

## Success evidence and preserved tests

Success for this assignment is a bounded, exact per-phase/prefix timing ledger
with exit status and counts, identifying either the dominant remaining phase or
a bounded timeout location. It is not successful routing. Preserve all run2018
and earlier evidence byte-identically. Before finishing, run the non-slow route
suite and retain its exact result; all currently passing designs and checks
must remain unchanged. If no actionable correction is measured, finish with an
evidence-only bounded disposition rather than open-ended exploration.
