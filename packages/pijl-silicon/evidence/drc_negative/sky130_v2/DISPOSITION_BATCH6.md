# sky130 v2 batch 6 disposition

Append-only continuation from exact batch-5 tip
`28a12fd15f163022a316c4d0d3ac9e841b26ffa8`.  Two new source-rule controls were
admitted: `nsd.10b` and `psd.10b`.  The previous 22 v2 controls and all v1
controls are preserved.  The generator was run to regenerate its manifest and
aggregate GDS; deterministic `--check` verifies those outputs exactly.

The bounded campaign used one sequential Magic worker with `PDK_ROOT=/opt/pdks`
read-only.  Fresh Magic independently reports exactly one `nsd.10b` box
`[200,200,550,400]` for `SKY130_NSD_10B_AREA_V2` and exactly one `psd.10b` box
`[0,0,350,200]` for `SKY130_PSD_10B_AREA_V2`.  Fresh pijl reports the same class
and integer-nanometre box for each, with no other classes.  Their immutable
Magic logs are committed beside the aggregate evidence.

Rejected candidates were not admitted and are absent from the manifest:

* `li.6`: an isolated 250 x 200 nm LI shape produces both `li.6` and `li.6#2`
  in pijl, so it is not a one-source-rule control.
* `diff/tap.10`: the initial missing-well candidate fragments into four pijl
  edge boxes.  A one-sided surround candidate has one pijl box but fresh Magic
  reports eight `diff/tap.10` boxes, not a box agreement; its immutable
  rejection log is retained.
* `diff/tap.8`: pijl reports four surround edges plus `LU.3` for the tested
  no-well P-diffusion candidate; fresh Magic reports zero errors.  Both
  helper-tap variants were rejected, and the final immutable rejection log is
  retained.
* `diff/tap.11`: pijl emits two fragmented edge boxes for the 100 nm P-tap to
  N-well candidate.  It was rejected before Magic and is not admitted.
* `nsd.10b` no-well variant: pijl additionally reports four `diff/tap.10`
  edges.  The accepted version has a tapped N-well surround and no extra class.

Commands:

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy python \
  designs/drc_negative/sky130_v2/generate_sky130_v2.py --check
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
  OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  uv run --no-project --with numpy python \
  designs/drc_negative/sky130_v2/verify_sky130_v2.py
```

The second command reused valid cached Magic observations for the unchanged 22
controls and launched fresh sequential Magic observations only for the new
controls.  It completed successfully with 24/24 fixtures and exact boxes.  No
DRC engine, historical fixture, score, SKIPPED, RUN-LOG, or oracle file was
modified.

Additional validation at this tested tip:

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy --with pytest python -m pytest \
  tests/test_drc_negative_sky130_v2.py -q
# 28 passed in 3.23s

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy --with pytest python -m pytest \
  tests/test_drc_negative.py tests/test_drc_negative_sky130_v2.py \
  tests/test_drc_sky130.py -q
# 80 passed in 27.14s
```

The version-two coverage set is now 29 of the 193 translated sky130 rules.
No stage, parity, freeze, or sign-off claim is made.
