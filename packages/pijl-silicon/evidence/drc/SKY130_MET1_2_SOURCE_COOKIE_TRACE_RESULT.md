# sky130 `met1.2`: source-cookie trace result

Status: **EVIDENCE-ONLY, NOT READY**. No product or test change was made.
Design: `0481810bc4f91d55931bf187a732845ee5249a30`. No independent Magic
process, PDK edit, protected work, readiness, parity, stage, freeze, score or
sign-off claim.

## Fixed inputs and installed-source facts

The immutable routed-inverter GDS was read only through the existing source
binding. The five cached Magic `met1.2` boxes remain the differential; no new
oracle observation was produced. The local source records preserve the MCON
tile `[1525,4505,1695,4675]` and the separate `metal1` residues around it.
The source rule is `spacing allm1,m1fill allm1,*obsm1,m1fill 140 touching_ok`.

Installed Magic 8.3.717 `drc/DRCtech.c:drcMaskSpacing` constructs both the
initial and unequal-set FORWARD/REVERSE cookies. For each, `drcc_mask` is the
plane-restricted legal target set and `drcc_corner` is the plane-restricted
complement `setR`. `DRCbasic.c:areaCheck` clips to each visited maximal target
tile, then applies the actual corner radial masks. It does not search a union
of paint as a substitute for the cookie's target set.

The installed sky130 `cifoutput` MCON declaration uses
`squares-grid 0 170 190`, hence zero contact border. Therefore
`drcGetContactBorder` supplies no MCON correction to `drcDerivedBorder`. A
plain radial comparison is appropriate for this contact; a proposed nonzero
border explanation was checked and rejected.

## New bounded replay and its limitation

A scratch Python replay under `$XDG_CACHE_HOME/met12cookie/trace.py` used the
existing paint records, maximal local plane tiles, explicit source/space edge
types, the unequal-set cookie masks, vertical/horizontal edge scans and exact
`areaCheck` radial/clipping equations. No product file consumed this scratch
code. It was a diagnostic, not a new geometry heuristic.

The first apparent zero result was a replay bug: the script transposed tile
type and bounds. After correction, it emitted 852 raw visits / 184 unique
rectangles across the design, none matching the five expected local boxes.
The scan also exposed remaining replay defects in artificial outer-space
neighbors and exact Magic stitch state. This invalidates it as a passing or
completeness control; no product correction was inferred from those counts.

The useful negative result is narrower: naming `allm1`, adding MCON paint, or
running ordinary maximal source/space edges through `areaCheck` still does not
identify the first source state that yields the five boxes. The exact runtime
plane/tile partition and edge-cookie identity remain unresolved. This trace
does not justify another same-type transport, sparse-neighbor, exact-paint,
maximal-partition or type-plane dispatcher retry.

## Preserved focused RED

From `packages/pijl-silicon`, with `PYTHONDONTWRITEBYTECODE=1`, `PDK_ROOT=/opt/pdks`,
`PYTHONPATH=src`, and `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`:

```sh
${XDG_CACHE_HOME}/drc0ea3-venv/bin/python -m pytest -q -p no:cacheprovider \
  -m 'not slow' tests/test_drc.py::test_cached_sky130_met1_2_bothcorners_focused \
  --tb=short
```

Result: **1 failed in 1.34s**. `met1.2` remains `[]` versus exactly
`[1680,4335,1895,4440]`, `[1755,4335,1895,4440]`,
`[1680,4505,1695,4580]`, `[1695,4505,1755,4580]`, and
`[1680,4475,1755,4505]`. The assertion is unchanged. The broader suite was
not claimed or rerun because there was no product delta to validate.

Product/test SHA256 values remain:

* `drc/engine.py`: `a5346a08e54a04f0c5c405fca8ecab8ceee187bb47eca46348d69ed270d99994`
* `drc/derived.py`: `a98b276278bc83ff9db27d39faf4161575dfb02a511c009a0741163c446f163e`
* `tests/test_drc.py`: `02670583add37a9e01127afabb8514e2faf945d50118f8ec3e11c83acd2cc4e4`

## Exact next source question

Which **installed source-tile construction step** supplies the five Magic
edge/cookie states, given that GDS-derived maximal `metal1`/`mcon` paint alone
does not? Trace Magic's cached cell immediately before `DRCBasicCheck`: for
each of the five errors record `(plane, initial physical tile type and bounds,
left/bottom neighbor type and bounds, bucket i/j, FORWARD or REVERSE,
drcc_mask, drcc_corner, initial constraint and radial flags, target physical
tile type/bounds)`, then compare that record with the source-binding state.
The first absent or different tile/cookie is the admissible correction point.
Do not infer it from the five output rectangles or manufacture a target filter.
No further product attempt is warranted until that runtime source question is
answered without an independent Magic slot or by an authorized source/cache
trace supplied by the orchestrator.
