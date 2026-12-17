# sky130 xor2 DRC evidence handoff (main 7ad4780286)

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
