# sky130 v2 batch 5 disposition

Append-only continuation from exact main `fa8037620b58aa5b6f9e52526d6bfe5ac5ec6254`.
One new source-rule control was admitted: `diff/tap.3` (LV diffusion spacing).
The previous 21 v2 controls and all historical v1 fixtures are preserved.

The bounded diff/tap probe campaign used one sequential Magic worker with
`PDK_ROOT=/opt/pdks` read-only. Candidate `diff/tap.1` was rejected because
Magic splits the narrow-width result at contact-created tile boundaries;
`diff/tap.9` was rejected because Magic reports multiple spacing boxes and
N-well helper interactions; `diff/tap.11` was rejected because its P-tap/N-well
geometry introduces N-well rule classes. No rejected geometry was admitted.

Accepted fixture `SKY130_DIFF_TAP_3_SPACING_V2` has exactly one pijl and Magic
source class, `diff/tap.3`, and the exact integer-nanometre box
`[1200, 0, 1270, 1000]`. Its remote substrate P-tap uses source TAP (65/44),
PSDM, LICON, LI, MCON and M1 geometry to avoid unrelated latch-up classes.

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

The first command is deterministic read-only verification; the second reused
valid cached Magic observations for the unchanged 21 controls and launched
one fresh sequential Magic observation for the new control. Both completed
successfully with 22/22 fixtures and exact boxes. No DRC engine, historical
fixture, score, SKIPPED, RUN-LOG, or oracle file was modified.
