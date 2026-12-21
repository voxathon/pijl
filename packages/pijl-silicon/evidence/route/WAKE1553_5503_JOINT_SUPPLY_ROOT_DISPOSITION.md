# Wake1553 route/5503 joint supply-root/boundary disposition

**EVIDENCE-ONLY NOT READY.** Product/test parent is main
`75f15eaaf1a731a84ae745bbfc3351a9419147c6`; baseline checkpoint is
`b6a71a24cc4efcc554840a74340c84c61af6ec67`. Main later advanced only by the
four ec46 evidence additions at `b410aa52b36dbe0e41d9e9966f8ec2d649a133a0`.
The only joint candidate was measured and rejected. Owned product/tests are
restored byte-identically and their SHA256 values are recorded below. No Magic,
parked GF180 work, broad search, one-off suppression or check weakening was
used. No stage, parity, convergence, freeze, RV32E, score or sign-off claim is
made.

## Same-baseline numeric ledger

All runs used the existing `_wake1323_f9ea_probe.py` from `packages/pijl-silicon`,
with `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1`, one
BLAS/OpenMP thread, `PROBE_ITERS=2`, the run's own `PROBE_OUT` and `PROBE_STATE`,
and `PIJL_NEGOTIATION_STATE` equal to `PROBE_STATE`. The wrapper returns 0 after
recording route failure; raw stdout records the actual FAIL status.

| product | iteration | physical overuse | directed pairs | resource overuse | route s | elapsed s |
|---|---:|---:|---:|---:|---:|---:|
| unchanged baseline, stateful | 1 | 24 | 12 | 0 | 22.708219421 total | 22.742895914 total |
| unchanged baseline, stateful | 2 | 8 | 4 | 0 | same | same |
| joint candidate | 1 | 16 | 8 | 0 | 20.934517035 total | 20.944914998 total |
| joint candidate | 2 | 24 | 12 | 0 | same | same |

A separate fresh unchanged run without a state file measured route
22.227700100s, elapsed 22.257872867s, with the same 24 -> 8 physical,
12 -> 4 pairs, 0 -> 0 resource sequence. The candidate is not a strict
improvement: its final 24/12/0 is worse than retained 8/4/0, and its initial
16/8/0 only repeats the port-only candidate's first-iteration improvement.

## One coherent joint candidate

The candidate retained ec46's generated-port spacing rule and, additionally,
made each synthesized POWER/GROUND boundary pin the negotiated tree root. It
removed the existing `root[0] == PIN` skip only for that external supply root.
Every cell terminal, the unchanged A*, source-track access, physical/resource
accounting and complete final gate remained in force. Thus boundary access and
the entire VPWR attachment topology changed jointly, unlike the rejected
port-only move.

The candidate did not initially run because `DEFNet` has no `use` attribute and
`DEFPin` exposes USE through `value("USE")`; these prototype errors were fixed
before measurement. The complete supply-root exception to the PIN skip was
also required: merely choosing the PIN index without that exception produced
an immediate VGND failure before an iteration ledger. Those failed attempts
are not numeric candidates.

## Exact final conflict and source-level reason

Candidate iteration 2 has 12 directed pair reports (six undirected geometric
conflicts counted in both directions). Signal `a` met1 box
`(0,10440)-(2440,10720)` conflicts with each of three VPWR met1 boxes:

* `(780,9880)-(1060,10680)`;
* `(780,10400)-(1060,11020)`;
* `(780,10740)-(1520,11020)`.

The candidate `a` boundary path now runs horizontally at y=10580 from x=2300
to x=0, reached from LI through MCON at `(2300,8500)` and vertical met1 at
x=2300. The rerooted VPWR begins at `(0,10020)`, runs to `(920,10020)`, then
vertically through y=10540 to y=10880 and x=1380 before returning to its root.
It therefore crosses the same `a` lead-in which the port-only candidate left
in conflict. The earlier baseline VPWR instead serialized to the boundary at
y=10880, with only its x=0..1520 boundary box against the a boundary box.

The joint direction's source-level blocker is therefore not the spacing rule's
port coordinate: rooting at the synthesized port changes nearest-terminal tree
growth so its first real cell attachment introduces an interior vertical met1
trunk at x=920 through the signal access corridor. Existing physical-present
cost then reroutes `a` onto that corridor rather than eliminating the crossing
within two iterations. Both independently rejected halves and their combination
remain RED; no production change is justified.

## Next narrower experiment (not run)

Any successor needs a new orchestrator assignment and should use one exact
joint two-net backtracking state: for the generated supply root at its legal
boundary coordinate, enumerate the supply's first cell-access/vertical-trunk
anchor together with the signal boundary escape, scoring both complete trees
with emitted geometry before choosing either. Reject a supply root whose first
attachment crosses every signal escape. Do not repeat fixed-boundary net
permutations, the isolated port move, or this port-rooted nearest-terminal tree.

## Restoration, tests and hashes

The two edited product files were restored from the baseline commit and
`sha256sum -c product_base.sha256` reported OK for both route files and
`tests/test_route.py`; `git diff -- src/pijl_silicon/route tests/test_route.py`
was empty. Restored non-slow command:

`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with numpy --with scipy --with pytest python -m pytest -q -p no:cacheprovider -m 'not slow' tests/test_route.py --tb=short`

Result: **65 passed, 25 deselected in 21.05s**, RC0. Raw JSONL, pickle,
human-readable state summary, empty stderr and test stdout are retained in
`wake1553_5503/`. Candidate JSONL SHA256 is
`ca3184876090985b543cc324f4fc57ddef586e11959003128ee96da28f1686ea`;
candidate pickle SHA256 is
`74bfd5645fa2719fafdbff36e93fff8c83db522db86bebdfee4a8278387ef165`.
