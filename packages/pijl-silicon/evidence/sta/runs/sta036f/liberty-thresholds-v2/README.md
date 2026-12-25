# sta036f append-only Liberty-threshold successor (IHP only)

Base revision: `dbb22a983779683f79c11b468c9963d07f7b8f6a`.
This is a versioned measurement successor, not an edit to the historical probe
or evidence. It is not a stage, acceptance, parity, freeze, score, RV32E, or
PROCTOR SIGN-OFF claim.

`probe.py` imports the published historical `../probe.py` and reuses its build,
balanced-subcircuit validation, deck, stimulus, RC topology, physical/logical
port bindings, ngspice invocation, crossing interpolation, delay windows, and
comparison rule. The successor overrides only waveform threshold selection.
The comparison tolerance remains `max(5 ps, 10% * abs(reference))` for every
metric. The historical IHP 30/70 comparison remains RED. The separate sky130
model-substitution RED is not run, diagnosed, or changed here.

## Installed declarations

Pinned IHP Ciel hash: `e73adb4045731ddec21634146d536380057f6a26`.
Installed typical Liberty:
`/opt/pdks/ihp-sg13g2/libs.ref/sg13g2_stdcell/lib/sg13g2_stdcell_typ_1p20V_25C.lib`
SHA256 `7677a8918689f452e80405ad16a83e744709342574f2aedcc507c2758986b396`.

The library header declares, for both rise and fall:

- input delay threshold: 50%
- output delay threshold: 50%
- slew lower threshold: 20%
- slew upper threshold: 80%
- `slew_derate_from_library`: 1

Selection re-reads the installed library and fails closed on a missing field,
non-finite/out-of-range value, reordered bounds, changed library bytes, or
inconsistent rise/fall slew declarations. No 20/80 fallback is supplied by the
probe. `outputs/controls.json` records 15 passing deterministic controls:
installed/synthetic declaration selection, eight missing-field negatives, two
inconsistent-edge negatives, invalid bounds, non-finite values, an exact
synthetic 20/80 crossing control, and a missing-crossing negative.

## Real IHP observation

Fresh ngspice return code: 0. Candidate and oracle validity are true; the new
comparison has no errors. Selected output-slew values are:

| input edge / output edge | ngspice 20/80 reference | STA candidate | candidate - reference | tolerance | result |
|---|---:|---:|---:|---:|---|
| rise / fall | 19.341152053527504 ps | 20.112496734590162 ps | +0.771344681062658 ps | 5 ps | pass |
| fall / rise | 15.069483651673177 ps | 18.869496463799806 ps | +3.8000128121266294 ps | 5 ps | pass |

All six metrics pass the unchanged rule. The other residuals are:

| input edge | path-delay residual | cell-delay residual |
|---|---:|---:|
| rise | +4.042764706154608 ps | -0.8265802381489256 ps |
| fall | +1.3443849319993527 ps | -2.3840799421042642 ps |

The selected arcs have `extrapolated=[]`. Fresh `aligned-rc.json` and
`sta.json` are byte-identical to the historical files, with SHA256
`80705933fbd0af416036a367dd073a282db5aecf15af78c97eed7849e1a7da17` and
`4fae066f2669d0a791ff03c9e42f4edc0fb8759b6b7b89d87ffe3950af744cc2`.
Fresh routed GDS, extracted SPICE, and RC hashes also match the historical
`meta.json`: `2b392238…a3a0`, `f2996d0e…70ae1`, and
`d9b3f37b…d699` respectively.

`outputs/same-wave-threshold-control.json` independently applies both crossing
pairs to the fresh waveform. It reproduces STA/081e's exact fresh-wave 30/70
controls (12.346553819079963 ps rise and 9.184223724801893 ps fall) and the new
20/80 values above. The older committed historical waveform and comparison
are separate artifacts and are preserved byte-for-byte.

Key new artifact hashes:

- probe: `d8b06b08964d038cb00ad14fd4fe23676b4cbcae1709e34017320116679acf5c`
- reference deck: `2afc23adb8159b4861e7dcd6b7c3e4af6b1b14d3bb51273ae10cc9b83d79e9d2`
- waveform: `ff6ecdfb8bbc3d7ce9f8b4c9fe05c392538f0a7c3d4866f5fa28efc1b785eaac`
- comparison: `387ff24c98f3ce90dd7258313e26933fc5e88981935aa06e6310722b3f031749`

Focused existing `tests/test_sta.py -k sta036f`: 4 passed, 73 deselected in
33.27 s. This includes the historical 30/70 RED control and deck/binding
controls; no test or production source was edited.

See `MANIFEST.sha256` for all new-file hashes and
`historical-sha256.json` for the preserved pre-successor artifacts.

## Reproduce

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks`,
`PYTHONPATH=src`, and `PYTHONDONTWRITEBYTECODE=1`:

```sh
REV=dbb22a983779683f79c11b468c9963d07f7b8f6a
PROBE=evidence/sta/runs/sta036f/liberty-thresholds-v2/probe.py
OUT=evidence/sta/runs/sta036f/liberty-thresholds-v2/outputs
uv run --no-project --with numpy --with pytest python "$PROBE" "$OUT" "$REV" controls
uv run --no-project --with numpy --with pytest python "$PROBE" "$OUT" "$REV" all ihp-sg13g2
```

The ngspice command and return code are serialized in `reference.json`.
Reproduction writes only this successor output root; the historical root is
explicitly rejected as an output destination. Generated reports contain local
absolute paths, so byte-reproduction comparisons should use the same checkout
location and invocation.
