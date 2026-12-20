# Wake1367 / 91a0 exact terminal/topology diagnosis — WIP

Owner: silicon-route/91a0. Base: main `fa8037620b58aa5b6f9e52526d6bfe5ac5ec6254`.
**EVIDENCE-ONLY, NOT READY.** No product change, convergence, Magic, or Stage-3 claim.

## Preserved input

`evidence/route/_sky130_half_v1_iter12.pkl`, SHA256
`c126de186b4cad476d2afedc37cf735f7df1bb37bd4e5dc84943f6742baa5610`.
The state identity matches freshly generated sky130 half_adder/v1 seed-0
placement: die `(0,0,11960,21760)`, units 2000, two placed cells. State-12
geometry has exactly four duplicate conflict-pair records (one unique pair),
net1 met1 `(0,6320,140,10720)` versus VPWR met1 `(0,10740,1520,11020)`:
physical overuse 8 and resource overuse 0. Fresh prior baseline sequence is
preserved by route/1335: physical `72/28/16/24/28/16/16/16/16/16/16/8`,
resource `0/1/2/0/0/0/0/0/0/0/0/0`, 131.623779s. The rejected 4-pair/overuse8
to 12-pair/overuse24 VPWR-first transition remains RED.

## Exact terminal controls so far

`_wake1367_91a0_terminal_probe.py` reads the immutable state, reconstructs all
terminal ownership exactly, and emits `_wake1367_91a0_terminal_raw.jsonl`.
With every foreign terminal blocker present, direct A* from net1 top pin
`Point(layer=1,x=0,y=10580)` to cell-A `Point(layer=0,x=3220,y=7790)` fails
both with all access rectangles and with only net1's own access rectangles.
Thus other terminals' access whitelists do not create the path. The VPWR
state-12 points and conflict geometry are dumped verbatim for the following
transition probe. The hard-rectangle experiment remains rejected; this WIP
does not reapply or extend it as a routing series.

Next: preserve the exact post-VPWR candidate and validate net1's attempted
per-edge terminal exit/entry against the resulting emitted geometry.
