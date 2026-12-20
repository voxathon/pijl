# Investigation: mapped register-file unknown write-enable loses X (WIP)

Base: exact `main` `e497a1f4d1999447d8dfb26961af83f1ff41d087`, clean worktree at
start of investigation. `PDK_ROOT=/opt/pdks`; no PDK or frozen artifact changed.

## Reproduction and controls

From `packages/pijl-silicon`, using `PYTHONDONTWRITEBYTECODE=1` and
`uv run --no-project --with numpy --with pytest`:

* `PYTHONPATH=src python -m pytest tests/test_sim.py -m 'not slow' -q --tb=short`
  -> **66 passed, 62 deselected in 135.29s**.
* `PYTHONPATH=src:oracle python -m pytest tests/test_sim.py -q --tb=short`
  -> **1 failed, 127 passed in 1667.40s**.
* `PYTHONPATH=src:oracle python -m pytest -q --tb=long tests/test_sim.py::test_gf180_register_file_mixed_scalar_stimulus_exact_event_checks`
  -> **1 failed in 102.44s**.

The live failure is independent of the archived macro_sparecell/isowell work and
of the resolved disabled-DE ordering failure. The current full run reaches the
real GF180 v3 mapped register file and observes:

```
initial write 1 x 0xff:    CLK=0 -> XXXXXXXX; CLK=1 -> 11111111
subsequent WE=X, WD=0x00:  CLK=0 -> 11111111; CLK=1 -> 11111111  [WRONG]
required WE=X result:       CLK=0 -> 11111111; CLK=1 -> XXXXXXXX
```

The post-edge result must be exact X: WE=0 holds `0xff`, while WE=1 writes
`0x00`; no bit has a common value. X is not a wildcard. Do not weaken this
expectation.

Additional source-level control on exact main:

```
tests/test_sim.py::test_real_sky130_enabled_flipflop_preroll_really_captures_zero
PYTHONPATH=src:oracle ... -q --runxfail
-> 1 passed in 24.32s
```

## Current localization / unresolved questions

The packed/scalar precedence itself is not the immediate loss: `MappedDesignSimulator.step`
expands packed defaults and then reapplies scalar lanes, so `we[0]="X"` reaches
its mapped net. `step` enumerates a bounded set of X inputs only when the top
clock is low; on the active `CLK=1` event it calls `_step_resolved` directly.
The enabled flip-flops are real `gf180mcu_fd_sc_mcu7t5v0__sdffq_1` instances.
At this failing active edge the first eight unselected-word FF inputs were
observed as `D=X, SE=0, CLK=1`, with `Q=X`; all events report convergence.
The selected word nevertheless retains Q=1 instead of joining hold-1/write-0.

Next controls must distinguish (a) decoded unknown-enable/data propagation into
the selected FF, (b) single real SDFF unknown-select behavior at an active edge,
and (c) hierarchical state publication/caching. Any product correction needs a
focused exact-X regression plus known-enable and disabled-enable negative
controls, the full non-slow suite, and independent different-role ACCEPT before
merge. This file is evidence only, not READY, a stage claim, or sign-off.

## Final bounded disposition — EVIDENCE-ONLY NOT READY

No product correction is committed. The branch's only owned delta is this
investigation document. The existing failing test and its exact-X expectation
are unchanged.

The failure was reduced to the real `gf180mcu_fd_sc_mcu7t5v0__sdffq_1` engine,
without the register-file wrapper or architectural reference:

```
CLK0 SE1 SI1 -> QX
CLK1 SE1 SI1 -> Q1   # known state established
CLK0 SEX SI0 -> Q1
CLK1 SEX SI0 -> Q1   # incorrect consensus; binary branches are Q1 / Q0
```

Separate fresh engines on the final two events give `SE0 -> Q1` and
`SE1 -> Q0`; a known `SE1 SI0` write to zero also works. Liberty's
`next_state=((D&(!SE))|(SE&SI))`, with this mapped cell's `D=Q`, therefore
requires Q1 at SE0 and Q0 at SE1, so X at SE=X. The mapped control sees
`D=1, SE=X, SI=0` and is not losing X while expanding a packed event.

At the failing real-cell event, the engine's `_has_sequential_feedback()` is
false, so primary-X enumeration runs. The single SI->SE delta reports a
branch-independent Q1, but subsequent CLK0/CLK1 steps retain spurious resolved
state from that X enumeration and Q1 at the final edge. Merely removing the
feedback exclusion or raising storage enumeration from 8 to 16 did not fix the
mapped regression and caused unrelated slow-test failures; both experiments
were reverted. This rules out those superficial changes as a safe correction.

Required follow-up: fix the engine's primary-X state join/commit semantics for
this real FF, with focused binary-branch and repeated-X regressions, then rerun
the complete unfiltered simulator suite. Do not weaken X, change the fixture,
raise a convergence bound as a behavior fix, or claim Stage 6 acceptance.

## sim/2f1b continuation — correlation and join evidence (2026-12-20)

Branch `role/silicon-sim/2f1b`, inherited evidence tip
`33a0447634`. Reproduced the focused mapped register-file test on this exact
branch: **1 failed in 95.86s**, same `expected XXXXXXXX, observed 11111111`.
`PDK_ROOT=/opt/pdks`; no PDK/frozen file changed.

Source-level controls against real `gf180mcu_fd_sc_mcu7t5v0__sdffq_1`
(`SwitchSimulator` + Liberty event order) show:

* After known `CLK0/CLK1 SE=1 SI=1`, state is `Q=1 net5=0 net10=1`.
* `CLK0 D=1 SE=X SI=0` has binary branches `Q=1 net5=0 net10=1` and
  `Q=1 net5=1 net10=0`; the joined state is `Q=1 net5=X net10=X`.
* From that joined state, `CLK1 SE=0 -> Q=1` and `CLK1 SE=1 -> Q=0`, both
  converged. This is the required exact Liberty result and confirms the
  primary-X join is a valid state (the same pair of master-latch nodes).
* `_has_sequential_feedback()` is false at the X event (primary-X
  enumeration runs). `_feedback & _is_storage_hypothesis` identifies
  `cki net5 net10 net0 net1`, but at the CLK1 event `net5/net10` are X and
  *not* enumerated (uncertain_storage is empty at CLK0 in the reduced case;
  the mapped CLK1 trace has `unc=['net5','net10']` only after the extra
  mapped SI delta). The engine therefore returns Q=1 from the arbitrary
  fixed point, losing the correlation between SE and the stored pair.

The root loss is not simply "more storage nodes": it is that primary-X
enumeration is not performed once the joined state contains X storage
(`uncertain_storage` path short-circuits primary enumeration), and the joined
state has no correlation metadata. A safe correction must enumerate primary-X
*and* unknown storage jointly (or retain the primary-X hypothesis through
subsequent events), never resolve by fixed-point preference. This is the
remaining product change; no product edit has been made yet.
