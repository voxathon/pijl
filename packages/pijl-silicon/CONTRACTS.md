# pijl-silicon contracts

This file is the interface contract between the stages of `pijl-silicon` (see `BRIEF.md`). It is written before implementation so I/O, geometry, layout, extraction, timing, tests and the CLI can be built independently without silently weakening each other.

## 0. Ground rules carried into every interface

- Pure Python 3.12+ and numpy. No `pyglet` import in this package. No OS-specific path assumptions; Windows is a target.
- Output must be deterministic: same design + PDK + explicit seed produces byte-identical text/JSON/DEF/SPICE/SVG. Random algorithms take an explicit integer seed.
- Repository data is readable text: JSON, DEF, SPICE, SVG, rule decks. No pickle or opaque binary blobs are stored in the repo. PDK GDS/LEF/`.lib` and oracle outputs may be read in place.
- Geometry coordinates are integers in database units (DBU), normally the PDK GDS/LEF database grid. Conversions to micrometres are done only at named boundaries. Comparisons and hashing are exact integer operations; rounding is never done implicitly.
- Geometry is stored as arrays of shapes (rectangles/polygons), layer + datatype, cell and optional properties. Do not flatten away properties or layer datatypes. Hot geometry paths use numpy vectorization, not per-point Python loops.
- A PDK is data plus hooks, never special-case code hidden in stage modules. Never write under `$PDK_ROOT`; never edit oracle tools/scripts to make a check pass.
- Stages hand off files or JSON objects with the contracts below. A later stage consumes the earlier stage's own output, not a re-export from the original design unless explicitly stated.
- `SKIPPED.md` records any skipped rule/device/check with evidence and approval by a different role; skips are reported per stage/PDK and make a stage green-with-asterisk. `scores/`, fixtures, designs and `SKIPPED.md` are append-only. Only the proctor writes `PROCTOR SIGN-OFF` in `RUN-LOG.md`.

## 1. Package and CLI boundary

Package: `packages/pijl-silicon`, import name `pijl_silicon`, console integration through `pijl silicon ...` (the root `pijl` package depends on the optional `silicon` extra). The CLI is a thin adapter: every command resolves a design/PDK, calls a library function and writes JSON (or the requested file). Exit status is `0` on success, `2` for bad arguments/unknown PDK, and `1` for an implemented command that cannot produce its result. Unavailable stages must still produce the documented null-filled result rather than a fake success.

Commands fixed by the brief:

```
pijl silicon drc     <design> --pdk P [--json]
pijl silicon place   <design> --pdk P --seed N
pijl silicon route   <placed> --pdk P [--seed N]
                     [--def routed.def] [--json route.json] [--gds routed.gds]
pijl silicon extract <gds> --pdk P [--top STRUCTURE]
                     [--spice extracted.spice] [--json extract.json]
pijl silicon render  <gds|def> --pdk P [--top STRUCTURE] --svg out.svg
pijl silicon score   <design> --pdk P [--seed N]
pijl silicon sta     <netlist.json> --pdk P [--parasitics rc.json]
                     [--clock-period-s S] [--input-slew-s S] [--output-load-f F]
                     [--clock-slew-s S] [--output sta.json]
pijl silicon sim     <cell.spice> --pdk P [--cell SUBCKT] [--inputs inputs.json]
                     [--events events.json] [--reset] [--json sim.json]
pijl silicon cells   --pdk P [--output cells.json]  # alias: cellgen
pijl silicon score-grid [manifest] [--seed N] [--output grid.json]
```

Every design command accepts `--pdk P` where `P` is one of `gf180mcu`, `sky130`, `ihp-sg13g2`. The `score` command is the canonical machine-readable summary. The RV32E gate
applies to null rows as well as populated scores. Following the recorded outside
approval, only the reviewed RV32E v3 source design is admitted; v1/v2 remain
excluded. Admission does not populate unexecuted physical-stage fields or imply
a physical-flow result.

