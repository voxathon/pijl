# GF180 ripple_adder_4 seed-23 bounded routing blocker (f4ed)

Evidence only; no product correction is claimed. The baseline was exact main
`58e640f167164ddce2f87e9a3c20033d7b090f07`. All controls used
`PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`, and the checked-in design unchanged.
No Magic or netgen process was launched.

## Full real placement to route

From `packages/pijl-silicon`, a `uv run --no-project --with numpy --with scipy`
Python control loaded `designs/ripple_adder_4/v2/gf180mcu.json`, called
`place(process, design, seed=23, iterations=0)`, then
`route(placed.def_document(), process, seed=23)`.

Placement succeeded with 20 components and 29 nets in 5.786 s. Routing failed
closed after 322.570 s:

```
RouteError: net __port/ripple_adder_4/2/3 cannot reach ('PIN', 'b[3]') without crossing LEF OBS, another pin, or a prior net
```

No partial route, DRC/LVS result, or connectivity success was emitted.

## Reduced real prefixes

The same placed DEF was deep-copied for each control and only the prefix of
its existing NETS statements retained; `_route_once(..., seed=23)` then ran
unchanged. These are diagnostic controls, not replacement designs or fixtures.

| existing DEF nets retained | result | elapsed s |
|---:|---|---:|
| 5 | RED `__port/ripple_adder_4/1/3` cannot reach `('PIN', 'a[3]')` | 175.564 |
| 8 | RED `__port/ripple_adder_4/1/3` cannot reach `('PIN', 'a[3]')` | 213.805 |
| 12 | RED `__port/ripple_adder_4/1/3` cannot reach `('PIN', 'a[3]')` | 463.891 |
| 18 | RED `__port/ripple_adder_4/1/3` cannot reach `('PIN', 'a[3]')` | 688.471 |
| 22 | RED `__port/ripple_adder_4/2/3` cannot reach `('PIN', 'b[3]')` | 158.498 |

The first reduced failure is therefore net 4 (`a[3]`), earlier than the full
run's reported `b[3]`; later nets alter which terminal becomes inaccessible.
This establishes a genuine prior-net-dependent multi-net escape failure.
A narrow source-backed correction requires deterministic terminal reservation
or rip-up/replan that preserves every earlier terminal; no such correction was
validated in this bounded pass. The seed-23 full-adder special case must not
be generalized into a fabricated ripple-adder exception.

## Regression control

`PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest python -m pytest tests/test_route.py -q -m 'not slow' --tb=short`

Result: **34 passed, 22 deselected in 37.65 s**. Existing slow logical-label
and SHA REDs were not rerun, changed, or hidden. No design, fixture, oracle,
PDK, tolerance, skip, score, or RUN-LOG artifact was modified. No stage,
parity, freeze, RV32E, score, or sign-off claim is made.
