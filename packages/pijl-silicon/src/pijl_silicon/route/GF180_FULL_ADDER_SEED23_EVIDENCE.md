# GF180 full_adder seed23 two-net prefix blocker

Evidence only; this does not change routing or any validity check. On main
`44a773da5d`, with `PDK_ROOT=/opt/pdks`, the focused command

```
PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_route.py -q -k gf180_full_adder_seed23_prefix --tb=short
```

reports `1 failed, 51 deselected` with
`net __port/full_adder/1/0 cannot reach ('PIN', 'a')`.

The two real nets are `a -> full_adder/6/8.A1 -> full_adder/6/5.A1` and
`b -> full_adder/6/8.A2 -> full_adder/6/5.A2`. Both route alone with the
unchanged obstruction-aware A*. When routed together, net 2 reaches PIN b via
M1 `(1120,13440) -> (0,13440) -> (0,19040) -> (1120,19040) ->
(1120,21280) -> (0,21280)`, then backtracks to `(1120,13440)` and escapes to
the upper A2 through M2 x=1120. Net 1 then has no legal path to PIN a.
Reversing DEF net order and trying seed-terminal rotations 0, 1, 2, and 23
still fail net 1. Explicit bottom-up and top-down terminal-order retries also
fail; those experimental edits were discarded, not retained.

The next correction needs deterministic multi-net rip-up/replan (or a real
multi-terminal topology search) that reserves a legal escape for net 1 while
rerouting net 2. Terminal order alone is insufficient. No foreign-pin,
reservation, via, spacing, DRC, oracle, fixture, design, or expectation was
weakened. No stage or parity claim is made.
