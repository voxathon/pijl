# sky130 v2 batch 8 disposition — EVIDENCE-ONLY NOT READY

Continuation from exact main `ffb17b098b43ca0d694aa17530810f3ebec3287f`.
The admitted corpus remains **24 fixtures / 31 of 193 translated source rules**.
No fixture, product file, historical test, historical log, or admitted evidence
changed in this batch. Rejected probe GDS files and Magic logs were removed;
the admitted 24 immutable logs remain byte-identical.

## Commands and environment

Every probe used one sequential Magic worker, read-only
`PDK_ROOT=/opt/pdks`, the installed `magic 8.3.616`, and the existing bounded
verifier. The final restored checkpoint was validated with:

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy python \
  designs/drc_negative/sky130_v2/generate_sky130_v2.py --check
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy python \
  designs/drc_negative/sky130_v2/verify_sky130_v2.py
```

Focused and historical tests were run with:

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy --with pytest python -m pytest -q \
  tests/test_drc_negative_sky130_v2.py tests/test_drc_negative.py
```

## Rejected candidates (geometry-only probes)

- `licon.8` / `licon.8a`: poly surround probes also produced four Magic
  `licon.8a` boxes; `licon.8a` was not triggered in the east-side control.
  No exact one-source-rule pair.
- `licon.11`: diffusion-contact-to-gate probes produced `li.3` and
  `poly.13` / `poly.9` classes before adding the required tap. No isolation.
- `met1.5`: correcting the mcon cut to the source 170 nm removed stale pijl
  contact residues, but no `met1.5` violation appeared. Not a violation.
- `magic.476`, `magic.477`, `magic.478`, `magic.514`, `magic.549`, `magic.584`
  and metal via-surround aliases: VIA layers are grown by Magic on input
  (VIA1 +50 nm, VIA2 +70 nm, VIA3 +60 nm, VIA4 +490 nm). Early 150 nm cuts
  therefore became legal vias. Alternative metal enclosures caused area,
  width, directional-surround and count/box mismatches; no candidate passed.
- `licon.1` and `licon.1#2/#3/#4/#7/#8/#9/#10`: rule-count matches in several
  simple variants still had pijl diagnostic boxes covering generated LI arms
  while Magic bounded the deficient contact edge. Tap and HV variants added
  `licon.7`, `LU.2`, `LU.3`, `nwell.4`, or diffusion rules. Rejected on exact
  location and/or extra classes.
- `licon.5a` and `licon.5a#2/#3/#4`: LI contact geometry produced eight Magic
  `li.5` boxes or no intended surround violation. P-diffusion variants also
  required taps and latch-up/N-well rules. Rejected.
- `met4.3`, `met4.4`, `cap2m.1`, `cap2m.3`: via/mim generated-contact semantics
  produced unrelated width/area/surround classes or different box counts.
  `cap2m.3` was specifically 4 pijl boxes versus 14 Magic boxes.
- `nwell.2a`, `nwell.2b`, `nwell.3a`: bare or HVI-marked N-wells triggered
  `nwell.4`; the observed spacing class was `nwell.2a` rather than the intended
  2b/3a control. No one-rule isolation.
- `diff/tap.1b`, `diff/tap.3a`, `diff/tap.9`: bare HVI diffusion invoked
  `LU.2` and/or alternate source rules (`diff/tap.14`, `diff/tap.15a`,
  `poly.13`). No intended isolated violation.
- `poly.1b`: intended gate-width violation existed, but two `LU.3` and one
  `nwell.4` source rule remained. Rejected.
- `li.c1`: bare 130 nm LI also triggered `li.1` in both tools. Rejected.
- `nsd.8`, `psd.8`: bare implant markers produced no violation. Rejected.
- `poly.3`: bare POLYRES marker probe produced no violation. Rejected.
- `poly.9`: N-resistor/tap probe produced `diff/tap.10` only, with 4 pijl
  versus 16 Magic boxes. Rejected.
- `poly.2#2`: two POLYRES polygons also produced `met2.2` in both tools;
  intended `poly.2` count/box matched but extra classes were present. Rejected.
- `poly.5`: HV P-tap probe added `li.5#2` and Magic `li.5`; intended rule count
  and boxes also differed. Rejected.

These are not skips and do not waive the one-intended-rule, exact-count, or
exact-box requirements. No stage, parity, freeze, acceptance, or sign-off is
claimed. A successor should start from a new isolation mechanism, not repeat
these geometries.
