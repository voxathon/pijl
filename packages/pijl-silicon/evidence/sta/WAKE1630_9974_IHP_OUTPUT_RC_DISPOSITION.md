# Wake1630 sta/9974 IHP NAND2 output-RC disposition

EVIDENCE-ONLY / NOT READY. No stage, parity, convergence, freeze, score,
readiness or sign-off claim is made. This note does not diagnose or reproduce
the parked GF180 inv_1 case. It changes no product, test, PDK, oracle, fixture,
score, RUN-LOG or historical evidence file.

## Reproduction and immutable inputs

Inspected exact main `7f32e190f2b43dc932f3641a3e39291c8d943344`.
The previously accepted versioned probe was used unchanged:
`evidence/sta/runs/sta036f/ihp-liberty-source-v4/probe.py`, SHA256
`2cb50c69b7d06788a87a1f30ed31ee447351d47d0e16e76ca7551ac6b204d81f`.
From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`,
`PYTHONDONTWRITEBYTECODE=1`, `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`,
and `UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/sta9974-env`:

```
uv run --no-project --with numpy python \
  evidence/sta/runs/sta036f/ihp-liberty-source-v4/probe.py \
  "$XDG_CACHE_HOME/sta9974/current" \
  7f32e190f2b43dc932f3641a3e39291c8d943344 all ihp-sg13g2
```

The IHP installation resolves to Ciel version
`e73adb4045731ddec21634146d536380057f6a26`. The fresh artifact ledger is:

| artifact | SHA256 |
|---|---|
| aligned-rc.json | `db437c8ed6d68f7b939f587a7f2483a40d6b0620630269109b6f60455326cb8e` |
| extracted.spice | `f2996d0ea70cf93db2cac825a1e9acc76c065a29af0fdad5a2417c2ea4b70ae1` |
| rc.json | `40f94a0ad8a974b80c35ee721a2a890c38757d432d41480f91179a9d511784a8` |
| routed.gds | `6d4ceb39756b37c10144c5cc766b4a7263c0d08aedd6c359eb452d19706aeed5` |
| sta.json | `6959c63d53908df84610bb99d0de5eb37c2c2d8a355e52b06b42897d6bd90105` |

`routed.gds` extraction completed, ngspice returned zero, both candidate and
reference were valid, and `comparison.json.agree` remained false. The fresh
selected A-pin metrics are:

| input edge / output edge | metric | STA | same-artifact ngspice | signed error |
|---|---|---:|---:|---:|
| rise / fall | path delay (ps) | 36.605809498507114 | 32.43237370959136 | +4.173435788915754 |
| rise / fall | output slew 30/70 (ps) | 20.244890380758575 | 12.385898842698566 | +7.858991538060009 |
| rise / fall | cell delay (ps) | 31.64121744908502 | 32.43108941113452 | -0.789871962049500 |
| fall / rise | path delay (ps) | 27.567482635201614 | 26.104319847602678 | +1.463162787598936 |
| fall / rise | output slew 30/70 (ps) | 18.977060639972412 | 9.206580149069607 | +9.770480490902805 |
| fall / rise | cell delay (ps) | 23.742352099920666 | 26.103025882937626 | -2.360673783016960 |

The unchanged tolerance is max(5 ps, 10%). The two output-slew comparisons are
RED; path/cell delay comparisons pass at that tolerance. No extrapolation was
used. These values intentionally differ slightly from historical `sta/d1e8`
because this is a fresh run of current main; historical numbers were not edited.

## Physical cause investigation

The selected output is `__port/nand2/3/0`. Both STA and the deck consume the
same six extracted output nodes, five output edges and the same 1 fF `y` load.
The output root is `nand2/4.Y` (`n19` in the deck), and the external `y` node
is `n14`. Total output-tree resistance is 19.97285 ohm. Raw output capacitance
is 0.299844693195639 fF. The two source coupling records at `p3` total
0.024776803410010227 fF; STA applies its declared conservative 2*abs(C) bound,
adding 0.049553606820020454 fF. Thus:

```
STA output load = 1 + 0.299844693195639 + 0.049553606820020454
                = 1.349398300015659454 fF.
