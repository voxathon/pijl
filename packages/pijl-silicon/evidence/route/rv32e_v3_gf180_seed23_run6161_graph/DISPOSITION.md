# Wake1486 — bounded post-rejection graph/grid initialization profile

**Disposition: EVIDENCE-ONLY NOT READY.** The one assigned 300-second experiment
expired in the unchanged supply-short rejection phase. No post-rejection
graph/grid initialization phase was reached. This is not an RV32E route,
convergence, physical acceptance, DRC/LVS/parity, benchmark, stage, score,
freeze, or sign-off claim. No `_route_once`, negotiated route, Magic, or netgen
was invoked. The separately owned GF180 half-adder and GF180 `inv_1`
`output_slew` work was not started or diagnosed.

## Exact input and command

Work resumed exact route/2018 `9bcf219d7c66a7d8486be50e50023208cde3ef0c`.
The design note was committed first as `589a1fde80` before any product attempt.
The additive profiler was committed as `d24da9de6a`. It verifies these hashes
before loading source:

* placed DEF `320d39e995f646bb7f9e71f4ec6b5567caabd876db7a5509e0bfc7caecec6bad`,
  3,079,797 bytes;
* generic `49735e8d45a121e56fa00539d45bbecd1ef06a09fee1303c24f6ffed399d7784`;
* macro `7f98a4fbc23719456ecbfdc7924f7cd713f09dc12f72bd091cb624149a868fec`;
* manifest `3191348a20578f6fa9749e7c3635060735ac658a106bf7729f5e57a0721a6c55`.

Run from `packages/pijl-silicon` with
`PYTHONDONTWRITEBYTECODE=1 PDK_ROOT=/opt/pdks PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`:

```
timeout --signal=TERM --kill-after=5s 300s uv run --no-project --with numpy --with scipy python -u evidence/route/rv32e_v3_gf180_seed23_graph_profile.py evidence/route/rv32e_v3_gf180_seed23_run6161_graph/phases.jsonl > evidence/route/rv32e_v3_gf180_seed23_run6161_graph/stdout.txt 2> evidence/route/rv32e_v3_gf180_seed23_run6161_graph/stderr.txt
```

Start `2026-12-21T00:51:17Z`, end `00:56:17Z`, exit **124**. Stderr is empty.
The profiler adds deterministic per-phase cProfile leaders, so these are
profiling-run timings and are not claimed to reproduce uninstrumented runtime.
Each row in `phases.jsonl` is flushed independently.

## Completed phases and exact timings

| phase | wall seconds | cumulative elapsed seconds |
|---|---:|---:|
| DEF read | 5.035486082953867 | 5.219509006012231 |
| layer model | 0.0014324930380098522 | 5.288223935989663 |
| macro model | 1.1668576590018347 | 6.455450628011022 |
| macro geometry before supplies | 9.071711376018357 | 15.52769331500167 |
| source access geometry (GF180 no-op) | 0.0000809860066510737 | 15.532458138011862 |
| physical pin geometry | 6.730223050981294 | 22.263165106996894 |
| explicit supplies | 11.479469334997702 | 33.74318552296609 |
| macro geometry after supplies | 7.706735061015934 | 41.59361531998729 |
| supply-short rejection | did not return; killed at 300 | no row |

Input counts are 18,431 components, 27,141 original nets, 271 pins, die
`[0,0,1413440,1403360]`, 2000 DBU/um. Before supplies, macro geometry has
89,335 pin keys, 164,715 pin rectangles, 97,210 blocker rectangles on one
layer. Physical pin geometry returns 132,973 records. Explicit supplies
returns 27,143 nets and 273 pins with 18,432 VDD and 18,432 VSS connections.

The completed physical-geometry profile is dominated by repeated syntax
accessors and rectangle transformation. For `physical_pin_geometry`, the top
leaders are 1,626,581 `tokens` calls (2.315926235 s cumulative), 132,973
`placed_box` calls (1.632998181 s), 398,919 DEF `name` calls (1.149720113 s),
and 725,042 `keyword` calls (0.892417597 s). The post-supply macro geometry
has 532,750 `_routing_rectangles` calls (6.462212991 s), 261,925 `placed_box`
calls (2.806947527 s), 1,671,359 `tokens` calls (1.944547575 s), and 964,912
`keyword` calls (1.294865554 s). These values localize costs but do not by
themselves justify a source correction.

## Bounded conclusion

The dominant remaining cost is still supply-short rejection: it consumed the
remaining approximately 258.4 seconds without returning. Therefore this run
provides **no measured post-rejection graph/grid hot function and no actionable
source-faithful correction**. In accordance with the bounded assignment, no
second experiment, replay of the stopped route/001c series, re-optimization of
run2018's `supplies.py`, or open-ended exploration was attempted. Product code
and tests are unchanged. Any future work needs a new explicit orchestrator
assignment and a genuinely new algorithmic direction; this evidence does not
recommend merely repeating this profile.

## Preserved regression result

```
uv run --no-project --with numpy --with scipy --with pytest python -m pytest -q -p no:cacheprovider -m 'not slow' tests/test_route.py
63 passed, 25 deselected in 25.07s
```

All historical route evidence and RED ledgers remain untouched. The only
changes in this continuation are additive files under `evidence/route/`.
The profiler SHA256 is
`6fc730323c118414ebff0f54124850f8cf4fe36ec5982e4b8f896d2e509c291e`.
Raw `phases.jsonl` and identical stdout have SHA256
`1eec96996a4e4a20e13eb06764e108aa8511b3631ab11da0e8a6402d66a7e8fd`;
`run.txt` is `fe7900e2242cdf4a0febe60c0159ebddc77d4bbcbc1e1fddef898a37caa2a081`.
