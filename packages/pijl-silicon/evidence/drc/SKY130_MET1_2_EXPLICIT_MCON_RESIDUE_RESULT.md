# sky130 met1.2 explicit MCON residue: EVIDENCE-ONLY NOT READY

Status: NOT READY; no product candidate is submitted for audit. The pre-product design is ca21ffe687 and the source/checkpoint is 47129c1bdd. No stage, parity, convergence, freeze or sign-off claim is made.

## Positive source result

Making the CIF `mcon/m1` residue explicit changes the maximal source tile exactly in the missing direction: the old MCON cut tile `[1525,4505,1695,4675]` lacks the metal enclosure, while the explicit residue is `[1495,4445,1725,4735]`. On the frozen routed inverter its left maximal edge is therefore `x=1495, y=4445..4735`, sharing the bottom endpoint `(1495,4440)` with the big-metal right edge `x=1540, y=4300..4440`. This establishes the edge that the previous stitched-plane blocker said was absent. It does not establish an error box.

## Exact blocker left by the source audit

The five cached locations cannot be admitted from the existence of this edge. The same source audit found two coupled missing semantics, so no narrow product edit is justified:

* `drc/DRCtech.c:drcMaskSpacing`, `touching_ok` FORWARD assignment uses `tmp1 = planeTypes - set2`, not simply `planeTypes - allm1`; REVERSE uses `planeTypes - set1`. Magic also adds the second selector-direction FORWARD cookie. Each mask is separately paired with `setR = ~set1 & ~set2` and the bucket's individual `(i,j)` types.
* `drc/DRCbasic.c:drcTile` suppresses the edge-distance search when the immediate neighbor covers the entire edge and its type is in `drcc_mask`. Only corner continuations use `drcc_corner`. A coarse helper which treated every maximal-tile target as a violation produced many boxes outside the cached five and was rejected, not tuned into an approximation.

The source raw GDS identities are `MET1=(68,20)` and `MET1FILL=(36,28)`, both mapping to Magic tile type `m1`; `mcon` has residues `('locali','metal1')`. The explicit residue must therefore be typed as contact on the metal1 plane, not relabelled as `m1fill` or `obsm1` to force an edge. The current `spacing_paint_tiles()` API returns only `m1`, `mcon` and `m1fill` records and does not carry the two cookie masks, individual tile types, immediate-neighbor suppression, radial state or `areaCheck` target clipping needed to finish this faithfully.

No broad pairwise fallback, cell/hash special case, Magic invocation, PDK edit or weakening of the five-box assertion was used. The rejected stitched maximal plane was not replayed. The remaining coherent implementation is an explicit source tile plane carrying per-type identities plus the exact generated spacing cookies and DRCBasicCheck/areaCheck behavior; merely adding the residue to the existing three-record helper is insufficient.

## Controls at 47129c1bdd

Product and tests remain byte-identical to main 50c1115c64; this branch adds only three evidence/drc files.

Commands with `PYTHONDONTWRITEBYTECODE=1 PDK_ROOT=/opt/pdks PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`, via `uv run --no-project --with pytest --with numpy pytest`:

* `pytest -q tests/test_drc.py -k cached_sky130_met1_2`: **1 failed, 148 deselected in 1.32 s**; `met1.2=[]` against cached five. The same focused test asserts met1.6 first; its exact five passed before the preserved met1.2 failure.
* `pytest -q tests/test_drc.py -m 'not slow'`: **132 passed, 1 preserved failed, 16 deselected in 34.25 s**.

No independent Magic, protected-artifact edits, GF180 inv_1 output_slew work or readiness claims. A successor should either implement the complete per-type/cookie replay with the explicit residue, or retain this evidence-only RED; do not promote the partial probe.
