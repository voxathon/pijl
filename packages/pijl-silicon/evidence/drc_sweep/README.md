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
