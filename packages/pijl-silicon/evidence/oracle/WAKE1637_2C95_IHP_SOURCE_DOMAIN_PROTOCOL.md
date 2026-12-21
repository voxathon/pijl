# Wake1637 bounded IHP public source-domain slew protocol disposition

**EVIDENCE-ONLY / NOT READY.** This note makes no stage, parity, convergence,
physical-acceptance, freeze, score, RV32E, readiness or PROCTOR SIGN-OFF claim.
It does not relabel either historical RED and does not change a threshold or
tolerance. The parked GF180 `inv_1` output-slew case was not run or diagnosed.

Inspected exact main `92c06d575a8e10d4d589d3dd65d374fa84d214c4`, including
`evidence/sta/WAKE1630_9974_IHP_OUTPUT_RC_DISPOSITION.md` and the accepted
`sta036f/ihp-liberty-source-v4` source-threshold controls it names.

## Determination

The correct source-domain output-slew measurement for this IHP NAND2
comparison is the **installed Liberty-declared 20/80% interval at the observed
output port**, with 50% input/output delay crossings and no additional derate
applied to the directly measured waveform. The STA candidate remains its
existing Liberty transition-table result after the declared unit derate:

```
candidate output_slew_s = transition_table_s * 1.0
reference output_slew_s = abs(t_y(VDD * 0.80) - t_y(VDD * 0.20))
```

This is a measurement-domain statement, not a new acceptance rule. The public
evidence must retain the complete historical 30/70 comparison, including both
`output_slew_s` REDs, and expose the 20/80 result only under its existing,
separately named `liberty_declared` / `diagnostic_only_not_acceptance`
protocol. The two domains are two measurements of the same waveform; neither
may be derived from the other, selected per metric, or used to rewrite the
other's verdict.

**No new deterministic public comparison/probe is warranted.** The existing
versioned v4 probe already supplies the deterministic build, real-ngspice
reference, same-wave dual-domain measurements, provenance hashes, complete
historical comparison, separate source-domain diagnostic and fail-closed
controls. A second implementation would duplicate that evidence without
answering a new question and would create another protocol lineage to review.
The existing v4 probe is the appropriate non-frozen public diagnostic artifact;
it is not authorized to replace frozen acceptance material.

## Installed source declaration

Read-only inspection used:

```sh
LIB=/opt/pdks/ihp-sg13g2/libs.ref/sg13g2_stdcell/lib/sg13g2_stdcell_typ_1p20V_25C.lib
sha256sum "$LIB"
grep -nE '^\s*(input_threshold_pct_(rise|fall)|output_threshold_pct_(rise|fall)|slew_(lower|upper)_threshold_pct_(rise|fall)|slew_derate_from_library)\s*:' "$LIB"
readlink -f /opt/pdks/ihp-sg13g2
```

The Liberty SHA-256 is
`7677a8918689f452e80405ad16a83e744709342574f2aedcc507c2758986b396`.
The selected installed variant is `ihp-sg13g2`, typical corner
`typ_1p20V_25C`, Ciel hash
`e73adb4045731ddec21634146d536380057f6a26`, matching `pdks.lock`.
The source header declares, at the indicated lines:

| declaration | line | value |
|---|---:|---:|
| `input_threshold_pct_fall` | 44 | 50 |
| `input_threshold_pct_rise` | 45 | 50 |
| `output_threshold_pct_fall` | 49 | 50 |
| `output_threshold_pct_rise` | 50 | 50 |
| `slew_derate_from_library` | 51 | 1 |
| `slew_lower_threshold_pct_fall` | 52 | 20 |
| `slew_lower_threshold_pct_rise` | 53 | 20 |
| `slew_upper_threshold_pct_fall` | 54 | 80 |
| `slew_upper_threshold_pct_rise` | 55 | 80 |

The existing v4 selector requires exactly one textual declaration of every
field, header-parser origin, finite numeric values, ordered bounds, consistent
rise/fall slew domains and valid derate. It has no default 20/80 or 30/70
fallback. Its output-edge-specific thresholds and same-wave 50% delay equality
are explicit. The 25 committed controls all pass, including missing and
duplicate declarations, inconsistent edges, reversed/out-of-range/nonfinite
values, invalid derate, a ramp that distinguishes 20/80 from 30/70, and a
missing output crossing.

## Existing deterministic protocol and immutable evidence

The accepted executable inputs are:

| file | SHA-256 |
|---|---|
| `evidence/sta/runs/sta036f/probe.py` | `62a57a4a2d70759586cc3679eacd236b6b562233986f3612d16a3446815af9ea` |
| `evidence/sta/runs/sta036f/ihp-liberty-source-v4/probe.py` | `2cb50c69b7d06788a87a1f30ed31ee447351d47d0e16e76ca7551ac6b204d81f` |
| `evidence/sta/runs/sta036f/ihp-liberty-source-v4/thresholds.py` | `9f420d26646147585a8ae5eab99baa4b22da824eb0da4bc8b2d4d6d087ebb904` |

The committed v4 run is bound to source design
`designs/nand2/v2/ihp-sg13g2.json`, SHA-256
`1b9331ace5eddb1ae62bea031c094c7c353ac28e14bedb1a467f7bbb2a4e3aea`.
Its key input/output hashes are:

