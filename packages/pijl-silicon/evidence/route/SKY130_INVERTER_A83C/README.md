# Wake1125–1132 sky130 inverter/v2 seed0 bounded met1 geometry

**Disposition: EVIDENCE-ONLY NOT READY.** Base: main `42126a2fe938b2f8a2018cc346518f2a7133acef`.
Product, tests, IO, oracle and fixtures are restored byte-identically. No
Magic or netgen process was launched in this assignment (Wake1130 directive).
Only route-owned met1.2/met1.6 geometry was investigated; parked GF180
ripple4 and route/9f07 were not touched.

## Exact baseline reproduction

Command (from `packages/pijl-silicon`, `PDK_ROOT=/opt/pdks`):

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src uv run --no-project --with numpy \
  python -m pijl_silicon.cli route designs/inverter/v2/sky130.json \
  --pdk sky130 --seed 0 --def evidence/route/SKY130_INVERTER_A83C/repro/routed.def \
  --json evidence/route/SKY130_INVERTER_A83C/repro/routed.json \
  --gds evidence/route/SKY130_INVERTER_A83C/repro/routed.gds
```

Status 0. GDS SHA256 is exactly
`76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b`,
reproducing 0cc5. DEF SHA256 `e3edeb38d6748d63d034a9aa9246044075870de0a6d927e535f979a4a428c5b0`.
The published 0cc5 full-Magic result is 15 = 5 met1.2 + 5 met1.6 +
2 LU.2 + 2 LU.3 + 1 nwell.4. The independent current local `drc_path`
control reports 8 = 3 met1.6 + 2 LU.2 + 2 LU.3 + 1 nwell.4. Its input
met1.6 boxes are `(0,3840,375,3980)`, `(85,3795,375,3840)`,
`(85,3980,375,4025)` in GDS nm; all value 78600 nm², limit 83000 nm².
No Magic spacing boxes were reclassified as local-DRC findings.

Baseline control:

```
uv run --no-project --with numpy --with pytest python -m pytest -q \
  -p no:cacheprovider tests/test_route.py -k 'not slow' --tb=short
```

Result: **58 passed, 25 deselected in 21.20s**.

## One bounded source-faithful hypothesis and measurements

Tech LEF facts: sky130 met1 `AREA 0.083`; selected L1M1_PR met1 rectangle
is 0.290 x 0.230 µm = 0.0667 µm². Input connected met1 area is 78600 nm².
Candidate 1 parsed LEF AREA and symmetrically extended the selected via's
under-area metal landing, leaving cuts unchanged. This is generic LEF-derived
geometry, not a design/hash/coordinate exception.

Candidate 1 GDS `candidate/routed.gds`, SHA256
`b6a98fcd0ba2ebe96fa9687c37bbce648289c932ce903cb32a7f3effd2d330e9`.
Local DRC improved from **8 to 5**: all **3 met1.6 removed**; no local
met1.2 appeared; remaining 5 = 2 LU.2 + 2 LU.3 + 1 nwell.4. Magic was not
rerun, so no claim is made about its 5 met1.2 + 5 met1.6 findings.
Candidate 1 non-slow controls: **57 passed, 1 failed, 25 deselected in
21.15s**. Failure: `test_gf180_nand2_seeded_path_root_strict_gds_rc`,
`net __port/nand2/3/0: via landing identity mismatch` (extraction requires
fixed via-master identity). Candidate 1 is rejected.

Candidate 2 preserved fixed masters and tried a separate connected landing
wire. Non-slow controls **58 passed, 25 deselected in 19.96s**, but output
GDS remained byte-identical `76c3da1d...` and local DRC remained **8 with
3 met1.6**. Hypothesis rejected.

Candidate 3 normalized the shared via-master geometry so writer and strict
extractor would see the same physical master. It regressed non-slow controls
to **52 passed, 6 failed, 25 deselected in 22.04s** (new RouteError failures,
including GF180 nand2, sky130 composite supply, and all three
seed-rotated path controls). Hypothesis rejected; source restored.

Focused slow selection was also run during triage and had **4 failed,
79 deselected in 10.77s**: both real sky130 between-track cases and two
mapped inverter cases report actual 4 nets vs expected 2 after explicit
supplies. These are pre-existing supply-count REDs, not evidence for or
against the geometry candidates; no test was edited.

No READY source increment exists. Numeric evidence and artifacts are kept;
product/tests are intentionally unchanged.
