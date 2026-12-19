# Wake1207 — GF180 same-artifact substrate-fringe/RC disposition

Status: **EVIDENCE-ONLY NOT READY for a product correction**. No
extraction-owned defect is established by the retained same-artifact
observations and read-only installed-source audit. Product and tests are
preserved byte-identically to base main `25f18a96608e918368e22b3729c998e36dc8c81a`.
This is not a stage, parity, physical-acceptance or sign-off claim. No
independent Magic or netgen process was launched, and no oracle/design/fixture,
score, tolerance, PDK, SKIPPED.md or RUN-LOG.md file was changed.

## Exact retained comparison

The retained evidence is `tests/test_extract.py` at base main, especially
`test_magic_acceptance_parser_preserves_raw_rc_and_rejects_bad_resistance`,
`test_real_gf180_magic_same_artifact_routed_wire_rc_acceptance`, and the two
analytic shielding controls. The routed design is `wirepair`; its two routed
nets are `na` and `nb`. The observations below are reproduced arithmetically
from those immutable test values, not from a fresh oracle run.

| Net/component | pijl | retained Magic | pijl-Magic | signed relative |
|---|---:|---:|---:|---:|
| `na`, lumped grounded C | 122.6921891403068 aF | 124.299 aF (`.ext` node `a1`) | -1.6068108596932 aF | -1.292698138917610% |
| `nb`, lumped grounded C | 122.6921891403068 aF | 124.299 aF (`.ext` node `b1`) | -1.6068108596932 aF | -1.292698138917610% |
| each net, grounded SPICE-pi sum | 122.6921891403068 aF | 125.9057 aF | -3.2135108596932 aF | -2.552315629628524% |
| each net, wire R | 0.8726086956521738 ohm | 0.783109 ohm | +0.0894996956521738 ohm | +11.428766066048754% |
| one `na`/`nb` coupling C | 899.858 aF | 899.858 aF | 0 | 0 |

The detailed parser fixture separately retains raw `.res.ext` resistor values
0.782609 and signed `rnode` capacitance +/-62.1495 in the `.ext` scale domain;
these raw records are not substituted for the unambiguous SPICE ohms. The
lumped `.ext` C, two-endpoint SPICE-pi C and coupling C are different
representations/components and are not interchanged. Existing tolerances stay
0.20 relative with 1e-21 F / 1e-6 ohm absolute floors.

The per-net pre-shielding decomposition is:

* area: `2.23 um * 0.23 um * 29.304 aF/um^2 = 15.0300216 aF`;
* full perimeter: `2*(2.23+0.23) um * 40.002 aF/um = 196.80984 aF`;
* total: `15.0300216 + 196.80984 = 211.8398616 aF`;
* facing-edge shielding reduction: `89.1476724596932 aF`;
* shielded total: `211.8398616 - 89.1476724596932 = 122.6921891403068 aF`.

The legacy 211.8398616 aF value is therefore +87.5408616 aF / +70.427647527333%
relative to the retained Magic `.ext` 124.299 aF. It is historical evidence,
not the current product result and not a newly reproduced failure.

## Read-only source audit

Installed PDK: `PDK_ROOT=/opt/pdks`, gf180mcuA Ciel hash
`354ca965b3ea7bc881dc849e27f00d1e1d7a2376` from `pdks.lock`.
Read-only `/opt/pdks/gf180mcuA/libs.tech/magic/gf180mcuA-extract.tech` lines
251-255 give Metal1 sidewall 33.896 with +0.034 um offset, area 29.304, and
perimeter 40.002. The pijl process model records those same values in
`src/pijl_silicon/extract/process.py`.

The installed executable is Magic 8.3.715. Its debug information maps
`extRemoveSubcap` to `/home/agent/magic/extract/ExtCouple.c:1572`, not
`ExtSubtree.c`. Read-only `objdump -dl --disassemble=extRemoveSubcap
/usr/local/lib/magic/tcl/tclmagic.so` exposes the line mapping and operations:
`dnear` is clipped to nonnegative; `snear = 0.6366*atan(mult*dnear)`; then
`perimCap*(1-snear)*length` is subtracted from the node's grounded
capacitance. This agrees with `sidewall_ground_shielding` in
`src/pijl_silicon/extract/rc.py`: only grounded substrate fringe is reduced;
pairwise sidewall coupling remains separate. For the wirepair, the drawn gap
is 0.33 um and the +0.14 um offset on each facing side gives the retained
0.05 um shielding separation, yielding the 89.1476724596932 aF reduction above.

The remaining small lumped-C and R residuals do not identify an additional
wrong term, edge, component count or source equation. Adding 1.6068108596932
aF or any other Magic-derived calibration constant would be fitting, not a
source-faithful correction. Therefore no product correction is justified.

## Retained test bookkeeping issue (not an extraction defect)

The separate slow control
`test_real_gf180_magic_same_artifact_routed_wire_rc_corrected_fringe_model`
still expects pijl lumped C 125.9057 aF with relative difference 0.012926981...
against Magic 124.299 aF. That expectation is stale and internally
inconsistent with the current 122.6921891403068 aF product value and with the
sign of its own difference; 125.9057 aF is the retained Magic detailed-SPICE
sum. It was not executed or edited in this bounded pass. This is an exact
test-bookkeeping observation, not evidence of an extraction-owned physical
model error and not a request to suppress or weaken the slow control.

## Commands and validation

From `packages/pijl-silicon` on base main:

```
PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest -q -p no:cacheprovider --tb=short tests/test_extract.py \
  -k 'magic_acceptance_parser_preserves_raw_rc_and_rejects_bad_resistance or magic_fringe_shielding_source_equation_and_geometry_controls or magic_fringe_shielding_all_orientations_and_nearest_intervals'
```

Result: **3 passed, 82 deselected in 0.60 s**, approximately **2 s wall**.
These are parser/analytic controls only; no Magic/netgen execution occurred.
An initial direct `python` import could not run because numpy was absent, and
an initial `/usr/bin/time` wrapper was unavailable; both were invocation
failures, not test failures, and were replaced by the recorded uv command.

Source inspection used only `git show`, `sed`, `grep`, `nl`, `readelf`,
`objdump` and a pure-arithmetic `Decimal` script. Base SHA/product-preservation
checks:

```
git rev-parse HEAD
# a09e381140f180fd3318a06c47b1c54fa82ef5b3 (empty preservation checkpoint)
git rev-parse 25f18a96608e918368e22b3729c998e36dc8c81a
git diff --stat 25f18a96608e918368e22b3729c998e36dc8c81a..HEAD
# no delta at that checkpoint
sha256sum src/pijl_silicon/extract/rc.py \
  src/pijl_silicon/extract/magic_acceptance.py tests/test_extract.py
# 76ceb91a131ddea279f61b56183542771db63d482149a8902626bca4f709bb0b  rc.py
# 35ad2056495465073b75ae1daad7eda9a37f6ca385e5be6fe2523a19fa4d0b87  magic_acceptance.py
# 20859d4ec8e375400d5bf2c9495047138763df5adb1e2e34504e550dc9428a50  test_extract.py
```

The final evidence commit changes only this new append-only file. It leaves
all route-to-GDS-to-extract product behavior and existing tests unchanged.
