# GF180 ripple_adder_4 seed-23 bounded joint-access probe (ea24)

Evidence only. No product or test delta is included, and no Stage-3 or oracle
claim is made. The baseline is exact main
`754e32b6363a6d4f4ba5f3d46860cff5ef1e747a`. No PDK file was edited and no
Magic slot was used.

The preserved placed DEF in `$XDG_CACHE_HOME/route30b2/ripple4-seed23-placed.def`
was read directly. Temporary drivers under the route-owned directory were used
for the probes and removed before this commit. All commands ran from
`packages/pijl-silicon` with `PDK_ROOT=/opt/pdks PYTHONPATH=src` and
`uv run --no-project --with numpy --with scipy python <driver>`.

The first driver called the production `route_two` for the real five-net
prefix. It reproduced the existing `a[3]` failure with all blockers hard and
then returned no soft path. Thus the already-published evidence that `b[0]`
occupies M2 `(1120,33600)` was confirmed without weakening that check.

A second, bounded joint-order probe searched only the blocking `b[0]` net's
connection order. It found a legal route using a boundary via at M2
`(1120,36960)`, rather than the baseline via at `(1120,33600)`:

```
M1 (0,34720) -> (1120,34720) -> (1120,36960)
M2 (1120,36960) -> (1120,58240) -> (19040,58240)
M1 (19040,58240) -> (18480,58240) -> (19040,58240)
M2 (19040,58240) -> (19040,13440) -> (5600,13440)
M1 (5600,13440) -> (3560,13440) -> (3560,12320)
```

This reaches all three `b[0]` terminals. With this route reserved as ordinary
hard `b[0]` geometry and no `a[0]` reservation, production A* found an `a[3]`
path from `(0,33600)` to `(25200,58240)`:

```
M1 (0,33600) -> (1120,33600)
M2 (1120,33600) -> (1120,35840) -> (3360,35840)
   -> (3360,56000) -> (16800,56000)
M3 (16800,56000) -> (24640,56000)
M2 (24640,56000) -> (24640,58240)
M1 (24640,58240) -> (25200,58240)
```

The joint-order probe exited `0`; it did not emit DEF/GDS and did not run a
DRC/LVS oracle.

A final full-29-net harness reserved that alternative `b[0]` path and otherwise
replayed the existing highest-terminal-first ordering. It reserved `b[0]` and
`__port/ripple_adder_4/27/6/4/0`, then failed on the next attempted
`__port/ripple_adder_4/2/3` connection to `('PIN', 'b[3]')`, exit `2`, after
372.751 s. Therefore this is not a correction for the real case: the original
five-net `a[3]` RED is avoidable in isolation by joint planning, but the full
case still fails earlier on `b[3]`. No untested routing correction was kept.
