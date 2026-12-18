# GF180 ripple_adder_4 seed-23 bounded evidence (f4ed)

Exact baseline: `58e640f167164ddce2f87e9a3c20033d7b090f07`.
No product, test, design, fixture, oracle, tolerance, PDK, skip, or score
change is claimed in this checkpoint.

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`,
`uv run --no-project --with numpy --with scipy`, a fresh real
`designs/ripple_adder_4/v2/gf180mcu.json` run used `place(..., seed=23,
iterations=0)` followed by `route(..., seed=23)`.

- Placement: 20 components and 29 nets in 5.785702 s.
- Routing: explicit failure in 322.569531 s:
  `RouteError: net __port/ripple_adder_4/2/3 cannot reach ('PIN', 'b[3]')
  without crossing LEF OBS, another pin, or a prior net`.
- The net is the committed top-level `b[3]` input with loads
  `('ripple_adder_4/27/6/5', 'A2')` and
  `('ripple_adder_4/27/6/8', 'A2')`.

No Magic or netgen process was launched while the whole-library DRC sweep owns
the Magic worker budget. This is a deterministic routing RED, not an
oracle/DRC/LVS result and not a completion claim.
