# sky130 `met1.2`: source prefilter experiment — EVIDENCE-ONLY NOT READY

Starting main: `d82a2f775c`. Required design: `25cd69c0f3`.
Installed source: Magic 8.3.717 `/home/agent/magic`, source revision
`2d29aa6a`. No Magic process was launched; all measurements used the immutable
cached `SKY130_INVERTER_0CC5/fresh` observation.

## Candidate and result

A single coherent candidate was implemented in the shared engine/derived
binding: explicit `m1`/`mcon`/`TT_SPACE` maximal tiles, source star-residue
masks, four individual unequal-set cookies, immediate-neighbor full-cover
rejection, independent target clipping, then final deduplication. It also
transported technology aliases and contact residues through the existing
auxiliary map. The implementation was **rejected** and both product files were
byte-restored with `git checkout --`.

The focused cached routed-inverter run produced **116** `met1.2` boxes,
including remote false positives. The five cached boxes occurred only as a
subset; this is not a match and was not tuned against expected coordinates.
The met1.6 control remained the exact five. No fixture, expected list, or
historical RED was edited.

Restored command:

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=packages/pijl-silicon/src \
PDK_ROOT=/opt/pdks .tmp/56d7-venv/bin/python -m pytest -q \
packages/pijl-silicon/tests/test_drc.py \
packages/pijl-silicon/tests/test_drc_sky130.py \
-k 'sky130_unequal or cached_sky130'
```

Result: `1 failed, 169 deselected in 1.51s`; `met1.2=[]` versus cached five;
`met1.6` exact five. Product/tests are byte-identical to starting main and the
worktree is clean apart from this evidence note.

## Narrower semantic blocker

The source prefilter is necessary but not sufficient. `drcSlowCheck()` in
`DRCbasic.c` additionally uses continuation state (`triggered`,
`trigpending`, and continuation tile checks) to decide which rule/cookie is
eligible for `DBSrPaintArea`; a standalone immediate-neighbor full-cover test
cannot reproduce that suppression. The candidate therefore emitted many
legal-looking clipped areas that Magic never evaluates. A future coherent
implementation must model the continuation/trigger eligibility before
individual cookie creation, while retaining per-target clipping and final
dedup. No broad replay series or stage/parity/readiness/sign-off claim is
made.
