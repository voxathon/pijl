# sta036f sky130 declared-threshold diagnostic successor (v3)

Source base: `be70adc042eaa2c7d9a52f1f52774330764758d3` (published native-model
successor). This is append-only threshold-characterization evidence. It is not
a stage, acceptance, parity, freeze, RV32E, score, or PROCTOR SIGN-OFF claim.
No product code, PDK data, historical probe/evidence, tolerance, stimulus,
design, fixture, score, or protected file was changed.

## Source-faithful installed declarations

Installed typical Liberty:
`/opt/pdks/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib`
SHA256 `8e78e14442062dba34d414fca6490b2f6b96038d4510d1438ca44fee31487135`;
Ciel hash `354ca965b3ea7bc881dc849e27f00d1e1d7a2376`.

The library header declares 50% input/output delay thresholds and 20/80
lower/upper slew thresholds for both rise and fall, with slew derate 1. The
probe requires exactly one source declaration for every selected field and
rejects missing, duplicate, nonnumeric, nonfinite, out-of-range, reordered, or
rise/fall-inconsistent declarations. It supplies no 20/80 fallback. All 23
positive/negative declaration and crossing controls pass in
`outputs/controls.json`.

## One physical run, two explicitly different measurement domains

`probe.py` imports the published `sky130-model-resolution-v2` builder. Native
installed nfet/HVT-pfet wrappers, numeric scaled l/w, model resolution, deck,
stimulus, RC topology, port bindings, STA candidate, crossing interpolation,
and delay windows are unchanged. There are no copied model bins, OSDI,
`ng_nomodcheck`, candidate fitting, or product edits. Fresh ngspice returned 0
with 40,020 rows. Routed GDS, extracted SPICE, RC, waveform, and STA hashes
match the parent run. The only deck-byte difference is the new absolute output
path. Selected arcs have `extrapolated=[]`.

The candidate slew in **both** reports is the unchanged STA 30/70 value. The
20/80 report changes only the ngspice reference measurement. Consequently it
is a diagnostic, not an identical-physical-semantics slew acceptance test.
Its `pass` flags apply the established residual scale for characterization
only; they do not replace, erase, or relabel historical RED.

Every metric uses `max(5 ps, 10% * abs(reference))`. Here every tolerance is
5 ps. Delay crossings are declared 50% and are numerically identical in both
domains.

### Preserved historical 30/70 acceptance comparison

| input / output edge | metric | STA candidate (ps) | ngspice 30/70 reference (ps) | candidate-reference (ps) | result |
|---|---|---:|---:|---:|---|
| rise / fall | path delay | 15.596880422685854 | 12.184478384444536 | +3.4124020382413173 | pass |
| rise / fall | cell delay | 15.467503406431642 | 12.185444306303978 | +3.282059100127664 | pass |
| rise / fall | output slew | 9.068741815450952 | 3.5697902064358872 | +5.4989516090150645 | **RED** |
| fall / rise | path delay | 22.319266034965813 | 20.358312278138165 | +1.9609537568276475 | pass |
| fall / rise | cell delay | 22.1898890187116 | 20.359279708765028 | +1.8306093099465734 | pass |
| fall / rise | output slew | 16.837418804009166 | 7.746241918538207 | +9.091176885470959 | **RED** |

`outputs/sky130/comparison.json` remains `agree=false` with exactly the two
slew errors. All four delay metrics pass unchanged.

### Additional declared-20/80 diagnostic (not acceptance)

| input / output edge | metric | unchanged STA 30/70 candidate (ps) | ngspice 20/80 reference (ps) | candidate-reference (ps) | diagnostic residual |
|---|---|---:|---:|---:|---|
| rise / fall | path delay | 15.596880422685854 | 12.184478384444536 | +3.4124020382413173 | within 5 ps |
| rise / fall | cell delay | 15.467503406431642 | 12.185444306303978 | +3.282059100127664 | within 5 ps |
| rise / fall | output slew | 9.068741815450952 | 5.651682418392635 | +3.4170593970583164 | within 5 ps |
| fall / rise | path delay | 22.319266034965813 | 20.358312278138165 | +1.9609537568276475 | within 5 ps |
| fall / rise | cell delay | 22.1898890187116 | 20.359279708765028 | +1.8306093099465734 | within 5 ps |
| fall / rise | output slew | 16.837418804009166 | 12.609646638624312 | +4.2277721653848545 | within 5 ps |

These observations characterize the threshold sensitivity. They do **not**
establish that the historical slew mismatch is resolved: a 20/80 reference
and a 30/70 candidate are not identical slew semantics. No engine/extraction
defect is established by this evidence. If historical 30/70 remains the
acceptance contract, its smallest next owner remains product STA/extraction
analysis; if the contract is to follow installed Liberty 20/80, the smallest
next owner is a separately assigned product STA threshold-semantics change
followed by a fresh identical-domain comparison. This evidence-only probe
makes neither product change and chooses neither passing convention.

## Preservation, hashes, and focused checks

`historical-preservation.json` records 24 byte-identical protected files: all
20 parent manifest artifacts and all four original historical sky130/probe
artifacts. The successful IHP Liberty successor is also unchanged from
published main. No prior README, deck, waveform, comparison, manifest, result,
or error was edited.

Key new hashes:

- waveform: `cb1ac3108e1431415c94622b894e02d5ddd9c3380e9368ad92d6c64553f6805e`
- reference deck: `750d0ea598fd3347163443ce1f22a320fcbb51e71ac17e83025003f27fe49947`
- historical comparison: `fcce838d3c969e8cda1aa6ce04584e34efa5b9bf95f391ff56b18862e7665c94`
- declared diagnostic: `aad09fe922ad1bd5f08a99249397d95c51afed6021ea99c33d1d7e5ae8003fff`
- unchanged STA report: `afc434c673bb18702f5ad651a8d6660ea416b31a534316355faf560b99e0b8cf`

Focused existing checks: `tests/test_sta.py -k sta036f -q` gave **4 passed,
73 deselected in 36.17 s**. See `MANIFEST.sha256` for every new artifact and
`handoff.json` for the machine-readable non-acceptance disposition.

## Reproduce

From `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 STA_DESIGN=inverter \
  uv run --no-project --with numpy --with pytest python \
  evidence/sta/runs/sta036f/sky130-liberty-thresholds-v3/probe.py \
  evidence/sta/runs/sta036f/sky130-liberty-thresholds-v3/outputs \
  be70adc042eaa2c7d9a52f1f52774330764758d3 controls sky130

PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 STA_DESIGN=inverter \
  uv run --no-project --with numpy --with pytest python \
  evidence/sta/runs/sta036f/sky130-liberty-thresholds-v3/probe.py \
  evidence/sta/runs/sta036f/sky130-liberty-thresholds-v3/outputs \
  be70adc042eaa2c7d9a52f1f52774330764758d3 all sky130

PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
  uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_sta.py -k sta036f -q
```

The ngspice executable, arguments, working directory, return code, and input
hashes are serialized in `outputs/sky130/reference.json`. Reports contain
absolute checkout paths; byte reproduction requires the same checkout path.
The historical and parent output roots are explicitly rejected as destinations.
