# GF180 ripple_adder_4 seed-23 negotiated-search disposition (9d88)

Evidence only; no routing correction is claimed. The final product source is
restored byte-for-byte to `a2d760fabbebe890f5d0cd5afac135486fff264d`, as in
the preserved handoff `1144bced9ae7f1c52081599d293ff8aee5a9f597`.
No Magic or netgen process was launched.

## Exact real-terminal failure

Using the checked-in `designs/ripple_adder_4/v2/gf180mcu.json`, real
`place(process, design, seed=23, iterations=0).def_document()`, and only the
first five existing DEF NETS statements, the unchanged constrained-order
router again failed closed at net `__port/ripple_adder_4/1/3`:

```
net __port/ripple_adder_4/1/3 cannot reach ('PIN', 'a[3]') without crossing LEF OBS, another pin, or a prior net
```

The instrumented unchanged-source control took 274.730 s. It tried all three
real upper-A1 access points `(25200,58240)`, `(25200,59360)`, and
`(25200,60480)` on M1; every search to boundary `PIN a[3]=(0,33600)` failed.
The lower-A1 branch was never attempted. The failing seed-23 terminal order
is upper `ripple_adder_4/27/6/8:A1` -> `PIN a[3]` -> lower
`ripple_adder_4/27/6/5:A1`.

The successful prior-net paths identify actual blockers, rather than merely
suggesting another terminal order. Earlier `a[0]` emits M2 rectangles on
`x=21280`, `y=26880`, `x=5600`, and `x=1120`, connecting its upper access to
its boundary escape. Its emitted M2 path includes
`(21280,59360)->(21280,26880)->(5600,26880)->(5600,12320)->(1120,12320)`.
Earlier `b[0]` also has a boundary escape via at `(1120,33600)`, exactly the
`a[3]` boundary track, and M2 down `x=1120`. These are real prior-route
rectangles in the preserved blocker state. Thus ascending/descending terminal
reservation cannot repair an already emitted route that cuts off a later real
terminal; replanning the actual blocking geometry is necessary.

## One bounded negotiated rip-up attempt

Checkpoints `a23dfd74be` and `e29a4b531f` contain the experimental source.
After a hard branch search failed, it priced only explicitly marked actual
prior route rectangles, ripped up whole conflicting prior nets, and queued
those nets for ordinary hard rerouting. LEF pins, OBS, top terminals, via
checks, spacing, and connectivity checks were not relaxed. It was not a
terminal-reservation retry.

The direct five-net control reached the new negotiated logic after fixing an
initial missing-import `NameError`; that intermediate checkpoint was never a
routing success. The corrected experiment then failed closed after 581.707 s:

```
net __port/ripple_adder_4/1/2 cannot reach ('PIN', 'a[2]') without crossing LEF OBS, another pin, or a prior net
```

It therefore did not validate the five-net prefix. No full-29 run or second
algorithm was started. The experimental source is reverted in this final
handoff; the RED `a[3]` baseline and this `a[2]` negotiated-search RED remain
preserved. A tested non-slow control on the pre-import checkpoint was
34 passed, 22 deselected in 22.89 s; the restored-baseline result is recorded
as follows: 34 passed, 22 deselected in 25.44 s. Command:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest python -m pytest tests/test_route.py -q -m 'not slow' --tb=short
```

No design, fixture, PDK, oracle, tolerance, skip, score, RUN-LOG, or sign-off
artifact was changed. No DRC/LVS, stage, parity, freeze, RV32E, or score claim
is made.
