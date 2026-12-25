# sky130 `met1.2`: unequal-set REVERSE BOTHCORNERS direction

Status: sole-owner pre-product design. Parent main:
`1acd6bab3c0b6b08f731d2198fa56683df789fef`.

## Cause and genuinely new approach

The five cached `met1.2` boxes lie inside physical metal1, while the latest
FORWARD source-cookie trace found only TT_SPACE on the coincident m1 plane.
The new investigation is the **opposite, REVERSE companion cookie** generated
by installed `DRCtech.c:drcMaskSpacing` for the unequal sets
`allm1,m1fill` and `allm1,*obsm1,m1fill`.  In particular, replay the REVERSE
BOTHCORNERS search direction and its target clipping from an ordinary source
edge, rather than again constructing more paint/tile candidates for FORWARD.

First establish, directly from installed source, the REVERSE source-side and
target-side masks after `DRCbasic.c:drcTile` clears REVERSE.  Then bind those
masks to the existing source-derived per-type records and replay the source
edge continuation and `areaCheck` radial/clipping equations.  Record the first
missing state separately for source edge, target tile and clip.  This differs
from the rejected FORWARD cookie, source-prefilter, TT_SPACE, same-type paint
transport, exact-paint, sparse-neighbor, maximal-partition and complete-plane
experiments: none of those retained a product correction based on the unequal
set's REVERSE target search.

## Success evidence and bounded disposition

Retain a shared product change only if the source-derived REVERSE semantics
produce exactly the five immutable cached boxes in
`tests/test_drc.py::test_cached_sky130_met1_2_bothcorners_focused`, the
same-layout `met1.6` assertion stays exact, and the owned focused NON-SLOW DRC
regressions show no new failure.  No coordinate-specific branch, expected-box
filter or independent Magic run is permitted.  Otherwise restore product/test
bytes and commit an additive EVIDENCE-ONLY NOT READY result with exact old/new
locations, commands, hashes and the first unresolved source state.

## Existing tests left untouched

The frozen cached routed-inverter observation and fixture, sky130 per-PDK rule
files/tests, all existing DRC tests and expected locations remain unchanged.
The focused RED itself, its `met1.6` control, synthetic unequal-selector
controls, contact/area controls and the broader owned NON-SLOW DRC regression
selection are the untouched validation controls.  No GF180 `inv_1`
`output_slew` reproduction/diagnosis, PDK/oracle/design/score/SKIPPED/RUN-LOG
edit, sign-off, stage, parity or readiness claim is made.
