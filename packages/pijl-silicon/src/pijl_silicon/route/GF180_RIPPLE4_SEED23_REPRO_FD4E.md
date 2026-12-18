# GF180 ripple_adder_4 seed-23 bounded reproduction (fd4e)

Evidence only. No routing correction is claimed. The product source remains
unchanged from the restored baseline at `7e2b58176c201cb8ef66c74e78c309b5aa35713b`.
No Magic or netgen process was launched, and no forbidden timing case was run.

## Independent real-placement/five-net control

From `packages/pijl-silicon`, using `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`,
and `uv run --no-project --with numpy --with scipy`, the checked-in
`designs/ripple_adder_4/v2/gf180mcu.json` was passed to
`place(process, design, seed=23, iterations=0).def_document()`. Placement
produced 20 components and 29 nets in 5.633 s. A deep copy retaining only the
first five existing DEF NETS statements was passed to unchanged
`_route_once(..., seed=23)`. It failed closed after 245.724 s:

```
net __port/ripple_adder_4/1/3 cannot reach ('PIN', 'a[3]') without crossing LEF OBS, another pin, or a prior net
```

The five nets were `a[0]`, `a[1]`, `a[2]`, `a[3]`, and the first full adder's
`b[0]`, each with its real top PIN and two instance A1/A2 terminals. This
independently reproduces the preserved `a[3]` RED. No partial route was
returned. The previously reverted whole-net negotiated rip-up and the prior
terminal-reservation/order experiments were not repeated.

## One bounded nearest-terminal attempt

The single new attempt retained each seed-rotated root but selected the next
unconnected terminal by minimum Manhattan distance among its real access
points. It did not reserve terminals, price obstacles, rip up prior nets, or
change any obstacle, via, spacing, or connectivity check. On the same real
five-net prefix it still failed closed at `PIN a[3]` after 322.619 s, so the
experimental source was restored byte-for-byte to the committed baseline;
there is no product or test delta.

## Regression control and disposition

```
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest python -m pytest tests/test_route.py -q -m 'not slow' --tb=short
```

Result: **34 passed, 22 deselected in 16.15 s**.

The bounded continuation produced no validated new correction. This handoff
therefore adds only this evidence document and preserves the restored product,
all existing RED evidence, physical blockers, terminal checks, and
connectivity checks. No design, fixture, PDK, oracle, tolerance, skip, score,
RUN-LOG, or sign-off artifact was changed. No DRC/LVS, stage, parity, freeze,
RV32E, or score claim is made.
