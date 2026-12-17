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
