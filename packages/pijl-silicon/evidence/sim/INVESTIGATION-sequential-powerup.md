# EVIDENCE ONLY — NOT READY: sequential power-up histories

Investigated current main/base: `004586d3e5ae99b79f9ba26cf0364abee385fe8a`.
No product behavior is changed by this record. No frozen oracle, design,
fixture, score, tolerance, or skip was edited.

## Reproduced settled-level mismatch

The own engine and independent ngspice used the same real PDK subcircuit and
ordered persistent input history. Event period is 10 ns, each input has a
1 ps finite PWL edge, and the sole sample is at +8 ns. Supply is 1.8 V;
comparison thresholds remain the existing 0.36/1.44 V. ngspice used its
ordinary operating point, with no `uic` and no user initial condition.

For both GF180 `gf180mcu_fd_sc_mcu7t5v0__dffq_1` and
`gf180mcu_fd_sc_mcu7t5v0__latq_1`, use respectively inputs `(D, CLK)` and
`(D, E)`, and events (second input last):

```
(0,0), (1,0), (1,1), (0,0), (0,1), (0,0)
```

Observed Q values at the six samples:

| cell | own engine | independent ngspice logic |
|---|---|---|
| dffq_1 | X, X, 1, 1, 0, 0 | 0, 0, 1, 1, 0, 0 |
| latq_1 | X, X, 1, 1, 0, 0 | 0, 0, 1, 1, 0, 0 |

Raw pre-capture voltages are `1.079166e-08`, `-4.795595e-06` for dffq and
`1.079166e-08`, `9.520503e-06` for latq. Independent references were valid,
with complete numeric blocks and no diagnostics. This is only a current
power-up mismatch: it is not a demonstrated product defect and must not be
repaired by choosing ngspice's operating-point value or by initializing X.
The next required measurement is source-referenced internal-node/invariant
analysis that distinguishes valid explicit-X power-up semantics from an own
engine defect.

The analogous sky130 `sky130_fd_sc_hd__dlxtp_1` history produced the same
power-up mismatch. The dfxtp comparison itself must not be reused without
normalizing candidate/reference input representations; its first run stopped
at the comparator's strict `candidate/reference inputs differ` guard.

## Reproduction

Run from `packages/pijl-silicon` on the exact base. The environment uses a
writable temporary uv environment because the supplied project venv is
read-only; `/tmp` is wiped per shell command.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
PYTHONPATH=src:oracle UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim-venv \
uv run --project ../.. --frozen --group dev python - <<'PY'
from pathlib import Path
from pijl_silicon.sim.transient import sequential_events, compare_transient_levels
from ngspice_transient import reference
family = "gf180mcu"
cell = "gf180mcu_fd_sc_mcu7t5v0__dffq_1"
inputs = ("D", "CLK")
events = [dict(zip(inputs, values)) for values in
          ((0,0), (1,0), (1,1), (0,0), (0,1), (0,0))]
candidate = sequential_events(family, cell, events, {"Q": "Q"},
    sample_offsets_s=[8e-9], event_period_s=1e-8, pdk_root="/opt/pdks")
reference_report = reference(Path("/opt/pdks"), family, cell, inputs, events,
    (("Q", "Q"),), sample_offsets_s=[8e-9], event_period_s=1e-8,
    timeout_s=180)
assert reference_report["valid"], reference_report["errors"]
comparison = compare_transient_levels(candidate, reference_report,
    low_volts=.36, high_volts=1.44)
print([row["observed"]["Q"]["value"] for row in candidate["measured"]])
print(comparison["mismatches"])
PY
```

For latq, substitute its cell name, inputs `("D", "E")`, and otherwise leave
the event values unchanged. For dlxtp, use `("D", "GATE")`.

## Current test baseline

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
PYTHONPATH=src:oracle UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim-venv \
uv run --project ../.. --frozen --group dev \
pytest -q tests/test_sim.py -m 'not slow'
# 62 passed, 61 deselected in 128.39s
```

This document is evidence only, not READY, stage completion, simulator parity,
a score, an oracle disposition, or a sign-off.
