# GF180 extracted-inverter output-slew disposition (append-only evidence)

This is diagnostic evidence only, not a tolerance/parity/stage claim or sign-off.
No STA correction is justified by these controls. The two REDs remain visible.

## Exact baseline on main c86eed129d53331845db295c545a609a0ea3191e

From `packages/pijl-silicon`, with `PYTHONPATH=src PDK_ROOT=/opt/pdks`:

```
uv run --no-project --with numpy python oracle/extracted_sta_ngspice.py \
  evidence $XDG_CACHE_HOME/sta-f444-evidence \
  --json $XDG_CACHE_HOME/sta-f444-evidence/comparison.json
```

Exit 1, no simulation errors. Exact mismatches:

| transition / field | candidate ps | reference ps | candidate-reference ps |
| --- | ---: | ---: | ---: |
| fall output_slew_s | 83.57973820733775 | 73.29578591341004 | 10.283952293927712 |
| rise output_slew_s | 201.2616757047231 | 176.39208551942406 | 24.869590185299056 |

The same generated driver load is 5.033891042 fF (3.743 fF external plus
1.290891042 fF wire), one driver and zero sinks. The installed Liberty
`slew_derate_from_library` is 0.5. Full-path delay errors are separately small
but are not hidden or reclassified here.

Focused existing controls:

```
uv run --no-project --with numpy --with pytest python -m pytest tests/test_sta.py -q \
  -k 'gf180_extracted_output_slew_red_is_not_an_rc_graph_mismatch or gf180_output_slew_comparison_uses_a_different_cell_model'
# 2 passed, 67 deselected in 56.99 s

uv run --no-project --with numpy --with pytest python -m pytest tests/test_sta.py -q
# 69 passed in 130.19 s
```

The suite deliberately retains the exact output-slew failures inside the first
control; it is not a claim that the mismatch disappeared.

## Source-faithful SPICE isolation controls

Starting with the generated `reference.cir`, only the explicit extracted
transistor `ad/pd/as/ps` parameters were removed. Wiring, sources, stimulus,
loads, models and the transistor geometry were untouched. Measured ZN 30/70
slews were exactly unchanged:

| control | fall ps | rise ps |
| --- | ---: | ---: |
| original extracted SPICE | 73.29578372696324 | 176.3920832638568 |
| no ad/pd/as/ps | 73.29578372696324 | 176.3920832638568 |

The tiny differences from the stored JSON values are file interpolation /
reporting only and do not affect this identity. The installed PDK wrappers
pass these values to the MOS instance; junction geometry is therefore not the
cause of this particular measured slew difference.

A second scratch control removed all generated wire `R_`/`C_` devices, moved
the exact external CLOAD to ZN, and drove the DUT directly from the stimulus.
It still gave fall 69.83935370276843 ps and rise 168.0340435027638 ps at ZN
30/70. Wire RC is also not the source of the remaining candidate/reference
cell-output slew disagreement.

The existing independent no-wire controls at identical 20 ps ramp and 3.743 fF
load already give explicit junction SPICE vs installed SPICE inv_1:
fall 57.78429014206637 vs 57.69819341864334 ps and rise
138.8633641474729 vs 138.53491579829063 ps. These controls show junctions
are correctly passed in isolation, but do not justify changing Liberty,
extraction geometry, thresholds or tolerance.

## Disposition and handoff

The remaining error is between the Liberty characterized transition-table
model and the independent ngspice waveform for different transistor-model
instances. There is no demonstrated source-faithful missing junction load to
add to STA: doing so would double count an already controlled extracted model
or fit the table to this waveform. A source-faithful follow-up requires the
silicon-oracle owner to compare the installed GF180 inv_1 transistor deck,
Liberty characterization slew semantics, and threshold crossing semantics at
the same effective CLOAD and input ramp. silicon-extract should only act if
that review demonstrates a specific missing electrical parameter in
`parasitics.json`; none is demonstrated here. Do not change oracle expectations
to conceal the preserved REDs.

## Fresh-main source-topology controls (agent 724f)

Baseline is `fbf42d0c80` with oracle logical-port binding `ea0b53cf5e`.
`git archive fbf42d0c80 packages/pijl-silicon` was executed with
`PDK_ROOT=/opt/pdks PYTHONPATH=src`; the candidate and oracle both returned
valid and the comparison exited 1. Exact remaining REDs are:

| field | candidate ps | reference ps |
| --- | ---: | ---: |
| fall.output_slew_s | 83.57973820733774 | 73.29578591341004 |
| rise.output_slew_s | 201.2616757047231 | 176.39208551942406 |

