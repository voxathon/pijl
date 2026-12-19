# GF180 ripple4 negotiated-routing convergence ledger

Status: **NOT READY — evidence only**.  This is not a Stage-3 result and makes no
DRC, LVS, score, or PROCTOR SIGN-OFF claim.  The measured candidate never reached
zero physical overuse, so no converged routed DEF/GDS was submitted to the strict
Magic DRC or netgen-lvs checks.  Those checks and the existing route regressions
are unchanged.

## Reproduction and units

Target: `gf180mcu`, `ripple_adder_4/v2`, seed 23, placed DEF input.  Model at
`3afd1c70d7e0d3fbc7123892065f21343decd192`, restored byte-for-byte in
`4ba464f0741f559ba68314e039cf21a01354df26`: integer canonical track present and
history costs plus `PhysicalHistory` and sequential, net-excluding
`PhysicalPresent` costs.  Defaults are history growth 3.0 and present growth
1.4; every net participating in either an overused resource or a physical
conflict is ripped up and rerouted.  Counts below are **physical overuse /
canonical resource overuse**.  Physical overuse is the sum of per-rectangle
foreign-net conflict counts, so it is exactly twice the number of conflict
pairs.  Seconds are cumulative wall time; delta seconds are the difference
between successive complete cumulative reports.

| iter | physical | resource | pairs | cumulative s | delta s | present factor | history factor | status |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | 928 | 34 | 464 | 9.881 | 9.881 | 1 | 3 | complete |
| 2 | 1690 | 36 | 845 | 144.037 | 134.156 | 1.4 | 4.2 | complete |
| 3 | 1576 | 60 | 788 | 301.765 | 157.728 | 1.96 | 5.88 | complete |
| 4 | 1376 | 48 | 688 | 467.301 | 165.536 | 2.744 | 8.232 | complete |
| 5 | 936 | 73 | 468 | 734.668 | 267.367 | 3.8416 | 11.5248 | complete |
| 6 | 746 | 22 | 373 | 882.059 | 147.391 | 5.37824 | 16.13472 | complete |
| 7 | 752 | 18 | 376 | 1033.355 | 151.296 | 7.529536 | 22.588608 | complete |
| 8 | 440 | 5 | 220 | 1170.418 | 137.063 | 10.5413504 | 31.6240512 | complete |
| 9 | 392 | 3 | 196 | 1296.597 | 126.179 | 14.75789056 | 44.27367168 | complete |
| 10 | 352 | 2 | 176 | 1403.989 | 107.392 | 20.661046784 | 61.983140352 | complete |
| 11 | 288 | 1 | 144 | 1421.109 | 17.120 | 28.9254654976 | 86.7763964928 | complete |
| 12 | 362 | 2 | 181 | 1540.509 | 119.400 | 40.4956516966 | 121.48695509 | complete |
| 13 | 274 | 0 | 137 | 1634.815 | 94.306 | 56.6939123753 | 170.081737126 | complete, minimum physical |
| 14 | 304 | 0 | 152 | 1737.769 | 102.954 | 79.3714773254 | 238.114431976 | complete |

An independent shorter run of the same model reported iterations 1–5 as
928/34@9.786, 1690/36@145.614, 1576/60@305.451, 1376/48@473.284, and
936/73@626.608 cumulative seconds.  Counts are identical; timings are a
separate run and must not be spliced into the complete 14-iteration series.
That run's iteration 6 was incomplete at its 1650 s cumulative bound.

### Bound after restoring the model

`4ba464f0741f559ba68314e039cf21a01354df26` was committed at 20:48:48-08:00.
The next continuation was still uncommitted and had produced no complete new
iteration report when the predecessor was killed at 21:04:51-08:00.  The only
defensible elapsed bound from public timestamps is **at least 963 s without a
new complete iteration ledger** (16 min 3 s), not an iteration-15 count or a
precise timeout measurement.  The orchestrator had separately imposed an
approximately 600 s next-iteration stop bound.  There is therefore no numeric
iteration-15 result and none is invented here.

