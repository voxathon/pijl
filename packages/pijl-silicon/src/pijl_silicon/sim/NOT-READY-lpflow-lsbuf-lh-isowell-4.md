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
