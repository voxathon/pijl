# EVIDENCE ONLY — NOT READY

Current investigation branch: `role/silicon-sim/cd08`.  Product is restored to
`main` (`6f9d914de1f44fb64ef0a374d6b35e93028adbc9`); this file records only
measurements.  No test, vector, expectation, tolerance, PDK, oracle, isowell,
parity, stage, score, or sign-off change is made.

## Exact baseline reproduction

Command, from `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks`:

```sh
uv run --project ../.. --frozen --group dev pytest -q \
  tests/test_sim.py::test_real_sky130_enabled_flipflop_preroll_really_captures_zero
```

Result: **1 xfailed, 122 deselected**.  The test is strict-X and remains red if
run with `--runxfail`: the disabled-DE powerup-low then disabled-write case
observes `Q=0`, required `Q=X`.  Main-owned files were first carried onto the
preserved d71c branch at commit `0e2f6508b4`.

## Actual event/net-state trace

The independent event ordering splits the simultaneous `DE:1->0, CLK:0->1`
request into two deltas.  For `sky130_fd_sc_hd__edfxtp_1`, powerup-low has
`CLK=0,D=0,DE=1,Q=X`, with definite `a_986_413#=1`, `a_193_47#=0`,
`a_27_47#=1`, `a_299_47#=1`, and unknown internal storage.

At the disabled-enable-low delta, two storage hypotheses are enumerated:
`a_791_264#` and `a_1591_413#`.  Their four branch output values are
`X,1,0,X`, joined to `Q=X`.  Branch net states include a genuine 1
(`a_1591_413#=0,a_1150_159#=1`), a genuine 0
(`a_1591_413#=1,a_1150_159#=0`), and X branches.  The join also makes
`a_986_413#`, `a_299_47#`, and `a_1150_159#` X.

At the following clock-high delta the engine enumerates four hypotheses,
adding `a_986_413#` and `a_1150_159#`.  Joined result remains `Q=X`.
Individual settled branches still include definite Q=0 and Q=1.  The
clock-inverter output `a_27_47#` changes 1->0 in every branch and
`a_193_47#` changes 0->1.  Applying the original simultaneous request as one
delta instead gives Q=0; that is not a proposed scheduling change, only a
control locating the failure in the split-delta state representation.

This is not a retained-X-storage or reachable-set correlation proposal.  The
question left by the trace is whether dependent internal X values produced by
a completed hypothesis join should be promoted to independent storage
hypotheses at a later delta, without changing source-faithful Q uncertainty.

## Rejected new control: weak hypotheses as weak drive seeds

A tiny product-only probe appended non-source binary nodes whose charge is at
most the existing weak-storage threshold to the ordinary pending drive queue,
at that weak charge.  The intent was to prevent them acting as full-strength
new sources while retaining their gate state.  The exact strict-X test with
`--runxfail` still failed at observed `Q=0` versus required `X`.  Detailed
net-state output showed new X contamination at `a_1077_413#` and
`a_986_413#` and no improvement in Q.  The change was fully reverted; it is
not retained in history as a candidate correction.

Two earlier text edits attempted before locating the second drive-seed loop
did not alter product and are not results.  The only executed algorithmic
probe is the weak-seed behavior described above.

## Later source-order probe — NOT RETAINED; product restored

After the weak-seed rejection, direct phase tracing showed that public `run()`
emits `CLK=1,DE=1` and then `CLK=1,DE=0` for the failing event. A direct
`DE=0,CLK=0` then `CLK=1,DE=0` control instead retains X. The installed
Liberty-derived ranks declare asynchronous controls rank 0, data/enable rank 1,
and clock rank 2, but `_order` sorts by negative rank. A one-line experimental
ascending-rank sort made the unchanged focused strict-X test pass:
**1 passed in 21.21 s**. Focused strict-X plus exact matrix-selection test:
**2 passed in 67.57 s**. Owned non-slow: **62 passed, 61 deselected in 99.79 s**.
The explicit four-family audit was also run: edfxbp, edfxtp, sedfxbp and
sedfxtp each passed 1/1 family, 4 vectors, 2 initialization vectors;
macro_sparecell passed 1/1 family and 1 vector. The GF180 register-file focused
selection timed out at 300 s and therefore is **not** a passing control.

The latest orchestrator bound disallows retaining another hypothesis. The
`event_order.py` product experiment is restored byte-identical to main; this
paragraph is evidence only and is not a READY or source-correction claim.
