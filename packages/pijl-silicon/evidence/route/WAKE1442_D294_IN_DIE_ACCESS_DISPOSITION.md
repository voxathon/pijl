# Wake1442 route/d294 — explicit in-die boundary access disposition

**Disposition: EVIDENCE-ONLY NOT READY.** Base `b9a66250ed77d0d06b3e4487e444a7146f9e914c`.
No product source, production test, frozen DEF, PDK, oracle, or prior evidence was
modified. No Magic/netgen, convergence, stage, LVS, parity, or sign-off claim.

## Reproduced unchanged controls

The exited route/38ad harness at exact `1c283543c8` was replayed from this base
against retained `evidence/route/_sky130_half_v1_iter12.pkl` (SHA256
`c126de186b4cad476d2afedc37cf735f7df1bb37bd4e5dc84943f6742baa5610`).
It reproduced:

- frozen ports `a=(met1,0,10580)`, `VPWR=(met1,0,10880)`: 300 DBU centre pitch;
- direct `M1M2_PR` at `a`: met1 `(-320,10320,320,10840)`, met2
  `(-260,10260,260,10900)`, both outside DIEAREA => `REJECT_OUTSIDE_DIE`;
- the same via at `(met2,690,10030)` => `PASS`;
- shifted-via terminal wires: 1 directed physical pair / overuse 2;
- retained state 12: 4 directed pairs / overuse 8 / resource overuse 0;
- exited 38ad candidate: 23 / 46 / 0 and strict full-static FAIL; not retried.

## One bounded candidate and source-placement control

The frozen source DEF signal pins contain only relative met1 rectangles
`(0 0) (1 1)`, i.e. 1 DBU square at 2000 DBU/um. The explicit candidate moved
all four source signal access points one full site in-die (inputs x=920,
outputs x=11040) while retaining their y coordinates and source connectivity.
The frozen DEF itself was not edited or emitted as a changed fixture.

Source placement was inspected to justify an access correction. Its
`_escape_is_clear` docstring says Metal1/Metal2, but the implementation uses
`layers[:2]`; sky130 routing layers are `li1, met1, met2`, so the current source
reservation is li1/met1. A diagnostic source-faithful met1/met2 reservation at
an edge-centred x=0 access point gave **zero legal input escapes** because the
met1 via pad necessarily extends beyond DIEAREA. Thus this observation alone
does not justify a placement-owned product edit.

The in-die candidate ran the unchanged production `negotiate` for three
iterations in 23.600910434965044 s (one measured run):

| iteration | directed physical pairs | overuse | resource overuse | physical history resources |
|---:|---:|---:|---:|---:|
| 1 | 42 | 84 | 0 | 0 |
| 2 | 4 | 8 | 0 | 9 |
| 3 | 4 | 8 | 0 | 10 |

Iteration 3 therefore equals the retained state's 4 pairs / overuse 8 / resource
0 rather than strictly improving it. The run ended with unchanged production
`RouteError: negotiated congestion did not converge`. A later attempt to add a
manual strict validation of this state encountered an evidence-script tuple
unpacking error; no strict pass is claimed, and the prior unchanged controls
remain the authoritative strict-gate reproduction. No product candidate is
promoted.

## Regression and handoff

`PYTHONDONTWRITEBYTECODE=1 PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest python -m pytest -q tests/test_route.py -m 'not slow'`
=> **60 passed, 25 deselected in 22.92 s**.

Next genuinely distinct work, only with a fresh assignment: derive a complete
explicit DEF PORT geometry whose source terminal is the boundary rectangle and
whose detailed-route access is a legal in-die point, then replay both hard and
negotiated final validators including terminal connectivity. Alternatively,
the placement owner may investigate a non-edge-centred boundary port plus an
explicit boundary-to-access shape; the zero-escape control rules out merely
switching the existing x=0 reservation to met1/met2. Do not repeat local met2
tracks, roots, splits, the exited multilayer candidate, or this in-die point
move without a new explicit terminal geometry model.
