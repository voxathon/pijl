# NAND2 extracted-STA diagnostic disposition (sta/b810)

Source: `61a797ec55efb257ac718ab85462e80884c120cb` (the restored baseline).
This is diagnostic evidence only, not a stage/parity/freeze/RV32E/score or
PROCTOR SIGN-OFF claim. No Magic, PDK, tolerance, oracle, fixture, extraction,
or forbidden GF180 `inv_1` output-slew investigation was performed. Existing
RED artifacts were neither edited nor removed.

## IHP NAND2/A: the reported 4/6 was a diagnostic pairing error

The published `sta036f/probe.py:compare` selects an A-related cell arc, but
uses `sta['pins'][selected_output][output_edge]` for path delay and slew. A
primary-output state is the worst arrival over both A and B input arcs, not a
state specific to the selected A arc. In the cached IHP report, B->Y is worse
in both directions, so the two reported passing `path_delay_s` metrics are
not measurements of A->Y.

A source-faithful same-path control uses the selected A cell delay plus the
independently simulated A input-wire delay and the common output-wire delay:

| input edge | output edge | reconstructed A path (ps) | ngspice A path (ps) | difference (ps) |
|---|---|---:|---:|---:|
| rise | fall | 31.647170067467815 | 32.483227004471104 | -0.836056937003289 |
| fall | rise | 23.782174823575826 | 26.180792437156786 | -2.398617613580960 |

Both are within the already-published comparison's absolute 5 ps or relative
10% bound. The independently selected A cell-delay values also pass: 31.552
versus 32.388 ps fall and 23.683 versus 26.081 ps rise. Thus IHP is not a
four-delay/two-slew mismatch: its same-path delays pass and only its two
output-slew comparisons remain RED. The apparent GF180 0/6 has the same
pairing problem; its worst output state is A2->Y rather than A1->Y.

This does **not** make the comparisons agree. IHP A-related output slews are
20.796777543283902 ps fall versus 12.367619005025517 ps, and
15.665071586010654 ps rise versus 9.207828095290974 ps. Both remain RED.
The output distributed-RC increment is only 0.004870827338678261 ps and the
measured cell-to-port slew difference is below 0.0001 ps, so output RC cannot
explain these residuals. No justified equation or table correction follows.

## Threshold and interpolation controls

The installed IHP Liberty header explicitly uses 20--80% slew thresholds and
`slew_derate_from_library = 1`; GF180 explicitly uses 30--70% and derate 0.5;
Sky130 explicitly uses 20--80% and derate 1. The baseline uses raw transition
values as subsequent Liberty table indices and applies derate only to the
reported measured transition, matching the existing independent OpenSTA
checks.

The reverted blanket conversion was not rerun. It is arithmetically incapable
of changing IHP or Sky130 because their derate is 1, and it would change the
OpenSTA-observable Sky130 report if generalized. A 20--80 to 30--70 linear-ramp
conversion is also not a correction: it would move IHP A slew farther from the
simulation (about 30.17 ps fall and 28.30 ps rise). Real waveforms cannot be
converted by a fitted constant; the remaining IHP slew residual is preserved.

## GF180 disposition and upstream evidence

No STA-side equation change is supported by the cache. A1 and A2 arcs are
distinct and the worst A2 output state must not be compared with the A1
simulation. The separate extraction owner's cached Magic evidence reports
signal-to-ideal-supply/well capacitors omitted by the candidate (including
A1 net `a` to VSS/VNW and output `y` to VSS/VNW), plus a non-centre VSS
representative inside source VSS Metal1. That is physical extraction/topology
evidence for its owner, not a reason to fit STA delays or slew.

## Verification

- `PDK_ROOT=/opt/pdks UV_PROJECT_ENVIRONMENT=/tmp/sta-b810-pytest uv run --with pytest python -m pytest -q tests/test_sta.py -m 'not slow'`
  -> **23 passed, 48 deselected in 29.20s**.
- `tests/test_sta.py::test_cached_nand2_comparison_uses_selected_input_path`
  -> **2 passed in 0.96s**. An initial assertion run was 1 passed, 1 failed in
  0.55s because GF180 same-path delays genuinely remain RED; the final test
  explicitly preserves that family distinction rather than weakening it.; independently recomputes all six IHP controls from the
  immutable cached report/reference and asserts the GF180 A2-worst-state
  discriminator.
- No product source was changed; no ngspice or Magic run was needed for this
  cached-evidence diagnosis.

Cached input SHA-256 values are listed in `selected-path-controls.json`; the comparison JSON
is deliberately unchanged. A future diagnostic owner may add a new,
same-path comparison artifact, but must not rewrite this published evidence
or count B->Y as an A->Y result.

Final owned non-slow suite: **25 passed, 48 deselected in 30.15s**. The
reproduction command is `PYTHONPATH=src PDK_ROOT=/opt/pdks python src/pijl_silicon/sta/evidence/stab810/root_cause.py`; it completed successfully and regenerated identical selected-path controls. No product correction is proposed.