At iteration 14 the best-so-far physical overuse is still 274 (137 pairs), not
zero.  The latest complete value increased to 304.  Resource overuse being zero
at iterations 13–14 is insufficient: exact emitted-rectangle spacing conflicts
remain.  A converged-and-strictly-checked result cannot be obtained by continuing
this restored model within the bounded successor allowance; continuing would be
another multi-hundred-second uncheckpointed run with no measured convergence.

## Rejected finer physical-resource experiment

The subsequent canonical physical subresource/overlap-history model at
`1506560fbc86ac8f904acb78bcbc8f4f15f1d7fa` used the same target and metrics:

| iter | physical | resource | cumulative s | delta s | status |
|---:|---:|---:|---:|---:|---|
| 1 | 680 | 0 | 165.021 | 165.021 | complete |
| 2 | 1028 | 21 | 837.736 | 672.715 | complete |
| 3 | 654 | 15 | 1395.687 | 557.951 | complete |
| 4 | — | — | >=1650 | — | incomplete/bounded |

Two exact repeats of that model measured:

| iter | physical | resource | cumulative s (repeat A) | cumulative s (repeat B, vectorized transfer) |
|---:|---:|---:|---:|---:|
| 1 | 680 | 0 | 178.287 | 186.193 |
| 2 | 1028 | 21 | 913.130 | 912.442 |
| 3 | 654 | 15 | 1542.973 | 1523.024 |
| 4 | — | — | incomplete at 1650–1750 | bounded |

Repeat B is `9b231bb265fe2f3814646ef506a4e428a114df93`; counts are unchanged and
there is no meaningful runtime improvement.  A wire-only physical-interval
experiment was also rejected: iterations 1–3 were 1480/45@14.113,
1720/7@558.908, and 2980/223@1440.378 cumulative seconds, with iteration 4
bounded.  These experiments improve neither the best converged result nor the
runtime enough to justify replacing the restored `PhysicalPresent` model.

## Focused verification on this handoff

Command (from `packages/pijl-silicon`):

```sh
UV_PROJECT_ENVIRONMENT=/tmp/pijl-route-ecb9-venv uv run --with pytest \
  python -m pytest -q tests/test_route.py -k \
  'pathfinder_history or forced_negotiated_real_slice or negotiated_shared_static_cache_preserves_dynamic_soft_costs or supply_access_physical_history or physical_history_vectorized_cost or connectivity_rejects_discontinuous_layer_transition or candidate_index_vectorized_xy or shared_occupancy_matches_per_net_cost_snapshots or track_cost_long_terminal_edge or current_physical_occupancy_prices_spacing_beyond_resources'
```

Result: **11 passed, 69 deselected in 7.17 s** (12 s shell elapsed including
fresh temporary environment setup).  The selection includes the real-slice
zero-overuse/hard-replay regression, exact history and spacing references,
shared occupancy, long-access costs, discontinuous-transition fail-closed guard,
and current physical occupancy.  No test, fixture, oracle, threshold, or
acceptance condition was changed for this ledger.

## Remaining blocker and next admissible work

The blocker is algorithmic convergence plus per-iteration runtime, not missing
acceptance checks.  The restored model has monotone history growth and
multiplicative present-cost growth, yet physical overuse is nonzero and
non-monotone after 1737.769 s; the finer exact resource model costs over 1500 s
by iteration 3 and does not complete iteration 4 within its bound.  A successor
must first checkpoint/replay a complete route state so an individual iteration
can be resumed, then reduce the dominant A*/physical-history cost without
changing exact spacing semantics, and measure a fresh complete series.  Only a
candidate with **0 physical overuse and 0 resource overuse** may proceed to the
unchanged strict Magic DRC and netgen-lvs validation.  No sky130 or IHP Stage-3
claim follows from this GF180 nonconvergence.

## Wake1002 continuation — exact baseline and first runtime checkpoint

