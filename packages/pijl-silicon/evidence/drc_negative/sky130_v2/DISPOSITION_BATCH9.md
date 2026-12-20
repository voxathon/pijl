# sky130 v2 batch 9 disposition — EVIDENCE-ONLY NOT READY

Continuation from exact `e175b981c2095834de0a77a579e774a4b7e06eef`.
The admitted corpus remains **24 fixtures / 31 translated source rules**. Batch
9 admits **zero fixtures and zero new rules**. Existing generator, manifest,
GDS, observations, logs, and tests are byte-identical.

## Checkpoint and bounded probes

Checkpoint `2c54ba2988` recorded the four-candidate plan before geometry.
Five probes total were run sequentially, using Magic slot 1 only, 300-second
subprocess bounds and one BLAS/OpenMP worker. Installed `PDK_ROOT=/opt/pdks`
was read-only. Raw logs and probe GDS files are under `probes_batch9/`.
`raw_magic_observations.json` records SHA-256 and independently decoded raw
Magic output. The four initial failures were checkpointed before the fifth.

| Probe | Intended source rule | Fresh pijl | Installed Magic | Disposition |
| --- | --- | --- | --- | --- |
| `magic685` | `magic.685` | no violations | zero errors; extent `0 0 1 1` | Reject: GDS identities 66/13,86/20,94/20 do not produce the intended marker-intersection geometry on this installed import path; empty cell cannot establish the source rule. |
| `magic686` | `magic.686` | no violations | zero errors; extent `0 0 1 1` | Reject: GDS identities 66/13,79/20,94/20 likewise produce an empty Magic cell; no inferred violation. |
| `capm2a` | `capm.2a` | two `capm.1` at `[1040,140,1140,1860]` and `[2940,140,3040,1860]` | same two `capm.1`, plus six `capm.11` | Reject: common-island construction adds width and area classes; not one-rule evidence. |
| `cap2m2a` | `cap2m.2a` | two `cap2m.1` at `[1040,140,1140,1860]` and `[2940,140,3040,1860]`, plus two `magic.782` | same two `cap2m.1`, plus six `cap2m.11` | Reject: common-island construction adds width/area classes and pijl/Magic rule disagreement. |
| `capm9` | `capm.9` | two `capm.1` at `[1100,100,1200,1000]` and `[2300,100,2400,1000]` | same two `capm.1`, no other classes | Reject: separate-island marker construction is width-confounded; no isolated `capm.9`. |

No candidate was replayed from batch 8. No candidate was admitted by weakening
or changing a check. No stage, parity, freeze, convergence, or sign-off claim
is made.

## Final checks

From `packages/pijl-silicon`, with `PYTHONDONTWRITEBYTECODE=1`,
`PYTHONPATH=src:oracle`, `PDK_ROOT=/opt/pdks`, and one BLAS/OpenMP worker:

* `uv run --no-project --with numpy python designs/drc_negative/sky130_v2/generate_sky130_v2.py --check` => `{"batch": "sky130-v2", "check": true, "fixtures": 24}`, exit 0.
* `uv run --no-project --with numpy python designs/drc_negative/sky130_v2/verify_sky130_v2.py` => `fixtures: 24, passed: true`, exit 0; all cached observations reused, no Magic launched by this cached verification.
* `uv run --no-project --with numpy --with pytest python -m pytest -q -p no:cacheprovider tests/test_drc_negative.py tests/test_drc_negative_sky130_v2.py` => **62 passed, 0 failed in 7.10s**, exit 0.

