# Current-main isowell disposition — no live RED

**Exact source under test:** `780e14046e6131e34a9e22d103cf43acf486f596`
(`main` at task start).  **Result: EVIDENCE ONLY; no product change.**  The
historical real-sky130 `lpflow_lsbuf_lh_isowell` X/X result is no longer live.
This is not a stage, IRSIM, parity, score, or sign-off claim.  No expectation,
fixture, PDK, oracle, Magic output, tolerance, or RUN-LOG entry was changed.

## Exact four-family / seven-vector reproduction

From `packages/pijl-silicon`, using
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src`,
`UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/sim-cf3e-venv`,
`OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`, and
`uv run --no-project --with numpy --with scipy python -u`, this unmodified
matrix invocation was run:

```python
from pijl_silicon.sim import matrix
r = matrix.combinational_family_matrix(
    "sky130",
    families=["lpflow_lsbuf_lh_hl_isowell_tap",
              "lpflow_lsbuf_lh_isowell",
              "lpflow_lsbuf_lh_isowell_tap", "macro_sparecell"],
    pdk_root="/opt/pdks")
print(r["summary"])
for f in r["families"]:
    print(f["family"], f["status"], f["errors"])
    for v in f.get("vectors", []):
        print(v["inputs"], v["expected"], v["observed"])
```

Observed on the exact source above:

```text
{'families': 4, 'passed_families': 4, 'failed_families': 0,
 'vectors': 7, 'initialization_vectors': 0, 'skipped': 0}
lpflow_lsbuf_lh_hl_isowell_tap  A=0 -> X=0 (expected 0)
lpflow_lsbuf_lh_hl_isowell_tap  A=1 -> X=1 (expected 1)
lpflow_lsbuf_lh_isowell         A=0 -> X=0 (expected 0)
lpflow_lsbuf_lh_isowell         A=1 -> X=1 (expected 1)
lpflow_lsbuf_lh_isowell_tap     A=0 -> X=0 (expected 0)
lpflow_lsbuf_lh_isowell_tap     A=1 -> X=1 (expected 1)
macro_sparecell                 {}   -> LO=0 (expected 0)
```

All seven primary-output comparisons passed.  The sparecell report also
contains its normal explicit-X unused internal pins; these are not failures
and were not normalized away.

## Why the old output/event-order diagnosis is not the current cause

The existing `sim/source.py` and `sim/netlist.py` already perform the targeted
reconciliation recorded at historical commit `2672f1b794`.  On this exact
source, an independent read of the two installed, read-only shipped sources
found:

* SPICE: `/opt/pdks/sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice`
* CDL: `/opt/pdks/sky130A/libs.ref/sky130_fd_sc_hd/cdl/sky130_fd_sc_hd.cdl`
* cell: `sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_4`
* raw complete-network equivalence: false
* unique accepted alias: `a_424_82# -> VGND`
* changed device connections: 9
* complete-network equivalence after that alias: true
* instance name, model, parameters, and source-line changes: none

Thus the previously missing definite rail connection is already supplied from
the independently shipped CDL under the complete-device-network check.  The
old branch-4 X=1/X=Z event-order artifact need not and must not be hidden by a
new output rule.  No event-order, channel-strength, or expectation edit is
justified by this reproduction.

## Focused and regression controls

All commands used the same environment and ran from `packages/pijl-silicon`.
Test commands added `--with pytest` and `-p no:cacheprovider`.

1. Real-source reconciliation, synthetic X preservation/bad-alias rejection,
   and real power-down controls (`-k` selecting those tests plus sparecell):
   **3 passed, 128 deselected, 4.04 s**.
2. Marked-slow real-sky130 three-isowell-family control and deterministic
   sparecell control: **1 passed, 130 deselected, 13.43 s**.  The single test
   contains both controls; the separate matrix above prints all seven vectors.
3. Marked-slow register-file own-engine and independent explicit-X reference
   controls (`register_file_own_engine_preserves_unknown_state_and_stays_bounded`
   and `register_file_explicit_x_reference_exact_reads_and_unchanged_v3`):
   **6 passed, 125 deselected, 1136.48 s**.  This is two parametrized tests on
   each of gf180mcu, sky130, and ihp-sg13g2.  Their retained power-up-X/RED
   dispositions are controls, not claims of whole-register-file parity.
4. Complete owned non-slow suite:
   `python -m pytest -p no:cacheprovider tests/test_sim.py -m 'not slow' -q --tb=short -ra`
   produced **67 passed, 64 deselected in 116.51 s**.

No engine correction was made because the assigned RED cannot be reproduced.
The preserved evidence in `evidence/sim/RESOLVED-lpflow-lsbuf-lh-isowell-4.md`
already names the targeted source correction that supersedes its earlier
blocked dispositions.  This note only records fresh exact-main confirmation.
