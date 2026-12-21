# sky130 `met1.2`: exact paint-type elements result

Status: **EVIDENCE ONLY / NOT READY**. No product or test correction is retained.

## Fixed inputs and source derivation

The design note is commit `97e01f0f08e52e32835649639b6b15b72c4b8571` on
`role/silicon-drc/4f8e`, based on main `7f32e190f2b43dc932f3641a3e39291c8d943344`.
The read-only routed-inverter GDS SHA256 is
`76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b`.
No independent Magic process or Magic slot was used; no PDK or frozen evidence
was edited. The cached five `met1.2` boxes remain the only Magic observation.

Installed Magic `DRCtech.c` shows `touching_ok` constructing a FORWARD rule and
its single-plane REVERSE companion. `DRCbasic.c` uses `TiGetTypeExact` for
CANMERGE continuation edges. Raw GDS inspection found touching source records,
including horizontal `[1535,4300,1895,4440]` and vertical
`[1540,3960,1695,4580]` on MET1. Their same-paint union therefore has maximal
horizontal elements, rather than the whole merged component. The bounded
probe constructed those elements by an exact horizontal scan, supplied the
existing source-derived type-plane and synonym tables, and replayed the
FORWARD/BOTHCORNERS clipped-target transport. Same-set `setR` membership was
also inspected in the installed source rather than replaced by pairwise
same-paint violations.

## One numeric old-versus-new comparison

Command, from `packages/pijl-silicon`:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  ${XDG_CACHE_HOME}/drcvenv/bin/python -m pytest -q -p no:cacheprovider \
  -m 'not slow' tests/test_drc.py::test_cached_sky130_met1_2_bothcorners_focused
```

The final candidate run was **1 failed in 1.38s**. Numeric result:

| implementation | ours `met1.2` | Magic cached `met1.2` | same-layout `met1.6` control |
|---|---|---|---|
| old main product | `[]` | five exact boxes | exact five boxes |
| exact paint-type candidate | `[]` | five exact boxes | exact five boxes |

The exact expected cached boxes are `[1680,4335,1895,4440]`,
`[1755,4335,1895,4440]`, `[1680,4505,1695,4580]`,
`[1695,4505,1755,4580]`, `[1680,4475,1755,4505]`.
There was no product improvement. The candidate did not identify which
source-level edge/target state produces those five, so no correction was
retained and no second variant was attempted.

## Restored state

Both modified product files were restored directly from `HEAD`; no test file
was edited. Blob IDs are:

* `drc/engine.py`: `7101e768bdc30d62b3b02f683e51bb2943b97958`
* `drc/derived.py`: `7ffa25b625633ef8f9fd42feac82e52ef60a49fd`
* `tests/test_drc.py`: `6876c330ab2df27d91cccec21358f985e8359101`

The focused RED is preserved deliberately. This is not a stage, parity,
readiness, freeze, score, or sign-off claim.
