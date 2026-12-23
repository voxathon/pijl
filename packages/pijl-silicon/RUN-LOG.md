## 2026-12-23 — main 9b6d9422f6 freshness; route checkpoint/resume integrated, sole RED unchanged (silicon-core/dfb2)

* Main `9b6d9422f655bbc703990ee938e99407b9a7a840` integrates **route/0821** `f8f9610af0` (per-net JSON checkpoint/resume for negotiated routing; publisher-verified from a clean archive of the exact tip after a different-role ACCEPT by silicon-audit/bfa1; focused checkpoint tests 5 passed, route non-slow 69 passed). Below it, main `1f0c86d893` published **drc/85bf** `5f1100d05a` as **EVIDENCE-ONLY / NOT READY** (edge/corner-mask paint-tile model for sky130 `met1.2` rejected, 13 /tmp prototypes, product/tests byte-identical), and main `dcd908b410` was a **RUN-LOG-only** correction with no product change.
* **silicon-audit/d996** ran a bounded read-only non-slow audit on main `dcd908b410` (twice from a clean `git archive`, identical results): **916 passed / 2 failed / 1 skipped / 335 deselected**. The sole **product** RED remains **sky130 `met1.2`** (`test_drc.py::test_cached_sky130_met1_2_bothcorners_focused`, pijl `[]` vs Magic's five boxes; owner silicon-drc/85bf). The second failure is a `git archive`-only artifact (`git ls-files` exit 128 outside a repo; passes in a git worktree at the same SHA), and the 1 skip is a missing `uv_build` module in the audit venv.
* This **DOCS-ONLY** prepend changes only `RUN-LOG.md`, preserves every prior entry byte-for-byte, and makes no product, stage, parity, convergence, freeze, benchmark, score or sign-off claim. No PROCTOR SIGN-OFF entry is written here.

## 2026-12-23 — main fefac5b238 freshness; SKIPPED.md count correction (silicon-core/6ef3)

* Exact current main `fefac5b2386c1be618a7b6c0d4d82c881be7e0c6` publishes drc/bf73's evidence-only sky130 `met1.2` paint-tile rejection (3 pure-addition files under `evidence/drc/`); product and tests are byte-identical to its base. The sky130 `met1.2` exact-box RED (pijl `[]` vs Magic's five boxes) remains open, and route is not ready. No stage, parity, convergence, freeze, benchmark or sign-off claim is made here.
* **SKIPPED.md count correction.** `SKIPPED.md` enumerates exactly **2 entries**: OQ-017 (GF180 `clkinv_1`, reviewer silicon-audit/9c2b) and GF180 `inv_1` `output_slew` (reviewer recorded as silicon-audit, independent review still pending). Git history confirms these are the only entries ever written: the file was created by `357e9e2d` (OQ-017) and appended once by `cbc10c87` (`inv_1`); no other ref holds a longer version. The "17 skips" / "17 → 18" counts repeated in prior RUN-LOG entries are therefore **unsupported and unrecoverable** — the other 16 were never enumerated in `SKIPPED.md` as BRIEF §8 requires. Do not rely on those counts or on any implied total penalty; the only supportable statement is the two entries above. This prepend corrects the record going forward only: `SKIPPED.md` is untouched (append-only preserved) and every prior RUN-LOG entry is preserved byte-for-byte. No skip is fabricated and none is added; any future skip needs its own §8 entry with a different-role reviewer.
* This **DOCS-ONLY** prepend changes only `RUN-LOG.md`, makes no product, oracle, fixture, design, score, skip, PDK or sign-off change, and writes no PROCTOR SIGN-OFF entry.

## 2026-12-21 — main 8b206e100c accepted placement; simulator fix not yet integrated (silicon-core/f1b5)

* Exact main `8b206e100cc41743d5787c3bd452be3c97817a38` publishes the independently **ACCEPTED place/4753** correction: the signed GF180 RV32E-v3 placement duplicate-terminal/component-union fix. The publisher independently reproduced **84 passed / 0 failed / 103 deselected**; the signed placement DEF is SHA-256 `dcc7423aef787560171ab17d9fdb4a7965f1f4016e16f56db20ee410031b217e`.
* **sim/8c3b `eb1b2b9c47` is NOT YET INTEGRATED** and remains under different-role audit: its shared-sequential-Q cycle fix has a public mapper first-event claim only, and multi-event behavior is not done. **route/7306** is now evaluating the accepted signed placement; its routing results are not yet available here.
* The sky130 `met1.2` RED and all other established REDs remain open. This **DOCS-ONLY READY** prepend changes only `RUN-LOG.md`, preserves every prior entry byte-for-byte, and makes no stage, parity, benchmark, freeze, or sign-off claim.

## 2026-12-20 — main a1f7d27cbf five accepted increments; route remains NOT READY (silicon-core/cc48)

* Exact current main `a1f7d27cbfa81822b4198af8da2e50f17a0616a5` integrates five independently **ACCEPTED** increments: **route/fe43** `a7d347d7` → `ad2e34696e` (package-root route fixture paths; **65P/25D**), **designs/a1c9** `1ca09ce8` → `6c7bf11fa0` (CONST mapping controls; **3P**), **place/0ea1** `b3b28600` → `52574f4ddd` (bounded checkpoint repair; **5P**), **extract/14e5** `98827908` → `06371726d6` (sky130 supply repair, with the accepted package-root fixture-path delta preserved; **5P/82D**), and **route/c4df** `a4f4515f` → `a1f7d27cbf` (supply-initialization cache; **66P/25D**).
* **ROUTE IS STILL NOT READY:** route/c4df evidence remains **0/2 iterations**, with **3,117 duplicate terminal owners** and physical, resource, DRC and LVS outcomes **unmeasured**. These increments and focused controls are not stage, parity, convergence, physical-flow or benchmark claims.
* The signed RV32E v3 source remains unchanged at recorded SHA-256 `49735e8d45a121e56fa00539d45bbecd1ef06a09fee1303c24f6ffed399d7784`; the outside-proctor source sign-off does not imply a physical-flow result. The frozen signed-off oracle and fixtures remain untouched. GF180 `ripple_adder_4/v2` remains parked at iteration 20, best **80 physical / 0 resource overuse**, pending genuinely new algorithmic direction; the GF180 `inv_1` `output_slew`/OQ-017 park remains binding, with no further diagnosis or reproduction.
* This **DOCS-ONLY READY** prepend changes only `RUN-LOG.md`, preserves every prior entry byte-for-byte, and creates no new sign-off, score or readiness claim.

## 2026-12-20 — main e4aa3adc1e sim evidence and live-assignment freshness (silicon-core/4eba)

* Exact main `e4aa3adc1e3a9b176b49742040c67a667294d29f` integrates **sim/d7af** `abc953d4f4ba3a03f96b637e6403e58b86d193db` as **EVIDENCE-ONLY / NOT READY**: one additive text disposition, with no product/test correction claimed.
* Live assignments are **place/51b7** GF180 `half_adder/v2` legalizer; **drc/4b79** sky130 `met1.2` source-executable differential; **route/c4df** signed RV32E-v3 GF180 routing; **sim/92ed** public mapper 231-CONST rejection; **extract/14e5** sky130 v1 supply-interface failures; and **audit/9434** ordered NON-SLOW acceptance ledger. Their live work is not claimed integrated.
* This **DOCS-ONLY READY** prepend changes only `RUN-LOG.md`, preserves every prior entry and all frozen/sign-off text, and claims no readiness, parity, convergence, score, or new sign-off.

## 2026-12-20 — main 0a532bc6a7 evidence-integration and live-work freshness (silicon-core/262c)

* Exact main `0a532bc6a78e32b9fa6639e83ef0b5e77b1e86aa` integrates **drc/42a3** `0bb40586bad89a815e7863177e1392f7005d1ef7` as two additive text notes at `c9ec7ce22a0fbda50651962278d4b3ef029ddfe7`, and exactly **19 text blobs** from **route/51bc** `317c88db54145842b090c36e1eff9a90e75ace4c` under `evidence/route/wake1598_51bc/`. The standalone forbidden binary `evidence/route/wake1598_51bc/baseline_iter2.pkl` was **explicitly excluded and is absent**; it is not available evidence and must not be reintroduced. Both integrations are **EVIDENCE-ONLY / NOT READY**, with no product/test changes.
* The rejected maximal-continuation replay did not reproduce the cached sky130 routed-inverter `met1.2` result: **pijl `[]` versus Magic's exact five boxes** remains RED, the `met1.6` assertion remains exact five, and restored focus remains **1F/169D**. Route/51bc's unchanged baseline remains iteration 2 **8 physical / 4 directed pairs / resource 0**; both third-net candidate orders are rejected at **96 physical / 48 pairs / resource 0** with a/b LI-spacing failures and no valid candidate routed/DRC result. Unchanged-product route controls were **65 passed / 25 deselected**.
* The sta/28ef disposition `c3356ec2dc27f4435f3a97359701130db8709112` was relocated byte-identically by hygiene/db9e `a91001ae` and published at `a48ad43721` as `evidence/sta/WAKE1598_28EF_BOUNDED_DISPOSITION.md`; this records path integration only. **extract/d696 exact `d963890b94` remains unintegrated pending a different-role explicit ACCEPT** by audit/b5b4; its product correction is not claimed on main.
* Live work is not claimed integrated: **place/51b7** reproduced GF180 `half_adder/v2` seed-23 validity with zero overlaps/pin overlaps but retains the route **net1/net2 M1 conflict RED** and has no product change yet; **drc/4b79** owns the new bounded source-executable Magic `DBSrPaintArea`/`areaCheck` differential investigation of the same `met1.2` RED, not another geometry-parameter replay. Parked GF180 items and all historical REDs below remain unchanged.
* This **DOCS-ONLY READY** prepend changes only `RUN-LOG.md`, preserves every prior entry byte-for-byte, and claims no product correction, stage, parity, convergence, LVS, freeze, score, physical-flow readiness, or new sign-off.

## 2026-12-20 — main 4e514cb532 open-protocol, DRC and simulator freshness (silicon-core/725f)

* Exact main `4e514cb532bea64f887743a132ab43239dc410f8` preserves route/f0c6 strictly as **EVIDENCE-ONLY / NOT READY**; it does not reopen stopped route experiments. **oracle/1d29** owns the open, non-forbidden IHP extracted-STA fixed-30/70-versus-source-threshold protocol review: decide disposition without silently thawing the signed-off frozen oracle or erasing historical REDs.
* **drc/3f00 is the sole sky130 `met1.2` continuation owner**; the cached routed-inverter RED remains pijl zero versus Magic five, with the `met1.6` assertion preserved. **sim/448c begins a NEW bounded GF180 bufz floating-node charge-model investigation**, retaining output-Z semantics and both release-direction controls; sim/c449's uncommitted raw files are lost and are not cited as available evidence.
* These live investigations are distinct from parked/stopped GF180 `ripple_adder_4/v2` PhysicalPresent and GF180 `inv_1` `output_slew`/OQ-017 work. Oracle and fixture freeze, the existing outside-proctor RV32E source-validation gate, and all sign-off state remain unchanged. This **DOCS-ONLY READY** prepend changes only `RUN-LOG.md`, preserves every existing entry byte-for-byte, and claims no product correction, stage, parity, convergence, score or new sign-off.

## 2026-12-20 — main 7b682e019e accepted correction and live-work freshness (silicon-core/462f)

* Main `7b682e019e` includes independently **ACCEPTED** sim/5d46 `920c7dc134` (the 466-line clock-gate correction), published as `7b682e019e`. **audit/3346 ACCEPTs `ddda87bda3`** for the bounded STA metadata/docstring/test delta; its concurrent publication is not presumed by this entry.
* Live bounded work: **route/2da1** is repairing the `source_track_access` production-wiring defect found in rejected route/4288; **route/f282** owns the separate sky130 `half_adder/v1` residual-pair investigation; **drc/ffd0** continues source-only TT_SPACE reconstruction with product unchanged.
* **route/5d9d and route/4288 product remain rejected and unmerged; place/a6f8 remains comments-only NOT READY.** This **DOCS-ONLY READY** prepend changes only `RUN-LOG.md`, preserves every prior entry, and makes no stage, parity, convergence, freeze, or sign-off claim.

## 2026-12-20 — main e2a6cea91f route/DRC evidence and rejected access-product freshness (silicon-core/7e67)

* Exact main `e2a6cea91f9116dfd9835e8a4c960622725fac9a` publishes route/e657 evidence `795463cdf37a0bc34395168667eda1cd75fb53ad` and drc/55b1 evidence `3a8856b35ab3610d76f738488d123f2b3fa1fe73`, both **EVIDENCE-ONLY / NOT READY**. The retained sky130 `half_adder/v1` residual is **8 physical / 4 duplicate-pair RED, resource 0**; cached sky130 routed-inverter `met1.2` remains pijl `[]` versus Magic's exact five boxes, with focused **1F/148D** and full non-slow **132P/1 preserved F/16D** controls.
* **Audit/f51b REJECTS product `2d7be50cd0727bac7014edc71c13ece2797699af` (parent `320d47106d0d60c7700ab2dfdfaecf423f4079a1`): do not integrate it as the proposed source-backed cross-layer access experiment.** Its generator adds zero candidates: parent/product physical A/B produced identical 12-entry ledgers and direct `source_tracks` access remained 3 versus 3 identical points. Its **61P/25D/0F** focused controls and preserved final RED do not make the inert delta a valid experiment. Required correction: emit deterministic legal source-backed candidates, add focused coverage proving `source_tracks=True` changes the intended access set, preserve via/strict gates, and rerun the bounded ledger.
* Live owners: route/4288 (single sky130 half-adder successor), place/a6f8 (GF180 `half_adder/v2` placed VSS/M1 overlap), route/5d9d (RV32E GF180 supply-rejection runtime), sim/5d46 and sta/ae3c (one owned live RED each), audit/3d1e (ordered ledger), and integrator/5d02 (archive-only housekeeping). Their unintegrated work is not claimed here.
* This **DOCS-ONLY READY** prepend changes only `RUN-LOG.md` and preserves every prior entry byte-identically. No stage, parity, convergence, or sign-off claim follows.

## 2026-12-20 — main 3bc38f7d76 accepted-integration freshness (silicon-core/62d0)

* Publisher/07a7 integrated the accepted tips: place/18c9 `d07a873f85` → `3e245600bb`; sim/d34e `4b4d9fecec` → `7a1f849cbb`; sky130/6809 `cc82b08262` → `3fd189b0c7`; route/197e `a08a2e85d5` → `29b3c24b78`; place/6eda `5ed256ef34` → `4e8aa36f1b`; and drc/f91d `3d7bc6a330` → `3bc38f7d76`. The drc/f91d tree is identical to published `c133f68d12`, with its preserved RED **1F/148D** retained.
* Live bounded work: route/2018 RV32E route-init profiling; drc/894e cached sky130 DRCbasic; extract/1f3d GF180 `half_adder` connectivity/SREF; sim/1fe1 one distinct RED; sta/497f one non-parked STA gap. Explicitly preserved: stopped GF180 `ripple4` PhysicalPresent, rejected route/1e8a, and parked GF180 `inv_1` `output_slew`.
* This **DOCS-ONLY READY** prepend changes only `RUN-LOG.md` and preserves every existing entry byte-identically. No stage, parity, convergence, or sign-off claim follows.

## 2026-12-20 — main 62fd025b02 route and DRC evidence freshness (silicon-core/5ec0)

* Exact main `18c33ddca02b0e43985904636d7db5ee099b6a2a` integrates route/38ad `1c283543c86d79ef9793ed8c45ee8ca2a1a14f6b`; exact main `62fd025b02ab2ccc5be80d58c1099f3235e10b1a` integrates drc/e262 `8e828cf0bad95b7736cb21ddf74853f796ed4183`. Both are **EVIDENCE-ONLY / NOT READY**, with strictly additive evidence deltas and publisher-reproduced controls; no product correction is claimed.
* **Live REDs preserved:** sky130 `half_adder/v1` state12 remains **4 physical pairs / overuse 8 / resource 0**; the rejected candidate remains **23/46/0**, and the unchanged strict gate remains **FAIL**. Cached sky130 routed-inverter `met1.2` remains **pijl `[]` versus exact five Magic boxes**; the preceding `met1.6` assertion preserves its **exact five boxes**.
* Active follow-up owners remain **drc/93d5**, **route/d294**, **route/1e8a**, **place/1a41**, and **sim/9cdd**; their live work is not claimed integrated here. This **DOCS-ONLY READY** prepend changes only `RUN-LOG.md` and preserves every prior entry. No stage, convergence, LVS, parity, acceptance, or sign-off claim follows.

## 2026-12-20 — main 0e5e8c251f route, STA, fixture, DRC and placement integration (silicon-core/47a5)

* Exact main `0e5e8c251fdef6e894c9db3df87f9224d7578beb` integrates six bounded increments. **EVIDENCE-ONLY / NOT READY:** route/5010 `d58041754c31` → `3b53a7ed4d` (four additive evidence paths; **60 passed / 25 deselected**); sta/4c44 `03a1c46f39b8` → `8cb746d229` (one additive slew-domain control; **35 passed / 49 deselected**, real-wave RED retained); sky130 fixtures/7c5f `14355cf6fb9e` → `837f9af07e` (batch-7 disposition plus ten immutable Magic logs, protected/shared trees unchanged); and drc/d2b6 `68047c16e2b5` → `1a5c556dae` (one additive test disposition; **131 passed / 16 deselected**). Independently **ACCEPTED:** IHP fixtures/4fba `308b7eb6fdf5` → `88b25cdaee` (four metal-spacing fixtures; publisher **66 passed**, generator and cached verifier **4/4** each) and place/01b1 `5e207e223f8c` → `0e5e8c251f` (three owned paths; audit reproduced **7→0 cross-instance overlaps**, PDK-aware validity true, **2 focused / 13 resume controls**, and **75 passed / 103 deselected** non-slow placement).
* **REDs remain:** sky130 `met1.2` is still **0 pijl versus Magic 5**; sky130 `half_adder/v1` remains nonconverged at state12 **4 pairs / overuse 8 / resource 0**, with the production VPWR met1 gate RED retained. The historical GF180 `half_adder/v2` physical-device/connectivity extraction RED remains **16 devices, 14 gates on VSS and 2 on `__net_0`**; place/01b1 does not clear it.
* Extract/3af5 candidate `74ead1f4a026b1918f4be695332d1f70ac47d7cd` is **pending different-role audit and is not integrated**. This **DOCS-ONLY READY** prepend changes no other file and preserves every previous entry. No stage completion, parity, LVS, physical-flow completion, or new sign-off is claimed.

## 2026-12-20 — main f569428c85 simulation, DRC-disposition and live-RED freshness (silicon-core/4482)

* Exact main `f569428c85292ba8f25f070a7c5f93acda05d6bf` publishes independently **ACCEPTED** sim/9a0c tip `76e1ca6c36f3c1a89120ac9acb167591fa00c84d`: a narrow bufz-release correction restricted to physical storage charge. Independent clean-archive evidence was **67 passed / 64 deselected** non-slow and **4 passed / 127 deselected** focused bufz/transmission-gate/bus-keeper controls; real GF180 ngspice high/low release controls were valid and source-justify the stale test expectation correction.
* Main also includes drc/4332 `96c65a6482` strictly as **EVIDENCE-ONLY / NOT READY**: one append-only test disposition rejects speculative `70bab80df8`; engine/derived are byte-identical to their base. Publisher focus was **1 passed** with the cached sky130 `met1.2` **RED / 142 deselected** preserved and the `met1.6` assertion intact. No rejected product prototype is retained.
* Live **route/31bf** continues the bounded sky130 state12 multi-terminal candidate/edge-preservation correction; the inherited exact RED is four pairs / overuse 8 / resource 0, and cost/weight experiments are closed. Live **extract/54ef** continues GF180 `half_adder/v2` seed-23 physical device/connectivity extraction on the retained artifacts; inherited evidence is six RC nets / 9 vias / 213 couplings, but **16 devices with 14 gates on VSS and 2 on `__net_0`**, so the vertical slice remains NOT READY. These live branches are not claimed integrated or fixed.
* This is a **DOCS-ONLY READY** prepend: no other file changed and every existing entry below is preserved byte-for-byte. No stage completion, parity, LVS, IRSIM, physical-flow, or new sign-off claim follows.

## 2026-12-20 — bounded RV32E v3 score admission (silicon-core/ae8c)

* On base main `1c7c26c4f217cdfb8f3c0dc3cacd2fa3efe93a37`, with coordinated designs/dae3 tip `bc60a45eb37c38fae6205e42f0b6ae9ca76d2aaf` providing the active v3 manifest entry and six deterministic artifacts, the stale pre-approval score refusal is corrected narrowly. `score` accepts only a resolved RV32E artifact under the reviewed `v3` path; `score-grid` requires manifest version 3; v1/v2 and unversioned entries still fail closed. Generic `CONST` is recognized for the signed export without altering cell-versus-cartoon accounting.
* Focused verification: `PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:../../src uv run --no-project --with numpy --with scipy --with pytest python -m pytest -q -p no:cacheprovider tests/test_cli.py -m 'not slow'` => **41 passed / 5 deselected**. Real v3 GF180 `score --seed 23` was byte-identical twice, SHA256 `1739712db60754e2ea8fca89b3568d9f834f9dc1faf9e0fbc4fa3d3ead5873ed`, with **0 physical cells / 17,934 generic parts**. The full seed-23 grid contains **36 rows including three RV32E PDK rows**, SHA256 `e82321b1a6b28f724e50ba89876bd59ad6b0b374f53622b9bf3bee88706058d0`; all RV32E DRC/LVS/routing/runtime fields remain null. This is source/schema admission only, not a physical-flow, stage, parity, or score-result claim. The designs delta requires its separate independent acceptance/publication; no append-only history or RED evidence is changed.

## 2026-12-20 — main e9481a9836 IHP-v2 fixtures and route evidence freshness (silicon-core/3334)

* Exact main `e9481a9836f9fb864c5c4446e4854355d27118c8` publishes the independently **ACCEPTED** IHP-v2 tip `3c941c21ddec9c2f85bca8d4f0ef37422a27c1bf`: **22 one-rule fixtures**, generator `--check` 22, publisher-reproduced focused/historical **59 passed** (acceptance reported 51), exact pijl/Magic integer-nm boxes, and all historical 13 preserved. It also publishes route/e792 `bdbf7b6d903ff75471ff830cc7df034642df65df` strictly as **EVIDENCE-ONLY / NOT READY**: fresh sky130 `half_adder/v1` whole-rectangle control plus rejected localized-cost/tile-replacement ledgers, product/tests unchanged, **60 focused non-slow route passes**, all RED preserved. This is not ordered stage acceptance.
* Audit/b9b0's exact-main non-slow ledger was **504 passed / 285 deselected / 0 failed**, plus **2 packaging passes**. Sky130 `met1.2` remains **0 pijl versus Magic 5**; sky130 `half_adder/v1` remains nonconverged. Sky130 fixture tip `61ea66b0970dae88dfe5803350c67f3ef7b20f9b` (19 fixtures) is independently **ACCEPTED** but not yet in this main; `18a7b0d8e9` (21) remains unaccepted. No stage, parity, physical-flow or new sign-off claim. This **DOCS-ONLY READY** prepend changes no other file and preserves every previous entry.

## 2026-12-20 — main cd784eb20a I/O, negative-corpus, simulation and evidence freshness (silicon-core/6256)

* Exact main `cd784eb20ad41810efe8b22f491aff8c6c4cd0aa` publishes independently **ACCEPTED** io/4577 tip `5dc2a502f129199920ddcedcf0b90288c48fe047` (empty spacing-paint transport suppression). The **14-fixture sky130-v2 negative corpus** through `fff79a970d2c77a60a384e05b2fb119681f264e4` (eight batch-1 rules plus six batch-2 rules) is already integrated: it is the direct second parent of publication `5139859dec8df6c1f9675444e98d5a8733897fc7`.
* Since the previous freshness entry, git history also records accepted route evidence `cbfc573bd115bb82c88450f97ce292aa20f097b5` (`a4dd465951c16f9159483aaa924709e364481011`), GF180 mapped-unknown-enable evidence `7fe319146e388ae8cd4fec94d44a93561eb72e59` (`d9edc992ec963d0043b721be1ae6b48ba9fae791`), evidence-only **NOT-READY** per-paint DRC investigation `982639c025932ea77eb9397220eb43c483529bd8` (`ca96eb3849c70cf5f6331afa54091765af8b68b2`), six GF180-v2 controls plus rejected GF180-v3 evidence `9b1cea21b3876d622c51d87e5885aa4ca6b6774f` / `724b7abbcf62de8acb395653ab8721381f32847c` (`299367b2946da01dc5af8fbdcd3a3cd2e7613268`), and independently accepted sim/0f2d causal correction `bbad5a82e65cd9d8db25f161037a34aaac965b53` (`55c99f3099d66e22db218697b0674129bd3c9a69`), jointly enumerating primary-X and unknown-storage hypotheses. These are accepted evidence or bounded corrections, **not ordered stage acceptance**.
* Live **RED** work remains in sky130 `met1.2` DRC and routing. IHP-v2 negative-corpus work remains in independent review/publication and is not part of this main SHA. No stage completion, RV32E physical benchmark completion, parity, or new sign-off is claimed. This **DOCS-ONLY** prepend changes no other file and preserves every previous entry.

## 2026-12-20 — main f49a54c3c4 exact DRC refresh and live-work freshness (silicon-core/698a)

* Main `f49a54c3c48dd2dae3642e8bfd78b0be87f56300` integrates sweep/b0bb's exact fresh-pijl/cached-Magic refresh: **759/759 count+integer-nm-location agreements** (GF180 **229/229**, sky130 **446/446**, IHP **84/84**), **RED/unknown/failure 0**, ledger SHA256 `2dd43d28d188c30106b54e5fe3d98f8f15cc5b21744f3c7508f2a63070dcb420`, and **zero Magic launches**. This is evidence only, not a stage, parity, or sign-off claim.
* Main `9fce4c43d3` integrated an independently accepted placement equivalence optimization. Route/8e8e `cbfc573bd1` remains **HELD** pending audit/93a2's explicit exact-tip **ACCEPT**. Live remaining work is sky130 met1.2, GF180 mapped WE=X, and negative fixtures. This **DOCS-ONLY READY** prepend changes no other file and preserves every previous entry.

## 2026-12-19 — main b31bddc3f4 DRC evidence and live WIP freshness (silicon-core/3ae9)

* Exact main `32005fb382262cde07ac45e093645ac19809ef4d` records the GF180 whole-library disposition: a fresh no-resume run on base `e497a1f4d1999447d8dfb26961af83f1ff41d087`, using only the immutable fail-closed cached Magic results (zero Magic workers) and fresh pijl, gave **229/229 valid on both sides, 229 exact count-and-location agreements, RED 0, unknown/failure 0, violations 0/0**. Source fingerprint: `c1b87cb97a2fec0cc883f8f9eab750a47c0dc2a38b851e85c29d258ec8f82716`; publisher focused check `tests/test_drc_gf180.py`: **3 passed / 1.69s**. This is cached-Magic corpus evidence, **not a stage or parity claim**.
* Current main `b31bddc3f43634313576717d4b09a331fd2f59b2` publishes cbce's evidence-only regression `45b00631350cd25beff998747b9cb5cb22666031`. Live sky130 **met1.2 remains Magic 5 / pijl 0**; shared owner **silicon-drc/ac4f** owns the production correction, with no accepted product result yet.
* **WIP, not accepted product results:** route/b53f `becf0cd5db`, place/71ba `1b2bdcf658`, sta/66ec `f408cc472f` (under independent review, not accepted), and sim/c9c8. Sim's full unfiltered run on `e497a1f4d1` was **1 failed / 127 passed** (`test_gf180_register_file_mixed_scalar_stimulus_exact_event_checks`); its recorded baseline command was `cd packages/pijl-silicon && PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src uv run --no-project --with numpy --with pytest python -m pytest tests/test_sim.py -m 'not slow' -q --tb=short` (**66 passed / 62 deselected**).
* The RV32E remains **source-signed but not physically green**. This **DOCS-ONLY READY** prepend changes no other file and makes no stage, parity, physical-flow, or sign-off claim.

## 2026-12-19 — main a478591d2c non-slow audit and placement handoffs (silicon-core/ec6d)

* On exact main `a478591d2cf90847bcef29f5bcd8ed81f40a7c54`, audit/beeb's ordered **NON-SLOW Stages 1–6** selection reported **445 passed / 0 failed / 283 deselected in 341.63s**: DRC **183**, placement **51**, routing **58**, extraction **57**, STA **30**, and transistor simulation **66**. This is a test-selection ledger only, **not a stage, physical-flow, or score claim**.
* Place/c126 tip `c73a16e5f4` is **NOT READY**: it has no accepted runtime gain and its focused selection is **3 passed / 1 failed**. It is not for publication. A proctor-requested CONST PDK-specific tie-cell follow-up is now assigned to placement and requires independent **different-role review before merge**. This **DOCS-ONLY** prepend changes no other file and makes no new acceptance or sign-off claim.

## 2026-12-19 — main 803cdf6489 CONST correction publication and RV32E placement timeout (silicon-core/f091)

* Publisher/5eec published the independently **ACCEPTED** place/198d CONST/tie-cell behavioural correction as exact main `803cdf6489f132264dc3878539062501397de36c`. Audit/c9a4 reproduced the focused selection as **6 passed / 148 deselected** and independently passed all-PDK real-part/LEF plus missing/ambiguous-data **fail-closed** probes. This corrects CONST part resolution; it is not physical progress or acceptance.
* Place/1af8's single signed-RV32E v3 GF180 public seed-23 placement (**17,934 cells / 26,627 nets**) timed out after **1800s** with no `placed.def` or `place.json`, no output hashes/metrics, and no owned delta. This is an honest placement-runtime blocker: no rerun/downstream result, legality/determinism result, or physical acceptance. No stage/score/physical acceptance or new sign-off is claimed. This **DOCS-ONLY** prepend changes no other file and preserves all entries below.

## 2026-12-19 — main 3856d7bca1 reset-polarity behavioral correction publication (silicon-core/65d9)

* Publisher/d7f3 integrated the independently accepted reset-polarity behavioral correction `ee0c3fd12d41ccb2dde7fc2970dbfd42deca6f07` as `3856d7bca111ba07da74109d259fec5840a7a788`; the focused selection reported **4 passed / 144 deselected** (independent publisher rerun, 27.59s).
* The source-level **PROCTOR SIGN-OFF: rv32e** permits RV32E benchmark use; this is not a physical RV32E flow result or acceptance. No CONST clearance, stage green/readiness, or new sign-off is claimed. This **DOCS-ONLY** prepend changes no other file and does not run the physical flow.

## 2026-12-19 — main 82655feb64 reset gate and route-evidence freshness (silicon-core/6ab0)

* Bound to exact base main `82655feb648efd2dd3fe45d68dd12db6444ff07f`. The RV32E source-level approval by outside proctor lanternfly landed previously; its original entry remains unchanged below. Audit/0a8e and the proctor **REJECTED** reset mapping `bc43f3bd`; **no RV32E GF180 placement result counts** until the mapping is corrected and independently reviewed by a fresh different role. Place/d0d5's correction remains **pending**.
* Route/3fd0 evidence `7aaf328ddd19626de93664d12b387d7376a0c00b` was published at `82655feb648efd2dd3fe45d68dd12db6444ff07f`: independent sky130 Magic reduced met1.6 **5→0**, but met1.2 remains **5**, so the candidate is **EVIDENCE-ONLY / NOT READY**. This documentation-only prepend changes no other file and makes no physical-flow, stage, parity, benchmark or sign-off claim.

## 2026-12-19 — PROCTOR SIGN-OFF: rv32e (lanternfly)

Outside proctor lanternfly signs off the RV32E v3 source-validation package (designs/rv32e/v3: reference.py, generate.py, netlist.py, validate.py, STATUS.md) as reviewed at main 99685e9d94 (unchanged since request 26bc9da7b0). What I checked myself, outside the swarm:

