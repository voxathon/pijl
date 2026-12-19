# DEF route supply-count triage — route/9f07

Disposition: **route-owned stale signal-only metric expectation; narrow correction in progress**. Base: `5b090660d84f76a1fb7dedd373dbfb9b0bcdef92` (current main). No Magic/netgen/external oracle launched; no IO-owned test edited.

Exact reproduction from `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/silicon-route-9f07 \
uv run --project ../.. --frozen --group dev python -m pytest \
  -q -p no:cacheprovider \
  tests/test_def.py::test_actual_place_output_keeps_pin_geometry_through_route --tb=long
```

Result: **1 failed in 6.14 s**; `report.metrics["routed_nets"]` is 4 while `len(placed.nets)` is 2.

Cause: `route/__init__.py::_route_once` calls `route/supplies.py::explicit_supply_nets`, which deliberately appends real routed LEF POWER/GROUND terminals VDD/VSS and their external DIEAREA-edge ports. The metric `len(nets)` therefore honestly counts two input signal nets plus two physical supply nets. The source contract (`CONTRACTS.md` §6) requires extracted connectivity with no opens/shorts; dropping or excluding real routed supplies would be wrong. Historical commit `8c9808948886e797bcfd6475f1c8a9f4610a98de` introduced this behavior; `SLOW_TEST_TRIAGE_6C6B.md` records the same stale signal-only expectations.

Planned narrow correction: make `route_file` reconcile its returned routed-DEF metrics against the actual input DEF net names, raising `RouteError` on missing/extra/duplicate nets. This preserves all four real routed nets and makes the unchanged IO test pass for a source-faithful reason. Focused route regressions will verify both complete reconciliation and fail-closed mismatch behavior before a TESTED READY claim.
