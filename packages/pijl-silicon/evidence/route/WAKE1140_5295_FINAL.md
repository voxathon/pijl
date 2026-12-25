# Wake1140 route/5295 final adder disposition

**EVIDENCE-ONLY / NOT READY.** Base and final product/tests are exactly main
`c71438702f`. Product and tests are byte-identical after reverting the
unhelpful candidate. Rejected WIP `005f1da90a` remains outside ancestry.

## Exact focused before/after

```sh
cd packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/silicon-route-5295 \
uv run --project ../.. --frozen --group dev python -m pytest -q -p no:cacheprovider \
  tests/test_route.py \
  -k 'half_adder_orders_constrained_terminal_nets or full_adder_seed23' --tb=short
```

Before: **4 failed, 79 deselected, 161.20s**. After experimental candidate:
**4 failed, 80 deselected, 155.65s**. Candidate changed only owned source/test
and was fully reverted. Failures remain half v1/v2 net 1/0; full ordinary/
constrained net 2/0 and joint branch net 2/0. Clean restored half-v1 control:
**1 failed, 82 deselected, 10.23s**. Unchanged same-net controls: **2 passed,
81 deselected, 0.58s**.

## Fresh constrained half-v1 measurements

The constrained invocation traced **54 pair calls and 27 A* failures**. VSS
and `__port/half_adder/4/0` complete; net 1 has 12 forward + 12 reverse
failures. It is a two-terminal net, so there is no accumulated branch to
reconstruct: each ordinary forward/reverse one-source/one-target attempt fails
inside A*. A last-net attachment loop alone cannot change this case.

With the target included in sources and hard VSS removed, a path is found:

```
(0,7010,11760) (0,5600,11760) (0,5600,11200) (1,5600,11200)
(1,5600,20160) (1,2240,20160) (0,2240,20160) (0,2800,20160)
```

Removing `VSS` and net4 instead produced an alternate path through
`(1,3360,11200) (1,3360,14560) (0,3360,14560) (0,3360,15680)`. These are
diagnostic probes, not proposed bypasses: no blocker suppression was committed.
Removing all ordinary routes from the constrained state still fails, proving
the ordinary source/target access conflict is hard-static rather than merely
signal ordering.

## Rejected narrow candidate and next direction

`only_net` filters `doc.section('NETS')` before `_route_once` constructs
`terminal_nets`. Thus pins belonging to other DEF nets are reclassified from
named foreign-net blockers to `net=None` ownerless blockers. A candidate saved
ownership before filtering and restored it afterward. Its invariant test plus
same-net controls passed (**3 passed, 81 deselected, 3.78s**), but the exact
four-case run stayed **4F/80D**. Therefore this candidate was reverted and no
partial fix is claimed.

For a successor, the cleanest new direction is a deterministic hard-search
retry that attaches at **every accumulated tree vertex**, keeps current
serialization/foreign-pin/via checks, and can reserve the existing own-net
trunk while rerouting a selected earlier signal. Half_adder also needs hard
static access resolution, not only multi-terminal reconstruction. Any such
change must be validated with the exact four-case command and the existing
adder/control set. Do not replay parked ripple4/v2 seed23 or import rejected
005f1da90a. No Magic/netgen, fixture/design/score/SKIPPED/RUN-LOG/oracle,
readiness or sign-off work was performed.