The continuation began at exact tip `5f3a44d9df3d38132c79a05de850774b086139f8`.
On that unchanged source, a fresh real GF180 `ripple_adder_4/v2` seed-23
placement (20 components, 29 DEF nets before explicit supply expansion) and
one forced negotiated iteration reproduced **928 physical / 34 resource
overuse, 464 conflict pairs**.  The unprofiled route portion took **20.426 s**
(33.073 s including placement/setup).  A cProfile route portion took
**41.816 s**; its largest internal-time entries were `TrackCosts._edge_cost`
(4.764 s), `PhysicalPresent.cost` (3.324 s), and `_split_axis` plus its
coordinate generator (2.984 s combined internal time).

The first bounded change replaces only `_split_axis`'s set/generator/sort with
binary-search slicing and an immediate one-interval return.  It retains the
same ascending half-open interior-coordinate semantics for every edge.  A
fresh cProfile of the same target reproduced **928 / 34, 464 pairs** in
**32.592 s**, reducing profiled route time by **9.224 s (22.1%)** versus the
unchanged source.  `_split_axis` plus generator internal time fell to
**0.915 s**, with `_edge_resources` cumulative time reduced from 4.755 s to
2.527 s.  Counts and all physical/resource cost semantics are unchanged.

Focused verification after the change: the predecessor's 11-test selection
reports **11 passed, 69 deselected in 7.51 s**.  This remains a nonconverged
WIP checkpoint, not a DRC/LVS or readiness claim.

### Complete continuation ledger — exact dynamic-clear cache candidate

A per-net, exact-key dynamic geometry/cost cache (bounded at 200,000 entries,
reset at every net boundary) was added after the profiled iteration-1 replay.
The candidate's complete unprofiled route replay reproduced all historical
counts exactly through iteration 6.  Times below are route-portion seconds,
excluding the common placement/setup; `delta_s` is per iteration and
`cumulative_s` is cumulative route time.

| iteration | physical | resource | pairs | hfac / pfac | history res / physical res | delta_s | cumulative_s |
|---:|---:|---:|---:|---|---|---:|---:|
| 1 | 928 | 34 | 464 | 3.0 / 1.0 | 0 / 0 | 36.079 | 36.079 |
| 2 | 1690 | 36 | 845 | 3.0 / 1.4 | 34 / 103 | 303.441 | 339.520 |
| 3 | 1576 | 60 | 788 | 3.0 / 1.96 | 66 / 300 | 359.704 | 699.225 |
| 4 | 1376 | 48 | 688 | 3.0 / 2.744 | 121 / 503 | 325.940 | 1025.164 |
| 5 | 936 | 73 | 468 | 3.0 / 3.8416 | 169 / 708 | 232.977 | 1258.141 |
| 6 | 746 | 22 | 373 | 3.0 / 5.37824 | 231 / 831 | 212.569 | 1470.710 |

Total including placement/setup was 1473.207 s.  Iteration 6 is nonzero and
there is no convergence, strict-check, or readiness claim.  Focused route
controls after the cache change: 6 passed, 75 deselected in 19.70 s.
The complete non-slow `tests/test_route.py` replay at this candidate reports
**54 passed, 25 deselected, 2 failed**: the pre-existing endpoint tie-break
and same-net path-via tests.  The candidate does not touch their non-cached
A* branch; the focused negotiated controls above pass.  These failures remain
RED and are not waived or relabelled by this WIP checkpoint.

### Durable eight-iteration replay — iter7/8 complete

The first 14-iteration invocation reached the shell's 1800-s bound before its
streamed rows could be returned; no row from that invocation is claimed.  A
new bounded eight-iteration replay wrote each completed row to JSONL with a
flush before continuing.  It completed normally in **1245.299 s** including
placement/setup and exactly reproduced iterations 1–6 above (with run-to-run
timing variation).  New rows:

| iteration | physical | resource | pairs | hfac / pfac | history res / physical res | delta_s | cumulative_s |
|---:|---:|---:|---:|---|---|---:|---:|
| 7 | 752 | 18 | 376 | 3.0 / 7.529536 | 253 / 923 | 163.310 | 1094.802 |
| 8 | 440 | 5 | 220 | 3.0 / 10.5413504 | 269 / 997 | 149.118 | 1243.920 |

