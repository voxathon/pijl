# sky130 `met1.2`: exact-type plane elements before the width predicate

Status: sole-owner pre-product design; EVIDENCE-ONLY, NOT READY.
Parent main: `7f32e190f2b43dc932f3641a3e39291c8d943344`.

## Remaining unexplored distinction

The newest complete-type-plane result (`25e69cbbe1`) rejected incomplete
metadata transport, but it did not independently test whether Magic's five
cached boxes are emitted from **separate exact-type plane elements** rather
than from two touching/same-paint source records merged before the spacing
width predicate.  Installed `database/DBpaint.c` `CANMERGE_X`/`CANMERGE_Y`
requires `TiGetTypeExact(t1) == TiGetTypeExact(t2)`: `mcon` and `metal1`
therefore remain distinct maximal elements even where they touch, while
`metal1`/`m1`/`met1` are aliases of one exact type and must not form an edge.
This is the single hypothesis for this bounded continuation.  It is not a
retry of synonym merging, whole-selector connected components, guessed
pairwise spacing boxes, or a cell-specific coordinate rule.

## One bounded approach

Construct the metal plane from the existing source-paint transport, but keep
separate maximal rectangles for each exact Magic type.  Canonicalize aliases
within one type, include the contact's plane residue rather than treating its
cut as a second metal rectangle, and fill all remaining elementary cells with
`TT_SPACE`.  Apply the unequal-set `touching_ok` FORWARD/BOTHCORNERS cookie to
each real left/bottom edge with unequal exact types, using `planeTypes - set2`
as target and `~set1 & ~set2` as the corner mask.  Reproduce the source
left/bottom corner-continuation conditions, the 140-nm search extension and
Euclidean corner rejection, and clip each target exact-type element to the
search rectangle as `areaCheck` does.  Dedup only identical emitted boxes.
Do not merge across exact types, add guessed REVERSE/fallback findings, or
change any expected cache.

Add one focused synthetic control proving that touching `mcon`/`metal1`
remain distinct while synonym duplicates do not create an edge.  All current
focused, same-layout `met1.6`, generic and cached sky130 tests remain
unchanged and must run as controls.

## Retain/reject criterion

Retain product code only if the unchanged cached routed-inverter assertion
produces exactly Magic's five `met1.2` boxes, with no new failure in the
owned non-GF180 DRC selection and the installed cached sky130 controls.
Otherwise restore product and test files byte-identically and commit an
EVIDENCE-ONLY NOT READY result with exact old/new numbers and hashes.  No
independent Magic run, PDK/oracle/frozen edit, protected GF180 slew work, or
stage/parity/sign-off claim is permitted or made.
