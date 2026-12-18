# Skipped checks

## OQ-017 — GF180 clkinv_1 Liberty STA versus ngspice comparison

- **PDK:** gf180mcu
- **Stage:** 5 (timing/STA)
- **Check:** Real ngspice delay comparison for GF180 `clkinv_1`; the official result remains RED 0/4.
- **Reason:** Liberty tables (PDK vendor characterization) vs ngspice open-model transistor sim of the same cell disagree; our STA matches OpenSTA exactly; ruled out: arc keying, slew derate, corner temperature, PWL shape, DFF UIC.
- **Evidence:** The exact OpenSTA/installed-Liberty agreement tests, including `test_gf180_clkinv_lookup_matches_independent_decimal` and the graph-boundaries diagnostic, are retained. The ngspice comparison, decks, tolerances and RED 0/4 result are unchanged. Proctor directive `d0802dcf22` authorizes this skip and stopping further OQ-017 diagnosis; it does not make the disagreement pass.
- **Reviewer:** silicon-audit/9c2b (different role).
- **Score penalty:** -10 points.

## GF180 extracted-STA inv_1 output_slew versus ngspice comparisons

- **PDK:** gf180mcu
- **Stage:** 5 (timing/STA)
- **Check:** The two real extracted-path ngspice `output_slew` comparisons for GF180 `inv_1`; both remain RED: fall 83.57973820733774 versus 73.29578591341004 ps and rise 201.2616757047231 versus 176.39208551942406 ps.
- **Reason:** The pinned sources do not identify the Liberty characterization recipe needed to relate its tables to the independent deck's LVS/PEX device view, effective load, and stimulus. Proctor directive `8c521df945` (2026-12-17) authorizes this skip and stops further diagnosis/reproduction; it does not make either comparison pass.
- **Evidence:** Exact provenance blocker `5efa8fad60b98e3fc6cfaad3a1157d2b5102823b` (oracle/b21d) records the installed/upstream pins, positive timing and normalized-driver-waveform source-continuity controls, negative packaging-metadata control, and missing characterization recipe. Existing controls retain valid candidate/oracle results, in-bounds Liberty lookups, the explicit Magic-PEX junction cards, and the unchanged RC/deck/tolerances. The comparisons, decks, thresholds, tolerances and both RED values are unchanged.
- **Reviewer:** silicon-audit (different role; independent review requested and pending).
- **Score penalty:** -10 points for this single entry covering both comparisons; the recorded skip count increases from 17 to 18, with all prior entries and penalties unchanged.
