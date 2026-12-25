# EVIDENCE ONLY — NOT READY — signed RV32E v3 mapper recheck + shared-Q cycle fix

## Scope

Signed RV32E v3 generic mapper recheck on exact current main f0a216d073, plus a
simulator-owned defect fix. No RV32E benchmark, parity, stage, convergence,
freeze or sign-off claim. Frozen oracle untouched. No parked GF180 inv_1 work.
Product/test change needs different-role ACCEPT before publication.

## Fresh mapper reproduction (prior CONST blocker retired)

Source `designs/rv32e/v3/generic.json` SHA256
`49735e8d45a121e56fa00539d45bbecd1ef06a09fee1303c24f6ffed399d7784` unchanged.
Public `map_cells.mapped(source, "gf180mcu")` on current main SUCCEEDS:

- 18431 cells / 18307 nets
- 231 CONST -> `__tiel_1`/`__tieh_1` (real macros, not spare cells)
- 0 __fanout_inserts, 0 placed tie spares

The earlier generic-CONST rejection predates the integrated mapping controls
and is retired as a live blocker.

## Reproduced simulator defect

First real event on the mapped document raised
`NetlistError: combinational cycle through mapped net __fanout/f64a4350ddc9`.
Traced: that net is a sequential Q net (`rv32e/39308` = `sdffrnq_1`) driving a
top output, a combinational hold path back to its own D, AND another register's
D. The sampling pass marked only ONE sequential cell active at a time; when a
different register's D read the shared Q net mid-resolution, `_net` re-entered
the active net and raised a spurious cycle.

Minimal control (2 sdffq + 1 inv, shared Q net): reproduced the exact error.

## Fix (src/pijl_silicon/sim/mapped.py)

- Sampling pass: mark ALL sequential cells active for the whole pass, so every
  sequential Q read returns the previously settled Q (registered state).
- `_net`: sequential-boundary guard for the apply/output phase — a net driven
  solely by sequential cells, re-entered mid-resolution, yields previous
  settled Q instead of raising.
- Genuine combinational loops (any combinational cell driver) still raise.

Regression test added: `test_mapped_shared_q_net_feeding_another_register_is_not_a_cycle`.

## Commands and results

- Owned NON-SLOW: `pytest tests/test_sim.py -m 'not slow' -q` -> 75 passed, 64
  deselected (was 74P before; +1 new test).
- gf180mcu explicit-X slow reference:
  `pytest tests/test_sim.py::test_register_file_explicit_x_reference_exact_reads_and_unchanged_v3[gf180mcu]`
  -> 1 passed (315s).
- Full signed RV32E v3 first event (`clk=0,rst=1,instruction=0x13,dmem_rdata=0`):
  converged=True in ~51s; deterministic outputs.

## Remaining RED / next

- Multi-event RV32E vector run beyond event 1 not yet exercised.
- Full slow suite across all three PDKs not re-run this wake.
- No ngspice cross-check run for this fix (structural cycle-detection fix, not
  a device/timing change).
