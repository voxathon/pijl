# sky130 `met1.2`: maximal continuation replay — EVIDENCE-ONLY NOT READY

Starting main: `023c9ef268`. Pre-product design: `b4f53e55db`.
Installed source: Magic 8.3.717 `/home/agent/magic`, tree `2d29aa6a`.
No independent Magic, PDK, per-PDK, protected artifact, or oracle edits.

## Scope and exact negative control

One diagnostic replay was attempted over the immutable
`evidence/route/SKY130_INVERTER_0CC5/fresh/routed.gds` cache. It used only
the existing `spacing_paint_tiles` data and the installed
`DRCbasic.c:drcTile` / `DRCtech.c` cookie semantics. It was not a successful
product correction. All product and test bytes were restored to main before
this result was recorded.

Restored focused command (the required forbidden assertion is intentionally
retained, not weakened):

```sh
cd packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  "$XDG_CACHE_HOME/drcvenv/bin/python" -m pytest -q -p no:cacheprovider \
  tests/test_drc.py tests/test_drc_sky130.py \
  -k 'sky130_unequal or cached_sky130' --tb=short
```

Result: **1 failed, 169 deselected in 1.81s**. `met1.2` is still `[]` versus
cached `[1680,4335,1895,4440]`, `[1755,4335,1895,4440]`,
`[1680,4505,1695,4580]`, `[1695,4505,1755,4580]`,
`[1680,4475,1755,4505]`; `met1.6` remains exact five. No product candidate
was promoted and no focused non-forbidden regression was changed.

## Findings from the replay

* Raw uncontinued maximal-edge + corner searches gave **87 unique** boxes;
  simple continuation/reverse extension plus radial corner distance filtering
  gave **40 unique**, 50 occurrences after metal1/m1/met1 identity collapse.
  The five cached boxes were present as a subset, not an exact result.
* The first replay incorrectly treated continuation-edge target occupancy as
  a hard failure. Source `drcTile` uses `canextend = FALSE`, retaining the
  original edge check and its corner behavior. Correcting that distinction
  retained the same 40 unique boxes in this bounded replay.
* A source-declared `via1`/`v1` metal-plane contact transport branch was
  provisionally tested at `43d78fe447`; it did not add any routed-inverter
  paint tiles and did not change the exact focused result. It was therefore
  removed as unproven rather than retained as a speculative correction.
* A forward `DRCcontin` boundary experiment was examined for the touching
  routing-wire/contact boundary at `x=1680`; the replay still produced
  false positives and did not establish a source-faithful exact result.

## Disposition

**EVIDENCE-ONLY NOT READY.** The exact five-box set was not reproduced and
no stage, parity, convergence, freeze, score, readiness, or sign-off claim is
made. The next investigation must explain the remaining suppression/clip
semantics from Magic source and immutable cache, not promote this replay or
repeat the previous prefilter/partition/neighbor/contact prototypes.
