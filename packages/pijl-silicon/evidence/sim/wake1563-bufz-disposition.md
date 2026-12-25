# GF180 `bufz_1`: evidence-only retained-charge disposition

Disposition: **NOT READY**. Base: `4e514cb532bea64f887743a132ab43239dc410f8`.
The exploratory product edit was restored; `src/pijl_silicon/sim/engine.py` and
`tests/test_sim.py` are byte-identical to base. No oracle, tolerance, fixture,
PDK or protected file was changed. This is not parity, convergence, stage,
freeze, score or sign-off evidence.

## Exact reproduction environment and result

`PDK_ROOT=/opt/pdks`, installed GF180 variant `gf180mcuA`, PDK hash
`354ca965b3ea7bc881dc849e27f00d1e1d7a2376`; cell source SHA256
`0e126c5e10e45e705a83acfa47f6fd2c4ef0357e99c339dec43cdc16bfb13664`.
Candidate used `pijl_silicon.sim.transient.sequential_events` and the real
flattened `gf180mcu_fd_sc_mcu7t5v0__bufz_1`. Independent analog used
`oracle/ngspice_transient.reference`, one persistent ordinary-initialization
transient run per control, finite 1 ps edges, 0.2/0.8 VDD thresholds. Strict
comparison used `compare_transient_levels`; no analog waveform was assigned to
candidate output.

Owned baseline command, from `packages/pijl-silicon`:
`OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/pijl-sim448c-venv uv run --project ../.. --frozen --group dev pytest -q -m 'not slow' tests/test_sim.py`
Result: **73 passed, 64 deselected, 184.05 s**. After restoring the rejected
experiment the same owned selection was **73 passed, 64 deselected, 180.55 s**.

## Fresh independent controls (retained raw decks/stdout)

All retained files are new under `wake1563-bufz/`. JSON retains input events,
cell/model provenance, decks, stdout SHA256, strict comparison and switch
source/strength. Observation labels were made identical before comparison;
voltages and inputs were not modified.

| control | period/offset | events | analog output samples V | mismatches |
|---|---|---|---|---|
| high | 100 ns / 80 ns | 11,01,00,01 | 1.8; 2.179477; 2.162878; 2.152582 | 3 / 16 incl. internal nodes |
| low | 100 ns / 80 ns | 10,00,01,00 | 1.079166e-08; 0.03198625; 0.02587504; 0.02594378 | 3 / 16 incl. internal nodes |
| high simultaneous | 100 ns / 80 ns | 11,00,01 | 1.8; 2.192828; 2.169254 | 2 / 12 incl. internal nodes |
| low simultaneous | 100 ns / 80 ns | 10,01,00 | 1.079166e-08; -0.2230264; -0.2129245 | 2 / 12 incl. internal nodes |
| high release/re-enable | 10 ns / 8 ns | 11,01,00,01,11,01,00 | 1.8; 2.204387; 2.199424; 2.195192; 1.800028; 2.204389; 2.199425 | 5 / 7 |
| low release/re-enable | 10 ns / 8 ns | 10,00,01,00,10,00,01 | 1.079166e-08; 0.02474772; 0.02552166; 0.02554121; 0.0007400889; 0.02577332; 0.02654613 | 5 / 7 |

Each pair is `(EN,I)`. In every disabled event the candidate output remains
`Z`; internal acyclic `Z` channel terminal is not part of the existing storage
mask. Re-enable produces the expected driven rail. These runs reproduce a
history-dependent analog floating output in both release directions and show
that `Z` output semantics do not by themselves describe analog charge.

The fresh isolated DC controls `00` and `01` each yield `Z = 0.8993122 V`,
`NEN = 1.8 V`, `NI_P = 1.8 V`, and approximately zero on `NI_N`: strict DC
2 passed / 2 failed. This is an intermediate-level observation, not a forced
binary value.

### Relation to c449's lost run

c449 reported DC `0.817145/1.650797 V` and high/low persistent release
`2.329579 -> 2.237897 V` and `-0.2912058 -> -0.2738355 V`, six samples each.
Those numbers are preserved only as its surviving handoff in the separate
`wake1563-bufz-c449-handoff.md`. Its 34 raw artifacts were lost and are not
claimed here. The fresh 100 ns/10 ns runs above do **not** reproduce those exact
voltage paths or six-sample totals. They establish the mechanism class and
both-direction controls, not numerical equivalence to the lost experiment.

## Bounded model decision

A metadata-only retained-field/output-Z experiment was run and all non-slow
tests passed, but it did not change visible behavior and did not implement a
physical charge model. It was therefore rejected and the engine restored before
this commit. Retaining prior driven strength for an acyclic channel node would
instead convert released output `Z` to a previous binary `0/1`, violating the
required explicit output-Z semantics and the ngspice intermediate voltages.
No source-faithful product correction is justified by this bounded run.

Next implementation constraint, not a new unchecked experiment: separate an
internal acyclic channel-charge state from public output logic, retain it only
across genuinely disabled topology, consume it on re-enable, and preserve Z at
the public disabled output. It must pass fresh independent high/low release,
simultaneous-disable and re-enable controls without cell-name cases, forced
prior outputs or tolerance/oracle changes.