| artifact | SHA-256 |
|---|---|
| `reference.cir` | `0fcf4b94430cfb5f6b7c927383b10ad21364fc2ac46d124ca4bfd7e22283f09a` |
| `wave.dat` (40020 rows) | `adc64675f31579659fe1ee4d85a92b0bef22570a1ab010188b1b8853afcb2c11` |
| `aligned-rc.json` | `3f8439a8f49df0c4c1e4561c44f88503b3d8920a4f2c35dbfe67fd8012fafd0b` |
| `routed.gds` | `2a4d7bc76e7bb9e4e8ede05c4b9db64d2ac5ac4f38c470234bd6456da811603b` |
| `sta.json` | `2d77cd322c4f7faec407ae20e41fc8cb8ea061a3eaeef13bc37056d7a8493f7b` |
| `historical-30-70-comparison.json` | `e26f05c694ffde621f3379ecec8fa1179a959026506e549b3291ffb1440f24f0` |
| `liberty-declared-diagnostic.json` | `521a2b23d514d06ae988f932d76140a340e006dd63be9f3b8b58addc2fbbd666` |
| `same-wave-threshold-control.json` | `e0804942d4b419aff6459cc56652d8c71f71df5187f2c437275d0e5fea067dc0` |
| `summary.json` | `49ccd1ccce0cdf1f2dff40688c6e9924460b7fd3bd90d7a10aac5d49b26c7ae6` |
| `controls.json` | `17fc3bea0f20c26156f86f44294e0c163f219559e3f4ce080b4c30fd8a1bc033` |

These hashes belong to the committed v4 run. Later fresh runs have their own
input identities and must not be described by this waveform hash.

From `packages/pijl-silicon`, an exact fresh reproduction of that protocol on
the inspected source revision is:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
UV_PROJECT_ENVIRONMENT="$XDG_CACHE_HOME/oracle2c95/env" \
uv run --no-project --with numpy python \
  evidence/sta/runs/sta036f/ihp-liberty-source-v4/probe.py \
  "$XDG_CACHE_HOME/oracle2c95/v4-run" \
  92c06d575a8e10d4d589d3dd65d374fa84d214c4 all ihp-sg13g2
```

The corresponding controls-only command replaces the output path with
`$XDG_CACHE_HOME/oracle2c95/v4-controls` and `all` with `controls`.
These are the exact reuse commands identified by this investigation; this
bounded source/protocol review did not rerun ngspice or create a v5.

## Verification actually performed here

Read-only manifest verification was run from
`packages/pijl-silicon/evidence/sta/runs/sta036f/ihp-liberty-source-v4`:

```sh
sha256sum -c MANIFEST.sha256
```

Result: exit 0, **31/31 entries OK, zero failures**. This independently checks
the committed executable code, controls, decks, waveform and result bytes; it
is not a new simulation or physical-acceptance result.

The retained v4 source-domain diagnostic reports candidate/reference valid,
no errors, and all six metrics within the unchanged
`max(5 ps, 10% of reference)` criterion:

| input edge (output edge) | metric | STA (ps) | 20/80 reference (ps) | signed residual (ps) |
|---|---|---:|---:|---:|
| rise (fall) | output slew | 20.319964031981552 | 19.477021936622577 | +0.8429420953589731 |
| rise (fall) | path delay | 36.664795724214270 | 32.494196288391430 | +4.1705994358228400 |
| rise (fall) | cell delay | 31.699296372444020 | 32.492622628468700 | -0.7933262560246832 |
| fall (rise) | output slew | 19.032400996612687 | 15.150528829953414 | +3.8818721666592726 |
| fall (rise) | path delay | 27.608417703978496 | 26.146017102362130 | +1.4624006016163662 |
| fall (rise) | cell delay | 23.782035935022755 | 26.144434640473890 | -2.3623987054511337 |

The retained historical comparison still has exactly
`fall.output_slew_s` and `rise.output_slew_s` RED. Its summary SHA-256 above
also records `historical_red_relabelled: false` and
`physical_acceptance_claimed: false`. The newer sta/9974 same-artifact
physical controls independently leave that disposition unchanged.

## Owner and required outside decision

- **Existing evidence/protocol implementation owner:**
  `silicon-sta-evidence`, through the versioned `sta036f` lineage. No v5 is
  needed for the question investigated here.
- **Acceptance/public-protocol decision owner:** outside protocol owner/proctor
  **lanternfly**, via the orchestrator. If “public comparison” is intended to
  promote the diagnostic into acceptance/scoring, replace the frozen 30/70
  protocol, or modify frozen oracle behavior, lanternfly must explicitly make
  and record that decision through a new proctor review. This investigation
  cannot authorize it. Exposure of the already versioned diagnostic as
  evidence does not itself grant that authority.

**Concrete next owner:** the orchestrator should hand the existing v4 artifact
and this disposition to **lanternfly** only if an acceptance/public-protocol
revision is desired. Until then, `silicon-sta-evidence` should retain v4 as the
single non-frozen dual-domain diagnostic and preserve both historical REDs.
No OPEN-QUESTIONS append is needed: the existing source-domain evidence and
WAKE1562 disposition already record this same outside decision boundary, and
this review found no new incompatibility or unanswered technical question.
