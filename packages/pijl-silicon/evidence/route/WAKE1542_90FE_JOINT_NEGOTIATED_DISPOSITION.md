# Wake1542 route/90fe joint multi-net terminal-escape/backtracking disposition

**EVIDENCE-ONLY NOT READY.** Base and product/test reference:
`0773c47f91495187a9a70bab7b6882f2998a9cf6`. Main later advanced only by
evidence additions; this branch makes no product or test changes. No route,
convergence, DRC/LVS, parity, stage, score, freeze, or sign-off claim.

## Assigned direction and controls

This is a new direction from the stopped GF180 PhysicalPresent series and from
f073's bounded vertical-first two-net search. It jointly rips up and reroutes
all six sky130 half_adder/v1 nets in explicit deterministic orders, rebuilding
real `TrackCosts` after each net. Every residual attachment uses the unchanged
production `_route_once(... source_track_access=True)` and exact legal A*.
All emitted routes are evaluated with the unchanged `overuse`, `conflict_pairs`,
and `path_resources` helpers. No pins, terminals, geometries, checks, or PDK
files were moved, overridden, or weakened. No Magic was run.

Initial evidence-only reconstruction controls (`joint_escape.py` and
`joint_backtrack.py`) omitted negotiated costs/source-track semantics and did
not reproduce the production route; their failures are retained as raw controls,
not impossibility claims. The corrected negotiated control reproduced the
baseline exactly before the joint permutation search.

## Unchanged default baseline

Command from `packages/pijl-silicon`:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
PROBE_ITERS=2 PROBE_OUT=evidence/route/wake1542_90fe/default_raw.jsonl \
uv run --no-project --with numpy --with scipy python -u \
  evidence/route/_wake1323_f9ea_probe.py
```

Result: final FAIL, route 23.22592547099339 s, elapsed 23.256797252979595 s.
Iteration 1: physical overuse 24, conflict pairs 12, resource overuse 0.
Iteration 2: physical overuse 8, conflict pairs 4, resource overuse 0.
An earlier fresh run on the identical product measured route
23.008166677 s/elapsed 23.042333956 s with identical counts; its raw JSONL
SHA256 was `5f1d2fd0153bf3eb1d1b67ad888778df2b640a8ced87f8c432fec33a7c7544e0`.

## Joint negotiated search

Final command:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 JOINT_NEG_MAX_ATTEMPTS=24 \
JOINT_MAX_SECONDS=150 timeout 170 uv run --no-project --with numpy \
--with scipy python -u evidence/route/_wake1542_90fe_joint_negotiated.py
```

The actual final bounded schedule contained 16 complete six-net orders (the
two conflict nets adjacent in both local orders at every residual position,
plus controls). All 16 completed; no candidate improved the exact baseline.
Best remained **4 pairs / 8 physical overuse / resource 0**. Worst was 28 pairs /
56 physical overuse / resource 0. Strict clean candidates: 0. Total 94.234593864
s. Every order and runtime is in `wake1542_90fe/joint_negotiated_perms_raw.stdout`.
The preceding all-net order control had 9 complete attempts in 45.278529698 s,
also best 4/8/resource0. The initial two-net control had four complete attempts
in 8.410163928 s: VPWR then `a` was 4/8/resource0; `a` then VPWR was 20/40/0
in that run and 8/16/0 in the complete-order schedule.

This negative result is limited to the 16 tested deterministic negotiated
orders and does not prove geometric infeasibility. No product hook is justified.

## Regression and byte identity

Command:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with numpy \
--with scipy --with pytest python -m pytest -q -p no:cacheprovider \
tests/test_route.py -m 'not slow' --no-header
```

Result: **65 passed, 25 deselected in 21.05 s**.

Product/test SHA256 values, unchanged from base:

- route/__init__.py `1e714976545516906ec98b45ab9dfd07f2483e372f3322b2a85cea63e463d14f`
- route/negotiate.py `05e3bc4e0a1397c16a7ceda1107ccf1482d452be4b0d2425bbcbf95cbc85801c`
- route/grid.py `4a012b9c06724af0f578f25b7aa577d92a4dd1a79e0e8c8ed13f2ba3a7aac3d8`
- route/geometry.py `46480fa810f6cd32e3d9dc737ecc0fd346251b6f74e474555b1795f2adeb7995`
- tests/test_route.py `7aad3445f39d3f09b12a8aa58736b133157cb924273d243d3bf124d7aba5c819`

## Raw artifact hashes

- final joint probe `38704f814f65b32baf00d0c1babf807b9f53691dbc50c21382f9463e654e256b`
- final permutation stdout `72bc553b26b31604541780cdafef58e000b256ab37623dc10545ed6ebf2ed6a8`
- final permutation stderr empty (`e3b0c442...b855`)
- all-net control stdout `c843b843764dd3ec1e0a4aa7ae1280a36e654af4625bdc25fc3b5bfac0865db7`
- initial negotiated control stdout `7e05988bc724db0020c3b1ef3b3cf8c181cf412dd44780c9e6c7751f35d2dc8d`
- invalid reconstruction controls are preserved with their own raw stdout/stderr
  and scripts; they are explicitly not used for feasibility conclusions.

All changes are additive under `evidence/route/`; no default production solver
was activated or modified.