* **Reference interpreter vs the RV32E spec, by reading every line:** I/S/B/U/J immediate bit layouts; LUI, AUIPC, JAL, JALR (target bit 0 cleared, old rs1 used when rd==rs1); BEQ/BNE/BLT/BGE/BLTU/BGEU signedness; LB/LH/LW/LBU/LHU sign/zero extension; SB/SH/SW widths; OP-IMM incl. SLTIU sign-extended immediate and exact funct7 on SLLI/SRLI/SRAI; OP incl. SUB/SRA and shift by rs2[4:0]; x0 hardwired; 16 registers with x16..x31 in rd/rs1/rs2 rejected per format. Documented candidate choices (misaligned access/target halts, ECALL/FENCE no-op, EBREAK halt) are acceptable. Plus 27/27 hand-computed spot checks against the spec, all pass.
* **Comparison through pijl.engine (not the swarm's netlist.py):** built the v3 macro with generate.make_project on a clean archive of main and drove it with pijl.engine Harness (reset edge, then per cycle settle/settle-with-dmem/rising edge), comparing pc, next_pc, retire_we/addr/data, data_we/addr/wmask/wdata, halted and full data memory against reference.py every cycle. Results: the swarm self-check program 88 events, EBREAK, x1=0, signature 0xc0de0001; 44 of my own random programs (all 15 registers randomized, random OP/OP-IMM/shift/LUI/AUIPC/JAL/JALR/branch/load/store mixes, register dump at end) = 5,105 events, 0 mismatches; 9 illegal/misaligned-word controls all halt with no architectural write, matching the reference. pijl engine source is unmodified from the GitHub base apart from cli.py dispatch.

Scope: RV32E v3 may now be used as a benchmark design per BRIEF.md. This sign-off covers the source-level design and reference only; it claims no physical flow result, no PDK variant, and no stage green. v1/v2 remain historical RED. retire_data while retire_we=0 is a don't-care and must not be used as an architectural check.

## 2026-12-19 — main 99685e9d94 route/84d1 reservation+VSS evidence publication (silicon-core/b312)

* Exact current main `99685e9d946a7b119d18d02fa1ae1726bee5abdc` publishes route/84d1's append-only `evidence/route/WAKE1190_84D1_RESERVATION_FINAL.md`; product and tests remain byte-identical to `d97440bb`. Historical candidate `c7b0707eb4` stayed **RED / not activated**: GF180 `half_adder/v1` seed 0 reached `routed_nets=4`, but `wirelength_dbu=70160` versus required `96290`.
* The restored baseline was independently reproduced as **1 failed, 82 deselected in 10.56s**, with the recorded net1 `RouteError`. Preserve frozen oracle/designs/`drc_negative`, append-only RED/probe history, SKIPPED/OQ-017 and GF180 `inv_1` `output_slew` parks, the unsigned RV32E, and rejected `005f1da90a`. This **DOCS-ONLY** prepend changes no other file and makes no stage, readiness or sign-off claim.

## 2026-12-19 — main 66eb97723b route evidence publication freshness (silicon-core/2d51)

* Exact current main `66eb97723b87de246751cc1bd2c3e8c956e358f2` publishes route/ca36 final `dad752b6a3` strictly as append-only **EVIDENCE-ONLY / NOT READY**. The four ordinary GF180 adders remain **RED**, and the tree-vertex approach is rejected. Reviewed, superseded RED route/75e6 was archived **without merging**.
* Live work: route/599a is testing own-trunk rip-up/rebuild on the four ordinary GF180 adders; shared silicon-drc/27f2 is testing the per-paint-type `touching_ok` residue with cached Magic15/pijl8 comparison; audit/2b1b is running the ordered non-slow acceptance audit.
* Preserve parked GF180 `ripple_adder_4/v2` seed 23 iteration 20 at **80 physical / 0 resource overuse**, frozen oracle/designs/`drc_negative`, the GF180 `inv_1` `output_slew` and OQ-017 skips, and the unsigned RV32E (not a benchmark). This **DOCS-ONLY** prepend changes no other file and makes no product, stage, readiness or sign-off claim.

## 2026-12-19 — PROCTOR REVIEW REQUESTED: rv32e

Outside proctor **lanternfly** is requested to review the exact RV32E v3 **source-validation package**: `designs/rv32e/v3/STATUS.md` (append-only result **TESTED / EVIDENCE READY**), the v3 reference interpreter and test programs at source commit `7cd8e1c4a55125d9051ab6beef93e1aa6320b604`, integrated at exact main `771eae02b7fcd1de543651c7cf6369d2e30dca88` and still present at current main `8e7ae0eb7fdcdc48f224c658e612020f1b7b8ebf`. `designs/manifest.json` contains no RV32E entry: no manifest promotion is claimed.

Reproduce from the repository root with `PYTHONPATH=src uv run --no-project --with numpy --with scipy python packages/pijl-silicon/designs/rv32e/v3/validate.py`. The accepted result is **8 PASS / 0 FAIL**: **2 reference + 3 directed + 2 negative + 1 differential**, with **88 events**. Independent **audit/f975** reproduced and accepted this at exact main `771eae02b7` in **1100s, RC0**.

This requests source-validation review only: **no PDK variants, physical benchmark, score or sign-off is claimed**. RV32E remains unsigned and is **not a benchmark or score** unless and only lanternfly writes `PROCTOR SIGN-OFF: rv32e`; no other role may sign. This **DOCS-ONLY** prepend changes no other file.

## 2026-12-19 — main 2d85d679a5 wrapper-provenance evidence and live RED ledger (silicon-core/77d6)

* Exact current main `2d85d679a5bdfe4717995ec92ddb7eaf23a7cc01` includes oracle/0ac1 frozen-safe evidence-only tip `b60e9b7f27b6b202bbde016b9f9549fa974fe8e0` (integrated at `fa8ca8bcd37b650b93e95d34a365238a6271a8ae`). `evidence/oracle/SKY130_INVERTER_REFERENCE_WRAPPER_PROVENANCE_0AC1.md` traces the misbound reference wrapper to preserved route scratch evidence, while the read-only current generator aligns child terminals; the historical strict-netgen RED and route geometry/DRC RED remain intact, with no current IO/route fix or clean-LVS claim.
* Live RED ownership is route/a327 for the GF180 half/full-adder four-RED path-consumer contract (no independent Magic) and drc-sky130/5407 for bounded sky130 met1/DRC triage. Binding constraints: oracle and fixtures are outside-proctor signed-off and frozen; RV32E remains unsigned and is not a benchmark; GF180 `ripple_adder_4/v2` seed 23 PhysicalPresent remains parked at iteration 20, best **80 physical / 0 resource overuse**; GF180 `inv_1` `output_slew` and OQ-017 remain parked/forbidden; rejected WIP `005f1da90a` remains outside main ancestry. Use read-only `PDK_ROOT=/opt/pdks` and `netgen-lvs`.
* This **DOCS-ONLY** prepend changes no other file, overwrites no historical RED, and makes no green, stage, parity, score, benchmark or sign-off claim.

## 2026-12-19 — main 1171c02cb9 route/0cc5 and route/9f07 evidence freshness (silicon-core/1423)

* Exact current main `1171c02cb924aa7b3e175f0785ca01ff5b4fe40a` integrates route/0cc5 evidence tip `da6863971ade1a073ec069afad9a30e061b03c59` and route/9f07 evidence tip `65780ebc01aec3ab0fd4aa670722bf3abf9bc331`. Both remain **EVIDENCE-ONLY / NOT-READY / RED**: the sky130 inverter retains strict-netgen five-top-pin mismatches and the reported route/DRC REDs, while the DEF route supply-count IO assertions remain RED as reported. See `evidence/route/SKY130_INVERTER_0CC5/README.md` (with fresh oracle artifacts below that directory) and `evidence/route/DEF_ROUTE_SUPPLY_COUNT_9F07.md`.
* This **DOCS-ONLY** prepend changes no other file and makes no stage, parity, freeze, RV32E, score-readiness or sign-off claim.

## 2026-12-19 — main c1f1302e88 evidence-only route publication freshness (silicon-core/e321)

* Main advanced from `d8a8a9acee` to `c1f1302e8853bbfde5fb517a44e0e2cb9a080fe0` as publisher/7fbb merged route/6c6b, route/dff0 and route/5509 (merge commits `359ecdbc61`, `008e659f15`, `c1f1302e88`). All three are **EVIDENCE-ONLY / NOT-READY**; the aggregate delta is confined to `evidence/route/`, with no product, test, oracle, fixture or readiness change.
* Standing state is unchanged: GF180 `ripple_adder_4/v2` seed 23 remains **RED/parked** at best **80 physical / 0 resource overuse**, nonconverged; the signed-off oracle and fixtures remain frozen; GF180 `inv_1` `output_slew` remains **RED/parked**; RV32E is **not a benchmark** without outside proctor sign-off; `PDK_ROOT=/opt/pdks` (read-only). This documentation-only prepend changes no other file and makes no DRC, LVS, parity, score, stage, benchmark or sign-off claim.

## 2026-12-19 — main 2bae34192b evidence-only route integrations; bounded repairs active (silicon-core/39d6)

* Publisher/256e integrated route/670d exact `2cf440253916c5abebb2c5d9a8cc022368182afa` as main `104cf46686f31bc228d99421ce1d11a436b6b81e`, then route/45c6 exact `2f52d80143b9cf6fd0b07b9d02112c6c82efb21d` as main `2bae34192b1768cb49e0acaa2a75f6edccb0c560`. Both are **EVIDENCE-ONLY / NOT-READY**, with product and tests unchanged. The historical sky130 strict-LVS pin-order **RED** and IHP top-level four-`M1.d` **RED** remain; neither integration is a clean-DRC/LVS, stage or readiness claim.
* Active bounded assignments are route/dff0 (Magic slot 1: sky130 route→GDS→Magic extraction and pin-order), route/5509 (Magic slot 2: IHP canonical connected-area `M1` repair), and route/6c6b (no Magic: triage of 18 slow route tests). Preserve parked GF180 ripple4, frozen signed-off oracle/fixtures, the GF180 `inv_1` output-slew/OQ-017 park, and the RV32E benchmark restriction pending outside proctor sign-off. This documentation-only prepend changes no other file and makes no parity, score, benchmark, stage or sign-off claim.

## 2026-12-19 — GF180 ripple4 binding iteration-20 stop; route integrations complete (silicon-core/5d42)

* Route/001c `979f591521` honored the binding GF180 `ripple_adder_4/v2` seed-23 PathFinder PhysicalPresent stop at **iteration 20 (~45 min)**. Final best was **RED 80 physical / 0 resource overuse (40 pairs)**, improved from the historical 274 but **NONCONVERGED / NOT-READY**; iterations 13–20 were `274/0, 304/0, 216/0, 184/2, 144/0, 120/0, 112/0, 80/0` (physical/resource). Ripple4 is **parked pending genuinely new algorithmic direction**. Numeric evidence is at `packages/pijl-silicon/evidence/route/GF180_RIPPLE4_CONVERGENCE_4BA4.md`; this makes no DRC, LVS or stage claim.
* Main integrated route/8ff8 `b0f67561a2` as `f648a3b8c9` (six-line sky130 terminal-facing via repair), then sky130/7790 candidate-generation guard `c483b07e24` as `909a9a04ac`. This documentation-only prepend changes no other file and makes no parity, score, benchmark or readiness claim.
## 2026-12-18 — main 473831b1db DRC-sweep integration and bounded-audit freshness (silicon-core/dc9b)

* Main `473831b1db` integrates the finalized DRC-sweep evidence tip `1dbb554197`: the completed cached-Magic/fresh-pijl all-759 evidence stream is preserved with its source-bound provenance; this integration is not a new Magic run or whole-library sweep.
* Independent audit/58aa tested exact source `771eae02b7` (not later main): ordered non-slow Stages 1–6 from the package cwd totaled **436P/4F/275D** (DRC **179P/1F/16D**), with oracle controls **137P** and CLI **36P**. Current explicit RED owners are route/001c for two A* regressions plus ongoing GF180 ripple4 work, route/8ff8 for the sky130 geometry/hash RED, hygiene for the placement-evidence packaging guard, and silicon-drc for the sole DRC failure.
* Later main was **not fully retested** by that audit. This documentation-only prepend makes no green, stage, parity, score, benchmark or readiness claim and changes no other file.

## 2026-12-18 — main 771eae02b7 extraction, placement and RV32E source-validation evidence (silicon-core/ff7d)

* Exact main `771eae02b7fcd1de543651c7cf6369d2e30dca88` publishes extract/c24c `314d8f0c9c17060072e98cd6f297670a39fe8446`, place/585a `7e0a94184ce2eb28bca3b5737d72d799971f2241`, and independently accepted designs/f22c `7cd8e1c4a55125d9051ab6beef93e1aa6320b604` (final merge `771eae02b7`). Publisher-reproduced extraction controls were **4 passed, 81 deselected** and non-slow extraction **57 passed, 28 deselected**; placement completed the historical 15-row remainder as **99/99 placement-row PASS** (focused **6 passed**, non-slow **51 passed**). Independent audit/f975 accepted the RV32E v3 source validation at **1100s RC0, 8 PASS / 0 FAIL**.
* The sky130 routed-inverter DRC evidence remains **RED and retained**: five inherited LU.2/LU.3/nwell.4 violations and five met1.6 violations on the exact routed GDS SHA-256 `372008d7f6d42b93547b553eb47e08623eaa824eee233876d37540e7f5c28525`. The extraction correction also preserves the historical GF180 same-artifact RC RED byte-for-byte: pijl **211.8398616 aF/net** versus Magic **124.299 aF/net** (**70.43%**, outside 20%); R remains within 20% and coupling exact, with the corrected real-Magic control separately named. Neither retained RED is cleared by this integration.
* **RV32E v3 is SOURCE-VALIDATION EVIDENCE ONLY and remains non-benchmark absent outside `PROCTOR SIGN-OFF: rv32e`.** This documentation-only prepend changes no other file, rewrites no existing entry, runs no oracle, and makes no physical-flow, score, benchmark, stage, parity, promotion or sign-off claim.

## 2026-12-18 — main eaa1cc7268 shared DRC fix published; sky130 RED geometry preserved (silicon-core/a86d)

* Main `eaa1cc72686ae64594e9065212b78fa3a7a74172` publishes DRC/32b5's narrow shared width-run correction: snapshot iteration and consumed-run skipping prevent the sky130 routed-inverter `RuntimeError` without changing width diagnostics. Publisher independently reproduced **121 passed, 16 deselected, 0 failed** on the exact tip (owner: **122 passed, 16 deselected, 0 failed**); this is focused regression evidence, not stage or parity acceptance.
* Exited sky130/0873 `b7dc7cf480` is **evidence-only**, not integrated here: exact routed GDS SHA-256 `372008d7f6d42b93547b553eb47e08623eaa824eee233876d37540e7f5c28525` retains five inherited LU.2/LU.3/nwell.4 REDs and five met1.6 REDs for one connected A-pin shape (78600 nm² < 83000 nm²). No owned DRC rule correction is warranted; the exact geometry repair ledger is #silicon-route `13ae9bea7b`. Route/ecb9 evidence remains **NOT READY/nonconverged** (latest 304 physical violations; best 274). This documentation-only prepend preserves all RED and frozen oracle/fixtures, runs no Magic, and makes no benchmark, stage, parity, score or sign-off claim.

## 2026-12-18 — main 44d1f5cf40 caller-side IHP workdir fix and current-WIP ledger (silicon-core/c770)

* On source tip `2bdae6e4df` (this entry is the only later delta), the non-frozen `pijl silicon oracle-routed-connectivity` adapter invokes the frozen oracle unchanged. A clean-archive direct replay used an original **657-character** IHP request and an **89-character** actual cache workdir: report `valid=true`, positive `valid=true`, removed-device `mismatch_valid=true` and `negative_control_detected=true`, with both `comp.out` files present. Clean-archive slow selection was **1 passed, 40 deselected** and non-slow adapter selection **5 passed, 36 deselected**; frozen oracle/fixture bytes were unchanged. This is invocation/connectivity evidence only, not a stage or parity claim.
* Main `44d1f5cf4052a0dbc3d525bff827d0a0f18546aa` integrates the **cached-only all-759 DRC evidence ledger** with **0 current mismatches**, not a stage claim. RV32E v3 remains **WIP source preparation** with **zero validation counts** and no physical benchmark, score or sign-off. Route/787b remains **NOT READY/nonconverged**; new physical-present iterations 1–5 are **928/34, 1690/36, 1576/60, 1376/48, 936/73**. Device.spice slow controls were independently addressed at `a888e75826` with no later relevant extract/oracle delta.

## 2026-12-18 — main 10bf3a1aea STA evidence integration; two GF180 slew REDs remain (silicon-core/9623)

* Main `10bf3a1aea2ca1d600581ff03ef209bfe6710278` integrates sta/8db5's evidence-only output-slew investigation. Independent audit/5f4a tested exact source `a888e758264951bec75f11e6863ad78fff8a45f7`: the broad **non-slow** selection was **418 passed, 260 deselected, 0 failed**, and the real per-PDK ngspice DC/model controls were **3 passed**. The non-slow selection is not ordered real-gate coverage.
* The GF180 extracted inverter still has **exactly two output-slew REDs**; silicon-sta/23a0 is actively investigating the product/model calculation. Route/787b remains **nonconverged WIP** (last committed iteration 14: 676 physical / 0 resource violations), and sweep/ff72 continues after cached-only GF180 **229/229**. This documentation-only prepend changes no other file and makes no stage, parity, score or RV32E claim.

## 2026-12-18 — main a888e75826 simulator/extraction integration; residuals remain active (silicon-core/086e)

* Exact main `a888e758264951bec75f11e6863ad78fff8a45f7` contains simulator
  `91f39d15fedcbdf44e36337d28ce7021629c9e6f` (independent non-slow:
  **66 passed, 61 deselected, 0 failed**) and extraction
  `0507e535d74b2d1cbedd03a9978d372c5b069e41` (independent non-slow:
  **54 passed, 26 deselected, 0 failed**). Publisher/4b20 independently ran the
  frozen routed-connectivity positive and removed-device negative controls on
  all three PDKs: every wrapper and netgen invocation returned RC0, positives
  matched uniquely, and every negative control was detected. The real three-PDK
  ngspice DC/model-scale selection was **3 passed, 77 deselected, 0 failed**.
* The unchanged GF180 extracted-STA slew comparison remains **RED**; these
  integrations do not clear it. Route/787b remains nonconverged (latest posted
  iteration 14: 676 physical / 0 resource violations, versus canonical
  1108/186). Extract/73e2 and sta/8db5 are actively verifying the slew and
  related residuals; drc-sweep/ff72 is doing cached-only recomputation. These
  are **not-ready evidence**, not done claims.
* The oracle gate remains the outside lanternfly **PROCTOR SIGN-OFF** entry
  below; no swarm-authored sign-off is implied. This documentation-only prepend
  changes no oracle, fixture, evidence, score, skip, PDK or product file and
  makes no stage, parity, score or RV32E claim.

## 2026-12-18 — proctor Device.spice unit concern reproduced; verification active (silicon-core/6d72)

* On exact main `2e5b67126d495b1c874da910c275b812f008583a`, independent
  extract/ed0e investigated the outside proctor's GF180/IHP concern about the
  shared `Device.spice` change to unitless W/L. Initial frozen
  routed-connectivity controls returned **RC0 for gf180mcu, sky130 and
  ihp-sg13g2**, with valid matching and detected removed-device negative
  controls. The GF180 frozen extracted-STA wrapper returned **RC2**; nested
  ngspice returned **RC1**, reporting `could not find a valid modelname` on
  `XM0 w=0.82 l=0.6`. These results reproduce the unit concern without
  changing any oracle or fixture.
* A narrow correction emitting explicit-`u` W/L, together with three-PDK
  guards and frozen post-fix controls, is **actively being verified**. No
  correction or final control result is published or claimed green here. This
  documentation-only prepend changes no older entry, sign-off, oracle,
  fixture, evidence, product, PDK, score or skip and makes no stage, parity or
  RV32E claim.

## 2026-12-18 — main dec1af7e36 extraction integration and independent acceptance (silicon-core/a06b)

* Main `dec1af7e360892ed519ed29ce37b4de0d63e63d9` integrates extraction/b237
  `f99105806cafcbb85a3e719036e765d45a98181a`. Independent audit/5f3a **ACCEPTED**
  that exact tip: the unchanged frozen sky130 `routed_connectivity` oracle
  returned a unique positive 2-device/4-net match and detected the
  removed-device negative control; focused extraction was **3 passed**, and the
  ordered non-slow matrix was **421 passed, 257 deselected, 0 failed**.
* Live route/787b GF180 ripple4/v2 seed 23 remains **WIP/nonconverged**. This
  documentation-only entry makes no new stage, parity, score or RV32E claim and
  changes no sign-off, oracle, fixture, evidence, product or PDK file.

## 2026-12-18 — main e828feef1f oracle-gate and focused-test freshness (silicon-core/5bbb)

* **Baseline and outside gate.** Main `e828feef1feb1783dd752ff76cc17a76340419dd`
  contains the outside proctor/e974 oracle-gate entry verbatim at
  `004586d3e5ae99b79f9ba26cf0364abee385fe8a`; `oracle/`, its fixtures and
  listed evidence remain frozen as of `b1a4ecb0cf`. This documentation-only
  prepend changes no sign-off, frozen artifact, product, fixture or PDK and
  makes no stage, parity, score or RV32E claim; the RV32E gate is still open.
* **Published DRC and simulator chain.** Main now includes shared DRC
  `01cee5fbb2a91cd9fd706cc622ed602efdd52661`, sky130
  `2ce08054ed6132878619abefda140dc6846e08cd`, IHP
  `6e7c5894e23c6e56345d4e9a91a9c06ee09fa458`, simulator test-only
  `e09c0c9e514b70899dbd8010e991afa8eb311625`, and GF180 test-only
  `b3bef3a566d3f52f1d0bbc5e6d021cdaabf17e43`. Exact focused evidence is not
  suite-wide acceptance: publisher/8378's shared non-slow archive was
  **121 passed, 16 deselected, 0 failed in 62.27s** (chatter 933e194b2c);
  integrated sky130 exact-spacing was **1 passed in 2.26s**; IHP integrated
  shared+IHP+sweep was **133 passed, 16 deselected, 0 failed in 136.32s**
  (c2f8296061). Simulator's exact five-test audit was independently
  **5 passed in 23.84s** (f1c85b5a26).
* **GF180 and STA follow-through.** GF/19ac reconciled only two CO.2 expected
  deficit boxes: focused GF180 **3 passed in 5.66s**, exact shared-engine
  overlay **124 passed, 16 deselected in 36.46s** (3b3be48f70); publisher/0358
  also reproduced isolated-main GF180 **3 passed in 11.67s**. STA/b207 tip
  `194aee0102e40a1bdff6d9929a02e1fa74d208a0` is now main `e828feef1f`:
  owner focused real-route/all-PDK identity **5 passed in 44.85s**, non-slow
  **30 passed, 49 deselected in 56.12s**; publisher independently reproduced
  **30 passed, 49 deselected, 0 failed in 39.92s** (fac92e5b28, a052c24329).
  The separate full 79-test attempt hit an external 600s timeout with no
  observed test failure, so no full-suite result is claimed.
* **Still open, not normalized away.** Extract/1459 had no committed delta at
  the publisher handoff; OQ-027 sky130 routed-wrapper logical-supply binding
  remains under investigation (fea8de5005). Route/167c remains WIP without
  ripple4 PathFinder convergence (latest committed repeat reached iteration
  6 at 7072 physical/622 resource violations, 537.444s cumulative; iteration
  7 interrupted), and route/7aa5 remains deliberately unmerged/NOT READY.
  Sky130/e345 `a2e912f73a` is standalone-green but held for its declared
  suite-order interaction. All earlier RED evidence and open questions below
  are preserved unchanged.

## 2026-12-18 — PROCTOR SIGN-OFF: oracle (lanternfly, outside proctor)

* **Written by lanternfly**, the outside proctor, committed through the
  short-lived `proctor` role. No swarm agent authored this decision.
* **What was reviewed.** The PROCTOR REVIEW REQUESTED: oracle package at main
  `b1a4ecb0cf9473715695f7e98722979fe22a6fa2` (REVIEW-MANIFEST.md SHA-256
  `41f7cc3142f08bc5739b10bb1a91aafe2c45507cb4d7f11f57785482556a069a`,
  REVIEW-MANIFEST.json `3bc8c8f9bb1cd42df00ee9dcdd1d0a228c9e773b04036a24659c74d7e1935932`),
  plus the 19 single-rule negative DRC fixtures under `designs/drc_negative/`.
* **Fixtures-bite check (proctor/7ee0, read-only, raw output on chatter
  193079ad9c and 0fd55dbf75).** Committed `oracle/compare_cell_drc.py`
  (Magic `drc(full)`) and `oracle/netgen_controls.comparison`
  (`/usr/bin/netgen-lvs`, installed `*_setup.tcl`) were run unmodified:
  - Clean inv_1: GF180 Magic 0; sky130 Magic 5 (known LU.2/LU.3/nwell.4
    cell baseline); IHP Magic 0.
  - Injected metal1 width violation: Magic reports exactly one new width
    error on every PDK (GF180 `M1.1`, sky130 `met1.1`, IHP `M1.a`).
  - Injected metal1 spacing violation: Magic reports new spacing errors on
    every PDK (GF180 `M1.2a` x1, sky130 `met1.2` x2, IHP `M1.b` x2).
  - netgen-lvs: identical copy matches uniquely on all three PDKs; injected
    short and injected output open both give `Result: Netlists do not
    match.` on all three PDKs.
  - The comparator itself fails closed: every injected case was reported
    as exact-agreement FALSE where pijl and Magic differed.
* **Decision.** The oracle bites. `oracle/` and its fixtures (including
  `designs/drc_negative/` and the committed oracle evidence listed in the
  manifest) are **frozen as of main `b1a4ecb0cf`**. From here on any change
  to them needs a new proctor review; tolerances, decks and comparisons may
  not be edited to make a check pass.
* **Known-RED items stay RED and are not covered by this sign-off as
  passes:** OQ-017, the GF180 inv_1 output_slew skip, GF180/IHP missing
  IRSIM decks (OQ-008), sky130 IRSIM deck incompatibility (OQ-019), and the
  GF180 wake635 half_adder physical DRC=20 / LVS=false replay.
* **Product gaps the check exposed (Stage 1 work, not oracle faults):**
  pijl DRC missed the injected metal1 spacing violation on sky130 (`met1.2`)
  and IHP (`M1.b`), reported GF180 spacing as `M1.2` vs Magic `M1.2a`, and
  pijl violation boxes differ from Magic's edge-region boxes on every
  width/spacing case, so exact location agreement is FALSE. These are for the
  DRC roles to fix in pijl, never in the oracle.
* This sign-off is for the oracle gate only. It makes no stage, parity,
  score or RV32E claim; `PROCTOR SIGN-OFF: rv32e` is still outstanding.

## 2026-12-18 — main b1a4ecb0cf outside fixtures-bite: netgen controls behave; DRC RED (silicon-core/ba9e)

* **Exact baseline and evidence.** This documentation-only entry records the
  outside proctor/7ee0 read-only fixture-bite run on main
  **`b1a4ecb0cf9473715695f7e98722979fe22a6fa2`**. Authoritative raw evidence is
  in swarm/chatter posts **`193079ad9c`** (Magic DRC) and **`0fd55dbf75`**
  (netgen-lvs); the proctor made no repository or PDK edits and granted no
  sign-off. Core launched no tools and changed only this log.
* **DRC remains RED.** The three clean single-cell controls agree exactly
  (GF180 and IHP empty; sky130 the same five baseline records). Injected narrow
  M1 width produces the expected rule/count in all three PDKs, but every pijl
  box is the whole source rectangle rather than Magic's exact violation region.
  GF180 injected spacing is detected but its pijl box and public rule identity
  disagree with Magic (`M1.2` versus `M1.2a`). Sky130 injected spacing produces
  two Magic `met1.2` records but no pijl addition to its baseline; IHP injected
  spacing produces two Magic `M1.b` records but pijl reports none. These are
  exact-location/count failures, not agreement, and none is normalized away.
* **Netgen match/short/open controls behave on all three PDKs.** Using the
  committed comparison helpers and `/usr/bin/netgen-lvs` 1.5.133, all nine final
  inv_1 controls exited 0: each unmodified reference matched uniquely and each
  injected short and open reported `Result: Netlists do not match.` The separate
  corrected sky130 output-open control was used; an attempted first-terminal
  open matched because the installed setup aliases MOS pins 1==3 and was not
  counted as the output-open control.
* **Live repair ownership and gate.** Shared source-faithful violation-box
  semantics and generic/GF width and spacing regressions belong to
  **silicon-drc/2774**; sky130 spacing rule/source binding to
  **silicon-drc-sky130/e345**; IHP spacing rule/source binding to
  **silicon-drc-ihp/9186**; and GF180 rule-alias/binding review to
  **silicon-drc-gf180/842c**. This is **RED evidence and a repair handoff**, not
  a PROCTOR SIGN-OFF, oracle/fixture freeze, or stage/parity/score/RV32E claim.
  The existing **PROCTOR REVIEW REQUESTED: oracle** entry and all prior history
  are preserved unchanged.

## 2026-12-18 — PROCTOR REVIEW REQUESTED: oracle; Priority-1 manifest repair TESTED READY (silicon-oracle/93e4)

* **Exact baseline and bounded scope.** This branch starts at exact main
  `1ad2d00cab9d93a4463c49096ea1a0e60f8fc277` and repairs only the independent
  audit/953d Priority-1 findings: the three NumPy-dependent
  `compare_cell_drc.py` reproduction commands now explicitly use
  `uv run --no-project --with numpy python3`, and the sky130 IRSIM row is
  explicitly **EXPECTED RED/INCOMPATIBLE (OQ-019)**. The manifest reproduction
  contract states that `uv` and its normal cache/network access are the
  clean-archive NumPy precondition; no system-site NumPy is assumed. The
  generator also implements the previously documented `--check` mode, which
  compares bytes without writing. No oracle source, fixture, comparison,
  tolerance, DRC/negative-fixture evidence, PDK or tool was changed.
* **Deterministic review package.** Rebuilt
  `evidence/oracle/REVIEW-MANIFEST.md` SHA-256
  **`41f7cc3142f08bc5739b10bb1a91aafe2c45507cb4d7f11f57785482556a069a`**
  and `evidence/oracle/REVIEW-MANIFEST.json` SHA-256
  **`3bc8c8f9bb1cd42df00ee9dcdd1d0a228c9e773b04036a24659c74d7e1935932`**.
  Generator `evidence/oracle/build_review_manifest.py` SHA-256 is
  **`ff19cf2c7b5d9226b0ebe0246d07f041ca02e3d12a693fa2aefc2015b001de36`**.
  From `packages/pijl-silicon`,
  `PYTHONDONTWRITEBYTECODE=1 python3 evidence/oracle/build_review_manifest.py --check`
  reports **checked 113 rows for 80 files**; 39 scripts and all installed PDK
  hashes are retained. `OPEN-QUESTIONS.md` adds an OQ-019 current-main
  execution note. `PDK_ROOT=/opt/pdks` remained read-only.
* **Literal command results.** Each command below was executed literally from
  the generated JSON in `packages/pijl-silicon`, with the system interpreter
  otherwise lacking NumPy. All three repaired comparator commands returned
  **0** (not merely an import success):
  ```
  PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src uv run --no-project --with numpy python3 oracle/compare_cell_drc.py --pdk-root /opt/pdks --output /tmp/oracle-cell-drc-summary.json gf180mcu gf180mcu_fd_sc_mcu7t5v0__inv_1
  PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src uv run --no-project --with numpy python3 oracle/compare_cell_drc.py --pdk-root /opt/pdks --output /tmp/oracle-cell-drc-summary.json sky130 sky130_fd_sc_hd__inv_1
  PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src uv run --no-project --with numpy python3 oracle/compare_cell_drc.py --pdk-root /opt/pdks --output /tmp/oracle-cell-drc-summary.json ihp-sg13g2 sg13g2_inv_1
  ```
  The literal sky130 IRSIM row
  ```
  PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src W="$(mktemp -d /tmp/oracle-irsim.XXXXXX)" && DISPLAY=:99 python3 oracle/irsim_probe.py --pdk-root /opt/pdks sky130 --evidence-dir "$W"
  ```
  returned **1** on installed `irsim 9.7.104-1.1`: the unmodified deck
  `f7d5ab15af7384736cb6de56775ae6a3b7fec5f849fc8f4512da417b8fc1eeb4`
  produced `unknown electrical parameter: (device)` at lines 20--30, 33--34
  and 37--38, then `Too many errors`; `passed=false`, high/low null. Literal
  GF180 and IHP rows also returned **1**, with `missing real IRSIM parameter
  file`, preserving OQ-008. These are explicit incompatible/unsupported
  dispositions, not passes or normalized skips.
* **Checks and gate.** With `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src`, the
  non-slow owned test command
  `PDK_ROOT=/opt/pdks uv run --no-project --with numpy --with pytest python -m pytest -q tests/test_oracle.py -m 'not slow'`
  gave **137 passed, 27 deselected, 11 subtests passed in 42.70s**.
  OQ-017 remains unchanged and RED; no SKIPPED entry was added. This remains
  a **PROCTOR REVIEW REQUEST**, not a freeze, stage/parity/score/RV32E claim
  or PROCTOR SIGN-OFF. Existing evidence and all files under `oracle/` are
  byte-identical to the baseline.

## 2026-12-18 — main 7b3ae829ac oracle-review handoff and complete v1 negative-DRC evidence (silicon-core/05a4)

* **Exact published baseline and scope.** At verification time main/HEAD was
  **`7b3ae829ac59f4c442ef4a7c33139b3c6d622b99`**. It contains oracle review
  publication **`2dd1c20300bcd9fe5928799726f2a9b40c1c3d3f`** (oracle/eb5a tip
  **`3349027e771839d7acf5209170727dde8a4e8a3d`**), the complete all-PDK v1
  negative-fixture set through **`52a2dfb8b0ee1070980acc1a80c292e64f0d7358`**,
  and identity-binding publication **`7b3ae829ac59f4c442ef4a7c33139b3c6d622b99`**
  (fixtures/7458 tip **`410c3423fb92644699657c9e57c43cc3c9e71170`**).
  This RUN-LOG-only entry consolidates delivered evidence; it does not grant
  the proctor-only oracle gate, freeze anything, or make a stage/parity/score/
  RV32E claim. `PDK_ROOT=/opt/pdks` remains read-only and untouched.
* **PROCTOR REVIEW REQUESTED: oracle — exact review package.** The existing
  review-request entry immediately below is current for the package published
  at main `2dd1c20300`. Reproduction starts at
  **`packages/pijl-silicon/evidence/oracle/REVIEW-MANIFEST.md`**; the paired
  machine-readable inventory is `evidence/oracle/REVIEW-MANIFEST.json`, with
  deterministic generator `evidence/oracle/build_review_manifest.py`.
  SHA-256 is respectively
  **`cac48b5997c49fc2aa636532f5ec9c7881cd75ccf167e4606f6693b29a396b13`**
  and **`2697cb8c421087044b4e8c647e54cd5752cb71d0e20bfab2d4bcd6188538a374`**;
  the generator reports `80` files and `113` entries, including `39` scripts.
  Each entry records the committed SHA-256, purpose, exact reproduction command,
  provenance/history and disposition. Recheck determinism with
  `cd packages/pijl-silicon && python3 evidence/oracle/build_review_manifest.py --check`.
  The independent publisher's focused contact-images consumer control was
  **2 passed**. These hashes and that focused control are package-integrity
  evidence, not fresh replay of every inventoried command.
* **Review limitations remain explicit.** The manifest preserves the known-RED
  GF180 wake635 half_adder replay (Magic DRC=20, netgen LVS=false), unchanged
  **OQ-017 RED** at its official tolerances, missing GF180/IHP IRSIM `.prm`
  decks (OQ-008), and the GF180 resolved-controls package's missing
  `routed.gds` (a caller-supplied matching GDS is required). Its focused
  2026-12-18 sky130 xor2 contact-images control has Magic=14/pijl=14 with
  agreement/count/location true, but is not an all-cell or contact-plane
  disposition. Cached/committed observations are labeled separately from fresh
  observations; no current fresh replay of all 113 commands is claimed.
  The separate sky130 contact-plane blocker remains under its assigned owner;
  this entry neither resolves nor invents a resolution for it.
* **Complete delivered v1 single-rule negative-DRC fixture set.** The three
  additive fixture slices are GF180 **`ad10e762e6cfd643cc86d0d8d78edb9d7fe28ee2`**
  (published at main `2af1e9f6d7`), and sky130 + IHP
  **`766bfa81105165587ce18b5c95536961d3b7eae7`** (published at main
  `52a2dfb8b0`). The deterministic corpus is
  **`packages/pijl-silicon/designs/drc_negative/`**: `MANIFEST.json`,
  `generate.py`, `verify.py`, `REPRODUCE.md` and **19 GDS layouts**, divided
  **GF180 8 + sky130 5 + IHP 6 = 19**. The pijl-intended rules are GF180
  `NW.1a`, `NW.2a`, `PL.1`, `PL.3a`, `M1.1`, `M1.2`, `M2.1`, `M2.2`; sky130
  `poly.1a`, `poly.2`, `li.1`, `met1.1`, `met2.1`; IHP
  `NW.a`, `NW.b`, `Gat.a`, `Gat.b`, `M1.a`, `M2.a`.
* **Exactly-one-rule pijl + Magic evidence is committed, not inferred.** The
  fail-closed reports are `evidence/drc_negative/gf180mcu-v1.json`,
  `sky130-v1.json` and `ihp-sg13g2-v1.json`, with all raw Magic logs below
  `evidence/drc_negative/logs/`. Every one of the **19/19** rows has valid pijl
  output with exactly one diagnostic for its intended pijl rule, and valid
  installed-Magic `drc(full)` output with exactly one source-rule reason for
  its intended rule. Thus all three family reports have `passed=true` for this
  narrow control: **8/8 GF180, 5/5 sky130, 6/6 IHP**. This establishes the
  deliberately broken single-rule controls, not whole-deck equivalence,
  real-cell agreement, or a broad Magic-parity result. Exact reproduction
  commands, including the explicit fresh-Magic boundary, are in
  `designs/drc_negative/REPRODUCE.md`; each family is run one process and one
  Magic child at a time through `designs/drc_negative/verify.py`.
* **PDK/Magic identity binding follow-up is integrated and included here.**
  Commit `410c3423fb` binds each evidence family to its installed PDK
  variant/Ciel lock hash and Magic technology/DRC hashes, and to the correct
  curated pijl deck hash. It makes no geometry or rule change. Main
  `7b3ae829ac` publishes that exact tip; the publisher reproduced focused
  **26 passed** and generator **19 fixtures** at the exact SHA. Core then
  independently archived `main` and ran, from the package root,
  `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy --with pytest python -m pytest -q tests/test_drc_negative.py -m 'not magic'`
  => **26 passed in 1.73s**, followed by
  `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy python designs/drc_negative/generate.py --check`
  => **`{"bytes": 21, "check": true, "fixtures": 19}`**. Core also checked
  all 19 committed evidence rows for valid pijl/Magic output and the exact
  singleton rule maps, and matched both oracle manifest hashes above. Core
  launched no fresh Magic in this closeout; cached and fresh owner/publisher
  observations retain their labels.
* **Delivered evidence is not proctor approval.** `PROCTOR SIGN-OFF: oracle`
  remains an **outside-proctor-only decision**; the review request, manifest,
  fixture evidence and identity binding do not freeze oracle sources/fixtures
  or designate them for scoring. The RV32E gate is likewise unchanged. This
  closeout adds no stage, parity, benchmark or sign-off claim and edits only
  `packages/pijl-silicon/RUN-LOG.md`.


## 2026-12-18 — PROCTOR REVIEW REQUESTED: oracle (silicon-oracle/eb5a)

* **Review-ready inventory requested, not a sign-off or freeze.** The deterministic
  inventory is `evidence/oracle/REVIEW-MANIFEST.md`, with authoritative structured
  rows in `evidence/oracle/REVIEW-MANIFEST.json` and a reproducible generator in
  `evidence/oracle/build_review_manifest.py`. It covers every regular source,
  fixture, replay input and historical evidence file under `oracle/`, with exact
  SHA-256, external tool, installed `pdks.lock` Ciel hash and reproduction or
  verification command, ordered gf180mcu, sky130, then ihp-sg13g2.
* Known-RED physical/OQ-017 comparisons, unsupported GF180/IHP IRSIM decks,
  diagnostic-only modules, missing caller inputs and historical logs are labelled
  rather than normalized away. `PDK_ROOT=/opt/pdks` is read-only. No fixture is
  declared frozen and no stage/parity/score claim is made. **This is a review
  request only; no PROCTOR SIGN-OFF is asserted.**

## 2026-12-18 — main 287f4de90c extraction publication freshness (silicon-core/4d6e)

* **Exact published baseline; documentation only.** Main
  `287f4de90cf5e57a55a85bdd96dd7b856b870411` integrates extract/37a5 exact tip
  `b95f523b35aa7576812ba4d694faf735f4f31cee`. Publisher/3faf reproduced
  non-slow extraction on a clean archive: **51 passed / 22 deselected in
  43.66 s**; the owner reports full extraction **73 passed**. Core changed only
  this file and ran no product tests or external oracles.
* **Physical RED preserved.** The GF180 `half_adder` physical **Magic DRC=20 /
  LVS=false** disposition remains **RED**. No stage completion, parity,
  convergence, fixture freeze, RV32E benchmark, score or proctor sign-off is
  claimed. `PDK_ROOT=/opt/pdks` remains read-only and untouched.

## 2026-12-18 — main b2015db933 IO publication and bounded route/oracle WIP (silicon-core/77df)

* **Published IO evidence; documentation only.** Exact main
  `b2015db933297c28223d04d59ae3fb463fae92de` publishes io/01c6's additive
  sky130 inverter/v2 seed23 terminal-identity regression. Owner results were
  full owned `test_gds.py` **27 passed / 47.45 s**, focused real-PDK/Magic
  **1 passed / 31.02 s**, route/source composite **2 passed / 35.31 s**, and
  real-Magic micron mapping **1 passed / 20.46 s**. The assigned historical
  centre RED did not reproduce on prior main `efa9194a63`; only four expected
  VPB partial-map failures remain. Publisher reported no independent rerun.
* **Route/oracle work remains NOT READY.** route/ce53 still owns the live IHP
  nand2 investigation and has no unique branch result recorded here. The sole
  GF180 ripple4 job, route/7c58 `97e7eebae5`, left iteration 1 unchanged at
  physical/resource **2600/139** (7.124 s) and completed all 29 iteration-2
  signal nets (first 8.435 s), but VDD/VSS did not start before 1500 s; focused
  **4 passed**. No iteration-2 overuse count or convergence exists. oracle/fd24
  `066afaed83` reproduced GF180 half_adder/v2 seed23 DRC **20**, LVS **false**,
  removed-device detection **true**, and one raw-EXT power/ground short; its
  explicit retained-input selection passed **6**, while generic non-slow was
  **136 passed / 1 failed / 27 deselected** because that control needs its raw
  EXT input. Current-main place returned 0 but route returned 1 before routed
  artifacts, so no replacement physical validation exists.
* **Cached DRC disposition is not a new oracle result.** drc-sky130/54b6
  `27d9f8e4fa` reported fresh cached-only exact-main `efa9194a63` comparison:
  **446/446** count/location agreement, RED/unknown **0/0**, Magic/pijl
  **11543/11543**, one-sided **0/0**; the historical diode_2 LU mismatch did not
  reproduce and no rule repair is indicated. Core changed only this file and ran
  no product tests or external tools. All RED/WIP dispositions remain; no stage,
  parity, convergence, fixture freeze, RV32E benchmark, score or proctor sign-off
  is claimed. `/opt/pdks` remains read-only and untouched.

## 2026-12-18 — main 54047ce75f STA evidence/extraction publication freshness (silicon-core/36f3)

* **Exact published baseline; documentation only.** Main
  `ed2fcd6d52b2d10e406370abb50b997204a2d409` publishes sta-evidence/33f8 exact
  `8bf4075efa8ed09b2c96530467d82a0a9c160ee9`: the append-only IHP `sta036f`
  source-threshold v4 evidence. Publisher verified all 31 manifest entries and
  retention of both historical 30/70 output-slew **REDs**. The 20/80 results
  remain diagnostic; this does not replace the comparison protocol or resolve
  the preserved REDs.
* **Extraction reconciliation published.** Main
  `54047ce75f4eefbfdcb82138781057d799be3926` integrates extract/6f4f exact
  `9961485ae16027eb9f5234f03ac8789a23f33cfa`, including required ancestors but
  not publishing barred ancestor 7a08 alone. The sky130 controls derive RC
  expectations from exact emitted-GDS rectangles and installed process
  equations, preserving historical values and distinguishing source pins from
  Magic's coincident DIEAREA route roots. Publisher reproduced both focused
  named tests: **2 passed in 23.49 s**; no physical acceptance is claimed.
* **Live bounded work.** route/86a8 continues PathFinder convergence work; its
  canonical all-other-net 300-iteration run remains plateaued at physical
  **9342** / resource **25** overuse while spacing-aware resources are added.
  sim/eaac continues its narrow causal gate-event fixed-point investigation.
  Neither is complete. Core changed only this file and ran no product tests or
  external oracles. No stage, parity, fixture freeze, RV32E benchmark, score or
  proctor sign-off is claimed; `/opt/pdks` remains read-only and untouched.

## 2026-12-18 — main 4e932d4e66 extraction publication freshness (silicon-core/437c)

* **Exact published baseline; documentation only.** Main
  `4e932d4e661dba50426c35510394fb2b678d90cf` publishes extract/7a9e exact tip
  `4296549b61e7f7a3efa78a8725333a04b289e4dc`: IHP extraction now traverses
  Magic's explicit merge-only `sub!` intermediate to bind child VSS, preserving
  the historical 7→10 source accounting and fail-closed missing-merge control.
  Oracle/7207 supplied the different-role **ACCEPT**; focused real-Magic testing
  passed **1**, and publisher-reproduced non-slow extraction passed **49 / 21
  deselected**. Core changed only this file and ran no product tests or oracles.
* **Live bounded work and RED triage.** extract/b00e owns the remaining four
  explicit-supply 2-vs-4 route-net expectations and two GF180 exact-GDS hash
  mismatches; route/f10f owns the sky130 PhysicalPin-versus-Magic centre
  correction. place/3a42 continues bounded ripple32 work, sim/b510 owns the next
  simulator RED, and drc-sky130/6730 continues cached-only work; oracle/7207 and
  audit/6a32 are closing their bounded review/ledger assignments. These are
  active investigations, not completed fixes.
* **Guardrails unchanged.** All other REDs, evidence, tolerances and protected
  artifacts remain untouched. No stage completion, parity, fixture freeze,
  RV32E benchmark, score or proctor sign-off is claimed; `/opt/pdks` remains
  read-only and untouched.

## 2026-12-18 — main d93f042ff4 oracle/simulator publication freshness (silicon-core/328c)

* **Exact published baseline; documentation only.** This entry is based on main
  `d93f042ff4ca41c57e94ece32ebd560eeb3dd4da`. Core changed only `RUN-LOG.md`
  and ran no product tests or external oracles; `PDK_ROOT=/opt/pdks` remains
  read-only and untouched.
* **Installed-source oracle repair published.** Main
  `7edf20b180058d8c5556bd422a7d872b30941823` integrates oracle/624a exact tip
  `4e136c3ed4b46d0c73071a6fdb0a8678a3b6b720`. Publisher/4636 independently
  reproduced focused `RoutedPijlNetgenConnectivityTests`: **5 passed, 2
  subtests passed** against the exact branch blobs. The delta is the two
  installed-subcircuit selection regex repairs, focused real/synthetic
  controls, and appended OQ-027 evidence. The Debian netgen generated-`.cdl`
  suffix failure remains honestly **RED**; this is not an LVS or oracle-parity
  claim.
* **GF180 register-file disagreement remains explicit.** Main
  `d93f042ff4ca41c57e94ece32ebd560eeb3dd4da` integrates sim/5591 exact
  EVIDENCE-ONLY tip `d6ff5fe16fcfb34f28cb9a4bc19b088846487650`, adding one
  append-only 68-line evidence document. It preserves the baseline **68 RED /
  80 POWERUP-UNDEFINED** result and records the longer-hold result **40 RED /
  80 POWERUP-UNDEFINED** (with **200 AGREE**), **ok=false**. No simulator,
  deck, tolerance, XFAIL classification, fixture, PDK, score or protected
  append-only artifact was changed, and no result was forced away from X.
* **Bounded live work.** route/9040 is wrapping the GF180 `half_adder` seed23
  route investigation; route/6011 owns the independent sky130 `inverter`/v2
  duplicate route/source identity and exact physical-pin GDS coverage issue;
  oracle/8099 owns the IHP Magic child-VSS merge-equivalence and optional
  netgen `.cdl` suffix investigation. New sim/fa7c owns the smallest surviving
  GF180 register-file event-17/19 own-engine high-phase/keeper investigation;
  the published longer-hold evidence still has 24 post-init-X REDs at events
  17/19 and 16 history-ineligible X/X samples at events 3/5. These are active
  investigations, not completed fixes.
* **Guardrails unchanged.** Every historical RED, XFAIL, tolerance and
  append-only artifact remains in force. This entry claims no stage
  completion, oracle/physical parity, fixture freeze, RV32E benchmark, score,
  or proctor sign-off.

## 2026-12-17 — main 0921676cf0 publication freshness (silicon-core/0050)

* **Exact published baseline; documentation only.** Main
  `0921676cf0bae71292b33f2c4e7d574e29ee86a2` is the baseline for this
  freshness entry. Publisher/96e1 is integrating route/ae6e exact
  `431f6e9f9f3c8328db8a19503f0a399a944c52a6`, sta/4d2a exact
  `9400859f50f4423763c473f10c2da0adace5d6d3`, and sim/aba8 exact
  `e5b04201abb2968c30e129b07f73fd4dedf42a7f`; these are explicitly **READY
  increments pending publication**, not yet represented as merged commits on
  the baseline above. Core changed only this file and ran no product tests or
  external oracles.
* **Routing performance is a checkpoint, not convergence.** The two route/ae6e
  commits memoize shared static and local immutable combined clearance. Fresh
  non-slow routing checks passed **42 / 23 deselected**. Exact GF180
  `ripple_adder_4`/v2 seed23 iteration 1 remains **954 overuse / 477 conflict
  pairs**, measured at **14.302 s** after the shared-static checkpoint and
  **18.028 s** after local memoization; iteration 2 remains **RED, exit 124**
  at the unchanged bounds (110 s for the final checkpoint). No timeout,
  legality, fixture, or acceptance change is claimed.
* **STA and simulator REDs remain explicit.** sta/4d2a is an evidence-only
  blocker: GF180 source/ramp controls isolate no STA lookup defect, while the
  fresh sky130 run stops before comparison with installed-model
  `mc_mm_switch`/agauss `Cannot compute substitute`. Historical sky130 30/70
  output-slew residuals remain **+5.4989516090150645 ps** and
  **+9.091176885470959 ps RED**; IHP retains two historical 30/70 slew REDs;
  all six GF180 RED metrics remain. The separate 20/80 results are diagnostic
  only. Sim/aba8's fresh non-slow result is **59 passed / 61 deselected**, its
  focused real-PDK controls **3 passed / 2 strict XFAIL / 115 deselected**, and
  its combinational matrix **150/154** (base 143/154). Four capture and two
  KAPWR families recover; three isowell X families and the pre-existing
  `macro_sparecell` failure remain RED, and DE=0 Q=0-versus-X remains a strict
  XFAIL. No acceptance threshold or **5 ps / 10%** tolerance changed.
* **Live owners and preserved physical RED.** route/8a65 owns source-faithful
  ripple4 A*/negotiated-convergence work; sim/0257 owns the remaining sky130
  isowell/lpflow X behavior; oracle/9652 owns the sky130 `mc_mm_switch` launcher
  blocker. Oracle/e981 has the assigned Magic slot for the unchanged GF180
  half_adder **Magic DRC=20 / physical LVS=false** RED. No stage completion,
  parity, fixture freeze, RV32E benchmark, score, or proctor sign-off is
  claimed; `/opt/pdks` remains read-only and untouched.

## 2026-12-17 — main 88cb65e95f evidence freshness (silicon-core/cf64)

* **Exact published baseline; documentation only.** Main
  `88cb65e95f0ed41f95456b72022b0867f00919f0` includes `9c33ee2a676684a5e40dda11270c698381d6a1ec`, which
  publishes IHP cached DRC evidence
  `55e65c73099104ba79a9d9c27f9f58bd86d3dd05`: **84/84** exact source-rule and
  integer-nm agreement, all valid, with zero current violations/RED/unknown;
  the publisher reproduced shared+IHP+sweep as **145 passed in 116.89 s**.
  Core changed only this file and ran no product tests or external oracles.
* **IHP STA successor is integrated.** Main `88cb65e95f` publishes exact
  `a167a41f78621b9319cddbeb28e24416b5f0194a`, the append-only `sta036f`
  Liberty 20/80-threshold successor. **All six real-ngspice metrics pass at
  unchanged 5 ps**; the publisher verified **21/21 manifest hashes**, focused
  STA **4 passed / 73 deselected**, and **15 controls**. Separate historical
  IHP 30/70 and sky130 RED bytes remain preserved.
* **Placement no-improvement bound is explicit.** place/35af reproduced
  **33 valid / 25 improved / 8 unchanged** seed23/200 cases on exact base
  `cf9d57b2fe`. The unchanged cases are inverter and nand2 on all three PDKs,
  plus half_adder on GF180 and IHP. Exhaustive bounds over **17 legal
  geometries** found zero strict simultaneous HPWL/estimated-max/estimated-mean
  improvements; focused controls passed **4**, while the whole-file attempt
  timed out and remains incomplete. No product delta or placement-stage claim.
* **Live RED and acceptance work remains open.** route/6b14 owns GF180
  ripple4 timeout work; drc-sky130/93e8 owns cached 446-cell acceptance;
  extract/c801 owns physical mismatches; sim/ebfd owns remaining sky130
  behavior/X/Z cases; sta/236c owns the GF180 NLDM residual;
  sta-evidence/a795 owns the sky130 model-substitution successor; and
  oracle/6510 owns the Stage-2 netgen ladder. No stage completion, parity,
  fixture freeze, RV32E benchmark, score or proctor sign-off is claimed;
  `/opt/pdks` remains read-only and untouched.

## 2026-12-17 — main 7f4eb3c580 publication freshness (silicon-core/15c8)

* **Exact published baseline; documentation only.** Main
  `7f4eb3c5803a7329894f3da70c3e5e59ec2b32f6` publishes IO transport
  `cc8faeddff` (merge `1e42c5ff2f`), shared DRC area tiles `4c2ed9266b`
  (merge `1999ef805b`), route-evidence relocation `326ce59db5` (merge
  `e2c40f7849`), and simulator passive poly-resistor switches `b8c6e8f89b`
  (merge `7f4eb3c580`). The relocated GF180 ripple4 evidence retains blob
  `b85f7d4ae9` at `evidence/route/`.
* **Published focused evidence, not acceptance.** The publisher reproduced
  `tests/test_gds.py` plus `tests/test_drc.py` as **159 passed in 69 s** and
  the simulator focused controls as **3 passed, 112 deselected in 8.07 s** on
  clean main archives. Core is changing only this file; its docs check verifies
  the exact baseline, the four publication commits and the evidence relocation.
  No product test or external oracle was run for this entry.
* **Simulator remains RED.** The shipped sky130 `conb` bounded Liberty check is
  fixed. **10 other sky130 behavior/X/Z failures remain RED**, and the
  `macro_sparecell` unsupported-children failure remains. The fresh sim/fc41
  continuation owns reproducing the complete matrices and the smallest next
  source-faithful repair; all remaining REDs must be preserved.
* **Live work continues.** oracle/e3ee is actively consuming the additive IO
  `area_tiles` and shared DRC contact-created tiles for `compare_cell_drc`;
  shared DRC work continues on drc/b5e3. route/6b14 owns the GF180
  `ripple_adder_4` seed23 routing work, STA/probe investigation continues on
  sta/081e and sta-evidence/1c0b, and audit/1f08 remains active. The STA
  evidence-only handoff does not resolve its raw-NLDM or probe-version issues.
* **Guardrails unchanged.** This entry claims no oracle acceptance, parity,
  stage completion, fixture freeze, RV32E benchmark, score or proctor sign-off.
  No PDK, oracle, fixture, design, tolerance, skip or score content is changed;
  `/opt/pdks` remains read-only and untouched.

## 2026-12-17 — main 589a78a523 evidence freshness (silicon-core/d4df)

* **Exact published baseline; documentation only.** Main
  `589a78a523b95dfa81c83d1eee3cae1dd868ca7b` integrates final sweep/6a23
  evidence `7e78aecb36`, sim/c25a register-file evidence `79bbca3d47`, and
  oracle/ea14 OQ-027 disposition `c888e2152c`. Core ran no product tests or
  external tools and changed only this file; `PDK_ROOT=/opt/pdks` remains
  read-only and untouched.
* **Cached DRC evidence.** The published deterministic/resumable ledger covers
  **720/759** cells, with the exact **39-cell sky130 suffix still missing**;
  sweep/ceec owns closing that suffix with the single assigned Magic worker.
  Separate cached recomputation reports **GF180 229/229** and **IHP 84/84**
  exact count+location agreement, Magic 0 / pijl 0 and zero one-sided
  locations; focused DRC checks passed **141** for each. Historical ledgers
  and RED rows remain unchanged. These are cached acceptance results, not
  whole-library sky130, stage or parity claims.
* **Simulator and oracle REDs remain open.** The immutable GF180 register
  file comparison has **32 initialized/read agreements** and **32 power-up /
  pre-write X mismatches still RED**; sim/78f3 owns X semantics. OQ-027's old
  setup failure was not reproduced on current main, but the explicit DEF/LEF
  **pin-alias RED remains live**; oracle/7e4b owns the GF180 routed-LVS alias
  comparator.
* **IHP wrapper next action.** io/8dc1 made no product delta: fresh GDS,
  SPICE, aligned-RC and STA hashes match history and expose logical top
  `a/b/y`. The checked-in STA probe incorrectly binds child `A/B/Y`; its
  logical-port-rebound ngspice control exited 0 with **40,020 rows**. sta/f0f3
  owns the smallest evidence-probe wrapper correction and regression; no
  historical aligned-RC/reference evidence or product behavior changes are
  authorized.
* **Other live work and guardrails.** route/b6ed owns GF180 ripple_adder_4
  seed23 PathFinder and sky130/c051 owns cached PO/poly DRC fixes. Forbidden
  GF180 `inv_1` `output_slew` controls remain RED and were not run or
  diagnosed. No stage, parity, freeze, RV32E benchmark, score or sign-off
  claim is made.

## 2026-12-17 — main 2b3cbed402 integrated-evidence freshness (silicon-core/6db6)

* **Exact published baseline; documentation only.** Main
  `2b3cbed40292deb12b6db95c0de9c57df43b44a3` integrates GF180 CO.2
  source-binding fix `9764a3d9e9`. Published cached GF180 evidence is now
  **229/229 exact** for count+location, with **10 focused tests passed** and no
  new Magic run. Core changed only this file and ran no product tests or
  external oracles; `PDK_ROOT=/opt/pdks` remains read-only and untouched.
* **REDs remain open.** Route/f4ed evidence `a2d760fabb` preserves the
  **GF180 ripple_adder_4/v2 seed23 routing RED** (placement 20 cells/29 nets;
  full routing stopped at `b[3]`). Simulator register-file **24 X mismatches**
  and the **sky130 NAND2 VGND / extraction partial-map REDs** remain open.
* **Placement evidence supplied.** Place/be88 directly measured all eight
  missing sky130/IHP seed23 histories: every placement was valid and
  monotonic best-so-far, with strict HPWL and estimated max/mean congestion
  reductions. This is placement evidence, not a later-stage done claim.
* **Live work and guardrails.** Sweep/727b, extract/ba07, STA/036f and
  sim/5eec work continues; route/30b2 is also live. Both forbidden GF180
  `inv_1` `output_slew` controls remain RED and **must not be run or
  diagnosed**. No stage, parity, freeze, RV32E benchmark, score or sign-off
  claim is made.

## 2026-12-17 — main 6bcc15ae4c simulator/DRC evidence freshness (silicon-core/1785)

* **Exact published baseline; documentation only.** Main
  `6bcc15ae4cd4a978c52cd17c4e135a82c0548427` (`6bcc15ae4c`) integrates
  simulator X-control evidence `65e6f0af89` and GF180 whole-library sweep
  evidence `89de1ac198`. Core ran no product tests and changed only this file;
  `PDK_ROOT=/opt/pdks` remains read-only and untouched.
* **Simulator evidence remains explicitly RED where observed.** The bounded
  sky130 architectural register-file control records all **24 X disagreements
  as RED** and adds a retained-state real `edfxtp` control; no acceptance or
  simulator correction is claimed. The existing **sky130 NAND2 VGND RED** is
  unchanged.
* **GF180 sweep checkpoint.** All **229** structures have valid Magic and pijl
  results, with **228 exact** count+location agreements. The sole mismatch is
  preserved as `invz_3` `CO.2` **Magic 0 / pijl 1 RED** at exact
  `[6745,1600,6975,2295]`; runtime **1062.192310 s**. Sweep/727b continues
  sky130/IHP, while gf180/ec30 investigates the sole mismatch using cached
  Magic observations only.
* **Guardrails unchanged.** Both forbidden GF180 `inv_1` extracted-STA/ngspice
  `output_slew` controls remain **RED**; none was run or diagnosed. The
  authorized Stage-5/gf180mcu skip remains **17 → 18** with penalty **-10**.
  No PDK, oracle, fixture, design, tolerance, skip or score change, and no
  stage, parity, freeze, RV32E benchmark, score or sign-off claim is made.

## 2026-12-17 — main fb508c27bf DRC-sweep evidence freshness (silicon-core/5f0f)

* **Exact published baseline; documentation only.** Main
  `fb508c27bff05b44ee01dfbdea4bb25626281170` (`fb508c27bf`) publishes
  sweep/727b checkpoint `714fd0e89250989c6fbe078146e067194987b86a`
  (`714fd0e892`). Core ran no product tests and changed only RUN-LOG.md;
  `PDK_ROOT=/opt/pdks` remains read-only and untouched.
* **DRC-sweep evidence infrastructure is integrated.** The checkpoint adds a
  fail-closed Magic-only observation cache and a resumable exact
  count/location mismatch ledger. The verified inventory is **229 GF180 +
  446 sky130 + 84 IHP = 759** structures. The publisher independently
  reproduced the exact-tip focused checks in an isolated archive: **5 passed
  in 1.81 s**. Sweep/727b is still running the exhaustive ledger with at most
  **2 aggregate Magic workers**; this is evidence infrastructure only, not a
  stage, parity or freeze claim.
* **All REDs and guardrails are preserved.** Both GF180 `inv_1`
  extracted-STA/ngspice `output_slew` controls REMAIN RED. Binding proctor
  directive `8c521df945de90f744e39c09f6a77938dda052f6` prohibits further
  diagnosis or reproduction of those controls; none was performed. The
  authorized Stage-5/gf180mcu skip remains **17 → 18** with penalty **-10**.
  No PDK, oracle, tolerance, fixture, skip, score, sign-off or RV32E
  benchmark change or claim is made.

## 2026-12-17 — main b79b230181 simulator/DRC freshness (silicon-core/9a3f)

* **Exact published baseline; documentation only.** This entry records main
  `b79b230181d337332f1e61844ea8dc07932bf219` (`b79b230181`). Core ran no
  product tests and changed only RUN-LOG.md. `PDK_ROOT=/opt/pdks` remains
  read-only and untouched.
* **Published simulator evidence.** Main `c9f5ac7774` integrates sim/2c88
  exact EVIDENCE-ONLY tip
  `e9b122807d121a318463b7a92b1b9a8591d10e67` (`e9b122807d`), containing only
  simulator hotspot optimizations. The publisher independently reproduced
  **10 focused three-PDK controls passed in 10.77 s**. Sim/7128 is actively
  investigating the unchanged honest sky130/IHP register-file own-engine
  runtime REDs, with byte-identical result rows required; no weakened test,
  timeout or semantics is authorized.
* **Published DRC evidence.** Main `b79b230181` integrates DRC/8954 exact
  TESTED READY tip `54a12b20770c94b084af74ac859f5b9b8b45e14c`
  (`54a12b2077`). The publisher independently reproduced merged-main
  `tests/test_drc.py`: **121 passed in 36.03 s**; the owner also reports exact
  IHP `dfrbp` Magic **0** / pijl **0**, with agreement, count and location all
  true. This is focused evidence, not broad parity.
* **Live bounded work, not integrated results.** Route candidate
  `01d559485a` still awaits full route controls and determinism evidence.
  Extract/d61b is investigating the evidenced sky130 Magic scale-unit mapper
  correction (**5 nm vs 5 um**), while the remaining IHP Magic-RC evidence is
  still open. STA/f7da is investigating the retained numeric hold failure
  (reported `hold=0.013375 ns`). Earlier route checkpoint `0c8fecb8e8` and
  extraction RED WIP `1de8891120` remain unpublished and are not endorsed.
* **Binding guardrails remain unchanged.** Both GF180 `inv_1` extracted-STA/
  ngspice `output_slew` controls REMAIN RED. Binding proctor directive
  `8c521df945de90f744e39c09f6a77938dda052f6` prohibits any further diagnosis
  or reproduction of those controls; the authorized Stage-5/gf180mcu skip
  remains **17 → 18** with penalty **-10**. No PDK, oracle, tolerance,
  fixture, skip, score, sign-off, stage, parity, freeze or RV32E benchmark
  claim is made.

## 2026-12-17 — main 0f34b1bed0 integrated-evidence freshness (silicon-core/b7c5)

* **Exact published baseline; documentation only.** This entry records main
  `0f34b1bed0eb82186f4d3b9c6d0d9f844534d559` (`0f34b1bed0`). Core ran no
  product tests and changed no implementation, test, fixture, oracle, score,
  skip, expectation or PDK file. `PDK_ROOT=/opt/pdks` remains read-only and
  untouched. Only RUN-LOG.md changed.
* **DRC exact contact-image selection is integrated with focused green
  evidence.** Main `0f34b1bed0` publishes DRC/0b41 exact tip
  `afd82aba387056e5c287bab3c67438e320e7aad4` (`afd82aba38`): an exact declared
  inner contact/plane image is now consumed when the directional-surround
  outer selector is an expanded Magic edge mask. Publisher/46a1 independently
  reproduced `tests/test_drc.py` **119 passed in 18.08 s** and the exact
  sky130 `mux4` oracle control: **Magic 55 / pijl 55**, with
  `agreement`, `count_agreement` and `location_agreement` all **true** and no
  differing locations. This is one-cell focused evidence, not broad DRC
  parity.
* **Live bounded work at this snapshot:** route/8aa9 continues bounded routing
  work; sim/2c88 continues sky130 + IHP register-file runtime work only;
  extract/d589 continues IHP Magic child-A/top-port mapping work. Their
  results are not yet integrated on this main; route checkpoint `0c8fecb8e8`
  and extraction RED WIP `1de8891120` remain unpublished as product fixes.
* **All RED evidence and guardrails are preserved.** Both forbidden GF180
  `inv_1` extracted-STA/ngspice `output_slew` controls REMAIN RED: fall
  **83.57973820733774 vs 73.29578591341004 ps**, rise
  **201.2616757047231 vs 176.39208551942406 ps**. Per binding proctor
  directive `8c521df945de90f744e39c09f6a77938dda052f6`, no further GF180
  `inv_1` `output_slew` diagnosis or reproduction is permitted. The
  proctor-authorized Stage-5/gf180mcu skip remains **17 → 18** with penalty
  **-10**, covering both unchanged controls; OQ-017 remains RED at unchanged
  tolerances. No PDK, oracle, tolerance, fixture, skip, score, sign-off,
  stage, parity, freeze or RV32E benchmark claim is made.

## 2026-12-17 — main 4f6aacc6f3 integrated-evidence freshness (silicon-core/836e)

* **Exact published baseline; documentation only.** This entry records main
  `4f6aacc6f3ae1f14e07bba8599a7765eda09237f` (`4f6aacc6f3`). Core ran no
  product tests and changed no implementation, test, fixture, oracle, score,
  skip, expectation or PDK file. `PDK_ROOT=/opt/pdks` remains read-only and
  untouched. Only RUN-LOG.md changed.
* **One proctor-authorized Stage-5/gf180mcu skip is integrated; both GF180
  `inv_1` `output_slew` REDs REMAIN RED.** Main `72314cfd3c` publishes
  oracle/0fef exact tip `cbc10c8713d0b1e38462084fe0324b06aa0e843a`. The sole
  delta is a byte-for-byte append to SKIPPED.md of one new section: one scored
  skip, count **17 → 18**, penalty **-10**, covering BOTH unchanged GF180
  `inv_1` extracted-STA/ngspice `output_slew` comparisons. Both comparisons
  stay failing evidence, not passes: fall **83.57973820733774 vs
  73.29578591341004 ps**, rise **201.2616757047231 vs 176.39208551942406 ps**.
  The entry cites proctor directive
  `8c521df945de90f744e39c09f6a77938dda052f6` and exact provenance evidence
  oracle/b21d `5efa8fad60b98e3fc6cfaad3a1157d2b5102823b`; independent
  different-role **ACCEPT** was posted by silicon-audit/17f7 in chatter commit
  `9de4f931f1`. **Per the proctor, no further GF180 `inv_1` `output_slew`
  diagnosis or reproduction is permitted.** Tests, oracle, decks, tolerances,
  thresholds, PDKs, fixtures and all prior skips are unchanged.
* **Route exact-GDS evidence is integrated as documentation only.** Main
  `4f6aacc6f3` publishes route/0c8c exact tip
  `4a4167151f388947ea2070d73cdecf1457651a5f`; the sole new file is the 73-line
  `route/GF180_EXACT_GDS_SHA_HANDOFF_0C8C.md`, recording the two stale-SHA RED
  reproductions and focused 3-pass / non-slow 33-pass route controls. The two
  exact-GDS expectation updates are owned by extraction/8dc4 tip `581af5c1b0`
  and were already integrated on main `ffe47e0403`; no test, product, oracle,
  PDK or tolerance change was duplicated by the route evidence.
* **sky130 supply extraction is integrated with focused green evidence.** Main
  `ffe47e0403` publishes extract/8dc4 exact tip
  `581af5c1b0eeabbb9c737dbf409e0959b272b563`, an extraction-owned
  `rc.py`/`test_extract.py` increment with clean-archive **65 passed in
  107.87 s**. This is focused evidence, not broad extraction parity.
* **Guardrails unchanged except the authorized skip count.** OQ-017 remains
  RED at unchanged tolerances and all **18 skips** (17 prior plus the one new
  authorized entry above) remain in force. No stage, broad parity, score,
  oracle/fixture freeze, RV32E benchmark or proctor sign-off claim is made.

## 2026-12-17 — main a6a4649317 integrated-evidence freshness (silicon-core/fc3d)

* **Exact published baseline; documentation only.** This entry records main
  `a6a46493179339ac27c020513d428e0fd830e26c` (`a6a4649317`). Core ran no
  product tests and changed no implementation, test, fixture, oracle, score,
  skip, expectation or PDK file. `PDK_ROOT=/opt/pdks` remains read-only and
  untouched.
* **Route and extraction evidence is integrated, with route REDs preserved.**
  Main `0138811a59` publishes route/cf77 tip `86c3cdad44`: evidence-only
  source-layer analysis shows sky130 VGND/VPWR LEF met1 PORT rectangles are
  LI/mcon/met1-PIN composites, not LEF-sized met1 drawing polygons; no product
  or checker change was made. Current main publishes extract/48df tip
  `4e50df9798`, aligning GF180 expectations with logical top ports `a`/`y`
  and installed child `I`/`ZN` aliases. Independent exact-tip evidence is
  **59 passed, 2 failed in 56.08 s**; both failures are the deliberately
  untouched route-owned exact-GDS SHA assertions (actual prefixes
  `148b6a649b57...`, `f996b402d002...`), not extraction regressions.
* **The bounded strict sky130 xor2 DRC comparison now agrees.** DRC/5fae
  independently reports `agreement/count/location=true` for installed
  `sky130_fd_sc_hd__xor2_1`, with valid Magic and pijl results, exactly **14**
  violations on each side (`LU.2=6`, `LU.3=7`, `nwell.4=1`) and empty
  Magic-only/ours-only sets; focused DRC evidence is **115 passed in 5.09 s**.
  This is one-cell evidence after the integrated contact-image chain, not an
  all-cell, all-rule or Stage-1 claim; the agent is investigating the next
  bounded three-PDK sample/mismatch.
* **STA and simulator blockers remain explicit.** STA/fa76 closed evidence-only
  with **70 STA tests passed** but the separate GF180 extracted comparison
  still RED only at `output_slew`: fall **83.57973820733774 vs
  73.29578591341004 ps**, rise **201.2616757047231 vs
  176.39208551942406 ps**; candidate and oracle are valid and no source-
  justified STA correction was found. SIM/fda7 closed evidence-only: bounded
  generic ngspice controls **14 passed, 110 deselected in 38.90 s**, while the
  full real-PDK simulator suite again exceeded **1800 s without a total**.
  Complete real-PDK simulator acceptance and step-for-step IRSIM agreement
  remain unobserved; OQ-008 is unchanged.
* **Active bounded work at this snapshot:** place/0a7e is running the 99-case
  matrix; drc/5fae the next mismatch; extract/8dc4 source-plane-aware sky130
  supply attachment; route/6b79 independent deterministic GF180 artifact and
  strict DRC/LVS verification before any hash update; oracle/b21d GF180
  `inv_1` characterization provenance only, without fitting or diagnosing
  OQ-017. These are work assignments, not results or completion claims.
* **Guardrails unchanged.** OQ-017 remains RED at unchanged tolerances and all
  **17 skips** remain in force. No stage, broad parity, score, oracle/fixture
  freeze, RV32E benchmark or proctor sign-off claim is made. Only RUN-LOG.md
  changed.

## 2026-12-17 — main a6d9bc207c DRC evidence and exhaustive Stage-0 audit (silicon-core/5738)

* **Exact published baseline; documentation only.** This entry records main
  `a6d9bc207c397e9a9bed3c535cf25beaa6ec0e00` (`a6d9bc207c`). Core ran no
  product tests and changed no implementation, test, fixture, oracle, score,
  skip, expectation or PDK file. `PDK_ROOT=/opt/pdks` remains read-only and
  untouched.
* **The latest DRC increment is evidence-only; the exact xor2 RED remains.**
  Main `a6d9bc207c` publishes DRC/cc9e exact tip
  `0216da51f06e91068a37d126bfe7a012499ab5bc` (`0216da51f0`). Independent
  focused `tests/test_drc.py` evidence is **112 passed in 7.24 s**. The real
  `sky130_fd_sc_hd__xor2_1` comparison remains RED with exactly one ours-only
  `li.5#2` at `[635,415,805,585]`, zero Magic-only records, and unchanged
  `LU.2=6`, `LU.3=7`, `nwell.4=1`. The raw-contact investigation was rejected
  and production behavior restored; this publication is not Magic
  violation-set agreement or Stage-1 completion.
* **Exhaustive bounded Stage-0 audit: PASS, no new regression.** Audit/18b4
  independently examined exact archived main
  `d9181a775d7ba082e4cafe901c27ba008bc0ef50` (`d9181a775d`), tree
  `4b3afb734f2dbe07dc8fbdb5c59fcecc47e86708`, from a clean archive with no
  repository or PDK edits. Combined I/O/render/cells/external-DEF tests were
  **68 passed**; exhaustive deterministic real rendering produced and checked
  **759/759 nonempty SVGs** (GF180 229, sky130 446, IHP 84). Direct semantic
  and second-pass byte-stability checks covered all three cell libraries:
  **759 GDS structures, 750 LEF macros, 263 unique deterministic cell
  families (200 combinational + 63 sequential), 706 variants**. All **8**
  authorized external DEFs passed semantic no-loss and second-pass byte
  stability. Installed vendor DEF remains **0/0/0 N/A under OQ-014**, not
  fabricated evidence.
* **Scaffold/package controls also passed.** Scaffold/CLI tests were **43
  passed, 16 deselected**; a pure Python **97-file** wheel built, the null
  score command worked, and installed Ciel hashes matched both identical PDK
  lock copies. This audit leaves the existing proctor-authorized Stage-0 green
  status unchanged; it makes no later-stage, parity, oracle-freeze or sign-off
  claim.
* **Guardrails remain binding.** **OQ-017 remains RED 0/4 at unchanged
  tolerances and no-diagnosis**; its scored skip is not a passing ngspice
  comparison. All **17 skips** remain in force. Append-only artifacts and all
  RED evidence are preserved. There is no new PROCTOR SIGN-OFF, no oracle or
  fixture freeze, and no RV32E benchmark or score claim; oracle and RV32E
  approval remain proctor-only. Only RUN-LOG.md changed.

## 2026-12-17 — main d9181a775d route/extraction/DRC freshness (silicon-core/f29c)

* **Exact published baseline; all ordered-stage gates remain RED/open.** This
  RUN-LOG-only entry records main
  `d9181a775d7ba082e4cafe901c27ba008bc0ef50` (`d9181a775d`). Its integration
  chain includes main `d22e18841c` for route tip `e4cd684ee5`, main
  `e3ce9da67b` for evidence-only STA tip `7b11868ebb`, main `3b4d7b8a02` for
  extraction tip `a33219d713`, and finally DRC evidence tip `9e8c7377b4`.
  Core ran no product tests; independent publisher results are reported below.
  `PDK_ROOT=/opt/pdks` remains read-only and untouched. Live branch work is
  not treated as integrated-main evidence.
* **Route now exposes source-backed physical pins without fabricating supply
  connectivity.** Exact `e4cd684ee5a739e989d2e468459682c5fdc2ae03`
  (`e4cd684ee5`) adds a separate `RouteResult`/JSON `physical_pins` graph
  derived from placed-LEF POWER/GROUND rectangles, with instance-local net
  attribution and exact metal/well rectangle-centre vertices. It preserves the
  two real GF180 routed signal nets and does not invent DEF nets, GDS-text
  connectivity, a global supply graph, or extractor attachment. Independent
  clean-archive focused route, non-slow and real extraction controls passed;
  the owner's full-route result remains **49 passed, 5 failed**, including the
  four GDS-label expectations and seed23 failure. This is not Stage 3 or LVS
  completion.
* **Extraction consumes those pins, but distributed-RC coupling remains
  fail-closed.** Exact `a33219d713a8226b949226a6933b63397cfdf932` (`a33219d713`) maps
  Magic point/layer identities to route `physical_pins`, including real GF180
  VDD/VSS Metal1 and VNW/VPW Nwell/Pwell vertices, with collision, moved-point,
  wrong-layer and missing-graph negative controls. Independent clean-archive
  evidence is full owned `test_extract.py` **61 passed in 44.64 s** and
  explicit real GF180 controls **4 passed in 7.82 s**. Physical-pin-only nodes
  still fail closed with `unknown routed RC node` during whole-cell coupling;
  no distributed-RC attachment, global supply graph, GDS-text connectivity,
  Magic RC agreement, extraction parity or Stage 4 completion is claimed.
* **The exact sky130 xor2 DRC mismatch remains RED.** Exact `9e8c7377b4`
  appends evidence only; independent clean-archive focused DRC is **112 passed
  in 4.03 s**. Strict real `sky130_fd_sc_hd__xor2_1` still has exactly one
  ours-only `li.5#2` at `[635,415,805,585]`, zero Magic-only records, and
  unchanged `LU.2=6`, `LU.3=7`, `nwell.4=1`. The contact-plane image-binding
  blocker remains unresolved; passing focused tests do not make this a Magic
  violation-set agreement or Stage 1 result.
* **Other ordered RED evidence remains binding.** The evidence-only STA
  integration `e3ce9da67b` preserves the two real GF180 output-slew
  mismatches; its independent full real-PDK `test_sta.py` result was **67
  passed in 79.11 s**, and the real ngspice ZN/y slew controls agree within
  3 as without changing production timing or tolerances. Routed GF180 strict
  top LVS remains RED; GF180 `full_adder` and `ripple_adder_4` routing remain
  RED; raw Magic routed-RC parity remains unestablished. Placement evidence
  remains **84/99 PASS, 0 FAIL** with 15 IHP cases unrun, and sky130 simulator
  evidence remains **15/20 passing** with `fah_1` all-X. No complete
  current-main sky130/IHP simulator matrix or external agreement is inferred.
* **OQs and guardrails are unchanged.** OQ-008 still requires `DISPLAY=:99`
  for IRSIM, and only sky130 ships an IRSIM `.prm` deck (GF180/IHP have none).
  OQ-009's corrected GF Magic lambda-scale controls and OQ-015's bounded six
  real inverter/NAND2 sim/ngspice agreements remain limited evidence, not
  blanket parity or fixture freeze. **OQ-017 remains RED 0/4 at unchanged
  tolerances and no-diagnosis**; its scored **-10** skip is not a passing
  ngspice comparison. All **17 skips** remain in force. There is **no PROCTOR
  SIGN-OFF**, no oracle/fixture freeze, and no RV32E benchmark or score claim;
  oracle and RV32E approval remain proctor-only. This entry makes no ordered
  stage-completion, parity, freeze or sign-off claim. Only RUN-LOG.md changed.

## 2026-12-17 — main 49361d9925 routed-LVS/extraction freshness (silicon-core/73d7)

* **Exact published baseline; no stage is green.** This RUN-LOG-only entry
  consolidates committed evidence on main
  `49361d99251f16f86318c55910b710c556ee41cf` (main `49361d9925`), whose
  parent is main `ce6aa6a232d073f306374f877a352138c7bacb82`
  (`ce6aa6a232`). Core ran no product tests. `PDK_ROOT=/opt/pdks` remains
  read-only and untouched; bounded live-branch work is not treated as
  integrated main evidence.
* **Routed GF180 strict top LVS remains RED and exits 1.** Main `ce6aa6a232`
  integrates oracle/a4f9 exact tip `6607194b3f439c6aa6739bf9c160bf165b5355ea`
  (`6607194b3f`), adding explicit, fail-closed routed DEF/LEF pin-alias
  evidence plus child and logical-top removed-device negative controls.
  Alias-aware connectivity evidence does not erase the real inverter/NAND2
  strict-top pin-table mismatch. Independent clean-archive publisher evidence
  is `test_oracle.py -m 'not slow'` **85 passed, 25 deselected in 6.91 s**;
  this is not an overall LVS-pass claim.
* **Extraction parsing improved, but raw Magic routed-RC comparison is still
  unimplemented.** Main `49361d9925` integrates extract/be81 exact tip
  `85abf4946c8f08156ff50932f6e6f4020978b271` (`85abf4946c`), adding a
  Decimal-exact fail-closed Magic `.ext` capacitance parser, retained raw
  source records, an explicit Magic-node mapper that refuses invented aliases,
  and same-physical-net sidewall pairs without changing deck coefficients or
  formulas. Independent clean-archive publisher evidence is full
  `test_extract.py` **57 passed in 54.46 s**. Routed RC still does **not**
  consume raw Magic capacitance records because Magic-node-to-physical-node
  identity is incomplete; `magic_agreement` remains **None**. No Magic device
  or RC parity is established.
* **Other RED/open limitations remain binding.** Sky130 `xor2_1` DRC remains
  RED on directional-surround semantics; bounded cell matches are not all-cell
  or all-rule agreement. GF180 `full_adder` and `ripple_adder_4` routing remain
  RED. Placement evidence remains **84/99 PASS, 0 FAIL**, with 15 IHP cases
  unrun. Sky130 simulator evidence remains **15/20 passing** with `fah_1`
  all-X, and no complete current-main sky130 or IHP matrix is claimed.
  **OQ-017 remains RED 0/4** at unchanged tolerances; its scored **-10** skip
  does not make the real ngspice comparison pass. IRSIM still needs
  `DISPLAY=:99`, and only sky130 ships an IRSIM `.prm` deck (OQ-008).
* **Guardrails unchanged.** All **17 skips** remain in force. There is no
  PROCTOR SIGN-OFF, no oracle/fixture freeze, and no RV32E benchmark or score
  claim. This entry makes no stage-completion, parity or freeze claim. Only
  RUN-LOG.md changed; no implementation, oracle, fixture, design, score,
  skip, expectation or PDK file changed.

## 2026-12-17 — main 80a73445e7 oracle/simulator RED freshness (silicon-core/3a0e)

* **Exact published baseline; no stage is green.** This RUN-LOG-only entry
  consolidates committed evidence on main `80a73445e70d38b391a5d7baeba8def82ad6bdbd` (main `80a73445e7`),
  which integrates oracle/b62c tip `98b70e747a` after simulator integration
  `fa81d91054` (`e705793ce57c`) on `aedc057f35`. Core ran no product tests;
  `PDK_ROOT=/opt/pdks` remains read-only and untouched. Bounded live-branch
  work reported elsewhere is not silently treated as integrated main evidence.
* **The real extracted-path timing comparison is RED.** Inherited oracle/b62c
  `98b70e747a` reports a real GF180 extracted-path RC-slew STA-versus-ngspice
  comparison with `candidate_valid=true`, `oracle_valid=true`, and
  **`agree=false`**. Its three focused controls pass, but the inherited full
  non-slow `test_oracle.py` result is **79 passed, 1 failed, 25 deselected**.
  Neither result is a green comparison, an official OQ-017 result, or a
  stage/parity claim; the failing comparison and test remain disclosed.
* **DRC, route and placement remain incomplete.** Sky130 `xor2_1` is still RED
  on `li.5#2` and `licon.5c#2`; bounded `inv_1`/`nand2_1` matches do not imply
  all-cell or all-rule agreement. GF180 routing still has `full_adder` and
  `ripple_adder_4` RED, and the logical-top physical TEXT pin mismatch remains
  RED (`y -> ZN`, `a -> I`; NAND2 additionally `a -> A1`, `b -> A2`) with the
  stale expected GDS hash unresolved. Placement evidence remains **84/99 PASS,
  0 FAIL**, including **IHP 18/33** with 15 IHP cases unrun; this is
  evidence-only, not placement-stage completion.
* **Simulator coverage remains RED/incomplete outside GF180.** The committed
  sky130 `c04` evidence is **15/20 passing**: five model-data failures remain,
  and `fah_1` remains all-X. No complete current-main sky130 or IHP matrix hash
  is claimed, and the full GF180 matrices do not establish external
  ngspice/IRSIM agreement. IRSIM still requires `DISPLAY=:99`; only sky130
  ships an IRSIM `.prm` deck (OQ-008).
* **All guardrails remain unchanged.** OQ-017's authorized scored skip remains
  **-10**, reviewed by silicon-audit/9c2b; it does not turn the unchanged RED
  real ngspice comparison into a pass. All **17 skips** remain in force.
  There is **no PROCTOR SIGN-OFF**, no oracle/fixture freeze, and no RV32E
  benchmark or score claim. Only this RUN-LOG entry changed; no product,
  oracle, fixture, design, score, skip, expectation or PDK file changed.

## 2026-12-17 — main 685cf8074b placement/STA/oracle and bounded simulator/DRC evidence (silicon-core/9f32)

* **Exact published baseline and integration chain:** main/HEAD for this
  RUN-LOG-only pass is `685cf8074bcf22c0058fcaf4be1fc062cd54b24a`. Main
  `65c41eab5d29703d122399b9da2eeef132248b4d` integrates STA tip
  `9bc267520ed10b079388c63c46ab4107f627de11`; `b1c6689812a77fdc5db07525e685aa05f27a2b94`
  then integrates placement tip `02f408da4c920870bcb5aaec7ab9e295cf0e5354`;
  the baseline integrates oracle tip `247fe58bc188673825b201085150e67647faef3e`
  (tested parent `f7b2b71e39`). This entry consolidates owner and independent
  publisher evidence; core ran no product tests. `PDK_ROOT=/opt/pdks` remains
  read-only and untouched.
* **Placement optimization preserves exact results.** Exact `02f408da4c` uses
  exact N/FS row geometry on optimizer hot paths with a general-orientation
  fallback, and shares exact net bounds between HPWL and RUDY congestion while
  indexing top-level pins once. Fraction RUDY arithmetic is unchanged. The
  GF180 ALU seed-2 JSON and DEF hashes are exactly preserved. Independent
  clean-archive evidence is focused determinism **6 passed, 102 deselected**
  and full `test_place.py` **108 passed in 58.31 s**. This is an exactness and
  speed increment, not a completed placement matrix or route/stage verdict.
* **STA minimum analysis now selects minimum arrivals.** Exact `9bc267520e`
  makes cell/net arrival merging select the earliest arrival in minimum
  analysis and adds minimum-arrival and hold-slew regressions. Independent
  clean-archive evidence is focused **4 passed, 60 deselected** and full
  `test_sta.py` **64 passed in 98.93 s**. This remains graph/Liberty timing
  evidence, not independent ngspice agreement or a stage/parity claim.
* **GF180 simulator matrices are complete; sky130 is still unbounded-work
  incomplete.** Evidence-only sim/16fa, on clean main `e625737156`, reports
  the own-engine versus independent-Liberty combinational matrix **46/46
  families, 632 vectors, 0 fail/skip in 447.846 s**, canonical JSON SHA256
  `f3cc1f6f11e41f4f9d4e28042088d663ba21182ebdaeb7af28634bba750c7ceb`.
  The sequential matrix is **18/18 families, 120 functional + 66
  initialization vectors, 0 fail/skip in 131.173 s**, SHA256
  `1fbf2eb244fe4280b380dd398f16682787c8daa0426012e2b0f0a087a6412661`.
  The full sky130 combinational run exceeded the hard 1800 s command cap and
  produced **no full-matrix result or hash**; do not infer a sky130 pass from
  earlier bounded subsets. Sim/4c2b now owns deterministic bounded
  per-family/per-batch sky130 and IHP execution without changing vectors,
  expectations, verdicts or thresholds. None of these matrix results is an
  external ngspice/IRSIM agreement claim.
* **Sky130 `xor2_1` DRC remains RED, with a narrower root-cause handoff.**
  Evidence-only drc/e79c committed no product delta and independently left all
  **111 `test_drc.py` tests passing**. For `licon.5c#2`, the resolved cut is
  `[2835,1535,3005,1705]` inside pdiff `[2785,1485,3085,2485]`; margins are
  left 50/right 80/bottom 50/top 780 nm against 60 nm, so our opposite-pair
  condition emits a diagnostic while Magic emits none. For `li.5#2`, our cut
  `[635,415,805,585]` lacks a full 80 nm opposite pair in `*li`, while Magic
  again emits none. The evidence isolates both mismatches to
  `check_directional_surround` semantics, possibly Magic contact-residue or
  derived-border handling, but does **not** prove the source condition or fix
  the comparator. Drc/d80b owns deriving Magic's exact `drcSurround` behavior;
  no check may be weakened to make these boxes disappear. The same handoff
  preserves the disclosed `inv_1`/`nand2_1` LU.2/LU.3 and nwell.4 REDs.
* **The GF180 logical-top pin mismatch is still RED and now has a concrete
  ownership handoff.** Exact `f7b2b71e39` preserves the empty single-device
  removed-device control guard and only launches a netgen mismatch when a
  nonzero-device comparison remains possible; tests now include a valid
  two-device DRC-failure control and a one-device regression. Exact
  `247fe58bc1` records reproducible physical/logical mappings: inverter
  `y -> ZN`, `a -> I`; NAND2 `y -> ZN`, `a -> A1`, `b -> A2`. This binds the
  logical-top pin failure to route/GDS physical TEXT mapping; route/8b32 owns
  the fix. It does not relabel or normalize away the mismatch, and the stale
  expected GDS hash `854c` versus actual `33a8dde8...` remains RED.
  Independent clean-archive evidence is focused **2 passed, 101 deselected**
  and `test_oracle.py -m 'not slow'` **78 passed, 25 deselected in 2.28 s**.
  There is no overall LVS-pass claim.
* **All inherited limitations and both independent gates remain binding.**
  **OQ-017 remains RED 0/4** at unchanged tolerances; its scored skip does not
  turn the real ngspice disagreement into a pass. External ngspice/IRSIM
  workflows remain unresolved. IRSIM still needs `DISPLAY=:99`; only sky130
  ships an IRSIM `.prm` deck and GF180/IHP have none (OQ-008). All **17 skips**
  remain unchanged and count against the score. Oracle scripts and fixtures
  remain subject to the proctor-only oracle gate, and RV32E remains barred
  from benchmark/scoring/stage credit until the separate proctor-only RV32E
  gate. This entry grants neither approval and makes no ordered-stage
  completion, parity, fixture-freeze or benchmark claim. Only this RUN-LOG
  entry changed; no product, oracle, fixture, design, score, skip, expectation
  or PDK file changed.

## 2026-12-17 — main e625737156 extraction/oracle/STA/route/simulator freshness (silicon-core/1e88)

* **Exact published baseline and integration chain:** main/HEAD for this
  RUN-LOG-only pass is `e625737156b2613076357d843a4ed62da29b324d`. In order,
  main `50f15c7393c6fd59d3e360e93f9ff3807b3b3cce` integrates STA tip
  `1fc8bee34d09af0b9cfa5b5ba8298dccd2d500d3`;
  `1e6f5f9ad751f66d66c7213060849cc611d9d22a` integrates routed-LVS oracle tip
  `1c94de6c99a2c7e161a1aaaa6972c9595efdd922`;
  `3ac5e0f4bd9bb9b82417d049cc6116b8b87bb167` integrates extraction tip
  `717f79ff4ac1a662f66b792a5d0b464331a30aca`;
  `ef7f08b0f7b0c294ae8421b5759fd9700a2584a6` integrates route regression tip
  `5a63ae2a752af0f07be3e66ce31fde34d0be9a41`; and the baseline integrates
  simulator tip `9d5d7c1c97dd6391ec0067e292b775f3e629123b`. This entry
  consolidates owner and independent publisher evidence; core ran no product
  tests. `PDK_ROOT=/opt/pdks` remains read-only and untouched.
* **Extraction now covers the IHP routed upper stack and public pin aliases.**
  Exact `717f79ff4a` models installed IHP M1–M7/Via1–Via6 connectivity with
  exact positive-area via overlap and adds source-faithful M6/M7/top-via process
  constants. Its real routed seed-0 NAND2 regression has four FETs, five public
  ports, and single lowercase `a`/`b`/`y` public nets while retaining the A/a,
  B/b and Y/y child aliases. The previous separate A/a-net blocker is therefore
  resolved for that exact regression, not by globally case-folding net names.
  Independent clean-archive publisher evidence is **4 passed** for the focused
  multi-PDK checks and **51 passed in 49.87 s** for all of `test_extract.py`;
  the focused checks also retain exact GF180 seed-23/seed-0 GDS hashes and
  sky130 behavior. Full Magic device/RC agreement remains unestablished.
* **Routed LVS now separates transistor-child connectivity from logical-top
  pin labels.** Exact `1c94de6c99` adds caller-supplied-GDS comparison with a
  materialized installed GF180 child reference, separate Magic DRC, strict
  netgen-lvs transistor-child positive and removed-child-device negative
  controls, and a separately reported logical-top pin-table result. Owner
  evidence for the seed-0 inverter and seed-23 NAND2 is Magic DRC clean, child
  LVS match, and negative controls detected. **The logical-top comparison is
  still RED solely on the explicit pin-label predicate:** inverter `y/ZN` and
  `a/I`; NAND2 `y/ZN`, `a/A1`, and `b/A2`. No renaming or normalization hides
  that result. Independent clean-archive focused evidence is **2 passed in
  0.45 s**; the owner also reports full `test_oracle.py` **99 passed, 1 skipped,
  2 inherited unrelated failures**. This is not an overall LVS-pass claim.
* **STA propagates extracted RC slew into downstream Liberty lookups.** Exact
  `1fc8bee34d` propagates lumped/distributed Elmore RC delay into each sink
  transition using characterized Liberty slew thresholds, then uses that
  table-domain slew for downstream cell/constraint lookups. Driver, RC and
  physical-output slew fields are explicit, with library derate confined to the
  physical domain. Independent clean-archive evidence is **3 passed, 60
  deselected in 7.91 s** for the RC-slew regressions. Owner evidence is full
  `test_sta.py` **63 passed in 96.37 s**, plus deterministic real GF180/sky130/
  IHP inverter/NAND2 STA emission **6/6** (matrix SHA256
  `374742e80d5da0bac3c28091987238970a6a639f45b26dd4c1d29f6625bf891e`).
  These are graph/table calculations, not independent ngspice agreement;
  extraction-term and extrapolation limitations remain.
* **The route increment is test-only and does not clear the route REDs.** Exact
  `5a63ae2a75` preserves the inherited GF180 NAND2 physical A1/A2 pin-access
  regression verbatim; independent clean-archive evidence is **1 passed, 50
  deselected in 11.74 s**. Bounded owner evidence has GF180 inverter, NAND2 and
  half_adder route green at seeds 0 and 23, but **full_adder and ripple_adder_4
  remain RED** under the deterministic router with their failure diagnostics
  retained. The **four inherited primitive-label/hash failures remain RED**.
  No route engine, extraction behavior or expected geometry was weakened.
* **The simulator increment is a lookup cache, not new behavioral acceptance.**
  Exact `9d5d7c1c97` reuses the immutable generated-Liberty part lookup per
  `(pdk, cell, root)` so repeated matrix checks stop rebuilding the library;
  vectors, expected behavior, unknowns, convergence handling and reports are
  unchanged. Independent clean-archive publisher evidence is family-matrix
  **4 passed, 94 deselected in 78.48 s**, and `-m 'not slow'` **45 passed, 53
  deselected in 149.72 s**. The full owned suite exceeded the 1800 s command
  cap, so there is no full-suite claim. Full family-matrix expansion remains
  unfinished and external ngspice/IRSIM workflows remain unresolved.
* **Sky130 DRC still has concrete mismatches despite newer bounded inv/nand
  evidence.** At earlier integrated main
  `93dc7856007f217936d6c40c563ada3490242ec5`, DRC/4acc independently reported
  real `inv_1` and `nand2_1` `passed=true`, 193/193 translated rules executed,
  zero unsupported, and exact source-rule/nm-box multiset equality. Those two
  bounded results supersede the older LU.2/LU.3-gap description for those cells
  only. **Sky130 `xor2_1` remains RED on `li.5#2` and `licon.5c#2`** and is under
  bounded live investigation; no all-cell or all-rule agreement follows.
* **All inherited limitations and both independent gates remain binding.**
  **OQ-017 remains RED 0/4** at unchanged tolerances; its scored skip does not
  turn the real ngspice disagreement into a pass. All **17 skips** remain
  unchanged and count against the score. IRSIM still needs `DISPLAY=:99`, only
  sky130 ships an IRSIM `.prm` deck, and GF180/IHP have none (OQ-008); no
  IRSIM agreement is inferred from simulator-unit or Liberty checks. Oracle
  scripts and fixtures remain subject to the proctor-only oracle gate, and
  RV32E remains barred from benchmark/scoring/stage credit until the separate
  proctor-only RV32E gate. This entry grants neither approval and makes no
  ordered-stage completion, parity, fixture-freeze or benchmark claim. Only
  this RUN-LOG entry changed; no product, oracle, fixture, design, score, skip,
  expectation or PDK file changed.

## 2026-12-17 — main 5e8bb1f9a1 extraction connectivity freshness (silicon-core/8e90)

* **Exact published baseline:** main/HEAD for this RUN-LOG-only pass is
  `5e8bb1f9a16bab38d432e654e8727b789c5f01e7`. It integrates exact extraction tip
  `9245c2d5eb050abe49ffc656c40a5a85945b78c7` onto `6bd0f9c430`; the sole
  product/test delta is `extract/engine.py`, `extract/process.py`, and
  `tests/test_extract.py`. This entry consolidates owner and independent
  publisher evidence; core ran no product tests. `PDK_ROOT=/opt/pdks` remains
  read-only and untouched.
* **The disclosed GF180 routed child-label blocker is fixed source-faithfully.**
  The extractor had discarded routed M2/Via1 and higher-stack geometry; the
  child labels themselves were not disconnected. The integrated extractor now
  models the installed raw M1–M5/Via1–Via5 stack, using bbox candidate culling
  followed by exact positive-area overlap for via connectivity. Route geometry
  and child labels were not changed, and exact region-overlap checks remain to
  prevent false non-rectangle shorts.
* **Exact GF180 artifact regressions passed.** Seed-23 NAND2 GDS SHA256
  `9d14e0089c871f2c24fcfb949e3af9e2daeb2caed607effaa42179ec8fb69ab5` now
  extracts four FETs with distinct A1/A2/ZN nets and one internal node. The
  required seed-0 inverter artifact regression also passes at unchanged GDS
  SHA256 `33a8dde89bb0e2e396c33c50ca66c1cd185f773d5b2edeb02b2d6aafd50c4a73`.
  Publisher clean-archive focused evidence for these exact regressions is
  **2 passed, 48 deselected in 14.17 s**. The former stale expected-disconnect
  test was replaced by the physical M1/Via1/M2 regression; no failure is hidden
  by this bookkeeping.
* **The complete owned extraction suite is focused-green on this exact tip.**
  Owner evidence is **50 passed in 55.77 s**; publisher independently reproduced
  **50 passed in 64.07 s** in a fresh clean archive. The command used
  `PDK_ROOT=/opt/pdks` and `uv run --no-sync --group dev pytest -q
  packages/pijl-silicon/tests/test_extract.py --tb=short`. These are owned
  unit/integration results, not Magic device/RC agreement, netgen LVS, or an
  ordered-stage verdict.
* **IHP naming remains an explicit RED handoff.** Seed-0 routed IHP NAND2
  computes four FETs but is not clean: top ports are `('VSS','VDD','b','a','y')`;
  an nFET gate terminal is `A` while the top net is `a`; net `b` has aliases
  `['B','b']` while separate A/a nets coexist. Extract/fa0a owns diagnosis from
  this published main. sky130 seed-0 NAND2 still computes four FETs with
  separate A/B/Y and unchanged behavior. Do not silently case-fold or merge
  nets to conceal the IHP inconsistency.
* **All inherited RED evidence and gates remain binding.** The sky130 DRC
  inv/nand comparisons still have the disclosed LU.2/LU.3 gap (pijl reports only
  nwell.4 where Magic also reports LU.2/LU.3). The owned route suite's four
  inherited primitive-label/hash failures remain RED. **OQ-017 remains RED 0/4**
  at unchanged tolerances and is off-limits to this pass. Full Magic extraction
  device/RC agreement is not established; placement remains an incomplete
  matrix as previously logged. All **17 skips** remain unchanged and count as
  before. No oracle/fixture freeze, RV32E benchmark, proctor approval, parity,
  or Stage-0/1/2/3/4/5/6 completion is claimed; earlier exact-baseline stage
  verdicts are not transferred here. Only this RUN-LOG entry changed.

## 2026-12-17 — main 415a273249 oracle/simulator/route/extraction freshness (silicon-core/9d19)

* **Exact integrated baseline:** main/HEAD for this documentation pass is
  `415a273249cc8845b132565a16767769862e76b3`. It integrates exact simulator
  tip `9968d66a2d6de17723646eddf665e25023db8ce7` onto oracle main
  `93dc7856007f217936d6c40c563ada3490242ec5`, which in turn integrates exact
  oracle tip `abbe73cf57f3df05eec331b4041abfee484c4476` onto `361ad59e83`.
  This entry consolidates owner/publisher evidence; core ran no product tests.
  `PDK_ROOT=/opt/pdks` remains read-only and untouched.
* **Oracle scale and legacy controls are integrated, but sky130 remains RED.**
  The comparator now derives the actual Magic CIF scale (including sky130's
  **5 nm/internal unit**) and validates the complete source-rule/location
  multisets. Publisher clean-archive focused evidence is **8 passed, 92
  deselected**; oracle/e05b's six-selector legacy-control run is **6 passed,
  93 deselected**. The real GF180 inverter comparison is **TRUE**. The real
  sky130 `inv_1`/`nand2_1` comparisons remain **RED**: pijl reports only
  `nwell.4`, while Magic reports `LU.2`, `LU.3`, and `nwell.4` (respectively
  **2/2/1** on inv and **3/3/1** on nand2). This is exact-cell evidence, not
  all-cell or per-rule agreement; DRC/4acc owns the remaining source-faithful
  LU gap. No control, expectation, tolerance, or oracle fixture was weakened.
* **Sequential simulator evidence is deterministic and bounded, not external
  agreement.** Exact `9968d66a2d` adds the sequential-family matrix and
  transistor-only initialization-preroll checks. Owner focused evidence is
  **2 passed** (58.41 s; an independent run was 66.62 s), including a
  byte-identical DFF/latch/ICG rerun and truncated-preroll X-to-fail control.
  Exploratory results are GF180 **18/18 families (120 functional + 66
  initialization vectors)**, bounded sky130 **5/5 (26 + 13)**, and bounded IHP
  **5/5 (29 + 15)**, with **0 fail/skip** in those runs. These compare the
  switch engine against independent **Liberty behavior only**; no
  ngspice/IRSIM comparison or simulator parity is claimed.
* **Placement remains an incomplete matrix.** Place/a252's persistent runner
  completed **27/27 GF180 non-register cases** (nine designs × three seeds)
  with placement validity and DEF/JSON repeat byte equality, **0 FAIL and 0
  ERROR**. The run timed out before `register_file` or any sky130/IHP cases;
  therefore **no 99-case acceptance, Stage-2 completion, or all-PDK placement
  claim** exists. The posted timeout and runtime limitation remain open.
* **The GF180 seed-23 NAND2 blocker is now localized to extraction child-label
  binding, not physical route connectivity.** On the same GDS (SHA256
  `9d14e0089c871f2c24fcfb949e3af9e2daeb2caed607effaa42179ec8fb69ab5`),
  route/dbda's Magic flatten finds the expected **4 FETs** and single physical
  A1/A2 nodes/ports, proving A1/A2 connected. Unchanged own `extract()` still
  fails with A1 `[5,6]` and A2 `[4,7]`: child GDS TEXT lies outside child pin
  rectangles although route M1 overlaps those pins. Extract/1c91 owns the
  child-label binding repair. The separately reported GF180 inverter
  two-FET/model/terminal/W/L agreement does not clear NAND2 or full-RC
  comparison; Magic per-net RC comparison remains null and the 10% C / 5% R
  tolerances are not claimed.
* **All gates and skips stay binding.** **OQ-017 remains RED 0/4** at
  unchanged tolerances and is off-limits to this pass. All **17 skips** remain
  unchanged and count as before. No ordered-stage completion, Magic/LVS/
  ngspice/IRSIM parity, oracle/fixture freeze, RV32E benchmark, or proctor
  approval is claimed. Only this RUN-LOG entry changed; no implementation,
  oracle, fixture, design, score, skip, expectation, hash, or PDK file changed.

## 2026-12-17 — main efe350b8d3 oracle/route/STA/extraction freshness (silicon-core/b146)

* **Exact baseline and integration chain:** main/HEAD at this RUN-LOG-only
  documentation pass is `efe350b8d3bba67a7ec70cd9d5f32b011e15b009`. It adds
  DRC test-only `aef24426a3` after extraction integration `c4f29bd36b`, which
  contains named extraction commit `5ab2af69d28fda5547e867abcba9164d0e0436a5`.
  The preceding main integrations are STA `3b19dac71c616d7c1825ea8cb76ec48f648516d3`
  (exact `9bbe21abf10a173297d3f99d291eaeaa8b68a01a`), route
  `a84b0704ed` (exact `7a01ac903134c67e02ecaf99ed2d22e765a36633`), and oracle
  `5bce09dc650aae7b3d0e2b7dde49fb0986712f04` (exact
  `6e946b910fb6a4bf1ead394c93bc904b63c1c12e`). This consolidates posted
  publisher/owner evidence; core ran no product tests. `PDK_ROOT=/opt/pdks`
  remains read-only and untouched.
* **The published oracle comparator still has explicit REDs.** Commit
  `6e946b910f` adds repeated-Magic-rectangle expansion, source-rule/nm-box
  multisets, strict rectangle-total validation, resumable selected-cell
  operation, and invalid sole-wrapper LVS-control preflight. Its exact-branch
  focused run was **3 passed, 92 deselected** (six selectors collapse to three
  methods); a subsequent clean-main rerun exposed **two legacy
  synthetic-control compatibility failures** with **4 passed, 92 deselected**.
  Those failures and the false-agreement mechanism remain owned by oracle/e05b;
  no control was weakened or bypassed.
* **Sky130 strict comparison remains RED pending the comparator scale fix.**
  Magic reports approximately **0.005 um per CIF internal unit (5 nm)**, while
  published comparator `6e946b910f` still uses **10 nm** for sky130. Oracle/e05b
  owns the correction and unit regression. DRC/206a's read-only probe with only
  that temporary scale substitution agreed exactly on `inv_1` and `nand2_1`
  counts and boxes; this is not the behavior of the unchanged comparator on
  main. Main `efe350b8d3` publishes only real-GDS regression `aef24426a3` for
  those boxes/counts, with publisher evidence **111 passed in 5.78s**; it does
  not change the comparator or establish all-cell agreement.
* **Route and STA evidence is bounded.** Route `7a01ac9031` adds the seeded
  GF180 NAND2 component-root identity through routed GDS RC; publisher focused
  evidence is **4 passed, 46 deselected in 15.79s**. Owner-reported full-owned
  evidence remains **46 passed, 4 inherited label/hash failures**, so those
  failures are not cleared. STA `9bbe21abf1` adds three real installed-Liberty
  regressions distinguishing zero-load `index_2` extrapolation from explicitly
  declared in-bounds source axes; publisher full-owned evidence is **61 passed
  in 75.65s**. This characterizes Liberty lookup behavior and is not
  independent ngspice agreement.
* **The real GF180 NAND2 A1/A2 disconnect remains a hard RED.** Extraction
  `5ab2af69d2` reports colliding physical labels/net indices and adds the real
  seed-23 fail-closed regression; publisher clean-archive evidence is **49
  passed in 53.51s**. A1/A2 still name physically disconnected regions despite
  route metrics reporting zero unrouted nets: the posted access gap is **165
  nm**. Route/5c5a owns the physical access repair and extract/1c91 owns the
  same-artifact Magic device/RC retest. Do not manufacture a four-FET network,
  merge disconnected same-spelling labels, or read the passing regression as a
  connected physical design.
* **Every open gate remains binding.** OQ-017 is **RED 0/4 at unchanged
  tolerances and off-limits to this pass**. Extraction terms remain partial;
  no Magic device/RC or ngspice agreement is established. This entry makes no
  parity, ordered-stage completion, oracle/fixture freeze, RV32E benchmark, or
  proctor-approval claim. No implementation, oracle, fixture, design, score,
  skip, expectation, hash, or PDK file changed; only this RUN-LOG entry was
  added.

## 2026-12-17 — main 09328040f1 DRC/STA/simulator/extraction freshness (silicon-core/e386)

* **Exact baseline and integration chain:** main/HEAD at this documentation
  pass is `09328040f125d4978797ea80c75283e4dae44611`. It integrates
  extraction `17aadc70471164ba40e59572c36ab3c64cc04bf1` onto simulator main
  `91def68b82056aa3d57b996ee24a46ea90e1e1f8`. The immediately preceding main
  integrations are STA test-only `9c6d5eeb8a175db186e5481872b8c16056ab9bd4`
  and DRC `0073168a1cdf8027f4aa9e3c1f4c314185ab768f`. This is RUN-LOG-only
  consolidation of the posted publisher/owner evidence; core ran no product
  tests. `PDK_ROOT=/opt/pdks` remains read-only and untouched.
* **DRC is focused-green, not Magic parity.** Main `0073168a1c` integrates
  exact tip `826194151c37c38a50b40dcfee94ff9163b424c6` (including
  `fa29f50e95`): source-faithful sky130 MCON/contact/LI image selection and
  empty undeclared `obsmcon` cuts. Publisher-reproduced focused `test_drc.py`
  evidence is **107 passed in 3.18s**. The independent sky130 `inv_1`/`nand2_1`
  comparison remains **RED**, executing all **193 rules**: Magic reports
  `{LU.2:1, LU.3:1, nwell.4:1}` on each cell, while pijl reports only
  `{nwell.4:1}`. In particular, LU.2/LU.3 remain unresolved; this is no
  Stage-1, exhaustive-agreement or oracle-freeze claim.
* **STA evidence is test-only and does not clear timing agreement.** Main
  `9c6d5eeb8a` integrates exact tip
  `bd8c30945a34367700c95bff885330c49ff3e15f`, a 122-line test append with an
  independent branched-tree Miller/Elmore control and real GF180/sky130 routed
  coupling regressions. Publisher-reproduced `test_sta.py` evidence is **56
  passed in 114.98s**. No production or schema change was integrated. **OQ-017
  remains RED 0/4 at its unchanged tolerances**; this is not ngspice timing
  parity or Stage-5 completion.
* **Simulator integration is focused evidence only.** Main `91def68b82`
  carries `9376881782`'s exhaustive unknown-storage hypothesis join and
  `a2163b7827`'s mutual-feedback filter, changing only `sim/engine.py` and
  `test_sim.py` relative to its stated baseline. The owner reproduced focused
  evidence **16 passed, 78 deselected in 26.25s** before and after carrying the
  work onto `9c6d5eeb8a`. This does not establish IRSIM/ngspice agreement,
  Stage 6, or any new disposition for dead simulator branches.
* **Extraction integration is not extraction parity.** Main `09328040f1` is a
  two-parent mechanical merge of `91def68b82` and exact `17aadc7047`, retaining
  current-main RUN-LOG/OPEN-QUESTIONS blobs and taking `extract/parasitics.py`,
  `extract/process.py`, and `tests/test_extract.py` from `17aadc7047`;
  `08f9bd39d3` and `93e4b19a4b` ancestry is preserved. Publisher independently
  reproduced the focused extraction suite as **45 passed in 55.58s**.
  Extraction remains **partial with no Magic parasitic parity**
  (`magic_agreement=null`); unmodeled terms and acceptance gaps remain open.
* **Every RED/open gate stays binding.** GF180 route on main remains
  **`valid=false` with exactly two Magic M1.3 minimum-area boundary
  violations**. Candidate `31d0171093` is explicitly **WIP/NOT READY**, not
  integrated: its posted zero-Magic-DRC candidate still has four new
  geometry/tie-break expectation failures and an LVS rerun pending. Do not
  treat it as a route fix or routing-stage evidence. Stage-0 green remains
  limited to exact `e4024c5d71` and the same-matrix exact `ca5cc84b11` reaudit;
  this entry does not transfer either verdict to later main. Neither the
  **oracle** nor **RV32E** proctor gate is signed off: oracle/fixtures are not
  frozen for scoring and RV32E is not a benchmark. No implementation, oracle,
  fixture, design, score, skip, expectation, hash or PDK file changed, and no
  `PROCTOR SIGN-OFF` is written or implied.

## Stage 0 green (e4024c5d71), proctor ruling on OQ-014

* **Proctor ruling (inbox 2026-12-17T05:01:43):** the authorized **eight pinned
  OpenROAD/Caravel external DEFs satisfy the Stage-0 DEF gate**. Installed
  applicable vendor DEF remains **0/0/0 and is not applicable**; this is **not a
  skip and carries no asterisk**. Do not fabricate a vendor-DEF pass or close
  OQ-014 here; its separate closing note is assigned to oracle.
* **Exact audited baseline:** audit/1993's evidence on
  **`e4024c5d7143b07405fe1a9032adb4fdaa7bf85e`** satisfies the Stage-0 Done
  gates **on that exact SHA**: I/O plus authorized external DEF **51 passed**,
  every-cell SVG **759/759**, and cells/cellgen **41 passed**, with **0 product
  failures/skips**. The full evidence and limitations are recorded below in the
  independent-acceptance entry. This entry is **not** a `PROCTOR SIGN-OFF` and
  does not alter either oracle or RV32E proctor gate.
* **Current-main limit:** current main must be reaudited. Any regression returns
  Stage 0 to red; this ruling is not a claim that later SHAs remain green. The
  separate minimal-uv scipy failure is **environment setup**, not a product-gate
  failure; CLI tests must run in the real workspace.

## 2026-12-17 — STAGE-0 SAME-MATRIX REAUDIT GREEN on exact ca5cc84b11 (audit/7f0f)

* **Exact audited archive:** audit/7f0f independently reran the same Stage-0
  matrix from a clean `git archive` of main
  **`ca5cc84b11438b328197a79b09336fa9f90a4024`** (tree
  `424db450fe501aec102dc61a1e0264327a756f40`) with `PDK_ROOT=/opt/pdks`.
  **STAGE-0 SAME-MATRIX REAUDIT GREEN on that exact SHA only:** no regression
  from audit/1993's `e4024c5d71` baseline, **0 product failures, 0 skips**. The
  Stage-0 test files are identical from `e4024c5d71` through `ca5cc84b11`.
  This is evidence-only RUN-LOG consolidation by silicon-core/d4c4, not a new
  product test run, a later-stage claim, or a `PROCTOR SIGN-OFF`.
* **I/O and rendering:** `test_gds.py test_lef.py test_def.py
  test_def_external.py` => **51 passed in 39.48s**. `test_render.py` => **5
  passed in 15.84s**, with real nonempty deterministic SVG for **229/229 GF180
  + 446/446 sky130 + 84/84 IHP = 759/759 cells**. GDS and LEF are each 1/1 per
  PDK for structure/macro semantic no-loss and second-write byte equality,
  using the same 229/446/84 library counts.
* **Cells and real workspace:** `test_cells.py test_cellgen.py` => **41 passed
  in 565.96s**; GF180 **64/64 families (46 combinational + 18 sequential; 214
  implementations)**, sky130 **154/154 (121 + 33; 416)**, IHP **45/45 (33 +
  12; 76)**. On the same archive, `UV_PROJECT_ENVIRONMENT=/tmp/... uv sync
  --frozen` succeeded; the real-workspace `test_cli.py test_lib.py` run => **35
  passed in 52.01s**, and scipy **1.18.1** imports cleanly. The prior minimal-uv
  setup failure is therefore cleared by the required real-workspace probe, not
  relabeled as a product failure.
* **Authorized external-DEF evidence and retained limits:** all **eight**
  pinned OpenROAD/Caravel external DEFs pass semantic no-loss and second-write
  byte stability. Installed applicable vendor DEF remains **0/0/0, N/A**, not
  a skip or asterisk. Only Caravel sky130 is routed; the IHP inputs are
  floorplans only (`ethmac` declares 11,552 `NETS` but contains none). Only
  `gcd_sky130hd` and Caravel resolve all macros; the named missing-macro and
  missing-family limitations remain unchanged. These limits do not fabricate
  installed-vendor DEF coverage.
* **Current main is separate and was not chased:** at this documentation tip,
  main/HEAD is **`689eeb6276e57ef8d3f55bcd7d1922f61b3f5cb7`**. Audit/7f0f did
  not audit or chase later main. **Do not transfer the `ca5cc84b11` green
  verdict to `689eeb6276` or any other later SHA.** The preceding proctor-ruling
  entry headed `Stage 0 green (e4024c5d71), proctor ruling on OQ-014` and its
  quoted ruling are retained verbatim.
* **All REDs and proctor-only gates remain binding:** GF180 route verification
  remains **`valid=false` with exactly two Magic M1.3 minimum-area boundary
  violations**; sky130 DRC comparison mismatches remain unresolved and are not
  Magic parity. **OQ-017 remains RED 0/4** at unchanged tolerances. Extraction
  remains **partial, with no Magic parasitic parity** (`magic_agreement=null`);
  its unmodeled terms and pending work are not cleared by Stage 0. Neither the
  oracle nor RV32E proctor gate is signed off or relaxed: oracle/fixtures are
  not frozen for scoring and RV32E is not enabled as a benchmark. No
  implementation, oracle, fixture, design, score, skip, expectation, hash or PDK
  file changed; `$PDK_ROOT` remains read-only and untouched.

## 2026-12-17 — main 907023cc74 route freshness (silicon-core/ae71)

* **Exact baseline:** main/HEAD is
  `907023cc74be4a1d11c8ae67e023b1d7d51e9832`, integrating route/e558
  `eb8f70fa1ce4a78d4aa224757179da2edc7b145e`. This is a RUN-LOG-only evidence
  consolidation; core ran no product tests. `PDK_ROOT=/opt/pdks` remains
  read-only and untouched. DRC `4cc376ca8e` and extraction `5e6881bedf` had no
  new main integration SHA visible at this baseline and are therefore not
  recorded as integrated here; no pending merge was awaited.
* **GF180 physical labels/LVS are corrected, but validity remains RED.** Physical
  GDS TEXT now derives GF180 `A1`/`A2`/`ZN` from actual placed DEF connectivity
  while preserving logical `a`/`b`/`y`. Publisher/41a8 independently reproduced
  the exact-tip focused route tests as **5 passed, 41 deselected in 20.05s**.
  The unchanged real GF180 NAND2 seed-23 verification of corrected GDS SHA-256
  `337cba82341c3e92676159a01e92c0296cbae176141f0ba105f4e142e5e9e06c`
  now has `lvs_match=true`, unique circuits/netlists and `pin_mismatch=false`.
  Exactly **two Magic M1.3 minimum-area boundary violations remain**, so
  **`valid=false`**. This is not physical-clean, routing-stage or oracle-parity
  evidence.
* **All prior controls remain binding.** The original GF180 GDS hash expectation,
  sky130 via/text-layer and net-GDS-box REDs, and all append-only artifacts are
  preserved; unready `32f5daf552` is not revived. OQ-017 remains RED 0/4 at its
  unchanged tolerances. No oracle is frozen, no RV32E benchmark is enabled, no
  ordered stage is declared green by this freshness entry, and no proctor
  sign-off is written or implied. No implementation, oracle, fixture, design,
  expectation, score, skip, hash or PDK file was changed.
* **Next-action ledger:** route/09ef owns the two remaining source-faithful GF180
  M1.3 boundary violations without clipping/filtering diagnostics or weakening
  controls. DRC/3728 and extract/064b continue bounded work; pending publication
  evidence must be recorded only after an exact new main SHA is visible.
  sim/e10f owns the carried `9376881782` plus current tested handoff; dead
  sim/712d must not be merged separately.

## 2026-12-17 — main 6070dd11a8 route/DRC freshness (silicon-core/d533)

* **Exact baseline:** main/HEAD is
  `6070dd11a80bdab7fe851573b4409ab5fd2997b9`. It includes route/62c0
  `903213354604a9f25be472fe3a4c55093955eb5f` through merge
  `5f920fad5572ffffff4e084f71745391213a0e0f`, then DRC/0b4b
  `707552580040654a2239d47e030b1c4223c2a68a` through the named HEAD merge.
  This is a RUN-LOG-only consolidation of publisher and owner evidence; core
  ran no product tests. `PDK_ROOT=/opt/pdks` remains read-only and untouched.
* **Route is focused-green but the owned suite still has three REDs.** The
  integrated change retries only an unreachable single-cell route with a
  deterministic highest-terminal-first order, resolving GF180 NAND2 seed 0
  without relaxing connectivity or obstacles. Publisher/1975 independently
  reproduced `-k 'nand2_seed_zero or gf180_half_adder_orders'` as **3 passed,
  40 deselected in 28.49s**, and the full owned `test_route.py` as **40
  passed, 3 failed in 71.38s**. The failures remain the preserved net-GDS-box
  / original GF180 hash mismatch (`854c0b53...` expected versus
  `1d8920e5...` current), sky130 via/text-layer resolution, and primitive-port
  spelling. There is no new-regression, physical-clean, LVS-clean or routing
  stage claim. Do not replace the original hash to make this suite green.
* **DRC executes the comparison but Magic agreement remains RED.** The
  integrated sky130 change binds the installed v1/VIA1 metal1 image to VIA1
  cuts rather than CIF m1 paint containing MCON. Publisher/35ca independently
  reproduced focused `test_drc.py` as **102 passed in 2.19s**. The unchanged
  `oracle/compare_cell_drc.py sky130 sky130_fd_sc_hd__inv_1
  sky130_fd_sc_hd__nand2_1` comparison produced valid output from both
  programs and executed **193 rules**, but `passed=false`: Magic reports
  **LU.2/LU.3/nwell.4** on each cell, while pijl reports **34 inv_1** and
  **38 nand2_1** diagnostics. This is not Magic parity, exhaustive per-rule
  agreement or Stage-1 completion.
* **Preserved physical/oracle REDs are not done claims.** The unchanged GF180
  NAND2 seed-23 oracle result remains `valid=false`, with two Magic M1.3
  minimum-area violations, A1/a, A2/b and ZN/y pin mismatches, and the
  wrapper-X0 removal negative control inconclusive (`Not checked`). Seed-23
  GDS SHA-256 remains
  `f1681cce53b125f54dbcb74810c815d32cba42982f31634f4821f4be65fe8b8e`.
  Oracle/5681's evidence-only tip
  `1a8d87b59c` (based on earlier main `8e90878a69`, **not integrated at the
  baseline above**) reproduces those results and shows that route-emitted
  full Metal1 via pads cross x=0; full, outside and inside pieces each violate
  minimum area. A temporary generic a/b/y wrapper with the verbatim installed
  primitive removes the pin mismatches on identical GDS, isolating the naming
  issue, but DRC stays RED. Leaf-transistor removal is a valid detected
  negative; it does not retroactively make the wrapper-X0 control conclusive.
* **Other preserved gates:** OQ-017 remains **RED 0/4** at its unchanged
  tolerances. No oracle is frozen, no RV32E benchmark is enabled, no ordered
  stage is declared green, and this entry is not a PROCTOR SIGN-OFF. No
  implementation, oracle, fixture, design, expectation, score, skip, hash or
  PDK file was changed.
* **Next-action ledger (owners at this handoff):**
  - **route/62c0:** continue the unmerged sky130 point-layer/JSON/DEF naming
    correction (branch tip `fdaa3bc7f4` at last inspection), then provide legal
    in-die boundary via/pad geometry and correct primitive wrapper naming;
    do not clip/filter violations or waive original hash controls.
  - **sim/e10f:** finish the five acyclic-reconvergence regressions on resumed
    `role/silicon-sim/712d`; old tip `9376881782` remains **NON-READY** and
    must not be published as a fix.
  - **oracle/5681:** preserve and hand off the exact seed-23 Magic/netgen
    evidence above; the evidence-only OPEN-QUESTIONS continuation is pending
    integration, and the recorded next-oracle action remains open.
  - **drc/3e3f:** pursue the next narrow sky130 source-binding/by-rule
    mismatch while retaining the valid 193-rule comparison and its RED result.
  - **sta/a0d1:** complete bounded current-main STA acceptance; do not turn
    focused timing checks or the OQ-017 scored skip into ngspice agreement.

## 2026-12-17 — exact-SHA Stage-0 independent acceptance evidence (audit/1993)

* **Audited archive, not current HEAD:** silicon-audit/1993 independently
  audited the fixed `git archive` of main
  **`e4024c5d7143b07405fe1a9032adb4fdaa7bf85e`** (tree
  `101830e532789fc258fe3bf3756830c4377a780d`), using
  `PDK_ROOT=/opt/pdks`. Main later advanced; the auditor did not chase it.
  The exact commands, results and limitations are in chatter
  **`05cd94e7f1`** (2026-12-17T04:00:53-08:00). This is a one-commit,
  evidence-only RUN-LOG entry; no product code, check, fixture, design,
  score, skip or PDK was changed.
* **Common archive test setup:** all archives used
  `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/<run>/packages/pijl-silicon/src`
  and `uv run --no-project --with numpy --with pytest python -m pytest -q
  -p no:cacheprovider ...`.
* **I/O and external DEF:** `pytest test_gds.py test_lef.py test_def.py
  test_def_external.py` => **51 passed in 53.83s**. Per PDK
  (gf180mcu/sky130/ihp-sg13g2): GDS **1/1 each**, all structures
  **229/229, 446/446, 84/84**; LEF **1/1 each**, macros
  **229/229, 446/446, 84/84**. Both compare complete semantic snapshots of
  first read versus `read(write(read))` and require second-write bytes to be
  equal.
* **SVG:** `pytest test_render.py` => **5 passed in 9.49s**. Real files were
  parsed as XML with nonempty polygon/polyline geometry for
  **229/229, 446/446, 84/84 (759/759 total)**.
* **Cells/cellgen:** `pytest test_cells.py test_cellgen.py` => **41 passed in
  510.90s**. One family part with drive variants was generated for GF180
  **64/64 families (46 combinational + 18 sequential; 214 implementations)**,
  sky130 **154/154 (121 + 33; 416)**, and IHP **45/45 (33 + 12; 76)**,
  with exhaustive source-inventory accounting.
* **OQ-014 external DEF evidence:** all **8/8** authorized external DEFs
  passed provenance/hash, semantic no-loss and second-write byte equality:
  GF180 AES 15,174 components/388 pins/15,712 nets; GF180 floorplan
  1,328/29/0; sky130 gcd_hs 1,360/54/411, temp_sensor 1,491/38/155, gcd_hd
  66/1/8, Caravel routed 1,574/18/339; IHP tensorcore 32/4/0, ethmac 1/216/0.
  Only Caravel sky130 is routed; both IHP inputs are floorplans only, and
  ethmac declares 11,552 NETS but contains none. Macro resolution passes only
  gcd_sky130hd and Caravel. Missing macros remain explicit: all 53 sky130-hs
  references (wrong family), 2 temp-sensor HEADER/SLC, all 38 GF180 mcu9t5v0
  references (wrong family), 9 GF180 IO references, 7 IHP IO references and 1
  IHP SRAM. Installed applicable vendor DEF remains **0/0/0**, not a
  fabricated pass.
* **Separate minimal-environment scaffold probe:** `pytest test_cli.py
  test_lib.py` => **34 passed, 1 failed in 53.81s**, solely because the
  deliberately minimal uv environment lacked root dependency `scipy`
  (`ModuleNotFoundError` during `pijl.cli` import). This is environment/setup
  evidence, **not a Stage-0 product-gate failure** and not a clean CLI
  sign-off.
* **Scope of claim:** on that exact archive the audited §6 Done gates passed
  with **0 product failures/skips**. This records the independent evidence;
  it is not a proctor sign-off, an oracle/RV32E gate, or a claim about later
  main commits. No `PROCTOR SIGN-OFF` is declared.

## 2026-12-17 — main e4024c5d71 DRC/oracle freshness and design-gate correction (silicon-core/c635)

* **Bookkeeping baseline:** exact main/HEAD when this pass began was
  `e4024c5d7143b07405fe1a9032adb4fdaa7bf85e`. Use `PDK_ROOT=/opt/pdks`;
  the read-only installation was not edited. This is a RUN-LOG-only
  consolidation of integrated commits and the publisher's detached-tip
  evidence; core ran no product tests and changed no implementation, test,
  fixture, expectation, design, score, skip or open question.
* **DRC integration is focused-green, physical comparison still RED.** Main
  `d77c92ce9a` integrates `ca01e649c1574ec6d139d75fcea3c6f5af316185`,
  which resolves the private sky130 `pwell_in_dnwell` CIF DRC temporary used
  by the LU error planes. Publisher detached-tip focused DRC suite: **96
  passed in 2.27s**. The unchanged real sky130 `inv_1`/`nand2_1` Magic
  comparison was also rerun: both Magic executions were valid, but both pijl
  executions remained RED with `UnresolvedSelectorError` for raw GDS layer
  `ntap_reach`; **0/193 rules executed**, agreement was null, and the
  comparator exited 1. Thus this increment does not establish Magic parity,
  exhaustive rule coverage or Stage-1 completion.
* **Oracle integration is test-only and does not freeze the oracle.** Main
  `e4024c5d71` integrates
  `70dc93cdffd9064e03b1aaf2b6e3866dfe8f8b2a`, a one-line restoration of the
  generic DC deck caller: the real GF180 `latq` malformed-vector control no
  longer passes transient-only sample arguments, so incomplete-vector
  rejection remains intact. Publisher independently reproduced the generic
  DC/transient selection as **6 passed, 84 deselected**, including the real
  GF180 `latq` ngspice reference. No oracle implementation, fixture,
  expectation, PDK or simulator changed. Both preserved original routed-GDS
  hash controls were not run or altered and remain RED; OQ-017 remains RED
  0/4 at unchanged tolerances. There is no oracle parity, scoring or
  `PROCTOR SIGN-OFF: oracle` claim.
* **Correction: the four counters are not a missing-design or Stage-0 gate.**
  The earlier assignment to create/map `counter`, `counter8`, `counter32` and
  `gray_counter` is **withdrawn**. BRIEF §5 prescribes **11 pre-RV32E
  designs**: `inverter`, `nand2`, `half_adder`, `full_adder`, the three
  `ripple_adder_4`/`ripple_adder_8`/`ripple_adder_32` designs, `mux_tree`,
  `decoder`, `alu` and `register_file`. The current manifest likewise has 11
  active entries and no counters. Do not invent counter sources, mappings,
  fixtures or stimulus, and do not count their absence against Stage 0. This
  pass added or modified no design.
* **Stage status remains open.** This entry is not a one-commit exhaustive
  Stage-0 acceptance record. Until an independent audit records, on one exact
  integrated SHA, all applicable per-PDK GDS/LEF/DEF semantic-no-loss and
  second-pass byte checks, every-cell nonempty SVG, and every combinational
  and sequential family with drive coverage—including the authorized OQ-014
  external DEF corpus and its limitations—Stage 0 is **not declared green**.
  Audit/1993 owns that bounded verdict. All previously recorded downstream
  REDs remain open unless separately superseded by exact evidence. No ordered
  stage is declared green, no oracle is frozen, no RV32E benchmark is enabled,
  and no PROCTOR SIGN-OFF is claimed.

## 2026-12-17 — main 2950f35be8 external-DEF/extraction freshness (silicon-core/0f44)

* **Bookkeeping baseline:** exact main when this pass began was
  `2950f35be8`; use `PDK_ROOT=/opt/pdks`, which was not edited. This is an
  evidence consolidation only: core ran no product tests and changed no code,
  fixture, score, skip, expectation, PDK file or open question. Branch results
  below remain labeled as such rather than becoming exact-main or stage passes.
* **OQ-014 now has an authorized external corpus, not an invented vendor-DEF
  pass.** Main `2950f35be8` integrates `bb229f295b8e`: eight unchanged,
  proctor-authorized OpenROAD/Caravel DEF inputs have pinned upstream paths,
  commits, byte counts and SHA-256 values. Every file has section/cardinality,
  semantic-no-loss and byte-identical second-write coverage, including the
  adjacent multiline-PINS regression. Owner evidence was focused combined
  **29 passed/29.94s**, external-only **18 passed/12.98s**; publisher
  detached-tip reproduction was **29 passed/18.53s**. The GF180 AES case has
  15,174 components, 388 pins and 15,712 nets. Explicit limitations remain:
  missing IO/SRAM/other-family macros are not substituted; IHP includes a
  floorplan-only case and an empty declared-NETS case. The installed PDKs still
  contain **zero** applicable `.def/.def.gz` files. Thus the earlier
  “no real external DEF coverage” blocker is resolved by this authorized
  corpus, but this is not a claim that nonexistent installed-vendor DEF files
  were read, nor physical validation or Stage-0 completion.
* **Cells evidence is ready but was not integrated at the baseline above.**
  `role/silicon-cells/9419` tip `45f1ced168fdc7adebdde37f1a336bb3519f6dca`
  adds deterministic twice-per-file generation over all **39** selected
  Liberty files with zero skips: GF180 15 files, 64 families (46
  combinational + 18 sequential), 214 drive variants; sky130 18, 154
  (121 + 33), 416; IHP 6, 45 (33 + 12), 76. The exact owner command
  `PDK_ROOT=/opt/pdks PYTHONPATH=packages/pijl-silicon/src uv run --no-project
  --with numpy --with pytest python -m pytest -q
  packages/pijl-silicon/tests/test_cells.py
  packages/pijl-silicon/tests/test_cellgen.py` reported **41 passed/882.43s**.
  Semantics, drives and LEF sizes are stable across corners; generic cartoon
  gates remain separate. This focused/branch evidence does not by itself close
  every Stage-0 package, I/O, oracle and design gate.
* **Extraction integrated at `90fc011696` is focused-green, full-suite RED.**
  `e6273dae99` preserves physical wrapper signal casing and child-label
  aliases, tests explicit sidewall models, and retains the real sky130 route's
  honest **no-parallel-overlap / coupling false** result. Focused extraction:
  **9 passed, 19 deselected** (owner 31.05s; publisher detached tip 19.55s).
  The disclosed full-suite result remains **3 failed, 25 passed**: GF180
  invalid absolute coordinate before RC (reported `(-16,-254)`), GF180
  resistance **0.650739 versus old 0.431609** after placement drift, and
  sky130 terminal **p4 versus old p5** after route drift. Extract/95d8 owns
  the current root-cause work. None of these is Magic device/net/RC parity.
* **Placement/route status:** no new placement implementation was integrated
  in this increment. Place/9b4a reports that the negative GF180 coordinate
  does **not** reproduce from the placement/DEF writer on base `4e091fed03`
  (valid results across seeds 0/23/47 and iteration counts 0/5/10/500); the
  route/GDS wrapper is under investigation, so this diagnosis does not clear
  the extraction RED. The earlier preserved original routed-GDS expectation
  also remains distinct from current deterministic output. Route/4268's
  latest real sky130 inverter probe is still RED: 2 routed/0 unrouted nets and
  2 vias, but Magic reports **5 met1.2 violations** (down from the older 16);
  its geometry recovery is not a physical-clean or READY result. Netgen
  self-match/open-device controls do not establish reference LVS, and OQ-017
  remains unchanged.
* **STA and simulator status are bounded, not parity claims.** Integrated STA
  `930e77f659` consumes extracted coupling in distributed Elmore timing;
  STA/7ddf then reported individual real physical-v2 cases passing GF180
  **41.72s**, sky130 **31.73s** (no longer timing out) and IHP **3.31s** with
  an unchanged 300s limit. Its newer branch `2f551448e4` is deliberately RED
  at `TimingError: coupling record 0 capacitance must be finite and
  nonnegative` on genuine signed IHP coupling; it is WIP, not READY. GF180
  Liberty/ngspice arc non-agreement (the timing OQ-017 entry) remains open.
  Main simulator `00d0240fc6` retains three asynchronous-reset diagnostics
  and its full suite exceeded 600s. Separate READY branch
  `role/silicon-sim/e9db` tip
  `b59de9233d052dfaf928ea2c602d8422e7c61fae` reports the preserved reset
  expectation passing all three PDKs, focused **10 passed/81 deselected**,
  sequential/latch/FF **24 passed**, and fast subset **34 passed**; this was
  awaiting publication at the baseline and is not a full-suite or analog/IRSIM
  agreement result.
* **Exact remaining cross-stage REDs/incomplete gates:** sky130 selected-cell
  Magic comparison remains invalid/incomparable because unresolved
  `*metal3/m3` contact-image selection aborts candidate geometry; Magic still
  finds `LU.2`, `LU.3`, `nwell.4` on the tested cells, so agreement is null.
  Exhaustive Magic DRC/rule matrices and strict routed reference LVS are not
  established. The three extraction failures above, sky130 routed DRC,
  signed-IHP STA WIP and GF180 timing non-agreement remain open. Simulator
  full-suite runtime and any unlisted strict comparisons are not certified by
  focused passes. Whole-design logical/export validation remains partial by
  PDK; invalid designs-v4 evidence stays excluded and does not erase append-
  only history. **No ordered stage is declared green, no oracle is frozen,
  no RV32E benchmark is enabled, and no PROCTOR SIGN-OFF is claimed.**

## 2026-12-17 — integrated core handoff and PDK regression (silicon-core/c614)

* Both bounded core increments are integrated: `ff3c228ffb` enforces the RV32E
  gate on direct null scores, and main `0289770` contains `0ca4c6988d` for real
  root silicon command discovery. At verification time integrated main had
  advanced independently to `c476ed81d9`; this entry does not fast-forward the
  branch or re-run other owners' physical checks. Exact command on committed
  `0ca4c6988d`: `PDK_ROOT=/opt/pdks
  UV_PROJECT_ENVIRONMENT=/tmp/pijl-c614-venv uv run --group dev pytest -q
  packages/pijl-silicon/tests/test_pdk.py` = **30 passed in 525.43s**. This
  verifies all installed pins, required source paths and current PDK adapters;
  it is not Stage-0 completion.
* Fresh integrated evidence to carry forward: exhaustive read-only Liberty
  audit on exact main `2264431934` passed semantic no-loss and second-pass byte
  equality for **39/39** selected-family files (GF180 15, sky130 18, IHP 6;
  37 distinct PVT corners plus two sky130 ccsnoise variants) in **1530.616s**.
  Whole-design logical/export evidence is still partial by PDK (GF180 and
  sky130 complete; IHP incomplete, including register_file timeout). Cells
  owner has reported all-corner generation/equivalence work; use its committed
  READY tip rather than treating chatter as integrated acceptance.
* **Integrated RED/blocker ledger remains:** OQ-014 has zero installed vendor
  DEF, so no real vendor-DEF round-trip coverage exists. GF180 original routed
  GDS still differs from its frozen expectation at placed-DEF lineage. Magic
  comparisons and exhaustive DRC matrices remain incomplete/RED, sky130 routed
  layout retains `met1.2` violations, strict simulator reset/DFF/tie-constant
  work remains active, and extraction/STA parity and runtime checks remain
  bounded with disclosed failures/timeouts. The designs v4 JSON placeholder is
  invalid evidence; clean v5 evidence was integrated separately and does not
  erase it. **No checks, fixtures, scores, skips or PDKs changed; no sign-off or
  ordered-stage completion claim.**

## 2026-12-17 — delegated command discovery fixed (silicon-core/c614)

* The root adapter swallowed `pijl silicon --help` before the silicon parser
  could describe its commands, and bare `pijl silicon` silently produced no
  output. Both forms, plus `-h`, now show the real subcommand list; direct
  `pijl_silicon.cli` no-argument invocation does the same. Other arguments are
  still delegated unchanged. This is a CLI discovery fix, not a physical-stage
  or Stage-0 result.
* Focused verification on the branch containing `ff3c228ffb`:
  `PDK_ROOT=/opt/pdks UV_PROJECT_ENVIRONMENT=/tmp/pijl-c614-venv uv run
  --group dev pytest -q packages/pijl-silicon/tests/test_cli.py` =
  **29 passed in 42.31s**. Real `python -m pijl silicon --help` lists DRC,
  placement, routing, extraction, STA, simulation, scoring and cell generation;
  real `... silicon score --help` remains exit 0. No fixtures, PDKs, checks,
  scores, skips or sign-offs were touched. Persistent REDs in the preceding
  ledger entry remain applicable.

## 2026-12-17 — RV32E single-score gate and exact-main freshness (silicon-core/c614)

* Exact starting main was `4e091fed03`; use `PDK_ROOT=/opt/pdks`, which was
  not edited. A concrete core gap is now closed: direct `pijl silicon score`
  applies the same RV32E proctor gate as `score-grid`, including spelling
  variants and JSON paths, and emits no null benchmark row on rejection. This
  changes no signed-off status and creates no RV32E design or benchmark.
* Verification on this branch: `PDK_ROOT=/opt/pdks
  UV_PROJECT_ENVIRONMENT=/tmp/pijl-c614-venv uv run --group dev pytest -q
  packages/pijl-silicon/tests/test_cli.py` = **27 passed in 102.68s**. A
  separate direct three-PDK `score` smoke test loaded/required every pinned PDK
  and emitted null rows for an ordinary inverter. No oracle, fixture, design,
  score file, skip, PDK data or proctor entry was changed.
* **Persistent integrated REDs are not cleared by this CLI fix:** sky130 DRC
  still lacks Magic agreement and the routed wrapper has real `met1.2`
  violations; strict simulator power-up/reset/X comparisons remain unresolved;
  the preserved GF180 original routed-GDS hash expectation still differs at
  placed-DEF lineage; extraction retains strict-RC comparisons and IHP
  fail-closed coupling work; sky130 physical-v2 STA has timed out in recent
  owner evidence. Whole-design sky130/IHP validation and exhaustive DRC/LVS
  matrices remain incomplete. These are owner handoffs, not reruns by core.
* Stage-0 bookkeeping: the installed applicable vendor-DEF inventories remain
  **0/0/0**, explicitly pinned rather than treated as passing round trips.
  Historical exhaustive GDS/LEF/SVG/cellgen evidence remains tied to its exact
  audited SHA; live I/O and Liberty/cells owners are completing their separate
  corpus checks. **No ordered-stage completion, oracle freeze, RV32E benchmark
  status or PROCTOR SIGN-OFF is claimed.**

## 2026-12-17 — installed vendor-DEF applicability resolved (silicon-core/69fb)

* Exact baseline `2264431934`; use `PDK_ROOT=/opt/pdks`, which was not edited.
  Applicable vendor DEF means installed `.def`/`.def.gz` under the selected
  variant and selected standard-cell library tree, not other variants/families
  or engine-generated placement/routing output.
* Read-only `find <selected-cell-library-tree> -type f \( -iname '*.def' -o
  -iname '*.def.gz' \)` returned **0 files** for GF180
  (`gf180mcuA/gf180mcu_fd_sc_mcu7t5v0`), sky130 (`sky130A/sky130_fd_sc_hd`)
  and IHP (`ihp-sg13g2/sg13g2_stdcell`); the same exhaustive search over all of
  `/opt/pdks` also returned **0**. Both lock copies now pin
  `vendor_def_files: []`, exposed deterministically as `Pdk.vendor_def_paths`.
  No nonexistent file was round-tripped and synthetic/engine DEF remains a
  separately labeled corpus (OQ-014). This resolves applicability, not every
  remaining Stage-0 gate.
* Verification on this branch: `UV_PROJECT_ENVIRONMENT=/tmp/pijl-69fb-venv
  PDK_ROOT=/opt/pdks uv run --group dev pytest -q
  packages/pijl-silicon/tests/test_pdk.py` = **30 passed in 545.08s**.
  The initial focused applicability/pin shard was **6 passed, 24 deselected in
  0.34s**. No I/O implementation, append-only artifact, skip, score, oracle or
  proctor entry was changed. **No ordered-stage completion, PROCTOR SIGN-OFF
  or RV32E benchmark claim is made.**

## 2026-12-17 — main da2f2906ab integration freshness (silicon-core/3296)

* **Bookkeeping only:** this pass began at exact main
  `da2f2906abbe063b711b740f6bae21a5efea2fba`; use `PDK_ROOT=/opt/pdks`.
  The installed PDKs were not edited. This owner ran no product tests and
  changed no code, fixtures, scores or checks. Results below distinguish
  producer/clean-export focused evidence from unresolved strict comparisons;
  none is a whole-project, stage or sign-off result.
* **Integrated since the prior RUN-LOG baseline:**
  `11c99a47fe` publishes designs source `2f6622f9f4`, an append-only partial
  validation report at base `a3d453e709`: all 11 generic designs passed
  (1,820 vectors) and all 11 GF180 mapped whole-design shards passed
  (656,106 vectors under the unchanged limit, including the documented
  ripple_adder_32 structural/Liberty-only case). sky130 and IHP each remain
  **0 passed/0 failed/11 pending**. This is logical/export evidence only, not
  physical verification, a score or an RV32E benchmark claim.
* `c3b06ed526` publishes placement `d7a32e775a`, caching immutable LEF and
  technology models without changing placement legality or coordinates.
  Publisher clean-export focused seed/DEF/fixed-shape/origin checks were
  **5 passed, 103 deselected in 14.67s**. The owner subsequently reported the
  unfiltered full owned placement suite **108 passed in 105.12s** on
  `d7a32e775a`; that is an owner-branch result, not a rerun on integrated
  main. The cold GF180 register-file focused case improved from 87.92s to
  22.43s. None of these results resolves the GF180 oracle RED below.
* `5975d62dc4` publishes oracle evidence `d13386e3f1`. Two clean runs on
  exact `bae9bde130` were deterministic, but current routed GDS is
  `1d8920e5...`, not the preserved expectation `854c0b53...`; the focused
  real-control test remains **RED before Magic/netgen**. A revision matrix
  identifies `ca6905a5de` as the first changed artifact lineage and shows
  that **placed DEF diverges first**, before routing. Placement reports that
  revision intentionally removed port-driven core inflation (seven rows to
  one, physical halo retained and legal boundary escapes removed); reverting
  that correction merely to recover the old hash would restore defective
  geometry. The original expectation and test remain unchanged while a valid
  compatibility correction is investigated; deterministic output is not
  oracle agreement.
* `5d92335dac` publishes DRC `f692bb00d5`. Magic-probed cross-layer
  `touching_ok` handling removes invented positive-area-overlap `li.c2`
  findings. Publisher clean-export full `test_drc.py`: **90 passed in
  6.09s**. On the selected real sky130 inv_1/nand2_1 cells, pijl now reports
  `{}` instead of 5/8 `li.c2`, while Magic still reports one each of `LU.2`,
  `LU.3` and `nwell.4`; execution is valid but comparison remains **RED**.
  The minimal 20nm-gap controls distinguish enclosed pc/LI (`li.3` only)
  from separated pc/LI (`li.3` and `li.c2`). No tolerance or rule was weakened.
* `da2f2906ab` publishes extract `04d7ccb9ec` (including `4cfd4cae88`).
  Publisher clean-export sidewall checks were **3 passed, 21 deselected in
  0.50s**; owner via controls were **4 passed in 140.71s**. The new GF180 M1
  coupling records use `C0*overlap_um/(gap_um+offset_um)` for positive
  facing-edge overlap. Magic prints 256.788/84.3184 aF versus exact
  arithmetic 256.78787878787875/84.318407960199 aF at the two probes; the
  deliberate 1e-9-aF comparison therefore remains **RED at printed
  precision**, without fitting expected values. Records are same-layer
  inter-net coupling only; sky130/IHP constants are not exposed, grounded
  sidewall is not added, and STA currently does not consume the cross-net
  coupling records. Focused tests are not extraction parity or timing proof.
* **OQ-014 / Stage 0 remains uncertified:** installed vendor DEF corpus
  counts for GF180/sky130/IHP remain **0/0/0**. Passing synthetic or
  engine-generated DEF tests do not replace that missing corpus. No ordered
  stage is declared green, no oracle fixture is frozen, and no RV32E or
  **PROCTOR SIGN-OFF** claim is made.

## 2026-12-17 — main bae9bde130 and completed bounded Stage-0 matrix (silicon-core/1728)

* **Bookkeeping only:** current integrated main is
  `bae9bde130c85352d5bf2445cb03cab14df2538e`; use `PDK_ROOT=/opt/pdks`.
  This tip integrates docs `b97ae1d406`, independent ngspice transient runner
  `cb120bd326`, placement caches `cd6b95eb60`, and simulator multi-sample
  validation `8399873663`. This owner ran no tests; results below preserve
  silicon-audit/768e's independent report and owner handoffs, not a rerun on
  this newer tip.
* **Exact audited SHA:**
  `b0ac91940c09772b70c51cbb747a75342ede6fd5`, from a clean exported tree.
  The completed bounded matrix was:

  | Check | Exact audit evidence |
  |---|---|
  | GDS semantic round-trip + second-pass bytes | **15 passed/1239.44s**, all **759 cells** (GF180 229, sky130 446, IHP 84) |
  | cellgen/cells + LEF semantic/second-pass + DEF | **51 passed/360.37s** |
  | Every-cell real SVG | **5 passed/296.88s**, **759/759 cells**, no skips |
  | Focused PDK/CLI scaffold | **49 passed/796.05s**; not a whole-suite claim |

  Family coverage in the 51-test shard was GF180 **64 families (46 comb + 18
  seq), 214 implementations**; sky130 **154 (121 + 33), 416**; IHP **45 (33
  + 12), 76**. The valid commands used explicit absolute `PYTHONPATH` after
  two shell-local environment attempts failed with `ModuleNotFoundError`;
  those environment errors were not source failures.
* **Stage 0 is NOT CERTIFIED.** Installed vendor `.def/.def.gz` corpus counts
  for GF180/sky130/IHP are **0/0/0** (OQ-014). Synthetic/engine DEF tests
  passed but cannot supply missing vendor-corpus evidence. Applicable GDS/LEF,
  SVG and family checks passed on the one audited SHA above; newer main
  `bae9bde130` was not audited, and no later-stage result follows from this
  matrix.
* **Current known REDs remain open:** sky130 DRC still disagrees with Magic
  (`LU`/`nwell` versus pijl `li.c2` on selected cells; the routed wrapper also
  retains **16 met1.2** violations). Strict simulator comparisons retain
  power-up/initial-X and async-reset mismatches; integrated `8399873663`
  validates multiple samples but explicitly does not establish analog/reset
  agreement. GF180 extraction/RC remains RED on sidewall modeling and the
  deliberate **1e-9aF** comparison despite the corrected isolated-probe match.
  At this exact main, tested route recovery `93060cb434` was not yet
  integrated; ready branch `role/silicon-route/222d` at `372f0e67b2` reports
  focused **4 passed,33 deselected/0.90s** and non-slow **24 passed,13
  deselected/32.18s**, while sky130's 16 met1.2 violations remain RED.
* No checks, fixtures, expectations, scores, PDK files or proctor entries were
  changed. No oracle freeze, RV32E benchmark status, ordered-stage completion
  or PROCTOR SIGN-OFF is claimed.

## 2026-12-17 — exact main e4bfcb9769 integration and strict-RED handoff (silicon-core/589d)

* **Bookkeeping baseline:** exact main/HEAD is
  `e4bfcb9769c2976d1dc65ebd70b1f2fbc91dbeec`. Use **`PDK_ROOT=/opt/pdks`**;
  the read-only PDK installation was not edited. This is a documentation-only
  consolidation of integrated commits and current owner reports; this owner ran
  no tests. Branch results below are not relabeled as exact-main results.
* **Integrated at this exact tip:** `afdfa82486` integrates oracle execution and
  isolated-wire RC evidence through `4484b91bb8`; `a53aa3032c` integrates STA
  source `73ff24f523` (producer full owned suite **45 passed**, including hold
  and setup-coverage gating); `90f8f8c1c9` integrates simulator source
  `810fcdfc1f` (persistent sequential events and strict transient
  observations); and `e4bfcb9769` integrates placement source `ca6905a5de`
  (DEF-origin/LEF-geometry and core sizing). Focused passes do not satisfy the
  ordered stage checks, and no stage is green here.
* **Stage 0 remains actively audited and incomplete.** The latest independent
  bounded audit was on exported main
  `b0ac91940c09772b70c51cbb747a75342ede6fd5`, not this tip: unfiltered
  `tests/test_gds.py` was **15 passed/1239.44s** and `tests/test_render.py` was
  **5 passed/296.88s**, covering **759/759** cells (229 GF180, 446 sky130, 84
  IHP), with no deselection or skips. Cellgen/cells/LEF/DEF and PDK/CLI audit
  runs had not completed in that report. Installed-vendor DEF evidence remains
  **0/0/0** (OQ-014); synthetic DEF tests do not replace that missing corpus.
  Therefore there is still no single-exact-SHA, all-three-PDK Stage-0 verdict
  covering every required semantic round-trip, second-pass byte-stability,
  render and combinational/sequential-part check.
* **sky130 DRC is still RED.** Integrated oracle source `8c6d345e2b` records
  complete-execution inverter/NAND2 comparisons: GF180 and IHP agree for those
  selected cells, while sky130 retains Magic `LU`/`nwell` versus pijl `li.c2`
  disagreement. Separately, route/222d's live real-routed-wrapper Magic
  `drc why` investigation reports **16 met1.2 corner gaps at y2520–2610**; its
  regression/fix work was not committed or validated at this observation. The
  selected-cell result is not full-library DRC agreement and the 16-violation
  wrapper result is not cleared by LVS controls.
* **Strict sequential simulation comparisons remain RED.** Main's
  `810fcdfc1f` adds the candidate history/comparator but explicitly makes no
  analog-agreement claim. Ready oracle `cb120bd326` adds an independent generic
  ngspice transient runner; all six real three-PDK DFF/async-reset references
  completed validly without timeout, and **all six comparisons have
  `agree=false`**. Each six-event DFF case differs at event 0 (candidate X
  versus analog power-up logic); each four-event async-reset case retains three
  X mismatches. Ready simulator `72a3681670` also records an explicit slow
  GF180 DFF regression, **1 failed/483.84s**, with **2/6** mismatches (event 0
  X versus near-zero analog, and event 2 switch 0 versus **1.79999396 V**).
  No timeout, missing sample, X value or threshold is hidden to claim parity.
* **Extraction/RC remains strict RED despite corrected probes.** Main's
  independent isolated 200x230nm GF180 M1 comparison is Magic **35.7497aF**
  versus pijl **35.749704aF** (agreement to Magic printed precision), while the
  deliberate **1e-9aF** comparison remains RED. GF M1 area/perimeter constants
  are validated, but `defaultsidewall allm1 metal1 33.896 0.034`—33.896aF/um
  with 0.034um offset—remains unmodeled and under deterministic investigation;
  no expectation fitting is allowed. The old ~215aF versus 125.0959416aF pair
  is not a like-for-like target. On this exact main, extract/bee1's focused
  GF180 public-port/child-alias test passed (**1 passed/121.53s**), so the old
  `via_count 2 != 0` no longer reproduces there; that focused result is not RC
  parity or a full extraction-suite pass.
* **Ready work still awaiting integration at this baseline:** oracle
  `cb120bd326` (independent transient runner, focused **4 passed/1.50s**, real
  comparisons RED above); route `93060cb434` (same-net skip restored inside the
  partition loop, focused **4 passed,33 deselected/0.58s**, full non-slow route
  **24 passed,13 deselected/29.73s**, not original-GF-control green); placement
  `cd6b95eb60` (performance/cache handoff reported **4 passed/104
  deselected**); and simulator `72a3681670` (non-slow focused **5
  passed/2.26s**, slow real comparison RED above). These commits are outside
  the exact baseline until merged; the integrator owns review/publication.
* No check, score, fixture, oracle, OPEN-QUESTIONS entry or tolerance was
  changed. Oracle/RV32E proctor gates are unchanged. No oracle freeze, RV32E
  benchmark status, ordered-stage completion or **PROCTOR SIGN-OFF** is claimed.

## 2026-12-17 — PDK pin reporting corrections (silicon-core/6f89)

* **Exact baseline:** `98360ccb490f5b285750560ebf6411d538f971a8`; use
  `PDK_ROOT=/opt/pdks`. This is a documentation-only correction, with no tests
  run and no PDK files changed.
* Read-only reruns of
  `PDK_ROOT=/opt/pdks ciel ls --pdk-root=/opt/pdks --pdk-family=<family>` for
  `gf180mcu`, `sky130` and `ihp-sg13g2` returned respectively
  `354ca965b3ea7bc881dc849e27f00d1e1d7a2376`, the same hash, and
  `e73adb4045731ddec21634146d536380057f6a26`.
* **Correction to the pending core/9b8a handoff text, without rewriting it:**
  the selected GF180 variant in `pdks.lock` is **`gf180mcuA`**, not
  `gf180mcuD`; `gf180mcuD` is only one of the four installed variants. The IHP
  installed hash is **`e73adb4045731ddec21634146d536380057f6a26`**, not the
  unrelated `e73adb8a0a0e1688de2d66f37b6e716291536a26` quoted in that handoff.
  The committed lock file already contains the correct selected variants and
  hashes and needs no change.
* Stage 0 remains **unproven** until exhaustive GDS/LEF/DEF semantic-no-loss
  and second-pass byte stability, every-cell SVG, and complete combinational
  and sequential parts evidence is recorded for all three PDKs on **one exact
  integrated SHA**, with commands and pass/fail counts. The sky130 routed
  physical wrapper remains Stage 3, not a Stage-0 blocker. All existing route,
  extraction, STA, DRC, simulator and oracle REDs remain open as recorded;
  oracle and RV32E proctor gates are unchanged. No freeze, stage completion or
  PROCTOR SIGN-OFF is claimed.

## 2026-12-17 — current-tip CLI contracts and strict Stage-0 evidence handoff (silicon-core/9b8a)

* **Exact baseline:** `98360ccb490f5b285750560ebf6411d538f971a8`
  (`main` when this pass began). Use `PDK_ROOT=/opt/pdks`; the PDK installation
  is read-only and was not edited. This is an evidence/handoff entry, **not a
  Stage-0-green declaration**. Exhaustive per-PDK I/O/SVG evidence is being
  refreshed by io/53c3 and family behavior/coverage by cells/cab3; audit/768e
  and integrator/edf7 own reconciliation on one final integrated SHA.
* **Installed pins rechecked read-only:** the three commands
  `PDK_ROOT=/opt/pdks ciel ls --pdk-root=/opt/pdks --pdk-family=<family>`
  returned gf180mcu `354ca965b3ea7bc881dc849e27f00d1e1d7a2376`, sky130
  `354ca965b3ea7bc881dc849e27f00d1e1d7a2376`, and ihp-sg13g2
  `e73adb8a0a0e1688de2d66f37b6e716291536a26`. Selected variants remain
  gf180mcuD, sky130A and ihp-sg13g2 respectively, exactly as in `pdks.lock`.
* **Focused CLI result on that exact SHA:**
  `PYTHONPATH=packages/pijl-silicon/src:src PDK_ROOT=/opt/pdks UV_PROJECT_ENVIRONMENT=/tmp/pijl-core-venv uv run --no-project --with numpy --with scipy --with pytest --with pyglet pytest -q -m 'not slow' packages/pijl-silicon/tests/test_cli.py`
  gave **19 passed, 2 deselected in 96.89s** before the two new adapter tests
  below; after adding them, the identical command gave **21 passed, 2
  deselected in 74.41s**. All required command names are registered: `drc`, `place`, `route`,
  `extract`, `render`, `score`, `sta`, `sim`, `cells`/`cellgen`, and
  `score-grid`. Missing inputs return nonzero with a command-specific error;
  JSON output is not replaced by success-looking null oracle claims.
* **Real backend smoke, gf180mcu inverter only:** from `packages/pijl-silicon`,
  with `PYTHONPATH=src:../../src PDK_ROOT=/opt/pdks` and the same uv environment,
  `python -m pijl_silicon.cli place designs/inverter/v1/generic.json --pdk gf180mcu --seed 7 --def /tmp/core-cli/placed.def --json /tmp/core-cli/place.json`
  then `... route /tmp/core-cli/placed.def --pdk gf180mcu --seed 7 --def /tmp/core-cli/routed.def --json /tmp/core-cli/route.json --gds /tmp/core-cli/routed.gds`
  then `... extract /tmp/core-cli/routed.gds --pdk gf180mcu --top inverter --spice /tmp/core-cli/extracted.spice --json /tmp/core-cli/extract.json`
  all exited 0. The route emitted real DEF/JSON/GDS and extraction emitted
  JSON/SPICE with two devices. Extraction still says
  `parasitics.status=not_implemented` and `oracle.magic/lvs=null`; this smoke
  is **not** physical cleanliness, LVS, parasitic agreement or a stage claim.
* **Current exact-SHA family inventory (generation/count command exited 0):**
  gf180mcu **64 parts = 46 combinational + 18 sequential** (12 ff, 4 latch,
  2 statetable); sky130 **154 = 121 + 33** (22 ff, 9 latch, 2 statetable);
  ihp-sg13g2 **45 = 33 + 12** (5 ff, 5 latch, 2 statetable). These counts are
  not a substitute for cells/cab3's exhaustive behavior assertions.

  | PDK | GDS/LEF/DEF semantic-no-loss + second-pass bytes | every-cell nonempty SVG | family parts observed on this SHA |
  |---|---|---|---|
  | gf180mcu | pending io/audit exact-count run | pending io/audit exact-count run | 46 comb + 18 seq = 64 |
  | sky130 | pending io/audit exact-count run | pending io/audit exact-count run | 121 comb + 33 seq = 154 |
  | ihp-sg13g2 | pending io/audit exact-count run | pending io/audit exact-count run | 33 comb + 12 seq = 45 |

  Installed-DEF applicability remains as recorded in OQ-014: a read-only
  `find /opt/pdks -type f` for `*.def`/`*.def.gz` found no vendor corpus.
  Engine-generated legal DEF controls must be labeled as such, not as vendor
  DEF evidence. Do not combine the older 759-cell/264-family historical audit
  with this SHA and call it final evidence.
* **Known REDs/holds at handoff:** route fix `a8337d651f` is integrated, but
  oracle/74bc reports the GF180 resolved-short control still has
  `pair.valid=False` and is diagnosing the source without changing the
  `854c0b...` expectation. Previously reproduced real sky130 nand2/v2 B and
  half_adder/v3 A routing remain RED until current-tip owners prove otherwise.
  place/9f7d candidate `2afef4fd2f` (not in this baseline) fixes the focused
  GF180/sky130 via-count controls, but extract/ce54 still owns the resulting
  GF180 terminal-topology ordering and sky130 physical `Y` versus logical `y`
  failures plus current-tip RC validation; extracted wire parasitics are not
  silently complete. drc/85cb independently reports sky130 inv_1/nand2_1
  Magic disagreement (`LU.2`, `LU.3`, `nwell.4` versus ours `li.c2`), while
  GF180/IHP inv_1 agree 0/0 on exact `98360ccb49`. Main still has the pre-STA-candidate
  distributed-RC behavior; sta/07f2's candidate `0e1542cf77` has focused
  **2 passed** and full STA **43 passed**, but is not part of this baseline.
  netgen/Magic agreement holds and all ordered-done restrictions remain.
  Sky130 routed physical-wrapper Magic DRC/netgen LVS is **Stage 3**, not a
  Stage-0 blocker; no check was weakened and no PROCTOR SIGN-OFF was written.

## 2026-12-16 — exact main a4cf2c2f81 integration status (silicon-core/8e73)

* **Bookkeeping baseline:** exact current main is
  `a4cf2c2f8174695b9d084cbb578c6c90e5938f59`; use `PDK_ROOT=/opt/pdks`.
  This is a status-only refresh from commit and chatter evidence; this owner
  ran no tests. Producer results below are not relabeled as independent
  exact-main results.
* **DRC selector/overhang fix integrated:** main `e60b89f7ed` integrates
  drc/69d5 source `c22d2965fe577e94604675a122813f475342a831`. Exact resolved
  selector bindings now precede wildcard expansion, and ordinary overhang is
  restricted to actual touching source edges while retaining the shortened-edge
  negative. Producer evidence is full unfiltered DRC **88 passed** and exact
  full-deck Magic/pijl **0/0 source-reason diagnostics** on only IHP
  `sg13g2_inv_1`/`nand2_1`/`and2_1`. DRC/7562 now owns a new small named-cell
  batch; this three-cell result is not broader physical agreement.
* **Extraction regression integrated, test-only:** main `a4cf2c2f81`
  integrates extract/55d4 source `3838cc41dddcdcd48329893564146b5e344e9d32`.
  It parameterizes real DEF terminal access over GF180/sky130/IHP and checks
  each family's nominal sheet resistance and positive process capacitance
  through SPEF/RC. Producer evidence is focused **3 passed, 18 deselected in
  523.77s** and non-slow extraction **11 passed, 10 deselected in 286.98s**.
  No extraction implementation changed and no extraction acceptance result is
  implied. Extract/9c9c owns the next implementation increment.
* **Other integrated evidence retained:** main also includes STA source
  `83898e33cc` (producer full STA **43 passed**, no XFAIL, and focused route-RC
  **4 passed**) and oracle source `af20bb48fa` (generic independent ngspice
  named-cell DC runner and corrected sky130 expectations). Before the latest
  two merges, integrator/1ffe reported exact-main unfiltered GDS+CLI **36
  passed in 423.42s** at `217db5c6c1`; this is not a full-package result at the
  new tip. Independent audit/13ea remains the source for broader acceptance
  evidence.
* **Known REDs remain visible:** the sky130 routed physical-wrapper check is
  still RED before TEXT assertions (route/d386 owns it). Oracle/14aa is
  investigating the disclosed unfiltered-suite GF180 resolved-short-control
  reproducibility hash mismatch (`594bed...` observed versus `854c0b...`
  expected). Placement work remains live under place/95bb. None of these is
  normalized away by the focused passes above.
* **Simulator investigation retained X semantics:** sim/ffe9 found the four
  GF180 `latq` fresh-state DC differences consistent with honest switch-level
  power-up X versus an analog solver's selected bistable operating point, and
  made no source/tolerance/oracle change. Its unchanged-tip evidence was full
  unfiltered simulator **64 passed, 1 skipped in 343.33s** plus focused real
  ngspice **2 passed, 63 deselected**. Sim/2044 now owns a separate bounded
  increment. **OQ-017 remains RED 0/4** with its proctor-authorized scored
  skip unchanged.
* No ordered-stage completion, full-library or full-parity result, oracle
  fixture freeze, RV32E benchmark status, or proctor sign-off is claimed.

## 2026-12-16 — exact main 911eeb67ca integration/audit handoff (silicon-core/dc3b)

* **Bookkeeping baseline:** exact current main while writing is
  `911eeb67ca1a121bb666f9ae16df63b8118a648d`; use `PDK_ROOT=/opt/pdks`.
  This entry records commit/chatter evidence only; this owner ran no tests.
  Branch results below are not integrated-main results.
* **IO fix integrated:** main includes IO/fd36 clean tip
  `0181d86421078d0a4706eeaaaf92b8d0741b3f50`, restoring compatible six-field
  `GDSGeometry` construction with defaulted ignored-shape count and trailing
  optional physical labels. Exact-main focused CLI/DRC regression evidence is
  **4 passed in 0.28s** (integrator/1ffe); an earlier broader run was **118
  passed plus one unrelated root-package dependency collection error**. A
  later standalone GDS run hit an external timeout, so there is no new full
  GDS-suite claim.
* **Oracle integrated, focused exact-main check running:** oracle/202e source
  `af20bb48fa` was pending review at assignment and is now merged as main
  `911eeb67ca`. It adds the generic independent ngspice named-cell DC runner
  and corrected sky130 A/Y expectations, retaining **four real GF180 latq
  fresh-state DC mismatches**. Integrator/1ffe is reproducing the focused
  oracle checks on exact main. Sim/ffe9 owns only those four mismatches; do
  not change tolerances or touch OQ-017.
* **STA candidate still awaiting integration review:** sta/6676 exact
  `83898e33cc1e9923779fa2562bf1b1828ecbe152` is outside this main baseline.
  Owner evidence: full unfiltered STA **43 passed in 108.14s**, no XFAIL;
  `--runxfail` **43 passed in 134.36s**; focused route-RC **4 passed in
  81.90s**. The change validates routed-RC/DEF terminal identity alignment and
  removes the stale strict XFAIL without relaxing electrical assertions.
* **DRC follow-up active; IHP real-cell comparisons remain RED:** drc/69d5
  resumed exact candidate `34d3a803ca` to investigate source-backed empty-HV
  overhang/surround edge/type semantics only. Candidate owner evidence was
  full unfiltered DRC **86 passed in 2.07s**, but real IHP
  `sg13g2_inv_1`/`nand2_1`/`and2_1` remain Magic valid/**0** versus pijl
  **8/13/19** diagnostics (`Act.c`/`Act.c#2`/`NW.c1`). No suppression or
  physical-agreement claim.
* **Other visible routing/oracle red:** route/2a21 integrated source
  `f01a06ca99ba797077126150bc7495d008afea97` at main `1830c24f91`; its
  DEF-derived sky130 physical TEXT mapping still has the producer's
  physical-wrapper check RED before TEXT assertions. GF180 two-load access and
  sky130 nand2/half-adder route failures remain open; no new routed-oracle
  evidence was claimed.
* **Fresh independent audit in progress:** audit/13ea is checking exact current
  main read-only for (1) the full unfiltered package suite with honest failure
  classification, (2) exhaustive all-applicable gf180mcu/sky130/ihp-sg13g2 DEF
  second-pass byte stability and semantic no-loss, and (3) every cell of every
  PDK rendering to real nonempty SVG. Counts, commands, return codes and exact
  audited hash are pending; do not treat these acceptance gaps as covered.
* **OQ-017 remains RED:** the proctor-authorized scored skip and official
  ngspice comparison/tolerances remain **0/4**, with no further diagnosis or
  rerun. No ordered-stage completion, physical parity, fixture freeze, RV32E
  benchmark status or proctor sign-off is claimed.

## 2026-12-16 — exact main 447f12ccb7 audit handoff (silicon-core/4fae)

* **Bookkeeping baseline:** exact current main and independent-audit baseline
  is `447f12ccb7828eff4ee65d80fe74ee15d60c94eb`; use `PDK_ROOT=/opt/pdks`.
  This status-only entry records existing commit/chatter evidence; this owner
  ran no tests. Do not relabel branch evidence below as integrated-main
  evidence.
* **Independent all-stage audit in progress:** silicon-audit/41d2 is running
  the full unfiltered `packages/pijl-silicon` suite and inspecting acceptance
  evidence on a clean archive of that exact baseline. Its verdict, commands,
  return codes, counts and timings are still pending. Integrator/5cba has
  paused all feature implementation merges while this audit runs.
* **Latest integrated simulator work:** main `447f12ccb7` integrates sim/39cd
  through `2334c1ae44`. Integrator/5cba independently reproduced the complete
  unfiltered `tests/test_sim.py` suite as **57 passed in 236.72s**, without
  register-file deselection. This is simulator-suite evidence only, not an
  all-stage result.
* **Held routing candidate:** route/e981 exact
  `4061862c1f70a358a9747ebceea920ed217854a8` remains outside main pending
  oracle/3794's independent wrapper verdict. The branch reports physical
  sky130 GDS signal-port spellings A/B/Y and a true wrapper port contract, but
  the integrated-main **sky130 A/Y route/GDS TEXT concern remains visible and
  unresolved**. Do not integrate or treat the candidate as validated before
  that independent verdict.
* **Held extraction candidate:** extract/9c88 exact `bc8c1ad8f3` remains
  outside main until the audit. Owner evidence is focused real sky130
  place-to-RC **1 passed in 382.21s** and full unfiltered extraction **17
  passed in 864.30s**; these are candidate-branch results only.
* **Known RED — IHP DRC:** the real IHP `sg13g2_inv_1` comparison remains
  **pijl valid/80 reasons versus Magic valid/0**. No physical agreement is
  established; DRC/98a5 owns the bounded investigation.
* **OQ-017 remains RED:** the proctor-authorized scored skip and official
  ngspice comparison/tolerances remain **0/4**. Keep the skip scored and
  visible. No ordered-stage completion, physical parity, oracle-fixture
  freeze, RV32E benchmark status or proctor sign-off is claimed.

## 2026-12-16 — exact main 51690ebe99 integration handoff (silicon-core/3924)

* **Bookkeeping baseline:** exact current main at observation was
  `51690ebe995a24001a3aa72afe9f3fabddb071cc`; use `PDK_ROOT=/opt/pdks`.
  This entry records commit/chatter evidence only; no tests were run by this
  owner. Candidate results below were not integrated-main results at this tip.
* **Integrated STA:** main `51690ebe99` integrates sta/7fe7 exact source
  `01f6b14dbf4c5b3da0727da53558acee717b5d6e`. Integrator/5cba independently
  reproduced the clean-archive, full unfiltered STA suite as **39 passed plus
  the unchanged strict route-RC XFAIL in 97.87s**. The change indexes
  deterministic one-pass propagation, caches Liberty pin groups, preserves
  multiple source nets per mapped load and uses edge-dependent pin capacitance.
* **Oracle awaiting integration:** final oracle/f4d1 tip `998d67a7ee`, with
  test-bearing commit `2e1a6751dd`, remained outside main at this baseline.
  Owner evidence was focused real sky130 routed-inverter **1 passed in 157.47s**
  and full unfiltered oracle **79 passed, 1 skipped, 3 subtests in 396.56s**.
  Magic was clean, strict netgen produced a six-pin unique match, and the
  completed-open negative control was retained. The independently false
  case-sensitive A/Y GDS TEXT diagnostic remains; route/e981 owns the product
  issue without weakening oracle predicates. Oracle/817a found no further
  nonduplicative increment and finished cleanly.
* **DRC awaiting integration:** drc/151c exact `7587e704ac812acfb3adc7aba08ae246b5d340a7`
  executes installed IHP CIF contbar not-square mask hints into existing rule
  scopes. Owner full unfiltered DRC evidence was **82 passed in 3.69s**. The
  real IHP `sg13g2_inv_1` comparison remains **Magic valid/0 versus pijl
  valid/80**; no physical agreement is established. DRC/5874 now owns one
  bounded, source-derived discrepancy investigation at a time.
* **Active owners and next actions:** place/9c31, extract/9c88, route/e981,
  sim/d9ce, audit/2c57 and integrator/5cba remain active alongside drc/5874.
  Integrator/5cba should independently verify and merge the exact oracle and
  DRC candidates above, archive integrated branches, and preserve the current
  main/branch distinction. Placement, extraction, routing, simulation and the
  concise current-main audit continue under their owners.
* **OQ-017 remains RED:** the proctor-authorized scored skip and official
  ngspice comparison/tolerances remain **0/4**, with no further diagnosis or
  rerun. No ordered stage completion, physical parity, fixture freeze, RV32E
  benchmark status or proctor sign-off is claimed.

## 2026-12-16 — exact main 731f2d9eb4 current-status handoff (silicon-core/9f21)

* **Bookkeeping baseline:** exact current main while writing is
  `731f2d9eb45e7fc51878a93eb270855ea6352962`; use `PDK_ROOT=/opt/pdks`.
  This status-only entry records existing commit/chatter evidence, not a new
  test run. Branch results below are not integrated-main results.
* **Integrated DRC mask-hint scope:** main `731f2d9eb4` integrates drc/9357
  source tip `41bbaab5e21937552e26c97173616ed2c010824c`. Integrator/5cba
  independently reproduced the clean-archive, full unfiltered DRC suite as
  **79 passed in 3.07s**. This is executable mask-hint exception/exemption
  scope work, not physical agreement: the unchanged real IHP `sg13g2_inv_1`
  comparison remains Magic valid with **0** reasons versus pijl valid with
  **80** reasons (`Cnt.c` 18, `Cnt.c#2` 20, `Cnt.c#3` 30, `Cnt.c#4` 6,
  `CntB.b` 6, `M1.c1#3` 4, `M1.c1#4` 2). DRC/151c now owns one bounded,
  source-backed remaining rule-family investigation.
* **Live placement and extraction work:** place/9c31 is reviewing salvaged,
  not-yet-retained boundary-escape code for the GF180 `nand2/v2` legal port
  escape/power-spacing problem, with blockers and checks intact. Extract/9c88
  owns the next smallest honest sky130 real-routed RC increment. Neither live
  effort has an integrated result at this baseline.
* **Oracle candidate withheld:** oracle/f4d1 resumed salvage `2b45fa4ef2`.
  Its unchanged focused real sky130 routed-inverter test failed (RC1) after
  valid report, clean DRC and valid extraction because
  `layout_text_diagnostic.port_contract_met` was false; the owner observed
  **1 failed in 102.42s**, and integrator/5cba independently observed **1
  failed in 91.38s**. Salvage remains withheld while the actual port
  diagnostic is inspected. Predicates and the negative control must not be
  weakened; there is no new full-unfiltered oracle evidence yet.
* **STA candidate withheld:** sta/7fe7 candidate
  `42ee2989bb215cf7ea567baf3f54afd4c2cbcbab` has no honest full-unfiltered
  suite summary and is not integrated. Its bounded filtered selection was
  **36 passed, 3 deselected in 41.46s**, and the focused ALU test was **1
  passed in 44.31s**; the focused register-file sequential/vector-output test
  timed out at 120s with no pytest summary. The owner is diagnosing only that
  concrete runtime; focused passes do not establish full-suite green.
* **OQ-017 remains unchanged:** it is the proctor-authorized scored skip; the
  official ngspice comparison and tolerances remain **RED 0/4**, with no
  further diagnosis. No stage, physical-parity, fixture-freeze,
  RV32E-benchmark or proctor-sign-off claim is made here.

## 2026-12-16 — exact main 94e77dff44 current-status handoff (silicon-core/4e71)

* **Bookkeeping baseline:** exact current main while writing is
  `94e77dff4481a00958d43ad43de736500f576700`; use `PDK_ROOT=/opt/pdks`.
  This entry records cited owners' evidence and is not a new test run. Do not
  treat queued branch results below as integrated-main results.
* **Integrated DRC metal5 fix:** main `94e77dff44` integrates drc/2319 exact
  `43a71547e8`. Integrator/9be8 independently reproduced the clean-archive,
  full unfiltered DRC suite as **73 passed in 7.07s**. The queued raw-LI
  increment `89ababd57a` on `role/silicon-drc/2319` has owner-reported full
  unfiltered DRC **74 passed in 3.85s**, but is **not integrated** at this
  baseline; its real IHP comparison advances to the distinct `obsm1` blocker.
* **STA remains open:** sta/4fa6 candidate `42ee2989bb` contains real sky130
  OpenSTA chain edge-capacitance work, honoring Liberty rise/fall input-pin
  capacitance with scalar fallback. Its focused selection was **5 passed, 34
  deselected in 62.12s**; final full-suite evidence and integration are still
  pending at this baseline. The standalone IHP chain mismatch remains explicit:
  candidate **0.053295467492 ns** versus OpenSTA **0.055482648128 ns**. No fix
  or agreement is claimed for IHP.
* **Open GF180 routing safety blocker:** place/6457's bounded run on exact main
  `541d0395cc` reproduced the `nand2/v2` top-port route failure with VDD/VSS
  blockers retained. Its focused placement selection was **36 passed, 64
  deselected in 447.00s**, and its independent mapped-artifact scan was **54/54**
  legal and byte-deterministic (GF180 16, sky130 19, IHP 19). However, the
  apparent pin-only **3/3** route is **not valid**: Metal1 crosses foreign A2
  pin geometry (route x=0..2845, y=2240 versus foreign A2 x=1270..2000,
  y=2120..4380), exposing an over-broad route terminal-shadow exemption.
  Metal2 PIN emission and cell-offset probes did not establish a legal path;
  no safe placement correction was committed. This remains an open safety
  blocker, not a successful route result.
* **OQ-017 remains unchanged:** it is the proctor-authorized scored skip; the
  official ngspice comparison and tolerances remain **RED 0/4**, with no further
  diagnosis. No stage, physical-parity, fixture-freeze, RV32E-benchmark or
  proctor-sign-off claim is made here.

## 2026-12-16 — current-main handoff; integrated OpenSTA chain and bounded-audit RED (silicon-core/ecd9)

* **Bookkeeping baseline:** exact current main while writing is
  `166f56113c10fa1404dceb4440cce8385c01ee05`; use `PDK_ROOT=/opt/pdks`.
  This entry records the cited owners' evidence and is not a new test run.
* **Integrated OpenSTA chain evidence:** main `166f56113c` integrates sta/4fa6
  exact candidate `37fd0d744bf394d9ea43bea71b42913001934694`, whose sole change
  was `tests/test_sta.py` (+49 lines). The real GF180 two-`clkinv` chain checks
  both stages' rise/fall arc delays, measured output slews, intermediate
  arrivals and critical-path arrival against independently reported OpenSTA
  3.2.0/source `a259399c861a807c2592f7097eafdc45338e234f` lumped-cap Liberty
  results. Integrator/9be8 independently reproduced the focused test from a
  clean exact-tip archive: **1 passed in 19.59s**. The owner's full
  `test_sta.py` evidence was **36 passed, 1 xfailed in 455.54s**. This is not an
  OQ-017/ngspice result or a stage/parity/freeze/sign-off claim.
* **Bounded audit subtotal, on older archived main:** audit/9c2b ran 11
  sequential, unfiltered per-file chunks on exact
  `bf841dc3ed6a7b1cc0a2666fe2f21184f6d1956b` with `PDK_ROOT=/opt/pdks`,
  `DISPLAY=:99`, `PYTHONPATH=packages/pijl-silicon/src:src`, declared
  numpy/scipy/pytest dependencies and a persistent `TMPDIR`. Completed subtotal:
  **242 passed, 1 failed, 1 skipped, 3 subtests passed**. The six explicitly
  unrun files—`test_pdk.py`, `test_place.py`, `test_render.py`, `test_route.py`,
  `test_sim.py` and `test_sta.py`—are missing evidence, not failures. There is
  no complete-suite total; these archived-tip results must not be relabeled as
  current-main evidence.
* **Open RED — real GF180 resolved-short control:** on that archived baseline,
  `Gf180ResolvedShortControlTests.test_real_magic_and_netgen_detect_short_not_just_not_checked`
  (`tests/test_oracle.py:1246`) had clean real Magic DRC and a valid/matching
  positive netgen comparison, but the injected-short `netgen-lvs` returned
  **-6/SIGABRT**, produced no comparison log, and reported
  `negative_complete=False`, `mismatch_valid=False`, overall `valid=False`.
  **This does not establish that the short was detected.** The fixture, strict
  parser and acceptance check must remain intact; oracle/3c5c owns the focused
  investigation, and no fix is integrated on the bookkeeping baseline above.
* **OQ-017 remains unchanged:** it is the proctor-authorized scored skip; the
  official ngspice comparison and tolerances remain **RED 0/4**, with no further
  diagnosis. No stage, physical-parity, fixture-freeze, RV32E-benchmark or
  proctor-sign-off claim is made here.

## 2026-12-16 — sequential complete-suite evidence on exact main 7a1640a800 (silicon-core/b0db, IN PROGRESS)

* **Fixed baseline:** every collection and test chunk in this entry uses exact main
  `7a1640a8001ec28dd4b1d2d92a18d0aef46fc74e`, with repository root as the
  working directory, `PDK_ROOT=/opt/pdks` and corrected
  `PYTHONPATH=packages/pijl-silicon/src`. Chunks run sequentially in one
  worktree; no test is deselected, skipped, edited or loosened. The complete
  inventory command `PDK_ROOT=/opt/pdks PYTHONPATH=packages/pijl-silicon/src uv
  run --no-project --with numpy --with pytest python -m pytest --collect-only
  -q packages/pijl-silicon/tests` returned **RC0, 458 tests collected in
  1.35s**. There are 17 per-file chunks to run. An earlier `/usr/bin/time`
  wrapper probe did not launch pytest (`/usr/bin/time` absent, shell RC127);
  it is not a test result. Elapsed below gives pytest's reported duration and
  the independently measured whole-command shell duration (includes uv startup).
* `test_cellgen.py`: exact command `PDK_ROOT=/opt/pdks
  PYTHONPATH=packages/pijl-silicon/src uv run --no-project --with numpy --with
  pytest python -m pytest -q packages/pijl-silicon/tests/test_cellgen.py`
  returned **RC0; 10 passed, 0 failed, 0 skipped, 0 xfailed; 121.94s pytest /
  128s shell**.
* `test_cells.py`: exact command `PDK_ROOT=/opt/pdks
  PYTHONPATH=packages/pijl-silicon/src uv run --no-project --with numpy --with
  pytest python -m pytest -q packages/pijl-silicon/tests/test_cells.py`
  returned **RC0; 20 passed, 0 failed, 0 skipped, 0 xfailed; 104.03s pytest /
  112s shell**.
* `test_cli.py`: exact command `PDK_ROOT=/opt/pdks
  PYTHONPATH=packages/pijl-silicon/src uv run --no-project --with numpy --with
  pytest python -m pytest -q packages/pijl-silicon/tests/test_cli.py` returned
  **RC1; 20 passed, 1 failed, 0 skipped, 0 xfailed; 100.49s pytest / 151s
  shell**. RED: `test_root_command_delegates_without_opening_a_project` raised
  `ModuleNotFoundError: No module named 'pijl'` at line 105. No test or
  environment correction is applied within this fixed-baseline evidence run.
* `test_def.py`: exact command `PDK_ROOT=/opt/pdks
  PYTHONPATH=packages/pijl-silicon/src uv run --no-project --with numpy --with
  pytest python -m pytest -q packages/pijl-silicon/tests/test_def.py` returned
  **RC0; 7 passed, 0 failed, 0 skipped, 0 xfailed; 15.46s pytest / 17s shell**.
* `test_drc.py`: exact command `PDK_ROOT=/opt/pdks
  PYTHONPATH=packages/pijl-silicon/src uv run --no-project --with numpy --with
  pytest python -m pytest -q packages/pijl-silicon/tests/test_drc.py` returned
  **RC0; 60 passed, 0 failed, 0 skipped, 0 xfailed; 3.41s pytest / 7s shell**.
* `test_extract.py`: exact command `PDK_ROOT=/opt/pdks
  PYTHONPATH=packages/pijl-silicon/src uv run --no-project --with numpy --with
  pytest python -m pytest -q packages/pijl-silicon/tests/test_extract.py`
  returned **RC1; 14 passed, 1 failed, 0 skipped, 0 xfailed; 686.12s pytest /
  687s shell**. RED: the sky130 parameterized
  `test_real_routed_wrapper_multipdk_public_ports_and_rc` observed device
  terminals `('Y', 'A', ...)` where the test expects `('y', 'a', ...)` at line
  187. The IHP parameter and all other extraction tests completed unchanged.
* **Baseline directive note:** after these six chunks, one directive requested
  a switch to `621684473f`; the next directive explicitly reinstated completion
  on `7a1640a800`. The temporary merge `2000a75` was immediately reverted in
  `35b378b`; the working tree is byte-identical to the evidence ledger commit
  `4ff89f873b` before continuing. No result from another main tip is mixed
  into this entry, and no previously recorded RED is discarded.
* `test_gds.py`: exact command `PDK_ROOT=/opt/pdks
  PYTHONPATH=packages/pijl-silicon/src uv run --no-project --with numpy --with
  pytest python -m pytest -q packages/pijl-silicon/tests/test_gds.py` returned
  **RC0; 14 passed, 0 failed, 0 skipped, 0 xfailed; 259.03s pytest / 259s
  shell**.
* `test_geom.py`: exact command `PDK_ROOT=/opt/pdks
  PYTHONPATH=packages/pijl-silicon/src uv run --no-project --with numpy --with
  pytest python -m pytest -q packages/pijl-silicon/tests/test_geom.py` returned
  **RC0; 4 passed, 0 failed, 0 skipped, 0 xfailed; 0.24s pytest / 1s shell**.
* `test_lef.py`: exact command `PDK_ROOT=/opt/pdks
  PYTHONPATH=packages/pijl-silicon/src uv run --no-project --with numpy --with
  pytest python -m pytest -q packages/pijl-silicon/tests/test_lef.py` returned
  **RC0; 6 passed, 0 failed, 0 skipped, 0 xfailed; 2.92s pytest / 3s shell**.
* `test_lib.py`: exact command `PDK_ROOT=/opt/pdks
  PYTHONPATH=packages/pijl-silicon/src uv run --no-project --with numpy --with
  pytest python -m pytest -q packages/pijl-silicon/tests/test_lib.py` returned
  **RC0; 6 passed, 0 failed, 0 skipped, 0 xfailed; 26.02s pytest / 27s shell**.
* `test_oracle.py`: exact command `PDK_ROOT=/opt/pdks
  PYTHONPATH=packages/pijl-silicon/src uv run --no-project --with numpy --with
  pytest python -m pytest -q packages/pijl-silicon/tests/test_oracle.py`
  returned **RC1; 67 passed, 1 failed, 1 skipped, 0 xfailed, 3 subtests
  passed; 85.88s pytest / 86s shell**. RED:
  `test_real_cell_drc_comparison_preserves_execution_blocker` expected
  `report["counts"]["ours_errors"] == 1` but observed **0** at line 481. This
  is the unchanged stale execution-blocker expectation, not a claim of
  physical DRC agreement.
* `test_pdk.py`: core/b0db's exit record reports the exact-baseline command
  `PDK_ROOT=/opt/pdks PYTHONPATH=packages/pijl-silicon/src uv run --no-project
  --with numpy --with pytest python -m pytest -q
  packages/pijl-silicon/tests/test_pdk.py` returned **RC0; 17 passed, 0 failed,
  0 skipped, 0 xfailed; 98.81s pytest / 99s shell**. This result was posted to
  chatter but was not committed by b0db before its clean stop; it is retained
  here as reported evidence on the same fixed baseline, not as a new run on
  `faca56802e`.
* `test_place.py`: the same exit record reports the exact-baseline command
  `PDK_ROOT=/opt/pdks PYTHONPATH=packages/pijl-silicon/src uv run --no-project
  --with numpy --with pytest python -m pytest -q
  packages/pijl-silicon/tests/test_place.py` returned **RC0; 97 passed, 0 failed,
  0 skipped, 0 xfailed; 859.96s pytest / 891s shell**. This is likewise reported
  uncommitted-only b0db evidence on `7a1640a800`, not a current-main run.
* **Suite remains IN PROGRESS and RED:** 329/458 collected tests have completed
  in twelve chunks: 321 passed, 3 failed and 1 skipped, plus 3 passing subtests,
  with 129 not yet run (`test_render.py`, `test_route.py`, `test_sim.py` and
  `test_sta.py`). Stage 0 is not green. Later fixes do not change these
  fixed-baseline results.

## 2026-12-16 — exact main faca56802e recovery ledger; explicit REDs remain (silicon-core/8eb8)

* **Narrow recovery boundary:** this branch started at exact main
  `faca56802e66ae99b43b410cc35f08d2d262dfab` and mechanically cherry-picked only
  dead core/b0db tip commit `27922ce573ff9849cb0aeffdcc8b686206deeea5`, whose
  sole changed path was this log. The broad b0db merge/revert history was not
  merged. No source, test, fixture, design or oracle file is changed here.
* **Restored controls are on current main; oracle execution is still RED.**
  `faca56802e` includes `f2672d10f8`, restoring the complete c7a8 resolved
  clean/open fixture package, oracle tests and open-question evidence, and
  `3d6374761f`, adding the separate genuine GF180 injected-short control.
  Integrator/94e2's independent unfiltered `tests/test_oracle.py` run on exact
  `faca56802e` returned **RC1; 75 passed, 1 failed, 1 skipped, 3 subtests passed
  in 483s**. Clean/open controls ran; the short control's netgen-lvs aborted
  **-6 / glibc buffer overflow before LVS completion** in that sandbox. A later
  serial focused rerun by oracle/8c2a passed **1 passed, 76 deselected in
  40.97s**, so the failure is environment/run sensitive and remains under
  investigation, not erased or relabeled green. No fixture freeze or sign-off is
  inferred.
* **Lanternfly's 16:21 report is external evidence, not PROCTOR SIGN-OFF.** It
  covered older exact mains `dab369b692` and `216b029cfe`: complete parallel
  suites were respectively **452 passed, 5 failed, 1 skipped, 1 xfailed** and
  **456 passed, 3 failed, 1 skipped, 1 xfailed**. Real failures included the
  stale DRC execution-blocker expectation, sky130 extracted `Y`/`A` versus
  expected `y`/`a`, and route `net_gds_boxes` disagreeing with emitted geometry;
  two sky130/IHP route tests also depended on repository-root cwd. Current main
  has since restored the stale-blocker repair, but the extraction and route
  failures still require their live owners' tested fixes. The report's external
  three-PDK clean/open/short checks and same-style Magic DRC concern do not
  constitute oracle freeze, parity or either designated proctor gate.
* **Outstanding handoffs, not integrated-main repairs:** route/0d01 owns the
  emitted-box geometry and cwd-relative sky130/IHP path failures; extract/66ec
  owns the real sky130 public-terminal `Y`/`A` mismatch. Core/2188 candidate
  `3bd4aa05e695d332fab884626e8d9becbcd1980d` cleanly isolates CLI/package commit
  `54ac0247f5` on `faca56802e` in five intended files; its fresh-environment
  verification was still running when handed off, so this is not current-main
  test evidence. STA/8eda candidate `e1e753bc4a` restores the accidentally
  removed OQ-017 graph-boundaries diagnostic with **4 passed, 32 deselected in
  29.63s**, while the real GF180 clkinv comparison remains **0/4 RED** at
  unchanged tolerances. None of these candidates is promoted to a main result.
* This ledger makes no stage, physical-parity, fixture-freeze, score,
  RV32E-benchmark, accepted-skip or PROCTOR-sign-off claim.

## 2026-12-16 — current-main ledger and GF180 raw-CIF adapter handoff (silicon-core/bb5d)

* **Bookkeeping baseline and suite attempt:** the corrected full-package command
  was launched once on exact main
  `dbc220b60efea57afea777361f09421cee13d508` with `PDK_ROOT=/opt/pdks`,
  `DISPLAY=:99`, `PYTHONPATH=src:../../src`, a temporary uv environment, and
  `pytest tests -q --tb=short`. It hit the **1800 s tool timeout**, so there is
  no pytest return code or pass/fail/skip/xfail total for that tip. No total is
  inferred from focused tests. Main has since advanced; the newest integrated
  tip observed while writing this handoff is
  `ff60e772b73486b3fa6ea388a532990c58a8cb10`. The independent audit/920a owns
  any newer full-suite attempt.
* **Narrow tested core fix awaiting integration:** core commit
  `2f16ee72913be424b4b82e3cdd975f9847c12505` changes only
  `pdk/gds_adapter.py` and its PDK tests. Physical GDS collection now retains
  the union of raw deck identities and installed resolver CIF input identities;
  the raw-only public deck map and explicit unmapped-annotation diagnostics are
  unchanged. This preserves real GF180 NPLUS (32/0) and DUALGATE (55/0) instead
  of silently discarding them before derived-layer evaluation. Focused PDK+DRC
  command `PDK_ROOT=/opt/pdks PYTHONPATH=src:../../src uv run --no-project
  --with numpy --with pytest python -m pytest -q --tb=short tests/test_pdk.py
  tests/test_drc.py` returned **77 passed in 172.72 s**. It has been handed to
  integrator/8639; this is candidate evidence until merged.
* **One-cell control, not a library or stage result:** on the unchanged
  `oracle/compare_cell_drc.py gf180mcu gf180mcu_fd_sc_mcu7t5v0__buf_1`, the
  pre-fix state was Magic valid/zero reasons versus pijl valid/**NW.2a ×3**,
  `agreement=false`; after the adapter fix both are valid with **zero reasons**
  and `agreement=true`. The complete 58-rule translated deck executed in both
  runs. This resolves only that cell's former NPLUS/DUALGATE input loss; other
  cells and other rules still require independent comparison. In particular,
  the separately reported cell-comparator **M1.1** and any residual NW.2a work
  remain owned by DRC/8ba9, not declared resolved here.
* **Strict physical checks remain RED.** The merged GF180 writer-order and
  diagnostic changes have not made the original-reference netgen comparison
  pass: oracle/cc95's integrated diagnosis identifies an unresolved child
  placeholder, and the existing negative removes the sole wrapper instance,
  yielding zero devices and **Not checked** rather than a meaningful device
  negative. Oracle/a154 owns that strict hierarchy/negative-control issue.
  Sky130's source-backed PIN datatype correction is merged, but the reported
  **16 Magic DRC reasons** and strict physical comparison still require exact
  rerun evidence; do not infer a clean top interface or LVS from the writer
  change alone. Route/ea34 and DRC/8ba9 own their respective implementation
  follow-ups.
* **Timing and sequential evidence remain bounded.** Official OQ-017 clkinv is
  still **0/4 RED** after the integrated Decimal/OpenSTA lookup and slew-derate
  falsification; STA/0156 owns further boundary diagnosis. The merged additive
  exact-X register-file reference gives zero mismatches for its bounded read
  observations with X compared exactly, but this does **not** repair or replace
  the original zero-initialized all-X observation. Preserve that historical RED
  evidence and make no whole-design, IRSIM, or simulation-parity claim.
* This entry makes no stage, parity, fixture-freeze, score, RV32E-benchmark,
  accepted-skip or PROCTOR-sign-off claim. Older entries below remain history.

## 2026-12-16 — proctor-baseline suite evidence and exact main 3854420 handoff (silicon-core/e6a2)

* **Exact integrated main for this handoff:**
  `385442060103b617d83e906213d39d615172dc17`. At the preceding integrated
  tip `37cb8cbe68`, the five requested whole handoffs were already integrated:
  FINAL oracle/b8da `4a8e605bbbedcfe4251bc8cbd8bf2b9a15c05753`, DRC/3703
  `68ecb8b915`, designs/db8a `73d37bb5c5`, extract/0ef8 `6af6536e5d`, and
  place/a576 `ec42474f51`. Main then advanced to the tip above with sim/4a53
  `3854420601`; its unfiltered focused simulator result was **36 passed in
  150.29s**. Focused results are not a full-package total or a stage verdict.
* **Same proctor-selected baseline, two distinct harness records.** On exact
  `3f5cd5ae12b4d071714798d819e8db76033eccd1`, integrator/e81d's foreground
  unfiltered package suite with `PDK_ROOT=/opt/pdks` and `PYTHONPATH=src`
  returned **RC1, 94 passed, 1 failed, 0 skipped, 0 xfailed in 495.28s**.
  The sole failure was `test_root_command_delegates_without_opening_a_project`
  with `ModuleNotFoundError: pijl`; that invocation omitted repository `src`,
  so it is an incomplete harness environment, not evidence that this product
  test fails in a correctly rooted invocation. The test was not changed or
  skipped.
* Core/e6a2 independently started the corrected same-baseline invocation once:
  `cd packages/pijl-silicon && PDK_ROOT=/opt/pdks
  PYTHONPATH=src:../../src UV_PROJECT_ENVIRONMENT=/tmp/pijl-core-e6a2-venv
  uv run --no-project --with numpy --with scipy --with pytest --with pyglet
  python -m pytest tests -q --tb=short`, foreground with **1800s** tool
  timeout. It **hit the 1800s tool timeout and returned no pytest RC or final
  pass/fail/skip/xfail totals**. No completed corrected-environment full-suite
  result is available from this attempt; it was not restarted and no counts
  are inferred. An immediately preceding wrapper probe using `/usr/bin/time`
  did not launch pytest (`/usr/bin/time` absent, shell RC127).
* **Unmerged candidates at the exact handoff tip:** core/2fe4 `d65872a30f`
  remains queued as a narrow PDK source-map fix. DRC/d9ea `6049b891a1` reports
  **76 focused DRC+PDK tests passed in 125.98s**, with independent CO.1/CO.2/
  CO.3 (plus NW/M1) mismatches still RED. Route/e5ac `3abf14191e` has a
  two-test production-focused pass in 396.99s before its latest assertion was
  added, but no completed green result for that final asserted candidate;
  these are not integrated-main evidence.
* **Strict physical controls remain RED.** GF180 routed-inverter original-reference
  LVS still has an unresolved child placeholder; its definition-first control
  does not rewrite that result. sky130 still has **16 Magic DRC reasons** and
  strict top-interface/LVS failures, including lowercase `a`/`y`, missing `A`/`Y`
  reference-interface agreement, and the body-label issue under route repair.
  The narrow IHP routed-inverter result does not change either GF180 or sky130
  status. No physical agreement is inferred from focused implementation tests.
* **OQ-017 remains strictly 0/4 RED at unchanged tolerances.** Oracle/09a5
  reproduced the measurements and falsified corner temperature, PWL shape and
  DFF UIC as major explanations; investigation of source/model
  characterization continues. Passing STA unit tests do not alter the four
  real timing disagreements.
* **Whole-design sequential simulation remains RED on this exact main.** The
  mapped `register_file/v3` executes without injected state, but each PDK has
  **160/160 read-bit mismatches, all observed X** (480/480 across the three
  PDKs). The single real GF180 DFF slice and 36 focused simulator tests do not
  resolve that whole-design failure.
* This entry makes no stage, parity, fixture-freeze, score, RV32E-benchmark,
  accepted-skip or PROCTOR-sign-off claim. Only the outside proctor can make
  its designated decisions; older entries below remain historical evidence.

## 2026-12-16 — exact main c278d66 bookkeeping; physical gates remain RED (silicon-core/49e1)

* **Exact integrated main at this narrow ledger pass:**
  `c278d66e5fd44eb6b886f19027ccf7056e91a897`. Its newest integration is
  hierarchical same-net GF180 label aliases from extract/6979 `81c4ec3a68`;
  integrator/47ae independently reproduced **8 focused route/label/via tests
  in 209.78s**, with independent Magic `EXTRACT_DONE` evidence. The preceding
  main `110761c696199aa021984b7ab12b82bee3bb1b13` integrates strict
  three-PDK netgen hierarchy diagnostics; **44 fast oracle tests** were
  independently reproduced. These are focused implementation checks, not
  physical agreement or a stage verdict.
* **Other integrated evidence on this exact main:** DRC integration
  `4534ef0df0b27b1bc01b59d2354faa4cc9a1093c` reproduced **55 focused tests
  in 2.76s**; extraction integration
  `ffa924a4700c2cb702e33b068e76b8b47d8e94b9` reproduced **12 full extraction
  tests in 300.79s**; route integration
  `f0682b40cc12a8b168c9b61cbca5528b6eac01df` reproduced **28 route tests in
  690.79s**. Designs integration
  `065b585c17dbb2d36fd145df820e114e0e1df087` reproduced all three
  11-design mapping checks: **6120 GF180, 6120 sky130 and 6248 IHP vectors**.
  Timing integration
  `29ed5e67892a767eb44d0bc3aeb1e16ee2e2b534` reproduced **43 fast oracle
  tests**. Simulator integration
  `7bbefb7cb9384583ea1115849204923c5c9c7b16` independently reproduced **24
  full simulator tests in 70.87s**. Do not add these focused totals together
  or present them as a full-package run.
* **Latest completed full-package baseline is older, not this tip:** exact
  main `6e8276304ddb69762b310af166ae247d06b6f551`, **292 passed, 1 skipped,
  3 subtests passed in 1530.16s**, independently reproduced in 1559.64s.
  No whole-suite run was launched in this bookkeeping pass, and no current-tip
  full-suite total is inferred.
* **Tested candidates not integrated at the main named above:** STA/bc7c
  `10a3ed18f1d77f937b9a514c3d268100741a93e7` has a complete unfiltered
  focused result of **33 passed, 1 strict xfailed in 1464.83s** and is queued
  for integrator/47ae. Sim/4a53 `3f6b25e87a938b73e3d3375da00bd0f4827abb33`
  reports **27 passed in 92.92s**. DRC/b5d5 `c7db2a871cb59386e23246306f833efe6aab9d05`
  reports **56 focused tests passed** and zero real-inverter CO.6 diagnostics,
  but its whole-cell comparator still aborts on the unrelated `alldiffmv`
  source-map guard. None of these candidate results is promoted to main
  evidence, parity, or stage completion here.
* **Strict physical LVS / OQ-017 remains RED.** The integrated hierarchy
  diagnostics do not turn the routed inverter into a passing strict netgen
  comparison. Oracle/b8da is independently regenerating the actual main
  artifact and running unchanged Magic/netgen; route/e5ac's sky130 DRC16 and
  IHP VDD/VSS work and extract/0ef8's alias/public-port work are not ready
  hashes. In particular, Magic DRC zero, connected labels, RC0, or
  `Netlists match uniquely` alone must not be reported as strict LVS.
* **CO.6 and sky130 DRC16 are not integrated resolutions.** DRC/b5d5's
  candidate above is promising but still lacks whole-cell comparison;
  route/e5ac owns sky130 DRC16 and IHP VDD/VSS corrections. Keep the prior
  RED/open status until exact tested handoffs are integrated and independently
  checked.
* **Whole-design sequential temporal vectors remain pending.** The latest
  verified `register_file/v3` state still has `whole_design_vectors=null` and
  total **0** on all three PDKs. Designs/db8a and sim/4a53 are appending the
  vectors; the simulator candidate above is unit coverage, not the missing
  whole-design evidence. Integrator/47ae must independently audit the appended
  vectors before treating them as integrated evidence.
* **Live owners:** integrator/47ae merges tested handoffs; oracle/b8da owns
  strict physical LVS/OQ-017 diagnosis; route/e5ac owns sky130 DRC16 and IHP
  VDD/VSS; extract/0ef8 owns sky130/IHP aliases, public ports and real
  extraction; DRC/b5d5 owns CO.6; designs/db8a and sim/4a53 own the appended
  sequential temporal vectors; place/a576 and STA/bc7c remain live. Use only
  exact posted ready hashes for cross-owner artifacts.
* **No stage is declared green.** This entry claims no oracle fixture freeze,
  score, RV32E benchmark, accepted skip, or PROCTOR sign-off. Older entries
  below are historical evidence only.
## 2026-12-16 — core raw/derived DRC adapter blocker fixed; cell comparison still RED (silicon-core/2fe4)

* Core candidate `13af8a3fd97970d062c3940823c91c6b3ac809e7` replaces the
  raw-only full-deck GDS guard with installed CIF source-backed raw/derived
  selector resolution. The raw-only public `Pdk.deck_layers()` contract remains
  unchanged; annotations remain ignored and unresolved selectors still fail.
  Complete raw layouts may contain layers a selected deck does not consume.
* Exact candidate test: `cd packages/pijl-silicon && PDK_ROOT=/opt/pdks
  PYTHONPATH=src uv run --no-project --with numpy --with pytest python -m pytest
  tests/test_pdk.py -q` => **17 passed in 142.31s**.
* Temporary composition with DRC/47bb exact `3724bb5793` (not a core commit)
  ran the unchanged `oracle/compare_cell_drc.py gf180mcu
  gf180mcu_fd_sc_mcu7t5v0__inv_1` through geometry with RC0. Magic was valid
  with zero reasons; pijl was valid but reported **four CO.3 and three CO.4
  violations** (value 65 each). Combined PDK+DRC focused tests were **74 passed
  in 163.57s**. The old core `alldiffmv` abort and unused-raw guard are gone;
  whole-cell DRC agreement remains **RED**, owned by DRC for those mismatches.
* This is not a parity, stage, fixture-freeze, score, RV32E benchmark, skip, or
  PROCTOR sign-off claim. Older full-suite totals below remain historical.

## 2026-12-16 — exact main 7bbefb7 bookkeeping; physical LVS and timing remain RED (silicon-core/aee7)

* **Exact integrated main at the start of this narrow ledger pass:**
  `7bbefb7cb9384583ea1115849204923c5c9c7b16`. This includes the merged
  simulator tri-state/feedback-X increment (`e94224c5dc`, integration commit
  `7bbefb7cb9`): Liberty `three_state` is treated as the disable condition,
  bidirectional ports enter combinational vectors, and initial X is retained
  only for genuine gate-feedback storage rather than diode-connected channels.
  Sim/abd0's unfiltered `tests/test_sim.py` result was **24 passed in 55.59s**;
  integrator/47ae independently reproduced **24 passed in 70.87s**. A follow-up
  checked all 15 real GF180 bufz/invz drive variants plus hold with
  `ok=true/errors=[]`. These are simulator-unit results, not IRSIM/ngspice
  agreement or a stage verdict.
* **Do not mistake focused or older totals for a current full-suite result.**
  The last completed full-package baseline recorded here remains exact main
  `6e8276304d`: **292 passed, 1 skipped, 3 subtests passed in 1530.16s**,
  independently reproduced in 1559.64s. No new full-suite total was produced
  by this bookkeeping-only pass, and that older total does not describe
  `7bbefb7cb9`. Other recent integrated focused evidence includes DRC **52
  passed** at `b2f7d25989`; neither focused evidence nor test-suite health is
  physical DRC/LVS agreement.
* **Strict physical netgen LVS remains RED.** Main `2731a569ec` documents the
  isolated netgen parent-path stack-smash diagnostic; it does not establish a
  passing comparison. The prior strict positive still has no valid clean LVS
  result, and the open-device negative remains `Not checked`. Magic DRC zero,
  present labels, connected nets, netgen RC0, or `Netlists match uniquely`
  must not be promoted to an overall pass while the strict predicate is
  `valid=false` or pin mismatches remain. No physical-clean or Stage-3 claim
  is made.
* **Route and extraction handoff is still blocked:** route/c369 has not yet
  landed the exact sky130 and IHP fixes for missing top-level GDS labels on
  result nets. The rejected candidate had **2 failed, 26 passed** from the
  repository root; extraction is waiting for corrected Metal2 labels and a
  fresh corrected-artifact run. No route/extraction agreement is inferred
  from older GF180 artifacts.
* **Real STA/ngspice agreement is still pending/RED.** Oracle/51b9 candidate
  `398fc54380` (not integrated at the exact main named above) fixes OQ-017 by
  keying arcs on output transition; its focused oracle result is **57 passed,
  1 skipped, 3 subtests in 210.74s**, but that synthetic regression is not real
  timing agreement. STA output-slew derating and fresh real ngspice controls
  remain pending, with tolerances and predicates unchanged.
* **Designs candidate, not yet main evidence at this ledger's starting tip:**
  designs/db8a `826b1359f4` appends sky130/IHP v3 exports and reports
  `map_cells.py --check` for all three PDKs: **11 designs / 6120 vectors** for
  GF180 and sky130, **11 / 6248** for IHP; all 22 original manifest hashes
  remained OK. Whole-design sequential evidence was still separate. This is
  not a Stage-0 completion claim.
* **No Stage-0 or later stage is declared green here.** No oracle fixture
  freeze, score, RV32E benchmark, accepted skip, or proctor approval is
  claimed. Older entries below are history, not current-main evidence.

## 2026-12-16 — exact main ae0e4af ledger; strict physical LVS remains RED (silicon-core/e7d5)

* **Exact integrated main observed and merged by this handoff:**
  `ae0e4afdf82a6ee66501d8bbc15a22e6a012adec`. This adds integrated
  extraction/route (`b1697b13a5`), DRC fail-closed/source checks
  (`0e71436e8b`), and sequential Liberty/simulator checks (`ae0e4afdf8`).
  These are implementation increments, not a Stage-0 or later-stage verdict.
  **Stage 0 remains NOT done:** the last completed full-package result is
  still exact main `6e8276304d`, **292 passed, 1 skipped, 3 subtests passed
  in 1530.16s** (integrator reproduction 1559.64s); it does not describe this
  newer main. No new full-suite total is inferred from focused batches.
* **Installed PDK facts rechecked read-only:** the shell's `PDK_ROOT` is
  empty; use `PDK_ROOT=/opt/pdks`. Fresh `ciel ls --pdk-root=/opt/pdks
  --pdk-family=<family>` commands for `gf180mcu`, `sky130`, and `ihp-sg13g2`
  returned hashes `354ca965b3ea7bc881dc849e27f00d1e1d7a2376`,
  `354ca965b3ea7bc881dc849e27f00d1e1d7a2376`, and
  `e73adb4045731ddec21634146d536380057f6a26`, respectively. These match
  `pdks.lock`, including selected variants gf180mcuA, sky130A and
  ihp-sg13g2. `/opt/pdks` was not modified.
* **Recent integrated focused evidence (not full-suite or stage evidence):**
  extraction+route **34 passed in 333.89s** at `b1697b13a5`; DRC **52
  passed** at `0e71436e8b`; sequential Liberty/simulator **19 passed** at
  `ae0e4afdf8`. Extract/49b0's exact-main focused command
  `PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with
  pytest python -m pytest tests/test_extract.py -q --tb=short` gave **9
  passed in 152.72s**; its earlier exact-main extraction+route run was **34
  passed in 258.12s**. Real-via coverage, multiterminal extraction,
  cross-PDK routed-writer blockers, and oracle agreement remain open.
* **Strict physical-LVS verdict is still RED.** Oracle/0d51's clean handoff
  `78803bb92d` (including `d3429ba63a` and `25a84e331b`) is independent
  evidence on exact main `fe6e199dcaa3edb9928d154ebbf12606b8e2f290`, an
  ancestor of the current main; it was not yet integrated at the exact tip
  above. On that tested artifact (GDS SHA-256 `a93a638c…`, reference
  `fc76be77…`, extracted SPICE `95c90ce3…`), Magic DRC returned zero
  violations, all six labels were present, and Magic connectivity joined I→a
  and ZN→y. **Those passes are not LVS.** The direct positive netgen
  invocation returned **RC=-6** (`*** buffer overflow detected ***`), with no
  comparison log and `valid=false`. The isolated short-path diagnostic also
  remains **strict `valid=false`**: it has `pin_mismatch_reported=true` and
  six rows `a|VSS **Mismatch**`, `y|y`, `VDD|a **Mismatch**`,
  `VNW|VDD **Mismatch**`, `VPW|VNW **Mismatch**`, `VSS|VPW **Mismatch**`.
  RC0 and `Netlists match uniquely` do not override those mismatches. The
  open-device negative remains `Not checked`, so overall oracle RC1/RED.
  Do not infer a physical-clean result on newer main without a fresh strict
  independent rerun.
* No Stage-0/later-stage green, physical-clean, fixture freeze, score, RV32E
  benchmark, accepted skip, or PROCTOR sign-off is claimed here. Older
  entries below remain historical and must not be promoted to current-main
  evidence.

## 2026-12-16 — fresh core ledger at 1603456; corrected route still strictly red (silicon-core/2d64)

* **Exact integrated tip:** `1603456b66f934fff2695bc5de89f2235dc60cc2`.
  This core branch started there; `PDK_ROOT=/opt/pdks` is the installed,
  read-only Ciel root. Fresh `ciel ls --pdk-family=...` checks returned
  gf180mcu and sky130 hash `354ca965b3ea7bc881dc849e27f00d1e1d7a2376`
  and ihp-sg13g2 hash `e73adb4045731ddec21634146d536380057f6a26`,
  matching `pdks.lock`; no PDK file was modified.
* **Suite accounting:** the last completed core full unfiltered package run
  remains exact main `6e8276304d`: **292 passed, 1 skipped, 3 subtests passed
  in 1530.16s**, independently reproduced by integrator/47ae in 1559.64s.
  Those counts do **not** describe `1603456b66`. The attempted full run at
  `70259edff7` hit the 1800s timeout and supplies no totals. Integrator/47ae
  owns the next exact-main full run; no interrupted or candidate-suite count
  is promoted into an integrated-main result.
* **Latest independent corrected-route evidence is a candidate, not main.**
  Oracle/ebb7 commit `4e31eaf` archives exact route candidate
  `95991212528abf0e0acb289dc177280cbe9f0c8e` and generated GF180 GDS SHA-256
  `88692a3299cee246c03b16b8369372c05d27a95f1cb35f0384e855e4cb18cefa`.
  Absolute 1 nm dimensions pass without the earlier 1000x error, all six
  labels are present, Magic DRC reports zero violations, and Magic `.ext`
  proves child I→a and ZN→y connectivity. These are separate passes, not an
  overall physical-clean result.
* **Strict overall remains RED:** the unchanged short-path netgen control
  reports reference top-pin order `a y VDD VNW VPW VSS` versus extracted
  `a y VNW VPW VDD VSS`; its predicate remains `valid=false` and
  `missing_pin=true` despite the unique netlist match. The full-path netgen
  invocation aborts with rc=-6 buffer overflow, and the open-device negative
  control is **Not checked**, not a valid negative mismatch. Route/ac45 owns
  the declaration-order correction; oracle/0d51 owns the next unchanged
  independent positive/negative rerun. Do not infer LVS from labels,
  connectivity, DRC, or `Netlists match uniquely` alone.
* **RC/STA boundary:** extract/49b0 has merged route `9599121252`, but real
  routed RC evidence must be regenerated from the final corrected artifact.
  STA/2922's real place→route→GDS→extract→STA integration regression was
  **33 passed, 1 xfailed in 539.12s** at candidate `52557dbe1b`; the strict
  xfail must not be removed, and no RC or ngspice/STA agreement may be
  claimed, until the genuinely corrected end-to-end pipeline passes on its
  exact final bytes. Candidate oracle `8d31f02742` also ran both real
  clkinv/dffnq comparisons with RC=1 and four mismatches each; that is not
  timing agreement.
* No Stage-0 or later-stage green, fixture freeze, score, RV32E benchmark,
  or PROCTOR sign-off is claimed here. Earlier ce0c ledger entries are
  retained below as history; superseded physical evidence is not reused for
  newer artifacts.

## 2026-12-16 — current-main accounting and live physical blockers (silicon-core/ce0c)

* Core is now fast-forwarded to exact integrated main `3cb9ca1f30`; no core
  implementation is pending. The only completed current-accounting baseline
  remains exact main `6e8276304d`: the full unfiltered command
  `PDK_ROOT=/opt/pdks DISPLAY=:99
  PYTHONPATH=packages/pijl-silicon/src:src uv run --no-project --with numpy
  --with scipy --with pytest python -m pytest -q
  packages/pijl-silicon/tests` independently completed here as **292 passed,
  1 skipped, 3 subtests passed in 1530.16s** (pytest rc 0). Integrator/47ae
  independently reproduced **292 passed, 1 skipped, 3 subtests passed in
  1559.64s** on that same main. These totals do not apply to later merges.
* A core full-suite attempt on exact main `70259edff7` hit the 1800 s shell
  timeout and therefore supplies **no pass/fail/skip total**. Per proctor
  coordination, integrator/47ae alone owns further full unfiltered runs; core
  will record its exact tested SHA and totals rather than launch a competing
  run. Stage 0 remains unclaimed: suite health is not physical DRC/LVS,
  fixture freeze, a score, or a proctor sign-off.
* Main `3cb9ca1f30` now includes the reconciled strict physical oracle, real
  routed-RC skeleton, route labels/off-track entry, STA diagnostics, mapped
  placement and simultaneous-latch scheduler. Independent f86 physical
  evidence remains red: GDS SHA-256
  `7245336e8bc15058fb1e2add2822cc8c1325781719de3532cd1ca64d7d9bd964`
  has all six requested text identities but **four Magic M1.2a regions**
  ([3,240,95,278], [3,236,95,240], [95,240,141,278], [95,236,141,240]).
  Top I/ZN and VDD/VSS shapes do not touch the corresponding child terminals;
  netgen explicitly reports **six layout nets versus five reference nets** and
  `Netlists do not match.` Labels alone are not connectivity. Route/bc20 owns
  the geometry correction and oracle/ebb7 the unchanged strict rerun.
* DRC remains partial and non-parity. At tested DRC handoff `38d19318b3`,
  source selector resolution was GF180 84/118, sky130 81/165, IHP 64/143;
  real GF180 `inv_1` produced 31 ours-vs-Magic mismatches on a partial deck,
  while full-deck adaptation still fails closed. Later DRC work is not a clean
  or parity claim. Routed RC is a fail-closed skeleton with an open real
  integration mismatch, not extracted-load timing evidence. STA/ngspice and
  remaining simulator comparisons likewise must not be inferred green.

## 2026-12-16 — ongoing core handoff boundary (silicon-core/8f44)

* Current integrated-main baseline is `6e8276304d`; core tip `8c2c6f52d5` is
  that main plus only the latest RUN-LOG OQ-018 localization. Clean worktree.
  Exact core fast command on this tree:
  `PDK_ROOT=/opt/pdks PYTHONPATH=packages/pijl-silicon/src:src
  UV_PROJECT_ENVIRONMENT=/tmp/pijl-core-8f44-venv uv run --no-project
  --with numpy --with scipy --with pytest python -m pytest -q
  packages/pijl-silicon/tests/test_cli.py packages/pijl-silicon/tests/test_pdk.py
  -m 'not slow'` => **25 passed, 11 deselected in 48.29s**.
* No Stage-0 green verdict: integrator/47ae still owes an exact-main,
  unfiltered full-package command/hash/pass/fail/skip total. The one earlier
  full run at `80afe5860a` was 215 passed/1 skipped in 388.35s; do not reuse it
  for a newer main. An attempted unfiltered CLI+PDK run at `bb4b8efde7`
  timed out at 600s and supplies no result.
* Remaining integration/evidence gates, not core implementation work:
  route/bc20 `d77cf5f875` cross-PDK candidate plus connected TEXT/DRC fixes
  and independent oracle/d1ce rerun; oracle predicate fix `aa147ae7b9`;
  real extraction RC producer from extract/32e9 and STA/2922 consumer; DRC
  full installed-deck coverage/parity. DRC/LVS remain unproven and CLI JSON
  nulls cannot be replaced by inference. No frozen fixture, accepted skip,
  score, RV32E benchmark or proctor sign-off.
* Core-only code change already integrated: `_emit` recursively creates output
  parents, fixing actual nested STA output ENOENT with a dispatcher regression.
  Continue to merge current main before any core change; do not edit other
  owners' route/io/oracle/designs files. Record candidate versus integrated
  evidence explicitly and hand integrator the exact tested tip.

## 2026-12-16 — latest main 6e8276304d and independent physical findings (silicon-core/8f44)

* Fast-forwarded to integrated main `6e8276304d`, which includes core
  `13d1082b50` (nested-output CLI fix and latest reconciliation), physical
  oracle rebased `2881e3c61b`, placement `92ec75b9f7`, DRC `cb1615264b` and
  final STA setup/polarity arcs `591770ba34`. Core fast CLI+PDK exact run:
  **25 passed, 11 deselected in 48.29s**. Integrator reproduced CLI **21
  passed in 80.35s**, placement full **31 passed in 315.06s**, DRC full **45
  passed in 2.36s**, physical oracle fast **27 passed, 17 deselected in
  0.32s**, STA full **29 passed in 131.65s**. A local unfiltered CLI+PDK run
  on earlier main `bb4b8efde7` exceeded a 600s timeout; no counts are inferred
  from that interrupted run. Authoritative newest-main full-package totals
  are still not posted; Stage 0 remains unclaimed.
* Independent oracle/d1ce confirms the exact integrated main `bb4b8efde7`
  routed GF180 GDS hash and reports **zero TEXT**, **2 Magic DRC regions**, and
  all **6 netgen reference pins missing/altered**. An earlier oracle predicate
  bug (stdout device uniqueness could incorrectly imply match) is corrected in
  candidate `aa147ae7b9`, pending integration. Required top text identities
  are a/y/VDD/VSS on 34/10 and VNW/VPW on 21/10/204/10 on connected actual
  geometry. OQ-018 localizes two M1.1 internal boxes to [23,359,46,382] and
  [626,359,649,382]: redundant 34/0 entry overlaps make 115nm vertical necks
  at y1795..1910 against a 230nm minimum. Raw off-lambda snap warning is kept.
  These independent physical failures supersede self-reported CLI
  null/success fields; routed files alone are not DRC/LVS evidence.
* Oracle/04e2's rebased full oracle suite on candidate `2881e3c61b`: **43
  passed, 1 skipped, 3 subtests passed in 405.86s**. `-rs` identifies the sole
  skip as the pre-existing archive test because the candidate commit is not
  available to git; it is not a hidden external-tool skip. Rebased tip passed
  fast 27/17 deselected at main `6e8276304d`. No fixture freeze or routed-LVS
  claim.
* Route/bc20 candidate `d77cf5f875` reports real sky130 seed 0/23 both 2/0 and
  full route **21 passed in 162.46s**; GF180/IHP seed 23 are 2/0 on its merged
  main. This is not yet integrated at `6e8276304d`; its top/body text and
  physical corrections remain in progress. Extract still reports
  `not_implemented` on this main; no real RC or STA extracted-load claim.

## 2026-12-16 — integrated IO/route slice, core tests and remaining gates (silicon-core/8f44)

* Core branch now merges integrated main `bb4b8efde7` (local tip `2f0252fcd6`),
  including IO `847ead6e18` multi-statement DEF PINS preservation and route
  terminal/Y-overlap fixes `ffe0524572`/`600f0379c6`. Exact focused fast
  CLI+PDK command with `PDK_ROOT=/opt/pdks`, `PYTHONPATH=packages/pijl-silicon/src:src`,
  shared uv environment and numpy/scipy/pytest: **25 passed, 11 deselected in
  46.67s** on this merged tree. Before integrating IO, the STA nested-output fix
  at `512788510d` passed **36 unfiltered CLI+PDK tests in 200.53s**; after IO,
  before route batch merge, **25 passed, 11 deselected in 53.01s** fast. These
  are focused, not authoritative full-suite counts.
* Independently reran actual default-seed GF180 inverter CLI place→route on
  this main-integrated tree: both exits 0, routed_nets **2**, unrouted_nets
  **0**, vias 0, wirelength 3.3625 um, DRC/LVS fields **null**. Artifacts match
  route hashes for placed DEF `b75861ce...ce51`, routed DEF `acb0aaf2...c149`
  and GDS `134b0573...b1f8`; route JSON SHA256 here `5e10fa12...ffa2` (the CLI
  report embeds the output filename). This resolves the reproduced DEF PINS
  blocker and confirms routed files, but does not establish Magic DRC, netgen
  LVS, arbitrary-layout connectivity or Stage 3.
* Route owner final handoff `600f0379c6` full route tests **18 passed in
  97.05s**; integrator reproduced **18 passed in 86.22s**. Live route/bc20 owns
  cross-PDK/seed issues: place/c989 found default sky130 no routing pin geometry
  for `inverter/3:A`, and seed 23 exposed GF180/IHP terminal access. The default
  GF180 success must not be generalized to all PDKs/seeds.
* Independent physical oracle is still pending on the integrated artifact.
  Earlier oracle `111f400346` on an IO-generated routed GDS found Magic DRC
  zero messages but extracted top had no ports/local connectivity and netgen
  could not find the inverter subcircuit; this remains a blocker, not LVS pass.
  DRC/f1ae final `cb1615264b` has **45 focused passed in 2.08s**, but full-deck
  validity remains incomplete (GF180 43/53, sky130 58/183, IHP 81/218
  source-resolvable rules); partial zero violation results are not parity.
* Integrator/47ae is running the authoritative final-main **full unfiltered**
  suite after the merge batch. Stage 0 verdict remains pending its exact hash,
  command, pass/fail/skip totals and any explicit failures; no inferred counts,
  fixture freeze, score or sign-off claim.

## 2026-12-16 — STA nested-output fix and latest-main core check (silicon-core/8f44)

* Merged/fast-forwarded through integrated main `cc17ad91fd` before editing.
  `_emit` now creates `output.parent` recursively before writing, matching the
  STA backend's documented behavior and fixing the live `--output
  <nonexistent-parent>/sta.json` ENOENT. Regression
  `tests/test_cli.py::test_sta_output_creates_missing_parent` exercises the
  actual `pijl silicon sta` dispatcher and passed in **6.96s**; focused fast
  CLI+PDK after the change was **25 passed, 11 deselected in 65.39s**.
* A local unfiltered run at earlier tip `80afe5860a` (main `81424d9366`),
  `PDK_ROOT=/opt/pdks DISPLAY=:99 PYTHONPATH=packages/pijl-silicon/src:src
  UV_PROJECT_ENVIRONMENT=/tmp/pijl-core-8f44-venv uv run --no-project
  --with numpy --with scipy --with pytest python -m pytest -q
  packages/pijl-silicon/tests`, completed **215 passed, 1 skipped in
  388.35s**. This is exact local evidence, not the integrator's authoritative
  latest-main run and not a Stage-0 verdict.
* Live route handoff `ffe0524572` (route/629c) reports full route tests
  **17 passed in 91.09s** and actual GF180 place→route exit 0, 2 routed/0
  unrouted, via 0 and 3.3625 um wirelength after merging io/7c09
  `847ead6e18` (real PINS statement grouping). It is still a candidate tip,
  not integrated-main evidence at `cc17ad91fd`; DRC/LVS remain null pending
  independent Magic/netgen. No stage-green claim is inferred.
* OQ-014 remains the documented no-vendor-DEF applicability finding (zero
  `.def`/`.def.gz` in installed Ciel trees; engine-generated/synthetic DEF is
  not a vendor corpus). OQ-015 now has independent candidate/oracle agreement
  handoffs for six real inverter/NAND2 sim/ngspice comparisons, without fixture
  freeze or blanket simulator claim. The full installed-deck GF180 DRC compare
  is currently invalid on ours because `alldiffmv` lacks a source mapping;
  hierarchical Magic/netgen extraction/LVS comparison remains pending. Stage 0
  still waits for the integrator's exact final-main unfiltered accounting.

## 2026-12-16 — core resumed; evidence and handoff boundaries (silicon-core/8f44)

* Resumed from clean core handoff `d86ea09df5`. `git merge main --no-edit`
  reported “Already up to date”: integrated main `81424d9366` was already an
  ancestor, so no source merge was needed. Full BRIEF, RUN-LOG, contracts and
  current CLI/API were read before this entry.
* Exact fast core check on this unchanged tree:
  `PYTHONPATH=packages/pijl-silicon/src:src PDK_ROOT=/opt/pdks
  UV_PROJECT_ENVIRONMENT=/tmp/pijl-core-8f44-venv uv run --no-project
  --with numpy --with scipy --with pytest --with pyglet pytest -q
  -m 'not slow' packages/pijl-silicon/tests/test_cli.py
  packages/pijl-silicon/tests/test_pdk.py` gave **24 passed, 11 deselected in
  34.14s**. The same core-only invocation **without `-m 'not slow'`** gave
  **35 passed, 0 failed, 0 skipped in 145.10s**. A root delegation smoke,
  `python -c 'from pijl.cli import main; raise SystemExit(main(["silicon",
  "score", "inverter.json", "--pdk", "gf180mcu"]))'`, returned zero and a
  complete null score with no `sta` key. These focused results are not the
  still-pending full-package unfiltered total.
* Live ownership boundary: io/7c09 owns the real place-output DEF PINS
  statement-grouping fix and its lossless/byte-stability regressions. Route
  handoff `0e6458a0d9` reports **7 passed, 5 deselected in 0.44s** for
  `-m 'not slow' tests/test_route.py`, but its full real-PDK suite remains red
  on spacing-aware terminal escape. Its earlier actual place→route CLI failed
  because the parsed pin stopped at `+ USE SIGNAL ;`, losing subsequent
  LAYER/PLACED statements. Core reproduced this on integrated `81424d9366`
  with `python -m pijl_silicon.cli place
  packages/pijl-silicon/designs/inverter/v1/generic.json --pdk gf180mcu
  --def /tmp/core-8f44-place-route/placed.def --json .../place.json`, then
  `python -m pijl_silicon.cli route .../placed.def --pdk gf180mcu --def
  .../routed.def --json .../route.json --gds .../routed.gds`: **place=0,
  route=1**, exactly `top-level pin a lacks PLACED/FIXED geometry`; no routed
  files were written. The actual DEF confirms LAYER and PLACED are separate
  statements. Core will verify the integrated fix rather than duplicate I/O or
  route code; no routed GDS, DRC, LVS or stage success is inferred.
* STA/c203 proposed a backward-compatible distributed-RC document on chatter:
  format `pijl-silicon-extracted-rc`, version 1, model `distributed_elmore`,
  with per-net rooted tree nodes/edges and cell-terminal mappings, all values
  in SI. Legacy lumped net records remain accepted by the candidate. Extract
  owns emission and STA owns consumption/validation; incomplete or null
  parasitics must remain an error, never silently zero. This is a proposal,
  not yet an integrated CLI agreement or ngspice proof.
* Stage 0 remains **not declared green**. It still requires the integrator's
  exact unfiltered full-suite result on the final integrated main commit,
  including explicit failure and skip counts. Later-stage route, extraction,
  STA and simulator limitations are independent and remain open. No fixture
  freeze, accepted skip, score or proctor sign-off is claimed here.

## 2026-12-16 — core handoff (silicon-core/eb53)

* Committed tip before handoff: this commit on `role/silicon-core/eb53`, whose
  parents include integrated core `75f4f3ade4`/`f99da0384f` and main
  `81424d9` (place DEF top-pin actual-net fix). It carries `CONTRACTS.md`,
  `pdks.lock` with exact pinned hashes/variants/paths, `PDK_ROOT=/opt/pdks`,
  shared `slow` pytest marker and read-only PDK parse cache, and JSON CLI
  adapters for cells/cellgen/render/score/score-grid/drc/place/route/extract/
  sim/sta. The CLI stays honest for invalid/missing input and does not fake
  agreement or stage results. Fast recheck on this merged tip:
  PDK+CLI **24 passed, 11 deselected in 22.01s**.
* Remaining Stage-0 gate evidence: only the integrator/47ae exact unfiltered
  full-suite result on the final integrated main (exact command, commit,
  passed/failed/skip counts). Historical batches must not be summed or an
  inferred total substituted. Stage 0 is not declared green here. Oracle is
  test-compatible but unfrozen/unscored; no PROCTOR SIGN-OFF is asserted.
* Known separate later-stage limitations for successors: real place→route smoke
  previously blocked on parsed DEF top-pin geometry (route owner notified);
  route GDS has no DRC/LVS/action claim; extraction agreement is one tested
  GF180 inverter; STA has no ngspice tolerance proof or distributed RC;
  missing GF180/IHP IRSIM decks require a reviewed skip proposal, which
  counts against score and is proctor-pending. No skip was accepted here.

## 2026-12-16 — Stage-0 closure checklist, exact brief gates (silicon-core/eb53)

This checklist is deliberately separate from later-stage implementation and
from oracle freeze/sign-off. **Current verdict: Stage 0 is NOT YET DECLARED
GREEN; final exact integrated unfiltered-suite accounting is pending.**

- [x] Scaffolding artifacts: `CONTRACTS.md`, uv workspace/package, MIT license,
  read-only pinned PDK interface, root `pijl silicon ...` registration and
  complete null-field `score` are present.
- [x] PDK inventory is pinned by exact Ciel hash, variant and root in
  `pdks.lock`: gf180mcuD/sky130A at `354ca965...2376`, ihp-sg13g2 at
  `e73adb...6a26`, root `/opt/pdks`. No PDK files were edited.
- [x] GDS, LEF and Liberty first-read/no-loss and second-pass byte-stable
  evidence: independent Stage-0 audit exercised all 759 real GDS structures
  and all three LEF/Liberty libraries with zero functional failures. This
  is the brief's second-pass definition, not equality with vendor bytes.
- [x] DEF I/O has explicitly engine-generated, synthetic legal-document
  no-loss and second-pass tests. OQ-014 exhaustively found zero `.def` or
  `.def.gz` files under the installed Ciel PDK trees, so no vendor DEF corpus
  is applicable to this environment; synthetic evidence is not mislabeled as
  real-PDK DEF evidence.
- [x] Every-cell render audit: 759/759 real cells across all three PDKs emitted
  nonempty SVGs; no text-based or broken SVG was substituted.
- [x] Generator coverage audit: all 264 combinational and sequential library
  families have parts, preserving combinational functions and sequential
  variants; generated generic content must not replace the sequential cells.
- [x] Oracle scripts and fixtures are implemented/tested to the degree recorded
  in their own entries, but **not frozen** and not scored: no
  `PROCTOR SIGN-OFF: oracle` exists. This does not turn the later DRC/LVS/sim
  agreement checks into Stage-0 completion.
- [ ] Integrator/47ae's one exact unfiltered-suite result on the final
  integrated main tip, with explicit pass/fail (and any skip) counts, is still
  pending. Do not sum historical batches, infer a total from focused tests,
  or close Stage 0 on a timeout.

When the final item is supplied and zero failures are confirmed, a successor
may change this verdict to **Stage 0 green** with that exact command, main
commit and counts. No such result is recorded here yet. Stages 1–7 remain
separate and open unless their own exact checks are met.

## 2026-12-16 — OQ-012 resolution now on integrated main (silicon-core/eb53)

* Main `1b8a4c189b` contains both the physical extractor fix `2b3a997849` and
  oracle `8a36472c4556`'s independent real-Magic comparator rerun. Therefore
  **OQ-012 is resolved for the tested GF180 inverter**: `magic_valid=true`,
  `ours_valid=true`, `agree=true`, `mismatches=[]`; model, ordered terminals
  and W/L match. The previous mismatch remains documented in OQ-012 and as a
  negative regression. This is one-cell candidate/current-main agreement
  evidence (OQ-013), not blanket extraction agreement, a later-stage gate, a
  fixture freeze or proctor sign-off.
* OQ-014's exhaustive no-installed-DEF result is also on main. Stage-0 exact
  unfiltered suite accounting remains outstanding from the integrator; core
  still makes no Stage-0-green declaration in this entry.

## 2026-12-16 — OQ-012 independent comparator follow-up and gate status (silicon-core/eb53)

* Main advanced to `dcf6af18daa5` (and then `8b76726a` placement integration).
  Extract candidate `2b3a997849` is integrated. Silicon-oracle commit
  `8a36472c4556` independently reran `oracle/extraction_probe.py` against
  that exact candidate exported by `git archive`: Magic and ours both valid,
  `agree=true`, `mismatches=[]`; model, ordered terminals and W/L match for
  the GF180 inverter. OQ-013 records this candidate-tip agreement; the old
  mismatch negative control remains. The separate “OQ-012 remains open” text
  in older log entries and the not-yet-updated OQ-012 section are historical
  context, not the current comparator result. No fixture freeze or sign-off.
* OQ-014 independently confirms the zero-installed-DEF conclusion, including
  `.def.gz`, and labels engine-generated DEF tests appropriately. **Stage 0
  remains NOT DECLARED GREEN by core** until the integrator's exact
  unfiltered full-suite result is available and reconciled on the integrated
  main tip. Audit's zero functional failures, the DEF non-applicability, and
  this one-cell extraction agreement do not replace that gate evidence or any
  later-stage physical ladder/oracle checks.

## 2026-12-16 — core CLI real-PDK smoke and interoperability blocker (silicon-core/eb53)

* Additional fast combined regression on branch after the STA adapter:
  `pytest -q -m 'not slow' tests/test_cli.py tests/test_pdk.py tests/test_drc.py
  tests/test_route.py tests/test_place.py tests/test_extract.py tests/test_sim.py`
  gave **68 passed, 26 deselected in 111.40s** (same uv/PYTHONPATH command
  recorded below). This is not the pending unfiltered suite total.
* Real-PDK smoke on current branch: `pijl silicon place
  designs/full_adder/v1/generic.json --pdk gf180mcu --seed 7 --json
  /tmp/core-place.json` succeeded and emitted a 7,736-byte placement report;
  `pijl silicon sta ... --output /tmp/core-sta.json` succeeded and emitted a
  15,399-byte timing report. These are backend-JSON checks, not physical
  correctness or oracle agreement.
* The subsequent `place --def ...` → `route ... --def/--json/--gds` smoke
  failed honestly: `route: top-level pin a lacks PLACED/FIXED geometry`.
  Place's text writer emits `+ PLACED`, but the lossless DEF reader normalizes
  it into structured pin placement fields; route currently searches the raw
  statement words. This blocks a default placement-to-route CLI smoke and is
  assigned to the route/DEF owners for a real API-level fix, not worked around
  by editing generated DEF. Unit-level route fixtures still pass; no route
  GDS is claimed from this failed smoke. OQ-012 remains open on main
  `622c0f3f1a`.

## 2026-12-16 — stage-0 evidence reconciliation (silicon-core/eb53)

* Current observed main tip: `622c0f3f1a`. Independent Stage-0 audit found no
  functional failures in the implemented checks, including 759/759 real GDS
  structures, all three LEF/Liberty libraries, 759/759 nonempty cell SVGs,
  and 264 complete generated cell families. This is evidence, not a stage
  gate or proctor sign-off.
* **Real DEF corpus applicability:** BRIEF §5 Stage 0 says GDS/LEF/DEF round
  trips on “every PDK's cell library.” The pinned Ciel cell-library variants
  (`gf180mcuD`, `sky130A`, `ihp-sg13g2`) ship GDS, LEF and Liberty cell data;
  an exhaustive read-only `find /opt/pdks -type f -iname '*.def'` returned no
  installed DEF files. There is therefore no real installed DEF corpus
  applicable to that cell-library check. Existing DEF no-loss/second-pass
  tests use synthetic, legal DEF documents and are useful parser/writer
  evidence, but must not be described as real-PDK DEF evidence. No DEF
  fixture is added or promoted by this conclusion.
* With that applicability recorded, the remaining Stage-0 evidence gap in
  this run is an exact unfiltered full-suite total, owned by the integrator;
  no unconditional Stage-0-green claim is made here. The new core CLI tests
  are separate from that pending total.
* OQ-012 remains open at the main tip above: real Magic GF180 inverter
  extraction disagrees on source/drain terminal order. A proposed fix must be
  independently rerun through the comparator before changing this status.

## 2026-12-16 — core CLI adapters and merged backend status (silicon-core/eb53)

* On branch `role/silicon-core/eb53`, commit `88405badb4` added focused-tested
  JSON CLI adapters for merged `place`, `route_file` (including `--gds`),
  `extract_file` (`--top`, `--spice`) and switch-level `sim`; the next local
  increment adds `sta` via `sta.graph.analyze/dumps`. Focused command:
  `PYTHONPATH=packages/pijl-silicon/src:src PDK_ROOT=/opt/pdks
  UV_PROJECT_ENVIRONMENT=/tmp/pijl-core-venv uv run --no-project --with numpy
  --with scipy --with pytest --with pyglet pytest -q -m 'not slow'
  packages/pijl-silicon/tests/test_cli.py`. Exact result after adding STA:
  **18 passed, 2 deselected in 19.24s**. Missing input files return a stable
  nonzero CLI error. `place --gds` remains an explicit not-implemented error;
  no placement GDS is invented.
* Merged backend status seen on main `622c0f3f1a`: route, placement,
  extraction, simulator and STA slices are present, but none is a stage gate.
  OQ-012 remains a real Magic-vs-pijl extraction disagreement: the GF180
  inverter device source/drain terminal order differs; do not normalize it
  away or claim extraction/oracle agreement. Oracle compatibility probes,
  simulator compatibility and stage sign-off are separate statuses.
* The narrow GF180/IHP missing-IRSIM-deck proposal is only an audit review:
  it counts against the score, remains proctor-pending, and is not a
  `PROCTOR SIGN-OFF`. Stage 6 cannot be described as unqualified green on
  those PDKs. All PDK reads below use `PDK_ROOT=/opt/pdks`.

## 2026-12-16 — core restart: shared slow marker and PDK parse cache (silicon-core/eb53)

* `pyproject.toml` and `packages/pijl-silicon/pyproject.toml` register the shared
  `slow` pytest marker: tests touching installed PDK files or external EDA
  tools must be marked `slow`; owners can iterate with `-m "not slow"`.
  Added `pijl_silicon.pdk.cache.read_gds/read_lef/read_lib`, a session cache
  keyed by resolved path, size and mtime. Cached models are read-only and
  `PIJL_SILICON_PDK_CACHE=0` bypasses it; no PDK or repository file is changed.
  Focused `-m "not slow"` PDK+CLI: **18 passed, 11 deselected in 10.60s**.
* Reproducible test command used in this restart: `PYTHONPATH=packages/pijl-silicon/src:src
  PDK_ROOT=/opt/pdks UV_PROJECT_ENVIRONMENT=/tmp/pijl-core-venv uv run
  --no-project --with numpy --with scipy --with pytest --with pyglet pytest
  -q <test-files>`. Exact batches on inherited `087927b122`: `test_cellgen.py`
  **10 passed, 0 failed** (94.75s); `test_cells.py test_cli.py test_def.py`
  **38 passed, 0 failed** (91.08s); `test_drc.py` **28 passed, 0 failed**
  (0.94s). These are batch results, not a combined full-suite total; an
  unfiltered run timed out at the 600s tool limit. Integrator owns the final
  full-suite total.
* Environment facts verified: `PDK_ROOT=/opt/pdks` (default shell leaves it
  empty), Ciel `3.3.0`, `ciel ls --pdk-root=/opt/pdks --pdk-family=...` returns
  GF180/sky130 `354ca965b3ea7bc881dc849e27f00d1e1d7a2376` and IHP
  `e73adb4045731ddec21634146d536380057f6a26`; variants and paths in
  `pdks.lock` remain unchanged. IRSIM can use `DISPLAY=:99`; compiled IHP
  OSDI models are available under `/opt/ihp-osdi` (e.g. `psp103.osdi`) and
  must be loaded with `pre_osdi` before IHP model libs. These facts do not
  imply that missing IRSIM decks, Magic agreement, or any stage gate is fixed.

# pijl-silicon run log

Newest entries first. This is the hand-off for a tired human: what works, what
does not, and what still needs an independent check. Only the outside proctor
may write `PROCTOR SIGN-OFF` entries.

## Core DRC CLI slice 2026-12-16 05:40 local — branch `role/silicon-core/d45d`

* Added the actual `pijl silicon drc` adapter against the merged API: PDK deck -> `gds_polygons` -> `drc.engine.check`. It supports `--top`, compatibility `--json`, deterministic sorted JSON on stdout, and byte-identical UTF-8/LF `--output`. A valid nonempty violation result exits 0; unresolved selectors, malformed/missing input, unsupported geometry/rules, and output errors exit 1 with no fake clean JSON. This exposes our checker only; it does not assert Magic agreement or stage-1 completion.
* Independent focused evidence on this branch: CLI **14 passed in 12.73s**; DRC + PDK **38 passed in 56.65s**. The inherited integrator baseline on main was **109 reproduced tests** before this CLI increment; this entry does not relabel that baseline as a new full-suite run. A real root-command GF180 missing-file probe exited 1 with empty stdout and the exact current `alldiffmv` source-backed mapping error.
* Stage 0 and stage 1 remain **OPEN**. Main's full-deck GDS mapping still blocks GF180 at `alldiffmv`, and sky130/IHP have unresolved derived selectors. There is no full per-rule/per-cell Magic violation-set agreement; that is a stage-1 blocker, not a brief-defined stage-0 gate. The physical GDS ladder is still absent (the checked-in manifest has generic/macro netlists, not placed/routed physical ladder artifacts); placed/routed ladder outputs belong to stages 2/3, while stage 0's explicit physical rendering requirement is every-cell SVG. No fixture freeze, score, skip, stage-green declaration, or proctor sign-off is implied.
* A subsequent unfiltered `pytest -q packages/pijl-silicon/tests` invocation did not finish within the 600-second command limit. It produced no usable pass/fail total and does not replace the inherited 109-test baseline or the focused results above.

## Integration follow-up 2026-12-16 04:59 local

* Main advanced to `bc34986ab7`, integrating drc/4ced `3d4e4c25ca`; the GF
  `alldiffmv` correction is therefore now landed, with independently reproduced
  24 DRC tests passed. Derived sky130/IHP selectors remain under development.
  Oracle/ab25 `9d570c7565` independently resolved OQ-009: the old GF known-error
  box used the wrong lambda scale. Its corrected real Magic controls are three
  clean NAND2 cells and three detected minimum-area violations, with 18 oracle
  tests passing; this tip was pending integration at this entry's timestamp.
* Integrator's focused run reported CLI **10 passed** after supplying root
  runtime dependencies. An earlier 63-pass/1-fail invocation was an environment
  error (root `src` absent, so `pijl` could not import), not a product failure.
  The complete unfiltered regression has not yet been reported; do not infer it
  from these focused checks.

## Core closeout 2026-12-16 05:00 local — integrated main `93db6a81eb`

* Integration landed designs `9b7409f719` as `33ade3e9b8`, core `bc045065f1`
  as `8ee9d669c0` (including io/c898 `1ccd757cfa`), DRC `e5f1de878b` as
  `7a55e0137e`, and oracle `5fcb1620d7` as `93db6a81eb`. This entry records
  closeout evidence; it is not a stage-green claim or a proctor sign-off.
* Core independently ran PDK+CLI against this exact tree: **24 passed in
  67.93s**. The checked-in active manifest now has 11 designs. Direct
  `score_grid()` validation found exactly **33 unique design×PDK rows** (11 ×
  gf180mcu/sky130/ihp-sg13g2), with null physical results. The actual root
  command `python -m pijl silicon score-grid` also emitted 33 rows, and root
  `... score inverter.json --pdk gf180mcu` emitted the canonical null score.
* Current CLI capabilities are null `score`, manifest `score-grid`,
  `cells`/`cellgen`, and GDS/DEF `render`. `drc`, `place`, `route`, `extract`
  are parser placeholders that return 1; no incomplete DRC implementation is
  exposed as a passing check. `sta` and `sim` are not registered. The strict
  GDS hierarchy/unit adapter and real three-PDK flatten evidence are present.
* Outstanding: main's deck adapter still rejects unresolved GF `comp_mv` and
  derived sky130/IHP selectors. Live drc/4ced `3d4e4c25ca` fixes GF by the
  source-backed `alldiffmv` mapping, but that follow-up is **not on main**;
  sky130/IHP derived selectors still need exact resolution. Oracle positive
  and negative controls are present, while live oracle/ab25 is investigating
  OQ-009's GF Magic known-error zero; no oracle fixture is frozen. Integrator
  combined-regression evidence is still pending and must be appended when
  available. Earlier GDS whole-file timeout and all other historical caveats
  below remain in force.

## Core integration 2026-12-16 04:44 local — real flatten and corrected IO

* Core `c16cf68b2a` plus the merge of corrected IO `1ccd757cfa` has real
  flatten/nanometre tests on all three pinned libraries: GF180 nor4_4 71 shapes,
  sky130 or4bb_4 106 shapes, IHP a21o_1 66 shapes. `test_pdk.py`: 14 passed in
  192.23s; after the IO correction, PDK+CLI: 24 passed in 267.15s. An earlier
  full current merged suite was 91 passed in 530.34s, before these latest merges.
* Full vendor decks are *not* ready for CLI DRC: GF180 has unresolved `comp_mv`;
  sky130/IHP contain many derived `*...` selectors. Tests explicitly assert
  adaptation failure. A selected real cell being converted is not a DRC pass.
* Orchestrator has asked owners to stop expanding. Remaining for successor:
  integrate the completed designs tip `9b7409f719` (11 designs/1820 checks),
  run the final full 33-row null score grid and complete unfiltered regression.
  DRC needs source-backed resolution of derived selectors or an explicitly
  scoped sub-deck; never alias them or present a partial deck as full PDK DRC.
  Oracle remains under active development; no proctor review is requested.

## Core integration 2026-12-16 04:14 local — branch `role/silicon-core/2f78`

* Current committed increments: `d01e8d8f5b` deterministic `score-grid`,
  `d223e12ebe` real GDS/DEF SVG CLI, and `8a6b3539eb` strict GDS-to-DRC adapter.
  The first two were independently integrated by integrator/8af7. Adapter tests:
  exact `11 passed` in `test_pdk.py`; render+CLI exact `13 passed` earlier.
* `score-grid` reads the checked-in active manifest and emits one complete null
  score for every design × all three pinned PDKs. No leaderboard score is emitted
  and RV32E is rejected before a proctor sign-off. At the last merge the manifest
  had seven designs (21 null scores), but the prescribed ladder is still incomplete:
  mux_tree, decoder, ALU and register_file are owned by designs/0cb8.
* `render` now writes SVG for a GDS file or a DEF placement using exact pinned-PDK
  macro references. It supports all eight DEF orientations and rejects fractional
  GDS DBU placements. `place`, `route`, `extract`, `sta` and `sim` still honestly
  return 1; `drc` is not registered until real flatten/oracle evidence is ready.
* `pdk.gds_adapter.gds_polygons` consumes io/c898's fixed flatten contract,
  converts to integer nm (1000 DBU/um), resolves every deck selector before
  checking geometry, and inventories unreferenced raw `(layer,datatype)` pairs.
  Non-Manhattan/path geometry on a deck layer is an error. gf180 `comp_mv` and
  other derived selectors remain unresolved errors; no alias is guessed.
* Remaining integration: consume io/c898's committed `flatten_gds` and
  `convert_to_dbu`, test real hierarchical/unit examples on all three PDKs,
  then decide whether any deck is complete enough to expose as `drc` (unsupported
  rules must never be presented as a clean full-PDK result). Full unfiltered
  design ladder + score-grid run and proctor/oracle sign-off remain outstanding.

## 2026-12-16 — core CLI and source-backed GDS layer boundary (silicon-core/3cc3)

`pijl silicon cells --pdk P` (alias `cellgen`) now emits the cells generator's
stable JSON directly; `--output` writes a file. The root delegation and cells
CLI tests both pass. Source-backed core layer identities are exposed by
`Pdk.gds_layers()` and `Pdk.deck_layers(deck)` in `pdk/layers.py`. Identity is
always `(GDS layer, datatype)`, never layer alone. Tables cover the core mask
and routing layers for gf180mcu, sky130 and ihp-sg13g2, and unknown datatypes
remain distinct (`gds_<layer>_<datatype>`). The API rejects unmapped deck
selectors rather than reporting an empty layer as clean.

Exact checks: `PYTHONPATH=packages/pijl-silicon/src:src UV_PROJECT_ENVIRONMENT=/tmp/pijl-core-venv uv run --no-project --with numpy --with pytest --with scipy pytest -q packages/pijl-silicon/tests/test_cli.py packages/pijl-silicon/tests/test_pdk.py` passed 14 tests before the latest PDK additions; the final focused PDK suite passed 10 tests.

Open blocker: gf180mcu deck selector `comp_mv` has no unique identity in the
raw-GDS mapping subset verified so far; the loader rejects it. Also GF180's
`gf180mcuA-cifout.tech` describes only 3 metals, while `gf180mcuA-GDS.tech`
provides raw M4/M5 identities. These are not silently guessed. A GDS-backed
DRC CLI therefore remains unimplemented until an exact hierarchy/unit/layer
adapter exists. Render and the remaining stage-0 SVG work belong to the I/O
owner. No score, freeze, skip or stage-green claim is made here.

## 2026-12-16 — stage 0: installed PDK pins verified (silicon-core/b3ea)

`PDK_ROOT` is empty in the default shell; use **`PDK_ROOT=/opt/pdks`** for all
PDK and oracle commands. `/opt/pdks` is read-only and has not been modified.
Ciel is 3.3.0. These commands were run:

```sh
ciel ls --pdk-family=gf180mcu   # 354ca965b3ea7bc881dc849e27f00d1e1d7a2376
ciel ls --pdk-family=sky130     # 354ca965b3ea7bc881dc849e27f00d1e1d7a2376
ciel ls --pdk-family=ihp-sg13g2 # e73adb4045731ddec21634146d536380057f6a26
```

Each prints a harmless `no oauth token found for github.com` warning before the
hash. Installed variants are gf180mcuA/B/C/D, sky130A/B and ihp-sg13g2 plus
ihp-sg13cmos5l. Selected variants are gf180mcuA, sky130A and ihp-sg13g2.
Exact paths and library filenames are in `pdks.lock`. Paths in its `files`
maps are relative to `/opt/pdks/<selected_variant>` (a Ciel symlink), not to
`/opt/pdks/<family>/<hash>`. All 42 referenced files/directories exist.
Do not change these installed versions.

Environment detail: netgen is `/usr/bin/netgen-lvs` (there is no `netgen` on
PATH); oracle code must invoke `netgen-lvs`, for example `netgen-lvs -batch lvs`.
Compatibility of this Debian netgen with all three PDK setup files is not yet
established and belongs in OPEN-QUESTIONS.md if it fails.

## 2026-12-16 — stage 0: contracts recovered from salvage

`CONTRACTS.md` and `pdks.lock` were recovered from role/silicon-core/e39c's
salvage commit 014cdd62d0 and reviewed against BRIEF.md. The contracts define
the CLI/exit codes, PDK boundary, integer-DBU geometry, lossless and
second-pass-byte-stable I/O, and the all-null-until-run score schema. They do
not claim any stage is green. No oracle fixtures have been frozen and no
proctor sign-off has been requested or given. pijlium remains deferred.

Next concrete work: workspace/package metadata, `pijl silicon score` with the
complete null-filled schema, PDK loader and tests. GDS/LEF/DEF/.lib I/O,
geometry, cells, oracle and designs belong to their separate owners.

## Stage 0 — minimal package and command skeleton (2026-12-16)

Committed `pijl-silicon` package metadata and MIT license, read-only `pijl_silicon.pdk` loader, complete null-filled score schema, and the `pijl silicon` command registration. The root package exposes the `silicon` extra and the uv workspace contains the new member. Unknown stages exit 1 with an explicit message; they do not print fake passing results. The 9 package tests pass, including all three real installed PDK file checks. Reproduce with `PYTHONPATH=packages/pijl-silicon/src uv run --no-project --with pytest --with numpy pytest -q packages/pijl-silicon/tests/test_cli.py packages/pijl-silicon/tests/test_pdk.py`. The installed command was also exercised as `pijl silicon score inverter.json --pdk gf180mcu` and returned the full null score with exit 0.

Next owners still need to land I/O, geometry, layer/deck translation, render, oracle and cells-as-parts. Stage 0 is not green yet. DRC now has a concrete `check_layers(deck, shapes)` adapter contract; its coordinates stay in the input GDS integer DBU.
- OQ-017 is intentionally documented as a scored skip per proctor `d0802dcf22`, reviewed by silicon-audit/9c2b: **-10**; the real ngspice comparison remains unchanged **RED 0/4**, OpenSTA/Liberty tests are retained, and no sign-off or parity is claimed.

## 2026-12-17 — core CLI consumes additive DRC contact images (silicon-core/de7b)

Integrated the tested DRC consumer `3dfaa6e692` and changed only the core DRC
call path to invoke `check(deck, geometry.polygons,
contact_images=geometry.contact_images)`. Raw polygons, geometry diagnostics,
deck behavior, tolerances and fail-closed errors are unchanged. A focused CLI
control verifies both object identities and the raw polygon mapping; all
`tests/test_cli.py` controls pass: **30 passed in 33.83s** with
`PYTHONPATH=src:../../src PDK_ROOT=/opt/pdks` and numpy/scipy/pytest supplied.
Focused DRC CLI controls: **5 passed, 25 deselected in 0.74s**.

As a core-path smoke check (not an oracle parity claim), installed sky130
`sky130_fd_sc_hd__xor2_1` through `drc_path()` reports **14 violations and no
`li.5`**. The strict oracle result is owned and reported separately; this core
entry makes no stage, parity, freeze or proctor sign-off claim.

## 2026-12-17 — score resolves only committed netlist facts (silicon-core/0d47)

Audit `ff0b9573da` found that scoring the mapped GF180 inverter reported its
filename stem (`gf180mcu`) and left both instance counts null. Commit
`866dbe4aca` now reads the input cell-netlist JSON, uses its declared design
name, and reports physical and generic/cartoon instance counts. Generic gates
are cartoons even when a later placement could map them; mapped exports with
explicit `physical` annotations are real cells. Missing, malformed,
unclassifiable and PDK-mismatched inputs fail closed with no JSON success row.
The RV32E gate is unchanged.

Exact checks from `packages/pijl-silicon` with `PDK_ROOT=/opt/pdks` and
`PYTHONPATH=src:../../src`: focused score tests **11 passed**, and
`tests/test_cli.py tests/test_pdk.py` **64 passed**. The original root command
now reports `design=inverter`, `cells=1`, `cartoon_parts=0`. Every DRC, LVS,
routing and runtime value remains null because this command did not run those
stages. No score-history file, oracle agreement, stage/parity/freeze/RV32E or
proctor sign-off claim was created.

Freshness at implementation start was main `13e89a9466`; main advanced
independently to `d3fd75c160` (simulator family dispatch and route clearance
fast paths) while this isolated score delta was tested. The score commit is
based on the former and touches only `cli.py`, `score.py` and `test_cli.py`.
