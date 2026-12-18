# Register-file architectural-X disposition (append-only)

## Disposition

A source-faithful correction of the **comparison contract** exists. No design
netlist, stimulus, macro, fixture, manifest entry, or simulator source change
is needed on the designs side. The correction is to use the already committed
independent explicit-X architectural reference for transistor power-up
comparisons, rather than the deliberately zero-initialized generic model.

This document is evidence and an implementation handoff only. It does not
accept, skip, score, freeze, or declare stage/parity completion for anything.

## Existing contract and reproduced evidence

The immutable generic v1 contract uses
`designs/tools/build_ladder.py:RegisterFileModel`. Its 16 words start at zero;
that remains valid for the generic pijl architectural validation recorded in
`manifest.json`. It is not a transistor power-up model and must not initialize
physical storage.

The separate contract in `UNKNOWN-STATE-REFERENCE.md` and
`tools/check_register_file_unknown.py` is
`pijl-silicon-register-file-unknown-state-reference-v1`:

- all 16 x 8 state bits start as explicit `"X"`;
- at `clk=0`, `rd0` and `rd1` asynchronously read words `ra0` and `ra1` before
  the pending edge;
- at the following rising edge, `we=1` replaces exactly word `wa` with the
  little-endian bits of `wd`; every other word is retained;
- every scalar output uses exact string equality: `X` matches only `X`, never
  `0`, `1`, or `Z`, and a binary expected value never matches observed `X`;
- both low and high events must converge; no reset or transistor initial state
  is injected.

On base `7b5043046b433c495d4359ed27b0379b3e997655`, the self-test passed,
including all four X/binary disagreement controls. Running the unchanged
reference over the unchanged `register_file_vectors(2)` stimulus reproduced
`v1/unknown_state_read_report.json` byte for byte. For each of gf180mcu,
sky130, and ihp-sg13g2: 20/20 events converged, 160 read bits were observed,
there were zero exact mismatches, and expected/observed histograms were both
`{0: 28, 1: 52, X: 80}`. Thus this bounded comparison does not hide X: 80 X
bits per PDK remain expected and observed. It is not a whole-design or IRSIM
proof.

Reproduction used:

```sh
python packages/pijl-silicon/designs/tools/check_register_file_unknown.py --self-test
cd packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
  uv run --no-project --with numpy \
  python designs/tools/check_register_file_unknown.py \
  --output /tmp/register_file_unknown_9fa6.json
cmp /tmp/register_file_unknown_9fa6.json \
  designs/register_file/v1/unknown_state_read_report.json
```

## Exact handoff to silicon-sim

The existing test
`test_register_file_own_engine_preserves_unknown_state_and_stays_bounded`
compares only `register_file_vectors(2)[:2]` with `RegisterFileModel` and
therefore intentionally records 32 observations and 24 mismatches. Those 24
cycle-0 X mismatches are the incompatible initial-state contracts reported by
sim/5eec, not evidence of a written-word failure. Keep that test unchanged as
historical/diagnostic coverage; do not invert its RED assertions or relabel it
as acceptance.

For the transistor acceptance-oriented read comparison, silicon-sim should use
the existing tested path, not create another architectural implementation:

1. Import `check_register_file_unknown` from `designs/tools`.
2. Call `self_test()` and require all four negative controls to fail comparison
   in their specified direction.
3. For each family call `run_family(family, random_count=2)`, which uses the
   unchanged v3 mapped artifact and the complete ten-cycle stimulus above.
4. Require convergence at all 20 events, 160 exact observations, no mismatches,
   the captured value histograms, unchanged artifact SHA-256, and equality with
   the corresponding entry in the immutable captured report.
5. Preserve the separate 24-X architectural diagnostic and every other
   existing simulator RED. The zero-mismatch explicit-X result is bounded read
   evidence only.

The exact-X test
`test_register_file_explicit_x_reference_exact_reads_and_unchanged_v3` already
implements steps 1–4. No sim files were edited by this disposition and no new
sim run of that pytest was needed: the designs-side runner directly reproduced
all three per-family reports on the base above.

## Non-actions

Do not zero-initialize transistor flip-flops, inject reset, suppress X/Z,
ignore pre-write reads, skip never-written addresses, compare only after real
writes, shorten the stimulus further, or treat X as a wildcard. Do not modify
or replace any existing design/report/fixture. Future additions belong in new
versioned files. No RV32E, oracle, score, RUN-LOG, stage, parity, freeze, or
sign-off work is included.
