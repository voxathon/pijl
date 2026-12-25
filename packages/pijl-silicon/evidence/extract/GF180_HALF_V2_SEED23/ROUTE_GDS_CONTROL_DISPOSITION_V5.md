# GF180 half_adder/v2 seed23 — current-main route/GDS control v5

Status: **EVIDENCE-ONLY NOT READY**.  This is a bounded ownership diagnosis,
not physical validity, LVS agreement, stage completion, parity, convergence,
fixture freeze, or sign-off.  No product or test file was changed.  The next
blocking defect is owned by **silicon-route**, before GDS assembly and before
extraction.

## Exact source and immutable inputs

The final controls ran from a `git archive` of exact current main
`3bc38f7d76f17b4a72ca3a854157d1203500c365`, using
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with numpy`.
No independent Magic or netgen process was launched.

The existing extraction evidence artifacts were read only and rehashed:

| artifact | bytes | SHA256 |
|---|---:|---|
| `placed.def` | 1377 | `34c075b395037055c14340cdcdaaff46b8ef3fe1989457f80eeb0c6f88521cc9` |
| `routed.def` | 3521 | `2af5f466dffed3f852c0c8796e1d4ab018a42bd98a9f39e2fff5aeaf5dd42371` |
| `route.json` | 18026 | `65d9ac7e38898bf76f9d9d4d93c3774aa5c2d44447467427d2e13c1fa54903ac` |
| `routed.gds` | 1459744 | `e004d7113469d069792d36b9351abea4b51d5d6bee53a0c108f66c7b3294d2cf` |

These paths are relative to this evidence directory.  Their contents are
unchanged.  The independently Magic-provenanced GDS is a different artifact:
`oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.gds`, SHA256
`4ee04aeabaa2d52613b0da55b356fff52db43bf3ba8d4328c83404ddf1a39033`.
Its raw EXT evidence must not be transferred to the extraction evidence GDS.

## Current route controls: both stop before GDS

Public API controls used the same PDK and seed throughout:

```python
placed = place(pdk, json.loads(Path(
    "designs/half_adder/v2/gf180mcu.json").read_text()), seed=23)
Path("fresh_placed.def").write_text(defout.text(placed))
route_file(source, pdk, seed=23,
           def_output=work / "routed.def",
           json_output=work / "route.json",
           gds_output=work / "routed.gds")
```

The retained source was the immutable `placed.def` above.  The fresh placement
has exactly two cells: `half_adder/5` (XOR2) `N (1120,7840)` and `half_adder/8`
(AND2) `N (1120,23520)`.  `placed_pin_overlaps == []`; `validity(..., pdk=pdk)`
is valid with overlap/pin_overlap/overlaps all zero.  There is no FS instance
in this fresh placement.

The retained placed-DEF control raised `RouteError` after 16.050259 s.  The
first route could not reach `__port/half_adder/1/0`; the negotiated final gate
then reported exactly:

```
negotiated final emitted-geometry check failed on __port/half_adder/1/0:
(2010,16570,2470,18150) conflicts with __port/half_adder/2/0
(2880,18060,5770,18400); layers=0/0 spacing=460 unit=2000
model=RoutingLayer(name='Metal1', index=0, direction='HORIZONTAL',
pitch=0.56, offset=0.0, width=0.23, spacing=0.23)
```

The fresh placement control independently raised `RouteError` after 18.344852 s.
The first route could not reach `__port/half_adder/2/0`; its negotiated final
gate reported exactly:

```
negotiated final emitted-geometry check failed on __port/half_adder/1/0:
(8690,10970,9190,11430) conflicts with __port/half_adder/2/0
(9630,11440,12100,12150); layers=0/0 spacing=460 unit=2000
model=RoutingLayer(name='Metal1', index=0, direction='HORIZONTAL',
pitch=0.56, offset=0.0, width=0.23, spacing=0.23)
```

No routed DEF/JSON/GDS was emitted by either failing call.  Consequently no
current regenerated GDS or extraction result is claimed.  Routing must resolve
this distinct-net final Metal1 geometry failure in its own scope before a
source-faithful GDS/extraction control can advance.

## Preserved historical extraction and bounded SREF control

Read-only extraction of immutable `routed.gds` on exact current main remains
16 devices, 7 nets, 8 ports; gates are exactly 14 `VSS` plus 2 `__net_0`.
This RED is preserved, not relabeled or split.

The XOR2 SREF is `(560,11760)`, `STRANS=0x8000`, no ANGLE.  A transient copy
changed only that bitfield to `0x8001` (angle-absolute flag), yielding SHA256
`1fddc502cbf1e88380bc9c180adbf3e78a49214cf9177f827c2d34864b7f7949`.
Extraction again returned 16 devices, 7 nets, 8 ports and the same 14 `VSS`
plus 2 `__net_0`; the complete net records were equal.  The angle-absolute bit
is therefore not a repair.  The transient copy was outside the package and is
not admitted as evidence input.

The legacy private `route.__init__._pin_rectangles` has no callers in the
current router.  Its old `FS=(-x,y)` table must not be blamed for the active
route failure: current routing uses `route.geometry.macro_geometry` and the
shared `FS=(x,-y)` transform.  Likewise, the distinct Magic-provenanced GDS
has XOR2 `STRANS=0x8000, ANGLE=180`, extracts 16 devices/13 nets/8 ports with
gates `a=6,b=6,__net_0=2,__net_9=2`, and retains the independent raw-EXT
supply merge.  Those measurements do not clear the separate evidence GDS.

No extraction-owned source-faithful correction is justified by this control.
All earlier device counts and dispositions remain intact.

## Test verification

From the same exact-main archive, with `--with scipy` added:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
uv run --no-project --with numpy --with pytest --with scipy \
python -m pytest -q -p no:cacheprovider -m 'not slow' \
tests/test_extract.py --tb=short
```

Result: **59 passed, 28 deselected, 0 failed in 33.72 s**.
The focused retained raw-EXT/geometry control on the worktree also passed:
**2 passed, 85 deselected in 7.04 s**.
