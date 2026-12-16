# Register-file unknown-state reference (append-only addition)

## Root cause

The original `RegisterFileModel` in `tools/build_ladder.py` is the reference for
the generic register-file artifact. Its documented architectural initial state
is zero. The transistor simulator deliberately does not use that shortcut:
flip-flop state starts as `X`, as required by the stage-6 checks. Therefore the
old comparison asked an uninitialized transistor word to equal zero. It did not
establish a defect in the written words.

This addition does **not** edit the original model, stimulus, macro, generic
netlist, mapped netlists, manifest, or the existing bounded-red regression.
It supplies the separate initial-state contract needed by a transistor power-up
comparison.

## Corrected reference contract

`tools/check_register_file_unknown.py` defines
`pijl-silicon-register-file-unknown-state-reference-v1`:

- all 128 state bits start as the explicit string `"X"`;
- a rising edge with `we=1` replaces all eight bits of word `wa` with the exact
  bits of `wd` (little-endian lanes); no other word changes;
- `rd0` and `rd1` asynchronously read words `ra0` and `ra1` before that edge;
- every scalar output is compared by exact string equality. In particular,
  expected `X` matches only observed `X`, never `0` or `1`;
- every low/high simulator event must converge.

The reference is intentionally independent of transistor internals. It does not
inject reset, initialize simulator storage, weaken the old comparison, or treat
unknown as a wildcard. Its self-test checks little-endian writes, preservation
of unknown words, and four failing comparison controls: expected binary versus
observed `X`, and expected `X` versus either observed binary value.

## Bounded evidence

On main `04822a1a0a50c89cbb75fe8dee1c5a0463c58b94`, the unchanged focused
stimulus `register_file_vectors(2)` wrote addresses `{0, 1, 12, 15}`. For each
of `gf180mcu`, `sky130`, and `ihp-sg13g2`, the new reference produced:

- 160 scalar read observations over 20 converged events;
- expected and observed value histograms `{0: 28, 1: 52, X: 80}`;
- zero exact-value mismatches.

The 80 unknown read bits per PDK are the bits still expected to be unknown
under this stimulus. The report records the 24 read observations that selected
never-written addresses; other unknown observations can occur before a word's
first write. This distinction avoids claiming that every `X` observation is a
read of an address that remains unwritten at the end of the sequence.

`v3/unknown_state_read_report.json` is the captured report and includes the
SHA-256 of each unchanged mapped design. This is a bounded read/reference
check only. It is not IRSIM agreement, whole-design proof, parity, stage
completion, a score, a skip, a fixture freeze, or a proctor sign-off.

## Reproduce

From the repository root:

```sh
python packages/pijl-silicon/designs/tools/check_register_file_unknown.py --self-test
cd packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy \
  python designs/tools/check_register_file_unknown.py \
  --output /tmp/register_file_unknown.json
cmp /tmp/register_file_unknown.json designs/register_file/v3/unknown_state_read_report.json
```

A mismatch or nonconvergence makes the command exit 1 and retains the detailed
per-cycle/port/lane/address evidence in the JSON report.