The physical adapters do not silently change backend semantics. `place --def`
and `--json` write the placement backend's products; `place --gds` remains an
explicit error rather than inventing routes. `route_file(..., def_output=,
json_output=, gds_output=)` owns all route serialization and its report keeps
`drc.agree` and `lvs.pass` null until those checks actually run. `extract_file
(..., top=, spice_output=, json_output=)` owns SPICE/JSON serialization; the
current device/connectivity report marks wire parasitics `not_implemented` and
Magic/LVS agreement null. `sta.graph.analyze/dumps` uses SI units and rejects
unknown timing/RC nets. `sim` emits the switch-level result, preserving X/Z and
convergence diagnostics. With `--json`/`--output`, successful commands do not
also print a second JSON document to stdout; output failures return 1.

## 2. PDK interface (`pijl_silicon.pdk`)

A `Pdk` object supplies:

- `name`: canonical family name (`gf180mcu`, `sky130`, `ihp-sg13g2`).
- `variant`, `ciel_hash`, `pdk_root`: the installed pin used by this run. Values come from `packages/pijl-silicon/pdks.lock`; they are data, not a network lookup.
- `layers`: iterable of `Layer(name, gds_layer, gds_datatype, purpose, direction, pitch_um, width_um, min_spacing_um, color, stipple)`. `direction` is `horizontal`, `vertical` or `none`; display hints are deterministic CSS/SVG values. The layer catalog covers the full standard-cell GDS map, not just routing layers.
- `rules`: the pijl-silicon DRC deck in its readable own-format file(s), translated from the PDK Magic tech/DRC text. Parsing is deterministic; no executable Tcl is run by the DRC engine.
- `cell_lef_path`, `cell_gds_path`, `cell_lib_path`, `tech_lef_path`: located in the read-only PDK root. `cells()` returns LEF+GDS cell records (LEF outline/pins/obstructions; GDS shapes/properties).
- `timing_corner`: one typical `.lib` file (GF180 `tt_025C_1v80`, sky130 `tt_025C_1v80`, IHP `typ_1p20V_25C`).
- `vendor_def_paths`: the explicit, deterministic inventory of installed DEF inputs applicable to the selected variant and standard-cell library. Only `.def`/`.def.gz` files shipped under that variant's selected cell-library tree are applicable; other variants, cell families, flow outputs and engine-generated DEF are not vendor inputs. The three pinned inventories are empty (`vendor_def_files: []` in both lock copies), as verified by an exhaustive read-only search of `/opt/pdks`. Thus Stage 0 has no installed vendor-DEF round-trip cases; this is not evidence that nonexistent files were read or round-tripped. DEF semantics and second-pass byte stability remain checked on labeled synthetic/engine fixtures, and any future vendor path added to the lock is required by `Pdk.require()`.
- `oracle`: paths to the PDK Magic tech/extract files, netgen setup, ngspice model directory and IRSIM/cell SPICE data. Oracle scripts live in `pijl-silicon/oracle/`, are never overwritten and are frozen only after proctor sign-off.

`Pdk.require()` raises a clear error if a pinned file is absent. It must not create or alter files under the PDK root. A PDK not in `pdks.lock` is rejected. `pijlium` is deliberately not registered in this run; the protocol is generic so it can be added later.

## 3. Stage 0: formats, geometry and cells

### 3.1 GDS, LEF, DEF, `.lib` I/O

