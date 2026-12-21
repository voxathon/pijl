# f073 bounded exact two-net escape/topology design

**NOT READY; this is a pre-implementation design and baseline record.** No
route/convergence, DRC/LVS, parity, stage, score, freeze or sign-off claim.

## Exact current control

Working base and parent: main `92c7be5cf0a919ee910d6dbc205847580618442b`.
No product or test edit was made before this record. From
`packages/pijl-silicon`:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PROBE_ITERS=2 \
PROBE_OUT=/tmp/f073-current-default.jsonl \
uv run --no-project --with numpy --with scipy python -u \
  evidence/route/_wake1323_f9ea_probe.py
```

The unchanged production default returned `RouteError` (probe process rc0),
status FAIL, elapsed 22.482041871s, route 22.447536324s. Iteration 1: 24
physical overuse, 12 conflict pairs, 0 resource overuse, elapsed 16.052s.
Iteration 2: 8 physical overuse, 4 conflict pairs, 0 resource overuse,
elapsed 22.447s. Raw JSONL is preserved as
`_f073_current_default_raw.jsonl`; raw stdout/stderr are
`_f073_current_default_raw.stdout` and `.stderr`.

## Retained cause

The four final pairs are duplicate reports of one met1 geometry pair: input
`a` (internal `__port/half_adder/1/0`) centre y=10580 and `VPWR` centre
y=10880, both entering horizontally from x=0. Required centre clearance is
560 DBU but the separation is 300 DBU. This motivates opposite vertical
boundary incidence, not a relaxation of the complete-set physical gate.

## One new approach

Implement a deterministic, bounded exact two-net escape/topology solver for
the retained final-conflict net pair. It will enumerate vertical-first
boundary escapes and both inter-net orders/rip-up choices while retaining all
other geometry as hard obstacles. Candidate paths must pass the existing
complete emitted-shape validator, connectivity and via/DRC gates unchanged.
No pair suppression, special geometry allowance, source-track Cartesian
expansion, f282 residual-search replay, or parked GF180 replay is permitted.

The implementation is intended to run only after ordinary negotiated routing
when exactly two nets own the complete final conflict set. Candidate ordering
and bounds must be deterministic. A candidate is accepted only if the
unchanged full validator reports no conflicts and normal route finalization
succeeds.

## Success and regression evidence required

Success evidence is a fresh sky130 half_adder/v1 default run ending with 0
physical overuse / 0 resource overuse through the ordinary route result, not
a probe-local claim. Focused new tests must exercise vertical-first escapes,
both net orders, retained-geometry conflicts and rejection of invalid
candidates. Before handoff, run focused tests plus the complete non-slow
`tests/test_route.py` selection and compare counts with the current 65 passed
/ 25 deselected control. Any remaining failure gets exact raw ledgers and an
evidence-only NOT READY disposition. Historical evidence and tests remain
untouched.
