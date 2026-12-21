<4974 chars written to packages/pijl-silicon/evidence/drc/SKY130_MET1_2_STITCHED_PLANE_RESULT.md; use read_file if you need it again>
## Preserved controls

Product source and `tests/test_drc.py` have no delta from the published
`0906c848abdf59f117...` state (verified with `git diff --stat 0906c848ab --
packages/pijl-silicon/src/pijl_silicon/drc
packages/pijl-silicon/tests/test_drc.py`; empty). `git diff --check` is clean.

With `PYTHONDONTWRITEBYTECODE=1 PDK_ROOT=/opt/pdks PYTHONPATH=src
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`, both commands used
`uv run --no-project --with numpy --with scipy --with pytest` from
`packages/pijl-silicon`:

* `pytest -q tests/test_drc.py -k 'cached_sky130_met1_2'`:
  **1 failed, 148 deselected in 1.35s**. The preserved failure is the exact
  five-vs-empty assertion; the preceding met1.6 exact-five assertion passed.
* `pytest -q tests/test_drc.py -m 'not slow'`:
  **1 failed, 132 passed, 16 deselected in 34.00s**. The sole failure is the
  same historical met1.2 control.

No product/test correction was retained. Disposition: **EVIDENCE-ONLY NOT
READY**. The stitched-plane hypothesis is rejected on current source tiles;
do not retain its throwaway probes or add coordinate/contact-enclosure
heuristics. A future attempt needs a genuinely new source-faithful derivation
of the contact-plane derived residues, not another variation of the four
rejected candidate/plane helpers. No independent Magic was launched; no PDK,
protected artifact, fixture, score, RUN-LOG or SKIPPED file was edited; no
GF180 inv_1 output_slew work was performed; no readiness, stage, parity,
convergence, freeze or sign-off claim is made.
