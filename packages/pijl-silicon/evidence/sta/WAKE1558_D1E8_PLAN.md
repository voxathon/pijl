# Wake1558 sta/d1e8 bounded IHP baseline and plan

EVIDENCE-ONLY / NOT READY. This note makes no stage, parity, convergence,
freeze, RV32E, score or sign-off claim. It does not alter the append-only
historical comparison, any tolerance, or the parked GF180 `inv_1 output_slew`
case.

## Exact baseline

Source revision: `b3fde4eec6cf5222bdccf9346b024cae186729a2`.

From `packages/pijl-silicon`, with
`PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`:

- `uv run --no-project --with numpy --with pytest python -m pytest -q -p no:cacheprovider tests/test_sta.py::test_sta036f_ihp_source_threshold_control_does_not_fit_30_70_references --tb=short`
  returned **1 passed in 40.19s**. This executes a fresh real-IHP extracted
  path through ngspice. The retained historical comparison is candidate-valid
  and oracle-valid with exactly `fall.output_slew_s` and `rise.output_slew_s`
  outside the unchanged `max(5 ps, 10%)` rule. Its expected 30/70 references
  are 12.385898842698566 ps (fall output) and 9.206580149069607 ps (rise
  output), while the same waveform at the installed Liberty's declared 20/80
  thresholds gives 19.402052423370606 ps and 15.105748401065307 ps.
- `uv run --no-project --with numpy --with pytest python -m pytest -q -p no:cacheprovider tests/test_sta.py -m 'not slow' -k 'not output_slew and not gf180_inv_extracted' --tb=short`
  returned **33 passed, 52 deselected in 26.00s**. The explicit exclusions
  avoid the binding-proctor parked GF180 case; no IHP test was excluded.

## One bounded correction hypothesis

Do not fit STA to the 30/70 residual. Independently run the existing versioned
`ihp-liberty-source-v4` dual-domain probe on this exact revision. Its one
coherent correction is measurement-domain fidelity: select IHP's installed
Liberty 20/80 slew declarations and unit slew derate, fail closed on changed
or missing declarations, and measure both output edges from the same fresh
ngspice waveform. Retain the historical 30/70 comparison unchanged. The
candidate table lookups, RC graph, delays, tolerances and product source stay
unchanged unless this real control exposes a new source-faithful STA defect.

Acceptance for this bounded experiment is limited to reproducing the
source-domain numerical residuals and confirming that every source-domain
metric satisfies the existing tolerance. If so, there is no demonstrated
product correction to make; finish with an evidence-only ledger and exact
blocker (the frozen historical measurement protocol is not ours to redefine).
If not, preserve product byte-identically and report the new measured values.
