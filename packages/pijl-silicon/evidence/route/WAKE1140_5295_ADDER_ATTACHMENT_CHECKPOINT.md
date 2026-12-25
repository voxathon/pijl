# Wake1140 route/5295 adder-attachment checkpoint

**IN PROGRESS / NOT READY.** Base `c71438702f` (main when spawned). Product and
tests are unchanged at this checkpoint. Rejected WIP `005f1da90a` is outside
this branch's ancestry. No parked GF180 ripple_adder_4/v2 seed23 series and no
Magic/netgen was run.

## Exact focused baseline

From `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/silicon-route-5295 \
uv run --project ../.. --frozen --group dev python -m pytest -q \
-p no:cacheprovider tests/test_route.py \
-k 'half_adder_orders_constrained_terminal_nets or full_adder_seed23' \
--tb=short
```

Result: **4 failed, 79 deselected in 161.20 s**.

- half_adder v1 and v2: `__port/half_adder/1/0` RouteError, ordinary then
  constrained order.
- full_adder two-net seed23: `__port/full_adder/2/0` RouteError, ordinary then
  constrained order.
- full_adder complete seed23: ordinary `__port/full_adder/6/3/0` RouteError,
  then the joint fallback has no legal branch for `__port/full_adder/2/0`.

## Fresh constrained half_adder/v1 instrumentation

The probe wraps the existing A* functions without changing their behavior and
calls `_route_once(..., seed=0, constrained=True)` on freshly placed
`designs/half_adder/v1/generic.json`. It records **54** pairwise route calls,
**27** failures, before the same `__port/half_adder/1/0` RouteError. VSS and
`__port/half_adder/4/0` succeed. The last net exhausts four source terminal
access points against three target access points (12 failures), then reverses
each target as root against the other three terminals (12 more failures).
Representative last calls are:

```text
(0,7010,11760) -> (0,2800,17920)  no obstruction-free route
(0,7010,11760) -> (0,2800,19040)  no obstruction-free route
(0,7010,11760) -> (0,2800,20160)  no obstruction-free route
```

No returned path has yet been discarded by the hard caller: all last-net
one-source/one-target calls fail inside A*. Therefore removing the old-leaf
acceptance guard alone is not a correction. The bounded next experiment is to
route one terminal to all physical vertices of the already accumulated tree,
retain the selected branch as a real edge set, serialize it with return walks,
and carry every via into subsequent geometry. No success is claimed yet.
