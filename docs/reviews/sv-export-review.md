# Review: SystemVerilog export (`pijl export-sv`)

Reviewer: role/reviewer/171f. Target: main @11a24e2 (exporter merged from
role/sv-exporter/2f06 @3efdad3). Read-only audit; full findings also posted to #sv.

**Verdict on the merged code: BLOCKERS: 6.** Four of the six are dead-on-arrival
compile errors or silently wrong netlists for documented features; the other two are
real semantic divergences from `pijl run`.

## Repro preamble

Every finding below was reproduced with this setup (build once per shell: /tmp is wiped
per command):

```sh
Q=$XDG_CACHE_HOME/pijl-venv/bin/python
IV="$XDG_CACHE_HOME/iv/usr/bin/iverilog -B $XDG_CACHE_HOME/iv/usr/lib/x86_64-linux-gnu/ivl -g2012"
PIJL_DATA=/tmp/w/data PYTHONPATH=src $Q -m pijl export-sv -p /tmp/w/data/projects/probe <m> -o /tmp/w/<m>.sv
$IV -o /tmp/w/<m>.sim /tmp/w/<m>.sv
PIJL_DATA=/tmp/w/data PYTHONPATH=src $Q -m pijl run -p /tmp/w/data/projects/probe <m> --noise 0 -
```

## Blockers (most severe first)

### B1 — nested macro with a bus port: invalid SV
`src/pijl/export_sv.py:409-425` connects wide sub-macro pins with bit-selects on the
port name: `bus u2 (.d[0](n1), .d[1](n2), .q[0](n3), .q[1](n4));` ->
`buswrap.sv:33: error: Syntax error in instance port expression(s).` (exit 3).
Every nested bus design fails to compile.

### B2 — sub-macro CLK port never connected, never exported
`export_sv.py:409-425` connects only `_sub_ports(sub)` = (ins, outs); the emitter also
demands a clk input port that the parent does not have. Macro `clkmod` (CLK + OUT q)
inside `clkwrap` exports as `clkmod u1 (.q(n1));` with a `clkwrap` that has no clock
port. iverilog accepts it (z), so the netlist is silently wrong. pijl runs a real
oscillator there.

### B3 — unsupported part emits `assign 1'bz = 1'bx;`
`export_sv.py:394-400`, `:426-430`: `expr()` is `1'bz` for any net no supported part
drives, and the x-tie writes it as an lvalue ->
`unsup.sv:16: error: Syntax error in left side of continuous assignment.` (exit 2).
docs/sv-export.md promises "a comment, and its outputs tied to `1'bx`".

### B4 — BUF is not a plain wire (Z input)
`export_sv.py:349-353` (`"BUF": lambda a: a`). pijl's BUF is `a & 1` and the engine
reads a Z gate input as X (`src/pijl/logic.py:11-12`). Measured (IN a -> BUF -> OUT q,
a=0,1): SV `q=z q=z`, pijl `q=X q=X`. docs/sv-export.md's claim that a wire "matches
pijl's `a & 1`" is wrong. Fix: `assign out = a & 1'b1;`.

### B5 — inline PULLUP/PULLDOWN semantics not modelled
`export_sv.py:385-390` gives `in` and `out` two different nets and drives `out`
*strongly*, but pijl's Pull has `joins = (("in","out"),)` (`weak`): one net through the
part, driven weakly. Measured (IN a -> PULLUP -> OUT q, a=0,1): SV `q=1 q=1`, pijl
`q=0 q=1`. The documented "strength is lost" understates it: the upstream signal is
disconnected and the downstream net forced.

### B6 — a pin label that collides with a net name
Nets are a flat `n{n}` counter (`export_sv.py:337`) disjoint from port names
(`:300-310`). A switch labelled `n1` gives `wire n1;` next to `input logic n1` ->
`collide.sv:13: error: 'n1' has already been declared in this scope.` pijl runs it.

## Major

### M7 — the acceptance suite cannot see B1-B6
`role/sv-verifier/9ccf` (tests/sv/{harness,differential,fixtures,testbench,toolchain,names}.py)
ran against main: `6 passed in 6.51s`. The comparison itself is sound and not
self-fulfilling (pijl line stream vs iverilog testbench, strict text compare, X/Z
loosened only for the loop fixture, names hardcoded from the contract in
`tests/sv/names.py` rather than imported from the exporter). But every fixture is built
from IN/OUT/NAND and `macro:` instances only — no bus pin, no CLK part, no
TRI/BUF/OR/XOR/NOT/PULL, no unsupported part, no bus-typed nested macro. Suggested
fixtures: nested bus macro, TRI enabled/disabled/fight (TRI is correct: `en ? a : 1'bz`
matches `where()`), BUF with an undriven input, inline PULLUP, a part script with no
known eval, a pin labelled `n1`.

## Non-blocking

- Scope is clean: `git diff --name-status 480af69 main` = A .github/workflows/tests.yml,
  A docs/sv-export.md, M src/pijl/cli.py, A src/pijl/export_sv.py; cli.py's diff is only
  COMMANDS, the dispatch branch and the subparser.
- pytest on main: `1 failed, 523 passed` — only the pre-existing
  `tests/test_launcher.py::test_rename_refusals`.
- ruff: main@480af69 already has 99 errors under this ruff, so "clean" was never the
  baseline; export_sv.py adds 11 (real ones: F841 unused `where` at `:358`, RUF034
  `0 if bus_in else 0` at `:250`).
- docs/sv-export.md "Order" paragraph says "inputs ... then outputs" and then correctly
  says clocks come between; the code emits ins, clocks, outs (`export_sv.py:334-341`).
  Only the first sentence is wrong.
- Port naming was derived independently from a hand-built ugly macro and matched the
  pinned contract (`d_bus`, `wire_`, `in1`, `q`, `q_2`), and matched `tests/sv/names.py`.
