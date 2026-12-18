# EVIDENCE ONLY — NOT READY

Baseline and product disposition: `a13289f640` (`sim: preserve weak gate
events without disabling keepers`).  No product, fixture, tolerance, PDK,
oracle, or protected-claim change is made by this evidence file.  This is not
a parity, stage, score, sign-off, or READY claim.

## Focused real-PDK control

Command (with `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`, required in this
sandbox to avoid OpenBLAS initialization hanging):

```sh
uv run python - <<'PY'
from pijl_silicon.sim import matrix
for family in ("lpflow_lsbuf_lh_hl_isowell_tap",
               "lpflow_lsbuf_lh_isowell",
               "lpflow_lsbuf_lh_isowell_tap", "macro_sparecell"):
    report = matrix.combinational_family_matrix(
        "sky130", families=[family], pdk_root="/opt/pdks")
    print(family, report["summary"])
PY
```

Result on the unchanged baseline: **3 passed families / 1 failed family,
7 vectors**.  Both isowell-tap families pass two vectors each, macro_sparecell
passes its one vector, and `lpflow_lsbuf_lh_isowell` fails both vectors.
For `sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_4`, A=0 expects X=0 but observes
X=X; A=1 expects X=1 but observes X=X.  Both events report `converged=true`.
The failing cell has 22 supported MOS devices and no unsupported devices.

Owned non-slow control on this same source baseline `a13289f640`:
**60 passed / 61 deselected**, inherited from the baseline's recorded complete
run (108.99 s).  A fresh attempt in this replacement sandbox could not be
completed before the orchestrator's stop bound; this does not change that
baseline result and is not represented as a fresh passing run.

## Causal first-vector trace (A=0)

The transistor source is the installed, read-only
`/opt/pdks/sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice`,
lines 9849--9872.  Liberty declares LOWLVPWR=1, VGND=0, VNB=0, VPB=1, VPWR=1.
The engine identifies exactly three unknown storage hypotheses:
`a_1032_911#`, `a_714_47#`, and `a_620_911#`.  Each binary hypothesis starts
with weak retained charge of **1000.0** (`0.001 * INPUT_STRENGTH`), not source
strength.  All eight hypotheses settle the internal nodes identically to
`a_505_297#=1`, `a_620_911#=0`, `a_714_47#=1`, and `a_1032_911#=1`; output X
does not agree across hypotheses and therefore joins to X.

The definite source paths in every settled branch are:

1. Primary input A=0 turns on PMOS device 9, giving the definite path
   **LOWLVPWR(1) -> device 9 -> a_505_297#=1**.
2. a_505_297#=1 turns on NMOS devices 5, 6, 14, and 16, giving
   **VGND(0) -> devices 14/16 -> a_620_911#=0**.
3. a_620_911#=0 turns on PMOS devices 4 and 12, giving
   **VPWR(1) -> device 4 -> a_714_47#=1** and
   **VPWR(1) -> device 12 -> a_1032_911#=1**.
4. a_1032_911#=1 turns off the VPWR-to-X PMOS devices and turns on the NMOS
   devices from X to `a_424_82#`.  A=0 turns off every conducting path from
   `a_424_82#` to `a_505_297#` or `a_714_47#`.  Consequently `a_424_82#` is Z
   and **there is no definite 0 or 1 source path to output X**.

The exact unresolved node is therefore **X**, joined across the weak-storage
hypotheses; its immediate floating channel partner is **a_424_82#=Z**.  The
problem is not a missing declared supply or a nonconvergence.

### Gate-event ordering and retained-hypothesis discrepancy

With weak hypotheses `(a_1032_911#, a_714_47#, a_620_911#)=(0,0,0)`, the first
whole-network propagation resolves `a_505_297#=1`, `a_620_911#=X` (temporary
contention), `a_714_47#=1`, and `a_1032_911#=1`; the second propagation uses
the newly definite a_505_297# gate event to resolve `a_620_911#=0`, after
which X becomes Z.  The branch settles X=Z.

With the only changed initial hypothesis `a_620_911#=1` (assignment bits 100),
the first propagation produces X=1 while the three feedback nodes are X; the
next whole-network propagation instead produces X=Z and the same settled
internal values.  This synchronous X=1/X=Z cycle enters the deterministic
net-order event-relaxation fallback, whose branch result is X=1.  Thus two
branches with identical final definite internal source paths disagree only at
the non-feedback output: X=Z versus X=1.  The storage join correctly preserves
that disagreement as X; it must not be hidden by choosing either branch.

## Disposition

No source-backed correction is claimed.  In particular, the weak a_620_911#=1
hypothesis and its later retirement are retained as explicit unknown history,
not promoted to a real source.  Any future correction must address causal
output handling in whole-network versus net-order event ordering generically,
then rerun this exact 7-vector matrix and the complete owned non-slow suite.
Until then the cell remains RED and this stage is **NOT READY**.

