# GF180 route acceptance ledger (role/silicon-route/60ee)

Evidence only. This is not a Stage-3, multi-PDK, parity, freeze, or proctor
sign-off claim. The independently tested baseline was exact main
`fbf42d0c804103b3e7acc514016595cc44847197`; every command used
`PDK_ROOT=/opt/pdks`. No router, geometry, pin, oracle, netgen predicate, PDK,
fixture, tolerance, skip, or append-only artifact was changed.

## Fresh deterministic place/route artifacts

From `packages/pijl-silicon`, with `PYTHONPATH=src`, the CLI `place` and
`route` commands were run on `inverter/v2/gf180mcu.json` at seed 0 and
`nand2/v2/gf180mcu.json` at seed 23. Exact SHA-256 results were:

| artifact | routed DEF | routed GDS |
|---|---|---|
| inverter | `3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807` | `f996b402d002ed9dfb5bc38d55a3c4fe2c82319ca576f9851c098727a9c14387` |
| NAND2 | `3efde0c31f2dfc6458218bb16f16b98858a1a1a3155fde0d47d710111194f09b` | `148b6a649b57acf8893bfffd094155f5eab3892984b75385137a34ce5863b2df` |

Inverter routed 2/2 nets with 0 vias and 8965 DBU wirelength. NAND2 routed
3/3 nets with 4 vias and 32570 DBU wirelength. These GDS hashes exactly match
the tested logical-top correction; the DEF hashes are unchanged.

## Strict Magic DRC and native netgen LVS controls

For each design the unmodified oracle was invoked as:

```text
python3 oracle/routed_lvs.py DESIGN --gds WORK/DESIGN.gds \
  --routed-def WORK/routed.def --evidence-dir WORK/evidence \
  --json WORK/lvs.json
```

Both commands exited **0**. Both reports had `valid=true`, `drc_clean=true`,
`child_lvs_match=true`, and strict `lvs_match=true`. The strict logical-top
comparisons had `circuits_match_uniquely=true`,
`netlists_match_uniquely=true`, `pin_mismatch_reported=false`, and
`pin_mismatch_rows=[]`. There is therefore **no remaining strict GF180
inverter or NAND2 top pin-table/LVS RED** in this reproduction.

The positive child comparisons matched uniquely: inverter had 2 devices/6
nets on each side and NAND2 had 4 devices/8 nets on each side. Positive
logical wrappers also matched uniquely. The deliberately removed-device
negative controls were evaluated mismatches, not passes: for both designs,
both child and logical-top damaged comparisons had `valid=false` and
`mismatch_valid=true`; `negative_control_detected=true` and
`top_negative_control_detected=true` in both reports.

Because the physical wrapper pins now already use logical names, the optional
separate DEF/LEF alias report has no bindings and records
`logical_connectivity_match=false` with its fixed text `explicit DEF/LEF
pin-alias connectivity comparison is RED`. This does not change the strict
positive verdict: the strict same-name top comparison is valid and each CLI
exit is 0. No alias or oracle predicate was altered to obtain that result.

## Focused route controls

```text
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_route.py -q -k gf180_full_adder_seed23_prefix --tb=short
```

Result: **1 passed, 53 deselected in 23.50 s**. The tested seed-23 three-part
fallback routes both real prefix nets; there is **no remaining seed-23 RED**
in this focused control.

```text
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_route.py -q -m 'not slow' --tb=short
```

Result: **33 passed, 21 deselected in 19.91 s**.

The logical-top emission and physical pin-access controls were also rerun:

```text
-k 'gf180_gds_uses_logical_top_ports_and_preserves_child_names or
    real_gf180_gds_has_six_source_backed_labels or
    gf180_nand2_routed_m1_reaches_real_a1_a2_pin_rectangles'
```

Result: **3 passed, 51 deselected in 15.88 s**.

## Disposition

No real route-owned regression remains in the requested acceptance controls,
so no source correction or further routing search is justified. This commit
adds only this exact acceptance ledger. The baseline's 17 skips and all
previously recorded REDs outside these controls remain untouched.
