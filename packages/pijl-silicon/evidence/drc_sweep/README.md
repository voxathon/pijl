# Whole-library DRC evidence sweep (not a parity or stage claim)

These are independently generated, resumable evidence artifacts. They are not
frozen oracle fixtures, a benchmark, a score, or PROCTOR SIGN-OFF. The cache
contains **only valid Magic results**; pijl DRC is recomputed on every resume.
Cache keys bind the canonical `pdks.lock` PDK-entry hash, exact GDS structure
name and bytes, Magic version, exact installed Magic rc/deck/source hashes and
comparison source/deck identity. Invalid, stale or corrupt entries fail closed.
The GF180 comparison intentionally uses the existing comparator's 58-rule
`deck()` rather than substituting its separate 133-rule `magic_deck()`.

Exact reproduction from `packages/pijl-silicon` (at the recorded sweep commit):

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy python \
  -m pijl_silicon.drc.sweep.cli run --pdk-root /opt/pdks \
  --output evidence/drc_sweep --family gf180mcu --jobs 1 --batch-size 8
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest -q tests/test_drc_sweep.py
```

Use `--family sky130` and `--family ihp-sg13g2` similarly. `--jobs` is capped at
2 and is a global Magic semaphore; use 1 when another agent holds a slot.
`--limit FAMILY:N` creates bounded controls only. Each batch contains up to 8
cells; each Magic observation uses the unchanged single-cell oracle function
so no state is shared between cells. Per-cell JSON files are atomically
checkpointed. `timings.jsonl` is append-only timing evidence; semantic ledger
content is deterministic and does not include durations.

## GF180 checkpoint at source 714fd0e89250989c6fbe078146e067194987b86a

229/229 installed structures completed in 1062.1923100459971 s. Magic valid
229/229, pijl valid 229/229. Exact count+location agreement 228; explicit RED
1. `gf180mcu_fd_sc_mcu7t5v0__invz_3`, rule CO.2: Magic 0, pijl 1, pijl-only
exact box `[6745,1600,6975,2295]` nm. No other mismatch group. This is evidence
for follow-up, not a diagnosis or rule change. The GF180 `inv_1 output_slew`
prohibition was not touched.

## sky130 resumable partial checkpoint

104/446 structures through `sky130_fd_sc_hd__buf_2` are checkpointed. Magic
valid 104/104, pijl valid 104/104, exact count+location agreement 104/104;
there are no ranked mismatch groups in this partial prefix. The initial serial
run hit the 1800 s tool timeout; no active Magic process remains. Resume with
the same command and `--family sky130 --jobs 1`: only valid Magic observations
are reused, while all 104 pijl comparisons are deliberately recomputed. Do not
interpret the zero-mismatch prefix as a whole-library or parity result.

## Validated continuation from salvage 84189f720b (sky130 160-cell prefix)

The 217-file salvage was independently checked before use. It adds exactly
inventory cells 105..160 (`sky130_fd_sc_hd__buf_4` through
`sky130_fd_sc_hd__dlclkp_4`) to the published 104-cell prefix: 56 new cell
results, 56 new Magic-only cache rows, and eight new timing records. All 160
cache identities, payload hashes and Magic payloads validate against the
installed lock/GDS/Magic sources. All 160 pijl and Magic results are valid.
The first 104 rows differ from c7300d1617 only in fresh `pijl_elapsed_s`
values; all comparison observations are unchanged. The focused sweep tests
pass (5 passed).

The exact 160-cell ledger has 159 exact count+location agreements, one explicit
RED, zero unknowns, Magic 3780 violations and pijl 3800. The RED is
`sky130_fd_sc_hd__diode_2` (inventory 157): Magic 0, pijl 20, comprising four
pijl-only `LU.2` locations and sixteen pijl-only `licon.5a` locations. Exact
locations are retained in `sky130_partial_160.json` and the per-cell row; this
is evidence only, not a rule diagnosis or repair. Resume after cell 160; do
not rerun Magic for the validated cache entries.

## sky130 resumable checkpoint at 208 cells

Continuation `sky130_partial_208.json` covers inventory cells 1..208, ending
`sky130_fd_sc_hd__fill_8`. The six new batches add cells 161..208 in
1036.456113002001 s total invocation wall time (including fresh recomputation
of the earlier prefix); their own six batch records total 613.4911455230031 s
wall and 427.6820465670171 s Magic wall. There are 208 valid Magic results,
208 valid pijl results, 207 exact count+location agreements, one preserved
`diode_2` RED and no unknown/failure. Totals are Magic 5229 and pijl 5249
violations; the only mismatch groups remain pijl-only `licon.5a` (16) and
`LU.2` (4), both on `diode_2`. All 208 cache payloads and identities were
revalidated. Tests: 5 passed. This is evidence only.

## sky130 resumable checkpoint at 256 cells

`sky130_partial_256.json` covers inventory cells 1..256 through
`sky130_fd_sc_hd__maj3_4`. Invocation wall time was 931.7030923780112 s; the
six new batches (209..256) total 415.3212609290058 s wall and
313.98733954101044 s Magic wall. Magic valid 256/256, pijl valid 256/256,
exact 248, RED 8, unknown/failure 0; Magic 6112 and pijl 6288 violations.
The prior `diode_2` RED is unchanged. New ranked group `diff/tap.4`: seven
level-shifter cells, Magic 0, pijl 156, with 156 exact pijl-only locations;
all affected cells and boxes are in the checkpoint ledger. All 256 Magic cache
rows revalidated and tests remain 5 passed. Evidence only; no diagnosis.

## sky130 resumable checkpoint at 304 cells

`sky130_partial_304.json` covers inventory cells 1..304 through
`sky130_fd_sc_hd__nor4_4`. Invocation wall was 1062.1677174460056 s; six new
batches (257..304) total 416.09777473896975 s wall and
326.34394772896485 s Magic wall. Magic valid 304/304, pijl valid 304/304,
exact 296, RED 8, unknown/failure 0; Magic 7224 and pijl 7400 violations.
No new mismatch groups: `diff/tap.4` remains seven cells / 156 pijl-only
locations and `diode_2` retains `licon.5a` 16 plus `LU.2` 4. All 304 cache
rows and the deterministic ledger were revalidated; 5 tests pass. Evidence
only.

## IHP complete 84-cell inventory (raw evidence on collection baseline)

`ihp_sg13g2_complete_84.json` covers every inventory cell (84/84). The
pijl observations were computed on product commit
`6fc3095f340f9b8e231dfe5d24c198e96be9d06e`; later product changes on main
are not attributed to these raw observations. Invocation wall was
422.8441294479999 s; its eleven batch records total
422.02941908298817 s wall and 238.30874500596838 s Magic wall. Magic valid
84/84, pijl valid 84/84, exact 83, one raw RED, unknown/failure 0; Magic 0
and pijl 7 violations. The two raw groups affect only `sg13g2_sdfbbp_1`:
pijl-only `V1.a + 2 * M2.c` (6 locations) and `M2.c1 - M2.c` (1 location).
All exact boxes are retained. All 84 cache payloads and the ledger were
revalidated; 5 tests pass. Evidence only, not a rule diagnosis.

## sky130 resumable checkpoint at 352 cells

`sky130_partial_352.json` covers inventory cells 1..352 through
`sky130_fd_sc_hd__o2bb2ai_2`. Invocation wall was 1035.9380490269978 s; six
new batches (305..352) total 389.16949203998956 s wall and
305.17316263198154 s Magic wall. Magic valid 352/352, pijl valid 352/352,
exact 344, RED 8, unknown/failure 0; Magic 8301 and pijl 8477 violations.
The raw groups remain `diff/tap.4` seven cells / 156 pijl-only locations and
`diode_2` `licon.5a` 16 plus `LU.2` 4. These raw pijl observations are from
collection baseline `6fc3095f340f9b8e231dfe5d24c198e96be9d06e`, not a
current-main regression claim. All 352 cache rows and ledger validated;
5 tests pass. Evidence only.

## sky130 resumable checkpoint at 400 cells

`sky130_partial_400.json` covers inventory cells 1..400 through
`sky130_fd_sc_hd__or4bb_4`. Invocation wall was 1243.1157183960022 s; six new
batches (353..400) total 368.128088885991 s wall and
280.7020011620043 s Magic wall. Magic valid 400/400, pijl valid 400/400,
exact 392, RED 8, unknown/failure 0; Magic 9356 and pijl 9532 violations.
Raw groups remain `diff/tap.4` seven cells / 156 pijl-only locations and
`diode_2` `licon.5a` 16 plus `LU.2` 4. Raw observations use collection
baseline `6fc3095f340f9b8e231dfe5d24c198e96be9d06e`, not current-main
regression claims. All 400 cache rows and ledger validated; 5 tests pass.
Evidence only.

## Preserved historical salvage ledger (720/759 before suffix completion)

`ledger.json` is the final combined, deterministic ranked ledger from the
preserved sweep/34e5 salvage. It contains exact per-cell and per-rule integer-nm
locations and cache identities. All 721 valid Magic cache entries and all 720
completed comparison rows were revalidated without launching Magic DRC. No pijl
result was cached or reused for finalization.

| PDK | completed / installed | Magic valid | pijl valid | exact count+location | historical RED | execution failures | valid Magic caches |
|---|---:|---:|---:|---:|---:|---:|---:|
| gf180mcu | 229 / 229 | 229 | 229 | 228 | 1 | 0 | 229 |
| sky130 | 407 / 446 | 407 | 407 | 395 | 12 | 0 | 408 |
| ihp-sg13g2 | 84 / 84 | 84 | 84 | 83 | 1 | 0 | 84 |
| **total** | **720 / 759** | **720** | **720** | **706** | **14** | **0** | **721** |

The extra sky130 cache is `sky130_fd_sc_hd__sdfrtn_1` (inventory cell 408):
its Magic observation is valid, but its pijl comparison was not checkpointed
before the kill. It and the following 38 cells are explicitly incomplete, not
passes. Resume from `packages/pijl-silicon` with:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy python \
  -m pijl_silicon.drc.sweep.cli run --pdk-root /opt/pdks \
  --output evidence/drc_sweep --family sky130 --jobs 1 --batch-size 8
```

