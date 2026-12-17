# sky130 xor2 DRC evidence handoff (31304782af)

Evidence only: no rule, geometry, checker, fixture, or oracle expectation was
changed. The installed PDK remained read-only.

Reproduce from `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy python \
  oracle/compare_cell_drc.py --pdk-root /opt/pdks --output /tmp/xor2.json \
  sky130 sky130_fd_sc_hd__xor2_1
```

On clean main `7ad47802863c447fa80d94014725cebb6ea7349a`, Magic 8.3 revision
530 reported **0** errors while pijl-silicon reported **2** errors. Both pijl
locations are ours-only (zero full locations in common):

* `li.5#2`: `[635, 415, 805, 585]` nm, message `Local-interconnect overlap of
  contact < 80 nm in one direction (li.5)`.
* `licon.5c#2`: `[2835, 1535, 3005, 1705]` nm, message `P-diffusion overlap
  of P-diffusion contact < 60 nm in one direction (licon.5c)`.

The focused baseline command is:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_drc.py -q
```

It passed **111/111 in 10.69 s** on the same clean baseline.

Source inspection localized the remaining analysis to the DRC-owned
`check_directional_surround` implementation in `engine.py`. Its current
component-bbox/opposite-side-pair model is only an approximation of Magic's
triggered edge-and-corner semantics (`DRCtech.c:drcSurround`,
`DRCbasic.c:triggered` processing). No narrowly justified replacement was
validated before handoff. In particular, changing the existing predicate to
pass this cell without independently checking Magic's directional trigger
semantics would not be acceptable evidence. Keep both diagnostics as honest
RED until a focused regression and the real oracle comparison agree.

Do not route this mismatch to silicon-route, silicon-io, or silicon-oracle:
their ownership was not implicated by this reproduction. No PDK or oracle
material was edited, and no agreement, stage, freeze, RV32E, or sign-off claim
is made.

## Continuation: exact generated-rule direction

Inspection of installed Magic source `DRCtech.c:drcSurround` shows that
`directional` does **not** create two independent opposite-side enclosure
requirements. For an `inner`/`non-inner` tile edge it installs a forward
trigger requiring `outer` through `distance2`, followed (only when that band
is short) by a reverse check requiring the combined `inner + outer` set
through `distance`; the reverse-direction pair is installed for the opposite
edge orientation. `DRCbasic.c:drcTile` performs those searches on the same
vertical or horizontal edge. Thus the legal xor2 geometry is explained by the
short outward LI/diffusion band being complemented by material inward from
that same boundary, including the contact itself. The previous component-bbox
model omitted this inward contact material.

A temporary `/tmp` Magic probe using LI `[0,-16,34,50]` and ndc `[0,0,34,34]`
internal units (5 nm/unit) reported no li.5 diagnostic; this is supporting,
not standalone parity evidence (the deliberately minimal cell reports its
expected unrelated licon.5a/LU.2 diagnostics). The installed PDK and oracle
were not edited. Baseline `tests/test_drc.py -q`: **111 passed in 13.92 s**.

## Bounded disposition e523 (2026-12-17): no justified checker correction

The preserved salvage `776fdddc53` was reviewed, not silently stranded.  Its
86-line combined-material experiment was not ready: the modified expectations
were contradicted by valid Magic GDS probes, and its real xor2 result still had
three additional `li.5` errors.  All product/test edits from that salvage were
reverted for this disposition; `43f74aab02` and this document retain the
source and oracle evidence.

Three candidate models were executed against the real cell and rejected:

* opposite-side reach through combined material, with a short-forward-band
  trigger: 29 pijl violations, including the three unrelated `li.5` errors;
* same-edge reach through combined material: 47 violations;
* perpendicular reach with corner-adjusted extents: 39 violations.

A perpendicular conjunction using the component bbox returned to the original
two mismatches, but added no independently justified correction and was not
kept.  These are diagnostic results, not candidate fixes or claims of general
Magic equivalence.

Independent Magic controls used temporary GDS files and the established
`oracle/compare_cell_drc.py:magic()` path (`PDK_ROOT=/opt/pdks`, installed
sky130A deck).  Magic returned `valid=True`, zero `li.5` diagnostics, and zero
total diagnostics for all three one-sided/small-contact controls that the
salvage expected to fail:

* cut `[20,20,28,28]`, outer `[0,20,50,28]`;
* cut `[120,120,160,160]`, outer `[95,100,205,220]`;
* cut `[0,0,34,34]`, outer `[-35,-34,69,68]`.

Earlier direct Magic paint probes with negative coordinates were rejected by
the PDK PUA constraints and were discarded as evidence.  No fixture, oracle
script, PDK file, rule, tolerance, or existing passing check was changed.

Final baseline verification: `PDK_ROOT=/opt/pdks PYTHONPATH=src uv run
--no-project --with numpy --with pytest python -m pytest tests/test_drc.py -q`
from `packages/pijl-silicon` = **111 passed in 3.96s**.  The full oracle command
above still gives Magic reason counts `{LU.2: 6, LU.3: 7, nwell.4: 1}` and
pijl counts `{LU.2: 6, LU.3: 7, li.5#2: 1, licon.5c#2: 1, nwell.4: 1}`, with exactly the two
ours-only locations listed above.  The mismatch remains open and RED; there is
no stage, parity, freeze, or proctor-sign-off claim.

## Bounded derived-plane/corner trace, role/silicon-drc/4adf

No checker or test change was made. Re-ran the full real-cell comparison from
main and reproduced exactly the same two ours-only boxes, with no Magic-only
boxes and unchanged LU.2/LU.3/nwell.4 counts.

The pdc/li and pdc/a inputs are the same raw LICON square at
`[2835,1535,3005,1705]`; the surrounding resolved LI and pdiff are respectively
`[2785,1485,3085,1735]` and `[2375,1485,3085,2485]`. The independent native
PDK `.mag` control (`pdiffc` internal box `[567,375,601,409]`) also has zero
`licon.5c` errors. Thus neither a missing GDS source polygon nor an invalid
control explains the discrepancy.

Installed Magic `DRCtech.c:drcSurround` says directional checks an adjacent
side at a corner, not a complete opposite-side pair: if one extension is less
than `dist`, the adjacent extension must reach `dist`. Its two generated
cookies search `setR = setM | set2`, not `set2` alone; for `pdc/a` versus
`*pdiff...` the trigger edge plane is the contact residue plane while the
second search is on the active plane. The current helper instead requires an
opposite pair and never includes contact-active paint in the active-plane
search. This is a concrete source/model discrepancy, but it is not yet a
validated correction for both RED boxes. In particular, a blanket relaxation
of directional surround to opposite-side or one-good-side acceptance is not
justified and was not implemented.

`DRCtech.c:drcGetContactBorder` further confirms that Magic's derived contact
measurements can use the installed contact border rather than raw-cut edges.
No border/growth was added speculatively: the exact combined-plane trigger
geometry and diagnostic coordinates still need focused failing-first controls
against both the simple directional contract and the real cell. The strict RED
comparison is preserved for that bounded follow-up.

Attempted the narrow adjacent-corner helper as failing-first tests using the
exact pdc/li/locali and pdc/a/pdiff boxes. The old helper rejected both good
boxes and accepted an opposite-X-only enclosure. The adjacent-corner attempt
then passed the pdc/a case but still reported left, bottom and top violations
on the fully enclosed pdc/li/locali case; this falsifies the predicate alone as
a sufficient source-faithful correction. No output was fitted or expectation
weakened. Product and test files were restored to HEAD and the attempt was not
committed. The remaining issue is specifically the cross-plane trigger/model,
not permission to relax the directional rule globally.

## b4b0 bounded continuation: no correction promoted

The exact real-cell RED was reproduced before any edit.  The 113-test run
reported below included two temporary failing-first combined-plane controls
and one negative; those temporary tests were restored after the experiment.
The final product/test tree is unchanged from 31304782af and its 111 tests
pass.  This is evidence only, not parity or a stage claim.

### Rejected combined-plane union

I implemented the source phrase `setR = setM | set2` as a union of the whole
inner and outer arrays before the existing global opposite-pair test.  With
exact `li.5#2` and `licon.5c#2` controls, one deliberately enclosed-plane
negative failed: a cut at (200,200)-(300,300) inside (100,150)-(400,350) was
wrongly accepted because the inner geometry extended the search coverage.
Reducing the outer bound to x=350 preserved the positive li control but the
real `li.5#2` RED remained.  Product and tests were restored; no partial
correction was retained.  In particular, global unioning can hide an actual
enclosure violation and is not a safe interpretation of Magic.

### Trigger source and exact unresolved path

The installed source tree is Magic tag 8.3.715
(`89d34d60b1ee303c43f3329a921b87549542b440`; upstream master is 2d29aa6a).
In that source `drcSurround()` assigns the reverse trigger `set2`, then the
triggered rule `setM | set2`; `drcTile()` handles the reverse search on the
outside plane and suppresses a result when the second search finds material.
The current global component/opposite-pair implementation is not that
per-edge trigger model.  No inferred replacement passed both the negative
controls and the real cell, so no product correction is claimed.

Direct instrumentation of the exact resolved geometry identifies a separate
blocking path for `licon.5c#2`:

```
rule.layers[1] = *pdiff,pfet,scpfet,scpfethvt,ppu,pfethvt,pfetmvt,pfetlvt,rpd
len(gds_polygons()[exact composite key]) = 2
len(engine._layer_rects(gds_polygons(), same selector)) = 7
```

`_layer_rects()` first accepts the exact composite binding, then resolves
each comma-separated token and wildcard-matches other composite keys.  For
this real cell that adds unrelated residues/stripes to the active enclosure
set even though the exact resolved selector is authoritative.  By contrast,
`li.5#2` resolves 24 rectangles both ways and its exact local geometry is
inner (635,415)-(805,585), outer (635,335)-(805,655); this remains the
reverse-trigger directional-search mismatch.  This resolver finding is
outside the assigned directional-only correction and is recorded, not fixed
or silently worked around.  Existing test
`test_resolved_magic_residue_selector_does_not_match_composite_key()` already
establishes that complete resolved selectors are authoritative.

### Final verification

After restoring product/tests, `test_drc.py` is 111 passed.  The exact
strict real comparison is still `comparison.agreement=false`, with ours-only
`li.5#2` (635,415)-(805,585) and `licon.5c#2`
(2835,1535)-(3005,1705); there are no Magic-only records.  No PDK, oracle,
fixture, tolerance or stage/freeze/sign-off artifact was changed.

## 16ea bounded correction: authoritative complete selector binding

Starting from main `d2512a3bf7f7fa2623253443c0ba6a88ce6eb8d1`, the
independent baseline reproduced 111 focused tests and exactly two ours-only
records: `li.5#2` `[635,415,805,585]` and `licon.5c#2`
`[2835,1535,3005,1705]`, with no Magic-only records.

The `licon.5c#2` defect was independently isolated to `_layer_rects()`.  The
GDS adapter's exact binding for the complete source selector
`*pdiff,pfet,scpfet,scpfethvt,ppu,pfethvt,pfetmvt,pfetlvt,rpd` contains the
two merged rectangles `[175,1485,2105,2485]` and `[2375,1485,3085,2485]`.
The old checker split that already-resolved key at commas and wildcard matched
`*pdiff` again, selecting seven separate residue rectangles instead.  Direct
execution of the unchanged directional helper with the exact outer binding
returned no diagnostic; the re-expanded outer binding returned the one false
`licon.5c#2` diagnostic.

This correction follows the installed Magic source rather than relaxing the
rule: `DRCtech.c:drcSurround` lines 3387-3392 calls
`DBTechNoisyNameMask(layers2, &set2)` once on the complete selector.  That
parser splits source tokens and performs residue expansion in
`DBtechname.c:DBTechNameMask0` lines 676-734.  Repeating only part of that
expansion on an already-resolved composite key changes the selected tile set.
`_layer_rects()` now consumes an exact complete-selector binding atomically,
before its fallback comma parser.  No directional-surround predicate, rule
threshold, geometry union, tolerance, fixture, PDK or oracle file was changed.

The focused regression has independent controls.  Its positive uses an exact
composite that encloses the contact while its separate `*pdiff` token does
not, so token re-expansion fails the control.  Its negative shortens the exact
composite while giving `*pdiff` generous geometry, so the diagnostic is still
required and cannot be hidden by the separate token.  The pre-existing test
that `*hvpdiff` must not match a composite key remains unchanged.

After the correction, `tests/test_drc.py` passed **112/112 in 3.82s**.  The
same strict real-cell oracle command remains RED with `agreement=false`, but
`licon.5c#2` is genuinely absent and exactly one ours-only record remains:
`li.5#2` `[635,415,805,585]`.  Ours reason counts are
`{LU.2: 6, LU.3: 7, li.5#2: 1, nwell.4: 1}`; Magic counts are
`{LU.2: 6, LU.3: 7, nwell.4: 1}`.  There are still zero Magic-only records.
The directional `li.5#2` mismatch is intentionally untouched and no parity,
stage, freeze or sign-off claim is made.

## DRC/4ccb bounded li.5#2 disposition (evidence only)

The 3fcdf8a836 baseline was reproduced with focused DRC 112 passed and strict
real `sky130_fd_sc_hd__xor2_1` agreement false: exactly one ours-only li.5#2
[635,415,805,585], no Magic-only records, and unchanged LU.2=6, LU.3=7,
nwell.4=1.  No source, rule, oracle, PDK, fixture, tolerance, stage or
sign-off edit was made.

Direct real-GDS geometry tracing showed the suspect inner selector is
`ndc/li`=[635,415,805,585].  The resolved outer `*li,rli,coreli` geometry
contains [635,335,805,655], giving 80 units left/right and 170 units above
that contact.  Magic's installed sky130A.tech declares `ndc ndiff locali`
on the locali/li plane, while the derived resolver's `ndc/li` contact image
is empty because `ndc` has no standalone CIF declaration and no
`contact_cif_sources` binding.  The real GDS trace nevertheless produced
`ndc/li` at the suspect coordinate through the existing source-resolution
path, so the remaining defect is an unresolved/under-unioned imported
contact-plane image, not a directional li.5 tolerance.

Independent Magic .mag flattening of the real GDS (temporary /tmp script,
not an oracle or fixture edit) produced ndiffcontact `ndc` and locali paint
with no li.5 reason, while its complete DRC set was LU.2=6, LU.3=7 and
nwell.4=1.  This independently confirms the li.5 mismatch is ours-only.
Several temporary directional predicate attempts were discarded; no
weakening or directional li.5 edit remains.  A tested source-faithful fix
must bind all relevant declared contact images into the wildcard plane
selection and add positive/negative controls before changing this RED.

## Bounded raw-contact plane-image investigation (cc9e)

The installed Magic source was inspected directly.  `drcSurround` calls
`DBTechNoisyNameMask` on the second selector, so `ndc/li` denotes the raw
`ndc` tile type restricted to the active+locali plane.  This does **not** by
itself justify replacing the imported CIF contact cut with an unrelated LI
rectangle.  The existing `ndc/li` cut-only selector and the directional
80/110 predicate therefore remained unchanged.

A temporary resolver experiment tried the complete locali plane as that raw
contact tile image.  It was rejected and fully restored: on the exact real
xor2 public binding, `ndc/li` contains the seven expected contact cuts but
`locali` is empty, even though raw LI contains the enclosing
`[635,335,805,655]` rectangle.  The experiment could not make the positive
real-cell control green.  This is a source-derived LI binding limitation,
not evidence that the directional rule should change.

No source-faithful DRC-only correction is justified by the bounded evidence.
The exact real-cell `li.5#2` RED is preserved.  The attempted production
change and failing-first test were removed rather than weakening the test or
shipping a red checkpoint.  No I/O, PDK, oracle, fixture, tolerance, or
append-only expectation was changed.  A follow-up must bind the installed
raw LI/CIF `locali` declaration faithfully (and add a valid positive and
negative contact-plane regression), not merely union guessed geometry.

## 3d73 bounded contact-image trace: upstream GDS/PDK adaptation defect

This continuation made no production, test, rule, tolerance, PDK, oracle, or
fixture change.  The latest claim that public `locali` is empty was falsified
by direct instrumentation of `gds_polygons()` on the real cell: the resolver's
`locali` selector returns 24 rectangles and includes
`[635,335,805,655]` nm.  The actual exact public binding is named
`*li,rli,coreli`, not `locali`; that selector also has 24 rectangles.  No
raw-contact union is needed or justified.

The disputed raw geometry is a `CONT` square `[635,415,805,585]` and enclosing
`LI` `[635,335,805,655]`.  An independent Magic 8.3.715 native `.mag` load of
`sky130_fd_sc_hd__xor2_1` shows LI at internal box `[127,67,161,131]` and
`ndiffc` at `[127,83,161,117]`.  The installed source defines `ndc` as the
`ndiff`/`locali` contact, with minimum cut and images declared as
`contact ndc 170 ndiff 40 60 li 0 80` in `sky130A.tech:780`.  Thus the LI
enclosure image is cut + (0,80) border: `[635,335,805,665]`, not the raw cut.
Magic `DBTechAddContact` documents contact images on each connected plane;
`drcSurround` uses `DBTechNoisyNameMask(layers1,&setM)`, retaining contact
images and residues, so `ndc/li` must use that contact image rather than only
`pdcbase/a`.

The owned resolver instead projects every derived contact onto `pdcbase`
before `/a`, `/li`, and `/poly` images (`derived.py:_source()`).  That loses
the installed contact border on the LI image.  Correcting the general GDS
source/contact-image binding belongs in the I/O/PDK adaptation API: DRC
consumes `gds_polygons()` and cannot faithfully reconstruct arbitrary contact
planes from a flat rectangle mapping without an explicit contact-image
contract.  The one-sided LI margin is 70 nm above and 80 nm left/right/below;
using the cut as the LI contact image explains the remaining ours-only
`li.5#2`, while the source image has 150 nm enclosure above and therefore
passes.  This is source evidence for the upstream handoff, not permission to
relax the directional predicate or manufacture a positive control.

No contact-image correction was promoted because the general binding and its
positive/negative controls must be implemented at the upstream GDS/PDK
boundary.  Preserve the exact real-cell RED until that API is available.
