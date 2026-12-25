# sky130 met1.2 REVERSE BOTHCORNERS result: EVIDENCE-ONLY NOT READY

Parent main: `1acd6bab3c0b6b08f731d2198fa56683df789fef`. Design:
`f5bda5243d`; interim evidence: `a47fffa27e`. No product or test change was
retained or attempted. No Magic process, independent observation, protected
artifact, PDK edit, stage/parity/convergence or sign-off claim.

## Fixed focused control and exact before/after

From `packages/pijl-silicon`:

```
PYTHONPATH=src PDK_ROOT=/opt/pdks "$XDG_CACHE_HOME/drc0ea3-venv/bin/python" \
  -m pytest -q -p no:cacheprovider -m 'not slow' \
  tests/test_drc.py::test_cached_sky130_met1_2_bothcorners_focused --tb=short
```

Current main and final retained result are **1 failed in 1.31s**. Pijl
`met1_2=[]`, versus cached exact five:

```
[1680,4335,1895,4440]
[1755,4335,1895,4440]
[1680,4505,1695,4580]
[1695,4505,1755,4580]
[1680,4475,1755,4505]
```

The source-cookie replay was outside product/test paths. It used only the
existing routed GDS and immutable cached Magic observation, installed Magic
source `drcMaskSpacing`, and the derived source paint records. It implemented
only REVERSE left/bottom edges, source BOTHCORNERS continuation masks,
140-nm target search, source-space left sides, and actual-plane target clips.
The completed pass produced **one** distinct box,
`[1540,4335,1755,4440]`, so expected-presence was `[False,False,False,False,False]`.
It is neither an expected box nor a correction and was not added to product.
A replay using the source's CIF `mcon/m1` contact image instead produced only
`[1540,4305,1725,4440]`; that contact-image substitution was also rejected.
These failures reject the proposed missing-REVERSE-only explanation; they do
not justify adding forward/reverse pieces together or geometry tuning.

## Untouched product and regression boundary

SHA256 matches current main exactly:

- `drc/engine.py`: `a5346a08e54a04f0c5c405fca8ecab8ceee187bb47eca46348d69ed270d99994`
- `drc/derived.py`: `a98b276278bc83ff9db27d39faf4161575dfb02a511c009a0741163c446f163e`
- `tests/test_drc.py`: `02670583add37a9e01127afabb8514e2faf945d50118f8ec3e11c83acd2cc4e4`

`met1.6`, all other focused tests, frozen fixtures, and cached observations
remain untouched. This commit is pure additive evidence suitable for the
evidence fast path; there is no product/test tip to review or publish.
