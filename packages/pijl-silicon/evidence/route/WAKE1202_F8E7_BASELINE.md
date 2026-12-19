# Wake1202 route/f8e7 — sky130 cached baseline checkpoint

Base: exact main `25f18a96608e918368e22b3729c998e36dc8c81a`.
This file records the tested baseline only; it is not a route-acceptance,
DRC-parity, stage, physical, or sign-off claim. No Magic or netgen was run.
No product, test, oracle, design, fixture, score, SKIPPED.md, or RUN-LOG.md
bytes changed.

## Exact reproduction

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks` and
`PYTHONDONTWRITEBYTECODE=1`, route `designs/inverter/v2/sky130.json` using
`PYTHONPATH=src uv run --no-project --with numpy python -m pijl_silicon.cli
route ... --pdk sky130 --seed 0 --def routed.def --json routed.json --gds
routed.gds` (outputs outside the repository). Fresh bytes match the checked-in
`SKY130_INVERTER_0CC5/fresh` artifacts exactly:

| artifact | fresh SHA256 | checked-in SHA256 |
| --- | --- | --- |
| routed.gds | `76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b` | same |
| routed.def | `e3edeb38d6748d63d034a9aa9246044075870de0a6d927e535f979a4a428c5b0` | same |
| routed.json | `bccda9b9a3226993c8c4d6b021c524f0e73ecd866c732037af8452671543b80c` | same |

Cached Magic ledger for that exact GDS remains: met1.6 **5**, met1.2 **5**,
LU.2 **2**, LU.3 **2**, nwell.4 **1** (15 total). The five inherited
LU/nwell findings are immutable expected evidence.

Focused cached comparison command:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/routef8e7/venv \
uv run --project ../.. --frozen --group dev python -m pytest -q \
-p no:cacheprovider tests/test_drc_sky130.py \
-k 'current_cached_inverter_met1_2 or current_routed_inverter_cached_magic or routed_inverter_b0f67561_candidate_red_geometry' --tb=short
```

Result: **3 passed, 14 deselected in 4.22s**.

Route non-slow control command (same environment, `-m` omitted because the
route file already marks slow tests):

```
uv run --project ../.. --frozen --group dev python -m pytest -q \
-p no:cacheprovider tests/test_route.py -k 'not slow' --tb=short
```

Result: **58 passed, 25 deselected in 20.51s**.

## Bounded direction under test

One geometry/access candidate is under test: retain the exact A-net point and
logical connection sequence and select the already source-defined sky130
`L1M1_PR_C` fixed via instead of `L1M1_PR`. The source tech LEF defines its
single met1 landing as `(-0.145,-0.145)..(0.145,0.145)` um, area 84,100 nm^2,
versus the selected directional landing's 290 x 230 nm. This changes the fixed
LEF via selection, not wire topology, net membership, or source PDK bytes.
Its full generated-DEF/GDS/DRC result is not yet established by this baseline
checkpoint and is not claimed here.
