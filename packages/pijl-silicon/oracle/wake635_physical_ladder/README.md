# Wake635 GF180 physical netgen ladder: half_adder seed 23

**TESTED observation; RED; not a fixture, Stage-2 pass, acceptance, or proctor
sign-off.** This extends the physical evidence beyond inverter+nand2 by one real
routed design.  The mapped-netlist adapter control and physical Magic/netgen
observation are separate and are not interchangeable.

## Exact bound and result

Bound main: `af8d15c6df1ee70c8c80e42957b8c470f047a4a0`.
Installed GF180 Ciel hash: `354ca965b3ea7bc881dc849e27f00d1e1d7a2376`;
`PDK_ROOT=/opt/pdks` (read-only). Magic is 8.3 revision 715. Netgen is 1.5.133,
invoked as `/usr/bin/netgen-lvs`, with the installed `gf180mcuA_setup.tcl`.
The standard-cell SPICE source and mapped JSON hashes are retained in the
physical summary and `MANIFEST.json`.

| design | route result | mapped-netlist positive / removed-device control | Magic physical DRC | native physical netgen LVS / removed-device control | physical verdict |
|---|---|---|---|---|---|
| `half_adder/v2`, seed 23 | 4 routed, 0 unrouted; 61.85 um; 9 vias | **match unique / explicit mismatch detected** | **20, not clean** | **no unique match / explicit mismatch detected** | **RED** |
| `ripple_adder_4`, seed 23 | no real routed result | not run here | not run | not run | not attempted: upstream route nonconvergence |

The 20 Magic `drc(fast)` observations comprise one `Can't overlap those
layers`, 13 `Metal1 spacing < 0.23um (M1.2a)`, and six `Metal1 width < 0.23um
(M1.1)` markers. No marker was filtered. Magic extraction did complete and
`top_magic_extract.spice` contains `half_adder`, but successful extraction is
not LVS. The physical positive comparison explicitly reports mismatches. The
GDS was not flattened or repaired to improve that result. The negative controls
each remove exactly one source transistor and are explicitly diagnosed as
mismatches; this proves comparator sensitivity, not physical closure.

Physical comparison runtime was 2.637922042005812 s for Magic DRC+extraction,
0.013910962996305898 s for positive netgen, and 0.01435835201118607 s for the
negative netgen. These are process-wall measurements from the physical driver;
the route itself took under one shell `SECONDS` tick (no finer claim made).

## Reproduction

Run from `packages/pijl-silicon` in a new temporary working directory. The
checked-in GDS is the real output of the following route, not a hand-created
fixture. The physical evidence driver refuses to overwrite its evidence
directory. `UV_PROJECT_ENVIRONMENT` may point to a writable uv environment.

```sh
export PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src
W="$PWD/.reproduce-wake635-half23"
mkdir "$W"
uv run --no-project --with numpy --with scipy python -m pijl_silicon.cli \
  place designs/half_adder/v2/gf180mcu.json --pdk gf180mcu --seed 23 \
  --def "$W/placed.def" --json "$W/place.json"
uv run --no-project --with numpy --with scipy python -m pijl_silicon.cli \
  route "$W/placed.def" --pdk gf180mcu --seed 23 \
  --def "$W/routed.def" --gds "$W/half_adder.gds" --json "$W/route.json"
python3 oracle/netlist_lvs_ladder.py --family gf180mcu \
  --design designs/half_adder/v2/gf180mcu.json \
  --evidence-dir "$W/netlist-control"   # rc=0: adapter control only
python3 oracle/physical_lvs_ladder.py \
  --gds "$W/half_adder.gds" --design designs/half_adder/v2/gf180mcu.json \
  --routed-def "$W/routed.def" --evidence-dir "$W/evidence" \
  --json "$W/physical-lvs.json"         # expected rc=1: physical RED
```

To reproduce just the recorded physical observation using the checked-in
routed input:

```sh
python3 oracle/physical_lvs_ladder.py \
  --gds oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.gds \
  --design designs/half_adder/v2/gf180mcu.json \
  --routed-def oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.routed.def \
  --evidence-dir "$W/replayed-evidence" --json "$W/replayed.json"
# expected: rc=1; DRC=20; LVS=false; negative detected=true
```

Focused tests on this branch:

```sh
uv run --no-project --with numpy --with scipy --with pytest python -m pytest \
  tests/test_oracle.py \
  -k 'PhysicalLvsLadderTests or NetlistLvsLadderTests or RoutedLvsControlTests' -q
# 12 passed, 139 deselected, 4 subtests passed
```

## Files and next owner

`inputs/` contains the exact routed GDS and DEF; `logs/` the place/route JSON;
`physical/` the mapped reference, unmodified Magic extraction, complete DRC and
netgen logs, and negative control; `netlist-control/` the independent adapter
control. `MANIFEST.json` hashes every evidence file and repeats the verdicts.
The copied summaries retain absolute paths to the original transient run for
provenance; they are not required to execute the replay.

The next owner is routing/GDS generation for the observed geometry/connectivity
mismatches, not oracle tolerance or comparison semantics. No ripple4 GDS was
created or inferred from its netlist. The known upstream seed23 negotiated-route
nonconvergence remains upstream RED. No PDK file, protected artifact, tolerance,
design, SKIPPED ledger, RUN-LOG, or sign-off was changed.

## Independent replay of the committed input

Before handoff, the exact checked-in GDS/DEF command above was replayed into a
new cache directory. It returned 1 and reproduced DRC=20, `lvs_match=false`,
`negative_control_detected=true`; no count changed. The 23 files listed in
`MANIFEST.json` were then rehashed with zero byte-count or SHA-256 mismatches.
Input GDS SHA-256 is
`4ee04aeabaa2d52613b0da55b356fff52db43bf3ba8d4328c83404ddf1a39033`,
placed DEF is `d7860b3ef7ca5e2286c41e56f7db4d24e86f09f252c60e950437bd4fbf6c849e`,
and routed DEF is `75682dda9553ba91f29a9fc830e7f262caa95d9006262a58d129f817a04f614a`.
The mapped design is `cf81182b7fa9175b4f66ecdbec6f6c5ae6afa3d8931f56057185bcf7abc32992`.
The sole conditional Magic worker is released with this evidence handoff.
