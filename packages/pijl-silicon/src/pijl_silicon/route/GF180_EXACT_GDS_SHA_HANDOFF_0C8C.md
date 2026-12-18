# GF180 exact-GDS SHA reproduction handoff (role/silicon-route/0c8c)

Evidence only; no Stage-3, parity, freeze, or proctor sign-off claim. The
reproduction was made from exact main
`9d9b16780fc83d2a189908c5d51eb7683124bc5e` with `PDK_ROOT=/opt/pdks` and
`PYTHONPATH=src` from `packages/pijl-silicon`. No route product source,
extraction source, test, oracle, PDK, design, fixture, tolerance, skip, or
output-slew artifact was changed.

## Exact current-main RED reproduction

The focused unchanged extraction assertions were run once:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src \
  uv run --no-project --with numpy --with scipy --with pytest \
  python -m pytest tests/test_extract.py -q \
  -k 'seed23_nand2_via1_connects_child_pin_labels or seed0_inverter_exact_artifact_regression' \
  --tb=short
```

Result: **2 failed, 59 deselected in 8.26 s**. Both assertions stopped at the
GDS SHA comparison, before extraction:

| design | unchanged expected SHA-256 | generated SHA-256 |
|---|---|---|
| NAND2 seed 23 | `9d14e0089c871f2c24fcfb949e3af9e2daeb2caed607effaa42179ec8fb69ab5` | `148b6a649b57acf8893bfffd094155f5eab3892984b75385137a34ce5863b2df` |
| inverter seed 0 | `33a8dde89bb0e2e396c33c50ca66c1cd185f773d5b2edeb02b2d6aafd50c4a73` | `f996b402d002ed9dfb5bc38d55a3c4fe2c82319ca576f9851c098727a9c14387` |

These are exactly the independently regenerated values in
`GF180_EXACT_GDS_DISPOSITION_EVIDENCE/README.md`. Its two clean-archive runs
retain deterministic artifacts and strict Magic DRC/native netgen positive and
negative controls. The SHA delta followed route commit `f703cbf13a`, which
preserves logical wrapper `a`/`b`/`y` TEXT while installed child primitive
labels remain unchanged. Reverting or otherwise altering that validated label
emission to recover stale bytes is not justified.

## Focused route controls on the same tree

Logical-label and physical-connectivity controls:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src \
  uv run --no-project --with numpy --with scipy --with pytest \
  python -m pytest tests/test_route.py -q \
  -k 'gf180_gds_uses_logical_top_ports_and_preserves_child_names or real_gf180_gds_has_six_source_backed_labels or gf180_nand2_routed_m1_reaches_real_a1_a2_pin_rectangles' \
  --tb=short
```

Result: **3 passed, 51 deselected in 15.03 s**.

The owned non-slow route suite used:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src \
  uv run --no-project --with numpy --with scipy --with pytest \
  python -m pytest tests/test_route.py -q -m 'not slow' --tb=short
```

Result: **33 passed, 21 deselected in 16.54 s**. No output-slew command or
comparison was run, and both output-slew REDs remain untouched.

## Disposition and owner handoff

There is no new route-owned correction in this evidence-only commit. The two
RED expectations are stale relative to the source-faithful logical-wrapper
TEXT correction, not evidence of a newly reproduced route geometry or label
defect. The already-tested extraction-owner tip
`581af5c1b0eeabbb9c737dbf409e0959b272b563` updates exactly those two SHA
literals to the generated values above and preserves logical-port extraction
expectations; its handoff reports the full extraction suite as 65 passed.
That separate tip is cited as a handoff, not rerun or claimed as this role's
work. This route commit deliberately does not edit the extraction assertions.
