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

## GF180 unchanged-stimulus 100 ns hold diagnostic

The same 20 events and all 952 cells were rerun with 100 ns holds and samples
at 50 ns.  The own-engine uses its real event period; the independent deck was
invoked through the existing `reference()`/`make_deck()` API with its existing
period parameters.  No transistor state or expected value was supplied to
either engine.  This is one bounded diagnostic, not a tolerance change or a
claim that arbitrarily long settling establishes parity.

External ngspice returned 0 with no parser errors in 105.775 s.  The deck
SHA-256 is `827842dfe8ef7a2dc3a42d86e60c20fda53dad85d5f62d3e3dc491d272444a95`
and output SHA-256 is
`1c358afa31bac3306144e82f9af9714ed61f345a741bd22a8f15de86046b610d`.
The independent ledger is now 200 AGREE, 80 POWERUP-UNDEFINED, **40 RED**
and `ok=false`.  All 40 REDs remain at `clk=1`; the low-clock architectural
result remains 160 samples, zero mismatches and no nonconvergence.

Thus lengthening the hold removes 28 REDs, including all low-phase samples,
but does not prove whole-register-file agreement.  The surviving events are
3 (`rd1` 8 bits), 5 (`rd1` 8), 17 (`rd0` 8) and 19 (`rd0` and `rd1`, 16).
At events 3 and 5, ngspice reads word 1 high while own-engine reads X: those
are exactly POWERUP-UNDEFINED history samples and remain separately ineligible
for AGREE.  At event 17 own-engine `rd0` is X versus ngspice 0, and at event 19
both own-engine ports are X versus ngspice 1.  These 24 post-init samples are
explicit REDs, not initialized X to be waived.  They are consistent with an
own-engine high-phase/keeper issue and are the smallest simulator-owned
investigation boundary; the external reference itself is valid and complete.
No engine change has been made because this hold comparison alone does not
isolate a source-level defect.  The baseline 68 REDs are not replaced or
erased by this diagnostic.

Reproduction (longer-hold diagnostic only):

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src:../../src:designs/tools \
PYTHONDONTWRITEBYTECODE=1 uv run --no-project --with numpy --with scipy \
python - <<'PY'
import json
from pathlib import Path
from build_ladder import register_file_vectors
from pijl_silicon.sim.register_file_events import candidate_events, compare_levels
from pijl_silicon.sim.register_file_ngspice import reference, make_deck
from pijl_silicon.sim.register_file_contract import compare_exact_reads
import pijl_silicon.sim.register_file_ngspice as refmod
work = Path('../../.work')
events = [dict(case, clk=clk)
          for case in register_file_vectors(2) for clk in (0, 1)]
doc = json.loads(Path('designs/register_file/v3/gf180mcu.json').read_text())
candidate = candidate_events('designs/register_file/v3/gf180mcu.json', events,
                             event_period_s=100e-9, sample_offset_s=50e-9)
original = refmod.make_deck
refmod.make_deck = lambda document, events, **kw: original(
    document, events, event_period_s=100e-9, sample_offset_s=50e-9,
    **{k: v for k, v in kw.items() if k in ('root', 'osdi_root')})
try:
    external = reference(doc, events, timeout_s=1200,
                         evidence=work / 'gf100ns')
finally:
    refmod.make_deck = original
ledger = compare_levels(candidate, external) if external['valid'] else None
print(ledger)
PY
```

The temporary API wrapper is diagnostic invocation code, not a source edit.
The bounded stop condition is met: no second whole-design timing sweep or
isowell investigation is launched.
