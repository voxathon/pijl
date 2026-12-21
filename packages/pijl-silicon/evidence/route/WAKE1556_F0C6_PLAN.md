# Wake1556 route/f0c6 bounded plan and baseline checkpoint

Product base is current main `b410aa52b36dbe0e41d9e9966f8ec2d649a133a0`.
The unchanged sky130 half_adder/v1 default probe was rerun before any product
edit. It retained 24 -> 8 physical overuse, 12 -> 4 directed conflict pairs,
0 -> 0 resource overuse over iterations 1 -> 2, with route 22.407196335s and
elapsed 22.438001680s. Raw JSONL/stdout/stderr are in `wake1556_f0c6/`.

Exactly one coherent source-level candidate is planned, following 5503's next
experiment: within the existing negotiated external-supply-rooted tree, choose
the first real cell access/vertical trunk anchor jointly with the conflicting
signal's boundary escape. Score complete emitted two-net geometry with the
unchanged exact conflict/resource accounting before committing either net;
reject a supply first attachment which crosses every signal escape. This is
not the rejected port-only move, rejected fixed-boundary net permutations, or
the rejected port-rooted nearest-terminal tree. No broad parameter search,
Magic, parked GF180 replay, geometry suppression or weakened check is planned.

The product candidate will be retained only if its same-baseline two-iteration
ledger strictly improves on final 8 physical / 4 pairs / resource 0, with no
existing-route/test regression and focused non-slow evidence. Otherwise owned
product/tests will be restored byte-identically and the final disposition will
be EVIDENCE-ONLY NOT READY with the exact blocker and one next narrower
experiment. No stage, parity, convergence, freeze, RV32E, score or sign-off
claim is made.
