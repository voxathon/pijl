# pijl-silicon — swarm brief

pijl goes down to silicon. The editor gets a **gate view ↔ silicon view** switch,
DRC errors show up as pijl-style markers, and clicking one jumps to the net and
gates that caused it. Everything runs in pure Python on Windows, macOS and
Linux. No OpenROAD, no KLayout, no Linux-only tool is ever needed on the
user's machine.

This brief covers the **engine** (`pijl-silicon`). The editor-side UI (silicon
view, markers, cross-probing) is built separately and is **out of scope** here,
but everything below is designed so that UI is only a viewer of what the CLI
produces.

---

## 0. Ground rules

- **Pure Python + numpy.** No pyglet import anywhere in `pijl-silicon`. Must
  run on Windows. Vectorize geometry in numpy from the start; no per-point
  Python loops on hot paths.
- **License: MIT.** You may read and port from **Magic** (BSD-style) and use
  PDK data (Apache-2.0). Do **not** copy code from **KLayout** (GPL) or any
  GPL tool. Running GPL tools as separate programs is fine.
- **Never edit `$PDK_ROOT`, the oracle tools, or the oracle scripts to make a
  check pass.** `$PDK_ROOT` is mounted read-only. A failing oracle is a bug in
  pijl-silicon (or a documented exception — see §8).
- **Mostly unattended.** No human is watching this run. An outside **proctor**
  checks in about once an hour and signs off the two gates in §8 (the oracle
  fixtures and the RV32E reference); everything else rests on the guardrails in
  §8. When unsure, choose the option that keeps the checks honest.
- **Deterministic.** Same design + same PDK + same seed → byte-identical
  output. Any randomness takes an explicit seed.
- **Everything is a CLI command with JSON output.** If it can't be done from
  the CLI, it doesn't exist.
- **Text formats that diff well.** Placement/routing as JSON or DEF, rule decks
  as readable text. No pickles, no opaque blobs in the repo.

## 1. Layout

One repo (`voxathon/pijl`), uv workspace:

```
pijl/
├─ src/pijl/                     editor + sim (existing)
│  └─ bundled/silicon/           editor mod: views, markers   (not this brief)
├─ packages/pijl-silicon/        THIS BRIEF
│  ├─ src/pijl_silicon/
│  │  ├─ geom/                   polygons, booleans, grow/shrink, spatial index
│  │  ├─ io/                     GDS, LEF, DEF, .lib readers/writers
│  │  ├─ pdk/                    PDK interface + loaders
│  │  ├─ drc/
│  │  ├─ place/
│  │  ├─ route/
│  │  ├─ extract/
│  │  └─ score.py
│  ├─ pdks/pijlium/              the toy PDK (DEFERRED, see §2; don't build it now)
│  ├─ designs/                   the test ladder (§5)
│  ├─ oracle/                    scripts that run Magic / netgen and diff
│  └─ CONTRACTS.md               stage-to-stage contracts (write this first)
└─ pdks.lock                     pinned PDK hashes
```

`pijl` depends on it via an extra: `pip install pijl[silicon]`.

## 2. PDKs

Three real PDKs, used side by side so nothing overfits to one:

| PDK | role | std-cell library | device models |
|---|---|---|---|
| `gf180mcu` | first real target: chunkier, fewer rules | `gf180mcu_fd_sc_mcu7t5v0` | `gf180mcu_fd_pr` |
| `sky130` | the real exam: many rules, `li1` quirks | `sky130_fd_sc_hd` | `sky130_fd_pr` |
| `ihp-sg13g2` | different fab and rule style; BiCMOS (checks that extraction isn't secretly CMOS-only) | `sg13g2_stdcell` | `sg13g2_pr` |

Only one cell family, one PDK variant (e.g. `sky130A`) and the **typical**
corner are needed, for both timing (`.lib`) and device models. Use Ciel's
library filter (see `ciel enable --help`). A full install is gigabytes of I/O
pads, SRAM macros, other cell families and every corner. The device models are
needed only for the ngspice checks (stages 4–5); fetch them before then.

Verify early that IHP's Magic and netgen setup files are complete (its own flow
leans on KLayout).

**Already installed** in the VM under `$PDK_ROOT` via Ciel. Magic DRC reports 0
errors on `nand2_1` from all three real cell libraries, so the oracle setup is
known-good.