This reuses only valid Magic observations and always recomputes pijl. At most
two Magic workers are supported globally; use one here to leave another slot.

### Historical mismatch ranking and smallest follow-up units

These rows use the recorded collection baselines, not current main. Later fixes
must not be used to erase them or silently relabel them as current failures.
The deterministic ranking is affected-cell count, exact one-sided locations,
violation count, then PDK/rule. Leading historical groups are:

* **sky130:** `diff/tap.4`, seven level-shifter cells, Magic 0 / pijl 156 and
  156 pijl-only locations (largest follow-up group). Next are the two probe
  cells `probe_p_8` and `probec_p_8`: `met5.3 - via4.4` 26, `met3.4` 20,
  `met4.3 - via3.4` 20, `via.1a + 2 * via.4a` 16 pijl-only events. Two other
  cells each have one `poly.7` pijl-only event. The preserved `diode_2` groups
  are `licon.5a` 16 and `LU.2` 4. All exact cells/boxes are in `ledger.json`.
* **gf180mcu:** one cell, `gf180mcu_fd_sc_mcu7t5v0__invz_3`, rule `CO.2`,
  Magic 0 / pijl 1 at `[6745,1600,6975,2295]` nm. This is the smallest GF180
  DRC follow-up unit. The prohibited GF180 `inv_1 output_slew` topic was not
  diagnosed or reproduced.
