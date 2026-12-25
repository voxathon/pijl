# IHP default-schedule placement rows on main 778c4bd3b4

Execution evidence only; no stage, parity, score, sign-off or RV32E claim.
This is the exact 15-row remainder of the historical 99-row generic-ladder
matrix (eleven designs, three PDKs, seeds 0/1/2), not the separate 33-row
active-PDK seed-23 artifact matrix. Base commit:
`778c4bd3b45f13911f2245d65b0ef21f703effc5`.

## Result

**15/15 PASS; 0 FAIL; 0 unrun.** Every row executed two independent public
`place(load("ihp-sg13g2"), netlist, seed=N)` calls with the default annealing
schedule. Both results passed the independent `validity()` check (no errors),
recomputed HPWL matched the final history metric, and complete placement JSON
and DEF were byte-identical between calls. All 15 rows also have focused slow
pytest regressions in `test_place.py`; the separate row executions below are
not inferred from those tests.

Each row was run with the exact command recorded as `command` in its JSON row.
The common command form was:

```
PDK_ROOT=/opt/pdks PYTHONPATH=packages/pijl-silicon/src \
uv run --no-project --with numpy python \
  -m pijl_silicon.place.evidence.ihp_matrix \
  --base 778c4bd3b45f13911f2245d65b0ef21f703effc5 \
  --design DESIGN --seed SEED --output /tmp/ihp-matrix/DESIGN.SEED.json
```

The execution helper is committed in `ihp_matrix.py`. It exits nonzero on an
exception, illegality, JSON/DEF mismatch or HPWL inconsistency. Row output
contains the exact command, source/input SHA256, two full validity reports,
initial/final/recomputed metrics, die geometry, and JSON/DEF byte counts and
SHA256 digests. `/tmp` is ephemeral; the compact result ledger below preserves
the acceptance evidence without checking in generated design artifacts.

## Per-row results

`HPWL` is `2 * HPWL` in DBU; `Cmax` and `Cmean` use the existing
`pin_bbox_rudy_8x8` fixed-point scale of 1,000,000. `JSON SHA256` and
`DEF SHA256` identify the deterministic bytes produced by both calls. All
source JSON SHA256 values and both observations' complete metrics are produced
by rerunning the corresponding command above.

