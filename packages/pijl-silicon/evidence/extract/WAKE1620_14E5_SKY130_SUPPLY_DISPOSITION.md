# Wake1620 14e5 — sky130 routed wrapper supply interface

Status: TESTED READY candidate for different-role audit of exact branch tip
`975a88842a` (parent checkpoint `41c5871dcb`). This is a bounded extraction
correction, not a stage, parity, convergence, freeze, or sign-off claim.

## Baseline and decision

On inherited tip `d963890b94089bfea191e45973e35cf6b3b1f13d`, the unfiltered
owned suite reproduced exactly three failures: sky130 inverter v1, gf180 v1,
and sky130 nand2 v3 expected `VGND/VPWR/VNB/VPB` but produced `VSS/VDD/Y/A`.
The defect is extraction-owned: `extract/multipdk.py` inferred aliases from
Liberty primary supply classes and collapsed physical rails and wells without
an explicit `design.supplies` declaration. LEF POWER/GROUND classes are not
an electrical short declaration.

Same-artifact physical controls used the installed read-only PDK at
`/opt/pdks/sky130A` and Magic through the existing independent
`physical_lvs_ladder.py` workflow (no oracle or PDK edits):

* sky130 nand2 v3 routed GDS Magic extraction emitted the wrapper interface
  `A B Y VGND VPWR VNB VPB`; its devices retained VNB and VPB separately.
* sky130 inverter v1 Magic emitted `A Y VGND VPWR VNB VPB`.
* Installed `sky130_fd_sc_hd.cdl` declares inv_1 as
  `A VGND VNB VPB VPWR Y`, with `MMIN1 Y A VGND VNB` and
  `MMP1 Y A VPWR VPB`.

## Narrow correction

The candidate removes the implicit Liberty alias helper and its use at the
one-instance sky130 wrapper boundary. It preserves physical rail/well names
and device terminals. Existing explicit `design.supplies` normalization and
all non-sky130 behavior remain. The v2 test's former implicit-merge
expectation was corrected to the six-terminal physical interface; explicit
supply-binding tests remain in force.

The dependent RC test now finds the output by physical net name instead of a
rail-dependent list position. Its independent GDS equations distinguish the
bend's effective resistance width (0.14 um) from the non-overlapping
capacitance rectangle width (0.07 um), while retaining the exact total-C
control. No production RC code was changed.

## Reproduction

From `packages/pijl-silicon`, with
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`
and `uv run --no-project --with numpy --with pytest --with scipy python -m pytest -q -p no:cacheprovider`:

* Baseline `tests/test_extract.py`: **3 failed, 84 passed** (the three
  inherited interface failures).
* Candidate focused six interface/explicit-supply controls: **6 passed**.
* Candidate `tests/test_extract.py::test_real_sky130_routed_inverter_devices_vias_and_rc`:
  **1 passed**.
* Candidate full `tests/test_extract.py`: **87 passed in 196.76s**.

The two owned product/test paths plus this evidence file are the only intended
changes. Frozen oracle, PDKs, protected files, route/c4df work, parked GF180
ripple4 seed23, and inv_1 slew were not touched.
