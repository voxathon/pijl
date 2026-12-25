# Wake1323 / f9ea sky130 half_adder/v1 residual-overuse disposition

Owner: silicon-route/f9ea.  Assigned base: main `ca96eb3849` (reviewed dead
salvage `b3bc9e2731`, preserved unchanged).  Working commit `800745031d`
adds only the diagnostic runner `evidence/route/_wake1323_f9ea_probe.py`.
No product or test file was modified.  **Disposition: NOT READY.**

## Preserved baseline

`b3bc9e2731` evidence (salvaged from route/2c1c): sky130 half_adder/v1
default RED, 30 iterations, physical overuse 72 -> 8, resource overuse 0,
`ca96eb3849` route non-slow 60P/25D/23.56s.  No replay of the parked GF180
ripple_adder_4/v2 seed23 PhysicalPresent series was performed.

## Fresh reproduction (this branch, same base, no product change)

Command (from `packages/pijl-silicon`):

```
PROBE_ITERS=12 PIJL_NEGOTIATION_STATE=$STATE PDK_ROOT=/opt/pdks \
  python evidence/route/_wake1323_f9ea_probe.py
```

The runner calls the production `route(placed, pdk, seed=0,
negotiated_iterations=12, negotiation_reporter=...)` on
`designs/half_adder/v1/generic.json` placed with `place(pdk, design, seed=0,
iterations=0)` (exactly the test-suite placement).

Numeric ledger (physical overuse / resource overuse / elapsed_s):

| iter | physical | resource | elapsed_s |
|------|----------|----------|-----------|
| 1 | 72 | 0 | 16.951 |
| 2 | 28 | 1 | 24.205 |
| 3 | 16 | 2 | 33.577 |
| 4 | 24 | 0 | 40.279 |
| 5 | 28 | 0 | 50.483 |
| 6 | 16 | 0 | 61.579 |
| 7 | 16 | 0 | 72.165 |
| 8 | 16 | 0 | 83.504 |
| 9 | 16 | 0 | 94.415 |
| 10 | 16 | 0 | 105.817 |
| 11 | 16 | 0 | 117.019 |
| 12 | 8 | 0 | 123.660 |

Total route 123.69 s, status FAIL ("negotiated congestion did not converge").
Full machine-readable ledger:
`evidence/route/_wake1323_f9ea_sky130_half_v1.jsonl` (4-iteration
reproduction 47.40 s and the 12-iteration run above).

## Residual-8 root-cause measurement

The iteration-12 durable resume state (`PIJL_NEGOTIATION_STATE`) was dumped
and analysed with the production `conflict_pairs` / `shapes_for` helpers.
The remaining 8 physical overuses are exactly **4 duplicated pairs** between
two shapes on met1 (spacing 280 dbu, unit 2000):

```
__port/half_adder/1/0  (1,'',(0,6320,140,10720))   # met1 vertical x=0..140
VPWR                   (1,'',(0,10740,1520,11020)) # met1 horizontal rail tap
```

Congested nets at iteration 12: `['VPWR', '__port/half_adder/1/0']`.

Geometry: both placed cells have VPWR rails at y=10400..11360 and the
external VPWR pin is a DIEAREA-edge pin at (0,10880) on met1.  Net 1/0's
input pin `a` is at (0,10580) and `b` at (0,11500) — only 300/920 dbu away.
Net 1/0's met1 wire hugs x=0 passing through the VPWR edge-pin region;
VPWR's rail tap is the horizontal met1 segment from the cell rail to the
same x=0 edge.  The vertical run and the horizontal tap are 20 dbu apart
where 280 dbu is required.

## Why present/history pressure does not resolve it (measured)

At iteration 12 (`present_factor` 56.69) the production `TrackCosts` charges:

| net | box | history | present | total |
|-----|-----|---------|---------|-------|
| net1 | (0,6320,140,10720) conflicted vertical | 458160 | 104316 | 415743 |
| net1 | (390,10510,530,10650) clear alternative | 447120 | 104316 | 407583 |
| VPWR | (0,10740,1520,11020) conflicted tap | 529920 | 104316 | 468783 |

The conflicted net1 vertical run costs only ~2% more than a clear
alternative because `PhysicalHistory.cost` accumulates over the *whole*
long rectangle (`inherited_history` transfers history to re-fragmented
overlapping geometry), while the actual collision is a 20 dbu sliver at the
top of the run.  The soft penalty is therefore diluted across the entire
edge instead of concentrated at the collision, so the A* never finds the
detour worth its (tiny) extra wirelength.  This is a *cost-localization*
defect, not a missing check: the final emitted-geometry conflict gate
correctly reports the 8 overuses.

## Candidate new direction (not implemented in this bounded pass)

Concentrate `PhysicalHistory` / `PhysicalPresent` cost on the actual
spacing-violating sub-interval of each candidate edge rather than the whole
rectangle (i.e. weight history by the collision overlap length, or add a
per-conflict localized surcharge).  This is a genuine algorithmic change
that preserves every hard check and all existing passing routes, but it
requires careful redesign of `inherited_history` fragmentation plus a full
regression on the 60 non-slow tests and the 4 GF180 default-adder tests —
beyond this bounded pass.

## Status

* Product/tests unchanged; `ca96eb3849` route non-slow 60P/25D baseline
  stands (not re-run here; no source changed).
* sky130 half_adder/v1 default remains a real RED: 12 iters, physical
  overuse 72 -> 8, resource 0.
* No Magic slot used, no parked-route replay, no frozen/append-only edit,
  no Stage-3 claim.
