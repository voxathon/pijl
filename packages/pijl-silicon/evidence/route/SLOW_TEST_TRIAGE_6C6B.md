# Slow route-test triage — route/6c6b (NO Magic)

Disposition: **EVIDENCE-ONLY / NOT READY**. Product, tests, oracle, designs and
fixtures are unchanged. Base at assignment: `104cf46686f31bc228d99421ce1d11a436b6b81e`
(newer than requested `15ebda0278`). No Magic, netgen, ngspice or IRSIM was run.
No historical RED was removed or blessed.

## Exact reproduction

```sh
cd packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/silicon-route-6c6b \
uv run --project ../.. --frozen --group dev python -m pytest \
  -q -m slow -p no:cacheprovider tests/test_route.py --tb=no
```

Result on the exact base: **18 failed, 7 passed, 58 deselected in 218.55 s**.
This reproduces audit/f0e3's 18 failures (its 220 s run).

Focused first-failure commands (all same environment/command prefix):

```sh
# 7 failed, 76 deselected in 29.32 s
python -m pytest -q -p no:cacheprovider tests/test_route.py \
  -k 'gf180_real_lef_two_pin_route_and_outputs or real_default_via_connectivity_all_pdks or real_place_to_route_def_json_gds_cli_model or real_sky130_between_track_li1_pins_route' --tb=short
# 5 failed, 78 deselected in 165.38 s
python -m pytest -q -m slow -p no:cacheprovider tests/test_route.py \
  -k 'half_adder_orders_constrained_terminal_nets or nand2_seed_zero_retries_constrained_order or full_adder_seed23' --tb=short
# 4 failed, 79 deselected in 20.16 s
python -m pytest -q -m slow -p no:cacheprovider tests/test_route.py \
  -k 'mapped_inverter or explicit_supplies_add or physical_pin_graph' --tb=short
# 2 failed, 1 passed, 80 deselected in 13.61 s
python -m pytest -q -p no:cacheprovider tests/test_route.py \
  -k 'real_gf180_gds_has_six_source_backed_labels or sky130_gds_uses_primitive_signal_port_spelling or net_gds_boxes_match_actual_emitted_route_rectangles' --tb=short
```

`8c980894` introduced explicit routed hierarchical POWER/GROUND nets and
external supply ports. `08646aa6` independently established that a one-net
assertion after that feature was stale and corrected its expectation to three
real nets without weakening geometry checks. The first-failure classifications
below apply that reviewed history; assertions after a stale first failure were
not treated as passing evidence.

## Per-test ledger

1. `test_gf180_real_lef_two_pin_route_and_outputs` — **stale expectation for
   route-test owner review**. First failure line 39: `routed_nets` actual 3 vs
   expected 1. Real signal net plus explicit VDD/VSS. Not fixed.
2. `test_real_default_via_connectivity_all_pdks[gf180mcu-...-ZN-Metal2]` —
   **stale expectation for route-test owner review**. Line 102: actual 3 vs 1;
   n1/VDD/VSS. Not fixed.
3. `test_real_default_via_connectivity_all_pdks[sky130-...-Y-met2]` — same stale
   count: actual 3 vs 1; n1/VGND/VPWR. Not fixed.
4. `test_real_default_via_connectivity_all_pdks[ihp-sg13g2-...-Y-Metal2]` — same
   stale count: actual 3 vs 1; n1/VDD/VSS. Not fixed.
5. `test_real_place_to_route_def_json_gds_cli_model` — **stale expectations for
   route-test owner review**. Line 293: actual 4 vs 2. A pure-Python probe
   reports real nets `__port/inverter/1/0`, `__port/inverter/2/0`, VDD, VSS and
   document pins a,y,VDD,VSS. Later exact signal-net/layer assertions unverified.
6. `test_gf180_physical_pin_graph_preserves_real_supply_and_well_geometry` —
   **stale net/document-count expectations for route-test owner review**.
   Line 339: actual adds VDD/VSS; document now has four nets. The preceding
   physical-pin source geometry assertions passed. Docstring's claim that no
   routed DEF nets are fabricated predates reviewed explicit-supply behavior.
7. `test_real_sky130_between_track_li1_pins_route[0]` — **stale expectation for
   route-test owner review**. Line 387: actual 4 vs 2 (two signals plus
   VGND/VPWR). Track assertions after the count remain unverified.
