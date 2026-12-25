# f073 bounded exact two-net escape/topology disposition

**EVIDENCE-ONLY NOT READY.** Actual product/test parent is current main
`92c7be5cf0a919ee910d6dbc205847580618442b`; design/raw checkpoint is
`9ea2cac4b5`, and first bounded search checkpoint is `0b052a20a3`. No default
production call site was added. No Magic/netgen-lvs, convergence, Stage-3,
parity, freeze, score or sign-off claim is made. Historical evidence was not
modified.

## Fresh default control

Before product edits, on exact main `92c7be5cf0`, with `PDK_ROOT=/opt/pdks`,
`PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1`, one BLAS/OpenMP thread, and
`PROBE_ITERS=2`, the unchanged `_wake1323_f9ea_probe.py` produced FAIL,
elapsed **22.482041871s**, route **22.447536324s**. Iteration 1 was **24
physical overuse / 12 conflict pairs / resource 0 / 16.052s**; iteration 2 was
**8 / 4 / 0 / 22.447s**. Raw files are `_f073_current_default_raw.jsonl`,
`.stdout`, and empty `.stderr`; JSONL SHA256 is
`baaf160b08fe7e3cc6fd2988f0bd0230a7fcc21d1adf9f8bad3b2b8d8d489541`.

## New bounded exact topology search

The isolated `route/escape.py` enumerates vertical-first met1 boundary escapes,
real vertical-track fixed-via landings, retained-tree attachments, both net
orders, and exact A* attachment paths. Every complete state retains all nets
and is scored with emitted wire/via geometry. Only zero-physical/resource
states are sent to the unchanged `validate_candidates` complete static,
physical, via and connectivity gate.

Narrow run: **24 complete candidates / 48 route_two calls / 4.701508331s**;
best remained baseline **4 pairs / 8 overuse / resource 0**, strict attempts
**0**, clean **0**. Wide/final run: **96 candidates / 192 route_two calls /
4.900663359s**; best retained baseline **4 / 8 / 0**, strict attempts **0**,
clean **0**. The best enumerated alternate was **19 / 38 / 3**, worse than
baseline. Raw narrow/wide/final JSONL SHA256 values respectively are
`5dd4fb0e9f44d33ac32e5f2497fcd14cb9644a0a3599aba7bc5ad0af73994ce3`,
`3eb356754bd344fd72bb127abfc61fdfb1e40c6f9561b301b09fd96b7c77353f`, and
`50a06da365197635d5486e289d46bdb666b6271d2a989c42f0b063d1a165996f`.

## Exact current blocker

The necessary-first-step enumeration is stronger than another residual-cost
search. Frozen `a=(met1,0,10580)` and `VPWR=(met1,0,10880)` are 300 DBU apart.
For every one of the **9** ordered legal in-die nonzero first-step direction
pairs (`+x`, `+y`, `-y`), the production emitted-geometry predicate gives
**1 directed pair / 2 overuse**. `all_conflict=true` in the final raw ledger.
The additive `_f073_first_step_monotonicity.py` then extends both segments over
legal distances through the in-die span for all 9 direction pairs: every
combination remains conflicting; all 9 `all_conflict` fields are true. Raw
SHA256 is
`e15b5010d221246d741bf6726f3640a1a62a2617a802194fd5aa0b783ef7b5be`.

Thus no later inter-net ordering, vertical-first landing, via layer or retained
joint can remove the unavoidable first-segment conflict under the current
frozen DEF terminal geometry. A direct fixed via at either x=0 port is already
outside die. This is an exact terminal-geometry blocker, not a convergent
routing candidate and not permission to move pins or weaken DRC.

## Tests and disposition

Focused first-step/default-noninterference controls: **2 passed, 90 deselected,
0.33s**. Full command
`uv run --no-project --with numpy --with scipy --with pytest python -m pytest -q -p no:cacheprovider -m 'not slow' tests/test_route.py --tb=short`
with the environment above: **67 passed, 25 deselected, 21.02s**, RC0.
`git diff --check` passed. No currently routing design or historical RED was
changed. The solver remains an explicitly called bounded diagnostic with tests;
there is no production activation and no TESTED READY claim.
