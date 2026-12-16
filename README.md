# pijl

A vibe-coded visual logic circuit editor and simulator. Place gates, draw wires, and
package circuits into reusable macros.

## Performance
See [BENCH.md](BENCH.md). More benchmarks coming.

## Making macros from a selection
Select some parts and press **Ctrl+G** (or right-click -> *Make macro from
selection...*), type a name, and they become a new macro in the library, with one
of it placed where they were and wired up as they were. Every net cut at the
edge of the selection becomes a pin: an output where something inside drives it,
an input otherwise, ordered top to bottom by where the wires come from. Pins take
the label of a labeled IN / OUT on their net, or of a labeled part driving it.
**Ctrl+Shift+G** (or right-click a macro -> *Explode into parts*) does the
reverse: the macro's parts come back out, wired straight through. Each is one
undo step (undoing a Make macro leaves the new macro in the library). See
`src/pijl/extract.py`.

## Macro collapsing
With **Macro collapsing** on (gear menu in the editor, the launcher's settings, or
`pijl prefs engine.collapse=macros`), every placed macro that is purely combinational
-- no feedback, no state, no clock, at most 6 inputs -- runs as one lookup table built
from its gates, instead of tick by tick through them. Collapsed macros are drawn teal
and counted in the status bar. They give the same settled outputs, X and Z included,
but they answer in one step, so **timing and glitches differ by design**: use it for
speed, turn it off to watch signals ripple through. A collapsed macro has no live
insides to look at; latches, flip-flops and counters always run their gates. Off by
default.

## SystemVerilog
`pijl export-sv` and the editor (gear menu, a macro's right-click menu, and a live
preview on Ctrl+E) write a board as structural SystemVerilog. See
[docs/sv-export.md](docs/sv-export.md).

## Running, breakpoints and waveforms
Space pauses and resumes the simulation, `.` steps one tick, Shift+`.` steps one
clock cycle, and `-` / `=` set how many ticks run a frame. A `BREAK` part wired to
any signal pauses the run when the signal rises, falls, changes or reaches a value.
A ROM's program can have breakpoints on its lines. `PROBE` parts record signals
for a waveform panel (Ctrl+T) with zoom, pan and a cursor. They save as VCD for
GTKWave, and `pijl run --vcd` writes one headless. See
[docs/debugging.md](docs/debugging.md).

## Memory and assembly
The bundled Memory mod adds `ROM`, `RAM`, dual-port `DPRAM`, multi-port `REGFILE` and `PLA` (an espresso-table decoder) parts, which also export to SystemVerilog. Their words are saved in the
board, and a memory panel watches them live. A ROM's program can be written in
assembly for an instruction set you define in the source (customasm-style rules).
It assembles as you type, and the line being run is marked. `pijl asm` does the
same from the command line. See [docs/memory.md](docs/memory.md).

## Headless
Macros run without the editor too: from Python, the command line, or as a
co-process over a pipe. See [HEADLESS.md](HEADLESS.md).

## Modding support

Modding support is extremely extensive, every aspect of pijl is moddable. See [MODDING.md](MODDING.md).

## Install

```bash
uv tool install pijl
```

or with pip:

```bash
pip install pijl
```

## Run

```bash
pijl
```

This opens the launcher: start the editor on the last project, pick, rename or
make projects, change the settings, or run a macro headless. `pijl gui` skips
the launcher and goes straight to the editor; `pijl --tui` shows the launcher in
the terminal instead of a window; `pijl prefs` shows the settings, and
`pijl prefs ui.scale=1.5` changes one.

On Windows, `pijl-gui` launches without a console window.

Projects are saved under `%APPDATA%\pijl` on Windows (set `PIJL_DATA` to use a
different location).

## Development

```bash
uv sync
uv run pytest
uv run pijl
```

## License

MIT
