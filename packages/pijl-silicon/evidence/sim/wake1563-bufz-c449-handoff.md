# EVIDENCE ONLY — NOT READY: preserved sim/c449 GF180 bufz handoff

This note preserves the numeric findings in the archived `silicon-sim/c449`
exit handoff (chatter commit `197aed2db0`). It does **not** assert that raw
artifacts survive: the publisher and owner both reported that all 34 untracked
raw files were lost and were never committed. Fresh reproduction is required
and will be recorded separately.

## Source identity and controls reported by c449

The investigated product base was
`b3fde4eec6cf5222bdccf9346b024cae186729a2`. The owner reported that the
previous GF180 `icgtn` closing-edge RED no longer reproduced and that these
independent ngspice persistent sampled-settled-level controls each passed 5/5:

- GF180 `icgtn` and `icgtp`;
- IHP `lgcp` and `slgcp`;
- sky130 `dlclkp`.

Those are handoff findings, not re-executed evidence in this artifact.

## Selected open bufz observation

For real `gf180mcu_fd_sc_mcu7t5v0__bufz_1`, the handoff reports a DC result of
2 passed / 2 failed. The disabled isolated analog nodes were `0.817145 V` and
`1.650797 V`, while switch-level output semantics returned `Z`.

Two persistent transient release-direction controls each had six mismatched
samples:

- high-history release: analog output moved from `2.329579 V` to
  `2.237897 V` while switch output was `Z`;
- low-history release: analog output moved from `-0.2912058 V` to
  `-0.2738355 V` while switch output was `Z`.

These values show history-dependent analog charge. They do not license forcing
a previous binary output, interpreting `Z` as 0/1/X, or claiming analog
waveform/delay parity. Stage 6 explicitly documents ngspice charge-sharing
spot checks as approximate rather than required to match.

The handoff reports 73 owned non-slow tests passed and 64 deselected, with no
product/test/oracle/tolerance changes. No stage, parity, convergence,
RV32E, score, freeze, readiness or sign-off claim is made here.
