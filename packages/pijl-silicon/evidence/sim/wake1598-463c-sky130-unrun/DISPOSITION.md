# EVIDENCE-ONLY NOT READY — Wake1598 sim/463c bounded uncovered-matrix pass

## Exact scope and disposition

Source tested: `023c9ef26819a6820b515b2660823fb3fe46f615` (the integrated
GF180 bufz primary-X correction).  Main later advanced to
`8135fc650164e7e0291d24fdedc4f0c0a0930089`; its complete delta is one
`evidence/place` disposition, so simulator product/tests are unchanged.

This run deliberately selected only the 30 sky130 combinational families left
`not-run` by the prior external-matrix disposition.  It did not revisit
primary-X bufz, macro_sparecell, isowell, clock-gating, sequential power-up X,
tri-state charge, disabled-DE X, or register-file-only investigations.
All 30 selected families and all 496 binary input vectors agree with
independent ngspice at the existing logic thresholds.  No new deterministic
family/vector failure was found, so there is no justified product correction.
Product and tests remain byte-identical to the source; this directory is the
only change.  This is not a stage, parity, freeze, readiness, score, or
sign-off claim.

## Exact selection and result

Selection: `minimum-drive-per-generated-family`, one cell per family,
GF180/sky130/IHP are not mixed.  The selected 30 sky130 families are:

```
o211ai o21a o21ai o21ba o21bai o221a o221ai o22a o22ai o2bb2a
o2bb2ai o311a o311ai o31a o31ai o32a o32ai o41a o41ai or2
or2b or3 or3b or4 or4b or4bb xnor2 xnor3 xor2 xor3
```

- Own-engine real-Liberty matrix: **30 passed / 0 failed families**,
  **496 vectors**, 0 initialization vectors, 0 skipped.
- Independent generic-ngspice DC matrix: **30 passed / 0 failed / 0 not-run
  families**, **496 passed / 0 failed / 0 not-run vectors**.
- Every candidate vector converged; every independent reference was valid and
  had an empty error list.  There were zero settled-level mismatches.
- Supply was 1.8 V.  The unchanged comparator used 0.2*VDD for low and
  0.8*VDD for high.  Comparison covers settled DC logic levels only, not
  delays, waveforms, IRSIM, or dynamic sequential behavior.
- External runtime recorded by the runner: 336.29435443878174 s with three
  workers.  This timing is evidence metadata, not a deterministic output or
  performance claim.

`liberty-sky130-unrun.json` contains every own-engine observed and expected
value. `ngspice-sky130-unrun.json` contains the comparison, candidate levels,
reference metadata, and source hashes. `raw/<family>/` retains each generated
independent deck, complete ngspice stdout, and command metadata.
`ngspice-run.log` retains the runner's per-family and final summaries.

## Reproduction

From `packages/pijl-silicon`, using a Python environment with the frozen
project development dependencies:

```sh
E=/path/to/venv/bin/python
FAMILIES="--family o211ai --family o21a --family o21ai --family o21ba \
--family o21bai --family o221a --family o221ai --family o22a --family o22ai \
--family o2bb2a --family o2bb2ai --family o311a --family o311ai \
--family o31a --family o31ai --family o32a --family o32ai --family o41a \
--family o41ai --family or2 --family or2b --family or3 --family or3b \
--family or4 --family or4b --family or4bb --family xnor2 --family xnor3 \
--family xor2 --family xor3"

OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
$E -m pijl_silicon.sim.matrix_cli --pdk sky130 --pdk-root /opt/pdks \
  --mode combinational $FAMILIES \
  --output evidence/sim/wake1598-463c-sky130-unrun/liberty-sky130-unrun.json

OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
$E evidence/sim/current-main-00eedbcd75-external-matrix/run_external.py \
  evidence/sim/wake1598-463c-sky130-unrun/liberty-sky130-unrun.json \
  evidence/sim/wake1598-463c-sky130-unrun/ngspice-sky130-unrun.json \
  --raw evidence/sim/wake1598-463c-sky130-unrun/raw --workers 3
```

The actual executed venv was `$XDG_CACHE_HOME/pijl-sime17c-venv`; no PDK,
oracle, fixture, design, score, SKIPPED, or RUN-LOG file was edited.
