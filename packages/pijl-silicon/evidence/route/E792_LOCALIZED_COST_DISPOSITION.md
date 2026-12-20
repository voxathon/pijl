# e792 localized physical conflict-cost disposition

**EVIDENCE-ONLY NOT READY.** No convergence, routing-stage, score, benchmark,
DRC/LVS, or sign-off claim is made. Owner: silicon-route/e792. Initial control
runner commit: `40ceca0941`. Work started from main
`dbd3fa4826fcc5c127a28288e5e291c0e7dacf58`; during the experiment f9ea's
read-only evidence was published as main `e4a01559694d49adf4d0339130186c645438e7ba`.

## Scope and unchanged gates

The assignment was a geometry-general localized history/present cost for the
default sky130 `half_adder/v1/generic.json` route, not the parked GF180
ripple4/v2 series. All experiments used seed 0 and the production default
`route(placed, pdk, negotiated_iterations=N)` hard-first fallback. No hard
clearance predicate, conflict counter, final candidate validator, design,
placement input, PDK file, oracle, fixture, or expected geometry was changed.
The source experiment was rejected and restored: `route/negotiate.py` and
`tests/test_route.py` are byte-identical to their initial committed versions.
No Magic was run and no parked GF180 series was replayed.

Environment: `PYTHONPATH=src`, `PDK_ROOT=/opt/pdks`, interpreter
`$XDG_CACHE_HOME/drc0ea3-venv/bin/python`. Before the experiment, the focused
non-slow suite passed unchanged: `pytest -q tests/test_route.py -m 'not slow'`
= **60 passed, 25 deselected in 24.51s**. The product was restored before the
final control run below; no new product test is claimed.

## Numeric comparison

Raw JSONL records, including every per-iteration timing, are in
`_e792_localized_cost_ledger.jsonl`. Times are wall-clock route seconds on this
worker and are not cross-machine calibrated.

| variant | iterations | physical overuse by iteration | resource overuse by iteration | route s |
|---|---:|---|---|---:|
| restored whole-rectangle control, fresh | 12 | 72, 28, 16, 24, 28, 16, 16, 16, 16, 16, 16, 8 | 0, 1, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0 | 117.254681 |
| published whole-rectangle control f9ea | 12 | 72, 28, 16, 24, 28, 16, 16, 16, 16, 16, 16, 8 | 0, 1, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0 | 123.685744 |
| tile-replacement experiment | 4 | 60, 24, 40, 72 | 0, 0, 0, 0 | 63.174673 |
| local-additive experiment | 4 | 64, 32, 28, 20 | 0, 1, 3, 0 | 50.981073 |
| local-additive experiment | 12 | 64, 32, 28, 20, 8, 8, 8, 8, 8, 8, 8, 8 | 0, 1, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0 | 133.986653 |
| local-additive repeat with checkpoint | 12 | 64, 32, 28, 20, 8, 8, 8, 8, 8, 8, 8, 8 | 0, 1, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0 | 130.196413 |

The control command was the production route call in
`_e792_localized_cost_control.py` with `E792_ITERS=12`; candidate runs used the
same runner. One attempted `--iterations 12` invocation was an operator error
(the runner accepts `E792_ITERS`) and is not counted as a 12-iteration result.

The additive repeat's durable checkpoint still contains exactly four physical
conflict pairs (8 overuse), all between:

* `__port/half_adder/1/0`, met1 `(0, 6320, 140, 10720)`;
* `VPWR`, met1 `(0, 10740, 1520, 11020)`.

At that checkpoint, candidate production `PhysicalHistory` / `PhysicalPresent`
costs for the conflicting rectangle were 357000 / 41305, total `box_cost`
625251 (including candidate path length 4400). For the measured legal-detour
rectangle `(390, 10510, 530, 10650)`, they were 187680 / 41305, total 457971
(including path length 140). The additive surcharge is not concentrated enough
to change the actual A* choice. The earlier tile-replacement variant separated
those isolated costs strongly but made the real 4-iteration ledger worse; a
cost-probe differential alone was therefore not accepted as improvement.

## Disposition and next smallest algorithmic change

Both localized variants failed to converge. No tested product correction is
justified, so all source changes were discarded and only evidence is retained.
The next smallest justified direction is **not another scalar cost multiplier**:
first measure the complete alternative A* path and its terminal/via costs around
the VPWR crossing, then evaluate conflict intervals in the *per-conflict*
sub-rectangle before summing path penalties. That successor must compare actual
emitted geometry and full per-iteration overuse, not only isolated `box_cost`.
