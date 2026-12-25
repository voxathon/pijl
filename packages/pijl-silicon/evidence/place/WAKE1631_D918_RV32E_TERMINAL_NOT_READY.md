# Wake1631 place/d918 — EVIDENCE-ONLY NOT READY

## Scope and immutable inputs

Bounded investigation of the signed DEF terminal conflict reported by
route/c4df. No product, signed source/design, route, oracle, fixture, score,
SKIPPED.md or RUN-LOG.md change is retained. This is not a placement, routing,
stage, parity, benchmark or sign-off claim.

Worktree base: `ad2e34696e8069b9cbdf85ddda29516bfeb4835f`, which contains the
requested main `7f32e190f2` placement product unchanged. The signed source is
`designs/rv32e/v3/generic.json`, SHA256
`49735e8d4b151b3642c742129310f1a2c8b2b7937175974e49118aa548f399d7784`.

## Exact public-path reproduction

From `packages/pijl-silicon`, using the cached Python environment already used
for PDK tests (equivalent to `uv run --no-project --with numpy --with scipy
python`):

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 \
OMP_NUM_THREADS=1 PYTHONPATH=src \
"$XDG_CACHE_HOME/pub-e17c-venv/bin/python" reproduce.py
```

`reproduce.py` is included beside this note. It imports the public
`pijl_silicon.place.place`, calls
`place(load("gf180mcu"), source, seed=23, iterations=0)`, parses the returned
DEF with `pijl_silicon.io.def.parse`, builds terminal owners in router order,
and applies the router's fail-closed first-conflict predicate. It writes no
PDK or signed-source data.

Baseline result (`reproduction.json`):

* 18,431 cells, 27,141 nets, 271 top-level pins;
* **3,117** terminal owners with multiple net memberships;
* exact `('rv32e/445[0]', 'Q')` owners:
  `__place_q_feedback/rv32e/445[0]`, `__port/rv32e/50035/0`,
  `__port/rv32e/50214/0`, `__split/rv32e/446/0`;
* exact `('rv32e/445[0]', 'D')` owners:
  `__place_q_feedback/rv32e/445[0]`, `__split/rv32e/49219/0`;
* first router-order error: `terminal ('rv32e/445[0]', 'Q') belongs to nets
  __place_q_feedback/rv32e/445[0] and __port/rv32e/50035/0`;
* measured public-place/parse/check elapsed time 34.160315349 s (timing is
  informational, not a benchmark).

The installed GF180 Liberty/LEF mapping uses `sdffq` with physical `D`, `Q`
and scan-mux `SI`; `_expand_registers` maps logical `q` to `Q`, logical `d` to
physical `D`, and adds a new Q-to-D feedback net while leaving the original Q
fanout nets intact. The exact Q conflict is therefore genuinely caused by
placement expansion, not by DEF parsing or route.

## Why no narrow product correction is retained

An uncommitted, reverted prototype did all of the following without dropping
connections: retained one canonical feedback net per scan-mux bit, unioned its
D/Q source nets, changed external logical `d` loads to `scan_d` (`SI`), allowed
same-Q self-loop drivers without duplication, rejected genuinely additional
feedback drivers, and added a `_nets` physical-terminal uniqueness check.
It produced one exact `rv32e/445[0]` feedback component containing Q, D, both
source top-level output pins and every combinational fanout load. However, the
expanded signed source still had **2,092** distinct multi-net logical
terminals. The general physical check consequently rejected placement instead
of emitting invalid DEF.

This is not a count of repeated connections within one net. Example directly
in the immutable signed source: combinational cell `rv32e/48875`, kind `OR`,
pin `out`, independently drives both:

* `__port/rv32e/50070/0`, whose top load is `next_pc[0]`; and
* `__split/rv32e/49219/0`, whose load is `rv32e/445`, lane 0, pin `d`.

Other residual components reach register-enable mux inputs, so completing the
repair requires general source electrical-component/net normalization beyond
placement's narrow Q-feedback expansion. A source-faithful fix cannot drop the
top-level output, functional D/enable connection, or merely rename one of two
physically shared terminals. Changing the signed RV32E source and broad
upstream normalization are outside this bounded placement task.

The attempted broader product edit was restored byte-identically. No focused
regression is retained because the task requires evidence-only disposition
when broader engine work is needed. The signed source remains at the SHA256
above and `$PDK_ROOT` was read-only.

## Next actionable owner

Placement and silicon-designs must jointly define one reusable electrical-net
normalization contract for multi-net terminal components (including REG Q/D,
scan SI, enable muxes and top pins), then add positive exact-445 and negative
additional-driver controls before route retries. Do not reinterpret this note
as route readiness or permission to skip terminal uniqueness.
