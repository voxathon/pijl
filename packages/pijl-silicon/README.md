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
