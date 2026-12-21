# sky130 `met1.2`: complete type-plane dispatch result

Status: **EVIDENCE ONLY / NOT READY**. No product correction is retained.
This closes the bounded investigation described by
`SKY130_MET1_2_COMPLETE_TYPE_PLANE_DESIGN.md` (commit `7125fc32f6`). The
cached five-box differential was not demonstrated. There is no stage, parity,
convergence, freeze, or sign-off claim.

## Implemented candidate, tested and rejected

The candidate restored the historical bounded FORWARD/BOTHCORNERS helper from
`b7771038` and completed its type/synonym transport in the shared resolver and
`DrcLayerMapping`. Wiring contacts received plane membership from the union of
the installed residue plane rows. The selector contact-residue branch was
restored so `mcon` is not dropped before choosing its `m1` paint.

A source-level transport probe on the existing routed inverter showed that
`allm1,m1fill` then contained eight `mcon` records and the relevant
`[1525,4505,1695,4675]` contact residue. Its `mcon` plane row included
`locali/li1/li` and `metal1/m1`, with complete `metal1/m1/met1` synonyms. This
is evidence that type/contact dispatch reached the candidate, not evidence of
correct DRC.

Despite those records, the candidate emitted no `met1.2` box. The maximal
`m1` target `[1540,4300,3680,4440]` was present, but no source-derived set2
paint/~set edge reached the forward helper. Thus complete type-plane and
synonym metadata alone does not reproduce Magic's tile-plane reconstruction;
it must not be promoted as a fix. No target box was guessed and no cell- or
fixture-specific branch was added.

The candidate also failed broader source controls: the unequal-selector
forward filter emitted extra `li.c2` violations and broke exact cached
contact/tap comparisons. These failures independently reject it even though
the generic synthetic fallback selection remained green.

## Exact commands and results

All commands used `PDK_ROOT=/opt/pdks`,
`PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=packages/pijl-silicon/src`, and
`$XDG_CACHE_HOME/drcvenv/bin/python -m pytest -q -p no:cacheprovider`.
No Magic process was launched; only installed source text and existing cached
Magic observations were read.

Candidate, before restoration:

- `packages/pijl-silicon/tests/test_drc.py::test_cached_sky130_met1_2_bothcorners_focused --tb=short`:
  **1 failed**. `met1.2 == []` versus the exact cached five boxes; the first
  missing box is `[1680,4335,1895,4440]`. The assertion is reached before the
  `met1.6` assertion.
- `packages/pijl-silicon/tests/test_drc.py -k 'not gf180 and not inv_1' --tb=short`:
  **129 passed, 1 failed, 19 deselected in 41.03s**. The sole failure was the
  preserved focused five-box RED.
- `packages/pijl-silicon/tests/test_drc_sky130.py --tb=short`:
  **10 failed, 11 passed in 31.24s**. New regressions included `li.c2` count
  mismatches, cached probe/xor2/tap exact comparisons, the routed-inverter
  count control, and the reverse-cookie transport witness.

After restoring `drc/engine.py` and `drc/derived.py` byte-for-byte to main:

- Focused test: **1 failed in 1.51s**, exactly `met1.2 == []` versus five.
- Full cached sky130 selection: **21 passed in 23.03s**.
- Generic selection `test_drc.py -k 'not gf180 and not inv_1'`:
  **129 passed, 1 failed, 19 deselected in 45.72s**; the sole failure is the
  focused five-box RED.

## Preserved product and test bytes

Restored files are identical to `git show HEAD:<path>` at parent main
`31b09d505194b4e3feda7401570cac3dc56d6161`:

- `src/pijl_silicon/drc/engine.py`: SHA-256
  `a5346a08e54a04f0c5c405fca8ecab8ceee187bb47eca46348d69ed270d99994`.
- `src/pijl_silicon/drc/derived.py`: SHA-256
  `a98b276278bc83ff9db27d39faf4161575dfb02a511c009a0741163c446f163e`.
- `tests/test_drc.py`: SHA-256
  `02670583add37a9e01127afabb8514e2faf945d50118f8ec3e11c83acd2cc4e4`.

No PDK, fixture, oracle, rule, design, score, SKIPPED, or RUN-LOG content was
edited. The protected GF180 `inv_1` output-slew case was neither diagnosed nor
reproduced. The RED evidence remains intact; this is not a passing gate.
