# V1 — bounded physical-tree RC correction

Base: `fa8037620b58aa5b6f9e52526d6bfe5ac5ec6254`. Raw inputs and geometry in
`README.md` are unchanged. This disposition addresses only the independent
`extract.rc` repeated-vertex rejection.

## Correction

`RouteResult.nets[].points` is a traversal, not a simple terminal chain. The
router's canonical GDS writer emits each same-layer traversal edge, including
identical rectangles in both directions during Euler backtracking. The RC
extractor now:

* assigns stable IDs to physical vertices in first-traversal order;
* checks every emitted GDS occurrence against the route;
* counts each unique undirected wire edge and declared physical via once;
* associates area/fringe shielding with the actual physical endpoint pair;
* verifies all terminal vertices are reachable from the source.

No route, placement, GDS, PDK, tolerance, fixture, or oracle input is changed.
Missing/extra/moved GDS rectangles and missing vias remain fail-closed.

## Focused and real-artifact results

Focused command:
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with numpy --with pytest python -m pytest -q -p no:cacheprovider tests/test_extract.py -k 'backtracking_tree or multiterminal or routed_inverter_devices_connectivity_and_rc or multipdk_sidewall or sidewall_ground' --tb=short`
=> **9 passed, 77 deselected, 9.67s**.

Full non-slow command:
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with numpy --with pytest --with scipy python -m pytest -q -p no:cacheprovider -m 'not slow' tests/test_extract.py --tb=short`
=> **58 passed, 28 deselected, 35.49s**.

Re-running the route from retained `placed.def` reproduced `routed.gds`
byte-identically (SHA-256
`e004d7113469d069792d36b9351abea4b51d5d6bee53a0c108f66c7b3294d2cf`).
`extract_routed_rc` then returned six physical trees with 9 vias and 213
coupling records:

| net | traversal points | physical nodes | physical edges |
|---|---:|---:|---:|
| `__port/half_adder/1/0` | 31 | 16 | 15 |
| `__port/half_adder/2/0` | 33 | 17 | 16 |
| `__port/half_adder/3/0` | 3 | 2 | 1 |
| `__port/half_adder/4/0` | 17 | 9 | 8 |
| `VDD` | 7 | 4 | 3 |
| `VSS` | 37 | 19 | 18 |

The focused backtracking control has three top-level PINS, five physical
vertices (M1/M2 at the via are distinct), three unique wire edges, and one
via. Its repeated branch is emitted twice in GDS but contributes one resistor.
Deleting either occurrence still raises a GDS mismatch. The existing
multiterminal controls retain deterministic edge order and their original
resistance values.

## Remaining RED — no LVS/stage claim

Whole-layout device connectivity remains physically wrong for this placed
artifact: 16 devices, **14 gate terminals on VSS and 2 on `__net_0`**. The
exact positive-area M1 overlap and responsible placed instances are documented
in `README.md`. The RC correction does not split that physical short, modify
labels, or make `routed_connectivity.py` pass. No independent Magic/netgen run,
independent-oracle agreement, Stage-4 completion, or parity is claimed.

Status: **TESTED bounded RC correction; overall half-adder vertical slice NOT
READY pending upstream placement correction and independent revalidation.**