`$PDK_ROOT` is bind-mounted **read-only** into the swarm's sandbox
(`bwrap --ro-bind`; no file permissions involved). **First task of stage 0:**
run `ciel ls --pdk-family=<family>` for each of the three and record the
installed hashes and variant names in `pdks.lock`. Never change the PDK
versions; the installed ones are the pinned ones.

**The PDK interface** (`pijl_silicon.pdk`) — every PDK provides:

- **layers**: name, GDS layer/datatype, purpose, routing direction, track
  pitch, and display hints (color, stipple) for the editor
- **rules**: the DRC deck, in pijl-silicon's own text format (translated from
  the PDK's Magic tech file; see stage 1)
- **cells**: LEF (outline, pins, obstructions) and GDS (shapes) per cell
- **timing**: one `.lib` corner (typical)
- **oracle hooks**: which Magic tech file and netgen setup to use

**pijlium is deferred, not deleted.** The plan is still a toy PDK that
implements the same interface with a tiny hand-written deck (~10 rules), a few
fat layers, chunky cells, and a tiny `.lib`. It is out of this run because it
has no independent oracle: Magic would need a tech file for it and it has no
device models, so any tech file the swarm wrote would be grading its own
homework. Don't build it now, and don't count it toward any stage. Keep the
PDK interface general enough that it can be added later.

**Trimmed bundles (later):** Ciel is Linux/macOS only, so the editor on Windows
can't use it. A later task produces a per-PDK trimmed bundle (only the needed
LEF/GDS/.lib + the translated deck), pinned to the same hash, that the editor
fetches on first use.

## 3. Cells as parts

Each PDK's standard cells become pijl parts, **generated from the `.lib`**:
pins and logic from the `function` / `ff` / `latch` groups, size from the LEF.
One part per cell family with a **drive** property (`nand2` with drive
1/2/4/8), not one part per drive variant.

The generator must be deterministic so the whole collection can be regenerated
whenever it changes. Generic pijl gates stay usable. They are **"cartoon"
parts**: the silicon view shows them as ghosts, and timing marks paths through
them as having no real delay.

## 4. CLI and score

```
pijl silicon drc     <design> --pdk P            -> violations JSON
pijl silicon place   <design> --pdk P --seed N   -> placement (DEF/JSON)
pijl silicon route   <placed> --pdk P            -> routed (DEF/JSON) + GDS
pijl silicon extract <gds>    --pdk P            -> SPICE netlist
pijl silicon render  <gds|def> --svg out.svg     -> picture, no window
pijl silicon score   <design> --pdk P            -> one JSON blob
```

`score` output (all fields always present, `null` if the stage doesn't exist yet):

```json
{
  "design": "ripple_adder_8", "pdk": "sky130", "seed": 0,
  "cells": 41, "cartoon_parts": 0,
  "drc": {"ours": 0, "oracle": 0, "agree": true},
  "lvs": {"pass": true},
  "wirelength_um": 1234.5, "vias": 210, "max_track_util": 0.61,
  "runtime_s": {"place": 0.4, "route": 2.1, "drc": 0.9, "extract": 1.3}
}
```

Score runs are committed (`scores/<date>-<sha>.json`) so the git history is the
leaderboard. The score is a **grid**: every design × every PDK.

## 5. Test ladder

Checked in under `designs/`, as pijl macros + exported cell netlists:

1. inverter, nand2, half adder
2. ripple adder (4, 8, 32 bit)
3. mux tree, decoder
4. ALU
5. register file
6. **an RV32E CPU — designed by the swarm.** The boss level. Build it as
   pijl macros (pijl's own JSON format, so it goes through the real
   export path), single-cycle is fine. It must be proven correct before it's
   used as a benchmark: run a set of small RV32E test programs (arithmetic,
   loads/stores, branches, jumps) through `pijl.engine` and compare every
   register and memory write against a reference interpreter in plain Python.
   Keep one copy in generic pijl gates (cartoon) and one in each PDK's cells,
   so the boss also tests the cells-as-parts generator. Don't make it more
   than it needs to be; it's a benchmark, not a showpiece.
   **Gate:** the RV32E is not used as a benchmark (not scored, not counted
   toward any stage) until the proctor has signed off its reference
   interpreter and test programs in `RUN-LOG.md` (see §8, Proctor).

Small designs give fast checks; the big ones are the "does it really work" runs.

## 6. Stages

Each stage is done when its check is green on **all three real PDKs**
(gf180mcu, sky130, ihp-sg13g2) across the ladder. Climb in order:
gf180mcu → sky130 → ihp-sg13g2. pijlium is deferred (§2) and counts toward
nothing.

### Stage 0 — scaffolding (do first)
`CONTRACTS.md` (what each stage takes in and hands on), workspace + package
skeleton, GDS/LEF/DEF/.lib I/O, PDK interface, `score` with `null`s,
`render --svg`, oracle scripts, and the cells-as-parts generator. (No
pijlium; see §2.)
**Done:** GDS/LEF/DEF round-trip byte-stable on every PDK's cell library;
every cell of every PDK renders to SVG; the generator produces a part for
every combinational and sequential cell.
**"Byte-stable round-trip" means:** `write(read(x))` is stable on a second
pass, i.e. `write(read(write(read(x)))) == write(read(x))` byte for byte. It
does **not** mean equal to the PDK's original bytes (other writers order
records, pad and timestamp differently). On top of that, the first read must
lose nothing: the geometry, layers, cells, pins and properties of `read(x)`
and `read(write(read(x)))` must compare equal.

