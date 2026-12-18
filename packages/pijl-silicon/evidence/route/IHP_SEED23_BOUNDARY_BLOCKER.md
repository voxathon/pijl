# IHP nand2 seed23 boundary-access blocker (route/065b)

Exact source: `c7dfe3e0cb98395a15af47a2ba6540b6ec305ff5`, including the
completed placement orientation/origin correction. No PDK, placement, DEF
fixture, supply geometry or route legality predicate was changed.

## Exact reproduction

From `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
uv run --no-project --with numpy --with scipy --with pytest \
python -m pytest tests/test_route.py -q \
  -k 'seed_rotated_path_root and ihp' --tb=short
```

Result: **1 failed**. `_route_once(..., seed=23)` fails with
`net __port/nand2/2/0 cannot reach ('PIN', 'b') without crossing LEF OBS,
another pin, or a prior net`. The constrained retry fails on
`__port/nand2/1/0` to `('PIN', 'a')`. The same RED therefore remains after
the placement correction; it is not a stale orientation failure.

## Narrow route-owned diagnosis

The corrected placed die is `(0, 0, 8640, 22680)` DBU at 2000 DBU/um.
Both input top pins are zero-width Metal1 placements on the left die edge:

* `a`: access `(Metal1, x=0, y=10560)` and `('PIN', 'a')` at `y=10080`;
* `b`: access `(Metal1, x=0, y=10920)` and `('PIN', 'b')` at `y=11520`.

The B cell access is `(Metal1, x=1910, y=10920)`. With the full installed
LEF macro obstructions, other pins and explicit synthesized VDD/VSS shapes
still present, ordinary A* finds the legal all-Metal1 branch

```text
(1910,10920) -> (960,10920) -> (960,11520) -> (0,11520)
```

Its exact emitted wire boxes are:

```text
(800,10760,2070,11080)
(800,10760,1120,11680)
(-160,11360,1120,11680)
```

Reserving those same-net B shapes makes the reciprocal A route fail. In
particular, A can legally route to `(Metal2, x=0, y=10080)` and the final
Metal1 edge `(0,10080) -> (0,10560)` is legal, but A* cannot connect those
two points. The existing `grid.route_two.via_clear` requires every M1/M2
via enclosure to satisfy `DIEAREA`; at `x=0` the installed VIA12 enclosure
extends left of the die. This is not a permissive edge exemption that can
be added without inventing out-of-die manufacturable geometry.

Reversing signal-net order only moves the same failure to the other input.
Reserving either complete input first makes the other unreachable. Bounded
M2-joint probes from each cell root found 90/90 legal roots and legal
branches to that root's own boundary pin, but **0/90** branches to the other
boundary pin once the first boundary branch was reserved. Reserving both
short cell via stubs also yields no legal pair of boundary branches. Thus a
same-net trunk cannot solve the missing boundary via: the required M1/M2
transition itself is out of die.

The first shortest A route similarly creates a Metal2 trunk at `x=960`
whose wire box is `(800,7560,1120,12160)`, separating B's M1 access from
its left-edge top pin. This explains the reported primary and reversed
failures without treating explicit supply rails as soft or removable.

## Required next action and non-solution

The placed boundary access needs enough in-die area for a real installed
via, or an alternate legal terminal/access geometry must be supplied by the
placement/top-pin contract. Route cannot repair this by moving a DEF pin,
editing the PDK, shrinking/omitting a via enclosure, allowing out-of-die
geometry, or exempting supply/prior-net obstacles. All such shortcuts are
rejected. The focused seed23 control must remain RED until a source-faithful
geometry correction is available; no stage, oracle, DRC/LVS or convergence
claim is made here.
