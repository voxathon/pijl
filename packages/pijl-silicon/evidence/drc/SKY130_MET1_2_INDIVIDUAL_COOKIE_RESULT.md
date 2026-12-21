# sky130 `met1.2` individual-cookie continuation: bounded NOT-READY result

Status: EVIDENCE-ONLY NOT READY on current main `45f0cbfc19`; no product
candidate, no different-role audit, and no readiness, parity, convergence,
stage, freeze, score or sign-off claim.

## Commits and restoration

- `abab367c18`: required pre-product design
  `SKY130_MET1_2_INDIVIDUAL_COOKIE_DESIGN.md`.
- `2b6a4c2602`: source-only paint/contact metadata binding, tested but not an
  active spacing implementation. Its product delta was deliberately reverted
  in the final tree because it was not consumed by a source-faithful cookie
  loop and therefore was not justified product code.
- Final product and `tests/test_drc.py` are byte-identical to main
  `45f0cbfc19`. No per-PDK rule file, test fixture, cache, score, SKIPPED,
  RUN-LOG or protected file was edited.

## Exact source facts established

1. Installed Magic 8.3.717 `DRCtech.c:drcMaskSpacing` initially inserts
   `DRC_FORWARD`, target `plane & set1` at `plane & ~set2`, and
   `DRC_REVERSE`, target `plane & set2` at `plane & ~set1`, both with
   `DRC_BOTHCORNERS`. For unequal sets it subsequently inserts
   `DRC_FORWARD | DRC_BOTHCORNERS`, target `plane & set2` at
   `plane & ~set1`, and `DRC_REVERSE | DRC_BOTHCORNERS`, target
   `plane & set1` at `plane & ~set2`. Any design that describes only one
   forward/reverse pair is incomplete.
2. `DRCbasic.c:drcTile` iterates the `(i,j)` cookie list for each edge,
   suppresses immediate diagonal/orthogonal space neighbors, applies BENDS and
   WIDEKEEPDIAG before `areaCheck`, and computes `drcDerivedBorder` at a square
   corner using `drcRadialClear`. An axis-aligned corner approximation or a
   maximal-plane replacement is not equivalent.
3. Contact images are painted as contact types into their residue planes, not
   copied into the non-contact residue identity. The explicit `mcon/m1`
   residue at `[1495,4445,1725,4735]` therefore remains a prerequisite, but
   the maximal edge at `x=1495,y=4445..4735` is only a tile edge, not yet a
   violation or sufficient replay.
4. Installed sky130 `cifoutput` declares `layer MCON mcon` followed by
   `squares-grid 0 170 190`. The CIF contact border is **zero**. The cached
   170 nm MCON image must not receive another border expansion. An earlier
   75 nm interpretation used a stale/different line and was rejected.
5. The direct source parser exposes 343 sky130 paint types; `mcon` belongs to
   the `locali,li1,li` plane aliases and has residues `locali` and `metal1`.
   These declarations were successfully transported in the prototype, but no
   edge/areaCheck implementation consumed them.

## Controls after final restoration

Commands used `PYTHONDONTWRITEBYTECODE=1`, `PDK_ROOT=/opt/pdks`,
`PYTHONPATH=src`, `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`,
`uv run --no-project --with pytest --with numpy`, and
`pytest -q -p no:cacheprovider` from `packages/pijl-silicon`.

Before restoration, with only inactive metadata and no rule behavior change:

    tests/test_drc.py -k 'not cached_sky130_met1_2'
    148 passed, 1 deselected in 35.56s

After restoration the focused immutable cached control was run again:

    tests/test_drc.py -k cached_sky130_met1_2
    1 failed, 148 deselected in 1.64s

`met1.6` still matches its exact five boxes before the deliberately preserved
failure; `met1.2` remains `[]` against cached Magic's exact five:

    [1680,4335,1895,4440]
    [1755,4335,1895,4440]
    [1680,4505,1695,4580]
    [1695,4505,1755,4580]
    [1680,4475,1755,4505]

## Bounded successor requirement

Continue only the one individual-cookie approach. Materialize source contact
residue identities and TT_SPACE, implement all four unequal-set directed
cookies above, preserve immediate-neighbor suppression and radial
`drcDerivedBorder`, then perform exact `areaCheck` clipping on the resulting
search tiles. First add hand-computed synthetic controls, then use the cached
inverter unchanged. Do not retry coarse tile/maximal-plane/pairwise-filter
candidates or tune to the cached boxes. No product candidate is admitted by
this note. No independent Magic was launched and no GF180 `inv_1` output-slew
work was performed.
