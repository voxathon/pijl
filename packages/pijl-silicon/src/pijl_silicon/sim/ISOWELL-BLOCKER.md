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
