# sky130 half_adder/v1 route/4288 source-access correction

**Design checkpoint; EVIDENCE-ONLY NOT READY. No convergence, DRC/LVS, parity,
stage, score, freeze or sign-off claim.**

## Preserved rejected base and exact residual

This successor began at route/e657 `5f0e49a7ca`. Audit/f51b REJECTED product
`2d7be50cd0727bac7014edc71c13ece2797699af`: its generator appended zero
candidates and its parent/product ledgers were identical. Successor commit
`93e9d54e43` restores the three product files to exact parent
`320d47106d0d60c7700ab2dfdfaecf423f4079a1`; all evidence and RED history are
retained byte-identically. The retained final state is 8 physical overuse /
4 duplicate reports of one signal `__port/half_adder/1/0` met1
`(0,6320,140,10720)` versus VPWR met1 `(0,10740,1520,11020)` pair, with
resource overuse zero. It remains RED.

## Measured cause and one coherent direction

Retained `previous_routes` shows signal `a` connected at `(1,0,10580)`, while
VPWR uses `(1,0,10880)` and the source witness `(1,1380,10880)`; their met1
wires physically conflict. The real sky130 LEF source rectangles span more
than the abstract source centre/track. The rejected generator intended to
expose their orthogonal-track intersections but populated only one axis and
therefore appended nothing.

Implement that intended source-backed direction correctly: for each exact
LEF source rectangle, retain every existing preferred-track access and add
the deterministic Cartesian product of every legal vertical and horizontal
track coordinate contained in that same rectangle. Do not expand the source
rectangle, move any terminal, invent a pin, or suppress a conflict. Existing
A* obstacle checks, via on-grid/enclosure checks, strict physical/resource
ledger and complete-set hard replay remain unchanged. Hard routing retains
its default access model; only negotiated routing opts into source tracks.

## Required controls and bounded experiment

A focused synthetic li1/met1/met2 rectangle control proves that
`source_tracks=False` retains the exact historical three points and
`source_tracks=True` adds exactly the four deterministic on-rectangle
orthogonal-track intersections. It also checks that every added point is on
both routing grids and inside the unchanged source box. A fresh bounded
sky130 half_adder/v1 seed0 forced-negotiation run records physical/resource
counts per iteration; any success additionally requires the unchanged strict
final gate and connectivity. A final 8/4 result is failure evidence, not a
readiness claim. The disproved x=0 upper-layer boundary approach, GF180
half_adder, and parked GF180 inv_1 output_slew are excluded.
