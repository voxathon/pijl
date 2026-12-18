# GF180 ripple_adder_4 seed-23 negotiated acceptance — b6ed

Base: `8975233d6f167e2a6cb9bb5ae79a0cd0f452fc0a`.

The untouched production placement completed with 20 components and 29 nets in
5.735 s.  A forced negotiated route (`negotiated=True`,
`negotiated_force=True`, `negotiated_iterations=30`) was then run with the
production `negotiation_reporter`.  The command was bounded at 1200 s and timed
out before returning; the runner retained none of its streaming output.  Thus
there is no acceptance result or per-iteration count yet, and no claim that the
router completed.  Command:

```
cd packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
uv run --no-project --with numpy python - <<'PY'
import json, time
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import route
start = time.monotonic()
silicon_pdk = pdk.load("gf180mcu")
design = json.loads(Path("designs/ripple_adder_4/v2/gf180mcu.json").read_text())
placed = place(silicon_pdk, design, seed=23, iterations=0).def_document()
print("PLACED", len(placed.components), len(placed.nets),
      "elapsed", round(time.monotonic() - start, 3), flush=True)
t0 = time.monotonic()
def report(entry):
    print("ITERATION", json.dumps(entry, sort_keys=True),
          "elapsed", round(time.monotonic() - t0, 3), flush=True)
result = route(placed, silicon_pdk, seed=23, negotiated=True,
               negotiated_force=True, negotiated_iterations=30,
               negotiation_reporter=report)
print("SUCCESS", json.dumps(result.metrics, sort_keys=True),
      "elapsed", round(time.monotonic() - t0, 3), flush=True)
PY
```

No Magic, fixture, design, score, RUN-LOG, PDK, legality, or connectivity check
was changed.  Remaining work: obtain a bounded exact first-iteration/net
failure location with output retained outside the timed command, then make
only a source-faithful correction if justified; preserve the small-design
regressions.

## Bounded performance increment and final disposition

`grid.py` now indexes static obstacles by exact X intervals and memoizes only
static edge-clearance queries keyed by layer, complete candidate geometry, and
actual endpoint terminal rectangles. Path-dependent via pads remain checked on
every call. A proposed goal-directed long-track pruning was rejected and fully
reverted after it changed five existing routes; it is not in this increment.

Focused checks after the final source change:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 uv run --no-project --with numpy --with pytest python -m pytest tests/test_route.py -q -m 'not slow' --tb=short
=> 37 passed, 23 deselected in 26.94 s
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 uv run --no-project --with numpy --with pytest python -m pytest tests/test_route.py -q -k 'forced_negotiated_real_slice' --tb=short
=> 1 passed, 59 deselected in 1.39 s
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 uv run --no-project --with numpy --with pytest python -m pytest tests/test_route.py -q -k 'full_adder_seed23_complete_design_routes_after_joint_prefix' --tb=short
=> 1 passed, 59 deselected in 103.03 s
```

The same real GF180 ripple placement with
`route(... seed=23, negotiated=True, negotiated_force=True, negotiated_iterations=2,
negotiation_reporter=...)` was bounded by `timeout 150s`. It emitted iteration 1
at **29.562 s**, with **954 overuse / 477 conflict pairs / 0 history resources**,
then hit the 150-second bound before iteration 2 (exit 124). The unindexed first
iteration measured 61.152 s under `timeout 120s`, with the identical congestion
counts. No zero-overuse or completed-iteration convergence is claimed.

Final disposition: TESTED READY bounded deterministic performance increment;
ripple_adder_4 PathFinder acceptance remains BLOCKED on convergence/runtime.
Smallest next owner/action: silicon-route, profile iteration 2 history repricing
with cached placed/LEF inputs and add deterministic resource-search guidance;
do not weaken final hard replay or congestion legality. No Magic, PDK-root,
fixture, design, score, or RUN-LOG changes.
