# Wake1598 route/51bc third-net conflict-neighborhood disposition

**EVIDENCE-ONLY / NOT READY.** Product base and current product content are
main `023c9ef26819a6820b515b2660823fb3fe46f615`; the baseline evidence
checkpoint is branch commit `f488c3155e7c9388739ed2f122903362825f4eaa`.
Only `evidence/route/wake1598_51bc/` and this note are new. No production or
test behavior changed.

## New direction and control

The named f28a/f0c6/5503/888f and related ledgers reject another scalar-cost,
fixed-net-order, supply-first, boundary-first, two-net root/order or local
terminal-access experiment. Source review also confirmed that current
negotiation already grows from the complete terminal-plus-tree source set;
this was not misrepresented as a new multi-source algorithm.

This bound instead expands the rip-up neighborhood beyond the exact conflict
pair. At iteration 2 only met1 input `a` (`__port/half_adder/1/0`) and VPWR
conflict. Input `b` (`__port/half_adder/2/0`) has a met1 boundary wire on the
adjacent y-track. The candidate rips up `a+b+VPWR`, leaves sum/carry/VGND
fixed, and tries b before a. A paired a-before-b control distinguishes the
new third-net topology from order alone. These are two bounded local moves,
not another fixed all-net permutation or continued negotiation series.

From `packages/pijl-silicon`, the fresh current-main control used:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PROBE_ITERS=2 \
PROBE_OUT=evidence/route/wake1598_51bc/baseline_stateful.jsonl \
PROBE_STATE=evidence/route/wake1598_51bc/baseline_iter2.pkl \
PIJL_NEGOTIATION_STATE=evidence/route/wake1598_51bc/baseline_iter2.pkl \
uv run --no-project --with numpy --with scipy python -u \
evidence/route/_wake1323_f9ea_probe.py
```

Result: iteration 1 **24 physical / 12 pairs / resource 0**; iteration 2
**8 physical / 4 pairs / resource 0**. Default route time **53.901783457 s**,
process elapsed **53.953320789 s**. The final four pairs are exactly a/VPWR
met1 conflicts. Preserved state SHA256:
`99d063fd27f8204923a2d8a7cca9120204db8de0cfd05d612ca3e3159058a0b4`.

The final valid candidate runner and raw ledger are
`wake1598_51bc/third_net_probe.py` and `third_net_probe_v3.jsonl`:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
uv run --no-project --with numpy --with scipy python -u \
evidence/route/wake1598_51bc/third_net_probe.py
```

| move from preserved iteration-2 state | physical | directed pairs | resource | local seconds | final gate |
|---|---:|---:|---:|---:|---|
| retained baseline | 8 | 4 | 0 | common setup 5.09 | unchanged RED a/VPWR met1 |
| b, a, VPWR (new third-net move) | 96 | 48 | 0 | 5.368670417 | FAIL a/b LI spacing |
| a, b, VPWR (paired order control) | 96 | 48 | 0 | 5.749351188 | FAIL a/b LI spacing |

Both candidate orders independently generated new a/b LI conflicts and
a/VPWR plus VPWR/VGND conflicts. Neither passed the unchanged production
`_route_once(..., final_candidates=...)` connectivity/emitted-geometry gate;
therefore no candidate routed result or candidate DRC result exists. The
third-net move is **rejected**, not carried forward as an order/search series.
The raw logs include every emitted subnet path and exact conflict list.

Two earlier runner-only records are preserved for audit: v1 used `net_order`
with a subnet and was rejected by the explicit-order contract; v2 changed the
output path but produced no algorithmic result. Neither is a candidate or an
overuse measurement. v3 uses `only_net` and the complete final candidate set.

## Regression and file integrity

`product_base.sha256` records and verifies:

- route/__init__.py `1e714976545516906ec98b45ab9dfd07f2483e372f3322b2a85cea63e463d14f`
- route/negotiate.py `05e3bc4e0a1397c16a7ceda1107ccf1482d452be4b0d2425bbcbf95cbc85801c`
- tests/test_route.py `7aad3445f39d3f09b12a8aa58736b133157cb924273d243d3bf124d7aba5c819`

`sha256sum -c evidence/route/wake1598_51bc/product_base.sha256` passed after
the experiment. Unchanged-product owned regression:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project \
--with numpy --with scipy --with pytest python -m pytest -q \
-p no:cacheprovider -m 'not slow' tests/test_route.py --tb=short
```

Result: **65 passed, 25 deselected in 22.72 s**. No currently routed design
was changed. No Magic/netgen run, parked GF180 ripple4 replay, GF180 inv_1
output-slew work, met1.2 work, PDK edit, protected artifact edit, geometry or
hash suppression, check weakening, skip, stage/parity/convergence/RV32E/score/
readiness/sign-off claim was made.
