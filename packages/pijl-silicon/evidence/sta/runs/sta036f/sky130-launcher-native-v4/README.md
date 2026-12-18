# sta036f sky130 native-wrapper launcher successor (v4)

This is an **append-only evidence-launcher repair**, not physical acceptance.
Source revision: `0921676cf0bae71292b33f2c4e7d574e29ee86a2`.
Oracle handoff: `silicon-oracle/9652`, exact evidence tip `af2e4b166d`.
Published resolver: `sky130-model-resolution-v2/probe_model.py`, SHA256
`fc388b05913aa51321e534c4032f84b044f489627b5470ca66af403f93957713`.

## Exact reproduction

Run from `packages/pijl-silicon`. Absolute output paths are intentional because
the historical launcher constructs a relative ngspice deck path.

```sh
OUT="$(pwd)/evidence/sta/runs/sta036f/sky130-launcher-native-v4"
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
  uv run --no-project --with numpy --with pytest \
  python evidence/sta/runs/sta036f/probe.py \
  "$OUT/reproduction-base" 0921676cf0bae71292b33f2c4e7d574e29ee86a2 all sky130
```

The historical launcher catches the failure and exits 0; the underlying ngspice
return code is **1**. `reproduction-base/sky130/ngspice.log` and
`reproduction-base/sky130-error.json` report `Cannot compute substitute` at
netlist line 275. The copied ordinary-PFET bin evaluates
`mc_mm_switch*agauss(...)` with wrapper-local `l`, `w`, and `mult` outside the
native wrapper scope. This is deck construction, not installed-model
incompatibility and not an ngspice workaround.

The new launcher uses the published native-wrapper resolver without copying its
code, without copied bins, and without `ng_nomodcheck`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
  uv run --no-project --with numpy --with pytest \
  python evidence/sta/runs/sta036f/sky130-launcher-native-v4/probe.py \
  "$OUT/outputs" 0921676cf0bae71292b33f2c4e7d574e29ee86a2 all sky130
```

This runs nand2/v2 by default. Fresh ngspice return code is **0** and the fresh
waveform has **40020 data rows**. The exact deck SHA256 is
`da06f91a15c64cde42af6a81231144a01373e627aabf5e7d4687e65a6f4769ec`;
waveform SHA256 is
`e0788386928e8db1892ba363ff6ef449533bc83cf99bb174b7f378f4cbc7dc4c`.
The same extracted netlist is used by base and successor, SHA256
`5c738287bb919d5279bd97230262a2b89e41009ceba4988ab45bc58910d5ad94`.

`reproduction.json` records nine byte-identical physical artifacts between the
failed base and successful successor: placement DEF, routed DEF, route and
extraction JSON, extracted SPICE, raw and aligned RC, STA JSON, and routed GDS.
`meta.json` intentionally differs to record copied-bin versus native-wrapper
resolution and successor provenance.

## Unchanged physical disposition

Acceptance remains the historical **30/70 slew, 50% delay** domain with
**max(5 ps, 10%)** per-metric tolerance. `outputs/sky130/comparison.json` remains
`agree=false`: **five RED metrics and one passing metric**. The launcher checks
all six candidate/reference/residual/pass/tolerance values against the exact
fresh oracle-reproduced baseline; no RED is relabeled and no threshold domain is
selected opportunistically. All four delay results remain passing exactly as in
the historical six-metric comparison.

`outputs/sky130/declared-20-80-diagnostic-context.json` retains the separately
published inverter 20/80 characterization by value and source hash. It is
**diagnostic-only, inverter-only, and not nand2 acceptance**. Setting
`STA_DESIGN=inverter` explicitly runs the published inverter diagnostic path;
its two historical 30/70 REDs remain unchanged.

## Controls

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
  uv run --no-project --with numpy --with pytest \
  python evidence/sta/runs/sta036f/sky130-launcher-native-v4/probe.py \
  "$OUT/outputs" 0921676cf0bae71292b33f2c4e7d574e29ee86a2 controls sky130
```

All **44 controls pass**: 23 threshold declaration controls, the 10 published
native-resolver negative controls, and 11 deterministic wrapper/bin controls.
The added controls verify the installed ordinary-PFET wrapper's native `l`/`w`
forwarding and mismatch scope; diagnose detached-bin unresolved names; and
reject wrapper removal, parameter/forwarding removal, mismatch-expression
removal, copied-bin declarations/devices, `mc_mm_switch` overrides, and
`ng_nomodcheck`. They test construction only and do not change physical REDs.

No product, PDK, fixture, historical probe/deck/waveform/comparison, tolerance,
score, RUN-LOG, or sign-off artifact was modified. No Magic run or physical
acceptance claim is made.
