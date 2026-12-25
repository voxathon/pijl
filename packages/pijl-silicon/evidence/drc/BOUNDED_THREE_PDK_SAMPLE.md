# Bounded three-PDK DRC sample — 2026-12-17

Baseline: exact main `0138811a59a2a2c608524b03942c8df433426a12`.
Environment: `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`, run from
`packages/pijl-silicon`; comparisons used `oracle/compare_cell_drc.py
--pdk-root /opt/pdks` unchanged. This is a bounded installed-cell sample,
not all-cell/all-rule parity or Stage-1 completion.

## Reproduction and correction

The strict baseline command

```
uv run --no-project --with numpy python oracle/compare_cell_drc.py \
  --pdk-root /opt/pdks sky130 sky130_fd_sc_hd__xor2_1
```

reported agreement, count agreement and location agreement true: 14 Magic
and 14 pijl violations (`LU.2=6`, `LU.3=7`, `nwell.4=1`), with no
Magic-only or pijl-only locations. Baseline `tests/test_drc.py` was 115
passed.

An 18-cell baseline sample found one new IHP mismatch:
`sg13g2_mux4_1` had one pijl-only `M1.c1#4` at
`[7095,2945,7255,3105]`. Installed IHP `ihp-sg13g2-drc.tech` checks
`surround pdc,psc/m1 *m1,rm1 50 0 directional`; installed `ihp-sg13g2.tech`
declares `contact pdc CONT 20,45,60,70` on m1. The raw M1 box
`[7010,2900,7255,3150]` is 45 nm short in one direction, whereas the
source-declared `pdc/m1` contact image is `[7095,2895,7255,3155]`.
`_directional_contact_outer` had incorrectly rejected grouped exact
`contact/plane` selectors. It now accepts an exact grouped selector or a
named member contact, while retaining contact and outer-plane filtering.

Focused regressions cover the raw fail-closed negative, positive pdc/m1 and
psc/m1 images, and wrong-contact/wrong-plane negatives. The installed mux4
test asserts the exact raw violation and exact contact image. No PDK,
oracle, tolerance or geometry source was changed.

## Final strict comparison results

All 18 commands returned zero with valid Magic and pijl results.
Each GF180 case below had 0/0 violations. Counts are Magic/pijl;
`agreement=true` also requires exact source-rule and nanometre-location
multisets to agree.

| PDK | Cell | Counts | Disposition |
|---|---|---:|---|
| gf180mcu | `gf180mcu_fd_sc_mcu7t5v0__inv_1` | 0/0 | agreement |
| gf180mcu | `gf180mcu_fd_sc_mcu7t5v0__nand2_1` | 0/0 | agreement |
| gf180mcu | `gf180mcu_fd_sc_mcu7t5v0__addf_1` | 0/0 | agreement |
| gf180mcu | `gf180mcu_fd_sc_mcu7t5v0__mux4_1` | 0/0 | agreement |
| gf180mcu | `gf180mcu_fd_sc_mcu7t5v0__dffq_1` | 0/0 | agreement |
| gf180mcu | `gf180mcu_fd_sc_mcu7t5v0__xor2_2` | 0/0 | agreement |
| sky130 | `sky130_fd_sc_hd__inv_1` | 5/5 | agreement |
| sky130 | `sky130_fd_sc_hd__nand2_1` | 7/7 | agreement |
| sky130 | `sky130_fd_sc_hd__a2111o_1` | 16/16 | agreement |
| sky130 | `sky130_fd_sc_hd__mux4_1` | 55/47 | **RED: 24 Magic-only, 16 pijl-only locations** |
| sky130 | `sky130_fd_sc_hd__dfxtp_1` | 38/31 | **RED: 14 Magic-only, 7 pijl-only locations** |
| sky130 | `sky130_fd_sc_hd__xor2_2` | 27/27 | agreement |
| ihp-sg13g2 | `sg13g2_inv_1` | 0/0 | agreement |
| ihp-sg13g2 | `sg13g2_nand2_1` | 0/0 | agreement |
| ihp-sg13g2 | `sg13g2_a21o_1` | 0/0 | agreement |
| ihp-sg13g2 | `sg13g2_mux4_1` | 0/0 | agreement after correction; baseline 0/1 |
| ihp-sg13g2 | `sg13g2_dfrbp_1` | 0/4 | **RED: 4 pijl-only locations** |
| ihp-sg13g2 | `sg13g2_buf_16` | 0/0 | agreement |

The three remaining REDs and their counts were already present in the
baseline sample. They are preserved without normalization or tolerance
changes. The strict sky130 xor2 comparison remained 14/14 after the fix.
Final focused suite: **117 passed**. No all-cell/all-rule or Stage-1 claim.

## Follow-up: CIF presence tiles on current main

Base: `c001aa1fb692cffd14e952757bb6a4b69d986afa`, containing the
previously handed-off `d8d5e7c266` directional-selector correction.

The remaining LU-only mismatch was caused by replacing Magic's generated CIF
error tiles with connected-component bounding boxes.  The bounded correction
in this follow-up reports horizontal CIF strips, vertically joined where the
scan preserves equal x coordinates.  No rule values, tolerances, PDK data,
or oracle code changed.

Focused regression:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest -q tests/test_drc.py
# 118 passed
```

Exact-location controls after the correction:

* sky130 mux4: **55 Magic / 61 pijl**, `agreement=false`,
  `location_agreement=false`.  The former 24 Magic-only and 10 pijl-only LU
  locations are all gone: both now report 26 LU.2 and 28 LU.3.  The remaining
  RED is the preserved group of five licon.5c and one licon.8a pijl-only
  contact diagnostics.
* sky130 dfxtp: **38 / 38**, `agreement=true`,
  `location_agreement=true`; zero Magic-only and zero pijl-only locations.
* ihp-sg13g2 dfrbp: **0 / 4**, `agreement=false`,
  `location_agreement=false`; the four existing pijl-only Act.c locations are
  unchanged.
* gf180mcu inv_1 DRC-only control: **0 / 0**, `agreement=true`,
  `location_agreement=true`.  No output-slew work was performed.

These are bounded standard-cell samples, not stage, full-PDK parity, freeze,
or proctor-sign-off claims.
