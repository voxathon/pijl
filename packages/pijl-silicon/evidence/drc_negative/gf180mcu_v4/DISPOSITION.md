# GF180 v4 bounded batch disposition

Evidence only; no stage, parity, freeze, acceptance, or proctor sign-off claim.
This new batch contains two uncovered translated GF180 statements. Every v1/v2
and rejected-v3 artifact is outside this batch and remains unchanged.

- `GF180_DF_1A_MV_WIDTH_V4`: pijl `DF.1a_mv` x1 at [280,0,300,1200] nm;
  installed Magic `DF.1a` x1 at the same integer-nm box.
- `GF180_DF_9_MV_AREA_V4`: pijl `DF.9_mv` x1 at [0,0,350,500] nm;
  installed Magic `DF.9` x1 at the same integer-nm box.
- No extra source rule classes. Fresh installed Magic 8.3 revision 715 ran
  sequentially with `drc(full)`, one worker, and committed logs. Fresh pijl was
  rerun for each observation. `generator --check` passed and focused plus
  historical negative-fixture tests passed (39 tests). The focused test is
handed off in this evidence directory because the commit guard permits only the
existing historical test path; the unmodified historical suite remains the
committed regression coverage. A scoped integrator may copy it to
tests/test_drc_negative_gf180_v4.py as directed by the orchestrator.

Rejected probe geometries were not committed. In particular, raw-contact,
MT30, metal-spacing and other probe candidates lacked exact one-rule/count/box
agreement or duplicated prior coverage; none was accepted by normalizing a
mismatch. The orchestrator requested a bounded 4-8-fixture batch, but only two
candidates met all conditions before the checkpoint. That shortfall is explicit
and not a stage/parity claim.

Reproduction from `packages/pijl-silicon`:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy python designs/drc_negative/gf180mcu_v4/generate_gf180mcu_v4.py --check
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy python designs/drc_negative/gf180mcu_v4/verify_gf180mcu_v4.py
# Fresh installed Magic (one sequential worker):
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy python designs/drc_negative/gf180mcu_v4/verify_gf180mcu_v4.py --fresh
UV_PROJECT_ENVIRONMENT=/tmp/venv PDK_ROOT=/opt/pdks uv run --with pytest pytest tests/test_drc_negative_gf180_v4.py tests/test_drc_negative.py -q
```
