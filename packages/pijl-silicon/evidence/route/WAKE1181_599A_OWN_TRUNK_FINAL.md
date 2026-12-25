# Wake1181 route/599a bounded own-trunk rebuild final disposition

**EVIDENCE-ONLY / NOT READY.** No candidate product or test delta is retained.
The assigned ordinary GF180 adders remain RED. The stopped/parked
ripple_adder_4/v2 seed23 PhysicalPresent series was not run.

## Product state

Product and tests were restored byte-identically to the current main state.
The sole retained owned delta is this new append-only evidence file. Both
tested candidates are therefore RED historical work, not READY source.

## Reproducible command

From `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/silicon-route-599a \
uv run --project ../.. --frozen --group dev \
python -m pytest -q -p no:cacheprovider tests/test_route.py \
  -k 'half_adder_orders_constrained_terminal_nets or full_adder_seed23' --tb=short
```

This selection contains the two GF180 half-adder tests and both GF180
seed23 full-adder tests. No independent Magic/netgen was required or run.

## Measured old/new ledger

| measured attempt | pytest result | elapsed | physical overuse | resource overuse |
|---|---:|---:|---:|---:|
| baseline main d71bca38db | 4 failed, 79 deselected | 155.79 s | 0 (hard routing has no physical iterations) | 0 (no negotiated iterations) |
| bounded terminal-schedule own-trunk DFS | 4 failed, 79 deselected | 180.43 s | 0 | 0 |
| capped source/terminal own-trunk backtracking | 4 failed, 79 deselected | 305.68 s | 0 | 0 |

Per-iteration overuse is **N/A, not zero-convergence**: all three attempts
fail during hard A* before any negotiated routing iteration. There is no
iteration-1 overuse ledger to report. The hard retry's own candidate geometry
exists only in memory and no accepted geometry was discarded. Exact failures
remain half_adder v1/v2 net `__port/half_adder/1/0`; full-adder seed23
prefix net `__port/full_adder/2/0`; complete-design joint-prefix net
`__port/full_adder/2/0` with no legal branch.

## Algorithm and negative result

After the ordinary and constrained hard retries failed, the candidates used a
bounded depth-first own-trunk rebuild: discard the current net's complete
in-memory path/vias/tree-prefix state, then rebuild from legal root/source
attachments with alternative deterministic terminal orders. The refined
candidate also enumerated alternative legal source attachments and was capped
at 64 expansions per root. Static and prior foreign-net blockers were kept
read-only. It did **not** use the rejected every-tree-vertex retry and did not
change DEF connectivity, obstacles, checks or placed input.

The first candidate cost 24.64 s more than baseline; the refined candidate
cost 149.89 s more (1.96x baseline runtime), with no test improvement.
Consequently neither is retained. The result indicates the remaining failure
is earlier in the full hard-routing/joint-prefix decision structure, not a
stale accepted own-trunk geometry that this local retry can remove.

No frozen design/evidence was modified; no parked ripple4 replay, Magic,
netgen, readiness claim or PROCTOR SIGN-OFF was made.