* **IHP:** the raw collection retains `sg13g2_sdfbbp_1` groups
  `V1.a + 2 * M2.c` (6) and `M2.c1 - M2.c` (1). Separately, the reported
  production RED on main `25847ab9b897a079f31d48c67d5309ea9af7101d` was Magic
  0 / pijl 4 (`magic.465` 3 + `magic.471` 1). It is not merged into raw totals.

`current_main_cached_checks.json` records a fresh pijl-only production check on
main `8975233d6f167e2a6cb9bb5ae79a0cd0f452fc0a`, using the same immutable IHP
Magic cache and no new Magic: `sg13g2_sdfbbp_1` is Magic 0 / pijl 0, exact
count/location, zero one-sided events. This is one current-main cell check,
not a library or parity claim. Other historical groups were not revalidated.

### Timing and provenance

GF180's completed invocation was 1062.1923100459971 s wall; its 29 batch
records total 1057.4555717659532 s wall and 669.3308967009871 s Magic wall.
IHP's completed invocation was 422.8441294479999 s wall; its 11 records total
422.02941908298817 s wall and 238.30874500596838 s Magic wall. The last fully
committed 400-cell sky130 invocation was 1243.1157183960022 s. The interrupted
408-cell invocation has no honest end-to-end wall value; its 51 timing records
sum to 933.7470803790202 s batch wall and 44.74462200400012 s Magic wall.
Across all sky130 resume invocations, 274 records total 9025.921766089989 s
batch wall and 3759.4862554380015 s Magic wall; these include deliberate pijl
recomputation of earlier prefixes and are not unique-cell timings.