## Wake815 recovery at `dfd5bcbe3c`

The live RED reproduces on the exact recovery base. With
`UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/sim-c8d1-venv` and single-threaded
BLAS, the four-family matrix is **3 passed / 1 failed over 7 vectors**;
`lpflow_lsbuf_lh_isowell` alone remains X/X for expected 0/1. Both isowell-tap
families and macro_sparecell pass. A fresh complete owned non-slow run passed:
**60 passed / 61 deselected in 105.36 s**. This is not a stage or parity claim.

The preserved causal chain is `a13289f640` (c1a0; the sole product delta from
main, 71 added engine lines), then `9dc4d268ea` (2161; product source restored
to the main baseline), then `dfd5bcbe3c` (3e3b; evidence-only child of
`a13289f640`, product source byte-identical to c1a0). The 2161 historical
restoration is not an ancestor of the current evidence tip and does not remove
the live a13289f640 experiment.

Dead `role/silicon-sim/0125` and `role/silicon-sim/6fbe` both resolve to the
identical commit and tree `a13289f640984d1043b25da65b0e1d36fd6a75a7`
(`09d6055b33f0d556af50f076cb1afe31539c1a30`). Their diff is empty and each is
an ancestor of the other; neither has unique commits beyond inherited c1a0.
They are duplicate unreviewed WIP pointers, not independent carry-on work.
No edits were merged from either.

An independent IRSIM attempt used all 22 shipped transistor channels in source
order with the installed sky130 parameter deck and `DISPLAY=:99`. It did not
produce a simulation result: rc=1, 15 `unknown electrical parameter: (device)`
errors, then fallback to scmos100 and rejection of the PRM as a sim file. Thus
this run is an explicit oracle blocker, not behavioral confirmation. A
follow-up generic-model/default-parameter probe did not terminate within 60 s
and is likewise not evidence. The bounded recovery therefore retains explicit
X and makes no speculative product correction.

## Wake822 causal checkpoint at `541b8024ec`

A fresh reproduction on the unchanged source confirms **3 passed / 1 failed
families over 7 vectors**: only `lpflow_lsbuf_lh_isowell` fails, with
A=0/1 expecting 0/1 and observing X/X. A fresh complete owned non-slow run is
**60 passed / 61 deselected in 106.56 s**. Both measurements precede all probes
below; no probe is retained as product source.

For hypothesis assignment 4 (`a_1032_911#=0`, `a_714_47#=0`,
`a_620_911#=1`, all weak), whole-network iteration 1 resolves
`a_505_297#=1` and `X=1` while the three weak feedback gates retire to X.
Iteration 2 resolves `a_1032_911#=1`, `a_714_47#=1`, `a_620_911#=0` and
`a_424_82#=Z`, which correctly gives `X=Z`. The same-state recompute recreates
`X=1`; net-order fallback then returns that 1 while the other six branches
return Z. Joining Z and 1 is honest X, not a Liberty mismatch to weaken.

Three independent source probes were rejected by the exact seven-vector
control, which remained 3P/1F in every case: (1) saving settled retained
strength instead of `working_charge`, (2) using current working charge instead
of previous-event charge in the causal gate phase, and (3) clearing `_last`
gate labels before whole-network and net-order propagation. An isolated call
at the recorded settled state gives `X=Z` even with `_last` cleared, whereas
the complete relaxation still returns `X=1`. Thus stale gate labels alone are
not the mechanism and none of these candidates is a validated correction.
All three edits were fully reverted; product remains byte-identical to
`541b8024ec`. This remains EVIDENCE ONLY / NOT READY, with no forced output,
tolerance change, PDK edit, oracle parity or sign-off claim.

## Wake826 independent numeric DC experiment (product unchanged)

A bounded independent ngspice 44.2 DC probe loaded the installed `tt` model
library and a temporary extraction containing only the unmodified shipped
`sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_4` subcircuit (the PDK itself was not
edited). With `LOWLVPWR=VPB=VPWR=1.8 V`, `VGND=VNB=0 V`, and a 1 fF output
load, the operating points were:

| A (V) | X (V) | a_424_82# (V) | a_1032_911# (V) | a_714_47# (V) | a_620_911# (V) | a_505_297# (V) |
|---|---|---|---|---|---|---|
| 0.0 | 0.4293931 | 0.4293931 | 1.8000000 | 1.8000000 | 4.830324e-10 | 1.8000000 |
| 1.8 | 1.3858980 | 1.4027160 | 1.8000000 | 1.8000000 | 7.226889e-10 | 1.3628600 |

This agrees with the definite internal source paths above and discriminates
against a missed VPWR-to-X pull-up at A=0: X and a_424_82# sit at the same
analog voltage although the switch graph has no definite rail path to that
component. The analog result does not justify manufacturing a digital source
in the switch engine or choosing the branch-4 `X=1` artifact. No product code,
expectation, tolerance, PDK, oracle script, or protected claim is changed.

