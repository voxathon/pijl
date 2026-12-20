# EVIDENCE-ONLY NOT READY — current-main external family-matrix pass (sim/9cdd)

## Exact source and disposition

Base main: `00eedbcd7571d23f60957181a9cf3b07ce1edd3a`. Product and tests are
byte-identical to that base: no simulator correction was justified by the
bounded oracle check, no frozen oracle/fixture/tolerance/PDK file was edited,
and no proctor sign-off exists. This is a tested evidence-only handoff, **not**
a product candidate, stage completion, parity result, benchmark result, or
sign-off. All observed RED counts remain explicit below.

## Exact commands

From `packages/pijl-silicon`, with a writable disposable uv env (`/tmp/pijl-sim-venv`):

```
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim-venv \
uv run --project ../.. --frozen --group dev python \
  -m pijl_silicon.sim.matrix_cli --pdk PDK --pdk-root /opt/pdks \
  --mode MODE --output liberty-PDK-MODE.json
```

This ran for `{gf180mcu,sky130,ihp-sg13g2} x {combinational,sequential}`.
The resulting six matrix files are retained verbatim as
`liberty-<pdk>-<mode>.json`. The default current matrix includes all eligible
parts, so the two MODE JSON files for one PDK represent the same eligible
64/154/45 families with mode-labelled checks; do not double-count them as
distinct cell coverage.

```
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim-venv \
uv run --project ../.. --frozen --group dev python \
  run_external.py liberty-PDK-MODE.json ngspice-PDK-MODE.json \
  --raw raw-PDK-MODE --workers 3
```

The independent runner is retained verbatim as `run_external.py`. It imports
the frozen existing oracle adapters `oracle/ngspice_cell_dc.py` and
`oracle/ngspice_transient.py`, and the simulator only to emit the compared
candidate observations. **Every GF180 and IHP mode completed.** Both sky130
mode parent shell commands hit the 1800 s shell ceiling and received no
in-memory finalization. Their completed stdout records
(`external-sky130-<mode>.stdout`) are inventoried verbatim with stdout only;
all 44 uninstrumented rows in each sky130 mode are explicitly labelled
`not-run`, never inferred. sky130 was not rerun.

Non-slow regression on exact source:

```
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
PYTHONDONTWRITEBYTECODE=1 UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim-venv \
uv run --project ../.. --frozen --group dev python -m pytest -q \
  -m 'not slow' tests/test_sim.py
```

Result: **67 passed, 64 deselected in 120.64 s**, exit 0; retained in
`non-slow-test_sim.txt`. Only non-slow tests were invoked.

## Exact matrix and external coverage

Counts below are independent ngspice settled-level comparisons across the six
existing matrix entries, with redundant MODE labels preserved (family/vector
totals therefore sum both modes). Vector counts include initialization vectors
for sequential cases. "Pass" means every compared settled observation matched;
each event with one or more mismatches is one failed vector. Existing
comparators and thresholds (`0.2*VDD` low / `0.8*VDD` high) were used
unchanged. DC is history-independent; sequential is persistent transient at
sample offset 8 ns and period 10 ns. There are no delay/waveform claims.

| PDK | eligible F | pass F | fail F | not-run F | eligible V | pass V | fail V | not-run V |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gf180mcu (both modes) | 128 | 90 | 32 | 6 | 1636 | 1592 | 36 | 8 |
| sky130 (both modes, completed prefix only) | 308 | 174 | 30 | 104 | 3704 | 2404 | 36 | 1264 |
| ihp-sg13g2 (both modes) | 90 | 67 | 18 | 5 | 840 | 782 | 22 | 36 |
| **total current entries, explicit partial sky130** | **526** | **331** | **80** | **115** | **6180** | **4778** | **94** | **1308** |

Per mode:

- GF180 combinational and sequential each: 64 eligible = 45 pass / 16 fail /
  3 not-run; 818 vectors = 796 pass / 18 fail / 4 not-run.
