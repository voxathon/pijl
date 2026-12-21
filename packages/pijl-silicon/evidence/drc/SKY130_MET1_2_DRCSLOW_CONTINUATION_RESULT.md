# sky130 `met1.2`: continuation-gate investigation — EVIDENCE-ONLY NOT READY

Starting main: `36a140072e253fb22075f96885ab242f443a4363`.
Required design commit: `d599c5b44a306e5d968a385b9f09619dcd2f7bd2`.
Disposition: no product candidate; product and tests are byte-identical to
starting main. No stage, parity, convergence, freeze, score, readiness or
sign-off claim.

## Exact preserved control

Command (using the existing shared DRC virtual environment, no independent
Magic invocation):

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=packages/pijl-silicon/src PDK_ROOT=/opt/pdks \
  "$XDG_CACHE_HOME/drcvenv/bin/python" -m pytest -q -p no:cacheprovider \
  packages/pijl-silicon/tests/test_drc.py \
  packages/pijl-silicon/tests/test_drc_sky130.py \
  -k 'sky130_unequal or cached_sky130' --tb=short
```

Result: `1 failed, 1 deselected in 1.63s`; Python exit 1. The immutable
cached routed-inverter control still has our `met1.2 = []` (**0 boxes**) versus
exactly **5 cached boxes**:

```
[745, 2505, 860, 2720]
[745, 2805, 1235, 2890]
[745, 5225, 860, 5450]
[745, 5525, 1235, 5620]
[1495, 4440, 1725, 4735]
```

`met1.6` remains exact: 5 boxes, byte-equal to its cached list. There was no
candidate diagnostic run and therefore no candidate additional-box count; do
not describe this control as a successful continuation-gate experiment.

## Source-only continuation findings

Inspected installed Magic source revision `2d29aa6a`:

* `DRCbasic.c:583-620` runs `drcTile` before its error-list construction.
* `DRCbasic.c:889-911` skips the maximal edge when `drcc_oktypes` covers both
  the source and its immediate neighbor.
* `DRCbasic.c:918-935` computes one immediate-neighbor mask per positive shared
  edge segment; `DRCbasic.c:951-969` suppresses the ordinary edge search when
  that mask covers the complete segment.
* `DRCbasic.c:990-1025` requires the endpoint mask to intersect
  `drcc_corner` before a corner continuation can start. Endpoint continuation
  otherwise narrows the search along the source edge; it does not create a
  global keep/drop filter for all target tiles.
* `DRCbasic.c:1089-1132` computes opposite-edge neighbors and corner extensions
  for corner checks. This is the missing continuation logic beyond a
  pre-search target prefilter.
* `triggered` and `trigpending` in `drcTile` are paired
  `DRC_TRIGGER`/`widespacing` state. `DRCtech.c:2164-2247` assigns those states
  from trigger rules, not from ordinary spacing distance. Ordinary
  `touching_ok` spacing therefore has no trigger token to reuse as suppression.
* `DRCcontin.c:635-679` applies pending DRCcontin CHECK/ERROR clips; it does
  not create an additional ordinary spacing trigger. In this installed source
  tree, a literal `drcSlowCheck` symbol was not found by the bounded source
  inspection, so the relevant source routine for this path is `drcTile` plus
  `areaCheck`, not an inferred replacement routine.

## Numeric input inventory (read-only helper, no product edit)

The real frozen routed-inverter source binding produced 328 Magic type names
and 343 physical type-to-plane entries. `spacing_paint_tiles` for `allm1`
contains 12 `metal1` records and 8 `mcon` records. The explicit m1/mcon union
has 20 maximal rectangles; this is an input inventory, not a diagnostic or a
claim that these 20 rectangles satisfy the rule.

## Remaining narrow blocker

A product candidate still needs to replay maximal same-type edge segments and
both ordinary endpoint and corner continuation in `drcTile`, then preserve
per-target `areaCheck` clipping. The continuation gate itself was not
implemented in this bounded pass, so there is no evidence that it produces the
cached five without remote false positives. The already rejected prefilter-only
candidate remains rejected and was not replayed.

No independent Magic run, GF180 work, cached-observation edit, PDK edit,
protected-file edit, or change to exact count/location semantics occurred.
