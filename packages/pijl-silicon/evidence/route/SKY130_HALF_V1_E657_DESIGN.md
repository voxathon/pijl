# sky130 half_adder/v1 e657 access-boundary design note

**Design checkpoint; not a completion, convergence, DRC, LVS, parity, stage,
score, freeze, or sign-off claim.**  Base is exact current main
`d4cfa74832e91470a94f3f0bdcb134596aa9b5f7`.

## Measured current-main baseline

Using unchanged `_wake1323_f9ea_probe.py`, retained placed DEF/state, and
`PDK_ROOT=/opt/pdks`, main reproduced iterations 1..12 overuse
`72,36,36,36,36,36,36,36,8,8,8,8`; corresponding conflict pairs were
`36,18,18,18,18,18,18,18,4,4,4,4`, with resource overuse zero throughout.
The unchanged non-slow route suite passed **61/25 deselected/0 failed in
21.03 s**.  At the residual plateau, all eight shapes belong to VPWR: one
paired route at x=3220 DBU crosses the *other* macro's contiguous horizontal
met1 VPWR rectangle `(920,10400)-(7360,11360)` at y=10540; another at
x=1380 DBU crosses that same met1 rectangle at y=10880.  The geometry also
contains met2 and met3 taps.  Existing access selection considers only each
met1 rectangle centre and therefore forces VPWR onto the horizontal rail
centreline even when a via changes layer on the first edge.  This is the
measured access restriction to investigate, not a proposal to ignore a rail,
rename a net, or weaken any check.

## One bounded approach

Replace only same-pin LEF access *construction* with deterministic
track-aligned entry candidates derived from the actual source rectangle.
For an ordinary segment candidate, admit an exact point on an existing
source track (not a new guessed grid) when it lies in the source rectangle;
retain the existing exact centre as electrical access.  Continue requiring
both layers of every via to be on legal tracks.  Generate and use the
candidates uniformly for every pin/net/PDK, with no design/cell/pin-name
special case and no candidate accepted solely by geometric whitelist.
Every generated full net remains subject to the unchanged complete-set
foreign-net strict DRC/finite-connectivity/reachability gate.  Access through
a terminal's own source rectangle remains limited to the documented own-net
terminal clearance.  This is a single access-model change; the prior rejected
boundary exclusions, frozen-net trees, checker changes and track-grid
rewrites are not part of the approach.

## Numeric success evidence required

On the exact retained input, report each iteration's pairs/physical/resource
counts and timings.  Acceptance requires a strict accepted candidate with
zero distinct-net physical and resource violations, every terminal reached,
finite positive area compliance and unchanged complete-set final checks.
Required controls are the unchanged eight-shape/4-pair baseline, zero new
resource/physical violations on already routing tests, no special-case
exception, and full non-slow route results.  If legal access does not yield
a strict zero-violation candidate, preserve its numeric RED and stop rather
than bypass the gate.

Existing `tests/test_route.py` cases and frozen `_sky130_half_v1_placed.def`
and `_sky130_half_v1_iter12.pkl` remain untouched.  Any later focused test
addition will retain normal different-role review; this evidence-only design
checkpoint does not alter product code or tests.
