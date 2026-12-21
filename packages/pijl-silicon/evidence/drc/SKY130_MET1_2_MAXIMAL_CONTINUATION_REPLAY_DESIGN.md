# sky130 `met1.2`: maximal-tile continuation replay

Status: sole-owner pre-product design on main `023c9ef268`; EVIDENCE-ONLY,
NOT READY. No stage, parity, convergence, freeze, score, readiness or sign-off
claim. This note selects one still-untested source-semantic hypothesis after
the rejected per-plane, sparse-neighbor, DB-neighbor, contact/wire, individual
area, and prefilter-only experiments.

## Cause and still-untested hypothesis

Magic 8.3.717 source `/home/agent/magic` (`2d29aa6a`) does not evaluate an
ordinary spacing cookie at every possible source/target pair. `DRCbasic.c`
first enumerates each **positive-overlap segment of a maximal source-tile
edge**, skips synthetic same-type edges, then forms the FORWARD/REVERSE
BOTHCORNERS constraint using the actual left/right continuation tiles at each
endpoint. Only after the immediate-neighbor full-cover rejection does
`DBSrPaintArea` call `areaCheck` independently on each matching target tile.
The prior prefilter-only candidate produced 116 boxes because it did not
replay this source-edge enumeration and endpoint eligibility. The prior
continuation pass inspected but did not execute this gate.

The sole candidate is therefore an exact typed-plane replay of maximal tile
construction, left/bottom edge segmentation, ordinary unequal-set
FORWARD/REVERSE cookies, endpoint continuation/corner-mask eligibility,
immediate-neighbor rejection, independent clipped `areaCheck`, integer radial
clearance with derived contact border, and final diagnostic deduplication.
This is one coherent algorithm, not another target prefilter or a batch of
geometric variations.

## Exact controls and success/failure evidence

Use only the immutable cached routed-inverter GDS and Magic observation.
Before editing product, preserve the focused command result (`met1.2=[]`
versus cached five; `met1.6` exact five). Success requires exactly these five
`met1.2` boxes and no others, with unchanged exact five `met1.6` boxes:

```
[1680,4335,1895,4440] [1755,4335,1895,4440]
[1680,4505,1695,4580] [1695,4505,1755,4580]
[1680,4475,1755,4505]
```

New generic tests in the owned original test file will pin positive edge
overlap, unchanged continuation (no corner extension), changed continuation
with and without corner-mask material, immediate-neighbor full-cover
rejection, and per-target clipping. Existing focused assertions, cached
observations, met1.6 controls, and all per-PDK-owned tests remain untouched.
Run focused cached controls, new generic controls, and the complete non-slow
owned DRC tests; record raw counts and exact boxes.

Any missing/additional cached box, met1.6 change, or new non-slow regression
rejects the candidate. In that case restore product/tests byte-identically to
starting main and commit only additive negative evidence. No independent
Magic, PDK/per-PDK edits, fixture/design/score/SKIPPED/RUN-LOG/oracle edits,
GF180 work, cached-coordinate predicates, cell/hash special cases, or
readiness claim. A validated product delta would still require a fresh
different-role ACCEPT before publication.
