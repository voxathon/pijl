# GF180 logical top-level pin emission evidence

This is bounded route evidence, not a Stage-3, DRC/LVS parity, freeze, or
proctor sign-off claim.  All commands used `PDK_ROOT=/opt/pdks` and
`PYTHONPATH=src` from `packages/pijl-silicon`.

## Baseline on main `c86eed129d53331845db295c545a609a0ea3191e`

Fresh CLI place/route runs used inverter seed 0 and NAND2 seed 23 on the
unchanged `v2/gf180mcu.json` designs.  The routed DEF PINS were already
`inverter: a,y` and `nand2: a,b,y`; installed child ports remained
`inv_1: I,ZN` and `nand2_1: A1,A2,ZN`.

Running `oracle/routed_lvs.py` for each design exited 1.  Magic DRC and child
LVS passed, and logical connectivity and explicit alias controls passed, but
strict `logical_top.valid` was false.  Exact `pin_mismatch_rows` were:

- inverter: `[{"layout": "y", "reference": "ZN"}, {"layout": "a", "reference": "I"}]`
- NAND2: `[{"layout": "a", "reference": "A1"}, {"layout": "b", "reference": "A2"}, {"layout": "y", "reference": "ZN"}]`

Baseline GDS SHA-256 values were inverter
`33a8dde89bb0e2e396c33c50ca66c1cd185f773d5b2edeb02b2d6aafd50c4a73`
and NAND2
`0c1e5895b8316684392c4e665d9d8e650184a202daef0283982e41ff27b3`.
The emitted wrappers used primitive names, proving the defect was confined
to route-owned top-level TEXT emission.

## Correction and focused tests

`write_routed_gds` now leaves GF180 logical top DEF pin names unchanged while
copying installed children unchanged.  The established explicit sky130
connectivity-derived spelling path is unchanged.  There is no case fold or
renaming of arbitrary user ports.

Focused emission and connectivity tests:

```text
pytest tests/test_route.py -q -k 'gf180_gds_uses_logical_top_ports_and_preserves_child_names or real_gf180_gds_has_six_source_backed_labels or gf180_nand2_routed_m1_reaches_real_a1_a2_pin_rectangles'
3 passed, 51 deselected in 10.04s

pytest tests/test_route.py -q -m 'not slow'
33 passed, 21 deselected in 15.92s
```

## Corrected strict positive/negative oracle results

The same fresh CLI commands and unchanged oracle were rerun after the source
correction.  Both invocations exited 0.  For both designs, `valid`,
`drc_clean`, `child_lvs_match`, `lvs_match`, `negative_control_detected`, and
`top_negative_control_detected` were all true.  `logical_top.valid` was true,
`netlists_match_uniquely` and `circuits_match_uniquely` were true, and
`pin_mismatch_reported` was false.  Each deliberately removed-device logical
top control remained an evaluated mismatch: `valid=false`,
`mismatch_valid=true`, and `pin_mismatch_reported=true`.

Corrected GDS SHA-256 values were inverter
`f996b402d002ed9dfb5bc38d55a3c4fe2c82319ca576f9851c098727a9c14387`
and NAND2
`148b6a649b57acf8893bfffd094155f5eab3892984b75385137a34ce5863b2df`.
Routed DEF hashes remained inverter
`3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807`
and NAND2
`3efde0c31f2dfc6458218bb16f16b98858a1a1a3155fde0d47d710111194f09b`.

Magic extracted the corrected interfaces as:

```spice
.subckt inverter a y VDD VSS VNW VPW
Xgf180mcu_fd_sc_mcu7t5v0__inv_1_0 VSS y a VDD VNW VPW gf180mcu_fd_sc_mcu7t5v0__inv_1

.subckt nand2 a b y VDD VSS VNW VPW
Xgf180mcu_fd_sc_mcu7t5v0__nand2_1_0 VDD VSS y a b VNW VPW gf180mcu_fd_sc_mcu7t5v0__nand2_1
```

The strict comparison log contains `Circuits match uniquely.` and `Netlists
match uniquely.` for both logical wrappers.  No fixture, PDK file, tolerance,
oracle expectation, alias expectation, negative reference, skip, or unrelated
route behavior was changed.
