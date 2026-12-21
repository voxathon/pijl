# Wake1558 sta/d1e8 fresh IHP dual-domain result

EVIDENCE-ONLY / NOT READY. No stage, parity, convergence, freeze, RV32E,
score, physical-acceptance or sign-off claim is made. The historical
comparison, references, tolerances and all pre-existing STA product/test
files remain unchanged.

## Exact revision and fresh control

Baseline: b3fde4eec6cf5222bdccf9346b024cae186729a2.
Baseline checkpoint: 895fee2b0e. Result revision is recorded by the commit
containing this file.

From packages/pijl-silicon, with PDK_ROOT=/opt/pdks, PYTHONPATH=src,
PYTHONDONTWRITEBYTECODE=1 and single-threaded BLAS/OpenMP:

    uv run --no-project --with numpy python evidence/sta/runs/sta036f/ihp-liberty-source-v4/probe.py /tmp/sta-d1e8-ihp-v4 ihp-sg13g2

The unchanged versioned v4 probe generated a fresh real-IHP extracted
nand2/v2 path and fresh ngspice waveform. The 40020-row waveform SHA256 was
c983c6d0666769aaa5891d364dfbf9578ff430048e953db99cb119dd3fb954c0. The
aligned RC SHA256 was db437c8ed6d68f7b939f587a7f2483a40d6b0620630269109b6f60455326cb8e.
The installed Liberty SHA256 was 7677a8918689f452e80405ad16a83e744709342574f2aedcc507c2758986b396;
the recorded Ciel PDK hash was e73adb4045731ddec21634146d536380057f6a26.
The installed header declares rise/fall 20/80 slew thresholds and unit slew
derate. ngspice returned zero.

The temporary root is intentionally not a committed oracle fixture. /tmp is
wiped between shell calls; the exact immutable versioned probe and hashes
above are the reproduction record.

## Preserved historical RED and source-domain diagnostic

The unchanged tolerance remains max(5 ps, 10% of reference). Values below
are ps. Delay values are cell delay; path delays also passed and are listed
in the next table.

| input transition | STA output slew | historical 30/70 | same-wave Liberty 20/80 | historical result | source-domain result |
|---|---:|---:|---:|---|---|
| fall | 18.977060639972412 | 9.206580149069607 | 15.105748401065307 | RED | fit |
| rise | 20.244890380758576 | 12.385898842698566 | 19.402052423370606 | RED | fit |

| input transition | STA cell delay | ngspice cell delay | STA path delay | ngspice path delay | both domains |
|---|---:|---:|---:|---:|---|
| fall | 23.742352099920666 | 26.103025882937626 | 27.567482635201614 | 26.104319847602678 | fit |
| rise | 31.64121744908502 | 32.43108941113452 | 36.605809498507114 | 32.43237370959136 | fit |

Thus the historical protocol retains exactly two failures,
fall.output_slew_s and rise.output_slew_s. The source-domain diagnostic has
zero errors for all six metrics. This is not a relabeling of the historical
RED and does not make a physical acceptance claim.

## Focused and non-slow verification at this result

The same environment was used with uv run --no-project --with numpy --with pytest.

- Focused real-IHP test:
  python -m pytest -q -p no:cacheprovider tests/test_sta.py::test_sta036f_ihp_source_threshold_control_does_not_fit_30_70_references --tb=short
  returned 1 passed in 23.91s.
- Permitted non-slow selection:
  python -m pytest -q -p no:cacheprovider tests/test_sta.py -m 'not slow' -k 'not output_slew and not gf180_inv_extracted' --tb=short
  returned 33 passed, 52 deselected in 26.73s.

The explicit exclusions avoid the binding-proctor parked GF180 inv_1
output_slew case. That case was not run. No IHP test was excluded.

## Exact blocker and ownership

There is no demonstrated numerical STA correction to retain: model.py
already uses the installed source Liberty thresholds and derate for output
slew, and the fresh same-wave source-domain control fits without changing
its tables, graph or delays.

The remaining RED is produced by the comparison/oracle measurement protocol:
oracle/extracted_sta_ngspice.py measures output slew at fixed 30/70 percent,
and evidence/sta/runs/sta036f/probe.py measure() repeats that fixed-domain
measurement. Any change to that protocol belongs to silicon-oracle and the
silicon-sta-evidence owner of the versioned probe lineage, with normal
independent review. This role does not own either path. A new product
sta/measure.py API was attempted but refused by the write-scope guard; it
was removed at the canonical worktree path, never executed, never imported
and is not present in the result.

Next experiment for the owning roles: in a new append-only diagnostic
protocol, select the exact installed Liberty output-edge threshold
declaration and fail closed if absent or duplicated; measure the fresh
ngspice waveform in that domain. Preserve the existing 30/70 artifacts and
REDs unchanged. Do not fit the table model to the 30/70 residual.
