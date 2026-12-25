# sky130 met1.2 TT_SPACE cookie reconstruction: NOT VALIDATED

Status: EVIDENCE-ONLY NOT READY. The source-only reconstruction was attempted
only in an uncommitted helper under XDG_CACHE_HOME. Owned product and test
files are unchanged; no passing, parity, stage, or sign-off claim.

## Source and exact constraint

Installed Magic source version is 2d29aa6a8c54efd5b146f0a47826a9c10341e43c.
DRCtech.c:drcSpacing constructs the touching_ok same-set cookie with
setR = ~set1 & ~set2; DRCbasic.c:drcTile handles REVERSE by triggered(),
which clears REVERSE before target search. The actual TT_SPACE boundary is
therefore space|set1, not m1|mcon. drcDerivedFlags() is zero for these
operands: each set includes its own m1 residue. The observed 90 and 110 nm
endpoint widths must not be hard-coded as derived-border shortcuts.

## Helper result

Read-only binding of the existing inverter and allm1,*obsm1,m1fill gave 20
metal1 residue rectangles and eight mcon rectangles. Two literal candidate
searches were run: contact-as-source (explicitly rejected because mcon is in
both sets) and corrected true TT_SPACE source edges. The first emitted 36
wrong candidates; the second emitted 69 wrong candidates. Neither emitted
the frozen five-box set. Examples of incorrect output were
[1540,4300,1680,4440] and [1540,4505,1680,4580]. The helper did not alter
engine.py or any test. A simple target-box approximation is insufficient to
reproduce Magic's maximal-tile target selection and clipping.

The exact cached five boxes remain [1680,4335,1895,4440],
[1755,4335,1895,4440], [1680,4505,1695,4580], [1695,4505,1755,4580],
and [1680,4475,1755,4505]. The helper examples are intentionally wrong
candidates and are not observations. Product still emits met1.2=[]; cached met1.6 remains
exactly five. The experiment is rejected and must not be published as a fix.
No independent Magic was run and no $PDK_ROOT file was edited.

## Controls

The focused command was run before the helper and remains the inherited
failure: 1 failed, 148 deselected. Final controls: focused 1 failed, 148 deselected in 1.68s; full non-slow
132 passed, 1 preserved failed, 16 deselected in 34.26s. The sole failure is
the unchanged focused met1.2 assertion; met1.6 remains exactly five. No product/test weakening, protected artifact edits, or
GF180 inv_1 output_slew work occurred.
