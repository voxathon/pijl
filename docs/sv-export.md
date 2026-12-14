# SystemVerilog export (`pijl export-sv`)

```bash
pijl export-sv "d latch" -o latch.sv          # one module per macro, top last
pijl export-sv "dl top"                        # no -o: the SV goes to stdout
pijl export-sv "d latch" --top-only            # only the top module (for peeking)
pijl -p myproj export-sv "d latch" -o latch.sv # the usual -p/--data/--engine/--safe
```

From the editor: **⚙ → Export SystemVerilog...** exports the open board, and the
right-click menu of a macro (in the parts list, or one placed on the board) has
**Export SystemVerilog...** and **Copy SystemVerilog**. The dialog shows what's in
the file (modules, assigns, the top module) and warns, in red, about parts it has no
SystemVerilog for. A bare name is written to the project's `exports/` folder; type a
full path to put it anywhere. Like the command, it exports what's saved, so unsaved
changes are saved (or discarded) first.

**Ctrl+E** (or ⚙ → SystemVerilog preview) opens a live preview along the right
edge: the board on screen as SystemVerilog, unsaved changes included, redone a
moment after each edit. Selecting a part highlights the lines it became; clicking
a line selects the part it came from.

The export is **purely structural**: every part becomes a zero-delay continuous
`assign`, a placed macro becomes an instance of its own module, and nothing has a
`#delay` or an `always` block. It is a picture of the netlist pijl's
engine already runs, transcribed to SystemVerilog, not a synthesis-ready design.

The first line of the file is exactly

```
// pijl export-sv top=<module_name>
```

so a harness can find the top module without guessing (a fallback: it is the
last `module` in the file). The comment block under it lists the macro -> module
mapping. Modules come dependency first; the macro named on the command line is
the **top** and its module is emitted **last**. Sub-macros are only emitted when
the top uses them.

## Part -> SystemVerilog