Cache keys bind the canonical PDK lock-entry hash, exact family/variant/library
and cell, GDS SHA256, Magic version, Magic rc and every installed Magic source
hash, plus comparison/deck identity. Payload digest, cell/tech/status, reasons
and coordinate conversion fail closed. Cache files are evidence only, never
frozen oracle fixtures or sign-off. See `ledger.json` for the exact source
hashes, full timings, failures, incomplete-cell list and ranked locations.

## Complete 759/759 coverage after the exact 39-cell sky130 suffix

`ledger.json` now combines the unchanged first 720 historical comparison rows
with the exact formerly missing sky130 inventory suffix 408..446. No earlier
cell result, Magic cache, mismatch location or historical RED was rewritten.
`sky130_complete_446.json` is the deterministic full-sky130 aggregate produced
by `build_ledger(..., families=("sky130",))`. The GF180 and IHP aggregate rows
remain the preserved historical observations. These are not uniform-current-main
observations and are not a stage, parity, freeze, score or sign-off claim.

| PDK | completed / installed | Magic valid | pijl valid | exact count+location | preserved RED | failures | valid Magic caches | missing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gf180mcu | 229 / 229 | 229 | 229 | 228 | 1 | 0 | 229 | [] |
| sky130 | 446 / 446 | 446 | 446 | 428 | 18 | 0 | 446 | [] |
| ihp-sg13g2 | 84 / 84 | 84 | 84 | 83 | 1 | 0 | 84 | [] |
| **total** | **759 / 759** | **759** | **759** | **739** | **20** | **0** | **759** | **[]** |

Raw violation totals are GF180 Magic 0 / pijl 1, sky130 Magic 11543 / pijl
11812, and IHP Magic 0 / pijl 7. Later product corrections and cached-only
current-main acceptances are recorded separately and do not erase these raw
historical or suffix observations.

### Suffix execution and provenance

The suffix was run from base main
`589a78a523b95dfa81c83d1eee3cae1dd868ca7b`, using one Magic worker and five
bounded batches of 8, 8, 8, 8 and 7 cells. The 39 fresh pijl comparisons and
one reused valid `sdfrtn_1` Magic observation plus 38 fresh Magic observations
completed in 480.5503962320072 s end-to-end wall. The five batch records total
480.11617722197843 s wall and 266.88774443097645 s Magic wall. Every cell was
atomically checkpointed before the next batch. `timings.jsonl` identifies these
as suffix-only records; the all-recorded sky130 timing sums include them.
No pijl result was cached or reused.

The suffix has 33 exact count+location agreements and six explicit RED cells.
Four cells add one pijl-only `poly.7` event each at `[4085,330,4085,750]` nm:
`sky130_fd_sc_hd__sdfrtn_1`, `sdfrtp_1`, `sdfrtp_2` and `sdfrtp_4`. Two cells
add `met1.6` differences: `sky130_fd_sc_hd__tapvgnd2_1` has Magic-only
`[85,1755,375,1785]`, `[85,1785,145,1955]`, `[85,1955,375,1985]` and pijl-only
`[85,1755,375,1985]`; `sky130_fd_sc_hd__tapvgnd_1` has Magic-only
`[85,2095,375,2125]`, `[85,2125,145,2295]`, `[85,2295,375,2325]` and pijl-only
`[85,2095,375,2325]`. All other suffix cells agree exactly.

