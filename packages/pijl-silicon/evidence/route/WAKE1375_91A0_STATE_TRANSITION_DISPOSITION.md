# Wake1375 / 91a0 sky130 half_adder/v1 state-12 terminal/topology disposition

**EVIDENCE-ONLY NOT READY.** Product and production tests are unchanged from
main `fa8037620b58aa5b6f9e52526d6bfe5ac5ec6254`; no READY, convergence, or
Stage-3 claim.  No Magic, no parked GF180 replay, no PDK edits.

## Preserved controls

- WIP checkpoint `23d5be06fb` committed the exact state-12 identity and
  terminal controls.  State pickle SHA256:
  `c126de186b4cad476d2afedc37cf735f7df1bb37bd4e5dc84943f6742baa5610`.
- Existing fresh baseline remains physical overuse
  `72/28/16/24/28/16/16/16/16/16/16/8`, resource
  `0/1/2/0/0/0/0/0/0/0/0/0`; the historical rejected real transition is
  four pairs/overuse8 before and twelve pairs/overuse24 after.  The newer
  orchestrator audit/2b05 independently reports 30 iterations, overuse8,
  resource0 after iteration4, same net1 terminal failure.
- `_wake1367_91a0_terminal_probe.py` proves the two cell terminals alone route
  (8 points), while the full terminal model fails.  The terminal probe and raw
  JSONL are in the WIP checkpoint; its results are not a routing pass.

## New exact state-transition evidence

`_wake1367_91a0_state_transition.py` starts from the saved state-12
`previous_routes`, reconstructs explicit supply nets, and applies the current
conflict rectangles only as a diagnostic.  It emits exact points and vias for
both nets and invokes the unchanged `validate_candidates` final gate.
The script requires the rejected temporary `_route_once` conflict hook; that
hook was used only in a disposable worktree copy and removed after execution.
Raw output is `_wake1367_91a0_state_transition_raw.jsonl`.

Results (elapsed 9.752786949s):

1. The four conflict entries are one unique pair: net1 met1 rectangle
   `(0,6320,140,10720)` versus VPWR met1 `(0,10740,1520,11020)`.
2. Reconstructed VPWR detour points:
   `(1,3220,10540) -> (1,1380,10540) -> (1,1380,10880) ->
   (1,0,10880) -> (1,1380,10880) -> (1,1380,10540) ->
   (1,3220,10540)`, no vias.
3. Net1 subsequently routes as 19 points with two `L1M1_PR` vias at
   `(460,7820)` and `(1380,11220)`.  Its path includes the legal detour
   `(1,1380,10580) -> (1,1380,11220) -> (0,1380,11220)`.
4. Exact emitted-geometry final gate still rejects net1:
   `(320,7680,600,10720)` conflicts with VPWR
   `(0,10740,1520,11020)`; layers1/1, spacing280dbu, unit2000.

Thus a legal search path exists, but the candidate/emitted geometry does not
preserve the obstacle clearance needed by that path.  The measured failure is
candidate preservation (or the corresponding per-edge blocker mapping), not a
claim of infeasible legal topology.  The failed edge is the met1 vertical
segment at x=460, y=7820..10580, emitted as `(320,7680,600,10720)`; its
20dbu gap to VPWR is below 280dbu.  The later x=1380 detour does not remove
this earlier retained branch.  Any next experiment must validate this exact
emitted rectangle and all other edges, not just path existence.

## Additional diagnostic defect retained

The rejected legalizer stored `Shape` instances in `soft_routes` but its
adapter read `shape.layer`; `Shape` exposes the layer as `key[0]`.  That
exception can abort a run before A* and must not be reported as a terminal
routing impossibility.  Historical evidence is preserved unchanged; no
production legalization code is enabled.

## Bounded next experiment

Instrument the exact net1 candidate construction for the VPWR detour and dump
each emitted segment plus its soft/hard blocker owner before the final gate.
Repair only the source-faithful candidate/edge ownership or terminal-access
mapping that causes the x=460 segment to survive, then rerun focused synthetic
and real controls, including the four-pair/overuse8 -> twelve-pair/overuse24
regression.  Do not add another global cost term or repeat the rejected
hard-rectangle candidate.  Fresh full negotiated ledger and downstream
Magic/netgen gates remain required for any future READY claim.