| pijl part | SystemVerilog |
|---|---|
| `IN` (top or any module) | the module's `input logic` port |
| `OUT` | the module's `output logic` port |
| `AND` | `assign out = a & b;` |
| `NAND` | `assign out = ~(a & b);` |
| `OR` | `assign out = a \| b;` |
| `XOR` | `assign out = a ^ b;` |
| `NOT` | `assign out = ~a;` |
| `BUF` | `assign out = a & 1'b1;` (pijl's BUF is `a & 1`, and an undriven input reads X, so the `& 1'b1` is what keeps `x`/`z` out of a plain wire) |
| `TRI` | `assign out = en ? a : 1'bz;` (an unknown `en` gives X in both) |
| `PULLUP` | `pullup (net);` — `in` and `out` are **one net** (pijl's `joins`), weakly driven |
| `PULLDOWN` | `pulldown (net);` — ditto; `priority` is lost, see below |
| `CONST` | `assign out = 8'h5a;` (its value cut to its width; -1 is all ones) |
| `CLK` | the module's one `input logic clk` port (see the clock caveat) |
| `SPLIT` | nothing: its bus and fan lanes are the same nets, wired straight through |
| a wire / junction / branch | nothing: the joined pins share one net name |
| a macro (`macro:<id>`) | `<submodule> u<uid> (.pin(net), ...);`, a multi-lane pin as one vector `.d({w2, w1})` (lane 0 last) |
| a part type with an `sv(props, ins, outs, name)` method (the Memory mod's `ROM`, `RAM`, `DPRAM`, `REGFILE`, the Junk Drawer's parts, `CONST`; see `pijl/parts/contract.py`) | **whatever it writes**: each pin is handed over as one vector expression (`{msb, ..., lsb}`), with a name of its own for declarations; memories become `logic` arrays with an `initial` block and an `always_ff` on their `clk` pin (docs/memory.md) |
| anything else (`7SEG`, `HEX`, `BAR`, a part script the exporter doesn't know) | **nothing but a comment**, `// unmapped part <kind> u<uid>: no driver, its output nets read z`: the part gets no driver, so its output nets are undriven and read `z` (see the unsupported-part limit) |

A `SPLIT` narrows a wide pin to narrower *pins*, which an `assign` cannot express
(a part instance is fine, but every SPLIT model needs a model to instantiate).
So the exporter treats each lane as its own net and names them: a bus pin `d`
(2 lanes) becomes ports `d` with lane 0 on net `d[0]`; a SPLIT's fan pins on lanes
`0-3` of a 4-lane bus carry nets `d[0..3]`, and a fan of one lane is the plain
net `d[k]`. (A whole vector moved between two bus pins, e.g. `IN` width 4 driving an
`ADD`-like wide pin, is the one place this is still a plain `assign` of a vector.)

All of it is `assign`, so it is four-state and zero-delay: `x` (unknown, a fight,
an undriven input a gate reads) and `z` (undriven) flow exactly as pijl's engine
flows them. Every net a part drives is declared as a `wire` (implicitly 1 bit).

`1'z` is never an lvalue. A part the exporter cannot map gets no driver at all, so it
emits only a comment: the net it *would* drive is declared and left undriven (nothing is
assigned to it), and a port that reads it is emitted as a plain read of that net —
`wire w2;` plus `assign q = w2;`, which reads `z`. The literal spelling
`assign <port> = 1'bz;` appears only when there is no named net to read, i.e. when the
port's driver is a pin no wire was named for (a bare `IN -> OUT` macro, measured). There
is no `1'bx` tie either way.

## Ports, names and lanes

- **Which pins are ports**: a macro's ports are the `IN` / `OUT` parts of its own
  body — a top-level switch or LED is a port, and so is the `IN`/`OUT` inside a
  sub-macro (that is what makes it an instance with pins).
- **Order**: the macro's input pins top to bottom (as `MacroType.ins` reports
  them), then `clk` if the module needs a clock, then its output pins top to
  bottom. Directions are `input logic` / `output logic`.
- **Widths**: a one-lane pin is a scalar (`input logic d`); an n-lane pin is
  `input logic [n-1:0] d` with **lane 0 = bit 0** (pijl's lanes count up from 0,
  and the command line prints a bus most significant lane first).
- **Port names**: the sanitized pin label. An empty (or numeric) label falls back
  to the numbered pin name, `in1`, `in2`, ... for inputs and `out1`, `out2`, ...
  for outputs, numbered per side in pin order. A collision gets `_2`, `_3`, ....
- **Module names**: the macro's title (its id if it has no title), lowercased,
  every character outside `[A-Za-z0-9_]` turned into `_`, runs of `_` collapsed;
  `m_` is prefixed if it doesn't start with a letter; a reserved SystemVerilog
  word gets a trailing `_`; collisions get `_2`, `_3`, .... The same input always
  gives the same names: macros are visited dependency first, then by id.
- **Net names**: `w1`, `w2`, ... in a fixed order (parts by uid, pins top to
  bottom, lane by lane), so two exports of one circuit are identical. Nets and
  ports share **one namespace**: a generated net that would collide with a port
  name (a pin labelled `w1`) is deduped to `w1_2` instead of redeclaring it.
- An unconnected output, or a port nothing drives, simply has no driver: it is
  `z` in both pijl and the export (`1'bz` where it is read, nothing where it is
  written).

## The clock caveat

A `CLK` part is pijl's own oscillator: it counts engine **ticks**, and one tick is
one gate delay, not a time. Every `CLK` part in a pijl circuit reads the *same*
circuit tick, so all clocks are in phase with each other. SystemVerilog has no
such axis, so:

- every module that contains `CLK` parts **directly or in a descendant** exposes
  exactly **one** `input logic clk` port, and its own `CLK` parts are driven from
  it (`assign wN = clk;`);
- an instance of such a sub-macro gets `.clk(clk)` — the parent's own clock — so
  one port at the top drives the whole hierarchy, like pijl's one tick;
- a per-part `period` is not structural and is lost: the export has one clock.

Whatever drives the design has to toggle that `clk`. A testbench reproduces a pijl
run only when it drives the same vector sequence the pijl side was given; the
exporter never invents a `#period`, and an exported module is not self-clocking.

## What the export cannot keep (limits)

- **Combinational loops stay loops.** Feedback is exported as written: an
  inverter ring becomes an `assign` ring. Real hardware and Icarus will oscillate
  (or, with zero delays, sit at one state), and in pijl it never settles either
  (the engine gives up after its tick limit). No loop is broken, no register is
  inferred. A latch made of cross-coupled NANDs is such a loop, and the difference
  is real: pijl takes one tick per gate, so it needs a few ticks to reach a
  stable state after an input changes, while Icarus reaches it in delta cycles
  within the same instant. Compare the two only at quiescence (pijl settled, SV
  after `#1`).
- **Power-on state.** pijl's outputs start at `x` (or, with `--noise`, at random
  values for a few ticks); Icarus starts every `wire` at `x`. A symmetric latch
  may settle one way in pijl (noise) and stay `x` in Icarus. Drive a deterministic
  sequence, or accept the `x`.
- **Pull priority is lost (the model itself is kept).** pijl's `PULLUP`/`PULLDOWN`
  sit inline: `in` and `out` are *one* net through the part (`joins`), and the part
  drives that net weakly (`weak`), so any strong driver wins and the part only
  supplies the value when the net would otherwise be `z`. The export reproduces
  exactly that: one shared net plus `pullup (net);` / `pulldown (net);`, whose
  weak strength loses to any strong driver in SV too. What is *not* modelled is
  pijl's `priority` setting between competing weak drivers (SV has one weak
  level) and pijl's rule that two equally-priority pulls disagreeing give `X`
  (SV resolves two weak `0`/`1` drivers to `x` as well, but priority-based
  arbitration is gone). A pull net that is also a module **output port** keeps
  the usual `output logic` declaration (Icarus accepts a primitive driving a
  `logic` output; strictly the LRM only allows a net there, so a stricter tool
  would want `output wire`).