Full timing context for this replay, iterations 1–8: deltas **10.870,
146.108, 208.675, 217.272, 185.093, 163.473, 163.310, 149.118 s** and
cumulative **10.870, 156.978, 365.653, 582.926, 768.019, 931.492, 1094.802,
1243.920 s**.  Counts remain exactly **928/34, 1690/36, 1576/60, 1376/48,
936/73, 746/22, 752/18, 440/5**.  Iteration 8 is still nonzero; no strict
check or convergence claim is made.

### Atomic-resume replay — iterations 9–12 complete

With the exact atomic checkpoint enabled, a 12-iteration replay reproduced
all prior counts and completed these new rows (route-portion seconds):

| iteration | physical | resource | pairs | hfac / pfac | history res / physical res | delta_s | cumulative_s |
|---:|---:|---:|---:|---|---|---:|---:|
| 9 | 392 | 3 | 196 | 3.0 / 14.75789056 | 274 / 1047 | 162.981 | 1365.934 |
| 10 | 352 | 2 | 176 | 3.0 / 20.661046784 | 275 / 1084 | 117.751 | 1483.686 |
| 11 | 288 | 1 | 144 | 3.0 / 28.9254654976 | 277 / 1114 | 117.582 | 1601.267 |
| 12 | 362 | 2 | 181 | 3.0 / 40.49565169664 | 277 / 1132 | 131.922 | 1733.189 |

Replay iterations 1–8 deltas were **10.029, 150.196, 175.639, 185.710,
175.407, 176.013, 173.543, 156.417 s**, with identical counts. Total
including placement/setup was 1734.622 s.  The pickle intended for direct
iteration-13 resume did not survive the command environment; this is a
checkpoint durability failure, not a claimed resumed numeric run.  The
surviving JSONL verifies the completed rows above.

Proctor directive `8fa2424651` (2026-12-18 22:56 PST) limits this
PhysicalPresent series to iteration 20 or approximately 45 minutes.  At that
bound, if best physical overuse is not below the historical 274 with a
credible trend to zero, stop the series and change approach; do not launch an
equivalent replay.  Main `139de91a0f` relocates this ledger to
`evidence/route/GF180_RIPPLE4_CONVERGENCE_4BA4.md`.  This branch's commit
scope rejects evidence-path writes, so numeric rows are preserved here for a
publisher to carry forward at the relocated path without restoring both.

Checkpoint-wiring diagnosis: the first implementation serialized only inside
`if state_reporter is not None`, while production supplied only the file
environment hook.  Consequently no state was written in the 12-iteration run.
A real one-iteration GF180 ripple4 check now produces a readable pickle with
`next_iteration=1`, 31 previous nets and 103 physical-history resources.
The fix computes/writes the payload when either the Python reporter or file
hook is present.  The prior numeric rows are unaffected; their missing state
is recorded above, not silently relabelled as a successful resume.

## Final Wake1002 iteration-20 numeric disposition

The proctor binding iteration-20 stop was reached with a direct durable
resume (`RESUME_NEXT=12`). Iterations 13..20 physical/resource/pairs/delta_s:
274/0/137/100.214, 304/0/152/110.215, 216/0/108/86.985,
184/2/92/87.013, 144/0/72/83.219, 120/0/60/74.617,
112/0/56/75.578, 80/0/40/74.454. Resumed cumulative seconds: 100.214,
210.429, 297.415, 384.428, 467.647, 542.264, 617.842, 692.296.
Best observed physical overuse is 80 at iteration 20, not converged. No
strict DRC/LVS or READY claim. No further same-series replay is started.
The raw resumed JSONL is committed beside this ledger as
GF180_RIPPLE4_ITER13_20.jsonl; focused negotiated/resume controls are
8 passed, 75 deselected. Two noncached A* REDs remain preserved.
Main has moved this ledger to evidence/route; commit guard currently rejects
that path, so this owned-path record is the final recoverable handoff and
must be mechanically appended there by an authorized integrator.