The installed header retains 30/70 slew thresholds and 0.5 library slew
derate; `driver_waveform_default_rise` is a 100 ps PWL ramp at the 20 ps table
axis. These facts support the existing lookup semantics and no derate edit.

Three full-RC ngspice controls changed only the transistor model, retaining
all generated RC elements, sources, stimulus, loads and terminals:

| model | fall ps | rise ps |
| --- | ---: | ---: |
| original extracted SPICE | 73.29578372696324 | 176.3920832638568 |
| extracted, only ad/pd/as/ps removed | 59.513521631972544 | 143.0426104563603 |
| installed inv_1 subcircuit | 59.513521631972544 | 143.0426104563603 |

The tiny file-interpolation differences from stored JSON reference values are
not tolerance changes. The no-junction and installed controls agree to machine
precision at the measured crossings. An additional ideal-wire installed-cell
control at the actual driver load 4.0359454268 fF gives fall
59.512520987129 ps and rise 143.04138548965764 ps.

These controls identify explicit extracted junction areas/perimeters as the
physical mechanism that makes the ngspice output slower than the installed
cell model under this deck. They do **not** identify a defect in Liberty table
interpolation, slew×load lookup or library derate, and do not justify adding
junctions to STA. Earlier ideal-wire controls used different connections and
must not be conflated with this full-RC control.

The remaining missing physical/model fact is whether the Magic-derived
transistor junction areas/perimeters (and associated simulator options) are
the authoritative electrical characterization structure corresponding to the
Liberty tables. That correspondence has not been established. Resolve it at
the device-characterization boundary; do not fit a threshold ratio, modify
PDK sources, change extraction, or relax OQ-017. Both REDs remain RED.

## Current-main acceptance reproduction (agent 595e)

Exact base `2b0b9117b2ebea3ed0972192e93928fdfb4ec4a8` was rerun without a
clean archive because no product or oracle files were modified. From
`packages/pijl-silicon`, with `PYTHONPATH=src PDK_ROOT=/opt/pdks`:

```
uv run --no-project --with numpy python oracle/extracted_sta_ngspice.py \
  evidence $XDG_CACHE_HOME/sta595e-current \
  --json $XDG_CACHE_HOME/sta595e-current/comparison.json
# exit 1; candidate_valid=true, oracle_valid=true

uv run --no-project --with numpy --with pytest python -m pytest tests/test_sta.py -q \
  -k 'gf180_extracted_output_slew_red_is_not_an_rc_graph_mismatch or gf180_output_slew_comparison_uses_a_different_cell_model'
# 2 passed, 68 deselected in 96.31 s
```

Only the same two errors remain: fall `83.57973820733774` versus
`73.29578591341004` ps and rise `201.2616757047231` versus
`176.39208551942406` ps. The deterministic regenerated GDS SHA256 is
`f996b402d002ed9dfb5bc38d55a3c4fe2c82319ca576f9851c098727a9c14387`.
Both cell-arc lookups are in bounds. At the actual output load
`4.0359454268 fF` and input slew `20.00218042439354 ps`, the installed
inv_1 raw transition values are `167.1594764146755` and
`402.5233514094462` ps; the source-declared single `0.5` derate gives exactly
the candidate `83.57973820733775` and `201.2616757047231` ps. The output net has only `1.238478260869565` ohm and
two `0.1464727134 fF` node capacitances, so its wire delay cannot supply the
`10.2839522939277` / `24.8695901852990` ps slew discrepancy.

The generated ngspice deck retains the two explicit junction-bearing device
cards. Its values are `ad/as=0.3608p`, `pd/ps=2.52u` for NMOS and
`ad/as=0.5368p`, `pd/ps=3.32u` for PMOS. The independently recorded Magic PEX
controls in OPEN-QUESTIONS confirm that these exact values are emitted by the
installed `gf180mcuA-extract.tech`, so removing them would not be a faithful
ordinary-PEX correction. The RC network and Liberty 30/70 plus derate
semantics remain unchanged.

**EVIDENCE-ONLY disposition:** no STA correction is justified. silicon-oracle
already owns the external GF180 Liberty characterization-provenance blocker.
The exact data still needed is the characterization deck/recipe identifying
LVS versus junction-bearing PEX device views, effective output-load topology,
and reconstruction of the nonlinear normalized-driver stimulus. silicon-extract
need not change the emitted junction geometry or RC graph unless that recipe
demonstrates a specific electrical omission. Do not fit a derate/threshold or
alter either RED. No stage, parity, freeze or sign-off claim is made.
