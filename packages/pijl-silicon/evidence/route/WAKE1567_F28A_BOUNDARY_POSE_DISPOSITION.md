# Wake1567 route/f28a — a boundary-exit pose disposition

**EVIDENCE-ONLY NOT READY.** Product base is current main
`4bb9dbe319d4b6632841f0562dac8d511defe77e`; baseline/plan checkpoint
`f90c32e2`. No product source or production test was changed. The retained
cell-rooted supply trees, ordinary all-net negotiation, source geometry and
strict final gate were not replaced. The stopped VPWR-first plus boundary-first
candidate and parked GF180 ripple_adder_4/v2 seed23 series were not replayed.

## Exact unchanged baseline

From `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PROBE_ITERS=2 \
PROBE_OUT=/tmp/route-scout.jsonl \
uv run --no-project --with numpy --with scipy \
python -u evidence/route/_wake1323_f9ea_probe.py
```

Current-main run: iteration 1 **24 physical / 12 directed pairs / resource 0**;
iteration 2 **8 / 4 / 0**; stateful route **21.287159622s**, elapsed
**21.288138532s**. The two final pairs are `a` versus `VPWR` on met1. The
durable checkpoint rerun (23.042995875s) and stdout/JSONL are in
`wake1567_f28a/baseline*`; state is the preserved production checkpoint from
`wake1556_f0c6/baseline_state.pkl`, SHA256
`7c9fe340bf3bdf9adfef65bbca6e1770b74672e9a27fcf7f86bccdfd605ba473`.
Re-scoring its complete geometry independently gives exactly 8 / 4.

## One boundary-pose experiment

`_wake1567_f28a_pose_probe.py` wraps only `_top_pin_geometry`. For `a` it
retains the exact frozen boundary coordinate `(0,10580)` and original DEF
rectangle `(0,10580,1,10581)`, but presents the internal access on the real
`li1` layer (index 0, met0 in the handoff terminology) rather than met1. No
port coordinate, rectangle, net membership, cell sink, VPWR terminal, tree
ordering, final candidate or accounting function is changed. The baseline
wrapper control reproduces 24 -> 8 and 12 -> 4 pairs.

Command:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
PIJL_NEGOTIATION_STATE=/tmp/pose-met0-state.pkl \
uv run --no-project --with numpy --with scipy \
python -u evidence/route/_wake1567_f28a_pose_probe.py \
--pose met0 --out evidence/route/wake1567_f28a/met0_pose.json
```

The reported negotiation ledger is 24 -> **0** physical and 12 -> **0** pairs,
resource 0 -> 0, route **17.193905869s**. This is **not a valid complete-route
improvement**. The unchanged production final gate rejects the candidate;
its exact first production error is:

```
negotiated final emitted-geometry check failed on __port/half_adder/1/0:
(2590, 7650, 2930, 10750) conflicts with __port/half_adder/2/0
(1770, 8330, 4380, 8670); layers=0/0 spacing=340 unit=2000
```

The independent `_wake1567_f28a_pose_gate.py` replay reconstructs production
source-track access witnesses and all static blockers. Its first strict error
is instead against the real static LI rail `(920,10710,5520,11050)` (the gate
is applied in complete candidate/static order, so first-error text can differ
without changing rejection). Complete final accounting of the saved met0-pose
state is **24 physical / 12 directed pairs / resource 0**, versus baseline
**8 / 4 / 0**; this is a regression, not an improvement. Exact conflicts and
all emitted paths are in `met0_gate_source.jsonl`. VPWR crosses VGND in four
pairs and b crosses VGND in four; reverse pairs account for the other four.
No other-net geometry was accepted or emitted.

## DRC / tests / disposition

No candidate reached a routed result, so there is no emitted candidate DRC
set to compare. Baseline final overuse is 8; candidate final overuse is 24.
The unchanged production non-slow control was run after all diagnostics:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
uv run --no-project --with numpy --with scipy --with pytest \
python -m pytest -q -p no:cacheprovider tests/test_route.py -m 'not slow' --tb=short
```

Result: **65 passed, 25 deselected in 21.82s**. Product/test SHA256 values
remain exactly `1e714976545516906ec98b45ab9dfd07f2483e372f3322b2a85cea63e463d14f`
(route `__init__.py`), `05e3bc4e0a1397c16a7ceda1107ccf1482d452be4b0d2425bbcbf95cbc85801c`
(`negotiate.py`) and `7aad3445f39d3f09b12a8aa58736b133157cb924273d243d3bf124d7aba5c819`
(`tests/test_route.py`). Final delta is evidence-only. No stage, parity,
convergence, freeze, RV32E, score, readiness or sign-off claim is made.
