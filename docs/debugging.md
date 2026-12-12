# Running, stepping and breakpoints

The editor runs the simulation all the time, one tick a frame, unless you pause it.

| key | does |
|---|---|
| **Space** | pause / run (or click **RUN** / **PAUSED** in the bar at the bottom) |
| **.** | one tick (it pauses first) |
| **Shift+.** | on to the next rising edge of the board's clocks: one clock cycle |
| **-** / **=** | slower / faster: 1, 2, 5, 10, 20, 50, 100, 200, 500 or 1000 ticks a frame, or *max* (as many as fit in about 12 ms) |

The same controls are in the cogwheel menu, under **Run**. The bar shows `RUN 1x`,
`PAUSED`, or `BREAK` when a breakpoint stopped the run.

While the run is paused, the board is frozen. Edits, and IN switches you click,
take effect on the next tick, so `.` shows you exactly what one tick does.

A tick is one gate delay, the same unit CLK periods count in, so `Shift+.` on a
board clocked by a CLK with period 32 moves 32 ticks.

## The BREAK part

`BREAK` (in the picker, under DEBUG) is a breakpoint you wire to any signal. When
the signal does what the part is set to watch for, the run stops after that tick,
the BREAK's lamp lights, and a notice says which breakpoint stopped it and why.
Label your BREAKs: the label is the name the notice uses.

Right-click it to choose what it watches for:

- **rises**: becomes 1 (for a bus: becomes non-zero)
- **falls**: becomes 0
- **changes**: any change at all
- **becomes the value...**: becomes the number in **The value** (set **width** to
  the bus's lanes first)

It fires on the change, never just for staying that way, and not for the levels it
powers on with. **On** switches it off without unwiring it. It isn't hardware:
SystemVerilog export writes a comment for it, and headless runs (`pijl run`)
don't stop for it.

## Breakpoints in a ROM's program

With the Memory mod on, click a line number in a ROM's ASM view (the memory panel)
to put a breakpoint on that line. A red dot shows it, and a second click takes it
away. The run stops when the ROM's address moves to that line's first word: for a
CPU's program ROM, just before the instruction runs. With the panel open, the line
being run is marked, so stepping with `.` or `Shift+.` walks through the program.

Breakpoints are saved with the board and are part of undo. They follow the program
when it's assembled again, but they stay on their line *numbers*: a line typed
above one moves the code, not the dot. A line that makes no words (a label, a
comment, a rule) can't have one.

## Waveforms

A `PROBE` (in the picker, under DEBUG) records the signal it's wired to: every
change, from when it was placed or the board was opened, up to the last 200,000.
**Ctrl+T** (or cogwheel → **Waveforms**) shows them all as a timing diagram along
the bottom of the board. There's one row per probe, top to bottom as they sit on
the board, named by its label and drawn in its color (right-click it → Recolor).

- A one-lane signal is a line, high or low. A bus is a band with its value (in hex)
  written in where it fits.
- X is red. Z is a yellow line through the middle.
- **Scroll** zooms around the cursor. **Drag** pans back in time, which stops
  following the run. **LIVE** follows it again.
- **Hover** for a cursor: the tick it's at, and every row's value there, in the
  names column.
- Scroll over the names to scroll through the rows when there are more than fit.
- **clear** throws away what's been recorded and starts over from now.
- **save .vcd** (or cogwheel → **Save waveforms as VCD...**) writes a Value Change
  Dump that GTKWave, Surfer and every HDL simulator open. One tick is 1 ns there.

Pausing and stepping work with it: pause with Space, then `.` one tick at a time
and watch the rows move.

Headless, `pijl run MACRO ... --vcd FILE` writes the same kind of file with every
pin of the macro, tick by tick, settling included:

```sh
pijl run counter - --vcd counter.vcd < inputs.txt
gtkwave counter.vcd
```

## For part scripts

A part's hook can stop the run itself: `part.stop("why")` (see `Part.stop` in
`pijl/sim/circuit.py`) asks whoever runs the circuit to pause after this step. The
editor shows `label: why`. BREAK (`pijl/parts/templates/debug/brk.py`) and the
ROM's line breakpoints are built this way.
