# Wake1353 / 3a1e joint supply-signal topology disposition

**EVIDENCE-ONLY, NOT READY.** Owner: silicon-route/3a1e. Base and restored
product: main `40324a8273bb453bfdbd2c28f34dba2026d62676`. No convergence,
routing-stage, DRC/LVS, score or sign-off claim is made.

## Control and gate

The production sky130 `half_adder/v1/generic.json` default route, seed 0, was
run for 12 iterations before the experiment. Fresh physical overuse:
**72, 28, 16, 24, 28, 16, 16, 16, 16, 16, 16, 8**. Resource overuse:
**0, 1, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0**. Wall time **118.937272 s**. Every
iteration and its timing is retained in `_wake1353_3a1e_control.jsonl`. This
exactly reproduces f9ea/e792's numeric sequence and four final net1/VPWR
met1 conflict pairs. No Magic or parked GF180 ripple4 run was made.

After restoring product, `pytest -q tests/test_route.py -m 'not slow'`
passed **60 passed, 25 deselected in 22.55s**. Product and test source are
byte-identical to the base; retained source changes are only the inert patch
`_wake1353_3a1e_rejected.patch`, which documents the experiment and is not
applied. Existing evidence is unchanged.

## One algorithmic direction and numeric rejection

The direction was explicit VPWR trunk/channel reservation plus deterministic
rip-up-and-reroute of its conflicting signal. The probe starts from the
immutable f9ea iteration-12 state, uses ordinary emitted wire/via geometry as
reservations, changes no terminal, DEF net, PDK layer, placement or clearance,
and always invokes the unchanged whole-candidate final validator. The probe
and rejected implementation patch are included only as evidence.

| bounded topology probe | physical pairs / overuse | whole final validator | elapsed s |
|---|---:|---|---:|
| VPWR hard; net1 soft; untouched nets soft (initial hard-blocker cache bug) | 4 / 8, same pair moved vertically | FAIL net1/VPWR | 10.277926 |
| VPWR and untouched nets hard; net1 soft | no legal net1 path | N/A | 8.424251 |
| VPWR hard; untouched nets soft; net1 soft | no legal net1 path | N/A | 9.7 approx |
| VPWR and untouched nets hard; net1 soft, repeat | no legal net1 path | N/A | n/a |
| signal then VPWR, remaining nets hard | remaining net2 cannot route | N/A | 8.837094 |
| signal then VPWR then VGND, remaining nets hard | remaining net2 cannot route | N/A | 14.598947 |

The first row was an experimental cache bug, not a valid result: non-soft hard
reservations were skipped by the shared static-clear cache. Correcting that
bug made the reservation effective, after which the same net1 search had no
legal path. This is why the apparently improved 8-overuse result was rejected
and not used as a convergence claim. No alternate supply topology or scalar
cost variant was tested.

The joint signal-first supply reroute found a local trunk but closed off the
unrelated second signal; expanding to an all-hard rebuild did not fix that.
The one assigned topology direction is therefore **rejected, not retained**.
A successor needs a genuinely new explicit assignment (for example a joint
multi-net search with backtracking over alternative complete trees), not a
rerun of this fixed-reservation sequence. No focused passing design was
regressed in the retained product; the full default target remains RED.
