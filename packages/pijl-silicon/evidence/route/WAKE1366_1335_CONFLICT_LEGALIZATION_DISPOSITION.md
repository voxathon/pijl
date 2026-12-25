# Wake1366 / 1335 final-conflict legalization: EVIDENCE-ONLY NOT READY

Owner: silicon-route/1335. Base: main `e2039ccc0e` (published route/3a1e).
No READY, convergence, or Stage-3 claim.

## Preserved fresh RED control

The production `route(..., negotiated_iterations=12)` control was run before
editing, seed 0, sky130 `half_adder/v1`, with:

```
cd packages/pijl-silicon
PYTHONDONTWRITEBYTECODE=1 PDK_ROOT=/opt/pdks PROBE_ITERS=12 \
  PROBE_OUT=evidence/route/_wake1362_1335_control.jsonl \
  PROBE_STATE=/tmp/wake1362-state.pkl PYTHONPATH=src \
  uv run --no-project --with numpy python evidence/route/_wake1323_f9ea_probe.py
```

Physical overuse: `72/28/16/24/28/16/16/16/16/16/16/8`.
Resource overuse: `0/1/2/0/0/0/0/0/0/0/0/0`. Elapsed: `131.623779s`.
Final physical overuse 8 is exactly four `__port/half_adder/1/0`/VPWR
met1 conflict pairs. This agrees with f9ea/e792/3a1e; the earlier RED is not
rewritten.

## Synthetic generic control

The rejected patch in `_wake1366_1335_rejected.patch` implements generic
per-net conflict obstacles and three focused controls. Only actual current
counterpart-conflict rectangles become ordinary hard A* obstacles; all other
emitted geometry remains soft. Deterministic forward/reverse two-net orders
were used. A synthetic two-net control produced a legal detour with zero
remaining conflicts, a no-conflict input was unchanged, and a full-height hard
obstacle failed closed. Exact focused result: `3 passed, 85 deselected in
0.53s`, using `pytest -q -p no:cacheprovider tests/test_route.py -k
conflict_legalization`. These tests are not retained against restored product.

## One bounded real state-12 run

The preserved immutable `evidence/route/_sky130_half_v1_iter12.pkl` was loaded
without another negotiated series. The final candidate was never weakened or
partially accepted. Raw output: `_wake1366_1335_real_legalize.jsonl`; runner:
`_wake1366_1335_real_legalize.py`.

* Before: 4 physical conflict pairs / overuse 8, exactly net1 versus VPWR.
* Reroute VPWR first, four actual net1 rectangles hard: 12 pairs / overuse 24
  after 2.045491s.
* Reroute net1 against the resulting actual conflicts: terminal routing failed
  with `cannot reach its terminals without crossing LEF OBS, another pin, or a
  prior net`. No legal two-net sequence followed, and no whole-candidate PASS.
* Total run: 7.978043s (the runner's final exception timing; including process
  startup/control setup). The raw file is the exact execution record.

Command:

```
PYTHONDONTWRITEBYTECODE=1 PDK_ROOT=/opt/pdks PYTHONPATH=src \
  uv run --no-project --with numpy python evidence/route/_wake1366_1335_real_legalize.py
```

The real runner requires the rejected product patch to be applied in a scratch
worktree. Earlier incomplete invocations had a state-list ordering and an A*
cache-index integration error; those defective invocations were not treated as
algorithmic results and are not used for any comparison above.

## Disposition

The generic mechanism validated on a small control but did not produce a legal
whole candidate on the one bounded real run. Product `route/__init__.py`, new
`route/legalize.py`, and `tests/test_route.py` are restored/removed relative to
main `e2039ccc0e`; only evidence is retained. No Magic, no parked GF180 replay,
no global supply reservation, no signal-first trunk, no localized/global cost
tuning, and no geometry/hash/net suppression. No design/fixture/oracle/RUN-LOG/
SKIPPED/score edits. The next direction must be genuinely new; this experiment
must not be extended as a series.
