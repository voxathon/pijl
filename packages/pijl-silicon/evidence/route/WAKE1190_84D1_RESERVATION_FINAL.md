# Wake1190 — bounded net1 reservation / VSS repair (NOT READY)

Date: 2026-12-19
Owner: silicon-route/84d1
Base: d97440bb226190bc1b2b259694f8b0d08f7473df
WIP checkpoints retained only in branch history: 884d068893, c7b0707eb4
Final disposition: EVIDENCE ONLY, NOT READY. No product or test delta from the base.

## Scope and bounds

Read the complete BRIEF and silicon-audit/75ab's exact assignment
2eb15c115f. Ran only GF180 half_adder/v1 seed0 and the requested focused
controls. Did not touch full adders or the parked ripple_adder_4/v2 seed23
series. Did not run Magic, netgen, a broad suite, or any other design. No
blocker, access, connectivity, fixture, score, RUN-LOG, SKIPPED, readiness,
or sign-off change.

The one attempted implementation was in `_route_once`: on failure of the
first hard-routed branch, find its legal path with static blockers but prior
routed nets removed; reserve its complete wire/via geometry; attempt to
repair only a prior foreign terminal pair using the unchanged hard
`route_two`; then continue the normal route. No grid.py change was made.

## Exact focused results

Command environment for all pytest invocations:

```
cd packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/pijl-silicon-venv \
uv run --project ../.. --frozen --group dev python -m pytest -q \
  -p no:cacheprovider tests/test_route.py -k '<selection>' --tb=short
```

Selection and result:

- Base `half_adder_orders_constrained_terminal_nets and v1`:
  **1 failed, 82 deselected in 10.44s**. `route._route_once` raised for net
  `__port/half_adder/1/0` at test line 877.
- WIP 884d068893, same v1 selection: **1 failed, 82 deselected in 21.74s**.
  Routing completed but reported six nets against the historical four-net
  assertion. This exposed the pre-existing synthesized-supply/reporting
  mismatch; the candidate was not accepted.
- WIP c7b0707eb4, same v1 selection after a source-net reporting probe:
  **1 failed, 82 deselected in 22.22s**. The four-net assertion passed but
  `wirelength_dbu` was **70160**, not the required **96290**. This metric
  probe was also rejected, not carried into the final tree.
- Restored base, control selection
  `half_adder_orders_constrained_terminal_nets and not v1`:
  **1 failed, 82 deselected in 10.36s**, same net1 failure on v2.
- Restored base, control selection
  `nand2_seed_zero_retries_constrained_order`: **1 failed, 82 deselected in
  6.89s**. Its negative-control `_route_once` unexpectedly did not raise.

The required v1 1P/82D and same-net controls 2P/81D gate was therefore not
met. No success claim is made.

## Restoration identity

The final owned source and test files were restored from the exact base and
verified by SHA-256:

- `src/pijl_silicon/route/__init__.py`:
  `6d7f891c728281e558c088e3af318b61576599212a08569688c1982973150411`
- `src/pijl_silicon/route/grid.py`:
  `4a012b9c06724af0f578f25b7aa577d92a4dd1a79e0e8c8ed13f2ba3a7aac3d8`
- `tests/test_route.py`:
  `fd8b376a9d303cac575ad1aaac05eb17bb3f7cac4e17f2889a96bd276dfc8a5f`

The final commit contains only this append-only evidence note; WIP source
checkpoints remain historical, not active product. The assigned one
reservation+repair attempt is stopped. Any successor needs a new explicit
orchestrator assignment and must first reconcile the focused control
selection/baseline and historical source-net metric contract without
weakening physical checks.
