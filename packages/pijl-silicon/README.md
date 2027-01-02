# pijl-silicon

Pure Python + numpy silicon engine for pijl. The supported PDKs are
`gf180mcu`, `sky130`, and `ihp-sg13g2`; their installed Ciel pins are recorded
in `pdks.lock`.

Run through `pijl silicon ...` when installed with the `silicon` extra, or
`python -m pijl_silicon.cli ...` from a source checkout. Stage implementations
are landing incrementally: `score` is deliberately null-filled until a stage
has produced a real result. `score-grid` emits that null schema for every
active checked-in design and all three PDKs. `render` currently writes real
SVG from GDS or DEF; the other physical stages remain unavailable rather than
returning fabricated success. The package never writes to the PDK installation.

Run outputs, handoffs, logs, layouts, and other evidence belong under
`evidence/<area>/`, never under `src/pijl_silicon/`. The import package contains
only Python code and declared runtime package data (the DRC rule decks, the PDK
lock, and the C++ source of the router's native search). Historical evidence documents are moved byte-identically; paths recorded
inside them describe their original runs.

The JSON CLI adapters now also expose the merged `place`, `route`, `extract`,
`sim`, and `sta` backends when their inputs are implemented. They report
unsupported inputs and incomplete physical evidence honestly; in particular,
a generated file or a zero violation count is not by itself an oracle-agreement
or stage-completion claim. See `CONTRACTS.md` for the interfaces and `RUN-LOG.md`
for current, exact evidence and limitations.

For a source-checkout test run with the installed read-only PDKs:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=packages/pijl-silicon/src:src \
  uv run --no-project --with numpy --with scipy --with pytest --with pyglet \
  pytest -q -m 'not slow' packages/pijl-silicon/tests/test_cli.py \
  packages/pijl-silicon/tests/test_pdk.py
```

Tests that read installed PDK data or invoke external EDA tools carry the
`slow` marker. Never deselect a test to manufacture an unfiltered-suite result.

The detailed router's A* search has a native C++ core (`route/_maze.cpp`),
compiled with the system `g++` (or `$CXX`) the first time a route needs it and
cached under `~/.cache/pijl-silicon` (`$PIJL_NATIVE_CACHE`). It returns exactly
what the Python search returns; without a compiler the Python search runs
unchanged. `PIJL_NATIVE=0` turns it off, `PIJL_NATIVE=1` makes a failed build
an error, and `python -m pijl_silicon.route._native` builds it ahead of time.
