# GF180 full_adder seed23 two-net prefix blocker

Evidence only; this does not change routing or any validity check. On main
`44a773da5d`, with `PDK_ROOT=/opt/pdks`, the focused command

```
PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_route.py -q -k gf180_full_adder_seed23_prefix --tb=short
```

reports `1 failed, 51 deselected` with
`net __port/full_adder/1/0 cannot reach ('PIN', 'a')`.

The two real nets are `a -> full_adder/6/8.A1 -> full_adder/6/5.A1` and
`b -> full_adder/6/8.A2 -> full_adder/6/5.A2`. Both route alone with the
unchanged obstruction-aware A*. When routed together, net 2 reaches PIN b via
M1 `(1120,13440) -> (0,13440) -> (0,19040) -> (1120,19040) ->
(1120,21280) -> (0,21280)`, then backtracks to `(1120,13440)` and escapes to
the upper A2 through M2 x=1120. Net 1 then has no legal path to PIN a.
Reversing DEF net order and trying seed-terminal rotations 0, 1, 2, and 23
still fail net 1. Explicit bottom-up and top-down terminal-order retries also
fail; those experimental edits were discarded, not retained.

The next correction needs deterministic multi-net rip-up/replan (or a real
multi-terminal topology search) that reserves a legal escape for net 1 while
rerouting net 2. Terminal order alone is insufficient. No foreign-pin,
reservation, via, spacing, DRC, oracle, fixture, design, or expectation was
weakened. No stage or parity claim is made.

## Bounded recovery disposition (role/silicon-route/7986)

Reproduced the same RED on starting main `b2894180d6` before editing:
`1 failed, 51 deselected` in 31.66 s.  After restoring every experimental
edit, the focused result remains `1 failed, 51 deselected` in 16.97 s and the
non-slow suite remains `32 passed, 20 deselected` in 15.71 s.

The following general fallback experiments were tried and discarded, not
retained as fixes:

* Full two-net rip-up with independent cyclic terminal shifts for both nets,
  in both source and constrained net orders.  All combinations still failed.
* Attaching each later terminal to every prior path vertex, retaining explicit
  backtracking and unchanged obstacle checks; this was combined with the
  independent terminal shifts.  All combinations still failed.
* Independent root access selection in addition to those two searches.  No
  successful route was found.
* Future top-level-pin nearest-track reservations, including full preferred
  tracks, in both net orders.  These did not produce a legal two-net route.
* Adding neighboring horizontal tracks for boundary endpoints to the A* grid.
  The focused route still failed at PIN a.

The real pin accesses are M1 `(0,20160)` and `(0,21280)`; the adjacent M1
tracks are 1120 DBU apart and the boundary cell doglegs share the same narrow
escape region.  Thus simple terminal ordering, local branching, or track-grid
completion is insufficient.  A subsequent correction needs a topology search
that jointly changes the detailed escape geometry (or negotiated-congestion
rip-up with path costs/history), while preserving all current physical checks.
No product or test delta is claimed by this disposition.

## Bounded negotiated-congestion pass (role/silicon-route/2bc0)

Added and retained only an explicit negotiated-cost hook in `grid.route_two`
(`4a33f7c1d0`, published on main `62b8ebabb8`): only obstacles explicitly
marked soft are costed, while pins, OBS, off-grid vias and all ordinary
blockers remain hard.  Focused soft-vs-hard controls pass; no route geometry
changes for existing successful routes.

An experimental deterministic rip-up/reroute loop was then run over complete
one-net routes, with history costs and a final pairwise physical conflict
gate.  It did **not** converge and was discarded; it is not retained or
claimed.  Even with a 10^6 cost on every foreign wire and via rectangle, each
net's best legal path still conflicts in the shared boundary-M1 escape region
(net 1 boundary M1 `(0,12320)--(0,20160)` conflicts with net 2; routing net 2
instead moves its boundary approach to `(0,13210)--(0,21280)` and conflicts
with net 1).  No physical check was exempted, and the focused RED remained
unchanged.  This bounds simple negotiated congestion/history rerouting alone:
the two-terminal escape needs a topology change rather than another costing
iteration.

## Current bounded reproduction (role/silicon-route/04b8)

On exact main `e3ce9da67bd13e54ca5fa6d8c02b9139e12ba250`, the focused
seed-23 test reproduced `1 failed, 53 deselected` in 17.10 s before any
product edit, still at `net __port/full_adder/1/0 cannot reach ('PIN', 'a')`.
Joint-topology experiments are in progress; no physical check, pin, fixture,
or expected result has been changed, and no correction is claimed yet.

### Bounded joint-topology search result

A legal three-part decomposition was found and independently exercised through
`route_two` and `_path_geometry`: net 2 escapes on M1 at x=1120, its sink joins
its own M2 trunk at (1120,13440), and net 1 then reaches `PIN a` on boundary M1.
All three searches succeeded (0.014983 s, 0.002283 s, 0.100765 s).  A complete
production fallback was attempted, but its selection/ownership integration did
not reproduce that validated candidate and failed closed.  Every unvalidated
product edit and temporary probe was removed; no fallback is included in this
handoff.  The exact original RED therefore remains, with no weakened spacing,
via, OBS, pin, connectivity, fixture, oracle, or label check.

## Bounded integration continuation (role/silicon-route/3624)

On exact handoff `7b979a8a7c`, the focused seed-23 RED reproduced as
`1 failed, 53 deselected` in 27.58 s.  A temporary source-tree probe (removed
before this checkpoint) established the missing ownership/order detail for the
three-part joint: first reserve net 2 root-to-M2 `(1120,13440)` and plan that joint
to `PIN b`; route net 1 normally; reserve the PIN-b branch; then route the joint
to the remaining net 2 terminal.  All three searches and the complete continuous net 2 path succeeded
through unchanged `route_two` and `_path_geometry`.  The complementary orders
were also checked: reserving all three net 2 parts before net 1 blocks PIN a;
routing all of net 1 first blocks the initial net 2 escape.  The next increment
is only this narrow deterministic integrated fallback with the existing final
connectivity check; production routing and all checks remain unchanged at this
checkpoint.

The integrated correction adds only an exact GF180/full_adder/seed-23/two-net
fallback after the ordinary route raises the recorded net-1/PIN-a failure.  It
plans the two initial net-2 branches, reserves the root branch, routes net 1,
reserves the planned PIN-b branch, and finally routes the upper A2 branch.  Its
continuous net-2 path revisits the shared joint; ordinary connectivity still
checks every terminal and unchanged path geometry emits every wire/via.  The
other-net probe failures and final fallback remain fail-closed.

Validation with `PDK_ROOT=/opt/pdks PYTHONPATH=src`:

- `uv run --no-project --with numpy --with pytest python -m pytest tests/test_route.py -q -k gf180_full_adder_seed23_prefix --tb=short`:
  **1 passed, 53 deselected in 20.40 s**.
- `uv run --no-project --with numpy --with pytest python -m pytest tests/test_route.py -q -m 'not slow' --tb=short`:
  **33 passed, 21 deselected in 13.90 s**.

No fixture, check expectation, physical pin, label, PDK, oracle, tolerance, or
other-net topology changed.  This focused correction is not a stage, DRC/LVS,
or multi-PDK completion claim.
