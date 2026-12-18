# sta036f sky130 native-model resolution successor (v2)

Source base: `cf9d57b2fed909195f07d995ceb8f55ff5b08dd9`.
This is append-only, bounded evidence, not a stage/acceptance/parity/freeze/RV32E/score claim and not a PROCTOR SIGN-OFF. Historical `sta036f/probe.py`, `sta036f/README.md`, and `sta036f/sky130/*` are preserved byte-for-byte; `historical-sky130-sha256.txt` verifies them. No IHP successor, product code, PDK, fixture, design, score, tolerance, stimulus, or protected file was edited.

## Exact original RED and construction diagnosis

With the published balanced `.subckt/.ends` repair, an absolute-output-path invocation of the existing `sta036f/probe.py` reproduced the separate sky130 model-substitution failure. `reproduction-absolute/sky130-error.json` and `reproduction-absolute/sky130/ngspice.log` contain the actual result: undefined parameter `l`, followed by `Cannot compute substitute`. A first relative-output-path invocation independently failed because ngspice resolves the deck path relative to its working directory; that invocation evidence is retained under `reproduction/` and is not confused with the model RED.

Installed `tt` declarations include the native `sky130_fd_pr__nfet_01v8` and `sky130_fd_pr__pfet_01v8_hvt` wrappers and their bins. The extracted inverter uses those exact models, including HVT pMOS. The old probe instead copied ordinary-pfet/HVT-unaware bins out of wrapper scope, flattened `XM` into `M`, and left `l`/`w` expressions unresolved. Direct native-wrapper diagnostics further showed that `l=0.15u`/`w=...u` are unsuitable native-wrapper arguments here: ngspice does not select a model bin. Passing the numeric scaled wrapper arguments `l=0.15`/`w=...` preserves the extracted geometry and selects the installed bins. The successor therefore retains native wrappers, converts only the trailing-`u` `l`/`w` argument spelling, and copies no model bins. It does not use OSDI or `ng_nomodcheck` for sky130.

The exploratory diagnostics are retained, including failed attempts; only `diagnostics/direct-wrapper-unscaled/` is the minimal successful diagnostic (ngspice rc0, 40,020 rows). The successor controls and real run below are the authoritative result.

## Fail-closed controls

`outputs/controls.json` records one positive native-wrapper/numeric-geometry/balanced-nesting control and ten deterministic negative controls: unknown model, missing wrapper, missing `tt` include, missing `l`, invalid `w` unit, duplicate `l`, unexpected instance, unmatched `.ends`, unclosed `.subckt`, and mismatched named `.ends`. All ten negative controls were rejected. The resolver also requires exact model names, direct inclusion in installed `tt`, native four-terminal wrapper/device declarations, model-bin declarations, and native geometry/default parameter scope. The successor process exits nonzero on a family failure.

## Fresh real ngspice/STA result

`outputs/sky130/ngspice.log` completes with return code 0 and `No. of Data Rows : 40020`. `outputs/sky130/reference.json` and `comparison.json` contain full measurements. Physical/logical bindings remain `ports=[VGND,VPWR,Y,A,VNB,VPB]` and `{A:n0,VGND:vss,VNB:vnb,VPB:vpb,VPWR:vdd,Y:n5}`; observed nodes remain `{a:n0,i:n4,y:n5,zn:n10}`. The extracted/RC trees, stimulus, 30/70 slew measurement, 50% delay measurement, and relative-10%-or-absolute-5ps rule are unchanged. All selected table arcs have `extrapolated=[]`.

| input edge / output edge | metric | candidate | ngspice reference | candidate-reference | result |
|---|---|---:|---:|---:|---|
| rise / fall | path delay | 15.596880422685854 ps | 12.184478384444536 ps | +3.4124020382413173 ps | PASS |
| rise / fall | cell delay | 15.467503406431642 ps | 12.185444306303978 ps | +3.282059100127664 ps | PASS |
| rise / fall | output slew (30/70) | 9.068741815450952 ps | 3.5697902064358872 ps | +5.4989516090150645 ps | **RED** |
| fall / rise | path delay | 22.319266034965813 ps | 20.358312278138165 ps | +1.9609537568276475 ps | PASS |
| fall / rise | cell delay | 22.1898890187116 ps | 20.359279708765028 ps | +1.8306093099465734 ps | PASS |
| fall / rise | output slew (30/70) | 16.837418804009166 ps | 7.746241918538207 ps | +9.091176885470959 ps | **RED** |

`agree=false` is preserved. Four delay metrics pass; both slew metrics remain RED. No product engine/extraction defect is established by this probe. Installed `/opt/pdks/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib` declares 20/80 rise/fall slew thresholds, 50% delays, and slew derate 1. The smallest next owner is a **new append-only sta036f evidence threshold probe** using installed declarations, analogous to the separate IHP successor. This assignment deliberately does not rewrite the 30/70 semantics and stops here with evidence only.

## Reproduction and checks

From `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 STA_DESIGN=inverter \
  uv run --no-project --with numpy --with pytest python \
  evidence/sta/runs/sta036f/sky130-model-resolution-v2/probe.py \
  evidence/sta/runs/sta036f/sky130-model-resolution-v2/outputs \
  cf9d57b2fed909195f07d995ceb8f55ff5b08dd9 controls sky130
```

Then use the same command ending in `all sky130` instead of `controls sky130`.
Focused existing checks:

```sh
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_sta.py -k sta036f -q
# 4 passed, 73 deselected in 43.20s
```

See `MANIFEST.sha256` for exact artifact hashes and `handoff.json` for the machine-readable disposition.
