# sky130 met1.2 REVERSE BOTHCORNERS checkpoint

Status: EVIDENCE-ONLY, NOT READY. Design `f5bda5243d`; no product/test changes.

Used only the existing `inverter_met1.met1_2/met1_6.json` cache and installed
read-only Magic 8.3.717 source (`DRCtech.c`, `DRCbasic.c`). No Magic process.

The installed unequal-set touching-ok generator emits both a FORWARD and a
REVERSE BOTHCORNERS cookie. Prior replays exercised FORWARD only. A temporary
full-distance (140 nm) probe was derived from the latest `5fb1` cache-only
replay; the diagnostic 28 nm distance in that helper was corrected to 140 nm.

At this checkpoint the incomplete directional replay had not reproduced any of
the five expected boxes. A corrected REVERSE-only corner-gating probe was just
launched and has not yet yielded an interpretable result. Current product output
remains `met1_2=[]`; the exact cached Magic boxes remain:

```
[1680,4335,1895,4440]
[1755,4335,1895,4440]
[1680,4505,1695,4580]
[1695,4505,1755,4580]
[1680,4475,1755,4505]
```

Focused regression command:

```
PYTHONPATH=src PDK_ROOT=/opt/pdks OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  $XDG_CACHE_HOME/drc0ea3-venv/bin/python -m pytest -q -p no:cacheprovider \
  -m 'not slow' tests/test_drc.py::test_cached_sky130_met1_2_bothcorners_focused
```

No stage, parity, convergence, benchmark, freeze, or sign-off claim.
