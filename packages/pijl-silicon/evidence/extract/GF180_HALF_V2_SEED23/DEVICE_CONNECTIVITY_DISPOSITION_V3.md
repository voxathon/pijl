# V3 — bounded current-main extraction handoff: EVIDENCE-ONLY NOT READY

Candidate tip parent: `ba7dd71aa1`. Current main named during this pass:
`e367c28d2674396f66360da1115cf945fa5d4362` (only `extract/rc.py`, focused
tests and IHP evidence changed relative to the V2 base; `extract/engine.py`
is byte-identical). No product code, tests, fixture, PDK, historical evidence,
oracle or append-only design was edited. No independent Magic or netgen run.

## Reproduced counts and exact input

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src OPENBLAS_NUM_THREADS=1
OMP_NUM_THREADS=1 uv run --no-project --with numpy python`:

```
extract("evidence/extract/GF180_HALF_V2_SEED23/routed.gds",
        pdk.load("gf180mcu"), top="half_adder")
```

Input SHA-256: `e004d7113469d069792d36b9351abea4b51d5d6bee53a0c108f66c7b3294d2cf`.
Result before this bounded diagnosis and unchanged after it: **16 devices / 7
nets / 8 public ports**. Gates: **14 `VSS`, 2 `__net_0`**. Net names:
`__net_0`, `VDD`, `VSS`, `__net_3`, `__net_4`, `__net_5`, `__net_6`.
There is intentionally no product-correction after-count.

## Focused controls

A cells-only control, constructed in memory from the same GDS library by
removing top-level BOUNDARY and TEXT elements (not a changed fixture), produced
16 devices / 15 nets. Its gates were four XOR2 A1, four XOR2 A2, two AND2 A1,
two AND2 A2 and two internal gate nodes. This retains all 16 devices and their
source/drain dimensions, showing that device recognition is not the observed
failure. Adding the actual route geometry performs the electrical short.

On the retained full GDS, eight `(30,0)` poly regions and eight poly-contact
`(33,0)` regions were inspected. Every poly-contact has exactly 48,400 nm²
positive overlap with its full M1 conductor; no extractor-invented gate-to-VSS
connection was found. The complete M1 island carrying five of those contacts
is also physically connected to the merged rail. Splitting it would fabricate
connectivity and is therefore rejected as a correction.

The differently-oriented historical oracle input
`oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.gds` currently
extracts 16 devices / 13 nets with six `a`, six `b`, two `__net_0` and two
`__net_9` gate terminals. This is a geometry control, not a repaired artifact
or oracle parity result. Its immutable raw-EXT evidence still records a rail
short and 20 Magic DRC violations; no physical acceptance claim is made.

## Smallest concrete blocker and handoff

The retained normal-orientation GDS contains a real positive-area M1 short:
XOR2 VSS and AND2 VDD/rail geometry, plus signal landings, are merged before
extraction. This is an upstream route/placement artifact, not an extraction
device-type or device-count defect. The product correction must preserve that
physical connectivity; a source-faithful extraction-only patch cannot produce
logical a/b gates from this GDS. The next responsible input-level work is to
regenerate a non-overlapping routed GDS (with route/placement owners), then
use independent Magic/netgen validation before any READY or parity claim.

All prior RED expectations, raw artifacts and V1/V2 evidence remain unchanged.
No test was weakened or converted into a green claim. This bounded assignment
is **EVIDENCE-ONLY NOT READY**, with no Stage-4, LVS or timing-parity claim.