The leading deterministic sky130 follow-up groups are now `diff/tap.4`
(7 cells / 156 pijl-only locations), `poly.7` (6 cells / 6 pijl-only locations),
then the two probe-cell groups `met5.3 - via4.4` (26), `met3.4` (20),
`met4.3 - via3.4` (20), and `via.1a + 2 * via.4a` (16). `met1.6` now affects
two cells with six Magic-only and two pijl-only locations. Exact per-cell
boxes and cache keys are in `ledger.json`; the smallest new units are the two
`met1.6` tap cells and four `poly.7` flip-flop cells.

Current `build_ledger` intentionally fails closed on the preserved GF180
identity because its translated deck changed after the historical collection.
That stale-identity rejection is not a coverage gap and was not bypassed by
rewriting the GF180 rows. No Magic work remains for the 759-cell inventory;
missing lists for all three PDKs are empty. The prohibited GF180
`inv_1 output_slew` topic was not touched.

## Fresh pijl on main cfad87ece1 — cached-only GF180 complete checkpoint

`main_cfad87ece1/gf180mcu_progress.json` is a new, separate evidence stream: it
never launches Magic, reads the existing fail-closed Magic-only cache, and
recomputes pijl through the unchanged `core.compare_cell` exact comparator.
The product source is recorded by full file hashes and main
`cfad87ece1991e78b2c1eda28f5651f0822ac0c3`. All 229/229 GF180 cells completed:
Magic valid 229, pijl valid 229, exact count+location agreement 229, explicit
RED 0, unknown/failure 0; Magic violations 0 and pijl violations 0. There are
no mismatch groups. The one-cell first invocation plus the 28-new-chunk resume
used 29 chunks of eight cells (last chunk five), one sequential pijl worker,
and zero Magic workers. The completing invocation took 324.2442905580101 s;
the first took 9.99724868699559 s. Per-cell fresh-pijl durations sum to
327.2074279457447 s (different invocation wall intervals, not a unique total).
This is evidence only, not a stage/parity/sign-off claim. sky130 0/446 and IHP
0/84 remain at this checkpoint.

