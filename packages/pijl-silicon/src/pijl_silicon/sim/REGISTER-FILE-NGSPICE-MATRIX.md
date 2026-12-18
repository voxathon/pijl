# Whole-register-file independent ngspice evidence (append-only)

This is a bounded settled-level comparison, not a stage, parity, score, IRSIM,
fixture-freeze, or sign-off claim.  The independent generator remains
`register_file_ngspice.py`; no oracle, PDK, design, fixture, tolerance, or
XFAIL is changed.  POWERUP-UNDEFINED remains a separate history-derived class,
not AGREE, and X after initialization remains RED.

## GF180 baseline at main 6f8762203d

The complete existing `register_file_vectors(2)` stimulus was expanded in its
usual low-then-high order to 20 events and applied to all 952 cells in the
unchanged `designs/register_file/v3/gf180mcu.json`.  One persistent own-engine
instance and one independent external-ngspice transient history were used.
The baseline generator defaults held each input vector for 10 ns and sampled
at 5 ns.  No reset or transistor state was injected.

Reproduction from `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src:../../src:designs/tools \
PYTHONDONTWRITEBYTECODE=1 uv run --no-project --with numpy --with scipy \
python - <<'PY'
import json
from pathlib import Path
from build_ladder import register_file_vectors
from pijl_silicon.sim.register_file_events import compare_files
work = Path('../../.work')
events = [dict(case, clk=clk)
          for case in register_file_vectors(2) for clk in (0, 1)]
path = work / 'rf-events.json'
path.write_text(json.dumps(events))
report = compare_files('designs/register_file/v3/gf180mcu.json', path,
                       timeout_s=900, evidence=work / 'rf-gf-evidence')
(work / 'rf-gf-report.json').write_text(
    json.dumps(report, indent=2, sort_keys=True))
print({key: report[key] for key in
       ('reference_valid', 'agree', 'ok')})
print({key: report['comparison'][key] for key in
       ('sample_count', 'agree_count', 'powerup_undefined_count',
        'red_count', 'mismatch_count')})
PY
```

Observed result:

- external ngspice completed all 20 events/320 observations: return code 0,
  no timeout or parser errors; 952 cells; deck SHA-256
  `ab20f8360ee333e975a598193951574c95c23d3aadd43ce52a0d5d62ba8cc138`;
- own engine converged at all 20 events;
- exact architectural low-clock reads: 160 samples, 80 expected X and 80
  initialized/written bits, **0 mismatches**;
- independent settled-level ledger: 320 samples, 172 AGREE,
  80 POWERUP-UNDEFINED, **68 RED**, 140 raw mismatches;
- the 68 RED samples comprise 64 at `clk=1` and four at `clk=0`;
- consequently baseline `agree=false` and `ok=false`; none of the REDs is
  hidden by the architectural-X result or POWERUP-UNDEFINED disposition.

The first high event wrote zero to word 0 but ngspice still measured high on
both read ports 5 ns later.  At the four low-phase REDs, the read address had
just changed and ngspice caught up on the following event.  These observations
are consistent with insufficient analog settling through the complete read
mux and do **not** by themselves prove a simulator defect.  A longer hold is
required before changing engine behavior or defaults.  Conversely, shortening
or filtering the stimulus, forcing analog values to X, or comparing only the
passing low events would invalidate this investigation.

## Preserved external blockers and coverage boundary

This run establishes no IRSIM result.  The existing IRSIM installation/model
blockers remain: only sky130 has a shipped deck and the installed IRSIM rejects
it; GF180 and IHP have no shipped IRSIM decks (OQ-008).  Small inverter/NAND2
controls and the explicit-X architectural check are not substitutes for this
whole-mapped-design external-ngspice comparison.  Existing strict XFAILs and
all other simulator REDs remain unchanged.
