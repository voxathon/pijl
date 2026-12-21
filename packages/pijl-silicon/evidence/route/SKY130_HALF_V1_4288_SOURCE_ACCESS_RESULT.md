# sky130 half_adder/v1 source-track access result

**EVIDENCE-ONLY NOT READY. NONCONVERGED. No DRC/LVS, parity, stage, score,
freeze or sign-off claim.** Owner: silicon-route/4288. Product commit:
`ff07adff15` (requires NEW different-role ACCEPT before integration).

## Exact controls and inputs

Working base `5f0e49a7`; rejected product `2d7be50cd0` was reverted in
`93e9d54e43`, restoring clean product parent `320d47106d` byte-identically.
Its inert nested loops added zero candidates; this replacement is separate.
`source_tracks=False` is asserted equal to the old ordinary access set. The
new exact control has six preserved preferred points and twelve orthogonal
intersections over three source layers (18 unique points total).

Commands from `packages/pijl-silicon`, with `PYTHONPATH=src`,
`PDK_ROOT=/opt/pdks`, `SOURCE_TRACK_ACCESS=1`:

```
uv run --no-project --with numpy --with scipy --with pytest \
  python -m pytest -q -p no:cacheprovider tests/test_route.py \
  -m 'not slow' --no-header
# 62 passed, 25 deselected in 19.98s

PROBE_ITERS=12 \
PIJL_NEGOTIATION_STATE=evidence/route/sky130_half_v1_4288_source_access/state12.pkl \
PROBE_OUT=evidence/route/sky130_half_v1_4288_source_access/result12b.jsonl \
uv run --no-project --with numpy --with scipy python -u \
  evidence/route/_wake1323_f9ea_probe.py

PROBE_STATE=evidence/route/sky130_half_v1_4288_source_access/state12.pkl \
uv run --no-project --with numpy --with scipy \
  python evidence/route/_e657_state_probe.py
```

The placed DEF is `_sky130_half_v1_placed.def`, SHA256
`8a1b914fd620265a1966c90590913bd0838a591d5d394a497123497d64bcb309`
and 3609 bytes. Both 12-iteration JSONL controls returned `status=FAIL`.
The state-captured `result12b.jsonl` took `route_s=114.04935286805267`,
`elapsed_s=114.1067768750363`; the initial independent control took
`113.29254623298766` / `113.37214258901076` seconds. Counts are identical.

Physical overuse sequence:
`72,28,16,24,28,16,16,16,16,16,16,8`.
Resource overuse: `0,1,2,0,0,0,0,0,0,0,0,0`.
Final resource overuse is zero and final physical history resources are 32.

Exact final conflict keys, four duplicate reports of one net pair:

```
__port/half_adder/1/0 met1 (0,6320,140,10720)
VPWR                    met1 (0,10740,1520,11020)
```

Final source routes retain signal `(1,0,10580)` on met1 x=0..70 through
y=6320..10720 and VPWR `(1,0,10880)` on met1 x=0..1520 through
y=10740..11020. No zero-overlap result is asserted. The complete paths and
four keys are in `state12_probe.txt`.

A separate 30-iteration observation (`state2.pkl` / `state2_probe.txt`)
also remained at 8 physical / 4 duplicate-pair through iteration 30,
resource zero, elapsed 243.837s; this is additional RED, not an extended
claim of convergence. A first 180-second shell invocation timed out and
left `state.pkl`; it has no final ledger and is not used as evidence of a
route result. Historical e657/f9ea ledgers remain unchanged.

## Disposition

This generator genuinely changes the negotiated access set and passes the
route regression suite, but does not remove the target residual. It is a
bounded source-backed experiment with fresh RED evidence, not readiness.
Do not publish the product/test delta without a new different-role ACCEPT.
The rejected x=0 upper-layer access direction was not repeated. GF180
half_adder and parked GF180 inv_1 output_slew were not touched.