Reproduce/resume from `packages/pijl-silicon` (exact source fingerprint must
match; stale rows fail closed):

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with numpy \
python -m pijl_silicon.drc.sweep.cached_cli run --pdk-root /opt/pdks \
--evidence evidence/drc_sweep --main-sha cfad87ece1991e78b2c1eda28f5651f0822ac0c3 \
--family gf180mcu --chunk-size 8
```

## Fresh pijl on main cfad87ece1 — cached-only sky130 complete checkpoint

`main_cfad87ece1/sky130_progress.json` covers all 446/446 installed sky130 cells.
Magic valid 446, pijl valid 446, exact count+location agreement 446, explicit
RED 0, unknown/failure 0; Magic violations 11543 and pijl violations 11543.
There are no ranked mismatch groups. The single completing invocation used 56
chunks (55 of eight, final six), one pijl worker and zero Magic workers, and
took 1413.8446179249731 s; per-cell pijl durations sum to 1396.2173980382213 s.
Use the GF180 command above with `--family sky130` to validate/resume this exact
source checkpoint. Historical mismatch rows remain preserved separately and
are not rewritten. Evidence only, not a stage/parity/sign-off claim. IHP 0/84
remains at this checkpoint.

## Complete 759-cell cached-only current-main evidence

`main_cfad87ece1/ledger.json` is the deterministic final aggregate for exact main
`cfad87ece1991e78b2c1eda28f5651f0822ac0c3`. It binds all 86 non-sweep product
and comparator Python files (aggregate SHA256
`4ecd46f9273fb4b759404d50cf8f901516d10ac316e83c138f1c0b66bc5ac3a0`), the
unchanged exact comparator path and all three preserved Magic cache identities.
Its own SHA256 is `ad061808143493fdec21bd87b8e30ee8a1cc2c63e97fa8facb35387007b7ebf9`;
a second `finalize` produced the identical file. No Magic process was launched.

| PDK | complete | Magic valid | pijl valid | exact count+location | RED | unknown/failure | Magic / pijl violations |
|---|---:|---:|---:|---:|---:|---:|---:|
| gf180mcu | 229/229 | 229 | 229 | 229 | 0 | 0 | 0 / 0 |
| sky130 | 446/446 | 446 | 446 | 446 | 0 | 0 | 11543 / 11543 |
| ihp-sg13g2 | 84/84 | 84 | 84 | 84 | 0 | 0 | 0 / 0 |
| **total** | **759/759** | **759** | **759** | **759** | **0** | **0** | **11543 / 11543** |

The ranked current-main mismatch ledger is empty; all historical rows and REDs
remain preserved separately. IHP's 11-chunk invocation took
217.89316349301953 s; fresh-pijl cell durations sum to 215.37933173190686 s.
Across the three PDKs fresh-pijl durations sum to 1938.8041577158729 s. These
are not unique end-to-end wall times because the GF180 first/resume invocations
overlap in their accounting. There are 759 source-bound cell checkpoints and
96 chunk checkpoints. Stale product source, cache identity, result digest or
chunk contents fail closed. Final focused controls: 8 passed in 0.87 s.

Finalize exactly from `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with numpy \
python -m pijl_silicon.drc.sweep.cached_cli finalize --pdk-root /opt/pdks \
--evidence evidence/drc_sweep --main-sha cfad87ece1991e78b2c1eda28f5651f0822ac0c3
```

This is a bounded evidence recomputation, not a stage, parity, score, frozen
fixture or PROCTOR SIGN-OFF claim. The GF180 `inv_1 output_slew` prohibition
was not touched, and no product DRC or frozen artifact was changed.

## Evidence-stream archive before main 778c4bd3b4 regeneration

The complete prior cached-only stream formerly at `current_main/` is preserved
byte-for-byte at `main_cfad87ece1/`; its ledger and every checkpoint continue
to identify main `cfad87ece1991e78b2c1eda28f5651f0822ac0c3` and source
`4ecd46f9273fb4b759404d50cf8f901516d10ac316e83c138f1c0b66bc5ac3a0`.
It is not relabeled as current. A separate new `current_main/` stream will be
recomputed for exact main `778c4bd3b45f13911f2245d65b0ef21f703effc5`, whose
86-file product/comparator fingerprint is
`67a026dec6651a744c4ded3f715601a7e70e03e44ab09f5b4d66e2abccc89813`.
The preserved fail-closed Magic cache and identities are shared read-only
inputs; no Magic launch is permitted in this regeneration.

## Preserved main 778c4bd3b4 partial regeneration stream

`main_778c4bd3b4/` preserves the next regeneration attempt byte-for-byte; it
is not current-main evidence for the later source containing `eaa1cc7268`.
Its exact source fingerprint is
`67a026dec6651a744c4ded3f715601a7e70e03e44ab09f5b4d66e2abccc89813`.
GF180 completed 229/229 cells in 29 chunks with exact count+location agreement
229, RED 0, unknown 0 and violations 0/0. Its invocation wall was
420.50593558701803 s and per-cell fresh-pijl durations sum to
406.80940419997205 s. The bounded sky130 invocation timed out after 1800 s
with 355/446 source-bound cell checkpoints and 44 complete chunks preserved;
those cells have RED 0 and unknown 0. Their per-cell fresh-pijl durations sum
to 1741.7313888657955 s and completed chunk wall durations sum to
1785.470555812819 s. IHP has 0/84 rows in this attempt. No final all-759
ledger was formed for this source, no incomplete family was finalized, and no
Magic process was launched. These rows remain preserved rather than being
relabeled or reused under a different source fingerprint.

## Completed cached-only all-759 stream for main 50b1597a65

`main_50b1597a65/` is the complete 759-cell cached-Magic/fresh-pijl stream
for exact main `50b1597a65ec51dcad08b25724a1f61490a525b2` and 87-file source
fingerprint `7b519754a9a102881cf29de87946ed3e856d7312db2fa13919f357aeecd01779`.
It includes shared DRC commit `eaa1cc7268`; no older-source checkpoint was
reused. Its deterministic ledger SHA256 is
`56ee2d739f592566e1659710aa985acdeef73924babc3d4472ba74d795128090`.
GF180 is 229/229 exact with RED/unknown 0/0 and fresh-pijl cell time
410.4127533970459 s (one 29-chunk invocation, wall 413.3951213939872 s).
sky130 is 446/446 exact with RED/unknown 0/0 and Magic/pijl violations
11543/11543; fresh-pijl cell time is 1550.9312744023628 s. The first
18-chunk invocation covered 144 cells in 383.00374303600984 s wall and
376.36691529504606 s cell time; the 38-new-chunk resume took
1195.4893324059958 s wall. IHP is 84/84 exact with RED/unknown 0/0 and
fresh-pijl cell time 233.8714123449172 s (11 chunks, wall
237.26037956401706 s). Total fresh-pijl cell time is
2195.215440144326 s. Every family has zero failures and the ranked mismatch
ledger is empty. Repeat finalization was byte-identical and 8 focused controls
passed in 3.44 s. No Magic process was launched.

This completed stream is retained under its exact identity rather than
relabeled after later main changes. Final current-main binding is refreshed
separately with fail-closed source validation.

### Publisher reproduction for the completed main 50b1597a65 handoff

`current_main/` is a byte-identical materialization of
`main_50b1597a65/`, not a relabeled newer-main observation. From a clean
archive of exact main `50b1597a65ec51dcad08b25724a1f61490a525b2`, populate
`identities/` and `magic_cache/` from this evidence and keep those inputs
read-only. The source fingerprint is
`7b519754a9a102881cf29de87946ed3e856d7312db2fa13919f357aeecd01779`.
For each `FAMILY` in `gf180mcu`, `sky130`, `ihp-sg13g2`, run:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with numpy \
python -m pijl_silicon.drc.sweep.cached_cli run --pdk-root /opt/pdks \
--evidence "$EVIDENCE" --main-sha 50b1597a65ec51dcad08b25724a1f61490a525b2 \
--family "$FAMILY" --chunk-size 8
```