- sky130 combinational and sequential each: 154 eligible = 87 pass / 15 fail /
  52 not-run in the completed-stdout inventory (110 completed, 44 unexecuted);
  1852 vectors = 1202 pass / 18 fail / 632 not-run.
- IHP combinational: 45 eligible = 33 pass / 9 fail / 3 not-run; 420 vectors
  = 375 pass / 11 fail / 34 not-run. IHP sequential: 45 eligible = 34 pass /
  9 fail / 2 not-run; 420 vectors = 407 pass / 11 fail / 2 not-run.

The matrix JSONs preserve the cell identifiers, input/output pins, vector and
case structure, per-mode status, passed/failed/not-run counts, and recorded
reference/parser provenance/errors. For GF180/IHP the complete per-family
records and mismatch samples are retained. For sky130, the two runner timeout
kills prevented per-event in-memory records from being written; only exact
completed stdout summary lines are retained and are not upgraded to invented
detail.

### RED causes retained, not weakened

Complete GF180/IHP records and sky130 stdout show explicit power-up `X` rows
where the simulator begins with X and DC/transient settles a rail; tri-state
outputs where the simulator has `Z` and an analog operating point sits near a
rail or midrail; and failed family rows such as GF180 `icgtn`/`icgtp`, IHP
`lgcp`/`slgcp`, sky130 `dfbbn`/`dfrbp`/`dfxbp`/`dlclkp`/`ebufn`/`einvn`/`einvp`.
The external matrix verdict is therefore **not green**. A few families were
not run because the frozen oracle adapter rejected a particular real deck
(recorded verbatim in the JSON `errors`), and the unused families above are
explicitly not-run; none is silently waived.

## One-defect investigation and preservation

One focused candidate class was investigated: GF180 clock-gate `icgtn_1` and
`icgtp_1` settled-level mismatch in their initialized clock-gating history,
and the analogous IHP `lgcp_1`/`slgcp_1` rows. A bounded independent ngspice
DC/transient observation of selected internal nodes was compared with engine
node states. It did not prove one simulator-owned correction: GF180's latch
nodes and output differ in a history-dependent clock-gate sequence, and IHP's
feedback nodes differ in a related dynamic-hold sequence, while the same run
also contains analog midrail values at nodes the switch engine reports as Z.
Changing storage/retention behavior to force those rows would be a broad core
engine change with regression risk, not the bounded proved correction allowed
here. **No product code or test was changed.** The internal-node check is a
diagnostic observation only, not a fixture or acceptance test.

## IRSIM evidence inventory (existing material only; no new run)

- GF180MCU and IHP have no installed `libs.tech/irsim/*.prm` deck; this is
  **OQ-008**, not coverage and not worked around. No successful IRSIM logic
  result exists for either PDK.
- sky130 ships `sky130A_tt_nom_27.prm` but installed Debian IRSIM rejects its
  device declarations; this is **OQ-019**. Existing `tests/test_oracle.py`
  (`test_real_display_attempt_exposes_remaining_irsim_incompatibility`,
  marked slow) asserts exit 1, no explicit inverter result, `high=None`,
  `low=None`, and the device-declaration rejection with `DISPLAY=:99`.
  No replacement deck or workaround was used, and no new IRSIM/Magic/netgen
  run was launched for this evidence handoff.
- Hence stepwise IRSIM coverage across the current matrix is **zero
  independently successful real-PDK comparisons**; the absence is fully
  attributed to OQ-008 and OQ-019, with explicit not-run semantics. This is not
  a skip approval or stage claim.

## Next distinct bounded assignment

Keep product frozen. Separately choose either (a) one narrowly scoped,
oracle-proven simulator history/retention defect in a single standard-cell
family with focused regressions and fresh non-slow checks, or (b) a fresh
independent review of the existing sky130 completed-prefix evidence and
completion of only explicitly unrun sky130 families under a bounded resume
policy. Do not rerun the whole sky130 matrix, do not replace/wrap the installed
sky130 PRM, and do not claim external parity or sign-off without a proctor
written sign-off.
