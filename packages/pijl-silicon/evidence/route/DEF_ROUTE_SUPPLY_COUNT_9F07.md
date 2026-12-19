# DEF route supply-count disposition — route/9f07

**EVIDENCE-ONLY / NOT READY; IO-owned stale test, route product restored byte-identical to base.** Base/current main: `5b090660d84f76a1fb7dedd373dbfb9b0bcdef92`. Evidence checkpoint: `6230c4bb30`. No Magic/netgen/external oracle was launched; `tests/test_def.py`, designs, fixtures, oracle and PDKs were not edited.

## Exact reproduction

From `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/silicon-route-9f07 \
uv run --project ../.. --frozen --group dev python -m pytest \
  -q -p no:cacheprovider \
  tests/test_def.py::test_actual_place_output_keeps_pin_geometry_through_route --tb=long
```

Result: **1 failed in 6.14 s**, `report.metrics["routed_nets"] == 4` versus `len(placed.nets) == 2`.

Control on identical base:

```sh
# same environment prefix
python -m pytest -q -m 'not slow' -p no:cacheprovider tests/test_route.py --tb=short
```

Result: **58 passed, 25 deselected in 20.73 s**.

## Exact ownership finding

The input `designs/inverter/v1/generic.json` has two SIGNAL nets and top pins a/y. `route/__init__.py::_route_once` deliberately calls `route/supplies.py::explicit_supply_nets`, which adds real LEF POWER/GROUND terminals VDD/VSS and external DIEAREA-edge ports. All four are physically routed. Removing supply nets/ports or excluding them from physical connectivity would violate `CONTRACTS.md` §6 (no opens/shorts). Commit `8c9808948886e797bcfd6475f1c8a9f4610a98de` introduced this required behavior; `SLOW_TEST_TRIAGE_6C6B.md` independently records the same stale signal-only expectations.

A narrow metric-only source experiment was tested and **rejected/reverted**, not retained. The unchanged IO test then fails at line 213: routed DEF has **4 pins versus `len(placed.pins) == 2`**. Thus the test explicitly requires routed output to discard synthesized external VDD/VSS ports. No honest route-only metric correction can make both assertions pass while preserving real physical supply routing.

Focused experiment command (same environment prefix):

```sh
python -m pytest -q -p no:cacheprovider \
  tests/test_def.py::test_actual_place_output_keeps_pin_geometry_through_route \
  tests/test_route.py -m 'not slow' --tb=short
```

Result with the rejected experiment: **2 failed, 59 passed, 25 deselected in 27.64 s**: IO pin-count assertion above and one new negative-test construction issue. All source/test changes were restored from `6230c4bb30`; this evidence file is the sole remaining delta.

## Required owner and correction

**silicon-io owns `tests/test_def.py` and must update its signal-only route expectations.** Preserve its existing original-pin geometry and DEF second-pass round-trip assertions, but expect two original signal nets plus VDD/VSS in `report.nets`/routed DEF, `routed_nets == 4`, and original pins a/y plus external supply pins VDD/VSS. Do not weaken any pin geometry, connectivity, route obstruction, DRC/LVS or round-trip check. Route product and route tests remain exact base bytes; no TESTED READY or stage claim is made.
