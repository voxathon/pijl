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
