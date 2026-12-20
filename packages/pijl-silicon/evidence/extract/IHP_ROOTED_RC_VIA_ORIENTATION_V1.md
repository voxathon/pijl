# V1 — bounded IHP rooted-RC via-orientation correction

Status: **TESTED bounded extraction correction; different-role audit required.**
No stage, parity, physical-STA validation, or oracle sign-off is claimed.

## Reproduction and scope

Base main: `d8d3dbc57a48f551efc9f4d839aea5d356be7729`.  The preserved STA
probe `evidence/sta/runs/sta036f/probe.py` was run from `packages/pijl-silicon`
with `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1`,
`OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`, and
`uv run --no-project --with numpy --with scipy --with pytest`, action `build`,
family `ihp-sg13g2`.  This is the current probe and current source, not stale
launcher material.

Exact base failure:

```
TimingError: distributed net '__port/nand2/1/0' has a cycle or multiple
parents at '__port/nand2/1/0:p5'
```

The source route is a simple eight-vertex, seven-edge path:

```
M1 p0 -> p1 -> p2 -> p3 -(via up)-> p4 -> p5 -(via down)-> p6 -> p7
```

The extractor emitted both vias lower-to-upper.  Thus the first was
`p3 -> p4`, but the second was incorrectly `p6 -> p5`, pointing back towards
the source and giving `p5` two parents.  No physical metal cycle, missing
connection, or probe misuse caused this error.

The narrow correction retains exactly the same physical vertices, unique
undirected resistors, terminal binding, resistance values, and capacitance.
It orients every output resistor away from the actual source root using the
already checked physical graph.  It also fails closed if the unique physical
edges cannot form one rooted tree.  Geometry matching and connectivity
inference are unchanged.  No STA, route, place, PDK, fixture, oracle,
historical evidence, or GF180 output-slew file is modified.

## Focused and real-route results

New focused regression constructs real GF180 LEF via geometry for an
M1-source -> M2 -> M1-sink path, checks the second via points upper-to-lower,
checks both 4.5-ohm via values, consumes the result through STA's existing
strict `read_parasitics`, and checks source reversal preserves the physical
resistance multiset and total capacitance.

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
uv run --no-project --with numpy --with scipy --with pytest \
python -m pytest -q -p no:cacheprovider tests/test_extract.py \
-k 'rooted_rc_orients or gf180_real_via or backtracking_tree or multiterminal' --tb=short
=> 8 passed, 79 deselected, 3.44s

PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
uv run --no-project --with numpy --with scipy --with pytest \
python -m pytest -q -p no:cacheprovider -m 'not slow' tests/test_extract.py --tb=short
=> 59 passed, 28 deselected, 31.02s
```

Replaying the same IHP `nand2/v2` probe action after the correction completed
placement, routing, extraction, RC alignment and STA graph construction.
Before and after input artifacts are byte-identical:

| artifact | SHA-256 |
|---|---|
| `placement.def` | `c584c002a37a4a9465ff4a4b21713c5e8e7522d17b0a7a8784c171d2169967cf` |
| `routed.def` | `194e64e27b62eb3977475cc0e8fe62a7c91b078ad41d57e7c7eff1051dc97ffb` |
| `routed.gds` | `6d4ceb39756b37c10144c5cc766b4a7263c0d08aedd6c359eb452d19706aeed5` |
| `route.json` | `8fa065ea8b498bf47547c5b23cb5cf65ea118d4693e61fc503bf6b254cb719e4` |

For `__port/nand2/1/0`, before and after both have **8 nodes, 7 edges, and
3.828604807772955e-16 F total capacitance**.  All seven resistance values are
unchanged: five wire values `1.0965625`, `0.15125`, `0.1134375`, `1.1968`,
`0.1134375` ohm and two via values `9.0`, `9.0` ohm.  The only changed edge is
`p6 -> p5` to `p5 -> p6`.  Before RC JSON SHA-256 is
`60366eb67112b58ff95ac41c428ac5c44d1b5c4b4aed6dcebef3111e7cff1f3d`;
after is `40f94a0ad8a974b80c35ee721a2a890c38757d432d41480f91179a9d511784a8`.
The fresh STA graph JSON SHA-256 is
`a41b59651140aeadd0d469b4e9a3fda7d29e5f2d0f2ab8ce8a1e38ec51a1efbf`.

## Numeric disposition

The reported extracted-RC cycle is resolved by this bounded direction-only
correction: **1 real IHP net replayed, 1 false multiple-parent condition
removed, 0 physical RC value changes, 0 input-geometry changes**.  This does
not measure or settle STA's separate 30/70-versus-20/80 slew-domain question,
GF180 physical placement/device-connectivity RED, or any stage gate.  No
ngspice run, independent oracle comparison, or PROCTOR SIGN-OFF is claimed.