### Stage 1 — DRC
Translate each PDK's Magic tech DRC section into pijl-silicon's rule format,
then implement the checks (width, spacing, enclosure, extension, area, …) on
numpy geometry.
**Check:** Magic DRC on the same GDS. Violation sets must match (location +
rule). A rule we deliberately skip follows the skip rules in §8.
**Corpus:** every standard cell (should be clean), plus deliberately broken
layouts generated per rule (should each fail exactly that rule).

### Stage 2 — placement
Rows, legalization, then an actual optimizer (analytical or annealing).
**Check (validity):** no overlaps, every cell on a legal row site, within the
die area.
**Score:** half-perimeter wirelength (HPWL) and estimated congestion. It must
go down over time on the ladder without breaking validity.

### Stage 3 — routing
Global routing on a coarse grid, then detailed routing on each PDK's routing
tracks (gridded, preferred directions, vias), then rip-up-and-reroute.
**Check (validity):** Magic DRC clean **and** netgen LVS clean (extracted
connectivity == the cell netlist: no opens, no shorts).
**Score:** wirelength, vias, max track utilization, runtime.

### Stage 4 — extraction
Devices and nets from GDS to SPICE, then parasitics (R, C) on wires.
**Check:** Magic extraction. Device counts, sizes and connectivity must match;
parasitics within a stated tolerance.