Then finalize and verify the exact digest:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with numpy \
python -m pijl_silicon.drc.sweep.cached_cli finalize --pdk-root /opt/pdks \
--evidence "$EVIDENCE" --main-sha 50b1597a65ec51dcad08b25724a1f61490a525b2
sha256sum "$EVIDENCE/current_main/ledger.json"
# 56ee2d739f592566e1659710aa985acdeef73924babc3d4472ba74d795128090

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle PDK_ROOT=/opt/pdks \
uv run --no-project --with numpy --with pytest python -m pytest -q \
tests/test_drc_sweep.py --tb=short -p no:cacheprovider
# 8 passed
```

The ledger has 759 valid Magic and 759 valid fresh-pijl rows, exact
count/location agreement 759, RED 0, unknown/failure 0, and no ranked mismatch
groups. The three family invocation walls are 413.3951213939872 s (GF180),
383.00374303600984 + 1195.4893324059958 s (sky130 first/resume), and
237.26037956401706 s (IHP). Fresh-pijl per-cell time sums to
2195.215440144326 s. This is cached-Magic evidence only, not a stage, parity,
score, frozen-fixture or PROCTOR SIGN-OFF claim.

## Complete cached-only all-759 stream for main c86b62257c (superseded binding)

`main_c86b62257c/` preserves a complete fresh-pijl/cached-Magic stream for exact
main `c86b62257c4f2c0c6f1bd9ff84910990375073ff`. Its 88-file source fingerprint
is `cc7fc5ab8637235759d575dacb8ee179edc7ea374ae84128ef8d1c3e19c36cce`, and
its deterministic ledger SHA256 is
`b79ce78c287e735b2282f117e1f3bebbfeb9e377beab4f3322cb9a4c29325bb3`.
GF180 is 229/229 exact (RED/unknown 0/0, violations 0/0, fresh-pijl cell time
295.3098151808663 s); sky130 is 446/446 exact (RED/unknown 0/0, violations
11543/11543, 1497.35875001573 s); IHP is 84/84 exact (RED/unknown 0/0,
violations 0/0, 239.48811279598158 s). Total fresh-pijl cell time is
2032.156677992578 s. The ranked mismatch ledger is empty. All 759 cache
identities/payloads and all source-bound result/chunk checkpoints validate;
10 focused controls pass. No Magic process was launched.

This binding is preserved rather than relabeled after main advanced to
`9fce4c43d3d80b2b041681c0dc528dc42c36606a` (placement-only source change).
A separate versioned refresh is required because placement is included in the
fail-closed whole-product fingerprint. The new `--stream main_<sha10>` option
writes only the named isolated stream and rejects a directory prefix that does
not match the exact 40-character main SHA. Reproduction commands are identical
to the main 50b commands above with the new `--main-sha`, `--stream`, and ledger
digest substituted. This remains evidence only, not a stage/parity claim.

## Complete cached-only all-759 stream for exact main 9fce4c43d3

`main_9fce4c43d3/` is a separately recomputed, fail-closed evidence stream for
exact main `9fce4c43d3d80b2b041681c0dc528dc42c36606a`; no c86b62257c result
was relabeled or reused. The 88-file whole-product/comparator fingerprint is
`1316f0c16438401c1969e79d301e145cc9e822e5fafe0bbf75276decef42f038`.
The deterministic final ledger SHA256 is
`2dd43d28d188c30106b54e5fe3d98f8f15cc5b21744f3c7508f2a63070dcb420`.
The placement change between c86b62257c and 9fce4c43d3 changes only the
fingerprinted placement source, not DRC product or oracle files; this complete
fresh rerun nevertheless supplies the exact requested current-main binding.

| PDK | complete | Magic valid | pijl valid | exact count+location | RED | unknown/failure | Magic / pijl violations | fresh-pijl cell time (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gf180mcu | 229/229 | 229 | 229 | 229 | 0 | 0 | 0 / 0 | 303.102932552516 |
| sky130 | 446/446 | 446 | 446 | 446 | 0 | 0 | 11543 / 11543 | 1475.1626019258401 |
| ihp-sg13g2 | 84/84 | 84 | 84 | 84 | 0 | 0 | 0 / 0 | 231.60883807681967 |
| **total** | **759/759** | **759** | **759** | **759** | **0** | **0** | **11543 / 11543** | **2009.8743725551758** |

The deterministic ranked mismatch ledger is empty. All 759 Magic cache
identities/payloads and all 759 fresh-pijl result checkpoints plus 96 chunks
were validated. The sequential invocation wall times are 304.51142009103205 s
(GF180); 255.31338643399067 + 510.08406725199893 + 300.85311872599414 +
416.29992747999495 s (sky130 chunks 1..16, 17..32, 33..48, 49..56); and
232.92589199298527 s (IHP). Focused controls: 10 passed in 0.78 s. No Magic
process was launched. Historical evidence remains byte-identically preserved.

Reproduce from `packages/pijl-silicon` at the recorded sweep commit. For each
`FAMILY` in `gf180mcu`, `sky130`, `ihp-sg13g2` run:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with numpy \
python -m pijl_silicon.drc.sweep.cached_cli run --pdk-root /opt/pdks \
--evidence evidence/drc_sweep --stream main_9fce4c43d3 \
--main-sha 9fce4c43d3d80b2b041681c0dc528dc42c36606a \
--family "$FAMILY" --chunk-size 8
```

Finalize and validate:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with numpy \
python -m pijl_silicon.drc.sweep.cached_cli finalize --pdk-root /opt/pdks \
--evidence evidence/drc_sweep --stream main_9fce4c43d3 \
--main-sha 9fce4c43d3d80b2b041681c0dc528dc42c36606a
sha256sum evidence/drc_sweep/main_9fce4c43d3/ledger.json
# 2dd43d28d188c30106b54e5fe3d98f8f15cc5b21744f3c7508f2a63070dcb420
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle PDK_ROOT=/opt/pdks \
uv run --no-project --with numpy --with pytest python -m pytest -q \
tests/test_drc_sweep.py -p no:cacheprovider --tb=short
```

This is provenance/coverage evidence only, not a stage, parity, score, frozen
fixture or PROCTOR SIGN-OFF claim. The GF180 `inv_1 output_slew` prohibition
was not touched.
