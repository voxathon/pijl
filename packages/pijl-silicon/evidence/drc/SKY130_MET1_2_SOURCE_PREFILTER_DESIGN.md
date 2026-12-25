# sky130 `met1.2`: source immediate-neighbor prefilter and per-target `areaCheck`

Status: sole-owner pre-product design on main `d82a2f775c`; EVIDENCE-ONLY,
NOT READY. No readiness, stage, parity, convergence, freeze, score or sign-off
claim. Historical RED evidence is preserved; the rejected 133-raw-hit/62-box
naive clip-union experiment is not reused as an algorithm.

## Cause established from installed Magic 8.3.717 source

Source `/home/agent/magic` is at `2d29aa6a8c54efd5b146f0a47826a9c10341e43c`.
For each individual `(i,j)` touching-ok cookie, `DRCbasic.c:drcTile` constructs
one edge-and-corner `errRect`, then has a source fast-reject: if the tile
immediately adjoining the checked edge covers that complete search rectangle,
is on the cookie target plane, and its type is in `drcc_mask`, the whole cookie
is skipped. Otherwise `DBSrPaintArea` visits each matching maximal target tile
once and `areaCheck` clips that tile first to the DRC check clip and then to
this one cookie constraint. `areaCheck` applies the radial tests to the
clipped rectangle and calls the error function per surviving target. Thus a
clip-union, source-prefilter-before-cookie evaluation, or global target filter
has different semantics. Duplicate suppression belongs only after all
individual cookie/area evaluations, in the canonical diagnostic set.

## One coherent source-faithful approach

Retain the explicit typed MCON/m1/TT_SPACE maximal plane and all four
unequal-set individual cookies from the source audit. For every triggered
edge, construct the FORWARD/REVERSE BOTHCORNERS search exactly, then apply the
immediate-neighbor full-constraint target prefilter before target enumeration.
For each remaining matching target tile, independently evaluate `areaCheck`:
positive-area intersection with the check clip and cookie constraint,
contact-derived edge/target border, and exact integer radial clearance. Emit
that target's clipped box; only after all callbacks, canonicalize/deduplicate
identical diagnostics. There is no clip-union, cached-box predicate,
cell/hash special case, pairwise-gap fallback, remote-target union, coordinate
tuning, or batch of algorithm variants.

New generic controls will separately exercise full-cover immediate-neighbor
rejection, a partial neighbor that does not reject, and two target tiles that
remain separate callbacks before final deduplication. These controls test the
shared algorithm, not sky130 coordinates.

## Exact success evidence and stop condition

The unchanged cached routed-inverter regression must emit exactly these five
`met1.2` boxes and no others:

```
[1680,4335,1895,4440] [1755,4335,1895,4440]
[1680,4505,1695,4580] [1695,4505,1755,4580]
[1680,4475,1755,4505]
```

It must preserve exactly the existing five `met1.6` boxes. Run the focused
cached controls, the new generic controls, and the complete non-slow owned DRC
test file with unchanged deselection counts and no hidden historical failure.
An exact cached result alone is not parity; a candidate additionally requires
fresh different-role audit. If any remote or missing box remains, stop with
exact callback evidence and byte-restore unvalidated product/tests rather than
trying another replay family.

## Existing tests and protected material untouched

`test_cached_sky130_met1_2_bothcorners_focused`, its five-box assertion,
met1.6 control, fixture, and cached Magic observation remain byte-identical.
Only new generic tests may be added to the owned original test file. No
per-PDK rule/test file, oracle, design, score, SKIPPED, RUN-LOG, PDK or other
protected artifact is edited. No independent Magic is launched and no GF180
`inv_1` `output_slew` diagnosis or reproduction is performed.
