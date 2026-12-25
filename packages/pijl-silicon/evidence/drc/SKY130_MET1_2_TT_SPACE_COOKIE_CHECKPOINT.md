# sky130 met1.2 TT_SPACE cookie: source-reconstruction checkpoint

Status: investigation checkpoint, NOT READY. This records the sole bounded
approach in `SKY130_MET1_2_TT_SPACE_COOKIE_DESIGN.md`. It makes no passing,
parity, stage, convergence, or sign-off claim.

## Exact product/test state and control

At `c61865ab1d`, the worktree contains only the additive design note; owned
product and tests are byte-identical to inherited `0906c848ab`. The focused
control was run with `PYTHONDONTWRITEBYTECODE=1 PDK_ROOT=/opt/pdks
PYTHONPATH=packages/pijl-silicon/src OPENBLAS_NUM_THREADS=1
OMP_NUM_THREADS=1 uv run --no-project --with numpy --with scipy --with pytest
python -m pytest -q -p no:cacheprovider packages/pijl-silicon/tests/test_drc.py
-k cached_sky130_met1_2_bothcorners_focused`.

Result: **1 failed, 148 deselected in 1.37s**. `met1.2` remains `[]` against
the cached five boxes; `met1.6` remains exactly five. No independent Magic
was launched. No GF180 `inv_1` `output_slew` work was performed.

## Source-only reconstruction facts

The source snapshot is the installed Magic 8.3 revision 559 source commit
`2d29aa6a8c54efd5b146f0a47826a9c10341e43c`. No source was installed into the
repository or `$PDK_ROOT`.

* `drc/DRCtech.c:drcMaskSpacing` computes `setR = ~set1 & ~set2` and then
  iterates ordered tile-type pairs. For `touching_ok`, a pair with `i` in
  `set1` and `j` in `setR` creates a FORWARD cookie and a REVERSE cookie.
  The FORWARD target mask is `tmp1 = DBPlaneTypes[plane2] & ~set2` and the
  corner mask is `tmp2 = DBPlaneTypes[plane] & setR`; REVERSE is installed in
  table `[j][i]`. The actual `drcTile` table lookup is
  `DRCRulesTbl[to][tt]`. Consequently a contact/base boundary has `tt`
  equal to the contact type and `to == TT_SPACE`: it matches the same-set
  `TT_SPACE` cookie, not a cross-set contact/base spacing cookie.
* `drc/DRCbasic.c:drcTile` checks left and bottom boundaries, skipping
  same-type edges. FORWARD and REVERSE construct opposite outward search
  rectangles, apply the source corner mask, and call `areaCheck` for target
  material. `areaCheck` clips the target residue to the constraint and, for
  an extended corner, applies `drcRadialClear` with the exact Euclidean
  condition `(dx*bden+bnum)^2 + (dy*bden+bnum)^2 >=
  (sdist*bden+bnum)^2` to reject a corner outside the required circle.
* `drc/DRCtech.c:drcDerivedFlags` and `drcGetContactBorder` show that derived
  contact borders affect radial measurement, not a replacement of the
  residue error rectangle by a grown contact image. Any implementation must
  retain this distinction.

The current source-derived paint records for `allm1,m1fill` contain 20
`metal1` rectangles and eight `mcon` rectangles. The `m1`/`met1`/`metal1`
synonyms are the same Magic type and are not independent paint/~set edges.
The raw `mcon` residues include `[145,3825,315,3995]`,
`[605,2635,775,2805]`, `[605,5355,775,5525]`, and
`[1525,4505,1695,4675]`; the existing expanded `mcon/m1` contact images are
`[115,3765,345,4055]`, `[575,2575,805,2865]`, `[575,5295,805,5585]`, and
`[1495,4445,1725,4735]`. These are observed inputs only, not expected-box
filters.

## Remaining falsifiable work

Implement only the exact same-set `(set1,TT_SPACE)` cookie and its target
search/corner/radial semantics in the bounded prototype, then compare the
complete emitted set with the immutable five-box test and run regressions.
Do not substitute expanded contact images, subtract neighboring metal,
choose nearest targets, or replay only known expected contacts. If exact
source semantics cannot produce the complete five-box set, restore product
and tests and record the exact RED result rather than tuning coordinates.