8. `test_real_sky130_between_track_li1_pins_route[23]` — same stale count,
   actual 4 vs 2. Not fixed.
9. `test_net_gds_boxes_match_actual_emitted_route_rectangles` — **stale exact
   signal-only box list for route-test owner review**. `actual == expected`
   against `net_gds_boxes` passed. Exact-list failure line 458: left has four
   extra supply boxes; first extra is VDD `(0,7725,1135,7955)`. This is not
   evidence that all later connectivity assertions pass.
10. `test_mapped_inverter_gds_resolves_via_and_text_layers[sky130-...]` —
    **stale expectation for route-test owner review**. Line 553: 4 nets vs 2;
    signals plus VGND/VPWR. Preceding unrouted/via-count and actual-vs-helper
    rectangle checks passed. Later labels/cuts unverified.
11. `test_mapped_inverter_gds_resolves_via_and_text_layers[ihp-sg13g2-...]` —
    same stale count: 4 vs 2; signals plus VDD/VSS. Not fixed.
12. `test_sky130_gds_uses_primitive_signal_port_spelling` — **stale signal-only
    port expectations for route-test owner review**. Line 697: document pins
    actual a,y,VGND,VPWR vs a,y. Later physical-label assertions unverified.
    No hash or guard changed; this is separate from assigned dff0 LVS work.
13. `test_gf180_half_adder_orders_constrained_terminal_nets[v1]` — **real
    current route-owned regression/failure; not repaired**. `route(...seed=0)`
    raises at `__route_once` line 1135: net `__port/half_adder/1/0` cannot reach
    terminals without crossing LEF OBS/pin/prior net. Historical `90321335`
    says this control passed before later route changes. No per-design patch.
14. `test_gf180_half_adder_orders_constrained_terminal_nets[v2]` — same current
    route-owned failure and exact net/error as v1. Not repaired.
15. `test_real_gf180mcu_nand2_seed_zero_retries_constrained_order` — **stale
    negative control plus stale count; route-test owner review**. Direct
    `_route_once(...seed=0)` now succeeds, so `pytest.raises(RouteError)` does
    not raise. Current public result has five real nets: three nand2 signals,
    VDD, VSS (test expects three). Do not reintroduce an artificial failure.
16. `test_gf180_full_adder_seed23_prefix_does_not_block_earlier_input` — **real
    current route-owned regression; preserve immutable historical RED**. Both
    ordinary and constrained retry fail on `__port/full_adder/2/0` cannot reach
    terminals. Its test docstring explicitly says it stays honestly red until
    multi-net escape/rip-up works; earlier evidence `29f1d4d0` recorded a pass
    on an older baseline. No parked-series replay and no fix claimed.
17. `test_gf180_full_adder_seed23_complete_design_routes_after_joint_prefix` —
    **real current route-owned regression**. Ordinary route fails on
    `__port/full_adder/6/3/0`; seed23 joint prefix then fails
    `seed23 joint net __port/full_adder/2/0 has no legal branch` at line 773.
    Previously accepted complete routing (`58e640f1`) is now regressed. No
    per-design/seed expansion attempted under bounded triage assignment.
18. `test_explicit_supplies_add_real_ports_and_fail_on_preserved_short` —
    **stale negative-control expectation for route-test owner review**. Helper
    VDD/VSS nets/connections/round-trip assertions pass. Expected preserved
    short regex does not match; actual public route error is
    `net __port/half_adder/3/0 cannot reach ...`. Direct
    `reject_supply_shorts` on the same placed fixture **does not raise**.
    Current source geometry has no overlapping rectangles: half_adder/5 VSS
    includes `(14560,15080,28000,16280)`, while half_adder/8 VDD is
    `(1120,15080,10080,16280)` (disjoint x ranges). The expected old-transform
    short is not a current physical short; do not fabricate one. The later
    route reachability failure remains route-owned but is outside this
    negative-control assertion.

## Smallest owners and bounded disposition

- Route-test owner: items 1–12, 15 and the stale short control in 18. Expected
  supply-aware net/port/box updates need owner review; they were not changed by
  this evidence-only assignment.
- Route product owner: items 13, 14, 16, 17 and the reachability tail of 18.
  These require a separately assigned general routing repair and measured
  regression run, not another seed-specific series.
- No oracle/DRC/extraction/PDK owner is implicated by these pure-Python first
  failures. No timeout occurred in the 218.55 s full slow run.

Final product and test trees remain byte-identical to the assignment base.
