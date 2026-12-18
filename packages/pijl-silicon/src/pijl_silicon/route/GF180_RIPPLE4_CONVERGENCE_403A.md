# GF180 ripple_adder_4/v2 seed-23 negotiated convergence — route/403a

Evidence only.  No product or test change survived the bounded experiments.
The base is exact main `b3cbbf37a47a00a447abf5cfc73f24169e8512b0`.

## Reproduced control

Run from `packages/pijl-silicon` with `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`,
`PYTHONDONTWRITEBYTECODE=1`, under `timeout 110s`, using
`uv run --no-project --with numpy python -u`.  Load
`designs/ripple_adder_4/v2/gf180mcu.json`, place with `seed=23, iterations=0`,
then call:

```python
route(placed, p, seed=23, negotiated=True, negotiated_force=True,
      negotiated_iterations=2, negotiation_reporter=report)
```

The reporter printed iteration 1 = **934 overuse / 467 conflict pairs** at
1.926 s and iteration 2 = **918 / 459** at 31.294 s, followed by the explicit
`RouteError: negotiated congestion did not converge`.  The script caught the
error and returned RC0.  These supersede neither the historical 954/477 nor
RC124 evidence; those remain historical evidence only.

## Rejected source-faithful probes

Every probe was run against real GF180 placement with the unchanged 110 s
outer bound.  Clearance, via checks, cost formula, and final hard replay were
not weakened.  All experimental source edits were restored to the base.

| Probe | Results | Disposition |
|---|---|---|
| Retain other nets' previous soft routes; rip up only current net | iter1 934/467 at 1.906 s; iter2 840/420 at 38.078 s; separate 3-iteration run 934/467, 840/420, 898/449 at 85.070 s | Rejected: rebound; stale present weights also identified |
| Retained routes with exact present recomputation | iter1 898/449 at 22.765 s; iter2 908/454 at 69.387 s | Rejected: worse |
| Same retained state, exact incremental present updates | iter1 898/449 at 22.399 s; iter2 908/454 at 64.542 s; iter3 timeout | Rejected: no improvement and timeout |
| Online present updates after each net, no retained previous iteration | iter1 898/449 at 23.527 s; iter2 1014/507 at 62.404 s; iter3 timeout | Rejected: worse and timeout |
| Reverse deterministic net order after first iteration | 934/467, 876/438, 776/388, 772/386, 804/402, 804/402, 790/395, 848/424, 820/410 by 99.375 s; iter10 timeout | Rejected: oscillation and timeout despite initial reduction |
| Conflict-pressure-first net ordering | iter1 972/486 at 3.819 s; iter2 986/493 at 47.384 s; iter3 912/456 at 74.737 s; iter4 timeout | Rejected: worse and timeout |
| Alternating even/odd placement-order partitions | iter1 964/482 at 2.614 s; iter2 906/453 at 36.098 s; iter3 990/495 at 71.515 s; iter4 timeout | Rejected: rebound and timeout |

The original two-iteration cProfile run completed in 87.745 s with 90
`route_two` calls.  Its dominant work was exact clearance: 1,396,190
`clear_on_layer` calls (67.273 s cumulative), 1,860,788 `candidates_2d` calls
(30.766 s cumulative), and 19,650,660 dictionary `get` calls (5.503 s).  This
is diagnostic evidence, not a claim that relaxing geometry is acceptable.

## Remaining blocker

Two bounded iterations do not converge.  None of the tested changes is
promoted.  A successor should profile candidate connectivity and exact A*
expansion before making another ordering or congestion-accounting change.
No convergence, DRC/LVS, stage, PDK, tolerance, fixture, or sign-off claim is
made here.
