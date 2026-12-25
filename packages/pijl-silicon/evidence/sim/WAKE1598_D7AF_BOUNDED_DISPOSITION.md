# EVIDENCE ONLY — NOT READY — sim/d7af bounded simulator disposition

## Exact scope

Source under test: `0a532bc6a78e32b9fa6639e83ef0b5e77b1e86aa` (current main at
agent start). Product and tests were not changed. This note records only the
fresh independent control and the precise next-gap blocker. It makes no stage,
parity, convergence, physical-flow, score, readiness or sign-off claim.
Read-only PDK root: `/opt/pdks`.

The outside `PROCTOR SIGN-OFF: rv32e` in RUN-LOG.md is source-level only. The
attempt below is own-engine source-level simulation, not a physical RV32E
benchmark result.

## First apparent GF180 matrix REDs checked

The archived ICG report was not an independently reproducible engine RED:
its own `DISPOSITION.md` says that the Liberty probe generated pins `D,CLK,G`
while the external check supplied `CK,D,E`, ending in input-error/invalid. It
is therefore not a basis for changing transistor code.

A fresh real-cell control was run for GF180
`gf180mcu_fd_sc_mcu7t5v0__dffq_1`, using the installed transistor subcircuit,
ordinary ngspice operating point (no `uic`, no user IC), persistent PWL events
and the unchanged `sequential_events` / `compare_transient_levels` code:

```
cd packages/pijl-silicon
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
$XDG_CACHE_HOME/pijl-sime17c-venv/bin/python <inline sequential_events/reference script>
```

Inputs `(D,CLK)` were `(0,0),(1,0),(1,1),(0,0),(0,1),(0,0)`, period 10 ns,
sample offset 8 ns. Candidate Q values were `X,X,1,1,0,0`; ngspice Q samples
were `1.079166e-08, -4.795595e-06, 1.802338, 1.800214, 0.0002534724,
0.0001590211` V. Using explicit low/high thresholds 0.99/3.96 V gives four
level mismatches. The archived matrix's valid control has its own ordered
history and exactly one mismatch: power-up event 0 is candidate X versus
ngspice approximately 0 V. This is the brief's deliberate power-up X boundary,
not evidence that the arbitrary analog operating point should initialize the
switch engine. No product correction is warranted by that control.

## Signed RV32E v3 own-engine attempt

The immutable v3 artifact is `designs/rv32e/v3/generic.json`: 17,934 cells,
26,627 nets, including 230 CONST0 and one CONST1. A `/tmp` adapter attempted
to use the reviewed placement `_expand_constants` plus public
`map_cells.mapped`, then instantiate `MappedDesignSimulator`. No generic
Boolean evaluator was substituted for transistor instances.

Exact result: **0 own-engine events passed / 0 failed / 3 reset events not
run / 87 program-cycle events not run**. The attempt stopped before simulator
construction with:

```
AssertionError
  map_cells.py:169 in mapped
  assert len(expanded["cells"]) == len(generic["cells"]) + ...
```

The signed netlist has 17,934 generic cells and `_expand_registers` produces
18,431 cells (497 additional cells: 496 scalar REG lanes plus one reviewed
reset inverter). The assertion assumes no reset-inverter insertion. In a
separate attempt, the public mapper also failed closed earlier at
`rv32e/10: unsupported logical kind 'CONST'`; this is why the temporary
constant adapter was needed. These are exact mapping/precondition blockers,
not transistor-simulation failures and not a pass. They remain unmodified;
no protected designs/tools or placement source was edited.
