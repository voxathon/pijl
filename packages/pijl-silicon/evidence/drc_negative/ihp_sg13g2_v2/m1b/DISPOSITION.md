# IHP SG13G2 v2 M1.b successor disposition

Bound starting main: `fa8037620b58aa5b6f9e52526d6bfe5ac5ec6254`.
Fixture-validation tip: `fe86a41510`.

This bounded successor adds **one fixture for one previously uncovered source
rule, `M1.b`**. The IHP negative-corpus fixture count increases from 28 to 29
(6 v1, 22 v2, 1 M1.b successor). All earlier files remain byte-identical.
The only changed pre-existing path is the owned IHP-v2 test file, and its
change is append-only.

`IHP_M1_B_SPACING_V2_M1B` is the same `sg13g2_inv_1` plus two injected Metal1
boundaries as the passing control. The two 300 x 350 nm rectangles have a 100
nm vertical gap against the 180 nm minimum. Fresh pijl DRC reports exactly two
`M1.b` edge-region records and no other rule class. They exactly match the
established outside-proctor Magic observation in swarm/chatter commit
`193079ad9cbfd0c13552afd14621d9539d90fc4a`:

- `[1300,1670,1600,1750]`
- `[1300,1850,1600,1930]`

The GDS SHA-256 is
`bb7447f57ed5cbc79488320da249254e0b63ae8106d5718e5e97b23879dc5fab`.
No Magic process was launched. The historical observation is transcribed into
`magic_observation_193079ad9c.json` with an explicit note that no raw Magic log
was committed by the original read-only proctor run.

## Commands and results

Run from `packages/pijl-silicon`:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy \
  python designs/drc_negative/ihp_sg13g2_v2/m1b/generate_ihp_sg13g2_v2_m1b.py --check
# {"batch": "ihp-sg13g2-v2-m1b", "check": true, "fixtures": 1}

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy \
  python designs/drc_negative/ihp_sg13g2_v2/generate_ihp_sg13g2_v2.py --check
# {"batch": "ihp-sg13g2-v2", "check": true, "fixtures": 22}

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy \
  python designs/drc_negative/ihp_sg13g2_v2/m1b/verify_ihp_sg13g2_v2_m1b.py
# passed=1, pijl_by_rule={"M1.b": 2}, exact rule/integer-nm box match=true

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
  OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy --with pytest \
  python -m pytest -q -p no:cacheprovider \
  tests/test_drc_negative_ihp_v2.py \
  tests/test_drc_ihp.py::test_injected_metal1_spacing_matches_proctor_exact_boxes \
  tests/test_drc_negative.py
# 64 passed in 5.93s
```

The IHP-v2 file alone was also run before the checkpoint commit: **29 passed
in 3.17s**. This is a one-fixture corpus addition only; no stage, parity,
freeze, or sign-off claim is made.
