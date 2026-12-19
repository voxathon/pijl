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
