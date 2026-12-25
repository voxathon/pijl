# Wake1168 route/ca36 tree-vertex retry final disposition

**EVIDENCE-ONLY / NOT READY.** The tested RED product checkpoints
`2306937b4689e048d0ace3ea74af22f050e143d4` and
`90229d7f4748be597851cfd7c4fd61f18e2e20e6` remain in branch history. Neither
is ready for publication. After the fresh comparison below showed no adder
improvement, product was restored byte-identically to the last passing
pre-candidate base `8e7ae0eb7fdcdc48f224c658e612020f1b7b8ebf`;
`tests/test_route.py` was never changed by the candidate. The only new delta
in the final handoff commit is this append-only evidence file.

## Fresh exact four-ordinary-GF180 BEFORE/AFTER

From `packages/pijl-silicon`, with the source file materialized successively
from the two exact commits and all other files held at final tip
`90229d7f47` (whose tests equal the base):

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/silicon-route-ca36 \
uv run --project ../.. --frozen --group dev python -m pytest -q \
  -p no:cacheprovider tests/test_route.py \
  -k 'half_adder_orders_constrained_terminal_nets or full_adder_seed23' \
  --tb=short
```

- **BEFORE `2306937b46`: 4 failed, 79 deselected in 158.48 s.**
- **AFTER `90229d7f47`: 4 failed, 79 deselected in 407.42 s.**

All four selected cases remain RED in both runs:

1. half_adder/v1 seed 0: `__port/half_adder/1/0` cannot reach its terminals.
2. half_adder/v2 seed 0: `__port/half_adder/1/0` cannot reach its terminals.
3. full_adder/v2 two-net prefix seed 23: ordinary and constrained retries fail
   `__port/full_adder/2/0`.
4. full_adder/v2 complete seed 23: ordinary first fails
   `__port/full_adder/6/3/0`; the joint fallback has no legal branch for
   `__port/full_adder/2/0`.

There is therefore no functional improvement in any assigned adder and no
count regression, but runtime increases by **248.94 s (2.57x)**. These fresh
timings supersede only the timing measurement, not the historical numeric
ledger: route/75e6 previously recorded main `8e7ae0eb7f` BEFORE
**4F/79D/153.58 s** and final AFTER **4F/79D/387.69 s**, with the same four
failures. Both ledgers are preserved; this document does not alter either.

## Tree-vertex retry finding

The intermediate `2306937b46` change adds a `tree_vertices` option which, on
an accepted branch, adds every emitted path vertex as a singleton entry in
`tree_sources`. The final `90229d7f47` change wraps ordinary, constrained and
seed23 fallback calls in `hard_retry`, repeating each failed search with that
option enabled. Existing own geometry remains reserved in expanded blockers;
foreign pins, LEF OBS and other static blockers remain hard. No partial route
is returned.

This is an expanded attachment frontier, **not an own-trunk rip-up/rebuild**.
It does not remove or reroute the earlier geometry that blocks half_adder
net1, and it cannot repair the full_adder joint-prefix search performed by
`_seed23_joint_route`. Repeating the ordinary search before each retry also
explains the substantial added runtime. The exact four-case result confirms
that tree-vertex attachment alone is not a correction. A future algorithmic
experiment would need a legal own-trunk rebuild/rip-up while preserving all
static and foreign-net blockers; no such fix is claimed or committed here.

## Restored-base control and scope

After restoring product to `8e7ae0eb7f`, the unchanged focused same-net
controls were rerun:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/silicon-route-ca36 \
uv run --project ../.. --frozen --group dev python -m pytest -q \
  -p no:cacheprovider tests/test_route.py \
  -k 'same_net_via_pads_are_path_geometry_not_invisible or same_net_terminal_shadow_does_not_block_its_own_access' \
  --tb=short
```

Result: **2 passed, 81 deselected in 0.52 s.** A diff of owned product and
`tests/test_route.py` against `8e7ae0eb7f` is empty.

No Magic/netgen run, parked ripple4 replay, frozen-oracle/design/fixture/score
change, check weakening, skip, readiness claim or PROCTOR SIGN-OFF. This final
handoff is suitable only for **evidence-only NOT-READY publication**, not for
publishing either retained RED product checkpoint.
