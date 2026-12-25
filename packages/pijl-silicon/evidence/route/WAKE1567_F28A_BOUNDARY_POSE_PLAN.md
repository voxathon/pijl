# Wake1567 route/f28a bounded a-boundary-exit-pose plan

**Work in progress; no readiness or protected claim.** Product base is current
main `4bb9dbe319d4b6632841f0562dac8d511defe77e`. Before any product edit,
the assigned exact command reproduced sky130 half_adder/v1 iteration 1 as
24 physical / 12 directed conflict pairs / 0 resource and iteration 2 as
8 physical / 4 directed pairs / 0 resource. Stateful route was
21.287159622s; elapsed 21.317254650s. The final four pairs are the two
directions each of `__port/half_adder/1/0` versus `__port/half_adder/2/0`.
Raw JSONL/stdout/stderr are retained under `wake1567_f28a/`.

Exactly one bounded candidate is assigned: preserve the retained cell-rooted
VPWR tree and ordinary all-net negotiated accounting/history/rip-up; route
`a`'s two real cell sinks before its boundary; enumerate only that boundary's
legal lower-layer exit below the VPWR met1 row and/or another real met1 access
pose. Score complete emitted `a` geometry against current VPWR and
`__port/half_adder/2/0`, without changing port identity/location, VPWR root,
static geometry, connectivity or validators. This excludes the rejected
VPWR-first + boundary-first candidate, the rejected boundary net permutations,
broad ordering searches, parked GF180 work and any geometry suppression.

A source change is retained only for a strict measured improvement over
8 physical / 4 pairs / 0 resource with no other-net regression and passing
focused tests. Otherwise owned product/tests remain byte-identical and the
final result is EVIDENCE-ONLY NOT READY. No Magic, stage, parity, convergence,
freeze, RV32E, score or sign-off claim is planned.