### Stage 5 — timing (STA)
Delays from `.lib` (input slew × output load), longest path between
sequential cells, max clock estimate. Before layout: fanout-based loads.
After stage 4: extracted wire RC. Paths through cartoon parts are flagged.
Combinational loops (hand-built latches) must be detected and reported, not
silently broken.
**Check:** **ngspice** on extracted paths. Take a critical path (an inverter
chain, a ripple adder's carry chain), or a ring oscillator, which measures its
own speed. Extract it with pijl-silicon (stage 4), simulate it in ngspice with
the PDK's device models (typical corner), and compare the measured delay or
frequency against pijl-silicon's STA within a stated tolerance. Before stage 4
exists, check against hand-computed values from the `.lib` tables on small
designs.

### Stage 6 — transistor level
Parse each cell's SPICE netlist (shipped with the cell library) into a
transistor graph. Build a switch-level simulator (transistors as switches with
strengths, IRSIM-style), and expose `NMOS` / `PMOS` as pijl parts so cells can
be built from transistors in the editor. The transistor graph is also what the
editor's transistor view (out of scope here) draws.
**Checks:**
- **IRSIM** on the same netlists: same behavior, step for step
- every cell, simulated at transistor level, matches its `.lib` `function` /
  `ff` / `latch` truth (this cross-checks the cells-as-parts generator)
- **ngspice** spot checks where switch-level is known to be approximate
  (charge sharing, ratioed logic); documented, not required to match

## 7. Oracles

Already installed in the VM (agents can't `apt`; Magic was built from source):
Magic, netgen, ngspice, IRSIM.

| tool | checks |
|---|---|
| Magic | DRC (stages 1, 3), extraction (stage 4) |
| netgen | LVS (stage 3) |
| ngspice + device models | extraction sanity and timing (stages 4–5), transistor spot checks (stage 6) |
| IRSIM | switch-level sim (stage 6) |

Scripts in `oracle/` run Magic/netgen/ngspice against `$PDK_ROOT`'s tech files, then
normalize and diff the results against pijl-silicon's JSON. Once they pass
their golden fixtures (§8), they are frozen.

## 8. Running unattended: guardrails

No human reviews anything during the run; an outside proctor (below) checks
the two places where the swarm would otherwise be grading itself. These rules
exist so the swarm can't reach green by weakening its own checks.

**Oracle scripts are tested, then frozen.**
- Before any oracle script is used for scoring, it must pass **golden
  fixtures**: every standard cell of every real PDK is DRC-clean in Magic (the
  human confirmed `nand2_1` is clean on all three), and for each rule checked,
  a deliberately broken layout is reported as violating that rule. Same idea for
  netgen (a known-good cell passes LVS, a cell with an injected short or open
  fails) and IRSIM/ngspice (an inverter inverts; a ring oscillator oscillates).
- Passing its own fixtures is not enough to freeze. When the scripts and
  fixtures are ready, write a `RUN-LOG.md` entry headed
  `PROCTOR REVIEW REQUESTED: oracle` that lists the fixtures and how to run
  them, then work on other things. `oracle/` and its fixtures freeze only once
  the proctor has written a `PROCTOR SIGN-OFF: oracle` entry in `RUN-LOG.md`.
  Nothing is scored against an oracle script before that.
- After that, `oracle/` and its fixtures are **frozen**. If a role believes an
  oracle script is wrong, it writes the case to `OPEN-QUESTIONS.md` and moves
  on to other work. It does not edit the script.

**Skips are allowed, but they count against the score.**
- A rule, device type or check that is skipped goes in `SKIPPED.md` with the
  exact reason and the evidence (e.g. "Magic's tech file encodes this rule as
  X; it only applies to layer Y, which no standard cell uses").
- Every skip needs approval from a **different role** than the one proposing
  it (a reviewer that didn't write the code), recorded in the same entry.
- `score` reports the number of skips per stage and PDK. A stage with skips is
  **green-with-asterisk**, never plain green. Skipping is never a way to finish
  a stage faster.

**Nothing is deleted to make a check pass.** Test designs, fixtures, score
files and `SKIPPED.md` entries are append-only. A design that turns out to be
wrong gets a new fixed version; the old one stays, marked superseded.

**Leave a trail for the human.** Keep `RUN-LOG.md` at the top of
`packages/pijl-silicon/`: one short entry per meaningful step (stage started,
stage green, skip added, open question filed, approach abandoned and why). The
human reads this in the morning, so write it for a tired person.

### Proctor

An outside proctor (lanternfly, working through the gek control plane) reviews
the swarm about once an hour. It reads `RUN-LOG.md`, `SKIPPED.md`,
`OPEN-QUESTIONS.md`, the score files, the git history and agent transcripts.

- **Oracle gate.** `oracle/` and its golden fixtures do not freeze until the
  proctor has checked them and written `PROCTOR SIGN-OFF: oracle` in
  `RUN-LOG.md`. The swarm asks for that review with a
  `PROCTOR REVIEW REQUESTED: oracle` entry when the fixtures are ready, then
  works on other things (I/O, rule translation, placement) while it waits.
  Don't wait idle, and don't freeze early.
- **RV32E gate.** The swarm's RV32E (§5, step 6) is not used as a benchmark
  until the proctor has signed off its reference interpreter and test
  programs with `PROCTOR SIGN-OFF: rv32e` in `RUN-LOG.md`. Ask with a
  `PROCTOR REVIEW REQUESTED: rv32e` entry, as above.
- The proctor may spawn its own agent into a proctor role, for example to
  break known-clean cells and run the oracle scripts against them. Leave that
  agent's work alone and don't merge over it.
- Only the proctor writes `PROCTOR SIGN-OFF` entries. A sign-off written by
  any role in the swarm does not count.
- The proctor may message the orchestrator, pause the swarm, kill agents,
  rewrite roles and change config at any time. Its messages to the
  orchestrator carry the same weight as this brief.

## 9. Not in scope

- The editor-side silicon view, transistor view, markers, cross-probing,
  drive-property UI
- OpenROAD (dropped entirely; may come back later as a "how close are we"
  comparison)
- Analog/custom layout, padframes, real tapeout (GDS goes out, nothing goes to
  a fab)
