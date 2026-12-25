# Wake1650/1664 route/7306 bounded signed RV32E-v3 GF180 disposition

**BOUNDED EVIDENCE-ONLY / ROUTE NOT READY.** Base and product/test tree are
exact main `8b206e100cc41743d5787c3bd452be3c97817a38`. No product, test,
design, frozen-oracle, score, SKIPPED or RUN-LOG file was changed. The parked
GF180 ripple_adder_4/v2 PhysicalPresent series was not run. This is not a
benchmark, convergence, stage, parity or sign-off claim.

## Exact input and reproduction

Signed generic source SHA256
`49735e8d45a121e56fa00539d45bbecd1ef06a09fee1303c24f6ffed399d7784`;
macro SHA256 `7f98a4fbc23719456ecbfdc7924f7cd713f09dc12f72bd091cb624149a868fec`.
The public `place(load("gf180mcu"), source, seed=23, iterations=0)` reproduced
18,431 cells, 18,307 DEF nets, 271 pins, valid placement with zero validity
errors, and 2,765,085-byte `baseline/placed.def` SHA256
`dcc7423aef787560171ab17d9fdb4a7965f1f4016e16f56db20ee410031b217e`.
Placement took 25.3694075269741 s; identity verification through placement was
37.86069968098309 s elapsed.

From `packages/pijl-silicon`, the bounded real public-route command was:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PIJL_NEGOTIATION_NET_LEDGER=1 \
uv run --no-project --with numpy --with scipy python \
  evidence/route/wake1650_7306/baseline.py \
  evidence/route/wake1650_7306/baseline --seed 23 --iterations 2
```

The outer tool wall-clock bound was 1800 s and expired. `baseline.py` is the
existing public place/route evidence driver copied into this wake directory;
its package-root calculation was corrected for the new directory depth. It
calls public `route(..., negotiated=True, negotiated_force=True,
negotiated_iterations=2)` with no geometry/connectivity relaxation.

## Strict numeric outcome at the measured boundary

* The former duplicate-terminal rejection is no longer observed: execution
  entered negotiated **iteration 1**, and the first net
  `__place_q_feedback/rv32e/1002[0]` returned after **540.8250383749837 s**
  (cumulative per-net timer). There are 18,309 nets after explicit supplies.
* The 1800 s bound expired during subsequent iteration-1 work. **Completed
  iterations: 0 of 2 requested.** `iterations.jsonl` is zero bytes.
* Physical overuse: **unmeasured** (no completed iteration; not zero).
  Resource overuse: **unmeasured** (not zero). No routed DEF, route JSON or
  routed GDS was returned, so their hashes and wire/via metrics do not exist.
* Route-owned final connectivity: **not reached**. Magic DRC: **not run**.
  netgen-lvs LVS: **not run**. No zero/pass value is fabricated.
* The one-net ledger is in `baseline.stdout`; `baseline/status.json` retains
  the last successfully flushed placement boundary. The external timeout
  prevented the driver from writing its own final route-error/finished record.

## Bounded next correction

The concrete route-owned defect exposed is runtime/scale, not a correctness
failure: the first single-net negotiated route consumed 540.825 s and a full
18,309-net iteration cannot complete within this bound. A successor should
profile that exact first-net call and its static-blocker/track-access setup,
then make **one** source-faithful initialization/search complexity correction
with before/after per-net timing and byte/geometry equivalence controls. Do
not weaken terminal ownership, hard geometry, final strict gates, DRC or LVS.
No correction was attempted in this wake; current product/tests remain exact
base bytes. Any future product/test candidate requires different-role ACCEPT.