- Each reader returns a semantic model that retains everything needed to write equivalent data: cells/structs and references, shapes (rectangles, polygons, paths/boundaries as represented), layer/datatype, text labels, properties, names and PDK database units. LEF preserves macro outline (size/origin), pins (name, direction, use, shapes), obstructions, site and layer metadata used for placement/routing. DEF preserves design name, units, die area, rows/sites, components, pins, nets, routing shapes and vias. `.lib` preserves cell names, pins, direction, capacitance, function, ff/latch groups, timing tables, units and electrical attributes.
- Writer output is canonical text with stable ordering (cells sorted or input-order deterministic), stable number formatting and no timestamps. `write(read(x))` is stable on a second pass: `write(read(write(read(x)))) == write(read(x))` byte for byte for every GDS/LEF/DEF fixture. First read loses nothing: geometry, layers, cells, pins, properties and units of `read(x)` and `read(write(read(x)))` compare equal.
- Paths: `pijl_silicon.io.gds.read_gds(path)` / `write_gds(model, path|text)`; likewise `io.lef`, `io.def`, `io.lib`. Public helpers accept `Path` or string.

### 3.2 Geometry (`pijl_silicon.geom`)

- Shapes are integer-coordinate polygons/rectangles on a named layer (`gds_layer`, `gds_datatype`). Bounding boxes, point-in-shape, distance/spacing, grow/shrink, booleans, merge and spatial indexing are vectorized numpy operations.
- Geometry results preserve layer and datatype; no operation silently drops a property or rounds a coordinate. Overlap/enclosure/extension/area queries return shape references or coordinates suitable for DRC violations and extraction.

### 3.2a Command discovery

Bare `pijl silicon` and `pijl silicon --help` delegate to the silicon parser and
print its actual subcommands, never the root adapter's opaque `silicon_args`
placeholder. Other silicon arguments pass through unchanged; argument errors
remain exit 2 and do not print a fabricated result.

### 3.3 Cells as parts

- Generated from the typical `.lib` `function` / `ff` / `latch` groups and the LEF cell size. One part per cell family/type with a drive property (not one part per drive variant). Output is deterministic and covers every combinational and sequential cell in each PDK.
- Parts are pijl-silicon JSON/text data, not Python pickles. Generic pijl gates are not replaced; they remain cartoon/ghost parts and stage 5 flags timing paths through them.
- Pieces owned by the cell generator must be separable from I/O: the generator consumes parsed `.lib`/LEF records and emits parts; it does not duplicate the file parsers.

## 4. Stage 1: DRC

Input: a GDS (or a design cell layout) + PDK. The PDK deck is pijl-silicon's own readable rule file translated from the PDK Magic tech/DRC text (width, spacing, enclosure, extension, area, and equivalent checks needed by the deck). Output JSON has a deterministic violation set with rule id, layer(s), location/bbox and message, sorted canonically.

`pijl silicon drc <layout.gds> --pdk P [--top STRUCTURE] [--json] [--output PATH]` is the thin CLI boundary. `--json` is accepted explicitly although JSON is already the default. `--top` selects a structure; omission requires the GDS reader's unique unreferenced root. The CLI calls the PDK's translated deck, `pdk.gds_adapter.gds_polygons`, and `drc.engine.check`, retaining the engine's `format`, `version`, `deck`, `ok`, `violation_count`, `violations`, and `metrics` fields plus input/PDK/top/geometry diagnostics. JSON uses sorted keys, two-space indentation, UTF-8 and LF, with a final newline; `--output` writes the same bytes instead of stdout. Exit 0 means our checker produced a result (including a nonempty violation set), not that it agrees with Magic. Input, geometry, unresolved-selector, unsupported-rule, and output-I/O failures produce deterministic `pijl silicon: drc: ...` stderr, no success JSON, and exit 1. Argument/PDK selection errors remain exit 2. Selector resolution and unsupported geometry must never be downgraded to a clean result.

The check compares our violation set to Magic DRC on the same GDS: same rule + location set. The corpus is every standard cell (expected clean) plus deliberately broken layouts for each checked rule (each broken layout must fail exactly the targeted rule). Deliberate skips follow `SKIPPED.md` and count against score. No stage-1 DRC result is scored against an oracle script until the oracle fixtures and scripts have a `PROCTOR SIGN-OFF: oracle` entry.

