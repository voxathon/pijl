# Wake1289 bounded salvage validation — exact emitted geometry

Owner: silicon-route/b53f  
Resume input: role/silicon-route/dbac committed WIP `6f5b0328b6aee49aa4be9f21165a4700a5ed9567`, salvage `75da4ed7ce`  
Base to restore for final NOT-READY tree: `e497a1f4d1999447d8dfb26961af83f1ff41d087`  
Binding acceptance bar: proctor inbox `5b1096060c`.

## Disposition

EVIDENCE-ONLY NOT READY. The salvaged exact-emitted-geometry check rejects the
full_adder/v2 negotiated candidate. It must not be accepted on the basis of
half_adder or same-net controls. The illegal-candidate/legal-detour negative
control is present in salvage `75da4ed7ce`; final source/tests are to be
restored because the complete focused adder selection does not pass.

No parked ripple_adder_4 run, frozen oracle/fixture edit, Magic/netgen run,
Stage-3 claim, readiness claim, sign-off, or publication was performed.

## Environment and commands

All Python commands used:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/uv-route-b53f \
uv run --project ../.. --frozen --group dev python ...
```

Pytest additionally used `-q -p no:cacheprovider tests/test_route.py` from
`packages/pijl-silicon`.

## Candidate measurements (salvage `75da4ed7ce`)

1. Negative/control smoke:

```
-k 'final_gate_rejects_illegal_emitted_segment_even_with_legal_detour or same_net_pin_ownership_does_not_turn_foreign_pin_into_access'
2 passed, 82 deselected in 0.59s
```

The negative control constructs a candidate whose stored M1 segment crosses a
foreign obstacle. It first proves `route_two` finds a legal detour, then proves
`validate_candidates` rejects the stored segment. Thus a detour cannot launder
illegal emitted geometry.

2. Exact focused four-adder selection:

```
-k 'half_adder_orders_constrained_terminal_nets or full_adder' --tb=short
4 failed, 80 deselected in 198.60s
```

Failures: half_adder v1 and v2 default route, full_adder seed23 two-net prefix,
and full_adder seed23 complete design. This is BEFORE/AFTER unchanged RED for
the ordinary public route entry point; the WIP only changes negotiated final
handling and does not make these exact tests green.

3. Forced negotiated half_adder controls, seed0, maximum 30 iterations:

| design | result | wall_s | wirelength_dbu | vias | routed_nets | iteration overuse | conflict pairs | resource overuse |
|---|---:|---:|---:|---:|---:|---|---|---|
| half_adder/v1 | PASS exact gate | 6.203220 | 188800 | 2 | 6 | 24,16,0 | 12,8,0 | 0,1,0 |
| half_adder/v2 | PASS exact gate | 6.084461 | 188800 | 2 | 6 | 24,16,0 | 12,8,0 | 0,1,0 |

The routed-net count is six because negotiated routing materializes explicit
supply nets; it is not the four-net default-test expectation.

4. Forced negotiated full_adder/v2 gf180mcu seed23, maximum 30 iterations:

| form | result | wall_s | wirelength_dbu | vias | routed_nets | iteration overuse | conflict pairs | resource overuse |
|---|---:|---:|---:|---:|---:|---|---|---|
| first two DEF nets | PASS exact gate | 121.794389 | 387460 | 9 | 4 | 32,16,16,0 | 16,8,8,0 | 0,0,0,0 |
| complete 8-net DEF | FAIL exact gate | 122.328803 | — | — | — | — | — | — |

Exact blocker:

```
negotiated final emitted-geometry check failed on __port/full_adder/2/0:
(9700, 10920, 10460, 11480) conflicts with VSS (8680, 9800, 9240, 22680)
```

This demonstrates that zero negotiated physical conflict pairs is not itself a
sufficient emitted-layout gate: static supply geometry still has to be checked.
The new check catches that conflict; acceptance is nevertheless blocked because
the complete candidate is not legal.

## Final-tree policy

Restore `src/pijl_silicon/route/__init__.py`,
`src/pijl_silicon/route/negotiate.py`, and `tests/test_route.py` byte-identically
to base `e497a1f4d1`. Preserve the candidate in commits `6f5b0328b6` and
`75da4ed7ce`, not in the final working tree. Run same-net controls and the full
non-slow route suite on that restored final tree and append their exact results
below before final handoff.
