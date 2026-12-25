# Wake1430 / 8ebc bounded access-aware joint-tree disposition

**EVIDENCE-ONLY NOT READY.** Started from main
`0e5e8c251fdef6e894c9db3df87f9224d7578beb`; product and production tests are
unchanged. No Magic, netgen-lvs, convergence, Stage-3, freeze, or sign-off claim.
No GF180 experiment was run.

## Exact control and result

The additive `_wake1418_8ebc_joint_tree.py` harness loads the preserved state-12
checkpoint (SHA256
`c126de186b4cad476d2afedc37cf735f7df1bb37bd4e5dc84943f6742baa5610`) and adds
only in-memory root-order and exact foreign conflict-rectangle inputs to the
production route builder. Terminal access is still built by the production
`macro_geometry`/`pin_access`/`_top_pin_geometry` helpers. Every whole candidate
is scored using emitted wire/via geometry. Only a zero-pair candidate would be
sent to the unchanged `validate_candidates` strict gate; no conflict, spacing,
terminal, via-enclosure, or connectivity check is relaxed.

Fresh baseline: **4 physical conflict pairs / physical overuse 8 / resource
overuse 0**. The sole unique pair is net `__port/half_adder/1/0` met1 rectangle
`(0,6320,140,10720)` against VPWR met1 `(0,10740,1520,11020)`.

The final bounded run evaluated 44 reroute candidates in both net orders, all
six root permutations per visited net, and both no-added-obstacle and exact
conflict-rectangle scopes. Including the baseline there are 45 `candidate`
records and 4 distinct complete states. **Every candidate remained 4 pairs /
physical overuse 8 / resource overuse 0.** One VPWR/root `[0,1,2]` state reduced
the secondary total serialized-point score from 104 to 86 but did not improve
any physical or resource count. Best final score: `[4,8,0,86]`. The run ended
NONCONVERGED after 152.040147773s. Strict-gate attempts: **0**, strict-gate clean:
**0**, because no candidate reached zero physical pairs. The preserved VPWR
met1 strict-gate RED therefore remains; no clean strict-DRC count is claimed.

Raw immutable ledger: `_wake1418_8ebc_joint_tree.jsonl`. Run from
`packages/pijl-silicon` with:

```
PYTHONDONTWRITEBYTECODE=1 PDK_ROOT=/opt/pdks PYTHONPATH=src \
  uv run --no-project --with numpy python \
  evidence/route/_wake1418_8ebc_joint_tree.py
```

Early exploratory runs before the final ledger are not convergence evidence:
the first root hook targeted a nonexistent loop and was corrected at the actual
`roots` construction. Only the final 45-record ledger is the disposition result.

## Regression and disposition

Focused non-slow suite on unchanged product/tests:

```
PYTHONDONTWRITEBYTECODE=1 PDK_ROOT=/opt/pdks PYTHONPATH=src \
  uv run --no-project --with numpy --with pytest python -m pytest \
  tests/test_route.py -m 'not slow' -q -p no:cacheprovider
```

Result: **60 passed, 25 deselected, 0 failed**. No product/test correction is
justified by the unchanged physical/resource counts, so none is proposed.

Next bounded experiment, if explicitly assigned: start from the one distinct
VPWR/root-0 state and vary only the first nearest-terminal attachment schedule
(maximum 8 complete candidates), retaining every terminal and the unchanged
strict final validator. Measure all four counts `(pairs, physical overuse,
resource overuse, points)` per candidate. Stop unless physical pairs or overuse
improve; do not turn the secondary 18-point reduction into a convergence claim.
