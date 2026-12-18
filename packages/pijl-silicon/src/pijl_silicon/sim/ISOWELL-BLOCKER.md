# sky130 isowell switch-state evidence (role/silicon-sim/0257)

Base: `e5b04201abb2968c30e129b07f73fd4dedf42a7f`.  This is an evidence-only
handoff; no product engine, tolerance, fixture, or expectation was changed.
The three real isowell families and the pre-existing macro_sparecell failure
remain RED.  The DE-hold and isowell tests remain strict XFAIL.

## Independent installed-source control

Environment: `PDK_ROOT=/opt/pdks`; sources were read only.  The installed
`sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice` subcircuit
`sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_tap_1` gives, for `A=0`, the
independent logic chain

```
a_505_297# = 1
a_620_911# = 0       (NMOS X3/X4/X7/X8 to VGND, gate a_505_297#)
a_714_58# = 1        (NMOS X9/X10/X13/X14 to VGND, gate a_620_911#)
a_1028_32# = 1       (NMOS X15 to VGND, gate a_714_58#)
X = 0                (NMOS X16/X17 to VGND, gate a_1028_32#)
```

For `A=1`, the installed chain instead has `a_505=0`, `a_620=1`,
`a_714=0`, `a_1028=0`, and `X=1`.  These values agree with the independently
shipped Liberty function `X=A` and require no clamp or manufactured internal
state.

The exact independent engine control was:

```
UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim-venv uv run --project packages/pijl-silicon \
  python - <<'PY'
from pijl_silicon.sim.libcheck import _load_part, _liberty_supplies
from pijl_silicon.sim.netlist import Netlist, flatten
from pijl_silicon.sim.engine import simulate_events
for cell in ('sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_tap_1',
             'sky130_fd_sc_hd__lpflow_lsbuf_lh_hl_isowell_tap_1'):
    _, lib, _ = _load_part('sky130', cell, '/opt/pdks')
    graph = flatten(Netlist.load('sky130', root='/opt/pdks'), cell)
    result = simulate_events(graph, [{'A': 0}, {'A': 1}],
        supplies=_liberty_supplies(lib, graph), reset=True)
    print(cell, result.samples)
    for event in result.events:
        print({n: s.value for n, s in event.nodes.items() if n.startswith('a_')})
PY
```

Before/after all three attempted source corrections, both cells produced
`[{'index': 0, 'X': 'X'}, {'index': 1, 'X': 'X'}]`.
The tap cell's internal vectors were respectively:

```
A=0: a_1028=X a_714=X a_620=X a_505=1
A=1: a_1028=X a_714=X a_620=X a_505=0
```

All events reported converged switch fixed points.  Thus convergence alone is
not evidence of correct state propagation.

## Actual blocker and rejected candidates

Raw `_propagate` instrumentation at the base engine showed, for `A=0`, that
iteration 0 published `a_505=1`; iteration 1 then had
`high[a_620]=1e6`, `low[a_620]=1e6`, `definite_high[a_620]=0`, and
`definite_low[a_620]=1e6`.  The four definite ground paths coexist with PMOS
`X12 a_620_911# VPWR a_714_58#`, whose gate is still X.  The conditional merge
therefore retains both polarities and publishes X.

The following candidates were run independently and each was reverted after
the exact controls remained X/X:

1. Remove destination endpoint terms from the definite-path cut masks.
   Non-slow result: 59 passed, 61 deselected; isowell still X/X.
2. Permit definite one-sided high/low values in the final resolved-value
   publish step.  The edit target was not present in this engine; no change
   was made.  Inspection established that values are assigned from
   `high/low`, not from a destination-X conditional assignment.
3. Suppress conditional-low merging when a definite high exists (and its
   symmetric interpretation for definite low).  Non-slow result: 59 passed,
   61 deselected; isowell still X/X.

None is a justified product correction.  In particular, simply discarding
X12's conditional high assumes `a_714=X` is PMOS-off.  That is the excluded
current-gate relaxation, not a source-faithful propagation repair.  No `a714`
clamp was used.

Fresh final non-slow command on the restored base:

```
UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim-venv uv run --project packages/pijl-silicon \
  --with pytest pytest -q packages/pijl-silicon/tests/test_sim.py -m 'not slow'
# 59 passed, 61 deselected
```

## Inherited WIP disposition

