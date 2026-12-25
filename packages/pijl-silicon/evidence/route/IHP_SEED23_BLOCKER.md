# IHP hard-route seed23 follow-up (route/361b)

Base and preserved product SHA: `8c9808948886e797bcfd6475f1c8a9f4610a98de`.

Reproduced from `packages/pijl-silicon` with `PDK_ROOT=/opt/pdks`,
`PYTHONPATH=src`, and `PYTHONDONTWRITEBYTECODE=1`:

```
uv run --no-project --with numpy --with pytest python -m pytest \
  tests/test_route.py -q -k 'seed_rotated_path_root and ihp'
```

Result: **1 failed**. `test_seed_rotated_path_root_is_first_reported_terminal`
raises `RouteError: net __port/nand2/2/0 cannot reach ('PIN', 'b') without
crossing LEF OBS, another pin, or a prior net` for
`designs/nand2/v3/ihp-sg13g2.json`, seed 23. The failure occurs after explicit
hierarchical supply synthesis, not in supply-overlap rejection.

Full regression control:

```
uv run --no-project --with numpy --with pytest python -m pytest \
  tests/test_route.py -q -m 'not slow'
```

Result: **43 passed, 1 failed, 23 deselected**; the sole failure is the focused
IHP seed23 case above. GF180 and sky130 members of that test pass. The half23
supply-overlap guard remains enabled and was not weakened.

A source-order-only experiment (route synthesized POWER/GROUND nets after all
signal nets) was tried and rejected: the same IHP seed23 failure remained.
That experiment was fully reverted. No product change survived, no route or
connectivity predicate was relaxed, and no fixture, tolerance, score, PDK,
protected artifact, stage, parity, or sign-off claim was changed.

At the final check, `role/silicon-place/888b` still had no committed
orientation/origin correction available to consume. The next admissible
experiment is to rerun these exact controls on top of that tested place fix;
do not bypass the newly represented supply terminal blockers to restore the
old signal geometry.
