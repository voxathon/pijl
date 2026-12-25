# V4 — bounded physical-connectivity continuation: EVIDENCE-ONLY NOT READY

Base: `00eedbcd7571d23f60957181a9cf3b07ce1edd3a`, containing V2/V3. Product,
production tests, placed/routed DEF, GDS, route JSON, PDK, oracle and all prior
evidence are unchanged. No independent Magic or netgen was launched. This is
an extraction diagnosis only, not LVS, parity, Stage-4 or sign-off acceptance.

## Exact retained-input result

From `packages/pijl-silicon`:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
uv run --no-project --with numpy python - <<'PY'
from pijl_silicon import pdk
from pijl_silicon.extract import extract
r = extract("evidence/extract/GF180_HALF_V2_SEED23/routed.gds",
            pdk.load("gf180mcu"), top="half_adder")
print(len(r.devices), len(r.nets), len(r.ports))
print([d.terminals for d in r.devices])
print(r.nets)
PY
```

The retained GDS SHA-256 is unchanged:
`e004d7113469d069792d36b9351abea4b51d5d6bee53a0c108f66c7b3294d2cf`.
It yields **16 devices / 7 nets / 8 ports**, with gate histogram
`VSS=14, __net_0=2`; no other gate net occurs. Net names are `__net_0`, `VDD`,
`VSS`, `__net_3`, `__net_4`, `__net_5`, `__net_6`. There is deliberately no
repaired-product after-count.

The non-slow extraction regression command was:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
uv run --no-project --with numpy --with pytest python -m pytest -q \
-p no:cacheprovider -m 'not slow' tests/test_extract.py --tb=short
```

Result: **59 passed, 28 deselected, 31.85s**. That is not physical acceptance.

## Independent existing Magic EXT leaf comparison

No new oracle was run. The immutable leaf Magic 8.3.715 raw EXT under
`oracle/magic_ext_half_adder_supply_short_v1/raw-ext/` was read and compared
with the current product on `pdk.load("gf180mcu").cell_gds_path`:

| leaf | Magic devices | pijl devices | Magic gate partition | pijl gate partition |
|---|---:|---:|---|---|
| XOR2 | 10 | 10 | A1=4, A2=4, internal=2 | A1=4, A2=4, internal=2 |
| AND2 | 6 | 6 | A1=2, A2=2, internal=2 | A1=2, A2=2, internal=2 |

For XOR2 the raw Magic internal gate is `gf180mcu_fd_sc_mcu7t5v0__nor4_4/A`;
pijl's unlabeled equivalent is `__net_1`. For AND2 it is
`gf180mcu_fd_sc_mcu7t5v0__nor4_4/A` and pijl `__net_0`. Both current leaf runs
also preserve all source/drain device counts and named VDD/VSS/Z terminals.
The historical whole-half_adder raw EXT is a different historical GDS with
shorted VDD/VSS; it is not claimed as a comparison for the current routed GDS.

## Separation of placement and route defects

A cells-only control was constructed **in memory** from flattened paths of the
retained GDS, retaining only the two leaf-instance paths and their local text.
No file was written or edited. It produces 16 devices with exactly the same
leaf-correct gate histogram above. This falsifies an intrinsic leaf gate
contact/poly union failure as the cause of the current 14-VSS-gate result.

The same flattened M1 geometry already contains the positive-area XOR2/AND2
rail intersection documented in the immutable V1 README:
`(560,7540)-(5040,8140)`, 2,688,000 nm². That remains an upstream placement
geometry defect even though the cells-only extraction happens to retain the
expected gate histogram.

Adding the retained top-level route BOUNDARY elements creates the larger
collapse. An exact connected-region scan of only those route rectangles gives:

* M1 `(34,0)`: 85 polygons forming 11 connected regions;
* via1 `(35,0)`: 9 polygons forming 9 regions;
* M2 `(36,0)`: 37 polygons forming 4 connected regions.

Full-graph inspection shows the M1 island carrying five poly contacts is also
physically joined through route/cell conductors to the merged rail. Separating
or relabeling that island would fabricate connectivity. No extractor-owned
source-faithful correction can make this artifact electrically match the DEF.

The retained `route.json` has 6 nets, 9 vias, and all six named net point lists
are closed traversals back to their starting point. VDD and VSS traversals
visit both placed rows. This is route/placement input evidence only; it is not
an independent route legality result and does not assign one single upstream
root cause beyond the exact geometry above.

## Rejected correction and next distinct experiment

Rejected: splitting connected M1, reclassifying shared poly contacts, choosing
DEF logical names over geometry, or changing a test's expected gate histogram.
Each would hide rather than correct physical shorts. Product and production
tests therefore remain exactly at base.

Next distinct experiment belongs at the route/placement interface: regenerate
this same half_adder/v2 seed23 input with legal, non-overlapping cell placement
and route conductors that preserve the six logical nets. Then, without editing
that new GDS, require extraction to preserve 16 devices and the leaf-correct
16-gate partition and compare the newly routed whole design using an
independent oracle workflow. Until such geometry exists, this handoff remains
**EVIDENCE-ONLY NOT READY**.
