# RV32E v3 preparation — WIP / NOT READY

This is a new source-level candidate. v1 and v2 remain historical RED checkpoints
and must not be changed. No physical flow, benchmark, score, manifest promotion,
PDK variant, or PROCTOR SIGN-OFF is claimed or requested.

Changes copied from v2 and in progress: label-relative JALR fixup uses the AUIPC
instruction PC; generic halt uses EN=1/RST=reset/CLK=clock; FENCE.I is an exact
no-op and architectural next-PC is held while halted; reference image loader
accepts data `bytes` and cross-checks optional `words`.

Validation ledger (before full harness):
- Independent reference program self-check: 0 PASS / 1 NOT RUN YET.
- Generic differential: 0 PASS / 0 FAIL / not implemented yet.
- Directed ISA: 0 PASS / 0 FAIL / not implemented yet.
- Negative controls: 0 PASS / 0 FAIL / not implemented yet.

The old v2 reference run remains 0 PASS / 1 FAIL (88 events, EBREAK PC444,
x1=17, signature 0xbad00011). No new result is inferred from source edits.

## Append-only source-validation result — TESTED / EVIDENCE READY

This is readiness for independent source-validation review only, not benchmark
authorization. No physical flow, immutable v3 images, score, manifest promotion,
or PROCTOR SIGN-OFF is claimed. v1, v2 and all historical RED evidence are
unchanged.

The complete source harness passes:

- Reference: **2 PASS / 0 FAIL** (program self-check and temporary
  exclusive-create CLI image run).
- Directed: **3 PASS / 0 FAIL** (reset/halt; 40 ALU/control words; 28 aligned
  load/store cases with effective addresses, masks, byte lanes and sentinels).
- Negative: **2 PASS / 0 FAIL** (17 genuinely illegal/misaligned encodings and
  15 injected faults rejected by the actual shared differential comparisons).
- Differential: **1 PASS / 0 FAIL** (88 events, all 17 REG states per event,
  complete 32-byte memory compared after every store and at the end).

Reproduction from the repository root:

```
PYTHONPATH=src uv run --no-project --with numpy --with scipy \
  python packages/pijl-silicon/designs/rv32e/v3/validate.py
```

The repaired candidate defects were the two funct3-indexed right-shift choices
and the load/store effective-address select. The harness defects were subword
writeback using an unaligned lane base and pre-edge sampling of registered halt.
Reference expectations were not changed to match the candidate. Directed and
negative controls were strengthened after those fixes; none were weakened.
