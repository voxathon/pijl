# Bounded non-forbidden STA evidence (sta/036f)

Source base: `0aba6bbcc2393e869843b77ceae393646fd7c002`.
This is raw acceptance evidence, not a frozen oracle, stage/parity claim or
PROCTOR SIGN-OFF. No tolerance or engine source was changed.

The non-forbidden GF180 NAND2/A1 and IHP NAND2/A paths compare pijl STA to
independent ngspice transient observations of the actual extracted devices and
RC trees. All 12 selected Liberty table lookups report `extrapolated=[]`.
The acceptance rule is relative error <= 10% or absolute error <= 5 ps.
GF180 fails all six path-delay/output-slew/cell-delay metrics. IHP passes both
path-delay and both cell-delay metrics but fails both output-slew metrics.
These are observations only; no source-faithful correction was isolated.

The allowed sky130 inverter extracted-path oracle did not complete: ngspice
model-bin selection remains a probe failure. It must not be read as agreement.
sky130 NAND2 routing/RC was not bypassed; its missing physical `VGND` pin was
reported separately and the allowed inverter was used instead.

Reproduce from `packages/pijl-silicon` with the installed virtualenv and
`PDK_ROOT=/opt/pdks`, using `src/pijl_silicon/sta/evidence/sta036f/probe.py`.
The script's actions are `build`, `reference`, `compare`, or `all`; sky130 uses
`STA_DESIGN=inverter`. Full absolute evidence paths in JSON identify the run.

Focused table-domain/extrapolation test: 1 passed, 70 deselected in 10.32 s.
Full owned suite at this base: 70 passed, 1 failed in 35.49 s. The failure is
the existing sky130 routed-NAND2 missing-physical-VGND validation and was
reproduced without changing it; it is not waived here.