```

The receiver/output-load accounting is therefore not missing a 1 fF receiver
or selecting another net. The external capacitance in the deck is at the same
`n14` terminal as STA's `y`; raw extracted C and coupling C are present at the
same nodes.

The small output-tree RC cannot explain the large slew discrepancy. Reading the
fresh waveform gives cell-output-to-port 50% delay differences of -0.001640790 ps
(falling output) and -0.001640080 ps (rising output). Their 20/80 slew values
are 19.402050108939804 versus 19.402052423370606 ps and 15.105659692353399
versus 15.105748401065307 ps respectively. This is a wire-level difference of
about 0.0023 ps and 0.000089 ps, not a multi-picosecond missing Elmore effect.
STA consequently emits no output wire arc for these zero-delay terminals.

Installed IHP Liberty declares slew thresholds 20/80 and derate 1. STA's cell
arc table values are 20.914665986300374 ps (falling output) and
15.750166913392077 ps (rising output). The selected B-pin arcs reported to the
port are 20.244890380758575 and 18.977060639972412 ps. The accepted diagnostic
re-measures the same A-pin waveforms at 20/80 and gives 19.402052423370606 and
15.105748401065307 ps; all six source-domain comparisons pass unchanged
tolerance. This confirms the previously reported protocol-domain explanation
but, by itself, was not treated as a physical investigation.

## Same-artifact numeric controls

Two temporary deck controls were created only under `$XDG_CACHE_HOME`; neither
PDK nor frozen evidence was changed. `noextra.cir` removes only
`CLOAD_y n14 0 1e-15`. `nocouple.cir` removes only the thirteen `C_COUPLE_*`
records. Both use the same transistor include, extracted devices, RC nodes,
stimulus, 0.05 ps transient step and ngspice measurement implementation. Both
ngspice runs returned zero.

| same-artifact control | output edge | path delay ps | cell delay ps | 20/80 slew ps | 30/70 slew ps |
|---|---|---:|---:|---:|---:|
| full deck | fall | 32.43237370959136 | 32.43108941113452 | 19.402052423370606 | 12.385898842698566 |
| no external 1 fF | fall | 27.906032352561276 | 27.904747746993163 | 14.466370556453848 | 8.868368990153707 |
| no coupling records | fall | 32.254868153143946 | 32.25365590911113 | 19.267491592160876 | 12.298886742957098 |
| full deck | rise | 26.104319847602678 | 26.103025882937626 | 15.105748401065307 | 9.206580149069607 |
| no coupling records | rise | 25.987159948985493 | 25.985948537136238 | 15.039471060934718 | 9.166623618366260 |

The no-external falling-output control shows that the declared 1 fF load is
physically material (20/80 slew -4.935681866916758 ps). The no-coupling
controls show only -0.134560831209730 ps and -0.066277340132589 ps at 20/80.
Removing coupling is therefore neither an explanation nor a justified fix for
errors of +7.858991538060009/+9.770480490902805 ps in the 30/70 comparison.

Exact STA controls on the same `aligned-rc.json` likewise show the small,
explicit Miller effect rather than an RC identity error:

| STA control | output load fF | rise slew ps | fall slew ps |
|---|---:|---:|---:|
| full | 1.3493983000156595 | 18.97706063997241 | 20.244890380758576 |
| no coupling | 1.2998446931956391 | 18.77896500453990 | 19.975618095201288 |
| no external 1 fF, retain coupling | 0.3493983000156595 | 14.989704112764823 | 14.816851043486857 |
| no external 1 fF and no coupling | 0.2998446931956391 | 14.791597222480096 | 14.547570844632242 |

The full-minus-no-coupling STA slew differences are only 0.19809563543251 ps
(rise) and 0.26927228555729 ps (fall). Replacing the declared conservative
Miller bound with the reference's actual switching waveform would be a model
semantic change, not a source-faithful correction of missing output RC.

## Disposition and next owner

No narrow product correction is independently justified. The selected output
net, its receiver load, all raw/coupling capacitance and its tiny wire RC are
consistent between STA and the same-artifact deck. The residual output-slew RED
is explained by the source-declared 20/80 versus probe 30/70 measurement domain;
the remaining source-domain differences pass the existing tolerance. Changing
thresholds, dropping the 1 fF load, or zeroing/weakening the explicit Miller
bound would hide source facts or fit the comparison.

**No product delta and no test expectation change.** No owned NON-SLOW suite
was run because no product or test delta exists. The accepted reproduction and
focused physical controls above are the complete bounded verification for this
evidence-only disposition. `git status --short` contained only this new note
before commit.

Next actionable owner: **silicon-oracle** (or a different-role reviewer chosen
by the orchestrator) should decide whether the non-frozen public IHP comparison
should expose a separate source-Liberty 20/80 slew metric while retaining the
historical 30/70 RED byte-identically. Any such protocol work must remain
outside STA and must not alter frozen oracle/fixtures. If a future STA owner
claims a physical RC bug instead, it must first provide a same-artifact case
where output wire delay/slew materially differs between `nand2/4.Y` and `y`;
this NAND2 artifact does not.
