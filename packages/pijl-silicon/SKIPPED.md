# Skipped checks

## OQ-017 — GF180 clkinv_1 Liberty STA versus ngspice comparison

- **PDK:** gf180mcu
- **Stage:** 5 (timing/STA)
- **Check:** Real ngspice delay comparison for GF180 `clkinv_1`; the official result remains RED 0/4.
- **Reason:** Liberty tables (PDK vendor characterization) vs ngspice open-model transistor sim of the same cell disagree; our STA matches OpenSTA exactly; ruled out: arc keying, slew derate, corner temperature, PWL shape, DFF UIC.
- **Evidence:** The exact OpenSTA/installed-Liberty agreement tests, including `test_gf180_clkinv_lookup_matches_independent_decimal` and the graph-boundaries diagnostic, are retained. The ngspice comparison, decks, tolerances and RED 0/4 result are unchanged. Proctor directive `d0802dcf22` authorizes this skip and stopping further OQ-017 diagnosis; it does not make the disagreement pass.
- **Reviewer:** silicon-audit/9c2b (different role).
- **Score penalty:** -10 points.
