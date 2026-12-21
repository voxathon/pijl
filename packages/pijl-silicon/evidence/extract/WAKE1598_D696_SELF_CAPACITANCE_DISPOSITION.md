# Wake1598 d696 — whole-layout same-net sidewall self-capacitance

Status: **TESTED READY for different-role audit of the bounded product/test
correction**. This is not a claim that the entire owned suite is green, not a
Magic-parity claim, and not a stage, convergence, freeze, RV32E, score or
sign-off claim.

## Defect and correction

Baseline `023c9ef26819a6820b515b2660823fb3fe46f615` emitted a whole-layout
`Y -> Y` `li1` `defaultsidewall` capacitor of `2.851724137931034 aF` on the
installed `sky130_fd_sc_hd__inv_1`. A capacitor whose two terminals are one
electrical net has zero terminal potential difference. Independent Magic on
the identical installed GDS emitted no self-capacitor. The candidate adds the
missing distinct-net guard in `_sidewall_coupling`; it does not alter routed
RC, geometry, connectivity, PDK data, route/design artifacts or coefficients.
The focused regression retains an otherwise identical two-net positive control.

A preliminary one-net U-shaped routed-GDS probe was rejected before product
editing: Magic merged its endpoints with `equiv` and emitted no `cap`, so no
routed-RC correction was made. The product change is confined to the
whole-layout path.

## Exact same-artifact independent controls

`oracle/magic_cell_rc.py` was used unmodified with `PDK_ROOT=/opt/pdks`.
Raw machine-readable results are in the sibling
`WAKE1598_D696_SELF_CAPACITANCE_MAGIC.json`. The installed GDS SHA-256 values
are recorded there; Magic 8.3 revision 498 completed valid extraction and
SPICE output for all three cases.

| family | installed cell | baseline pijl self-caps | Magic self-caps | candidate pijl self-caps |
|---|---|---:|---:|---:|
| gf180mcu | `gf180mcu_fd_sc_mcu7t5v0__inv_1` | 0 | 0 | 0 |
| sky130 | `sky130_fd_sc_hd__inv_1` | 1 (`Y,Y,li1`, above) | 0 | 0 |
| ihp-sg13g2 | `sg13g2_inv_1` | 0 | 0 | 0 |

The differing distinct-net capacitor counts in the JSON are raw coverage
observations only; they are not normalized and are not a parity result.

## Commands and results

All test commands used `PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1
PYTHONPATH=src:oracle OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run
--no-project --with numpy --with pytest --with scipy python -m pytest -q -p
no:cacheprovider` from `packages/pijl-silicon`.

- Baseline non-slow `tests/test_extract.py`: **59 passed, 28 deselected in
  35.16s**.
- Baseline slow `-m slow tests/test_extract.py`: **3 failed, 25 passed, 59
  deselected in 126.80s**.
- Candidate focused `-k 'physical_sidewall_coupling or (magic and real and not
  routed_seed23)' tests/test_extract.py`: **7 passed, 80 deselected in 24.24s**.
- Candidate non-slow `tests/test_extract.py`: **59 passed, 28 deselected in
  35.53s**.
- Candidate slow `-m slow tests/test_extract.py`: **3 failed, 25 passed, 59
  deselected in 122.16s**.

The same three failures occurred before and after this two-line executable
correction and assert superseded sky130 v1 `VGND/VPWR/VNB/VPB` wrapper public
interfaces, while current product and the passing sky130 v2 control use
`VSS/VDD/Y/A`: `test_real_routed_wrapper_multipdk_public_ports_and_rc[sky130]`,
`test_real_sky130_routed_inverter_devices_vias_and_rc`, and
`test_real_sky130_routed_nand2_keeps_both_gate_nets_separate`. They are
reported, not hidden, retried into a claim, or modified by this correction.

`git diff --check` was clean before the checkpoint commit. Product checkpoint:
`78b7f9c08393fb51f09d8538057c682a38079c9b`.
