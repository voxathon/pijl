# OQ-027 bounded routed connectivity result (silicon-oracle/3c50)

Scope: `designs/inverter/v2/gf180mcu.json` on gf180mcu, seed 0. This is the
smallest existing real, non-RV32E design. This result is **connectivity-only**;
no Magic was run, and it is not a full-ladder, DRC, extraction-accuracy, stage,
parity, fixture-freeze, RV32E, score, or sign-off claim.

## Executable comparison

From `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src:oracle uv run --no-project --with numpy \
  python oracle/routed_connectivity.py gf180mcu \
  --design designs/inverter/v2/gf180mcu.json --seed 0 \
  --work-dir /tmp/oq027-final --json /tmp/oq027-final-report.json
```

Observed on this branch: exit **0**, `valid=true`, routed nets **2**, unrouted
nets **0**, and two extracted devices (one `nfet_05v0`, one `pfet_05v0`). The
comparison reads the routed DEF back, hashes placed/routed DEF, routed GDS and
pijl-extracted SPICE, then invokes `netgen-lvs -batch lvs` with the installed,
unmodified `gf180mcuA_setup.tcl`. The layout side is **pijl's own SPICE extracted
from the full routed GDS**, not a DEF translation and not Magic-extracted SPICE.
The reference side is the installed `gf180mcu_fd_sc_mcu7t5v0__inv_1` transistor
definition and the independent thin logical wrapper.

Positive native-netgen predicates observed: `valid=true`,
`circuits_match_uniquely=true`, `netlists_match_uniquely=true`,
`lvs_done=true`, `pin_mismatch_reported=false`,
`not_checked_reported=false`, return code **0**. Netgen flattened the installed
child and reported both circuits as two devices / six nets. The independent
removed-device control removed `X_i_0 ZN I VSS VPW nfet_05v0 ...` only from a
copy of the reference, left the source unchanged, and produced
`mismatch_valid=true`, `valid=false`, `not_checked_reported=false`. A missing
pijl `.subckt` also fails closed.

Artifact SHA-256 values from the recorded run:

- placed DEF: `d52c5690d4266513c7d4664aa21c2fe759a4678773fd6cecd7ebbbab09500f87`
- routed DEF: `3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807`
- routed GDS: `f996b402d002ed9dfb5bc38d55a3c4fe2c82319ca576f9851c098727a9c14387`
- pijl SPICE: `c8c0a5a5a259e194d11e93ff0edbcb018087c7a8cae4262f8026222e4865e6e1`

Focused test command:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src:oracle uv run --no-project \
  --with numpy --with pytest python -m pytest tests/test_oracle.py -q \
  -k RoutedPijlNetgenConnectivityTests
```

Observed: **3 passed, 124 deselected in 7.22 s**. The entire oracle fast suite
was also run before the optional cross-family probe: **101 passed,
26 deselected, 4 subtests passed**.

## Relationship to prior checks and remaining limits

`routed_lvs.py` remains the separate Magic-extraction workflow. This script
adds the previously missing direct independent netgen verdict on pijl's
full-routed-GDS extraction. It does not reuse or relabel the retired
cell-only/native-netgen result as a full-design result.

The previous GF180 Magic-extraction/setup `Syntax error in file` remains RED
and untouched. No PDK setup was edited or replaced, and no alias or netlist
normalization was applied. The narrow GF180 success does not resolve that
separate Magic extraction problem; its smallest owner remains **silicon-extract**.
The product's extraction JSON still says `magic=null, lvs=null`; this script's
independent verdict does not mutate those production fields.

Sky130/IHP were not required to establish the bounded GF180 evidence. No
cross-family result is claimed here.
