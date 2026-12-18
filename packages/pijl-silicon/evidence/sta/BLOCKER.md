# Bounded physical-STA disposition (sta/4d2a)

Source base: `b22be438d81a3ee7864b70a02db758896b39e0b9` (integrated `1c79a7ef317cfcb86d6fa0e2705fb145c5575d3e`). This is an evidence-only blocker, not a stage, parity, tolerance, or sign-off claim. No product correction is justified.

## Fresh controls

- `PDK_ROOT=/opt/pdks UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/sta4d2a/pytest uv run --with pytest python -m pytest -q tests/test_sta.py::test_sta036f_ihp_source_threshold_control_does_not_fit_30_70_references -s`: **1 passed in 24.74 s**. The real IHP run preserves exactly two RED metrics, `fall.output_slew_s` and `rise.output_slew_s`, while declared 20/80 is only a diagnostic and all delay checks pass.
- `PDK_ROOT=/opt/pdks UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/sta4d2a/pytest uv run --with pytest python -m pytest -q tests/test_sta.py -m 'not slow'`: **29 passed, 49 deselected in 33.92 s**.
- `PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy python oracle/gf180_liberty_characterization.py --work $XDG_CACHE_HOME/sta4d2a/gf --json $XDG_CACHE_HOME/sta4d2a/gf/report.json`: two completed real-ngspice decks. At 20 ps physical input slew, changing full-ramp construction changes delay by at most **1.477197887088582 ps** and output 30/70 slew by at most **1.7805107957832821e-4 ps**. Exact Liberty entries remain delay 163.3/221.2 ps, raw transition 200.2/284.3 ps, and derated output slew 100.1/142.15 ps. No lookup, unit, interpolation, or output-derate defect is isolated.
- A fresh sky130 `sta036f/probe.py ... all sky130` attempt stopped in ngspice before comparison with `Cannot compute substitute` in the installed statistical PFET model. No fixture or model was changed to bypass it. The previously published sky130 evidence therefore remains unchanged: historical 30/70 residuals **+5.4989516090150645 ps** and **+9.091176885470959 ps** are RED; declared 20/80 agreement is non-acceptance only.

## Smallest owner

The remaining GF180/sky130/IHP slew residuals belong to independent Liberty/SPICE characterization-source reconciliation, not an evidence-supported STA graph correction. IHP and sky130 explicitly declare 20/80 with unit derate; GF180 explicitly declares 30/70 with derate 0.5. A blanket threshold-span conversion is source-unfaithful, cannot change unit-derate families, and would invalidate independent OpenSTA slew controls. Keep all historical comparisons, 5 ps/10% tolerances, and RED metrics unchanged.