- **A fight is `x` in both, but not by the same mechanism.** pijl resolves a net
  as the OR of its drivers (two drivers disagreeing -> `x`); the export relies on
  SV's own resolution, which also gives `x` for `0`/`1` overlap — unless strengths
  differ (above).
- **Unsupported parts have no driver, so they read `z`, not `x`.** A part the
  exporter cannot map (a display: `7SEG`, `HEX`, `BAR`; a part script with an `eval`
  the exporter can't express; a `macro:<id>` whose module is not in the export) is
  written as a single comment, `// unmapped part <kind> u<uid>: no driver, its output
  nets read z`, and nothing else. The exporter has no model for it, so the net its
  output would drive is **undriven**: it is declared (`wire w2;`), no `assign` targets
  it, and a module output port that reads it is emitted as a plain read of that net
  (`assign q = w2;`), which is `z`. The literal `1'bz` only shows up when the port has
  no named net to read (a bare `IN -> OUT` macro: `assign q = 1'bz;`); both spellings
  read `z`. There is **no x-tie** and no placeholder driver of any kind.
  The honest consequence: `pijl run` *does* execute such a part (a project-local part
  script runs its own `eval` in pijl's engine), while the export cannot, so the two
  traces **do differ** for a circuit that uses one — measured for such a fixture: pijl
  reads the part's passthrough (`q=0`, `q=1`) while the export reads `q=z` for both
  vectors (`tests/sv/regressions.py`, `unsupported_case`, which asserts exactly that
  divergence rather than an equality). That is a documented limit, not silent breakage,
  and it is why that test cannot be a plain differential case. The export never changes
  the part, the save file or the engine.
- **Buses are vectors and nothing more.** SPLIT's lane groups, wires of different
  widths and lane indices are all flattened into plain nets; SV sees `[n-1:0]`
  ports and per-lane wires. Two widths wired together is a save-file error in
  pijl anyway.
- **X propagation through a gate is pessimistic in one place**: pijl reads an
  undriven (`z`) net as `x` at a gate input, and so does Icarus. `BUF` is exported
  as `a & 1'b1` precisely so an undriven input gives `x` (a plain `assign out = a`
  would give `z`).
- **No timing, no initial values, no `initial` blocks.** One tick of pijl is one
  gate delay; the export has no delay at all. Anything that depended on a tick
  count (a clock's period, the noise settling) is gone: drive it from outside.

See also `HEADLESS.md` for `pijl run`'s own stream contract, which is what a
differential test drives on the pijl side.
