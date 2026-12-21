# Wake1569 sta036f IHP source-threshold disposition

EVIDENCE-ONLY / TESTED READY for evidence publication. This note makes no
physical-acceptance, stage, parity, convergence, freeze, RV32E, score or
PROCTOR SIGN-OFF claim. It relabels no historical RED and changes no tolerance.

## Disposition: retain v4; do not create v5

Investigated exact main `ee1f40365c256fcab9b0b20db99914f48a62ea16`.
The existing `ihp-liberty-source-v4/` already satisfies the bounded assignment:

- `thresholds.py` selects each output edge's slew bounds from the corresponding
  installed Liberty rise/fall declarations, with no 30/70 source fallback.
- It requires exactly one textual declaration for every threshold and derate,
  header-parser provenance, finite ordered bounds, matching rise/fall slew
  domains, and valid derate. Missing, duplicate/ambiguous and mixed-edge
  declarations fail closed.
- `probe.py` measures one waveform in both complete domains and retains every
  metric in both comparisons. It does not select a domain per metric.
- Fresh `controls` execution passed 25/25, including every missing declaration,
  duplicate declaration, inconsistent lower/upper edges, invalid values,
  non-unit/zero derate and missing crossing.

Exact retained code SHA256 values: `probe.py`
`2cb50c69b7d06788a87a1f30ed31ee447351d47d0e16e76ca7551ac6b204d81f`,
`thresholds.py` `9f420d26646147585a8ae5eab99baa4b22da824eb0da4bc8b2d4d6d087ebb904`.
`sha256sum -c MANIFEST.sha256` passed for the entire committed v4 directory.
No real gap justifies a redundant successor.

## Independent exact-current-main reproduction

From `packages/pijl-silicon`, each command used
`PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 UV_PROJECT_ENVIRONMENT="$XDG_CACHE_HOME/sta689e/env"`
and `uv run --no-project --with numpy python`:

```sh
# Historical probe: rc 0; exactly two output-slew REDs.
python evidence/sta/runs/sta036f/probe.py \
  "$XDG_CACHE_HOME/sta689e/old-run" \
  ee1f40365c256fcab9b0b20db99914f48a62ea16 all ihp-sg13g2

# Existing fail-closed controls: rc 0, 25/25.
python evidence/sta/runs/sta036f/ihp-liberty-source-v4/probe.py \
  "$XDG_CACHE_HOME/sta689e/v4-controls" \
  ee1f40365c256fcab9b0b20db99914f48a62ea16 controls ihp-sg13g2

# Existing dual-domain probe: rc 0, candidate/reference valid.
python evidence/sta/runs/sta036f/ihp-liberty-source-v4/probe.py \
  "$XDG_CACHE_HOME/sta689e/v4-run" \
  ee1f40365c256fcab9b0b20db99914f48a62ea16 all ihp-sg13g2
```

The focused existing test independently returned `1 passed in 32.17s`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
UV_PROJECT_ENVIRONMENT="$XDG_CACHE_HOME/sta689e/test-env" \
uv run --no-project --with numpy --with pytest python -m pytest -q \
  -p no:cacheprovider \
  tests/test_sta.py::test_sta036f_ihp_source_threshold_control_does_not_fit_30_70_references \
  --tb=short
```

Temporary outputs are not new oracle fixtures. Both fresh runs generated the
same 40020-row waveform, SHA256
`c983c6d0666769aaa5891d364dfbf9578ff430048e953db99cb119dd3fb954c0`.
Other fresh v4 input SHA256 values: aligned RC
`db437c8ed6d68f7b939f587a7f2483a40d6b0620630269109b6f60455326cb8e`,
extraction `33209dcf88d816e5d1ba958eedb3cc764082748aa71fa63fc7c322858f9c2678`,
routed GDS `6d4ceb39756b37c10144c5cc766b4a7263c0d08aedd6c359eb452d19706aeed5`,
and path-specific deck `2fe3c8665f2439b02a982978391a44a877f4ecac5c47e4ef66bcc593506ec91f`.
The installed source Liberty is
`/opt/pdks/ihp-sg13g2/libs.ref/sg13g2_stdcell/lib/sg13g2_stdcell_typ_1p20V_25C.lib`,
SHA256 `7677a8918689f452e80405ad16a83e744709342574f2aedcc507c2758986b396`;
Ciel hash is `e73adb4045731ddec21634146d536380057f6a26`. Its lines 44-55
declare 50% delay thresholds, 20/80% rise/fall slew thresholds and unit derate.

## Numeric results (ps)

Historical 30/70 comparison remains candidate-valid with exactly
`fall.output_slew_s` and `rise.output_slew_s` RED:

| input edge | STA output slew | 30/70 reference | residual | tolerance | historical |
|---|---:|---:|---:|---:|---|
| fall | 18.97706063997241 | 9.206580149069607 | +9.770480490902806 | 5.0 | RED |
| rise | 20.244890380758576 | 12.385898842698566 | +7.858991538060010 | 5.0 | RED |

Same-wave installed-Liberty 20/80 diagnostic; all six metrics fit the unchanged
`max(5 ps, 10%)` rule:

| input edge | metric | STA | 20/80 reference | residual | result |
|---|---|---:|---:|---:|---|
| fall | output slew | 18.97706063997241 | 15.105748401065307 | +3.871312238907106 | fit |
| fall | cell delay | 23.742352099920666 | 26.103025882937626 | -2.360673783016961 | fit |
| fall | path delay | 27.567482635201614 | 26.104319847602678 | +1.463162787598935 | fit |
| rise | output slew | 20.244890380758576 | 19.402052423370606 | +0.842837957387969 | fit |
| rise | cell delay | 31.641217449085020 | 32.431089411134520 | -0.789871962049505 | fit |
| rise | path delay | 36.605809498507114 | 32.432373709591360 | +4.173435788915750 | fit |

The source-domain controls and fits are diagnostic evidence only. The outside
protocol owner/proctor must still decide whether source-derived measurements
may replace the frozen 30/70 acceptance protocol; this evidence role cannot
make that decision or convert the retained REDs into physical acceptance.
No product, oracle, PDK, fixture, historical result or tolerance was edited.
