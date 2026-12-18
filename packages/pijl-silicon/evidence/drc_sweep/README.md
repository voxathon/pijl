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
