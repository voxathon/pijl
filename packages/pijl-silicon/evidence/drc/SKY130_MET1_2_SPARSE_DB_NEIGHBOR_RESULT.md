# sky130 met1.2 sparse DB-neighbor replay: NOT VALIDATED

Status: RED experiment; product restored byte-identical to 3a8856b35a. No passing, parity, stage, or sign-off claim.

The pre-product design note is 2d752cff8c. A sparse DB-tile/left-bottom-cookie experiment was attempted without independent Magic. It emitted zero diagnostics for the complete resolved met1.2 operand views. The experiment is rejected; no compact model, local scan variation, dense grid, or pairwise model is promoted.

The existing focused test remains the exact cached RED: met1.2=[] while Magic has five boxes; met1.6 remains five.

Commands (cwd packages/pijl-silicon, PDK_ROOT=/opt/pdks, PYTHONPATH=src, PYTHONDONTWRITEBYTECODE=1, OPENBLAS_NUM_THREADS=1, OMP_NUM_THREADS=1):

uv run --no-project --with numpy --with pytest python -m pytest -q -p no:cacheprovider tests/test_drc.py -k cached_sky130_met1_2_bothcorners_focused --tb=short
  1 failed, 148 deselected in 1.41s.

uv run --no-project --with numpy --with pytest python -m pytest -q -p no:cacheprovider tests/test_drc.py -m not-slow --tb=short
  1 failed, 132 passed, 16 deselected in 41.24s (the second command used the equivalent quoted expression -m 'not slow').

The sparse helper and complete operand transport were restored out of product after the negative result. No tests, fixtures, oracle, scores, SKIPPED.md, RUN-LOG.md, PDK files, or protected files changed.
