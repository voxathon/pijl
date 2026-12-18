# GF180 exact-GDS disposition evidence

Bounded route-owned evidence for the two stale extraction exact-GDS SHA
assertions. This is not a Stage-3, ladder, DRC/LVS parity, fixture-freeze, or
proctor sign-off claim. No router, extraction, test, PDK, oracle, tolerance,
skip, or design source was changed while producing this evidence.

## Exact source and initial REDs

The independent regeneration source was exact current main
`a6a46493179339ac27c020513d428e0fd830e26c`, tree
`5857250f21c66347d10c1001a14a4234fa565771`. Every command below used
`PDK_ROOT=/opt/pdks`; the installed GF180 version selected by the unchanged
oracle was `354ca965b3ea7bc881dc849e27f00d1e1d7a2376` (`gf180mcuA`).
Magic was `/usr/local/bin/magic` 8.3.715 and netgen was `/usr/bin/netgen-lvs`.

Before producing evidence, the unchanged focused extraction assertions were
run from `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src \
  uv run --no-project --with numpy --with scipy --with pytest \
  python -m pytest tests/test_extract.py -q \
  -k 'seed23_nand2_via1_connects_child_pin_labels or seed0_inverter_exact_artifact_regression' \
  --tb=short
```

Result: `2 failed, 59 deselected in 8.64s`. Both failures stopped only at the
exact-GDS SHA assertion, before extraction. The actual values were the new
values below. The extraction tests remain untouched in this route-owned
change.

## Two independent clean-archive regenerations

For each `N` in `1 2`, a fresh `/tmp/route6b79-oracle-$N` was populated with
`git archive a6a46493179339ac27c020513d428e0fd830e26c`. No worktree file or
output from another run was used. From each archive's
`packages/pijl-silicon`, with `W=/tmp/route6b79-oracle-$N`, `D` equal to
`inverter` or `nand2`, and `SEED` respectively `0` or `23`, the commands were:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src \
  UV_PROJECT_ENVIRONMENT=/tmp/route6b79-oracle-venv-$N \
  uv run --no-project --with numpy --with scipy --with pytest \
  python -c 'import sys; from pijl_silicon.cli import main; raise SystemExit(main(sys.argv[1:]))' \
  place designs/$D/v1/generic.json --pdk gf180mcu --seed $SEED \
  --def $W/work/$D/placed.def --json $W/work/$D/place.json

PDK_ROOT=/opt/pdks PYTHONPATH=src \
  UV_PROJECT_ENVIRONMENT=/tmp/route6b79-oracle-venv-$N \
  uv run --no-project --with numpy --with scipy --with pytest \
  python -c 'import sys; from pijl_silicon.cli import main; raise SystemExit(main(sys.argv[1:]))' \
  route $W/work/$D/placed.def --pdk gf180mcu --seed $SEED \
  --def $W/work/$D/routed.def --gds $W/work/$D/$D.gds \
  --json $W/work/$D/route.json
```

Two additional clean archives were also regenerated independently before the
oracle runs. All four independently generated inverter GDS files compared
byte-for-byte equal, as did all four NAND2 files. The two preserved oracle-run
pairs were additionally checked with `cmp` and are both included here under
`run1/` and `run2/`.

| design | stale expected GDS SHA-256 | independently regenerated GDS SHA-256 |
|---|---|---|
| inverter | `33a8dde89bb0e2e396c33c50ca66c1cd185f773d5b2edeb02b2d6aafd50c4a73` | `f996b402d002ed9dfb5bc38d55a3c4fe2c82319ca576f9851c098727a9c14387` |
| NAND2 | `9d14e0089c871f2c24fcfb949e3af9e2daeb2caed607effaa42179ec8fb69ab5` | `148b6a649b57acf8893bfffd094155f5eab3892984b75385137a34ce5863b2df` |

Both regenerated inverter GDS files were 1,451,340 bytes; both NAND2 files
were 1,452,530 bytes. Routed DEF SHA-256 values were unchanged and identical
across runs: inverter
`3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807`,
NAND2
`3efde0c31f2dfc6458218bb16f16b98858a1a1a3155fde0d47d710111194f09b`.
The only intended physical delta is the route-owned logical `a`/`y` wrapper
TEXT emission; installed child `I`/`ZN` and `A1`/`A2`/`ZN` labels and route
geometry remain present.

Inverter routed 2/2 nets with 0 vias and 8965 DBU wirelength. NAND2 routed
3/3 nets with 4 vias and 32570 DBU wirelength.

## Strict Magic DRC and netgen positive/negative controls

For each of the four fresh artifacts, from its own clean archive, the
unchanged oracle was invoked as follows. Its source is preserved verbatim as
`routed_lvs.py.source`, SHA-256
`811f056631db9632ec8937ef3cb89a12083dce695f0319d746fc828a875acac3`.

```sh
PDK_ROOT=/opt/pdks python3 oracle/routed_lvs.py $D \
  --gds $W/work/$D/$D.gds \
  --routed-def $W/work/$D/routed.def \
  --evidence-dir $W/work/$D/evidence \
  --json $W/work/$D/lvs.json
```

All four invocations exited **0**. For each run and design, the full copied
`lvs.json` and the compact `bounded-summary.json` establish:

- `valid=true`, `drc_clean=true`, `child_lvs_match=true`, and strict
  `lvs_match=true`;
- positive child and logical-top comparisons both `valid=true` and
  `netlists_match_uniquely=true`;
- strict logical-top `pin_mismatch_rows=[]` and
  `pin_mismatch_reported=false`;
- `negative_control_detected=true` and
  `top_negative_control_detected=true`;
- each removed-device child/top comparison is a completed native mismatch:
  `valid=false`, `mismatch_valid=true`, and `not_checked_reported=false`;
- the independent positive reference remained byte-unchanged during negative
  generation (`source_unchanged=true`).

The removed devices were inverter
`X_i_0 ZN I VSS VPW nfet_05v0 W=8.2e-07 L=6e-07` and NAND2
`X_i_1 net_0 A2 VSS VPW nfet_05v0 W=8.2e-07 L=6e-07`.
The negative references were generated by the unchanged oracle, not by
editing PDK data or accepting an unchecked result. Native Magic DRC and
extraction logs, netgen comparison logs/stdout, generated positive/negative
references, and full reports are retained under each
`runN/DESIGN/evidence/`; JSON-internal paths identify their original temporary
locations, while the copied relative layout is otherwise unchanged.

## Disposition

Every requested determinism and physical positive/negative control passed in
both independent oracle runs. No route defect was reproduced, so no route
source correction is justified. The two old SHA values are stale after the
intended logical wrapper TEXT change; the full new values above are supported
for the separate extraction-owner expectation update. This commit does not
edit those assertions and makes no broader stage/ladder/parity/sign-off
claim.
