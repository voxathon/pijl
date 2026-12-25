# EVIDENCE ONLY — NOT READY: GF180 latq DC versus persistent history

Investigated exact base: `d5175315ab9fd014617bd14a6f7af7a6c5f8e0ca`.
This document records a rejected causal repair target. It does not claim stage,
parity, freeze, benchmark, or sign-off status, and it changes no engine, event,
source, netlist, PDK, oracle, fixture, expectation, tolerance, or test.

## Selection and already-resolved historical failure

The requested historical sky130 `macro_sparecell` unsupported-model failure no
longer reproduces on the base. The existing
`test_family_matrix_combinational_recursively_flattens_generated_part` passed.
An explicit run of `combinational_family_matrix` produced 154/154 passing
families, 1744/1744 passing vectors, zero unsupported devices, zero skipped
families, zero skips, and one error: the required `deliberate_bad_module`.
In particular, `sky130_fd_sc_hd__macro_sparecell` has 40 transistors, two
resistors, `unsupported_devices=[]`, and its `LO` vector is `0` as expected.

The complete fresh combinational matrices were also green before selecting any
repair target:

| PDK | families passed | vectors passed | unsupported devices | skipped families | skips |
| --- | ---: | ---: | ---: | ---: | ---: |
| sky130 | 154/154 | 1744/1744 | 0 | 0 | 0 |
| gf180mcu | 64/64 | 752/752 | 0 | 0 | 0 |
| ihp-sg13g2 | 45/45 | 378/378 | 0 | 0 | 0 |

Each matrix separately retains its required deliberate malformed-module error;
that negative control is not counted as a family failure.

Exactly one other preserved simulator-owned RED was selected: the existing
`test_real_gf180_latq_independent_ngspice_dc_comparison` for
`gf180mcu_fd_sc_mcu7t5v0__latq_1`. This is not the prohibited disabled-DE
strict-X investigation and is not the published sky130 level-shifter
correction. The test passed while preserving the diagnostic disposition
`mismatch_count=4`, `all_levels_match=False`.

The existing test requires `PYTHONPATH=src:oracle` when run from
`packages/pijl-silicon`. The command was:

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
PYTHONPATH=src:oracle UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim-venv \
uv run --project ../.. --frozen --group dev pytest -q \
  tests/test_sim.py::test_real_gf180_latq_preserves_sequential_dc_diagnostic \
  tests/test_sim.py::test_real_gf180_latq_independent_ngspice_dc_comparison
# 2 passed in 0.80s
```

The real SPICE source is read-only under Ciel hash
`354ca965b3ea7bc881dc849e27f00d1e1d7a2376`, in
`gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0/spice/gf180mcu_fd_sc_mcu7t5v0.spice`.
Its flattened graph has 16 MOS devices, no capacitors, no resistors, and no
unsupported devices. The Liberty `latch(IQ1,IQN1)` model has `enable: "E"` and
`data_in: "(!D)"`.

## Independent DC disposition before any edit

Fresh independent DC observations for ordered `(D,E)` vectors `(0,0), (1,0),
(0,1), (1,1)` give:

| row | switch Q | ngspice Q (V) | switch net5 | ngspice net5 (V) |
| ---: | --- | ---: | --- | ---: |
| 0 | X | 1.079166e-8 | X | 1.800000 |
| 1 | X | 9.520503e-6 | X | 1.800000 |
| 2 | 0 | 3.597094e-4 | 1 | 1.799165 |
| 3 | 1 | 1.800000 | 0 | -8.719049e-9 |

All four switch rows converge. The four reported mismatches are two independent
closed-hold X states observed at Q and at its complement net5; they are not four
independent wrong Boolean values. Rows 2 and 3 agree with the analog levels.

## New persistent-history controls

The controls used only the unchanged public `sequential_events` candidate and
independent `ngspice_transient.compare`, with an event period of 10 ns and one
sample at 8 ns. Both 1.8 V rails and real transistor models were loaded by the
unmodified oracle. X inputs were absent from these specific controls.

### Capture zero, close, capture one, close

Input sequence:

```text
(D,E) = (0,0), (0,1), (1,0), (1,1), (1,0)
switch Q = X, 0, 0, 1, 1
ngspice Q volts = 1.079166e-8, 0.0004108485, -5.571632e-5,
                  1.799229, 1.800129
analog levels = 0, 0, 0, 1, 1
```

All four samples after power-up agree. The sole mismatch is the initial X versus
ngspice's selected low analog power-up equilibrium. The full comparison has 5
samples, one mismatch, and no other mismatch. This directly demonstrates that
transparent capture and closed-hold retain the correct state in the existing
switch engine.

### Capture one, close, capture zero, close

Input sequence:

```text
(D,E) = (1,1), (0,0), (0,1), (1,0)
switch Q = 1, 1, 0, 0
ngspice Q volts = 1.8, 1.800289, -0.006068437, 4.044405e-5
```

The independent comparison reports 4 samples, 0 mismatches, and
`all_levels_match=True`.

### Close from power-up without an enabling event

Input sequence:

```text
(D,E) = (0,0), (1,0), (1,1), (1,0)
switch Q = X, X, 1, 1
ngspice Q volts = 1.079166e-8, 9.520503e-6, 1.799165, 1.800129
```

The two initial closed-hold X observations are intentional strict-X behavior;
both post-capture levels agree. A second independent sequence produced the same
analog voltages, providing a determinism control.

## Disposition

There is no source-faithful causal correction to retain for the selected RED.
The apparent defect is comparing independent DC power-up equilibria of a
feedback latch with a simulator that deliberately retains explicit unknown
state until an enabling event determines it. Initializing a fresh latch to 0/1,
seeded from ngspice or inferred from D while E=0, would invent memory state and
violate the brief's strict-X power-up semantics. The independent transient
controls demonstrate that the existing engine correctly captures and holds
once a real event determines the latch.

The preserved four-mismatch DC diagnostic remains an explicit comparison
disposition, not a new test failure and not a claim of ngspice logical parity.
No tolerance or expectation was changed to make it agree.

Focused existing controls on the unchanged base passed: unknown/unconverged,
uncertain pass-gate, disabled-output, all enabled real latch and flip-flop
families, GF180 latq sequential DC diagnostic, and sky130 family-matrix source
flattening: 8 passed, 108 deselected in 0.91s. The owned non-slow suite also
passed before this evidence-only file was added: 62 passed, 61 deselected in
116.03s.

This is EVIDENCE-ONLY NOT READY, with no retained source change. The byte-level
product/test identity against the base is the required final handoff check.
