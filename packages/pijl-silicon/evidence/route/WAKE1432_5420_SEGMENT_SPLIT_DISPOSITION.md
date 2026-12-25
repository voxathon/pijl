# Wake1432 / 5420 bounded segment-split disposition

**EVIDENCE-ONLY NOT READY.** Started from exact committed tip
`a8c35f6172e4ed7485e6d8f509c3eb423e57b1bd` (main parent `0e5e8c251f`).
Product source and production tests are unchanged.  No Magic/netgen run, no
stage/convergence/parity claim, and no replay of the parked GF180 series.

## Assignment and method

The assignment was one bounded sky130 half_adder/v1 physical8/resource0
segment-split/local-rip-up experiment with unchanged final validation.  The
replay uses preserved state 12 (`_sky130_half_v1_iter12.pkl`, SHA256
`c126de186b4cad476d2afedc37cf735f7df1bb37bd4e5dc84943f6742baa5610`) and the
real sky130 PDK at `PDK_ROOT=/opt/pdks`.

Run from `packages/pijl-silicon`:

```sh
PYTHONDONTWRITEBYTECODE=1 PDK_ROOT=/opt/pdks PYTHONPATH=src \
  uv run --no-project --with numpy python \
  evidence/route/_wake1432_5420_segment_split.py
```

`_wake1432_5420_segment_split.jsonl` is the raw measured ledger.  The harness
calls the production `_path_geometry`, `shapes_for`, `overuse`, and unchanged
`validate_candidates`.  It emits no design.  Total replay elapsed time was
4.644902416970581 s; baseline scoring was 0.001435432001017034 s, candidate
scoring 0.0011361350188963115 s, and the strict candidate gate 0.0003942680195905268 s.

## Exact conflict localization and ownership

The sole distinct physical conflict in state 12 is between net-1
`__port/half_adder/1/0` met1 rectangle `(0,6320,140,10720)` and VPWR met1
rectangle `(0,10740,1520,11020)`.  Net-1 owns two serialized traversals of
the same undirected boundary edge, edges 8 and 9:

- `(met1, x=0, y=6460) -> (met1, x=0, y=10580)`;
- `(met1, x=0, y=10580) -> (met1, x=0, y=6460)`.

The physical score is 4 directed pairs / overuse 8, with 0 resource overuse,
104 points and 10 vias.  The four directed pairs reduce to the one distinct
pair above; the other nets own no baseline physical conflict.

The terminal geometry explains why local splitting cannot solve this pair.
Boundary `a` is met1 `(0,10580)` with DEF rectangle `(0,10580,1,10581)`.
Synthesized boundary VPWR is met1 `(0,10880)` with routing-width rectangle
`(-140,10740,140,11020)`.  Their access y coordinates are only 300 DBU apart.
At met1 width 280 DBU and required edge spacing 280 DBU, distinct same-layer
wires need 560 DBU center separation.  A segment ending at `a` therefore
conflicts with the VPWR wire at y=10880 regardless of how its predecessor is
split.  This is a boundary-access/co-placement constraint, not a root-order or
terminal-permutation problem.  The ledger records the actual DEF rectangles;
it does not infer pin extents from their points.

## One bounded local correction

The experiment replaces the complete serialized A-B-A excursion, both
traversals, with an exact split at y=10540 and a met2 x=230 detour.  All
terminals and every other net remain unchanged; no spacing, track,
connectivity, or geometry rule is relaxed.  Net-1 changes from 15 points/2
vias to 27 points/6 vias; the whole candidate has 114 points/15 vias.

| state | physical pairs | physical overuse | resource overuse | strict final gate |
|---|---:|---:|---:|---|
| preserved state 12 | 4 | 8 | 0 | retained RED |
| split-y10540-met2-x230 | 44 | 88 | 0 | **FAIL**, unchanged validator |

The candidate is not improved.  Its unchanged validator error is:

```text
negotiated final emitted-geometry check failed on __port/half_adder/1/0:
(0, 6320, 140, 10680) conflicts with VPWR (0, 10740, 1520, 11020);
layers=1/1 spacing=280 ...
```

The split still owns a met1 segment ending at y=10580.  The met2 detour also
introduces conflicts with VGND met2 `(0,10400,140,16120)`.  The candidate has
24 directed net-1/VGND pairs and 20 directed net-1/VPWR pairs.  This candidate
is evidence only and was not installed in product or emitted as a routed
result.

A harness accounting correction is important: `overuse` consumes its input.
An early exploratory run reused the consumed pair iterator and displayed 24
pairs / 48 overuse.  The committed harness materializes the iterator before
counting and records the correct **44 / 88** result.

## Next distinct experiment

Do not repeat root order, terminal permutation, or met1 splitting of this
same terminal pair.  Next, coordinate a placement/boundary-access experiment:
move the signal `a` access away from the VPWR access row (or provide a legal
layer-transition boundary access with real pin geometry), regenerate the
placed DEF through silicon-place's deterministic interface, then rerun the
unchanged router and strict validator.  The required measured controls are
the old 300-DBU versus new terminal separation and old 4/8/0 versus new
physical/resource scores.  Any placement or top-pin representation change
belongs to its owning role; this evidence does not alter either.

All prior routable designs are preserved because product and production tests
are byte-identical to the starting tip.  Focused non-slow acceptance must be
reported with the final commit; it is not a claim that this RED case passes.
