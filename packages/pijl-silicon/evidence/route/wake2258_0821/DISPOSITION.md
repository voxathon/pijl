# Wake2258 silicon-route/0821 bounded checkpoint/resume evidence

Product commit: 259ea88911 (route/checkpoint.py JSON per-net negotiated
checkpointing; negotiate/resume; route() env hooks; 3 focused tests).

Bounded real two-process proof (GF180_PLACED slice, seed 0, max_iterations=30
converges at iteration 1 with overuse 0):

- `evidence/route/wake2258_0821/run-l/first.json`: separate process, per-net
  JSON checkpoint dir; candidate _route_once calls=3, strict=1, elapsed
  0.6657321230741218 s, converged history [{iteration:1, overuse:0}],
  total_length 87254, total_vias 0.
- `evidence/route/wake2258_0821/run-l/resume.json`: second process resumed
  from the surviving checkpoint; candidate calls=0 (every net restored),
  strict=1, elapsed 0.2382014619652182 s, byte-identical converged history,
  total_length 87254, total_vias 0.
- Checkpoint envelope: `evidence/route/wake2258_0821/run-l/checkpoints/`
  (sha256-named JSON, format 2, checksummed payload; no pickle anywhere).

Corruption/determinism/wrong-identity behaviour is covered by the three
focused product tests in commit 259ea88911 (all passing).  Owned non-slow
route suite: 69 passed, 0 failed.  Slow-suite failures are pre-existing on
pristine HEAD (18, verified by HEAD re-run) and untouched.

No readiness/stage/parity/benchmark/sign-off claim.  Magic DRC / netgen LVS
were not run (not reached by this bounded evidence).