# GF180 extracted-path timing identity blocker

Evidence-only disposition on exact starting commit
`3511dab7bf95c32e809da05316144dd301402878`.

The requested real extracted-path values are associated in
`OPEN-QUESTIONS.md` with the **“Extracted-path GF180 inverter probe
(oracle/b62c RED)”** entry. That entry records fall output slew
`83.5797382073 ps` versus `36.6478929567 ps` and rise output slew
`201.2616757047 ps` versus `88.1960427597 ps`.

The probe named in that entry is `oracle/extracted_sta_ngspice.py`. Its source
sets `DESIGN = Path("designs/inverter/v2/gf180mcu.json")`. The checked-in
design contains exactly one cell, whose `id`, `cell`, and `kind` identify
`inverter/3` as `gf180mcu_fd_sc_mcu7t5v0__inv_1`.

Therefore the requested comparison is the prohibited GF180 `inv_1`
`output_slew` control, not a permitted non-`inv_1` case. Work stopped at the
required identity check. Neither `evidence`, `run`, nor `candidate` was
invoked; ngspice was not run; no path equations or output-slew mechanism were
investigated; and no STA, extraction, oracle, tolerance, predicate, PDK,
fixture, skip, or RED expectation was changed.

Read-only identity commands, run from the repository root:

```sh
git log -1 --format='%H %s'
grep -R "36\.647893\|88\.196043" -n packages/pijl-silicon --exclude=OPEN-QUESTIONS.md
sed -n '3400,3455p' packages/pijl-silicon/OPEN-QUESTIONS.md
grep -n "DESIGN =" packages/pijl-silicon/oracle/extracted_sta_ngspice.py
cat packages/pijl-silicon/designs/inverter/v2/gf180mcu.json
```

Results: current SHA as above; `DESIGN` selects
`designs/inverter/v2/gf180mcu.json`; that design selects
`gf180mcu_fd_sc_mcu7t5v0__inv_1`; and the exact lower reference values occur in
the extracted-path GF180 inverter entry. `RUN-LOG.md` identifies binding
proctor directive `8c521df945de90f744e39c09f6a77938dda052f6` as prohibiting
further diagnosis or reproduction of these controls.

No product tests were run because there is no product delta and executing the
requested real comparison is forbidden. This is an evidence-only blocker, not
an implementation, timing-correction, acceptance, or parity result.
