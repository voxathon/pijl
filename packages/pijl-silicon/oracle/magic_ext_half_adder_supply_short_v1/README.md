# Retained GF180 half_adder raw-EXT supply-short observation v1

This directory preserves three **exact, unfiltered Magic 8.3.715 raw `.ext`
outputs**. They are real oracle input evidence for one historical RED routed
layout, not a generated replacement, passing fixture, physical acceptance,
DRC/LVS repair, or proctor sign-off. Files in this versioned observation are
append-only; a different observation must use a new versioned directory.

## Provenance

The bytes were copied without editing from silicon-oracle/fd24's fresh replay
on exact main `efa9194a631d6a6efe858fec35a16ad9f4d889ed` (diagnostic commit
`066afaed8336497720721ce38646d97c442a1d49`). The original transient source was
`$XDG_CACHE_HOME/oracle-fd24/replay-historical/evidence/work/raw-ext/`.
Enhanced and final independent replay directories had identical SHA-256 values
for all three files.

The replay used read-only `PDK_ROOT=/opt/pdks`, installed GF180 Ciel hash
`354ca965b3ea7bc881dc849e27f00d1e1d7a2376`, Magic 8.3.715, and the existing
checked-in physical-ladder input:

- GDS `oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.gds`, SHA-256
  `4ee04aeabaa2d52613b0da55b356fff52db43bf3ba8d4328c83404ddf1a39033`;
- routed DEF `oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.routed.def`,
  SHA-256 `75682dda9553ba91f29a9fc830e7f262caa95d9006262a58d129f817a04f614a`;
- mapped design `designs/half_adder/v2/gf180mcu.json`, SHA-256
  `cf81182b7fa9175b4f66ecdbec6f6c5ae6afa3d8931f56057185bcf7abc32992`.

The original replay command, run from `packages/pijl-silicon`, was equivalent
to the following portable command (its evidence output directory was fresh):

```sh
python3 oracle/physical_lvs_ladder.py \
  --gds oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.gds \
  --design designs/half_adder/v2/gf180mcu.json \
  --routed-def oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.routed.def \
  --evidence-dir "$W/replayed-evidence" --json "$W/replayed.json"
```

The independent result remains **RED and unchanged**: Magic DRC count 20,
`lvs_match=false`, `negative_control_detected=true`, and `valid=false`. The
raw EXT additionally reports one physical power/ground short. In
`half_adder.ext` line 120, `gf180mcu_fd_sc_mcu7t5v0__xor2_1_0/VSS` merges with
`gf180mcu_fd_sc_mcu7t5v0__and2_1_0/VDD`; line 121 merges that AND2 VDD node
with top-level `VSS`. Top-level VDD and VSS are not directly merged. This does
not weaken or replace the independent netgen mismatch or removed-device
negative control.

## Integrity and default test use

`PROVENANCE.json` records exact byte counts and SHA-256 hashes. The test
`MagicExtConnectivityTests.test_raw_ext_supply_short_and_historical_red` uses
this directory by default, checks the manifest hashes, and runs the unchanged
parser over all three exact inputs. `PIJL_PHYSICAL_INPUTS` may still explicitly
select an independently regenerated observation with the same `raw-ext/`
layout; the same real-input assertions then apply. Missing or empty input still
raises instead of passing. `test_no_short_and_unresolved_merge` and
`test_missing_raw_ext_fails_closed` remain the synthetic negative/fail-closed
controls and do not substitute for the real observation.

The current-main route blocker and historical orientation-table cause are
recorded in OQ-027. No route, product, PDK, DRC/LVS verdict, tolerance, or
fixture outside the oracle-owned paths is changed by retaining these bytes.