| Design | Seed | Cells | HPWL | Cmax | Cmean | JSON SHA256 | DEF SHA256 | Result |
|---|---:|---:|---:|---:|---:|---|---|---|
| ripple_adder_32 | 0 | 160 | 20330880 | 2150 | 781 | `b592e50d8b1ef92e7be1fa0490df232f9bd5d6a33cbbcf927ea0bbbc7e3d28e7` | `dfbca5116d7db4138fff60ed1645cd94615b179582094e59dff206936f0ba2e3` | PASS |
| ripple_adder_32 | 1 | 160 | 19392960 | 1992 | 745 | `e537d82f592dd4419b12504bb183e5cf101cd40e79a022ecfbaab6bf6f087241` | `18e7cc6e087ca29b19172a6e7ba77b0c4e5c1e7e72a85e1f562a00967ab3fa6f` | PASS |
| ripple_adder_32 | 2 | 160 | 20105280 | 1932 | 772 | `6a988c2843485f4d750ef0133aac247dabc63072513e0a446f884a3a54b7b9db` | `dbd3510020e9b01906b66585ef4068b574a56b152e78a416cb249a1cc6246c65` | PASS |
| mux_tree | 0 | 11 | 385920 | 919 | 157 | `c89d2c38bb05df7532f26fb34923fa4c7f53ef763da52ea43f4b8ff9d6d2432c` | `65c64e54c5aa779fa9ff79b9e0183c382f74ba7738fc98e448b58565b52e23a9` | PASS |
| mux_tree | 1 | 11 | 387480 | 1007 | 177 | `38f7cd8bf75f1666cf143c6bfa729745b9c372675a34bd231b04d187450f660c` | `3573d6abddc59752fd9df7d519896b6dc6dd4055c28fd761fa75b6bf3459c889` | PASS |
| mux_tree | 2 | 11 | 343080 | 1009 | 157 | `b49f521007617994562bb1f8834968ae9e126dd8c299ce4e74c203ae13d54a1c` | `18510773d0eda4ad16a021c06707745fb2b042fe2afd89702939d14cf637eca9` | PASS |
| decoder | 0 | 19 | 1002960 | 919 | 308 | `810d9a9385ea60a92f1d125e7d94f3f46068ea8afabd187e295809d210dca01a` | `ee1f4492346cac9828ae1b8488853b227c1c3997e0c9e5208ba20ac6a4cad999` | PASS |
| decoder | 1 | 19 | 1018800 | 1070 | 313 | `f0d4421e549f821fc7bba0e262decd54e3ac3623cb61c42f7dcce2f53d9d4f6c` | `1fae5c488aa5eb1c5a17b229e0556a809b5d0d0e57a4d2f052c00b25783773fa` | PASS |
| decoder | 2 | 19 | 1121280 | 1123 | 344 | `ab22c6d78e2b4cc1132405be5b197006add0bfb5efb2437b5ab09703ea5e4b09` | `4fd511e7337e8c15649f929d93c7c264fc01ca146512ba6e4b232bbc89c794ca` | PASS |
| alu | 0 | 242 | 17802120 | 1584 | 606 | `bb5c52092d3458fd8228bb51f525c76f3fd4504c80848d87c1f01ad535c79fff` | `c5a280768452356818e0cbdd8c2047da6458f3d242a8f60420cbab7353390cbb` | PASS |
| alu | 1 | 242 | 16927200 | 1734 | 576 | `d9d08604d2c78b0ed1f32a6de4f0e96857938ff6d6a53fefa58156583fbf53a6` | `fab137693a34e0664095721d136a756af82179a17bd0adaaa076f05eb7c1268e` | PASS |
| alu | 2 | 242 | 16653720 | 1559 | 567 | `113a89cf21c20ff9678a8dda0f5c5c9e9215f5a5b044c82c8489406a9d9162af` | `f0ff0931ce4e9efd51079d745886249ffa437844bcec422bb791e3d328a08061` | PASS |
| register_file | 0 | 840 | 228408960 | 4059 | 1115 | `bf96395db0782fa169f20b54e861c66da60bb68ae92a69594766683e0719e589` | `8a96618f64cca1e23c28f5e76832a1cf655249239456dfb07b3a5a0c2c1e2892` | PASS |
| register_file | 1 | 840 | 226958640 | 4268 | 1107 | `3693b7cb6b5efee97171c674d5c9ec5b12884fffa0fb6504e2940c49a758a787` | `c91cfeda90964ad17d11a084ac4fbef114e028d2a4b921f2c1c60fd97abfdbda` | PASS |
| register_file | 2 | 840 | 231439200 | 4265 | 1129 | `61c7cef74ea3e95c5240c8a4c23a7daefc3237cb843f353cd9d1a3a564f2936a` | `c9822cca6c44d4bae024d82e341e9a7cced2cd89b6c8b09cb69476701785dfe6` | PASS |

## Focused controls

From the repository root, using `PDK_ROOT=/opt/pdks` and
`PYTHONPATH=packages/pijl-silicon/src`:

```
uv run --no-project --with numpy --with pytest python -m pytest \
  'packages/pijl-silicon/tests/test_place.py::test_ihp_large_generic_ladder_is_legal_and_byte_deterministic' \
  -q --no-header -k 'mux_tree or decoder'
# 6 passed, 9 deselected in 10.89s

uv run --no-project --with numpy --with pytest python -m pytest \
  packages/pijl-silicon/tests/test_place.py -q --no-header -m 'not slow'
# 51 passed, 95 deselected in 26.86s
```

The other nine default-schedule regressions already existed on main. No
placement-engine correction was needed. No PDK, design, oracle, fixture,
score, SKIPPED.md or RUN-LOG.md file was changed.

## Core RUN-LOG handoff

On exact base `778c4bd3b45f13911f2245d65b0ef21f703effc5`, the previously
unrun IHP generic-ladder remainder is now **15/15 executed and PASS**, with
two legal and JSON/DEF-byte-identical placements per row. Combined with the
unchanged historical 84/84 completed rows, the historical matrix is **99/99
PASS, 0 FAIL, 0 unrun** (IHP 33/33). This closes only that execution-coverage
gap; it is not a new stage or parity claim. Use the committed
`place/evidence/IHP_DEFAULT_MATRIX_778C.md` ledger and `ihp_matrix.py` command
to reproduce individual rows. Preserve all unrelated RED results and gates.
