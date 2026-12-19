# GF180 extracted-STA slew residual: evidence-only disposition

Diagnostic continuation only: no stage, parity, score, RV32E, freeze, or sign-off
claim. The worktree used for the probes was `fc63159706be0f564000694c0e0bb32ed8adfe12`,
which merges the extraction Device.spice correction `0507e535d74b2d1cbedd03a9978d372c5b069e41`.
No oracle, design fixture, manifest-listed evidence, PDK file, tolerance, or RED
classification was changed.

## Reproduction and unchanged RED

From `packages/pijl-silicon`, the frozen real probe was run with `PDK_ROOT=/opt/pdks`,
`PYTHONPATH=src:oracle`, and `PYTHONDONTWRITEBYTECODE=1`:

```
uv run --no-project --with numpy --with scipy python \
  oracle/extracted_sta_ngspice.py evidence /tmp/sta8db5/gf-oracle \
  --json /tmp/sta8db5/gf-oracle/comparison.json
```

The wrapper returned 1 for the unchanged tolerances. Both `candidate_valid` and
`oracle_valid` are true; the only comparison errors are:

| metric | candidate (ps) | ngspice (ps) | unchanged tolerance |
| --- | ---: | ---: | ---: |
| fall output slew | 83.57973820733774 | 73.29578591341004 | 10% relative OR 5 ps |
| rise output slew | 201.2616757047231 | 176.39208551942406 | 10% relative OR 5 ps |

The fresh comparison SHA256 is
`6538db7c8213a6ee99152b43d5f7a6b5d55bcca07a935874fa8ba502149c629d`.
The frozen sta036f comparison remains
`cd9c85c9aa317f77d5a8899490406df117b73255da8cf46719c3f783257e91f`.
This residual is intentionally still RED.

## Source-backed causal bound

The installed GF180 library used by the frozen evidence is
`gf180mcu_fd_sc_mcu7t5v0__tt_025C_5v00.lib`, SHA256
`62806f43d0df3f6905b7147eb61210f55c711b74b1ed47f0cf7c5068aa7a86c23e`.
It declares 30/70% slew thresholds and `slew_derate_from_library = 0.5`.
The candidate uses the same Liberty lookup domain for indices and constraints
and applies the documented output-load junction correction. There is no slew
threshold substitution or numerical fitting in the implementation.

The existing focused controls were rerun on the merged worktree:

```
uv run --no-project --with numpy --with scipy --with pytest \
  python -m pytest -q tests/test_sta.py \
  -k 'gf180mcu_inverter_extracted_sta or gf180_output_slew_full_rc_junction_control'
```

Result: **1 passed, 78 deselected** (the real frozen probe is explicitly a
`xfail` because its tolerances remain RED). The junction control independently
checks the cell table alone and the cell plus the complete extracted output RC
against installed-device SPICE. Its source comments and assertions demonstrate
that adding RC produces only about 1 fs of output slew while SPICE and Liberty
already differ by tens of ps at the cell table. Thus neither omitting RC nor a
linear 20/80-style rescale can be a source-faithful correction here; the latter
was previously rejected by an independent OpenSTA control and is not reused.

The independent extraction handoff gives output C=0.2929454268 fF and
R=1.238478260869565 ohm, input C=0.15268050816 fF and R=0.6057391304347826 ohm,
four input-to-fixed-rail and four rail-to-rail couplings, and no output aggressor
coupling. Direct ngspice RC contributions are input fall/rise 1.531952/1.579814 fs
and output 4.814723/4.816249 fs. Cell/path and RC delays agree. This rules out a
missing extracted junction RC as the cause of the remaining slew residual.

**Disposition / remaining owner and question:** no product correction is
justified by this evidence, and extraction has supplied a no-delta handoff.
The remaining STA/cell-model question is how to derive a source-faithful output
slew from the installed NLDM Liberty characterization and real device waveform
when the unmodified table already overestimates SPICE by more than the final RC
contribution. Any future model must be validated independently across edges,
loads, cells, and PDKs; it must not be a constant fitted to this RED. The frozen
ngspice measurement itself is not changed.

## IHP source-threshold control

The v4 physical probe was run separately on the same worktree:

```
uv run --no-project --with numpy --with scipy python \
  evidence/sta/runs/sta036f/ihp-liberty-source-v4/probe.py \
  $XDG_CACHE_HOME/sta8db5/ihp fc63159706be0f564000694c0e0bb32ed8adfe12 \
  all ihp-sg13g2
```

It returned 0. With the library-declared 20/80 thresholds, all six metrics pass
the unchanged 10% relative OR 5 ps tolerance. Candidate-minus-reference values
are fall delay/slew/path = -2.3623987054511337/+3.8818721666592725/
+1.4624006016163661 ps and rise = -0.7933262560246832/+0.8429420953589732/
+4.1705994358228405 ps. The diagnostic SHA256 is
`c96d46cf3b466e8ab34c988b8c6b2d7361478bc046f56e8ae83f312a1240faa9`.

The inherited 30/70 comparison remains separately available in the fresh output
as `historical-30-70-comparison.json`; it remains RED on both output slews and is
not relabeled. All pre-existing manifest-listed sta036f 30/70 evidence is
untouched. This is threshold semantics validation, not threshold opportunism.

## Regression checks

`python -m pytest -q tests/test_sta.py -m 'not slow'` completed **30 passed,
49 deselected** on the unchanged product. No STA source or test delta is included
in this disposition.
The affected extraction suite was rerun in an independent uv environment:
`python -m pytest -q tests/test_extract.py -m 'not slow'` completed
**54 passed, 26 deselected** on the same product source. This confirms the
Device.spice correction's regression checks; it does not change the GF180 slew
comparison.
