# Wake1556 route/f0c6 joint supply-first-trunk / signal-boundary disposition

**EVIDENCE-ONLY NOT READY.** Product base is current main
`b410aa52b36dbe0e41d9e9966f8ec2d649a133a0`; baseline/plan checkpoint is
`a634df1a14`. The final owned product and test files are restored byte-identically
to that product base. All retained additions are under `evidence/route/`.

## Same-baseline two-iteration ledger

The retained `evidence/route/_wake1323_f9ea_probe.py` was run from
`packages/pijl-silicon` with `PDK_ROOT=/opt/pdks`, `PYTHONDONTWRITEBYTECODE=1`,
`PYTHONPATH=src`, `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`,
`PROBE_ITERS=2`, and the `PROBE_OUT`/`PROBE_STATE`/`PIJL_NEGOTIATION_STATE`
paths below. Command wrapper:

```sh
uv run --no-project --with numpy --with scipy python -u <probe>
```

| measurement | physical overuse iter1 -> iter2 | directed conflict pairs iter1 -> iter2 | resource overuse iter1 -> iter2 | route seconds | elapsed seconds |
|---|---:|---:|---:|---:|---:|
| retained baseline, fresh | 24 -> 8 | 12 -> 4 | 0 -> 0 | 22.407196335 | 22.438001680 |
| retained baseline, stateful | 24 -> 8 | 12 -> 4 | 0 -> 0 | 22.361682153 | 22.383735116 |
| joint first-trunk / signal-boundary candidate, stateful | 56 -> 46 | 28 -> 23 | 0 -> 0 | 21.385814206 | 21.388417966 |

The candidate is a strict regression, not TESTED READY and not a strict
improvement over retained final 8 physical / 4 pairs / resource 0. Raw ledgers,
stdout/stderr and exact iteration-2 state are retained in `wake1556_f0c6/`.
The candidate ran through the same negotiation driver using a diagnostic
`_route_once` wrapper in `_wake1556_f0c6_candidate.py`; scoring, history,
rip-up, convergence and final validation were not changed.

## What was tested and why it failed

Following 5503's next-experiment recommendation, the one coherent candidate
selected the external VPWR port as the negotiated supply root, selected
`('half_adder/5', 'VPWR')` as the first real cell terminal, and selected the
`a` boundary pin as the first signal attachment followed by
`('half_adder/8', 'A')`. `_wake1556_f0c6_joint_trunk.py` evaluated the complete
emitted two-net geometry with the unchanged exact `overuse`, `conflict_pairs`,
`path_resources`, and emitted `_path_geometry` accounting. The baseline control
reconstructed 8 physical / 4 directed pairs / resource 0.

The production-equivalent first-VPWR access list contains exactly one point:
`Point(layer=1, x=1380, y=10880)`. The complete emitted candidate supply first
branch is `(1,0,10880) -> (1,1380,10880) -> (1,1380,10540)` before returning to
the boundary root. The signal detours through `(1,0,10580)`,
`(1,1380,10580)`, `(1,1380,12580)`, and `(0,1380,12580)` before joining the
cell sinks. That candidate has 32 physical / 16 directed pairs / resource 0.
Exact boxes include:

- VPWR met1 `(0,10740,1520,11020)` versus signal met1
  `(0,10440,1520,10720)` and `(1240,10440,1520,12720)`;
- VPWR met1 `(1240,10400,1520,11020)` versus the same two signal boxes;
- each physical conflict is reported in both directed orders.

An initial harness version enumerated the unfiltered access superset. Its raw
ledger is retained separately for provenance; the corrected runner uses the
actual production `pin_points` cache and confirms exactly one valid first
access. No additional geometry was manufactured.

In the full two-iteration flow, forcing the signal boundary-first also creates
new conflicts with `__port/half_adder/2/0`, so iteration 2 now marks VPWR,
`__port/half_adder/1/0`, and `__port/half_adder/2/0` congested instead of only
the original two nets. Representative exact new boxes are:

- `__port/half_adder/2/0` met0 `(290,11730,2930,12070)` versus
  `__port/half_adder/1/0` met0 `(1210,7650,1550,12750)`;
- `__port/half_adder/2/0` met1 `(0,11360,140,12040)` and
  `(0,11760,600,12040)` versus `__port/half_adder/1/0` met1
  `(320,10440,600,12720)`.

The exact blocker is therefore not merely the original x=920 trunk. The unique
external-root-to-first-cell access forces a boundary-first `a` detour at
x=1380/y=12580 whose met1 vertical and met0 cell access collide with both VPWR
and the already-clean second signal net. Root/first-terminal selection alone
cannot preserve the other clean nets.

## Restoration and focused regression

`src/pijl_silicon/route/__init__.py`, `route/negotiate.py`, and
`tests/test_route.py` all pass the SHA-256 checks recorded in
`wake1556_f0c6/product_base.sha256`. Restored focused command:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
uv run --no-project --with numpy --with scipy --with pytest \
python -m pytest -q -p no:cacheprovider -m 'not slow' tests/test_route.py
```

Result: **65 passed, 25 deselected in 21.12s**, exit 0. Raw output is retained.

## One next narrower experiment

Keep the retained cell-rooted supply tree and ordinary all-net negotiated cost
model unchanged. Add a bounded **boundary-exit pose choice for `a` only**:
route its two real cell sinks first as in the retained baseline, then jointly
choose the boundary pin's access side/layer (including a legal met0 exit below
the VPWR met1 boundary rectangle, or met1 at a different real access point)
using complete emitted geometry against VPWR and `__port/half_adder/2/0`.
Do not reroot VPWR, move/synthesize a port, or force the signal boundary to be
the first tree attachment. Evaluate each exact complete candidate with the
unchanged physical/resource accounting and retain it only on a strict measured
improvement with no other-net regression.

No Magic, parked GF180 ripple_adder_4/v2 PhysicalPresent replay, broad
parameter search, one-off geometry suppression, weakened check, or stage,
parity, convergence, freeze, RV32E, score or sign-off claim is made.
