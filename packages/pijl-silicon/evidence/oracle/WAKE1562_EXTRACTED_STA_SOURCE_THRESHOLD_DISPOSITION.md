# Wake1562 bounded extracted-STA threshold disposition

**EVIDENCE-ONLY / NOT READY.** This is a source/provenance and protocol
ownership record, not a stage, parity, convergence, score, RV32E, physical
acceptance, freeze or PROCTOR SIGN-OFF claim. No historical RED is relabelled
and no tolerance is changed.

## Decision: the current script is frozen; do not repair it in place

`oracle/extracted_sta_ngspice.py` is covered by the outside lanternfly
`PROCTOR SIGN-OFF: oracle` entry in `RUN-LOG.md`. That entry froze `oracle/`
and its fixtures at exact main
`b1a4ecb0cf9473715695f7e98722979fe22a6fa2` and says that later changes need a
new proctor review. BRIEF §8 independently requires an oracle-script concern
after freeze to go to `OPEN-QUESTIONS.md`, rather than editing the script.

On inspected main `4e514cb532bea64f887743a132ab43239dc410f8`, the frozen and
current paths resolve to the same Git blob
`313577d33b5c62dfd1bbc498f01cd9ce33521553`; SHA-256 is
`037aeb300245c380ffc99739aef036a52afceb711405a2f1edeb492bbe763632`.
`git diff b1a4ecb0cf9473715695f7e98722979fe22a6fa2..4e514cb532bea64f887743a132ab43239dc410f8 -- oracle/`
has no paths. The frozen review manifest also lists this exact script SHA-256
and classifies it as an executable diagnostic, not the official cell-arc
comparison or acceptance. Therefore the conditional permission to repair an
unfrozen script does **not** apply. This assignment made no oracle-code,
oracle-fixture, product or test change.

## Exact existing source/provenance boundary

The frozen script hard-codes output slew crossings at 30% and 70% in
`measure()`, records `thresholds.slew_pct = [30, 70]`, and compares ten metrics
with the unchanged `max(5 ps, 10% of reference)` criterion. It is GF180-only:
its design is `designs/inverter/v2/gf180mcu.json`, `pdk.load("gf180mcu")` is
fixed, and its ngspice working directory is under `gf180mcuA`. Its review row
binds it to installed GF180 variant `gf180mcuA`, Ciel hash
`354ca965b3ea7bc881dc849e27f00d1e1d7a2376`.

The separate IHP source-domain evidence is owned by the STA evidence
lineage. Its committed same-wave control is
`evidence/sta/runs/sta036f/ihp-liberty-source-v4/`, with installed IHP Ciel
hash `e73adb4045731ddec21634146d536380057f6a26` and Liberty SHA-256
`7677a8918689f452e80405ad16a83e744709342574f2aedcc507c2758986b396`.
The exited sta/d1e8 handoff reports its fresh waveform SHA-256 as
`c983c6d0666769aaa5891d364dfbf9578ff430048e953db99cb119dd3fb954c0`;
the earlier committed v4 waveform is separately
`adc64675f31579659fe1ee4d85a92b0bef22570a1ab010188b1b8853afcb2c11`.
Those are distinct runs, not interchangeable hashes. This disposition does
not claim to have rerun either IHP flow and does not reproduce the parked
GF180 inv_1 output_slew case.

Both IHP observations retain the historical comparison as RED on exactly the
fall and rise `output_slew_s` metrics. The same-wave source-Liberty diagnostic
has six metrics fitting the unchanged tolerance. That diagnostic cannot by
itself redefine the frozen 30/70 protocol.

## Outside decision required

Before any source-threshold successor can replace, alter, or become an
acceptance/scoring use of this frozen comparison, the outside protocol
owner/proctor must decide and record the applicable protocol revision through
a new proctor review. In particular, an in-place threshold change to the
current script is not authorized by this evidence. A versioned successor
should remain separately named and diagnostic until that decision; it must
not retroactively convert the historical 30/70 REDs to passes.

If the outside decision authorizes a versioned source-Liberty measurement,
its minimum fail-closed contract should be:

1. Bind the input to an explicit PDK/variant/corner and the installed lock
   hash; identify and hash the exact Liberty source. Do not apply the GF180
   script to IHP by string substitution.
2. Select all delay/slew threshold and derate declarations from that source.
   Require exactly one unambiguous declaration for each field; reject missing,
   duplicated, nonnumeric, nonfinite, out-of-range, reversed, or inconsistent
   rise/fall declarations. No default 20/80 or 30/70 fallback and no selection
   based on residuals.
3. Measure both edges of the same preserved waveform in both domains, with
   explicit crossing windows and hard failure on a missing crossing. Keep
   delay thresholds unchanged and require same-wave delay equality controls.
4. Retain the complete historical 30/70 artifacts, verdicts and metric names
   unchanged, alongside separately named source-domain diagnostics. Preserve
   the exact existing `5 ps / 10%` tolerances and candidate/oracle validity.
5. Version the successor protocol, commands and source/provenance manifest;
   keep controls and raw results. Obtain normal independent review for any
   implementation, and outside review before changing the frozen acceptance
   protocol.

The separate `sta036f` versioned-probe work remains with
silicon-sta-evidence. This record does not duplicate or take ownership of it.

## Local verification performed

From `packages/pijl-silicon` on main `4e514cb532bea64f887743a132ab43239dc410f8`:

```sh
git rev-parse HEAD:packages/pijl-silicon/oracle/extracted_sta_ngspice.py
git rev-parse b1a4ecb0cf9473715695f7e98722979fe22a6fa2:packages/pijl-silicon/oracle/extracted_sta_ngspice.py
sha256sum oracle/extracted_sta_ngspice.py
git diff --exit-code b1a4ecb0cf9473715695f7e98722979fe22a6fa2..HEAD -- oracle/extracted_sta_ngspice.py
PYTHONDONTWRITEBYTECODE=1 python3 evidence/oracle/build_review_manifest.py --check
```

Both blob IDs matched, the file diff exited 0, and the manifest check printed
`checked 113 rows for 80 files`. These are integrity/provenance checks only;
no fresh oracle simulation, comparison, numerical result or suite result is
claimed here.
