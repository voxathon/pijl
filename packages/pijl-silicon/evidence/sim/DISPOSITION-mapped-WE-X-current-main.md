# EVIDENCE-ONLY NOT READY: current-main GF180 mapped WE=X disposition

Base: `acc59b4bf2db039d1655c46a3db52ecfce06755f`.
No product correction is proposed: the historical c9c8/2f1b RED is already
resolved on this base by the integrated sim/0f2d joint-X correction
`bbad5a82e65cd9d8db25f161037a34aaac965b53`. Product and tests are unchanged.

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle` and the common prefix
`uv run --no-project --with numpy --with pytest python -m pytest -q -p no:cacheprovider`:

* `tests/test_sim.py::test_gf180_register_file_mixed_scalar_stimulus_exact_event_checks`
  -> **1 passed in 156.42 s**. The real mapped sequence is
  `WE=1 WD=ff: CLK0 XXXXXXXX, CLK1 11111111`;
  `WE=X WD=00: CLK0 11111111, CLK1 XXXXXXXX`;
  `WE=1 WD=00 with WD[0]=X: CLK0 XXXXXXXX, CLK1 X0000000`.
  Thus the historical `11111111` instead of `XXXXXXXX` failure did not
  reproduce. X is neither forced to a binary value nor treated as a wildcard.
* The inherited real-GF180 sdffq joint-X correlation cases (SE=0 -> Q1 and
  SE=1 -> Q0), mapped self-feedback FF, and single real FF controls
  -> **4 passed in 16.11 s**. Command selectors were
  `tests/test_sim.py::test_real_gf180_sdffq_primary_x_join_retains_storage_correlation`,
  `tests/test_sim.py::test_mapped_self_feedback_ff_publishes_new_q_and_samples_old_q`,
  and `tests/test_sim.py::test_mapped_single_real_ff_transports_clock_and_retains_charge`.
* `tests/test_sim.py -m 'not slow'` -> **66 passed, 64 deselected in 130.68 s**.

No additional ngspice comparison or source edit was made because there is no
reproduced current-main failure or candidate correction to validate. This is a
bounded numeric disposition only, not a stage, parity, freeze, score, or
sign-off claim.