`role/silicon-sim/6f93` and `role/silicon-sim/e2ac`, both at
`5fbb258a1ef5832749d909846b5911abe55d3b40`, and
`role/silicon-sim/ebfd` at
`99be75665316c4962833d01f8f0a00208f7b4a0f` are **superseded WIP**, not READY
and not publishable.  Their `engine.py` blob is identical to the resumed
`aba8`/`0257` lineage (SHA-256
`22d7007138d1e31278f48a01e5c59f233dfe08be45521a86871c0a56b5695583`).
Their unique test changes are not integrated: `aba8` deliberately supersedes
those expectations with reviewed strict-XFAIL DE-hold/isowell evidence and
independent Liberty controls.  There is no remaining unique engine work to
merge from those WIPs, and their rejected expectations must not be restored.
# sky130 isowell definite-X correction blocker (role/silicon-sim/88c2)

Base and final product state: `26d77091c548f74cb2d0d7460a110c07764a63f5`.
This is an evidence-only increment.  No simulator engine, expectation,
tolerance, fixture, design, score, historical evidence, or oracle file changed.
The previously tested candidate edits were restored after regressions; the
product engine at this commit is byte-identical to the base.

## Exact current-main reproduction

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks PYTHONPATH=src
PYTHONDONTWRITEBYTECODE=1 UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim88-venv`, run:

```sh
uv run --no-project --with numpy --with scipy python -u - <<'PY'
from pijl_silicon.sim import matrix
r = matrix.combinational_family_matrix(
    'sky130',
    families=['lpflow_lsbuf_lh_hl_isowell_tap',
              'lpflow_lsbuf_lh_isowell',
              'lpflow_lsbuf_lh_isowell_tap', 'macro_sparecell'],
    pdk_root='/opt/pdks')
print(r['summary'])
for f in r['families']:
    print(f['family'], f['status'], f['errors'])
    for v in f.get('vectors', []):
        print(v['inputs'], v['expected'], v['observed'])
PY
```

Observed on the unmodified base: 0/4 families passed.  All three isowell
families reported `A=0 -> X=X` (expected 0) and `A=1 -> X=X` (expected 1).
`macro_sparecell` remained the distinct `model-data: PDK transistor model
invalid or devices unsupported` failure.  The 59 non-slow simulator tests
passed with 61 deselected.

## Source inspection

The installed sky130 SPICE was inspected read-only.  All 16 devices in the
examined tap variant saturate to switch attenuation 1.0.  The raw `0.79 *
INPUT_STRENGTH` candidate visible in an early trace is conductance before the
engine's strength normalization, not an independently supportable weaker
resolved drive.  A geometry-strength dominance edit is therefore unjustified.
The non-tap `_4` generated-Liberty variant contains additional feedback and
cannot be assumed equivalent to either tap topology.

## Tested and rejected candidate rules

1. Dropping only a weaker opposite conditional candidate did not recover any
   isowell family; equalized strengths still published X.  A generic equal-
   strength control remained X, but this was not a fix.
2. Treating every one-sided conditional candidate as non-contending recovered
   both tap families but caused **five regressions**: two GF180 disabled
   three-state checks and all three real reset/ambiguous-clock X checks
   (GF180, sky130, IHP).  It also made reset Q definite 0 instead of X.
3. Limiting that relaxation using feedback/Z state left both tap families X/X,
   made non-tap `A=0` incorrectly high, and regressed both GF180 disabled
   three-state checks.
4. Restoring only the independent definite polarity before conditional merge
   recovered both tap families but still regressed
   `test_liberty_three_state_and_bus_hold_interfaces` at `EN=0,I=1`, and left
   non-tap X/X.  This candidate was rejected and restored, not committed.

These experiments establish that the failure is in conditional/definite state
publication, but do not justify weakening unknown or Z semantics.  A sound
successor must track the separate definite and conditional candidates through
iterations rather than reinterpret an already merged X as a fresh opposite
path, while preserving disabled-Z and sequential unknown behavior.

## Preserved boundaries and next command

No DE=0 hold-X expectation was edited; both existing strict XFAILs remain.
No forbidden WIP (`5fbb258a`, `99be756653`) was used.  No sign-off, parity,
stage, full-matrix, or RV32E claim is made.  Macro child-model support remains
a separate RED.

After any successor product edit, rerun the matrix command above and:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim88-pytest \
uv run --no-project --with numpy --with scipy --with pytest \
python -m pytest -q -m 'not slow' tests/test_sim.py
```

Do not convert the isowell XFAIL by changing expectations.  A proposed product
correction is publishable only with generic positive/negative controls,
focused real-PDK coverage, and no regression in the non-slow suite.