## 5. Stage 2: placement

Input: a design netlist/cell list (or pijl macro export), target PDK, explicit `--seed`. PDK provides rows/sites, cell LEF outlines, routing layer tracks and placement layers. Output is a placement document (JSON and/or DEF) containing deterministic component placement, die area, rows and nets.

Validity (always required): no cell overlaps, every cell on a legal row site, all cells within the die area. Quality: HPWL and estimated congestion improve over time on the ladder without validity regressions. The optimizer is a real analytical or annealing method with a deterministic seeded run; sorting/tie-breaking must not depend on dict insertion accidents.

## 6. Stage 3: routing

Input: placed design (the stage-2 output) + PDK. Coarse global routing assigns nets to a routing grid/congestion map; detailed routing uses each PDK's routing layers, preferred directions, track pitches, vias and rip-up/reroute. Output: routed DEF/JSON + routed GDS (plus the placement it came from) with stable coordinates/via ordering.

Validity: Magic DRC clean and netgen LVS clean when netgen is available; extracted connectivity must equal the cell netlist with no opens or shorts. Score reports wirelength (µm), vias, max track utilisation, runtime. If an oracle tool is unavailable (for example netgen before it is installed), report that fact honestly; do not stub, fake or silently mark LVS pass.

## 7. Stage 4: extraction

Input: GDS + PDK. Output: SPICE netlist containing devices (type, count, sizes/W/L, connectivity) and nets, then wire R/C parasitics on routing layers. Device counts, sizes and connectivity must match Magic extraction; parasitics are compared within a stated tolerance. Extraction is written as deterministic SPICE/text and a JSON summary. `score.lvs.pass` is only true when the real LVS/connectivity check was run and passed.

## 8. Stage 5: timing (STA)

Input: design/netlist + PDK `.lib` + optionally stage-4 extracted RC. Delay is looked up from the `.lib` slew × load tables; compute input loads from fanout (pre-layout) or extracted wire RC (post-stage 4), longest path between sequential endpoints, max clock estimate, and report combinational loops explicitly instead of silently breaking them. Paths through cartoon parts are flagged as having no real delay. Before stage 4, hand-check the `.lib` table lookups on small designs. Then simulate a critical path or ring oscillator in ngspice with the typical device models and compare the measured delay/frequency with STA inside a stated tolerance. `null` is used for any value not yet computed, never zero for an unknown.

## 9. Stage 6: transistor level

Parse each cell's shipped SPICE netlist into a transistor graph (NMOS/PMOS and any other shipped devices). Simulate with an IRSIM-style switch/strength simulator; expose NMOS/PMOS as pijl parts so cells can be built from transistors in the editor. Check transistor-level simulation against `.lib` function/ff/latch truth and IRSIM. ngspice spot checks cover approximate switch-level cases (charge sharing, ratioed logic) and are documented rather than required to match. The transistor graph is the single source for the editor's later transistor view.

## 10. Score schema and records

`pijl silicon score <design> --pdk P [--seed N]` always returns this shape, with `null` wherever that stage has not produced a value:

```json
{
  "design": "<name>", "pdk": "<family>", "seed": 0,
  "cells": 41, "cartoon_parts": 0,
  "drc": {"ours": 0, "oracle": 0, "agree": true},
  "lvs": {"pass": true},
  "wirelength_um": 1234.5, "vias": 210, "max_track_util": 0.61,
  "runtime_s": {"place": 0.4, "route": 2.1, "drc": 0.9, "extract": 1.3}
}
```

- `cells` and `cartoon_parts` count the design's real cells and generic/cartoon parts when the design can be resolved; otherwise `null`.
- `drc` values are integers once DRC and an oracle comparison exist; `agree` is a boolean only when both sides ran, else `null` (evidence is recorded rather than claiming agreement). `lvs.pass` is `null` unless a real LVS check ran.
- `runtime_s` fields are seconds (`null` if that stage did not run). No timing value is fabricated.
- Score files are committed under `scores/<date>-<sha>.json`; the score grid is every ladder design × every one of the three real PDKs. Skips are reported per stage/PDK (green-with-asterisk). pijlium is not counted.