Two additional isolated gate-decoding probes were not corrections. Decoding
all gates from the current working values (no retained `_last` labels), and
letting a stronger opposite definite source path override a weak same-polarity
hypothesis, each retained **3 passed / 1 failed families over 7 vectors**;
`lpflow_lsbuf_lh_isowell` remained X/X and the other three families passed.
Both source edits were fully reverted after the probe. The installed CDL at
`cdl/sky130_fd_sc_hd.cdl:10943` also differs structurally from the SPICE input:
it has direct output pull-up/pull-down channels that the shipped SPICE lacks.
That difference is source evidence only, not permission to replace the parsed
SPICE graph with CDL behavior.

Final storage coverage and control rerun for this continuation: at each A=0
and A=1, adding no extra storage, only X, only a_424_82#, or both as weak
binary storage hypotheses all returned X at the output. The initialized
a_424_82# cases themselves converged to X rather than a definite stored bit.
Thus no output/feedback storage initialization fixes the missing definite rail
drive. Restored product controls: the four-family audit remains **3 passed /
1 failed over 7 vectors**, and `tests/test_sim.py -m 'not slow'` is **60
passed / 61 deselected in 102.68s**. Engine SHA-256 is
`ec4cf5ad49647c9cc49a98252bd09ced843e6471c259e010a00f71fc49f596e3`.

## Wake830 structural source reconciliation at `bf292ed4ca`

A minimal graph experiment isolates the source discrepancy without touching
storage, gate decoding, event ordering, strengths, X joining, tolerances, or
expectations.  In the nine shipped-SPICE instances containing `a_424_82#`,
that net is used only as a channel terminal; there is no channel to a rail.
The shipped CDL instead connects every corresponding channel to `VGND`
(`net72`), and folds the parallel output pull-down channels into `MI25` with
`m=4`.  The CDL also folds the parallel output pull-ups into `MI24` with
`m=4` and the input inverter/pull-down groups into `m=4` devices.

Replacing only those nine `a_424_82#` terminals by `VGND` in a temporary
parsed graph makes the unchanged switch engine converge to the exact Liberty
outputs **A=0 -> X=0 and A=1 -> X=1**.  The internal inverter is then
`a_505_297#=1/0` and `a_714_47#=1/0` for A=0/1.  A negative control that
instead replaces every `VGND` token by `a_424_82#` remains **X/X**.  Thus the
rail connection, not a forced output or state hypothesis, is causally
sufficient in the current engine.  No source edit has yet been retained as a
product correction.

Both shipped files contain exactly **437 subcircuits**, with identical cell
names.  For the target, SPICE has 22 instances and CDL has 10 (equivalent
parallel-device folding); the already-passing isowell-tap_4 has 22 in each,
and macro_sparecell has 7 in each.  A complete-CDL loading probe is being
checked family by family before any product correction; partial evidence is
not READY or a parity claim.

## Targeted correction at `2672f1b794`

The earlier evidence-only disposition is superseded for this cell.  The
product now retains the unique complete-device-network reconciliation proved
above: `Netlist.load("sky130")` reads both independently pinned, read-only
shipped sources, and `reconcile_subcircuit` permits an internal-net alias to
an existing supply pin only when every gate, channel, bulk, model kind and
folded geometry matches the same cell in shipped CDL.  A missing or wrong
match preserves the original circuit; multiple matches are an error.  For
this target nine `a_424_82#` channel terminals become `VGND`; device
parameters, source lines and instance identities remain unchanged.

The earlier X/X diagnosis remains correct **for the shipped SPICE graph**:
its isolated channel island has no definite rail drive.  The shipped CDL
shows the missing isolation-device connectivity.  Correcting that source
connection lets the unchanged engine find the real pull-down path; it does
not change X propagation or manufacture an expected value.

Validation at `2672f1b794`:

* exact four-family audit: **4 passed / 0 failed / 7 vectors**, including
  target A=0 -> 0 and A=1 -> 1, both isowell-tap controls and macro_sparecell;
* focused real-source and synthetic negative/X controls: **2 passed**;
* owned non-slow suite: **62 passed / 61 deselected in 122.61s**.

The synthetic corrected inverter preserves 0->1, 1->0 and X->X.  The
opposite-rail alias fails complete-network comparison.  The tap cells and
ordinary inverter return without mutation.  A wholesale complete-CDL parser
probe remains rejected: its three isowell families passed but macro_sparecell
failed hierarchy pin arity (7 connections for a 6-pin child).  The retained
correction does not replace the source wholesale and cannot encounter that
hierarchy defect.

This is a targeted product correction only.  It is not Stage-7 parity, an
external-oracle agreement claim, a skip, or a sign-off.
