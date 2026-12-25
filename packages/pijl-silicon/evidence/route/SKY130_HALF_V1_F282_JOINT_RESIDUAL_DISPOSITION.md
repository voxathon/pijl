# sky130 half_adder/v1 joint residual-search disposition

**EVIDENCE-ONLY NOT READY. NONCONVERGED. No route/convergence, DRC/LVS,
parity, stage, score, freeze or sign-off claim.** Owner: silicon-route/f282.
This is one bounded new algorithmic direction, not a replay of source-track
access or a history-cost batch. No parked GF180 design was touched.

## Exact scope and old control

Inherited product/evidence tip: `d43c95f321`. Unfinished experimental
checkpoints `3eeaca3c9a` and `6897c60c82` are retained as RED development
history, not publishable product. Their experimental product changes are
restored at the final successor; no residual-search module remains active.

Old inherited source-access control (unchanged historical artifacts under
`sky130_half_v1_4288_source_access/`): 12-iteration physical overuse
`72,28,16,24,28,16,16,16,16,16,16,8`; resource overuse
`0,1,2,0,0,0,0,0,0,0,0,0`; final 8 physical / 4 duplicate pairs; route
114.049352868s and total 114.106776875s. Separate inherited 30-iteration
observation also ended 8 physical / 4 pairs, resource 0. These are preserved
RED controls, not a new replay.

The exact four reports are one geometry pair, input `a` (internal name
`__port/half_adder/1/0`) met1 `(0,6320,140,10720)` versus `VPWR` met1
`(0,10740,1520,11020)`. Their centerlines are y=10580 and y=10880: 300 DBU.
Met1 half-width 140 + spacing 280 + half-width 140 requires 560 DBU. Both
inherited paths have horizontal lead-ins from x=0; opposite vertical boundary
incidence was the motivating new topology search.

## New direction and measured results

A finite joint residual-subproblem search was implemented experimentally:
only exact physical-conflict nets were replaced, all net orders and boundary
incidence choices were enumerated, pending residual geometry retained soft
present costs, solved geometry became hard, and retained nets stayed hard.
Any candidate would still require the unchanged complete emitted-shape,
hard-replay and connectivity gates. No pair was filtered or waived.

Fresh full one-iteration invocation (`new-i1e.stdout`, `new-i1e.jsonl`):
ordinary iteration ledger **72 physical / 36 pairs / 0 resource**, then the
bounded residual failed; **FAIL**, route **346.080482107s**, elapsed
**346.598482452s**. This is not comparable to the old final two-net residual:
at iteration 1 many nets conflict. Earlier integration-error invocations are
retained but are not routing results.

Exact inherited final residual (`exact-probe-b.stdout`): all **8** complete
order/incidence candidates failed, **54.700175576s**. Revised joint soft-
present model (`exact-probe-c.stdout`): all **8** failed,
**52.559942568s**. Isolated two-net probe with unconstrained and exact V/H
single incidences (`two-net-probe-b.stdout`): all **8** failed,
**103.237755611s**. No candidate reached the final acceptance gate.

Further root-cause controls, retained verbatim:

- `tree-debug.stdout`: isolated VPWR complete tree fails.
- `edges-debug.stdout`: VPWR cell-to-cell edge succeeds in 0.016822557s;
  boundary attachment `(1,1380,10880)->(1,0,10880)` fails in 0.416973535s.
- `a-tree-debug.stdout`: isolated input tree also fails.
- `old-replay.stdout`: the inherited VPWR candidate's duplicated boundary
  attachment itself fails ordinary hard replay. It is not a valid base for a
  legal residual transformation.
- `stub-debug.stdout`: explicit VPWR met1 vertical stubs to y=10200/y=11560,
  horizontal continuations from those points, and horizontal lead-ins at
  y=10880 all fail the unchanged hard geometry checks.

These observations do **not** prove global unroutability. They establish only
that this bounded joint residual implementation found no legal candidate and
must not be published as a routing improvement. No checks were weakened and
no PDK, placement, fixture, oracle, or append-only historical result changed.

## Restored product verification

Final owned source and `tests/test_route.py` are byte-identical to
`d43c95f321`; `git diff --exit-code d43c95f321 -- <owned product/tests>`
returned zero. The experimental `residual.py` was removed. From
`packages/pijl-silicon` with `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`, and
`PYTHONDONTWRITEBYTECODE=1`:

```
uv run --no-project --with numpy --with scipy --with pytest \
  python -m pytest -q -p no:cacheprovider tests/test_route.py \
  -m 'not slow' --no-header
# 62 passed, 25 deselected in 20.95s
```

Raw output: `sky130_half_v1_f282_joint_residual/restored-tests.stdout`.
Final successor is evidence-only relative to inherited product. It is NOT
READY for a route-result or convergence claim and requires no product review
because no new product delta remains.

The DEF SHA256 above is freshly recomputed with `sha256sum` in this worktree;
it differs from the hash quoted in the earlier 4288 handoff, so the earlier
quoted hash is not used as a raw-backed value here.