## 11. Design/test ladder handoff

Designs are pijl macros + exported cell netlists under `designs/`, append-only: inverter, nand2, half adder; ripple adders 4/8/32; mux tree and decoder; ALU; register file; RV32E (single-cycle acceptable, generic cartoon copy plus one per PDK via the cells-as-parts generator). The RV32E enters scoring/stage counting only after its reference interpreter and test programs have `PROCTOR SIGN-OFF: rv32e` in `RUN-LOG.md`. The ladder supplies netlist inputs to stages 1–6; do not delete or rewrite a wrong design in place — add a fixed version and mark the old superseded.

## 12. Concrete stage-0 PDK and DRC handoff

`pijl_silicon.pdk.load(name, root=None, lock_path=None)` returns the `Pdk` described above; `available()` lists canonical family names in stable order. The selected variant root is `$PDK_ROOT/<variant>` (a Ciel symlink); paths in `pdks.lock` are relative to that root. `root` overrides only the PDK base directory, never the recorded hashes. The default base is `PIJL_SILICON_PDK_ROOT`, then `PDK_ROOT`, then `/opt/pdks` for this development image. A missing/unreadable pin is an error, not an invitation to download or mutate it.

The stage-1 adapter is `drc.check_layers(deck, shapes)`. `deck` is the parsed, readable rule deck (the DRC module owns its schema); `shapes` is an iterable or layer-keyed mapping of integer-DBU shape records carrying at least `gds_layer`, `gds_datatype`, and rectangle/polygon coordinates. The adapter returns the canonical violation objects described in §4. Neither side converts through micrometres. GDS database units come from the file being read; PDK pitch/width fields explicitly suffixed `_um` are floating metadata, not shape coordinates.

Until the I/O and deck translators land, the CLI commands report their stage as unavailable through stderr/exit 1 where appropriate; `score` remains successful and null-filled. No command silently substitutes another PDK or an empty passing result.

## PDK layer/deck boundary

`PDK.gds_layers()` returns source-tracked core `(GDS layer, datatype)` pairs;
`PDK.deck_layers(deck)` resolves a DRC deck and rejects unmapped selectors.
GF180 names follow `gf180mcuA-GDS.tech` (raw vendor layers); its `cifout` file
covers only the 3-metal stack, so it is not used to invent M4/M5 identities.
Unknown datatypes remain `gds_<layer>_<datatype>` and must not be treated as
mask drawing. DRC coordinates are integer nm after an explicit GDS unit check.

### GDS flattening and CLI integration (current)

`io.gds.flatten_gds(source, top=None)` is the sole hierarchy traversal boundary.
It preserves raw `(layer, datatype)`, source paths/properties and AREF/SREF
placement semantics. `io.gds.convert_to_dbu(layout, Fraction(1000))` converts
that result to the DRC integer-nanometre grid without mutating the source.
`pdk.gds_adapter.gds_polygons` resolves all deck selectors first, then converts
closed Manhattan boundaries to rectangles. Geometry on a referenced layer that
is open, non-Manhattan, a path/box/text, or off-grid is an error; identities not
referenced by the deck are counted in `ignored_identities`, never aliased.

`score-grid [manifest] [--seed N] [--output path]` produces the full active
manifest-by-three-PDK grid with the canonical null score shape. It is not a
leaderboard claim and does not write `scores/`; any RV32E entry requires the
separate proctor approval. `render` accepts GDS or DEF. For DEF it resolves
cell macros only from the selected pinned PDK, applies all eight DEF
orientations and exact integer GDS-DBU placement conversion, then calls the
same headless SVG renderer as direct GDS input.
