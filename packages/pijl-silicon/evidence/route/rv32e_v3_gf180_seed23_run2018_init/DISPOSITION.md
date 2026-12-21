# Wake1472 — RV32E route initialization diagnosis

**Disposition: EVIDENCE-ONLY NOT READY.** This is a bounded initialization
profile and one narrow source-faithful correction to supply-short rejection.
It is not an RV32E route, convergence, physical acceptance, DRC/LVS/parity,
benchmark, stage, score, freeze, or sign-off claim. No full route or
`_route_once` was invoked. Historical route/197e evidence is unchanged.

## Exact input and baseline

The work resumed at accepted route/197e `a08a2e85d590f555ac43db9c60daf85810caeaa5`.
Every profiler verifies the signed RV32E-v3 placed DEF SHA256
`320d39e995f646bb7f9e71f4ec6b5567caabd876db7a5509e0bfc7caecec6bad`
(3,079,797 bytes; 18,431 components, 27,141 nets, 271 pins, die
[0,0,1413440,1403360], 2000 DBU/um). The signed generic/macro/manifest hashes
are respectively `49735e8d45a121e56fa00539d45bbecd1ef06a09fee1303c24f6ffed399d7784`,
`7f98a4fbc23719456ecbfdc7924f7cd713f09dc12f72bd091cb624149a868fec`, and
`3191348a20578f6fa9749e7c3635060735ac658a106bf7729f5e57a0721a6c55`.

All commands ran from `packages/pijl-silicon` with
`PYTHONDONTWRITEBYTECODE=1 PDK_ROOT=/opt/pdks PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`.
The initial public-phase command was:

```
timeout --signal=TERM --kill-after=10s 180s uv run --no-project --with numpy --with scipy python -u evidence/route/rv32e_v3_gf180_seed23_init_profile.py evidence/route/rv32e_v3_gf180_seed23_run2018_init/phases.jsonl
```

It exited 124. Completed phases were DEF read 1.157446953 s, layer model
0.000453546 s, macro model 0.434748051 s, and explicit supply construction
3.958223169 s (18,432 connections on each of VDD/VSS). Supply-short rejection
did not return within the remaining external 180 s window. Prefix measurements
on the exact DEF were 0.556245150/0.698092413/1.258679004/2.768945313 s for
64/128/256/512 components. This isolated the previously reported >557.94 s
pre-`_route_once` cost to `reject_supply_shorts`.

## One narrow correction

Only `src/pijl_silicon/route/supplies.py` product code changed. Public
signatures, macro geometry, explicit-net construction, source rectangles,
strict same-layer/different-net intersection predicate, and exact error text
are retained. Two local complexity defects were corrected in that one function
and its private pair helper: component/pin recovery now uses identity maps,
and the Cartesian product is an exact x-sweep partitioned by supply net and
layer. Same-net rectangles cannot be a forbidden pair; stable pair indices
retain the original first-error ordering. No geometry/check was weakened.

`tests/test_route.py` adds an independent quadratic reference and deterministic
differential tests (103 rail cases) for overlaps, edge abutment, same-net
rectangles, layers, and first-error ordering, plus a 2,000-rail disjoint case.
The focused regression command and final result were:

```
uv run --no-project --with numpy --with scipy --with pytest python -m pytest -q -p no:cacheprovider -m 'not slow' tests/test_route.py
63 passed, 25 deselected in 23.28s
```

Intermediate measurements are preserved, including failed 180 s/120 s bounds;
they are not hidden by the final result. Exact full-DEF rejection contains
94,572 Metal1 rails (49,078 VDD and 45,494 VSS). After lookup maps but before
partitioning, macro geometry took 2.326831028 s and rail extraction
0.241384277 s; the sweep did not return before the external 120 s cap. At the
2048-component prefix, rejection fell from 33.901438287 s to 1.780224368 s
after net/layer partitioning.

## Bounded after measurement

```
timeout --signal=TERM --kill-after=5s 300s uv run --no-project --with numpy --with scipy python -u evidence/route/rv32e_v3_gf180_seed23_init_profile.py evidence/route/rv32e_v3_gf180_seed23_run2018_init/phases-partitioned-300s.jsonl
```

Start `2026-12-21T00:30:11Z`, end `00:32:43Z`, exit 0. Exact results: DEF read
1.106318441 s; layers 0.000534718 s; macro model 0.347513031 s; explicit
supplies 3.149560196 s; **supply-short rejection 146.402015519 s**. The full
measured sequence finished at elapsed **151.554867503 s**. No route was run.

**Dominant measured phase:** supply-short rejection, now returning but still
146.40 s. **Smallest next experiment:** extend the same flush-at-boundary
public initialization profile from this return point through physical pin
graph/grid-state preparation, with a 300 s external cap and per-structure
counts, stopping before `_route_once`; first reduce the remaining rejection
cost only if a new profile identifies a distinct source-faithful defect.

Wake1481's GF180 half_adder/GDS handoff was acknowledged but deliberately not
started; the proctor's separate half-adder ownership note is respected.
