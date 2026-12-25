# Exact-main isowell/X investigation (bounded continuation)

Baseline product: `2ffa712905686f6572960a8a65e683d1945a8423` (the exact
main requested at spawn). This is an evidence-only diagnosis; it is not a
stage, parity, convergence, score, or sign-off claim. No engine change is
included in this commit.

## Reproduction on unmodified main

Command:

```sh
cd packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim73-venv VIRTUAL_ENV= \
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
    print(f['family'], f['status'])
    for v in f.get('vectors', []):
        print(v['inputs'], v['expected'], v['observed'])
PY
```

Observed: 4 families, 1 passed, 3 failed, 7 vectors. The three named isowell
families each produce observed `X` for expected `0` and `1`. `macro_sparecell`
now passes (LO=0); the recursive-flatten correction on main therefore does not
change any of the three isowell failures. This separates the recursive flatten
issue from switch/X semantics.

## Topology-separated diagnoses

The shipped `sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice`
subcircuits differ. The two `_tap_1` variants have ordinary diode-tied feedback
nodes and definite transistor channels from each supply. The `_isowell_4`
variant additionally has channel-only `a_424_82#` and `a_505_297#` nodes; its
cross-coupled network must not be assigned the same output based merely on a
name or topology similarity.

A candidate definite-gate refresh was tested locally (not committed). It makes
both tap variants produce `0` and `1`, but a later soundness correction that
re-derived non-source gate labels caused 13 previously green non-slow tests to
fail. Those failures included bus-keeper retention, all three PDK sequential
checks, and family-matrix sequential checks. Thus the candidate is rejected,
not a ready fix. This is not evidence that unknowns should be forced definite.

The unmodified engine's tap trace also demonstrates the narrower defect: on an
A=0 hypothesis, the inverter before `a_714_58#` has a definite ground path and
its PMOS has a definite LOWLVPWR path, yet `gate_values[a_714_58#]` remains
`X` while its previous-iteration candidates remain mixed. The two opposing
previous-iteration candidates then continue to the output inverter. This is an
ordering/staleness defect, not a reason to promote conditional candidates.

For `_isowell_4`, unmodified-main direct switch traces on initial stored
assignments 0000, 0100 and 0110 produce X at `a_620_911#`, `a_714_47#` and
`a_1032_911#`, with output X. Its definite-gate refresh alone is not enough:
adding both channel-only nodes as explicit hypotheses yields some output `Z`
and/or X outcomes. That remaining result needs an independent topology/state
analysis before a correction can be called faithful. In particular, no
channel-only storage hypothesis or refresh ordering may silently discard
retained charge.

## Residual owner and preservation

Residual owner: silicon-sim switch network definite-drive propagation (first
the two tap variants), followed by a separate `_isowell_4` feedback/channel
analysis. Do not change the strict XFAIL in `test_sim.py`; it remains a valid
guard until all three families pass with no sequential/keeper regressions.
All original source/model data, tolerances, fixtures, XFAILs and protected
artifacts are preserved. Candidate experiments are not source of truth and
are intentionally omitted.

## Bounded continuation: exact definite-chain and channel-only evidence

This continuation started at exact main `13ddcc3ef869ffbb3f2648e4c02578f4cd780b29`.
The same four-family command above again produced 1 passed/3 failed families
and 7 vectors. This section is EVIDENCE-ONLY BLOCKED; no engine correction is
retained.

For `lpflow_lsbuf_lh_hl_isowell_tap_1` with A=0, the first definite-channel
traversal finds `a_505_297#=1` and `a_620_911#=0` directly from VPWRIN/A and
VGND respectively. At that same instant all PMOS devices controlled by
`a_620_911#` remain off because gate decoding uses the incoming X label.
Consequently `a_1028_32#` does not receive its definite VPWR drive, the output
NMOS controlled by it remains off, and X is only an uncertain-channel result.
For A=1 the corresponding definite starting points are `a_505_297#=0`,
`a_714_58#=0`, and (through the VPWR PMOS controlled by A=0 hypothesis only
after the preceding stage) the feedback chain still has to be evaluated in
channel-event order. The smallest tap mechanism is therefore stale gate
activation after a newly definite channel drive, not missing supply mapping.

A bounded local experiment recomputed gates solely from definite channel
paths, restarting every pass from the incoming labels and adding no
conditional candidate as a gate source. It was rejected and reverted. It did
not make either tap vector pass, and its focused four-family run regressed
`macro_sparecell` from LO=0 to LO=Z. This is a smaller independent counterexample
to that candidate: recomputation must not erase the transient/stored X labels
that later relaxation iterations legitimately retain. The rejected experiment
was not promoted to a focused or non-slow regression run and is not evidence
for a correction.

The separate `_isowell_4` topology confirms why it cannot inherit a tap-only
rule. `a_424_82#` and `a_505_297#` are channel-only nodes (they control no
transistor gate), while `a_1032_911#`, `a_714_47#`, and `a_620_911#` are the
three feedback/storage hypotheses selected by the current topology analysis.
With A=0 the first two of eight storage assignments make `a_424_82#` resolve
1 while the other six resolve Z; `a_1032_911#`, `a_714_47#`, `a_620_911#`, and
output X remain X in every assignment. With A=1, `a_424_82#` is 1 in four
assignments and Z in four, and X remains X. Adding channel-only nodes as
storage hypotheses would change the state space and charge semantics, so it
must not be inferred from the tap defect or used to manufacture a binary
output.

Residual owner: silicon-sim needs an event/channel update rule that admits
the newly definite tap drives while preserving relaxation-time storage, with
an independent `_isowell_4` channel-state treatment. All three strict RED/XFAIL
families, the passing macro_sparecell control, tolerances, fixtures, PDK data,
and protected artifacts remain unchanged.
