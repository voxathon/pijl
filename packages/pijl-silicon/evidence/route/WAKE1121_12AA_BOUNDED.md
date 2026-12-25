# Wake1121 bounded all-vertex tree result — 12aa

**EVIDENCE ONLY / NOT READY.** Exact assignment base:
`c1f1302e8853bbfde5fb517a44e0e2cb9a080fe0`. Earlier evidence checkpoint:
`a072212b0e`; source WIP: `005f1da90a`. Product and tests are restored to the
WIP byte state at `005f1da90a`; no fixture, oracle, design, or RUN-LOG edit.

## Original failure

```sh
cd packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/silicon-route-12aa \
uv run --project ../.. --frozen --group dev python -m pytest -q \
  -p no:cacheprovider tests/test_route.py \
  -k 'half_adder_orders_constrained_terminal_nets or full_adder_seed23' \
  --tb=short
```

Result: **4 failed, 79 deselected in 154.64 s**. GF180 half_adder/v1 and v2
fail net `__port/half_adder/1/0`; full_adder/v2 seed23 fails net
`__port/full_adder/3/0` in ordinary and constrained modes.

## Ordered hypothesis measurements

1. Source, supplies-first, reverse, and sorted DEF net orders did not resolve
   the hard routing failures. No retry/order workaround was accepted.
2. A direct hard-tree probe attaching every existing tree vertex completed
   three placements. This initial result was withdrawn after discovering it
   bypassed current shared-clearance/prior-via state.
3. `005f1da90a` adds all-vertex starts to the current A* wrapper and accounts
   for prior-path via pads. Existing controls passed (A* tie-break and
   same-net-via geometry: **2 passed, 81 deselected**). Half v1 still failed
   net 1; focused run was **1 failed, 2 passed, 80 deselected in 10.52 s**.
   Full seed23 still failed net 3 (**25.38 s ordinary, 26.48 s constrained**).
4. Bounded state-difference implementation selected the actual A* attachment
   instead of the loop's stale source key, initialized every vertex in the
   search frontier, retained a complete branch walk, and consolidated source/
   target candidates into one search. This was not a geometry or check
   relaxation. Full seed23 nevertheless still failed net 3 in **34.56 s
   ordinary and 34.36 s constrained**. No source or test assertion was changed
   to accommodate this result.

## Disposition

Reject the bounded all-vertex/state-difference hypothesis as a correction for
these REDs on current main. The latest experimental changes were reverted;
the final two hard-geometry controls again pass **2/81 deselected in 0.49 s**.
`005f1da90a` remains explicitly WIP NOT READY. A successor needs an explicit
new algorithmic direction and measured candidate/terminal blockage analysis,
not this tree-state retry. Parked GF180 ripple_adder_4/v2 seed23 was never run.
