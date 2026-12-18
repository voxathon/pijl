# sta036f IHP Liberty source-threshold v4 — evidence only

**Disposition:** source-threshold characterization, not physical acceptance.
This successor was independently reproduced from exact main
`5c7da44c585d3a982812d4c289dc7d974af8e8d3`. It makes no stage, parity,
freeze, RV32E, score or PROCTOR SIGN-OFF claim. No old RED is relabelled.

## Question and conclusion

The historical `../probe.py` measures every PDK output at 30/70%. The installed
IHP source Liberty declares 20/80% and unit slew derate. This launcher uses
`thresholds.py` to select all measurement declarations from the applicable
installed source, without a fallback default or a per-metric selection. It
measures one real fresh ngspice waveform twice, retaining the entire historical
30/70 comparison and a separately named Liberty-declared diagnostic.

The independent old reproduction has candidate/oracle valid and exactly two
30/70 output-slew REDs. On the same fresh wave, source 20/80 slew references are
19.477021936622577 ps rise and 15.150528829953414 ps fall. Candidate source-domain
slew residuals are +0.8429420953589732 ps rise and +3.8818721666592725 ps fall;
both fit the unchanged 5 ps tolerance. All six source-domain metrics (rise/fall
path delay, cell delay and output slew) fit their unchanged tolerance. The two
source slew agreements are diagnostics and do not erase the two historical REDs.

## Fresh commands

From `packages/pijl-silicon`:

```sh
# Independent old protocol
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT="$XDG_CACHE_HOME/sta33f8/old-env" \
uv run --no-project --with numpy python evidence/sta/runs/sta036f/probe.py \
  "$XDG_CACHE_HOME/sta33f8/old/run" \
  5c7da44c585d3a982812d4c289dc7d974af8e8d3 all ihp-sg13g2

# Existing focused same-wave control (1 passed in 38.06 s)
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT="$XDG_CACHE_HOME/sta33f8/test-env" \
uv run --no-project --with numpy --with pytest python -m pytest -q \
  tests/test_sta.py::test_sta036f_ihp_source_threshold_control_does_not_fit_30_70_references \
  --tb=short

# New source selector controls (25/25 passed)
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT="$XDG_CACHE_HOME/sta33f8/old-env" \
uv run --no-project --with numpy python \
  evidence/sta/runs/sta036f/ihp-liberty-source-v4/probe.py \
  "$XDG_CACHE_HOME/sta33f8/v4/controls-run" \
  5c7da44c585d3a982812d4c289dc7d974af8e8d3 controls ihp-sg13g2

# New dual-domain build/reference/compare (rc 0)
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT="$XDG_CACHE_HOME/sta33f8/old-env" \
uv run --no-project --with numpy python \
  evidence/sta/runs/sta036f/ihp-liberty-source-v4/probe.py \
  "$XDG_CACHE_HOME/sta33f8/v4/run" \
  5c7da44c585d3a982812d4c289dc7d974af8e8d3 all ihp-sg13g2
```

`old-reproduction/` preserves the independent old-probe result. `outputs/`
preserves the new result and controls. `outputs/ihp-sg13g2/comparison.json` is
the inherited old comparator's output in the new run. The duplicate
`historical-30-70-comparison.json` is intentionally retained. The old and new
comparisons have the same measured details, errors and tolerances but are not
claimed byte-identical: each embeds its own reference command paths and input
provenance. The original old comparison is separately preserved byte-for-byte.

## Source provenance

- Source revision: `5c7da44c585d3a982812d4c289dc7d974af8e8d3`.
- IHP Ciel hash: `e73adb4045731ddec21634146d536380057f6a26`.
- Liberty: `/opt/pdks/ihp-sg13g2/libs.ref/sg13g2_stdcell/lib/sg13g2_stdcell_typ_1p20V_25C.lib`.
- Liberty SHA256: `7677a8918689f452e80405ad16a83e744709342574f2aedcc507c2758986b396`.
- Fresh old and new `wave.dat` SHA256:
  `adc64675f31579659fe1ee4d85a92b0bef22570a1ab010188b1b8853afcb2c11`.
- `old-reproduction/reference.cir` SHA256:
  `9592e394b0a56860fcce1cd7b02ea18ebfa52c6e26742e1634f0442600dd5c28`.
- `outputs/ihp-sg13g2/reference.cir` SHA256:
  `0fcf4b94430cfb5f6b7c927383b10ad21364fc2ac46d124ca4bfd7e22283f09a`.
- `outputs/ihp-sg13g2/reference.json` records the new deck, wave, extraction,
  aligned RC, meta and routed GDS hashes. Deck hashes differ from the old run
  because absolute output paths are embedded; the waveform is identical.

The selected declarations are 50% input/output delay, 20/80% slew for both
edges, and `slew_derate_from_library = 1`. Delay thresholds are required to be
50% in both domains, and the same-wave control requires all delay values to be
exactly equal. No delay result or tolerance was changed.

## Fail-closed behavior

`thresholds.py` requires exactly one textual source declaration for every
threshold and derate, valid numeric values, ordered rise/fall bounds, consistent
slew bounds on both edges, and a source-header parser origin. The launcher
requires IHP 20/80, unit derate and 50% delays. It rejects changed source bytes
at reference time. It has no default fallback and never chooses a domain based
on a metric's residual. Both entire metric sets are retained.

The 25 passing controls cover the installed source, every missing declaration,
mixed rise/fall bounds, reversed bounds, NaN/infinity/nonnumeric values,
out-of-range thresholds, duplicate declaration, non-unit/zero derate, a ramp
where 20/80 and 30/70 differ, and a missing output crossing. See
`outputs/controls.json` for exact rejection reasons.

## Append-only scope and decision boundary

No file outside this new directory was changed. Historical `README.md`, probe,
decks, waveforms, comparisons, manifests and results were not edited. Existing
`liberty-thresholds-v2` remains prior independent diagnostic evidence; v4 adds
an exact-current-main independent reproduction, explicit source provenance,
candidate/reference validity fields and expanded derate controls.

The brief requires STA agreement within 5 ps / 10%, but it does not grant this
probe authority to redefine the already-frozen historical acceptance protocol.
Any decision that source-derived slew comparisons replace the frozen 30/70
acceptance comparison must come from the outside protocol owner/proctor. This
artifact provides the required evidence, not that decision.
