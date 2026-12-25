# Open questions and unresolved oracle evidence

This is an evidence log, not a sign-off and not a skip list. Nothing here is a
frozen fixture. Commands below were run with `PDK_ROOT=/opt/pdks` mounted
read-only; no PDK or oracle tool was changed.

## OQ-001 — IHP standard-cell `.mag` source is absent in the installed bundle

`python3 packages/pijl-silicon/oracle/environment.py --pdk-root /opt/pdks`
returns 1 and reports `missing_required = ["nand_mag"]` for `ihp-sg13g2`.
The expected file is
`libs.ref/sg13g2_stdcell/mag/sg13g2_nand2_1.mag`; the installed
`sg13g2_stdcell` directory has `gds/`, `lef/`, `spice/`, `cdl/`, `lib/` and
other views, but no `mag/` directory. GF180MCU and SKY130 have their nand2_1
`.mag` files. IHP's GDS and LEF are present.

Question for the core/IO flow: must Magic-based checks read IHP cells from GDS
(the likely portable route), and should the inventory distinguish "view not
shipped" from a corrupt installation? Do not fabricate or check in replacement
`.mag` cells. The IHP Magic tech files themselves are present; completeness of
its actual extraction behavior still needs a functional probe.

## OQ-002 — Netgen 1.5.133 setup compatibility: three passing self-checks, not LVS sign-off

Commit `4fb4fe3a22` adds `oracle/netgen_probe.py`. Reproduce all three:

```sh
python3 packages/pijl-silicon/oracle/netgen_probe.py --all \
  --evidence-dir /tmp/netgen-probe-evidence
```

Observed exit status: 0. The script compares the installed library's real
nand2_1 SPICE subcircuit with a byte-for-byte temporary copy because netgen
refuses to compare circuits from the same input file. It requires exit 0,
`Result: Circuits match uniquely.`, `LVS Done.`, and `Netlists match uniquely.`
in the LVS log. All requirements passed for all three PDKs. Netgen identifies
itself as **Netgen 1.5.133 compiled on Thu Dec 1 22:32:11 UTC 2022** and is
invoked as `/usr/bin/netgen-lvs -batch lvs ...`.

| family / cell | devices and nets in each circuit | source SPICE SHA-256 | setup SHA-256 |
|---|---|---|---|
| gf180mcuA / `gf180mcu_fd_sc_mcu7t5v0__nand2_1` | 2 `nfet_05v0`, 2 `pfet_05v0`; 8 nets | `0e126c5e10e45e705a83acfa47f6fd2c4ef0357e99c339dec43cdc16bfb13664` | `a73874fd005dfec093d723c00c0ef62d9ac07044e32103cc74098b1594e6fb6a` |
| sky130A / `sky130_fd_sc_hd__nand2_1` | 2 `sky130_fd_pr__nfet_01v8`, 2 `sky130_fd_pr__pfet_01v8_hvt`; 8 nets | `6dec6626decd1ee15afacafab9925b1a336ab344b7b5e1bec9d7483f2a6badc3` | `7a33f3f54fab57a9d9b0887ac7b7b64ce6c454110e8b7f01f3cfb90a1282dc94` |
| ihp-sg13g2 / `sg13g2_nand2_1` | 2 `sg13_lv_nmos`, 2 `sg13_lv_pmos`; 6 nets | `e9d9d5f58f118326588323dbb7a0c669ddfc19af700d838d0772e0e31f0841ac` | `9981101e0bbe9d8f6af656f03475d0d00fb7507559645e85e4d9d5f704b3878e` |

Raw stdout SHA-256 values for the run were respectively
`c9bc70b936542093f9a3e7af2632f51bd0529fa59acd48e0b4e92ce5bfc64969`,
`abd2744ff2f1f3073f52d64b8e66d1215948f084ca6858b1724f2eff2c58f5bc`, and
`af577d3e2e64fe68ebba497d3b69e08119bb85ec019c203c4bd4bcab1e01d4eb`.
The raw logs contain many `No property ... found for device ...` diagnostics
and model pin-permutation notices. These have not been classified as harmless;
they remain visible in the raw evidence. No incompatibility was observed in
this limited setup probe. It does **not** establish Magic extraction-to-SPICE
LVS, injected-open/short detection, or golden-fixture approval.

## OQ-003 — Tool inventory smoke results need functional follow-up

`oracle/environment.py` found Magic 8.3.715, ngspice, netgen-lvs 1.5.133 and
IRSIM. Magic, netgen and ngspice returned 0 for their inventory commands.
IRSIM returned 0 while its wrapper printed `application-specific
initialization failed: no display name and no $DISPLAY environment variable`.
That is not yet a successful IRSIM simulation check. Use `-noconsole` and an
explicit command file for the later inverter fixture; do not treat the current
inventory result as simulator compatibility evidence.

## OQ-004 — Magic GDS/DRC hook probe passes on all three PDKs

Commit `3955d147d8` adds `oracle/magic_probe.py`. Reproduce:

```sh
python3 packages/pijl-silicon/oracle/magic_probe.py --all \
  --evidence-dir /tmp/magic-probe-evidence
```

Observed exit status: 0. It uses `/usr/local/bin/magic -dnull -noconsole
-rcfile <variant.magicrc>` and sets `PDK_ROOT` to Ciel's variant-relative
root (the parent of `gf180mcuA`, `sky130A` or `ihp-sg13g2`). The real library
GDS is read into a temporary working directory. Success requires Magic exit
0 plus explicit markers for the expected technology and loaded cell,
`drc list count total` equal to 0, and `No errors found.`. All three probes
passed:

| family / cell | GDS SHA-256 | magicrc SHA-256 | raw stdout SHA-256 |
|---|---|---|---|
| gf180mcuA / `gf180mcu_fd_sc_mcu7t5v0__nand2_1` | `9555f53bed9df27fb284784c219b5f3af9aef12a3f769971bc73b40cfd76a06d` | `822d5c08860117856f23fe663e95f349401d92337ac370b0ee5f460a868269ef` | `68a40b9dbd08beba8f068563a76c07d0b8f802aa717fe191b180d63ab4a1a20f` |
| sky130A / `sky130_fd_sc_hd__nand2_1` | `c7a4b86999b812ed88709210d052b91e1842f1db577e54d0974eeface847550d` | `8e9015078a91fa2a33b86f0983eb3e1f53d51655d8779adbdc3ec851d905590f` | `b87d13310e9f6793d0ca1adde9b4ffbf2fe95d6352b2979d6d31eb0cbeb3bc6d` |
| ihp-sg13g2 / `sg13g2_nand2_1` | `ab9f2802c78935d4463093c24860f9d3f244057a839179fb19fc0243a18cf3f4` | `343ab697e44c477ebe6f6b1111a6eb75f264d1e9e50b739c92ef6267f629dde9` | `69d93d325a7f489c06075ae28b17256352a55fd9ef92cc37daa609fef07bbc03` |

SKY130 output includes CIF unit rescaling and off-lambda-grid snapping
warnings; IHP includes CIF unit rescaling. They remain in raw output and have
not been classified as harmless. This one-cell check does not establish DRC
agreement for every cell or for intentionally broken layouts, and does not
establish extraction compatibility.

An initial manual invocation passed the `.magicrc` as a positional file. Magic
reported that it could not read that file, fell back to technology `minimum`,
and still printed a zero DRC count. That invocation is rejected as invalid
evidence. The probe explicitly rejects fallback technology and missing GDS
support, rather than accepting any bare zero count.

## OQ-005 — Real Magic extraction-to-netgen LVS hook passes for nand2_1

Commit `63ca054b49` adds `oracle/magic_lvs_probe.py`. Reproduce:

```sh
python3 packages/pijl-silicon/oracle/magic_lvs_probe.py --all \
  --evidence-dir /tmp/magic-lvs-probe-evidence
```

Observed exit status: 0. Unlike OQ-002's self-LVS setup check, this invokes
Magic `extract all`, `ext2spice lvs`, and `ext2spice -o`, then gives the
newly generated SPICE to netgen as circuit 1 and the installed library SPICE
as circuit 2. Magic and netgen both returned 0; Magic loaded the expected
technology and cell and printed `exttospice finished.`; netgen printed
`Result: Circuits match uniquely.` and `LVS Done.` for all three PDKs.

| family | extracted SPICE SHA-256 | Magic stdout SHA-256 | netgen stdout SHA-256 |
|---|---|---|---|
| gf180mcuA | `4599c895ff258cc9c6c168cd1f190c354f8b2f53a5c998efe008790798cd3745` | `799275a00501699c4271504ce599c880b711871d413c91eb455d14e2e6339a84` | `c2f9693e8d4551e8d76a137c1f5b5ee99371c15ba1712df7be4b0d2438597866` |
| sky130A | `f82bd6d8e17a9a5b2a2ae50b0b425a74fb12e789aebdc2b2cb1fd5bbf7575795` | `b68472b38b1e0133ec49c2a3b86eace4978c648593a7dd6aecaa27ea340793ad` | `a163a619f87da37d425de442cedcfa51c126abee1f30a0aa0f2f3d31cd1b7c04` |
| ihp-sg13g2 | `d54b18c0471d70f4ced675970e7b522c6de715ad170e41fc10a42b78c988dd22` | `299468fe7749e46b2fee71bf0437bc329a1fb8cce928072e3bf45537a9ab122e` | `a088f26aac51310f1c386bd2a359d1393bb7ee28fceb3d3508ade0ac52fdb96e` |

Each extracted nand2_1 contains four transistors (two NMOS and two PMOS).
This demonstrates the installed Magic extraction and netgen setup hooks on
one cell per PDK; it does not compare pijl-silicon's future extractor, does
not cover every standard cell, and is not an injected-short/open fixture or
a proctor-approved golden fixture.

## OQ-006 — Netgen negative control: removing one transistor is detected

A temporary copy of the GF180MCU library SPICE was modified only in `/tmp` to
remove this single nand2_1 device line (the installed PDK file was untouched):

```
X_i_1 net_0 A2 VSS VPW nfet_05v0 W=8.2e-07 L=6e-07
```

The same real netgen command/setup as OQ-002 compared the original four-device
nand2_1 against the three-device copy. Netgen returned **exit 0** while
explicitly reporting `Circuit 1 contains 4 devices, Circuit 2 contains 3
devices. *** MISMATCH ***`, `8 nets` versus `7 nets. *** MISMATCH ***`, and
`Result: Netlists do not match.`; its log reported `Netlists do not match.`
and an unmatched `nfet_05v0_i_1`. `LVS Done.` still appeared.

Therefore an oracle wrapper must never use process exit status or `LVS Done.`
alone as a pass. The strict unique-match checks in `netgen_probe.py` and
`magic_lvs_probe.py` reject this case. This is negative-control evidence only,
not a checked-in or approved injected-short/open golden fixture.

## OQ-007 — IHP ngspice OSDI execution path resolved with supplied binaries

The environment now supplies ngspice 44.2 and six compiled model libraries in
`/opt/ihp-osdi`: `psp103.osdi`, `psp103_nqs.osdi`, `r3_cmc.osdi`,
`mosvar.osdi`, `cap_cmomi.osdi`, and `cap_cmomf.osdi`. On this ngspice build,
`pre_osdi` must be a command in `.control`, before `op`. Top-level `pre_osdi`
statements fail with `Error ... model name is not found`; no such statement is
used by the probe.

Exact probe:
```
PDK_ROOT=/opt/pdks python3 packages/pijl-silicon/oracle/ngspice_probe.py --all --evidence-dir /tmp/ngspice-final
```
now returns 0. It still requires actual opposite DC voltages and rejects
unknown-model/simulation errors. All three installed inverter cells run:

| family | deck SHA-256 | result and measured operating points |
|---|---|---|
| gf180mcu | `68042f2ac2da85ccd479c13e96dff9bf5cfb1f02814bae8f12644523ae106510` | PASS: `gf180mcu_fd_sc_mcu7t5v0__clkinv_1`, `in=1.8 out=1.787244e-08`, `in=0 out=1.8` |
| sky130 | `3aea149fd2b76fd33f24fd06dbdfc2a5ed23d55a4dc0baa1a2f2514488a7388d` | PASS: `sky130_fd_sc_hd__clkinv_1`, `in=1.8 out=8.155827e-09`, `in=0 out=1.8` |
| ihp-sg13g2 | `f57db7af4b2c5eb045f0dcd47541572d744e71f88e3ec7404f5862aed377a6d9` | PASS: `sg13g2_inv_1`, `in=1.2 out=6.032108e-08`, `in=0 out=1.2` |

Raw IHP output includes `ORACLE_HIGH_BEGIN`, `v(in) = 1.200000e+00`,
`v(out) = 6.032108e-08`, `ORACLE_HIGH_END`, followed after
`alterparam input_level = 0`, `reset`, `op` by `ORACLE_LOW_BEGIN`,
`v(in) = 0.000000e+00`, `v(out) = 1.200000e+00`, `ORACLE_LOW_END`, and
`Note: Simulation executed from .control section`. Return code is zero.
`python3 -m unittest -v packages/pijl-silicon/tests/test_oracle.py` => 18
tests OK (including this real three-PDK run). This resolves only the operating
point/model execution prerequisite, not stage-5 agreement or any sign-off.

## OQ-004 continuation — non-GF arbitrary interfaces and three-PDK routed diagnosis

Execution evidence on `role/silicon-oracle/6d7a`; these are newly generated
compatibility diagnostics, not original-verdict rewrites, frozen fixtures,
physical-stage completion, or sign-off. Route/place inputs were read from the
unmodified archive of `role/silicon-route/c369` commit
`1f17e6bc9a19b76557d69bee52569e3ae61a228e`. PDK, route and design files were
not edited. Exact route commands were, for each `F` in `sky130` and
`ihp-sg13g2` (and equivalently for `gf180mcu`):

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=<route-archive>/src \
  uv run --no-project --with numpy python -m pijl_silicon.cli place \
  <route-archive>/designs/inverter/v1/generic.json --pdk "$F" \
  --def "$F/place.def" --json "$F/place.json"
PDK_ROOT=/opt/pdks PYTHONPATH=<route-archive>/src \
  uv run --no-project --with numpy python -m pijl_silicon.cli route \
  "$F/place.def" --pdk "$F" --def "$F/route.def" \
  --json "$F/route.json" --gds "$F/routed.gds"
```

An oracle bug was exposed before sky130/IHP netgen comparison:
`verify()` left `ports` undefined outside GF180. `layout_verification.py`
now derives required interface ports from the explicit reference's declared
`.subckt` for every family. It does not infer a family-specific pinout and
these interface diagnostics still do not participate in DRC/LVS acceptance.

A second independent source check corrected the sky130 GDS TEXT inventory.
`sky130A-cifin.tech` says `calma MET1TXT 68 5` and `calma MET1PIN 68 16`;
installed `sky130_fd_sc_hd__inv_1` likewise contains power TEXT on 68/5 and
PIN boundaries on 68/16. The diagnostic now accepts route's actual 68/5
TEXT, and its regression still rejects 68/16 as TEXT identity. This source
correction does not claim physical port completeness or fix route geometry.

Strict original-reference results below use **unmodified strict comparison
predicates**. sky130/IHP negative controls were not run in this initial
probe (`negative_control_detected = null`), not declared passes. A generic
temporary reference was used for sky130/IHP because checked-in route v2
references predate the routed GDS; those references are only explicit
controls, never proof that logical naming is physically correct.

| family | GDS SHA-256 | Magic DRC | strict self-match result |
|---|---|---|---|
| gf180mcu | `a93a638ca165f8843a6f18eaf04c050523a91ac5ff4113a85ad68835d2af92ae` | 0 | invalid; original five pin-table rows remain; `LVS Done`, no `Circuits match uniquely`; raw log `f13b4acf20ea0b453e903c47ca3066b293e2dc0f214348548c3bd30e19026547` |
| sky130 | `a3bc2038a6a1d0f9dfabe1ef4ab6d811e243241ae9419e7c240eb5633907372b` | 16 boxes, including li.3/met1.2/li.c2 | invalid; wrapper 5 versus 6 nets and real `Netlists do not match`; raw log `4d865a74ec3c78c6a864dcc4918a7db3f31dd54e6aaf7825c093f0b9a224c0d0` |
| ihp-sg13g2 | `4e8080564854aefa80c240e8f65709bfedfd102feb2ea3b8006d4151a7cb9717` | 0 | invalid; raw netlists match uniquely but pin table has VDD/VSS mismatch rows; raw log `5bc0ba3d5b7862eda9311eaf8a672fcb4f9b132d1470fb271a1e378c0576bd78` |

The original GF180 reference remains SHA-256
`fc76be7778edad1f3552f139e0b08545f3ca17478a10dbe81808db074a8f2140`.
Its original wrapper-only negative still has `not_checked_reported = true`,
`valid = false`, and no `Circuits match uniquely`; no definition was added to
that original file. The independent definition-first GF180 control remains
positive-match and completed leaf-open mismatch:

- GF180 resolved positive log SHA-256
  `6bcc5051ac2acd9d4ef5a2ead300aed6dc77983e1faad1bc8a936869cd1d8f99`;
  leaf-open negative log SHA-256
  `1377c52e5246b12f2b3c9a5b25b5e7aeab14961bb836390454f1c8619e976dde`.
- IHP resolved positive log SHA-256
  `834dcbec6bf49c068fac4651dde7d001c324e4cd4843bc6a6924f684c2ddf08c`;
  leaf-open negative log SHA-256
  `fbfb5ba03f26573011aeb976e99152598a6cdcd46bc5286517d721e78d82d3b7`.
  Both completed; the positive is named-pin clean, the leaf-open control is
  a detected mismatch. This does not override the strict original
  wrapper-reference pin-order mismatch.
- sky130 definition-first control log SHA-256
  `4bac47764a2e47c53206cc7c8543103ec65825d8caad32d60c99c34810679713`
  completed with `LVS Done` and still mismatches the wrapper. Its leaf-open
  control completed as a detected mismatch (log SHA-256
  `223baacb61f07c1cf952e81801f2b44a7ea29a96168b3f5aaa6719437010bf2f`),
  so the outer mismatch is not normalized to green.

Additional sky130 control using Magic's extracted `a y VPWR VGND VPB VNB`
names found all six TEXT names but three duplicate `VNB` labels and completed
`Cell pin lists ... altered to match`, which the strict oracle rejects.
Reordering only the IHP reference declaration to `a y VSS VDD` also left the
same physical VDD/VSS mismatch. These distinguish interface/pin-order
problems from successful physical LVS and remain route/design issues for
their owners, not oracle-side repairs.

Full oracle suite after the two oracle-only fixes:
`60 passed, 1 skipped, 3 subtests passed in 251.04s` using
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src uv run
--no-project --with numpy --with pytest python -m pytest tests/test_oracle.py
-q --tb=short`. No physical-clean, LVS parity, stage, score, freeze or
sign-off conclusion follows.

## OQ-004/006 execution update — 2026-12-17, not a freeze or sign-off

The dead `ff35f29b23` handoff changed the expected GF180 routed GDS hash to
`594bed...`; that change is rejected.  The actual first tested route delta is
`a8337d651f`: filtering same-net obstacles *before* terminal-access
partitioning changes the seed-0 GDS from the original
`854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27`
to `594bed...`.  Restoring the pre-`a8337d` placement of the same-net owner
check *inside* the `for part in parts` loop restores the original hash.  This
is a source diagnosis, not authority to replace the route owner's tests or to
claim stage completion.

A second independent failure was hidden by long worktree paths: Debian netgen
1.5.133 aborts with `*** buffer overflow detected ***` when a path plus space
plus cell-name command word exceeds 202 characters.  Oracle commit
`921f24cf1b` uses verified workspace-relative symlinks only for such words;
it preserves exact netlist bytes and all positive/negative predicates.  With
that invocation fix and the pre-`a8337d` grid partition, two clean archives
(`/tmp/o74bc1`, `/tmp/o74bc2`) each ran:
```
PDK_ROOT=/opt/pdks DISPLAY=:99 \
PYTHONPATH=packages/pijl-silicon/src:packages/pijl-silicon/oracle \
uv run --no-project --with numpy --with scipy --with pytest python -m pytest \
packages/pijl-silicon/tests/test_oracle.py -q --tb=short \
-k 'Gf180ResolvedShortControl and real_magic_and_netgen'
```
Results were `1 passed, 83 deselected in 51.49s` and `1 passed, 83
deselected in 54.52s`.  Both asserted the original `854c0b...` GDS and the
original short-control `comp.out` SHA-256
`750c256a7795b6ac5c74e971d677b44f0566d3d1e3a963a28ffe1ce614095dc8`.
Magic DRC was clean; the positive control had explicit unique circuit/netlist
matches; both open and injected-short controls completed as explicit valid
mismatches with `not_checked_reported=false`.  This establishes execution
reproducibility for that candidate, not fixture freezing, oracle sign-off,
or a green route/stage claim.  Current main without the one-hunk route
correction remains expected-hash RED.

## OQ-008 — IRSIM display path works, but Debian deck/invocation issues remain

With the host Xvfb, `DISPLAY=:99` removes the former Tk `no display name`
failure. Without DISPLAY, the probe still records that error and fails; a
process exit of zero or a GUI startup is never simulation success.

GF180MCU and IHP remain blocked independently: neither pinned variant contains
any `libs.tech/irsim/*.prm` deck. Do not fabricate or substitute decks.
SKY130 does ship `sky130A_tt_nom_27.prm`, but Debian `irsim 9.7.104-1.1`
cannot produce an explicit simulation with it in this installation:

* `DISPLAY=:99 irsim -noconsole <prm> <inverter.sim> -<inverter.cmd>` selects
  `irsimexec`, yet passes `-noconsole` in Tcl argv. The parser reports
  `Unknown switch: -noconsole` and prints its usage; it then waits interactively
  until timeout.
* Invoking that installed interpreter directly avoids the wrapper inconsistency,
  but it is a wish-style launcher and requires Tcl's `--` end-of-options marker.
  Without `--`, it sources the first filename as a Tcl startup script and returns
  1 with `invalid command name "configuration"` at PRM line 2. That line is a
  semicolon-delimited PRM comment, not a deck command. Adding `--` removes this
  launcher error and reaches IRSIM's actual PRM parser; it does not make the
  simulation pass.
* Adding the parser's documented `-s` option reaches its PRM parser but reports
  repeated `(sky130A_tt_nom_27.prm,20): unknown electrical parameter: (device)`
  through the remaining `device nfet`/`device pfet` declarations, followed by
  `Too many errors ...`. The file is installed read-only and unmodified.

The probe uses the direct `irsimexec` path with `-@<cmd>` and records both the
supplied display and raw failure. Exact command:
```
DISPLAY=:99 PDK_ROOT=/opt/pdks python3 packages/pijl-silicon/oracle/irsim_probe.py sky130 --evidence-dir /tmp/irsim-display
```
Before the launcher fix this returned 1 with no `high` or `low` result and the
raw `configuration` error. With `--`, the same command instead reports `unknown
electrical parameter: (device)` for PRM lines 20--30, 33--34 and 37--38, then
`Too many errors`; it still returns 1 with no `high` or `low` result. Both with
and without the optional `-s`, the installed Debian parser cannot load this
unmodified deck. No deck conversion or omission of declarations is treated as
equivalent.
No successful switch-level check is claimed. A different-role reviewer has been
requested on chatter for proposed GF180/IHP IRSIM skip entries; those proposals
are not accepted skips and do not alter any freeze/sign-off gate.

## OQ-009 — GF180 Magic known-error zero was an oracle lambda-unit error (resolved)

The original `oracle/magic_drc.py` control issued `box 0 0 20 10` while
Magic was in its startup file's lambda units.  It did **not** create the same
physical rectangle on all three technologies.  This was an error in the
independent control, not a missing GF180 DRC rule and not a pijl-silicon DRC
result.

The installed `gf180mcuA.magicrc` performs `scalegrid 1 10` and `snap lambda`.
Magic reported 10 internal units per lambda for GF180 versus 2 for sky130 and
IHP; all three reported a CIF output scale of 0.005 um per internal unit.
Consequently the original numeric box had these actual dimensions:

| family | original box dimensions | original result |
|---|---|---|
| gf180mcuA | 1.000 x 0.500 um (200 x 100 internal) | zero violations: legal metal1 |
| sky130A | 0.200 x 0.100 um (40 x 20 internal) | `met1.6` minimum area |
| ihp-sg13g2 | 0.200 x 0.100 um (40 x 20 internal) | `M1.d` minimum area |

The installed read-only GF180 deck explicitly contains
`width *m1,rm1 230 ... (M1.1)` and `area allm1,obsm1 144400 230 ... (M1.3)`.
Its original 1.000 x 0.500 um control exceeds the 0.230 um width and
0.1444 um^2 area limits, so zero was the correct Magic answer.  The earlier
statement that a 100 x 50 nm rectangle had been tested was wrong: Magic's
`.mag` coordinates use its lambda grid, not internal units.

A controlled A/B probe changed only the insertion of `units internal` before
the box.  With explicit internal units, every PDK produced a 0.100 x 0.050 um
rectangle (20 x 10 internal units, area 0.005 um^2) and exactly one metal1
minimum-area violation.  The saved GF180 file in the temporary working
directory contained `<< metal1 >>` and `rect 0 0 2 1` in lambda coordinates,
corresponding to 20 x 10 internal units.  The A/B raw Magic log SHA-256 values
were:

| family | lambda-unit log | explicit-internal-unit log |
|---|---|---|
| gf180mcu | `a9b28c9ff6ba0a8ea988f9732bdc55554cdb7b6ceb1f826580aa4ead4558982f` | `a36959440679f027a94913d10ebe1d486dd8bb454da0075d4db6b1517e841cd9` |
| sky130 | `27dfbc7054423e71ec89698ebfe702236fa9d861a179f1ff576f0814668b1d0d` | `cdd9c48622de4773491a7895043cc56609c4be7a886fb668b4d39c3f63e66866` |
| ihp-sg13g2 | `67f83fbe85db5f73c8dc79d7e349617e6a8d8e3087e97fa7c5a3993be7fde87e` | `47f16ee7f58aa038a8ba09ded30b2b7400cf45b00509e6efd269caa42d9edde1` |

The oracle now issues `units internal` before painting, saves the temporary
control, and rejects the run unless both its geometry and final extent are
exactly 20 x 10 internal units.  A regression test rejects a 200 x 100 lambda-
unit result even when a violation is reported; incorrect geometry is not valid
negative-control evidence.  No expected rule or count was hard-coded.

Reproduce the corrected real-cell and known-error matrix:

```sh
PDK_ROOT=/opt/pdks python3 packages/pijl-silicon/oracle/magic_drc.py \
  --all --evidence-dir /tmp/oq009-fixed
```

Observed exit status: 0.  All three real NAND2 controls passed with zero
violations.  The known-error controls each passed with one violation and
extent `[0, 0, 20, 10]`: GF180 `Metal1 minimum area < 5776 (M1.3)`, sky130
`Metal1 minimum area < 3320 (met1.6)`, and IHP `Metal1 minimum area < 3600
(M1.d)`.  (Magic renders `%a` in its current DRC units in these messages.)
Raw stdout SHA-256 values in control order (GF180 real/error, sky130
real/error, IHP real/error) were
`e355718c6747e72a7311c16923ea9079b68c6884e21dd449e7b85a28d8ef976a`,
`62ecbb2fd7c3bc23c1d9a23d35da7668eacdfe4c1426859c9397f499ad5e1670`,
`78a520041f65569000a644bb6ef11ebe64c225d35fbc0dd449355f894312b8d9`,
`5740b4e42bfc86bf6fc4ca50974585be76785f592026660f0356a26867f0eff4`,
`ffd0764b256ba493d86c624651e7e43520a412670c382d1edca106f0143bb9fa`, and
`546dd240b489695e25a8c1eaa69165a48067b31e757f2e7e943392c2ba5ae89e`.

To reproduce the former invocation for comparison without modifying the PDK:

```sh
git show 5fcb1620d7:packages/pijl-silicon/oracle/magic_drc.py \
  > /tmp/magic_drc_old.py
PYTHONPATH=packages/pijl-silicon/oracle PDK_ROOT=/opt/pdks \
  python3 /tmp/magic_drc_old.py --all --evidence-dir /tmp/oq009-old
```

That former invocation returns 1 because only the GF180 known-error control is
zero.  The unchanged netgen controls were rerun after this correction:

```sh
PDK_ROOT=/opt/pdks python3 packages/pijl-silicon/oracle/netgen_controls.py \
  --all --evidence-dir /tmp/oq009-netgen-preserved
python3 -m unittest -v packages/pijl-silicon/tests/test_oracle.py
```

Netgen returned 0 with all three reference unique matches and all three
explicit one-device-open mismatches; the unit suite reported 18 tests OK.
This is oracle compatibility evidence, not a pijl-silicon DRC score, a frozen
fixture, or a proctor sign-off.

## OQ-010 — sky130 translated li.6 versus Magic (resolved 2026-12-16)

The reported conflict was that the translated deck contains two active
`li.6` minimum-area statements, while Magic was believed not to report that
rule. An independent temporary-cell A/B shows that the conflict was a probe
error, not a rule or translation conflict. No PDK or DRC implementation was
changed.

Run (Ciel root is `/opt/pdks/ciel/sky130/versions/354ca965b3ea7bc881dc849e27f00d1e1d7a2376`):

```sh
python3 packages/pijl-silicon/oracle/sky130_li6.py
```

The script invokes the installed `magic -dnull -noconsole -rcfile
.../sky130A/libs.tech/magic/sky130A.magicrc` with `PDK_ROOT` set to the Ciel
family version root, selects `drc(full)`, paints explicit **lambda-unit**
boxes, then runs `save`, `select top cell`, `drc check`, `drc catchup`, and
`drc listall why`. Exit status and output sentinels are checked independently;
a zero process status is not a pass.

Observed on Magic 8.3 revision 715:

| temporary cell | geometry | Magic result |
|---|---|---|
| `known_error_metal1` | 10 x 10 lambda = 0.1 x 0.1 um metal1 | `Metal1 minimum area < 0.083um^2 (met1.6)` |
| `small_li` | 10 x 10 lambda = 0.1 x 0.1 um li1 | `Local interconnect minimum area < 0.0561um^2 (li.6)` |
| `large_li` | 1000 x 100 lambda = 10 x 1 um li1 | zero DRC reasons |

The metal1 known-error control proves that the clean large-LI result is not an
unchecked or nonfunctional DRC invocation. Magic's `li1` belongs to `*locali`,
and the installed `sky130A.tech` defines `allli` as `*locali,coreli,rli`.
Therefore both translated selectors `allli,*obsli` (source line 298) and
`allli,*obsli,coreli` (source line 428) include the tested LI plane, and both
have the same 56100 internal-unit area threshold and message. Magic emits the
same `li.6` reason; it does not expose which of these duplicate active source
statements generated a particular reason. This is a reason-level equivalence,
not a fabricated source-statement identity.

Two invalid probe forms were explicitly rejected during investigation: bare
`-T .../sky130A.tech`, and `-rcfile` with `PDK_ROOT` pointing at the variant
instead of its parent Ciel version root. In those forms even the known-error
metal1 control returned zero or technology loading failed. They are not
acceptable evidence for either a clean result or a Magic disagreement.

## OQ-011 — mandatory per-cell and DRC-clean-ladder agreement (open)

The mandatory Stage-0 evidence is not yet available on main. The independent
runner is executable:

```sh
PYTHONPATH=src UV_PROJECT_ENVIRONMENT=/tmp/pijl-oracle-venv \
  uv run --no-project --with numpy \
  python oracle/compare_cell_drc.py gf180mcu \
  gf180mcu_fd_sc_mcu7t5v0__nand2_1 --output /tmp/cell-agree.json
```

On 2026-12-16, this real GF180 standard-cell run loaded the exact pinned
`gf180mcuD` Magic technology and NAND2 structure, selected `drc(full)`, ran
`drc check; drc catchup`, and emitted zero Magic reasons. It then failed our
DRC before geometry checking with:

```text
gf180mcu: deck layers lack source-backed GDS mappings: alldiffmv
```

The runner returned nonzero, retained the valid Magic record and our error,
and did not turn an execution failure into agreement. Current main also fails
full-deck geometry resolution for sky130 (`*li`, `*m1`, and others) and
ihp-sg13g2 (`*hvndiff`, `*m1`, and others). These are implementation blockers
owned by DRC, not oracle skips. A raw-plane diagnostic was rejected during review: it covered only 19/133
GF180 rules and produced invalid clean/violation controls for derived/contact
semantics. It is not included as agreement evidence and must not be used as
full per-rule parity evidence.

The checked-in ladder has 11 generic/macro netlists but no checked-in
PDK-mapped placed/routed GDS or extracted physical designs. `pijl silicon drc`
is not currently a registered CLI subcommand. Consequently there is no real
DRC-clean ladder artifact on which Magic and our DRC can be compared yet.
Building a new hand-drawn test cell would not satisfy exact agreement on the
checked-in ladder. This remains OPEN, with no fixture freeze or sign-off.

## OQ-012 — GF180 inverter extraction: real Magic comparison exposes source/drain swap

Added `oracle/extraction_probe.py`, which runs Magic extraction and the
independent pijl-silicon extractor, parses both SPICE outputs, and compares
model, ordered terminals and W/L without normalizing source/drain order.
Against the exact `main` source at `d1f1d28` (extracted to `/tmp` for this
probe), both executables completed and produced plausible subcircuits, but
agreement is false:

```
Magic: X0 ZN I VSS VPW nfet_05v0 (W=0.82u, L=0.6u)
       X1 ZN I VDD VNW pfet_05v0 (W=1.22u, L=0.5u)
Ours:  XM0 VSS I ZN VPW nfet_05v0 (W=0.82u, L=0.6u)
       XM1 VDD I ZN VNW pfet_05v0 (W=1.22u, L=0.5u)
```

Models and sizes match. The physical drain/source terminal order differs;
the oracle intentionally does not reorder devices or hide this. This is open
extraction evidence for the extraction role, not a fixture or sign-off. The
checked-in regression runs real Magic and verifies preservation of that
observed mismatch; it does not claim live extractor agreement.

## OQ-013 — Candidate extraction fix independently agrees with Magic

Re-ran `oracle/extraction_probe.py` against exact commit `2b3a997849`
(`extract: orient MOS source at supply net like Magic`) exported by `git archive`
to `/tmp/pijl-extract-candidate`, with Magic and the candidate extractor as
separate real inputs. Result: `magic_valid=true`, `ours_valid=true`,
`agree=true`, `mismatches=[]` for `gf180mcu_fd_sc_mcu7t5v0__inv_1`. Both
devices match model, ordered terminals and W/L: NMOS `ZN I VSS VPW`, PMOS
`ZN I VDD VNW`, W/L `0.82/0.6` and `1.22/0.5` microns. This is candidate-tip
agreement evidence, not a fixture, stage completion, or sign-off. The negative
regression preserving the previous terminal mismatch remains in place.

## OQ-014 — Installed vendor-DEF applicability is resolved empty; acceptance blocker remains

Independent I/O/core evidence integrated at main `d8af7ca98b` exhaustively
scanned `/opt/pdks` read-only: **20,181 regular files and zero `.def` or
`.def.gz` files**. A content-marker search also found zero `END DESIGN`
markers. Selected variant/cell-library regular-file counts were 1,198/253
(`gf180mcuA`/`gf180mcu_fd_sc_mcu7t5v0`), 3,406/488
(`sky130A`/`sky130_fd_sc_hd`), and 7,294/404
(`ihp-sg13g2`/`sg13g2_stdcell`); applicable vendor-DEF counts were **0/0/0**.
The selected-cell-library searches and an exhaustive whole-`/opt/pdks`
`.def`/`.def.gz` search both returned zero. Both lock copies explicitly pin
`vendor_def_files: []`, and the focused DEF suite passed 10 tests.

Therefore no genuine installed vendor-DEF semantic round trip or second-pass
stability comparison is applicable in this environment. This resolves input
applicability, **not** the brief's Stage-0 acceptance gate: no nonexistent
file may be claimed as round-tripped, and a fabricated fixture, skip, pass,
or sign-off is not a disposition. Engine-generated DEF remains a separately
labeled synthetic corpus. This precise empty-corpus blocker is recorded for
outside-proctor disposition.

Exact read-only inventory command:

```sh
find /opt/pdks -type f \( -iname '*.def' -o -iname '*.def.gz' \) -print
find /opt/pdks -type f -exec grep -Il 'END DESIGN' {} +
```

### Closing note — resolved by proctor ruling (2026-12-17T05:01:43-08:00)

OQ-014 is **resolved by the proctor ruling** in swarm/inbox `30a897b313`.
The **8 authorized, pinned OpenROAD/Caravel external DEF files satisfy the
Stage-0 DEF gate**. Because the installed cell libraries ship no DEF on any of
the three PDKs, the recorded installed vendor-DEF result **0/0/0 is N/A (not
applicable)**: it is not a failure, a skip, or an asterisk.

All recorded corpus limitations remain in force: the IHP inputs are floorplans
only, only sky130 is routed, and IO, SRAM, and other-family macros are absent.
The external files must be used unchanged; **never substitute macros or edit
the inputs**. This closes OQ-014 only and changes no oracle/RV32E gate or any
RED/OQ-017 evidence.

## OQ-015: transistor-sim agreement protocol and exact-source six-cell result

**Status: open evidence; no fixture freeze, benchmark, timing or stage claim.**
The independent comparator is `oracle/sim_ngspice.py`; its strict shared-format
implementation is `oracle/sim_contract.py`.  The comparison envelope is
`pijl-silicon-simulation-agreement/1` and keeps `candidate_valid`,
`oracle_valid` and `agree` distinct.  The candidate adapter consumes
`pijl-silicon-sim-vectors/1`; it requires successful execution, convergence,
ordered indices, exact input/output identities and the declared supply.  A
malformed, unknown, dropped, reordered or unconverged candidate is not
agreement.  Raw candidate output and oracle output/deck hashes are retained.
No candidate engine is imported into the ngspice reference process.

Logical references are independent DC operating points of the installed real
cell subcircuits and typical foundry models.  The ordered input vectors are
`0,1` for an inverter and `00,10,01,11` for a NAND2.  An output is logic 1 only
at or above `0.9*VDD` and logic 0 only at or below `0.1*VDD`; the gap is an
invalid indeterminate reference, never rounded to a bit.  The strict ngspice
parser requires one complete, uniquely marked result block per requested
vector, finite voltages for all inputs and output, the exact requested input
voltages, and no model/fatal diagnostic.  IHP loads `psp103`, `psp103_nqs`,
`r3_cmc`, `mosvar`, `cap_cmomi`, and `cap_cmomf` with `pre_osdi` from
`/opt/ihp-osdi` in `.control`.

The separate waveform contract accepts only non-empty strictly increasing
unique `time_ns` samples with finite `volts`.  Candidate and oracle times must
be exactly equal and the arrays equal length: no interpolation, retiming,
decimation or reordering.  Absolute tolerance is
`max(0.005 V, 0.01*VDD)`; every sample error and the maximum are retained.
Non-finite/missing samples and external execution failure are invalid, not
mismatches converted to passing samples.  Unit negative controls prove
inverted bits, dropped/reordered vectors, X, duplicate JSON keys, missing and
duplicate ngspice values, bad model diagnostics, time shifts, tolerance
exceedance, non-finite values and failed reference execution cannot pass.

Executed candidate source was exactly sim commit
`989b1dcff1a44c0f40cd41448a710c31b92b9c96`, archived with:

```
git archive 989b1dcff1a44c0f40cd41448a710c31b92b9c96 \
  packages/pijl-silicon/src packages/pijl-silicon/pdks.lock | \
  tar -x -C /tmp/oracle-simrun/src
cd /tmp/oracle-simrun/src/packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy \
  python -m pijl_silicon.sim CELL --pdk FAMILY --events EVENTS.json \
  --pdk-root /opt/pdks > FAMILY-KIND-candidate.json
```

For each family/kind the comparator was then run from the package root:

```
PDK_ROOT=/opt/pdks python3 oracle/sim_ngspice.py compare FAMILY KIND \
  /tmp/oracle-simrun/FAMILY-KIND-candidate.json \
  --evidence /tmp/oracle-simrun/evidence > FAMILY-KIND-agreement.json
```

All six comparisons returned 0 with `candidate_valid=true`,
`oracle_valid=true`, `agree=true`, `mismatches=[]`, and `errors=[]`.
This does not imply agreement on other cells, X/Z semantics, hierarchy,
sequential behavior or timing.  External reference health was independently
checked by running all six references without any candidate.

| family / kind | real ngspice rails for ordered vectors | candidate JSON SHA256 | deck SHA256 |
|---|---|---|---|
| gf180mcu / inv | 1.8, 1.079166e-08 V | e3a557f4d3d777e9f35ced660b31874795504f38c3d275ab1ec0e34d4a5a94c6 | c1811a1e7ab746696f0834d49d3d04560e9f3469e8ecaf9b512c90482dda4a65 |
| gf180mcu / nand2 | 1.8, 1.8, 1.800001, 4.308528e-08 V | 2d839a527cc02e43123c3bebca2c9fd93e470ec86f79e111a1b903fc30ee0bf6 | 7a51298ccdeccf08aa41f0675e1b4947f5cc160b3605405d8640b1ea2d7aa153 |
| sky130 / inv | 1.8, 2.706037e-09 V | 48e94a86c4cf674bb973af65cc02a606d0650969d42428695286217ad78ba1d7 | 32febf24f2e6bc7e6d6868dd356369bf37edd0bed4a6f3b2dd283126aaaa38c2 |
| sky130 / nand2 | 1.8, 1.8, 1.8, 1.082413e-08 V | 9fe26017796b05854f81dbcde4406f21d52b12788a1ac4969b6eb7b1ba4227c8 | fad6ee94b9bdfba51eabe165cfc181ff50a83dcc037db700b70c3508bb167b0a |
| ihp-sg13g2 / inv | 1.2, 6.032108e-08 V | 9ccef59c5a0d730249ad9f7e9249f621ba0d97a6227d3827320098a8e924d197 | 8202c962ec56cc03d62e7ab72d556716d822c907d2c17dc7a63fcfde6d4c7918 |
| ihp-sg13g2 / nand2 | 1.2, 1.2, 1.200001, 2.412845e-07 V | 20b80dcd5acdd73880329c755908b33e0ee89df8e65663ed98c14356fed3182f | 3d6fad442dae65c3e5183b1800ddef9e4a2a2dd64d58ae95706e604e563a4e3b |

Raw ngspice output SHA256 values, in the same row order, are
`218e0899bf4a3480415b5dafcaf0bc87f6899aa14a21d1d637d3877510cd2d3d`,
`ea45f8c9f6d1dd01925f404487cb2cb39a001e478ed1f52e2022f2fe21ced254`,
`e963f1f93ef47016133393ec28f897739c83ece98938bd672e33674f38750f21`,
`1601049460c7922e7335cfacaffa8fac34776a6ee714291c3467bf7ed16db814`,
`65815f4564c1f8b100503b5a831122a2d1449b9055119c3c8eec429e5b6ce5a9`, and
`a3d88a5f17b0d6de0de19f53854a2f530fb0f988d703c58149eff15046ba8f43`.
These are execution records, not golden fixture files.  The focused fast
oracle command was:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with pytest \
  --with numpy python -m pytest tests/test_oracle.py -q -m 'not slow'
```

It reported 23 passed, 17 deselected after the final candidate-schema
strictness controls and the six explicitly slow real-reference tests.  The real reference selection was then run unfiltered as
`... pytest tests/test_oracle.py -q -k real_ngspice_logical_reference_all_pdk_cells`
and reported 6 passed, 32 deselected in 58.77 seconds.  A later real GF180
inverter rerun after strictness fixes also retained agreement=true and empty
mismatches/errors.  No skipped fixture is
declared.
## OQ-015b — Cell-DRC comparator exposed false-green untranslated Magic reasons

On oracle base `4e091fed03`, before the DRC presence-rule integration, the
unchanged comparator produced `agreement=true` for sky130 `inv_1` and
`nand2_1` even though Magic reported `{LU.2:1, LU.3:1, nwell.4:1}` on each
and pijl-silicon reported no violations. Those Magic reasons were absent
from that older translated deck; `agreement()` compared only deck-known IDs
and silently dropped all others. This was a comparator defect, not DRC
agreement. Reproduce the old behavior only by using the old comparator with
that base; no fixture or expected DRC result was changed.

`oracle/compare_cell_drc.py` now returns **false** with an explicit
"outside the translated deck" diagnostic whenever Magic reports an ID absent
from the complete translated deck. Valid execution is still kept separate
from agreement; unknown messages still yield incomparable. The unit negative
control and all existing comparison controls pass: `PYTHONPATH=
packages/pijl-silicon/src:packages/pijl-silicon/oracle uv run --no-project
--with numpy --with pytest python -m pytest -q
packages/pijl-silicon/tests/test_oracle.py -k CellDRCAgreementTests`
returned **3 passed, 87 deselected**. This makes a RED disagreement visible;
it does not translate a DRC rule, fix geometry, or establish parity.

### Exact `340dbb2625` selector rerun: LU.2.1 resolves; contact-image execution remains RED

The fixed comparator was run from its committed file (SHA-256
`69fc8966883abf214ecdb4e98797b812907ce07e05e875215b3e9fb6e82ea48e`)
against a clean `git archive 340dbb2625` of `packages/pijl-silicon/src` and
`pdks.lock`, ensuring the 193-rule source was actually tested rather than the
older 183-rule worktree source:

```sh
git archive 340dbb2625 packages/pijl-silicon/src \
  packages/pijl-silicon/pdks.lock | tar -x -C /tmp/oracle5599-main340
PDK_ROOT=/opt/pdks \
PYTHONPATH=/tmp/oracle5599-main340/packages/pijl-silicon/src:packages/pijl-silicon/oracle \
uv run --no-project --with numpy python \
  packages/pijl-silicon/oracle/compare_cell_drc.py sky130 \
  sky130_fd_sc_hd__inv_1 sky130_fd_sc_hd__nand2_1 \
  --output /tmp/oracle5599-exact340-sky130.json
```

Elapsed 540 s; wrapper exit 1; report SHA-256
`0b7cfb6639aaadbb4328467dd101510a8d4025148f5551d3bf780786da195008`.
Magic completed validly for both cells and reported exactly
`{LU.2:1, LU.3:1, nwell.4:1}` on each. The previous
`dptap_missing`/`LU.2.1` selector error is no longer present. Instead both
candidate runs fail during geometry construction with
`UnresolvedSelectorError: contact image '*metal3/m3' is not an active-plane
drawn tile`. Consequently `ours_valid=false`, `ours_errors=2`, no translated
rules execute, and agreement is **null** for both cells. This is valid Magic
execution plus a candidate execution blocker, not a DRC mismatch count and
not parity. No source, deck, fixture, tolerance or expected result was
changed during this reproduction.

## OQ-016 — Arbitrary-layout Magic/netgen workflow validated; routed slice still open

`oracle/layout_verification.py` runs Magic DRC and hierarchical LVS extraction
on an installed cell or an explicit GDS/reference-SPICE pair, followed by
Debian netgen-lvs. It requires both explicit netgen match markers and an
explicit completed mismatch for the copied-reference one-device-open control.
The installed reference is copied byte-for-byte and hashed; no PDK file is
edited and no schematic connectivity is inferred from layout. This is oracle
health evidence, not pijl-silicon agreement or a frozen fixture.

Executed at `role/silicon-oracle/9786` commit `1250126f4b` with
`PDK_ROOT=/opt/pdks`, for each installed `gf180mcu_fd_sc_mcu7t5v0__inv_1`,
`sky130_fd_sc_hd__inv_1`, and `sg13g2_inv_1`:

```sh
python3 oracle/layout_verification.py FAMILY --cell CELL \
  --evidence-dir EVIDENCE --json REPORT
```

All three commands returned 0; each report has `valid=true`,
`drc_clean=true`, `lvs_match=true`, and `negative_control_detected=true`.
The negative report has an explicit `Netlists do not match.` in both netgen
stdout and `comp.out`, and `LVS Done.` Magic reported zero DRC messages for
these three cells. Netgen 1.5.133 prints no separate successful
pin-equivalence line in these runs, so the report explicitly has
`pin_lists_equivalent_reported=false`; pin mismatch markers are not ignored.
No routed design has passed or even reached this workflow. Actual CLI
place→route is still blocked by multi-statement DEF PINS parsing and known
terminal-escape failures owned by IO/route. Any future routed DRC/LVS result
must be retained verbatim, including failure. Focused command:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_oracle.py -q -m 'not slow'
# 21 passed, 11 deselected in 0.94s
```

## Routed GF180 logical-pin alias evidence — 2026-12-17

The inverter and NAND2 routed-GDS comparisons have a reproducible, non-sign-off
explanation for their **netgen pin-table rows only**.  The routed DEF `NETS`
explicitly binds `( PIN a )` to the expected cell instance's `I` (or `A1`),
`( PIN b )` to `A2`, and `( PIN y )` to `ZN`; the installed GF180 LEF declares
those exact internal pin names.  This is explicit source connectivity evidence,
not a case-fold, pin-order guess, or inferred alias table.

`oracle/routed_lvs.py --routed-def ...` now records a separate
`logical_connectivity_match` verdict from `oracle/routed_pin_aliases.py`.  It
requires exact DEF/LEF bindings for every raw mismatch row, preservation and
one-to-one accounting of every reference/physical top label, netgen's completed
unique topology apart from the pin table, and detected child **and logical-top**
removed-device controls.  It does not invoke `equate pins`/`equate classes`,
rewrite either circuit, rename a port, or alter netgen setup.  Raw `lvs_match`,
aggregate `valid`, and CLI exit status remain RED for the pin-table mismatch;
this separate connectivity result is **not LVS sign-off**.  A DEF input swapped
`a/A1` and `b/A2` remains an unexplained mismatch rather than being permuted to
pass.  The NAND2 duplicate-port product guard, OQ-017 and OQ-008 are unchanged.

Reproduced on role/silicon-oracle/a4f9 from main `44a773da5d`: inverter GDS
`33a8dde89bb0e2e396c33c50ca66c1cd185f773d5b2edeb02b2d6aafd50c4a73` and NAND2
GDS `9d14e0089c871f2c24fcfb949e3af9e2daeb2caed607effaa42179ec8fb69ab5`.
Both Magic DRC and child LVS are clean, both removed-device controls are
positive, both alias connectivity verdicts are true, and both strict top LVS
commands exit 1 with the original pin rows.  There is no remaining
*irreducible alias-source ambiguity* for these two single-cell designs; the
irreducible compatibility fact is netgen's top pin-name mismatch itself, kept
visible and RED.  This evidence does not freeze a fixture or generalize to
multi-cell arbitrary alias inference.

## OQ-017 — First real CLI-routed GF180 inverter reaches Magic; LVS not established

On an independent `git archive role/silicon-io/7c09` at `847ead6e18` (including
source, `pdks.lock`, and designs), real CLI place and route both returned 0 for
`designs/inverter/v1/generic.json`, producing 2 routed and 0 unrouted nets and
an `inverter` top GDS. Route JSON itself had `metrics.drc.oracle=null` and
`metrics.lvs.pass=null`; that success is not physical-verification evidence.

Independent oracle invocation (with actual generated paths substituted):

```sh
PDK_ROOT=/opt/pdks python3 oracle/layout_verification.py gf180mcu \
  --cell inverter --gds GENERATED/routed.gds \
  --reference COPIED_INSTALLED/gf180mcu_fd_sc_mcu7t5v0.spice \
  --no-negative-control --evidence-dir EVIDENCE --json REPORT
# exit 1
```

Magic completed DRC with zero messages and completed hierarchical extraction,
but the extracted `inverter` subcircuit has no ports and its only standard-cell
instance retains local VSS/VDD/I/ZN nodes. Netgen-lvs therefore stopped with
`Cannot find cell inverter in file ...gf180mcu_fd_sc_mcu7t5v0.spice`; no LVS
match was inferred. Magic also reported verbatim:
`CIF file read warning: Input off lambda grid by 2/5; snapped to grid.`
The oracle did not edit the GDS/reference, add labels, rename nets, flatten
connectivity, or normalize this into a pass. Root cause and an actual
routed-design LVS comparison remain open for route/IO. This supersedes only
OQ-016's statement that no routed design had reached the workflow; it does
not change the three installed-cell positive/negative control results.

## OQ-018 — Integrated GF180 inverter has M1.1 DRC and no top ports

At exact integrated main `bb4b8efde7` (route `600f0379c6`, hierarchical
reference `da42a36701`), place and route both returned 0 and regenerated the
same GDS independently. The oracle was run with `PDK_ROOT=/opt/pdks` and the
actual checked-in hierarchical reference:

```sh
uv run --no-project --with numpy python -m pijl_silicon.cli \
  place designs/inverter/v1/generic.json --pdk gf180mcu \
  --def place.def --json place.json
uv run --no-project --with numpy python -m pijl_silicon.cli \
  route place.def --pdk gf180mcu --def route.def --json route.json \
  --gds routed.gds
python3 oracle/layout_verification.py gf180mcu --cell inverter \
  --gds routed.gds --reference designs/inverter/v2/gf180mcu.reference.cdl \
  --evidence-dir oracle-evidence --json oracle-evidence/report.json
# exit 1
```

Artifact identities: routed GDS SHA-256
`134b05737dfa796cb87e5b61de807c58dfce6b14d5d692b32ffe5549d505b1f8`;
reference SHA-256
`fc76be7778edad1f3552f139e0b08545f3ca17478a10dbe81808db074a8f2140`.
The corrected report has `valid=false`, `drc_clean=false`,
`lvs_match=false`, and `negative_control_detected=false`.

Magic reports exactly two DRC regions, both `Metal1 width < 0.23um (M1.1)`:

```text
internal [23,359,46,382]   = [115,1795,230,1910] nm
internal [626,359,649,382] = [3130,1795,3245,1910] nm
```

The routed top has four Metal1 drawing boundaries (`34/0`) and one
`gf180mcu_fd_sc_mcu7t5v0__inv_1` SREF, but **zero GDS TEXT elements**. Its
left/right signal rectangles are respectively DBU
`(-115,1680)-(115,1960)` and `(3245,1680)-(3475,1960)`; their narrow ends
produce the two M1.1 boxes. Magic's earlier raw warning is retained:
`CIF file read warning: Input off lambda grid by 2/5; snapped to grid.`
DRC=0 was therefore a property of the earlier artifact, not this one.

The designs reference is a valid hierarchical wrapper with top interface
`inverter a y VDD VSS VNW VPW` and child instance
`X0 a y VDD VNW VPW VSS gf180mcu_fd_sc_mcu7t5v0__inv_1`. Netgen 1.5.133
finds one corresponding child instance and six top nets, but its `comp.out`
shows `a`, `y`, `VDD`, `VNW`, `VPW` as `(no matching pin)`, `VSS` as
`(no pins) **Mismatch**`, and says it altered the cell pin lists to match.
Unique instance/device counts do not establish LVS. The previous predicate
searched only stdout for pin mismatches and incorrectly accepted this case;
`aa147ae7b9` searches the comparison log, rejects missing pins and
`Not checked.`, and has focused regressions. This is oracle correctness
evidence, not agreement or a new fixture.

The required artifact contract for route is:

* top signal and rail text on connected Metal1 (`a`, `y`, `VDD`, `VSS` at
  `34/10`, with the exact reference names, not only the DEF names);
* body text on the corresponding top body geometry (`VNW` at `21/10`,
  `VPW` at `204/10`), not on Metal1;
* legal-width terminal entry geometry and retained raw grid diagnostics;
* hierarchical child connectivity exposed at those ports without renaming
  nets to force agreement.

These identities are read from the installed GF180 `inv_1` GDS and CIF input
rules. The current open-device control degenerates to zero devices and
`Not checked.` on the unlabelled layout, so it is correctly not counted as a
valid negative control. DRC/LVS and fixture freeze remain unclaimed.

### Candidate follow-up: f86fb7e642 still fails, now with four M1.2a regions

An independent `git archive` of route candidate
`f86fb7e6425e4b54b9d8664078d86ecc5d0ae0d5`, using oracle merge
`7e3e256c612306f953d9f379e6c125070b3b8151`, ran the same place/route/oracle
commands above. Place and route returned 0. The generated GDS SHA-256 is
`7245336e8bc15058fb1e2add2822cc8c1325781719de3532cd1ca64d7d9bd964`; the
reference remains `fc76be7778edad1f3552f139e0b08545f3ca17478a10dbe81808db074a8f2140`.
The strict oracle returned 1 with `drc_clean=false`, `lvs_match=false`, and
`negative_control_detected=false`.

The six requested text identities are now present without missing or duplicate
names. Magic nevertheless reports four `Metal1 spacing < 0.23um (M1.2a)`
regions, at internal boxes `[3,240,95,278]`, `[3,236,95,240]`,
`[95,240,141,278]`, and `[95,236,141,240]`. This supersedes the candidate's
local two-M1.1 description for these exact bytes; it is not a DRC pass.

The independent LEF geometry check explains the netgen mismatch. With the
inverter placed at `(0,0,N)` and DEF unit 1000, child VDD Metal1 is
`(0,7240)-(4480,8440)` plus `(690,5060)-(1150,7240)`, and child VSS Metal1 is
`(0,-600)-(4480,600)` plus `(490,600)-(950,2320)`. The emitted top VDD box
`(1430,250)-(3360,3110)` and VSS box `(0,1180)-(872,2180)` touch neither
respective child rail. Likewise, top `a` ends at x=115 while child I starts at
x=1420, and top `y` starts at x=3245 while child ZN ends at x=3190. Labels on
these disconnected rectangles are present but do not expose child terminals.

Netgen therefore explicitly reports six layout nets versus five reference
nets and `Netlists do not match.` The open-device control still has no
elements and `Not checked.`, so it is not a valid negative control. The
required correction is physical connection to child I/ZN/VDD/VSS geometry and
legal inter-net spacing, not net renaming, flattening, or predicate changes.
No physical-clean, fixture-freeze, or stage claim is made.

### Candidate follow-up: 38f4d1e412 is Magic-DRC-clean but top a/y remain open

An independent archive of route commit
`38f4d1e412bb952eeb84f160f690f643c46d5e71`, overlaid with unchanged
oracle commit `1daf892d5461673e32117d24e04f00f80e8a2564`, was run from
`packages/pijl-silicon` with `PDK_ROOT=/opt/pdks`,
`PYTHONDONTWRITEBYTECODE=1`, and `PYTHONPATH=src`:

```sh
uv run --no-project --with numpy python -m pijl_silicon.cli \
  place designs/inverter/v1/generic.json --pdk gf180mcu \
  --def place.def --json place.json
uv run --no-project --with numpy python -m pijl_silicon.cli \
  route place.def --pdk gf180mcu --def route.def --json route.json \
  --gds routed.gds
python3 oracle/layout_verification.py gf180mcu --cell inverter \
  --gds routed.gds --reference designs/inverter/v2/gf180mcu.reference.cdl \
  --evidence-dir oracle-evidence --json oracle-evidence/report.json
```

Place and route returned 0 (2 routed, 0 unrouted, 0 vias). The strict oracle
returned 1. Routed GDS SHA-256 is
`873a97a39ce23d0470dd1932f0ef208120d698b8725df542f4fe6a17163afaeb`;
reference SHA-256 remains
`fc76be7778edad1f3552f139e0b08545f3ca17478a10dbe81808db074a8f2140`.
All six required text identities are present on the accepted layers without
missing or duplicate importable ports.

**DRC:** Magic returned 0, loaded `gf180mcuA` and `inverter`, printed
`No errors found.`, and reported `PIJL_ORACLE_DRC_COUNT 0` and
`PIJL_ORACLE_DRC_WHY_COUNT 0`; parsed `violations=[]`, `drc_clean=true`.
This replaces the f86 DRC result only for these new bytes. It is not LVS or
physical-stage acceptance. The raw Magic log also retains the installed
library `clkbuf_3` unknown-timestamp warning.

**Connectivity/LVS:** Magic extraction returned 0 and produced a valid
hierarchical `inverter` subcircuit. Its child instance is connected to top
`VDD`, `VSS`, `VNW`, and `VPW`, but child `I` and `ZN` remain local nodes
`gf180mcu_fd_sc_mcu7t5v0__inv_1_0/I` and
`gf180mcu_fd_sc_mcu7t5v0__inv_1_0/ZN`. Top `a` and `y` are therefore
 disconnected ports. The `.ext` file explicitly merges child VDD/VSS/VNW/VPW
with their top nets, with no corresponding I/ZN merge.

The original full-path netgen invocation aborted with return code **-6** after
reading the reference: `*** buffer overflow detected ***: terminated`; it did
not produce `comp.out` or an LVS verdict. This is a netgen invocation/path
failure, not a layout match or mismatch. As a bounded diagnostic only, the
identical reference, extracted SPICE, setup and comparison arguments were
rerun after byte-for-byte copies to shorter paths (hashes retained). That
netgen invocation returned 0 and reported one instance and six nets on each
side plus `Netlists match uniquely.` and `Result: Circuits match uniquely.`
However, `comp.out` explicitly reports top `a` and `y` as disconnected,
`VSS/VDD/VNW/VPW` pin mismatches, `(no matching pin)` entries, and
`Cell pin lists for inverter and inverter altered to match.` The unchanged
`lvs_predicate` on this diagnostic output returns `valid=false`,
`missing_pin_reported=true`; the superficially unique match is rejected.

The short-path open-device control returned 0 but again reports `Not checked.`
rather than a valid mismatch, so `negative_control_detected=false`. No GDS,
reference, label, net name, netlist, PDK, setup, oracle predicate, or expected
result was edited. Route still needs physical I/ZN connectivity; no
physical-clean, fixture-freeze, stage, score, or PROCTOR claim is made.

### 38f4 follow-up: 1000x route-polygon unit error invalidates physical meaning

A subsequent exact introspection of `net_gds_boxes(route(place.def))` and the
emitted GDS shows that the new helper uses
`scale = 1000000000 // DEF_units` (500 at DEF units 2000), while
`write_routed_gds` computes the correct SREF/text factor
`gds_per_def = (1e-6 / DEF_units) / 1e-9` (0.5 at the same units). The helper's
output is used directly for route boundaries, so they are 1000 times the
physical size in GDS user units; after Magic's installed 1 nm import they are
1000 times too small physically. For example, exact emitted a rectangles are
`(1622500,782500)-(1737500,1037500)` and
`(1622500,897500)-(1670000,1037500)` (78.25--1037.5 nm y), whereas the child I
pin is y1630--2190 nm. Exact y boxes have y88.75--114.75 nm and an essentially
zero-width x2067.5--2068 nm segment, nowhere near ZN. The child instance and
labels use the other scale, creating a self-inconsistent top cell. The raw zero
DRC result is for these tiny disconnected polygons, not a physically clean
inverter. No predicate should be weakened or adjusted to normalize this. The
producer must use the source library's database-unit conversion consistently
and regenerate a new immutable GDS before physical evaluation.

## OQ-017: GF180 Liberty STA arcs do not agree with real ngspice references

Independent execution evidence, not a frozen fixture, sign-off or Stage-5
claim. Candidate was archived exact commit
`30c1e3c73ea469110d9db8667dafbf850f158894`; comparator was exact committed
`5155f2e64e`. Candidate `graph.py` SHA-256 is
`28b25dc67c9cbef56685a261efb331219388e23c6b9d69b84a9c67adff7481df`; oracle
script SHA-256 is in its report provenance. PDK root was `/opt/pdks` and no
installed PDK file was edited. Source SHA-256 values: SPICE
`0e126c5e10e45e705a83acfa47f6fd2c4ef0357e99c339dec43cdc16bfb13664`,
Liberty `a846211df4953489abd9bca74dd2ae59cbc44b7d5643b99965d4dfd05f76287a`,
`design.ngspice` `7e222f050318388f37543a64fbd0be55cc15e4b93f57501a09f7c159c4c9e561`,
`sm141064.ngspice` `69a7ab877344a6d477fdd11440457f64e7ad88a624504a737a161da463de8bc8`.

Exact reproduction from `packages/pijl-silicon` (use a persistent writable
`$WORK`; `/tmp` is cleared between sandbox calls):

```sh
git archive 30c1e3c73ea469110d9db8667dafbf850f158894 packages/pijl-silicon | tar -x -C "$WORK/candidate"
git archive 5155f2e64e packages/pijl-silicon/oracle/sta_ngspice.py packages/pijl-silicon/oracle/environment.py | tar -x -C "$WORK/candidate"
cd "$WORK/candidate/packages/pijl-silicon"
PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy \
  python oracle/sta_ngspice.py candidate clkinv \
  --candidate-commit 30c1e3c73ea469110d9db8667dafbf850f158894 > "$WORK/clkinv-candidate.json"
PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy \
  python oracle/sta_ngspice.py candidate dffnq \
  --candidate-commit 30c1e3c73ea469110d9db8667dafbf850f158894 > "$WORK/dffnq-candidate.json"
PDK_ROOT=/opt/pdks python3 oracle/sta_ngspice.py compare clkinv \
  "$WORK/clkinv-candidate.json" --candidate-commit 30c1e3c73ea469110d9db8667dafbf850f158894 \
  --evidence-dir "$WORK/clkinv-reference" > "$WORK/clkinv-comparison.json"
PDK_ROOT=/opt/pdks python3 oracle/sta_ngspice.py compare dffnq \
  "$WORK/dffnq-candidate.json" --candidate-commit 30c1e3c73ea469110d9db8667dafbf850f158894 \
  --evidence-dir "$WORK/dffnq-reference" > "$WORK/dffnq-comparison.json"
```

Both candidate invocations returned 0. Both comparisons returned 1 because
`agree=false`; both had `candidate_valid=true`, `oracle_valid=true` and empty
candidate errors. There are 8 compared metrics and **8 mismatches** at the
unchanged criterion 10% of reference OR 5 ps. All values below are ps.
Candidate output slew is the Liberty-table 30/70 interval times 0.5;
reference output slew is the measured physical 30/70 interval times 0.5.
Input physical 30/70 slew is 40 ps and derated table slew is 20 ps. Delays
are 50% input to 50% output. Loads are clkinv ZN=3.743 fF and DFF Q=7.486 fF.

| cell / transition | metric | candidate | ngspice | candidate-ngspice |
|---|---:|---:|---:|---:|
| clkinv I rise, ZN fall | delay | 180.222721 | 206.221163 | -25.998442 |
| clkinv I rise, ZN fall | derated output slew | 241.853069 | 65.106558 | +176.746511 |
| clkinv I fall, ZN rise | delay | 252.244898 | 152.660851 | +99.584047 |
| clkinv I fall, ZN rise | derated output slew | 368.630771 | 42.742153 | +325.888617 |
| dffnq CLKN fall, Q rise | delay | 2927.489076 | 1597.747706 | +1329.741370 |
| dffnq CLKN fall, Q rise | derated output slew | 668.365407 | 134.462759 | +533.902648 |
| dffnq CLKN fall, Q fall | delay | 2125.646563 | 1157.043013 | +968.603550 |
| dffnq CLKN fall, Q fall | derated output slew | 368.753801 | 68.623525 | +300.130276 |

All four raw ngspice commands returned 0. Candidate arcs had no
extrapolation. Reference output waveforms had 6014 (clkinv) and 14013 (DFF)
samples. DFF references use UIC and an initial real falling-clock capture to
establish internal latch state, change D while low, then measure a second
falling capture. Full-rail old/new Q validity gates passed. Raw artifacts and
hashes (the evidence directory itself is not a committed frozen fixture):

* clkinv rise/fall waveform SHA-256
  `fa0275c61db0adce897f78ab89ae5409de6ee538cb0ecf448c57d9b55fe42187` /
  `a8a99d768bfd23484f9b4d87eaa1392b4f52e8061e028e033bf88629917c5172`.
* DFF rise/fall waveform SHA-256
  `c6025a84f1448bf07d9a6ea9cea4fc8da694f387013b3f95c338572841d64751` /
  `468cb9876e81912aaa41d0b05937444e0efefdfe39bead14cc8c55eea7512ca9`.
* clkinv candidate/comparison SHA-256
  `54172117b05ad3998cc9a2aaa38268253abab03f55e05fbbe59814f022d74b7a` /
  `4f5c72188c5602c4357dbebcab86b6e78fd224597119637ddc72e67f1941ee88`.
* DFF candidate/comparison SHA-256
  `c00153769d0b181d731e88e075761a08a6bb54ab82f72c0af018283a7b4253d5` /
  `df2cc60a21718e477564090d02802eb02a391253010e380ca900628e1da365bc`.

Controls: `PDK_ROOT=/opt/pdks python3 oracle/sta_ngspice.py self-test`
returned 0; identity, transition pairing, mismatch, non-finite, wrong-load,
missing-arc and failed-oracle controls passed. Focused regression:
`PYTHONPATH=packages/pijl-silicon/oracle PDK_ROOT=/opt/pdks uv run --no-project --with numpy --with pytest python -m pytest packages/pijl-silicon/tests/test_oracle.py -q --tb=short -k sta_ngspice`
= **1 passed, 40 deselected in 0.46s**. This test is a control only, not the
real agreement result. A broader existing test module run also had unrelated
real-PDK failures/timeouts and is not claimed as passing.

Rejected iterations remain evidence: an early DFF run used a fanout clkinv,
so candidate `net_loads_f.q` was 11.229 fF against a 7.486 fF reference and
was correctly rejected. Final DFF candidate is one cell with only the same
7.486 fF Q capacitor. `clock_slew_s` alone left the exported clock input slew
zero; final candidate supplies `input_slew_s={"clk":20e-12}` as well and the
reported rise/fall slew is 20 ps. Setup time and maximum clock frequency were
not characterized by this assignment and no such agreement is inferred.

### Corrected candidate 9599121252: dimensions/connectivity fixed; strict pin LVS still red

Fresh independent archive of route commit
`95991212528abf0e0acb289dc177280cbe9f0c8e`, unchanged oracle
`6622f25cbcbfeadbaacc1641a565d37485b64b38`, exact commands and environment as
above. Place RC0, route RC0 (2 routed, 0 unrouted, 0 vias), new GDS SHA-256
`88692a3299cee246c03b16b8369372c05d27a95f1cb35f0384e855e4cb18cefa`.
The absolute route boxes are now `(-115,1565,115,2075)`,
`(-115,1565,988,1795)`, `(3245,1565,3475,2075)`, and
`(1315,1565,3475,1795)` at 1 nm/GDS DBU; these no longer have the 1000x
error. All six text identities remain present. Magic DRC returned 0 and
parsed zero violations. Magic `.ext` now merges both signal terminals:
`gf180..._0/I` with `a` and `gf180..._0/ZN` with `y`; extracted top instance is
`Xgf..._0 VSS y a VDD VNW VPW gf180...__inv_1`. Absolute I/ZN connectivity is
therefore independently established for this artifact, separate from DRC.

Strict full-path netgen again aborted RC -6 with `*** buffer overflow detected
***`, no positive comparison verdict. The unchanged short-path diagnostic
(byte-identical copies; reference SHA
`fc76be7778edad1f3552f139e0b08545f3ca17478a10dbe81808db074a8f2140`,
extracted SHA `0f8dd042f4f666d3689fa67e4aff62b5605e28c4fb77b39b45839bfa794af472`)
returned 0 with 1-vs-1 devices and 6-vs-6 nets and `Netlists match uniquely.`,
but strict pin checking remains **red**. Reference pin order is `a y VDD VNW
VPW VSS`; extracted order is `a y VNW VPW VDD VSS`. `comp.out` explicitly
reports VSS/VDD/VNW/VPW mismatches and no matching pins. Positive comparison
log SHA-256 is `f13b4acf20ea0b453e903c47ca3066b293e2dc0f214348548c3bd30e19026547`.
The unchanged `lvs_predicate` rejects this (`missing_pin_reported=true`,
`valid=false`). The extracted SPICE has no port-order declaration after its
`.subckt inverter` name; Magic chose `a y VNW VPW VDD VSS`. Do not relabel or
change reference/net names to force the table. A producer/extractor must emit
matching declared port order without altering physical connectivity.

The open-device negative remains `Not checked.`, not a valid mismatch. Thus
DRC and physical connectivity pass on the new bytes, but overall oracle RC1,
LVS and negative control fail. No physical-clean/stage/freeze/PROCTOR claim.

### Exact main fe6e199dca: physical ports corrected, unchanged strict LVS/control still red

Fresh independent archive of exact main `fe6e199dcaa3edb9928d154ebbf12606b8e2f290`
with the strict parser from oracle commit `d3429ba63a`. In an isolated candidate
tree, `PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src` and the same
place/route/oracle commands as above returned place RC0, route RC0, oracle RC1.
GDS SHA-256 is
`a93a638ca165f8843a6f18eaf04c050523a91ac5ff4113a85ad68835d2af92ae`.
Reference SHA-256 remains
`fc76be7778edad1f3552f139e0b08545f3ca17478a10dbe81808db074a8f2140`;
Magic extracted SPICE SHA-256 is now
`95c90ce39ab39325ac53ea313f214af6c4c1d497bf1e2cefba00a8de445fb9ca`.
All four absolute routed boxes remain identical to the corrected 959912 boxes
above at 1 nm/GDS DBU. Magic DRC is RC0 with zero violations; all six labels
remain present. GDS TEXT order and Magic declaration are now `a y VDD VNW VPW
VSS`; the extracted child remains `Xgf..._0 VSS y a VDD VNW VPW gf...__inv_1`,
and `.ext` still explicitly merges child I with a and ZN with y. These are
physical improvements, not an LVS pass.

The direct positive netgen invocation again returned -6 with
`*** buffer overflow detected ***: terminated`, no comparison log and
`valid=false`. An isolated short-path diagnostic using byte-identical reference
and extracted inputs returned RC0 but strict `valid=false`, `LVS Done=true`,
`netlists_match_uniquely=true`, and `pin_mismatch_reported=true`. Its comparison
SHA-256 is
`f13b4acf20ea0b453e903c47ca3066b293e2dc0f214348548c3bd30e19026547`.
The actual rows are `a|VSS **Mismatch**`, `y|y`, `VDD|a **Mismatch**`,
`VNW|VDD **Mismatch**`, `VPW|VNW **Mismatch**`, and `VSS|VPW **Mismatch**`.
Commit `d3429ba63a` adds a real-format regression for `**Mismatch**`: the old
predicate incorrectly accepted this as valid, so that false positive was fixed
without weakening any gate. Fast oracle tests: **39 passed, 17 deselected**.

This table does not mean GDS TEXT order remained old. The reference has no
`gf180...__inv_1` definition, so netgen creates an empty placeholder and warns
`Call to undefined subcircuit`. Its reference wrapper interface is derived from
`X0 a y VDD VNW VPW VSS`, while the extracted wrapper has a real child
definition and instance `VSS y a VDD VNW VPW`. Netgen therefore reports those
instance-derived orders despite the new top `.subckt` declaration. The old
asymmetric placeholder reference and this extraction hierarchy are not a valid
passing comparison. Do not reorder physical labels again merely to chase this
table, relabel nets, or infer clean from RC0/`Circuits match uniquely`.

A fresh-workspace path scan (fixed extracted argument word length 151, varying
only reference path) completed through reference word length 201 and aborted
with -6 at 206 and above. An initial scan that reused output workspaces was
rejected as contaminated evidence. This is a netgen 1.5.133 path-length defect;
short-path comparison is diagnostic only and not a replacement acceptance gate.

The unchanged open-device negative also returns RC0 but `Not checked`, not a
valid mismatch: `_open_one_device` removes the wrapper's only X0 child, leaving
zero devices. Overall remains RC1/red because positive LVS has no passing result
and the negative control does not complete. No physical-clean, stage, fixture
freeze, score, or PROCTOR claim is made; earlier RED evidence above is retained.

Minimal reproduction of the exact-main positive path crash, from the candidate
package directory used above (the reference and extracted input hashes are those
just recorded):

```sh
cd oracle-evidence/self_match
netgen-lvs -batch lvs \
  "$PWD/../../designs/inverter/v2/gf180mcu.reference.cdl inverter" \
  "$PWD/../work/top_magic_extract.spice inverter" \
  /opt/pdks/ciel/gf180mcu/versions/354ca965b3ea7bc881dc849e27f00d1e1d7a2376/gf180mcuA/libs.tech/netgen/gf180mcuA_setup.tcl \
  comp.out
```

The oracle's equivalent absolute-argument invocation returned -6; stdout/stderr
SHA-256 was
`6b432dcf4ebc56941b9dc3b98492a7e7cfe8038edc2bd925164937651a004bb5`
and its complete tail was `*** buffer overflow detected ***: terminated`.
No `comp.out` was created. The unchanged negative returned RC0, `Not checked`,
and comparison-log SHA-256
`f96ff744f58cb14c7d8316f66bb1ad2edeb194ce357eb0025ee7f816d24ff1d3`.
Both are failures under the unchanged acceptance contract. This closes the
bounded path investigation without an oracle workaround.

### OQ-004 continuation: isolated netgen stack-smash and corrected invocation (2026-12-16, main `5f30b43043`)

This supplements, and corrects the path-only conclusion in, the immediately
preceding evidence. No PDK, GDS, reference SPICE, extracted SPICE, setup file,
or comparison predicate was edited. Temporary variants lived only under the
untracked `oracle/.scratch-067b/` workspace and were removed after recording
this summary. The six-row short-path diagnostic is retained as independent
mismatch evidence, not converted into a self-match pass.

Installed tool identity: `netgen-lvs 1.5.133-1.2` (`Netgen 1.5.133 compiled on
Thu Dec 1 22:32:11 UTC 2022`); `/usr/bin/netgen-lvs` and
`/usr/lib/netgen/bin/netgen` both have SHA-256
`ac52d4ed680ee955983c883be61968b6788fe5f96a5514d3f101f7ee71f908ce`.
The GF180 setup SHA-256 is
`a73874fd005dfec093d723c00c0ef62d9ac07044e32103cc74098b1594e6fb6a`.
Inputs remained GDS
`a93a638ca165f8843a6f18eaf04c050523a91ac5ff4113a85ad68835d2af92ae`, reference
`fc76be7778edad1f3552f139e0b08545f3ca17478a10dbe81808db074a8f2140`, and Magic
extracted SPICE
`95c90ce39ab39325ac53ea313f214af6c4c1d497bf1e2cefba00a8de445fb9ca`.

Reproduction used this exact argument form, with `R` and `E` respectively the
reference and extracted copies and `SETUP` the absolute installed setup above:

```sh
/usr/bin/netgen-lvs -batch lvs "$R inverter" "$E inverter" "$SETUP" "$OUT/comp.out"
```

Each case used a fresh output workspace, `stdin=DEVNULL`, merged stdout/stderr,
and the unchanged `lvs_predicate`. Controlled findings:

* Pure absolute input paths of either netlist at lengths 175 through 400 in
  5-character steps, then 450, 500, 600, 700, 800, and 900, all returned RC0.
  Pure absolute output paths from 160 through 900 also returned RC0. These
  completed cases all retained the same comparison SHA-256
  `f13b4acf20ea0b453e903c47ca3066b293e2dc0f214348548c3bd30e19026547`.
  Therefore path length alone and resource exhaustion are not explanations.
* An otherwise valid reference spelling containing an existing `x.../../`
  component reproduced the boundary: reference argument-word lengths
  (including the space and `inverter`) 152, 156, 161, 171, 191, 192, 196,
  200, 201, and 202 returned RC0; 203 through 211 returned Python `-6` (shell
  134) with `*** buffer overflow detected ***: terminated`, and no comparison
  log. The corresponding normalized reference word was only 147 characters.
  This precisely explains the earlier 201/206 observations without treating
  them as a universal absolute-path limit.
* The same parent-containing extracted argument completed through word length
  233 in this configuration. Earlier failed variants with a nonexistent parent
  directory produced ordinary Tcl read errors, or an extracted-side
  `*** stack smashing detected ***`; they are not used as boundary evidence.
* A concrete crashing invocation from
  `.../oracle/.scratch-067b/evidence/self_match` was:

  ```sh
  /usr/bin/netgen-lvs -batch lvs \
    "$PWD/../../../designs/inverter/v2/gf180mcu.reference.cdl inverter" \
    "$PWD/../work/top_magic_extract.spice inverter" \
    /opt/pdks/ciel/gf180mcu/versions/354ca965b3ea7bc881dc849e27f00d1e1d7a2376/gf180mcuA/libs.tech/netgen/gf180mcuA_setup.tcl \
    relative.comp.out
  ```

  It returned shell RC134, stdout/stderr SHA-256
  `dc9a916390da4ed7c822b3324aefeacadc1d61def4738e8eace637ef505fe3e6`,
  and no `relative.comp.out`. The complete failure tail was
  `*** buffer overflow detected ***: terminated`.

`layout_verification.compare_netlists` now applies `Path.resolve(strict=False)`
only to the two input path spellings before appending the unchanged cell name.
This is an invocation correction, not normalization of connectivity, net names,
pin order, log text, or acceptance. New regressions assert that parent paths
are normalized without changing either input's bytes, that `-6` remains
invalid, and that all five `**Mismatch**` rows plus the separate `y|y` row are
retained and rejected.

The real end-to-end rerun after that correction returned oracle RC1. Direct
netgen returned RC0 and `LVS Done`, but strict `valid=false`, with comparison
SHA-256 `f13b4acf20ea0b453e903c47ca3066b293e2dc0f214348548c3bd30e19026547`
and the unchanged rows `a|VSS **Mismatch**`, `y|y`,
`VDD|a **Mismatch**`, `VNW|VDD **Mismatch**`, `VPW|VNW **Mismatch**`, and
`VSS|VPW **Mismatch**`. The open-device negative still returned RC0,
`Not checked`, and strict invalid. Magic DRC remained zero. Thus the crash is
isolated as a netgen input-reader invocation defect and has a narrow invocation
fix; the actual LVS/reference-interface problem remains RED and is not resolved
by that fix. Focused unfiltered oracle suite: **57 passed, 1 skipped in
152.48s**. No physical-clean, stage, fixture-freeze, score, or PROCTOR claim.

## OQ-004 continuation — definition-first control isolates the five GF180 mismatch rows

Execution evidence on `role/silicon-oracle/51b9`, not a modified original
verdict, fixture, sign-off, or physical-clean claim. From
`packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`, and the
unchanged place/route inputs, the commands recorded earlier in OQ-004 were
rerun. Place and route returned 0 and the strict oracle returned 1. The GDS,
reference, Magic extraction, and original `self_match/comp.out` hashes remained
respectively `a93a638ca165f8843a6f18eaf04c050523a91ac5ff4113a85ad68835d2af92ae`,
`fc76be7778edad1f3552f139e0b08545f3ca17478a10dbe81808db074a8f2140`,
`95c90ce39ab39325ac53ea313f214af6c4c1d497bf1e2cefba00a8de445fb9ca`, and
`f13b4acf20ea0b453e903c47ca3066b293e2dc0f214348548c3bd30e19026547`.
Original `valid=false`, five `**Mismatch**` rows, `y |y`, and negative `Not
checked` are therefore unchanged.

The original netgen stdout says `Subcircuit ... not found in file ... Creating
placeholder ...`. Its detailed table compares the wrapper pins, not resolved
leaf connectivity. The installed SPICE library declares the child at line
4894 as `.SUBCKT gf180mcu_fd_sc_mcu7t5v0__inv_1 I ZN VDD VNW VPW VSS`, while
Magic emits the same named child interface in a different order, `VSS ZN I
VDD VNW VPW VSS`. With a real definition netgen matches those pins by name;
the five original rows are not evidence of five physical net swaps.

Minimal independent reproduction:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 \
python3 oracle/hierarchical_lvs_diagnostic.py gf180mcu \
  --cell inverter --child-cell gf180mcu_fd_sc_mcu7t5v0__inv_1 \
  --reference designs/inverter/v2/gf180mcu.reference.cdl \
  --extracted <existing-magic-extract>/top_magic_extract.spice \
  --evidence-dir <new-diagnostic-directory>
```

This diagnostic makes a temporary child-first file: one comment line for old
netgen file-type discovery, the verbatim installed child definition, a blank
line, then the unchanged wrapper bytes. It does not edit either input, the
GDS, route/design sources, setup, or acceptance predicate. Input/library
hashes before and after are equal and `inputs_unchanged=true`. The library
SHA is `0e126c5e10e45e705a83acfa47f6fd2c4ef0357e99c339dec43cdc16bfb13664`.
The diagnostic returned 0: resolved positive has `valid=true`, unique child
and top matches, equivalent named pin lists, `LVS Done.`, and no mismatch or
`Not checked`. Removing only child leaf `X_i_0 ZN I VSS VPW nfet_05v0 ...`
from a second temporary copy gives a completed detailed mismatch with 1-vs-2
devices and 4-vs-6 nets; unchanged strict `mismatch_valid=true`. This is
scope-limited evidence that the routed GDS agrees with the *diagnostic
resolved reference*, not a pass for the original reference command.
Resolved/leaf-open comparison SHA-256 values are respectively
`6bcc5051ac2acd9d4ef5a2ead300aed6dc77983e1faad1bc8a936869cd1d8f99` and
`1377c52e5246b12f2b3c9a5b25b5e7aeab14961bb836390454f1c8619e976dde`.
Their temporary reference SHA-256 values are
`c3b9373b47bc1aa1a1da50e980113637ec90534719303142a54be2118cb107e2` and
`913bd5e367524792aaec76e7d0b9ff97b1d63fd163d396ced675acf1574ca416`.

The original negative control calls `_open_one_device(reference, cell)` with
`cell=inverter`. Since the reference defines only the wrapper, that removes
`X0`, its sole child instance, leaving zero devices and the observed `Not
checked`. It never removes a leaf transistor. Actionable correction for a
future reference/control producer: provide the installed child definition
before the wrapper (or otherwise ensure netgen resolves it), and inject the
negative fault into the named child rather than emptying the top. Do not
relabel the original control as an open-device test.

An additional fail-closed oracle defect was found during packaging: Debian
netgen 1.5.133 can exit 0 after `Not logging data`/Tcl traceback with no
comparison file. `mismatch_valid` now additionally requires a nonempty
comparison log; partial stdout cannot prove that a negative control ran.
Two initial diagnostic experiments also showed (a) appending a child after a
forward reference still leaves a placeholder in this netgen and (b) a file
starting directly with `.SUBCKT` may be rejected as unknown file type. These
are tool-version observations, not permission to bypass resolution.

## OQ-017 continuation — clkinv comparison arc key correction

STA/bc7c independently identified that `_candidate_arcs` keyed clkinv candidate
arcs by `input_transition`, whereas `make_deck` and every reference measurement
are keyed by `output_transition`. An asymmetric synthetic regression was run
before the correction: I-rise/ZN-fall had delay/slew 10/20 ps and
I-fall/ZN-rise had 30/40 ps. The old parser returned rise=10/20 and fall=30/40
and the focused test failed. The parser now keys both cell kinds by output
transition and still checks clkinv's required inverted input transition. No
tolerance, source identity, load, threshold, extrapolation, numeric-validity,
or agreement predicate changed. After correction, output-based synthetic
references rise=30/40 and fall=10/20 produce four completed comparisons and
`agree=true` in that unit control. This is not a real timing agreement result;
STA/bc7c's independent output-slew derating correction remains necessary.
The narrow source/test fix is separately committed as `398fc54380`, based on
main `7bbefb7cb9`. Its exact full unfiltered oracle suite result was 57
passed, 1 skipped, 3 subtests in 210.74 s.

Full unfiltered combined oracle validation on this branch after main
`7bbefb7cb9` and STA commit `398fc54380`:
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src uv run
--no-project --with numpy --with pytest python -m pytest
tests/test_oracle.py -q --tb=short` returned 59 passed, 1 skipped, 3
subtests in 329.04 s. An intermediate invocation using a relative diagnostic
output path hit netgen's `Not logging data` traceback; both controls were
rejected as required. The committed diagnostic resolves only that artifact
path before invocation. Repeating the packaged real control then completed
with the hashes above.

## OQ-004 continuation — current-main GF180 rerun isolates reference resolution, not route connectivity

Independent execution on exact main
`c278d66e5fd44eb6b886f19027ccf7056e91a897`, before any route/e5ac or
extract/0ef8 ready handoff. From `packages/pijl-silicon`, with
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src`, the unchanged
CLI place and route commands both returned 0 (2 routed, 0 unrouted, 0 vias).
The generated GDS is byte-identical to the previously investigated artifact,
SHA-256 `a93a638ca165f8843a6f18eaf04c050523a91ac5ff4113a85ad68835d2af92ae`.
The strict command was:

```sh
python3 oracle/layout_verification.py gf180mcu --cell inverter \
  --gds oracle/.scratch-b8da/main/routed.gds \
  --reference designs/inverter/v2/gf180mcu.reference.cdl \
  --evidence-dir oracle/.scratch-b8da/main/evidence \
  --json oracle/.scratch-b8da/main/report.json
```

It returned 1 with `drc_clean=true`, `lvs_match=false`,
`negative_control_detected=false`, and `valid=false`. Magic's extraction is
unchanged at SHA-256
`95c90ce39ab39325ac53ea313f214af6c4c1d497bf1e2cefba00a8de445fb9ca`.
The original comparison remains SHA-256
`f13b4acf20ea0b453e903c47ca3066b293e2dc0f214348548c3bd30e19026547` and
retains the five `**Mismatch**` rows plus `y|y`; the original wrapper-only
negative remains `Not checked` and is not a completed negative control.

The unchanged independent definition-first diagnostic was then run with:

```sh
python3 oracle/hierarchical_lvs_diagnostic.py gf180mcu \
  --cell inverter --child-cell gf180mcu_fd_sc_mcu7t5v0__inv_1 \
  --reference designs/inverter/v2/gf180mcu.reference.cdl \
  --extracted oracle/.scratch-b8da/main/evidence/work/top_magic_extract.spice \
  --evidence-dir oracle/.scratch-b8da/main/hierarchy
```

It returned 0. `inputs_unchanged=true`, the resolved positive has
`valid=true`, and the leaf-open negative has `mismatch_valid=true`. Their
comparison hashes are again respectively
`6bcc5051ac2acd9d4ef5a2ead300aed6dc77983e1faad1bc8a936869cd1d8f99` and
`1377c52e5246b12f2b3c9a5b25b5e7aeab14961bb836390454f1c8619e976dde`.
The removed leaf is `X_i_0 ZN I VSS VPW nfet_05v0 W=8.2e-07 L=6e-07`.
This independently reproduces the narrow diagnosis: the original RED pin
rows arise while netgen compares an unresolved reference-child placeholder;
with the verbatim installed definition placed first, the same physical GDS
matches by named pins and removing one real transistor is detected. It does
**not** rewrite the original strict result into a pass, authorize an oracle
auto-resolution, or change any GDS/reference/fixture. The reference/control
producer must provide a fully resolved hierarchy; a future resolved-original
comparison needs its own exact evidence.

No route geometry, net names, PDK/setup, Magic/netgen tool, oracle predicate,
or expected result was changed. No physical-stage, fixture-freeze, score,
RV32E, or PROCTOR claim follows.

## OQ-017 continuation — both falling-edge DFF output arcs now compare, all four remain RED

The oracle's candidate selector on main incorrectly required `CLKN` input
transition to mirror the `Q` output transition. This rejected the real
`Q`-rise arc and left only two measurable comparisons. At oracle commit
`3ef660a039` (generated-artifact cleanup in `1f1135b64b`), inverter pairing
still reverses input/output edges, while `dffnq` requires `CLKN fall` for both
output edges. A synthetic both-edge control checks all four metrics and the
unchanged 10% relative / 5 ps absolute tolerances; the focused test passed
(1 passed), and the focused STA/self-test selection passed (4 passed).

For a real independent control, candidate sources were exported with
`git archive 9169681ded src/pijl_silicon`, extracted into a disposable source
directory, and executed with the exact candidate commit's `pdks.lock`. Both
reported arcs have `input_transition=fall`. The candidate JSON SHA-256 is
`5484c315f878fcbb4f6a87dbfd686d4282e96aa121efb314291e70a4fd496540`.
The unchanged ngspice comparison command was:

```sh
python3 oracle/sta_ngspice.py compare dffnq CANDIDATE.json \
  --pdk-root /opt/pdks --evidence-dir EVIDENCE_DIR
```

It returned 1 with `candidate_valid=true`, `oracle_valid=true`,
`comparison_complete=true`, `agree=false`, and no candidate errors. Result
JSON SHA-256 is
`a49be57dc6b6a9e200b2d95ee03cba0b3147b8dea6f76985e4b1cdc5f72eac09`.
All four newly comparable metrics disagree; values below are nanoseconds:

| Q edge | metric | candidate | ngspice | delta | tolerance |
| --- | --- | ---: | ---: | ---: | ---: |
| rise | delay | 2.927489076012745 | 1.597747705886559 | +1.329741370126186 | 0.159774770588656 |
| rise | output slew | 0.334182703686846 | 0.134462759396937 | +0.199719944289909 | 0.013446275939694 |
| fall | delay | 2.125646563495676 | 1.157043013192561 | +0.968603550303115 | 0.115704301319256 |
| fall | output slew | 0.184376900318616 | 0.068623524946670 | +0.115753375371946 | 0.006862352494667 |

This fixes only oracle validity and comparison completeness. It does not make
any metric agree, relax tolerance, or establish timing parity. Remaining
candidate-model investigation belongs to STA/cf62. No stage, fixture freeze,
score, RV32E benchmark, or PROCTOR claim follows.

## OQ-004 continuation — integrated-main sky130/IHP physical controls (pre-handoff)

These are independent executions of exact main source
`c278d66e5fd44eb6b886f19027ccf7056e91a897`, not new route/e5ac or
extract/0ef8 results. Those branches still exposed no tested sky DRC16/IHP
VDD-VSS or public-port ready hash. `PDK_ROOT=/opt/pdks`; place and route used
`designs/inverter/v1/generic.json` and both returned 0 on both families. For
each family the installed standard-cell SPICE definition was extracted
verbatim into scratch, including `.ends`, with only its `.subckt` name changed
to `inverter`; the file was named `.spice` because this netgen rejects `.cdl`
for these inputs. This scratch reference is not an append-only design fixture.
The strict command was `python3 oracle/layout_verification.py FAMILY --cell
inverter --gds ROUTED.gds --reference reference.spice --evidence-dir evidence
--json report.json`.

### sky130: 16 DRC reasons and no public top interface

GDS SHA-256 is
`a3bc2038a6a1d0f9dfabe1ef4ab6d811e243241ae9419e7c240eb5633907372b`;
reference SHA-256 is
`9cab2dacb85f8be2d4f0d9c61af681b91e786c0f123f522778efc5f3f4c64ed1`;
Magic extraction SHA-256 is
`cde3154f532ef3b2d9c3513ec09671e719593bd4fd8d5f9f566acef1aadb15d8`.
Strict verification returned 1: 16 Magic DRC reasons (six `met1.2`, five
`li.3`, five `li.c2`), `lvs_match=false`, and a valid detected open-device
negative. Self comparison log SHA-256 is
`16b0d94f463157ad8d9c091a5f0f0dbac5fa3927fb785f4d504d4cef338709cf`;
open-control log SHA-256 is
`76b95411550103094be5e07e7cb959064fa21a17a84dd59de6670744d52d6088`.
The self log says netlists match uniquely after pin-list alteration, but has
five missing reference pins and `Y|(no pins) **Mismatch**`, no `LVS Done.`
sufficiency, and the unchanged strict predicate rejects it. The independent
hierarchy diagnostic returned 1 (`diagnostic_complete=false`): topology again
matches after flattening, but its resolved-positive log
`a42c37f7e35472c7379caf5f54a3f89aeb83968ba872201b548e225c26f90441`
retains those top-pin failures and the leaf-open log
`dbdf022a194175a7a022b46903ec3a00c90264433e0fe294271f6828d7f4a6bd`
is not accepted as a complete negative. GDS text has lowercase `a`/`y`, no
`A`/`Y`, and three importable `VNB` top texts. This independently reproduces
the still-live DRC16 and public-interface blockers; no hierarchy or pin
mismatch is ignored.

### IHP: this exact generated-reference workflow passes

GDS SHA-256 is
`4e8080564854aefa80c240e8f65709bfedfd102feb2ea3b8006d4151a7cb9717`;
reference SHA-256 is
`c3e9b7a23867b67f6f0e177094260727ccad17bca64f382040062fb4e71237c7`;
Magic extraction SHA-256 is
`e4a84ddd9757fbcf97b2f73c92aa07cae94728be0950d1aac6afd7c39d595e9e`.
Strict verification returned 0: Magic DRC has zero reasons, self comparison
log SHA-256
`6afce3f1921e2fac995330f1534d43d27bc2624cdabad130150008ab8915b7a2`
has unique netlist match, `Y|y`, `A|a`, `VSS|VSS`, `VDD|VDD`, equivalent pin
lists and no alteration; open-device log
`6436388b43b07d5bc7bd6524b7467e727968a403c1429f45c5cf556dcb799c04`
is a valid explicit mismatch and the input reference is unchanged. The
extracted wrapper is `.subckt inverter a y VDD VSS`. This is a narrow,
reproducible routed-inverter oracle control, not a fixture frozen by the
oracle, all-design/all-rule DRC result, extraction/RC agreement, or physical
stage claim. It predates any route/e5ac IHP VDD/VSS handoff and will be rerun
against that exact new hash rather than used to dismiss its work.

## OQ-003 continuation — zero/zero cell DRC was missing comparator evidence

On exact DRC/3703 `68ecb8b915`, the unchanged cell comparator returned 0 for
`gf180mcu_fd_sc_mcu7t5v0__inv_1` while Magic and pijl each had zero diagnostics,
but `agreement=null` and `passed=false`. The unchanged oracle SHA-256 was
`ce4cb10f93adf558ab96430882878be8db46080674bcee8fb2e194753f6155c2`
and report SHA-256 was
`28650049cc507d5061f0754efbf5f800b1ec3c6abc6322a996078d8ea9ae919e`.
This was an incomplete oracle implementation, not a DRC result conflict:
`agreement` was hardcoded `None`, `passed` remained at its initial false value,
and the tool had never persisted which translated rules actually executed.
Return 0 indicated valid execution, not agreement.

The narrow repair records executed translated-rule names and unsupported rules.
It refuses agreement unless both programs are valid, every deck statement has
execution evidence, no unsupported statement exists, and every Magic reason has
an identifiable source ID. It then compares per-source-reason counts, removing
only the translator's duplicate `#N` suffix by looking up each executed rule's
original message. Composite/unknown Magic messages are not guessed into vendor
rule IDs. `passed` means every explicitly selected cell has agreement `true`;
it is not inferred from zero total violations.

Synthetic controls cover zero/zero with and without full execution, partial
execution, nonzero reasons across duplicate `#N` statements, unequal counts,
an unknown Magic reason, and invalid execution. Focused controls: 2 passed.
Broader non-slow-real oracle selection: 60 passed, 1 skipped, 2 deselected,
3 subtests in 159.59 s. On the same exact `68ecb8b915` inv_1 control the repaired
report has 58/58 translated rules executed, no unsupported rules, both reason
counters empty, `agreement=true`, and `passed=true`; report SHA-256 is
`12fcc37b7c0c1ab55a9c561cecf94d707b92a93f90a5243e8a031d9b089f985d`.
This is a one-cell full-translated-deck comparison. It is not library-wide
coverage, an all-rules ladder pass, or a physical stage/fixture/sign-off claim.

## OQ-004 continuation — exact EXTRACT/0ef8 public-port audit

Independent consumption of the posted ready source `6af6536e5d` regenerated
both actual routed wrappers from `designs/inverter/v1/generic.json`. The GDS
artifacts are unchanged: sky130
`a3bc2038a6a1d0f9dfabe1ef4ab6d811e243241ae9419e7c240eb5633907372b` and IHP
`4e8080564854aefa80c240e8f65709bfedfd102feb2ea3b8006d4151a7cb9717`.
The candidate extraction now selects only top/public labels: sky130 ports are
`('VGND','VPWR','y','a','VNB','VPB')` (extract JSON SHA-256
`91250ba7430d3d4801fc30bdade47863dea74a70f5e4b895249439664f13fae8`),
and IHP ports are `('VSS','VDD','y','a')` (extract JSON SHA-256
`bad788adbe62baf287d42f39302452efe1f28acb024de90b09596d236f591d51`).
This removes the former child-internal `Y`,`A` from the declared top port list.
Both probes have two real devices and complete directed RC coverage with
coupling capacitance explicitly absent; no independent RC accuracy result is
implied.

Independent Magic import diagnostics find exactly the same public text-name
sets: sky130 `VGND,VNB,VPB,VPWR,a,y` and IHP `VDD,VSS,a,y`. Magic still reports
missing uppercase `A,Y` because the generated top text remains lowercase;
sky130 also retains three importable `VNB` labels. Strict verification remains
sky130 RED (`drc_clean=false`, 16 DRC reasons, `lvs_match=false`). IHP's
unchanged named-pin LVS comparison still passes and maps `a|A`, `y|Y` with the
power pins, so `layout_text_diagnostic.port_contract_met=false` is retained as
an independent text-contract warning rather than used to negate a completed
netgen result. The candidate public-port/alias change therefore agrees with
the independent Magic import on available labels, but does not repair route
text naming, sky DRC16, or strict sky LVS. Generated GDS/reports were removed;
none is a frozen fixture.

### Independent waveform/deck falsification controls (oracle/09a5)

These diagnostics use the installed GF180 sources and ngspice 44.2 but do not
replace the official comparison, change a tolerance, or establish agreement.
The executable controls are in `oracle/sta_waveform_diagnostic.py`; that script
constructs decks from the unchanged `sta_ngspice.py` reference and changes only
the named experimental condition. Generated waveforms and logs are scratch,
not fixtures.

* Setting `.temp 25` instead of ngspice's default 27 C changed clkinv-rise
  delay from 206.22116295052868 to 205.80640355116918 ps and normalized output
  slew from 65.10655841931764 to 64.91466386874327 ps. The roughly 0.4/0.2 ps
  shifts do not explain the 31.65/25.87 ps comparison deltas.
* Holding the input 50% crossing at 150 ps while changing a 40 ps 30--70%
  ramp to a 50 ps 10--90% ramp changed delay to 193.93266241957557 ps and slew
  to 65.10646641029569 ps. A 40 ps 0--100% ramp gave 191.5648306383939 and
  65.10656385608521 ps. Input shape therefore affects delay, but neither the
  large delay gap nor the slew gap is repaired by a different PWL convention.
* Removing `uic` from both DFF decks left every measured value identical to
  displayed precision: Q-rise delay 1597.7479058865585 ps and slew
  134.46275939693727 ps; Q-fall delay 1157.0430131925608 ps and slew
  68.62352494667044 ps. The established-capture sequence, not the initial DC
  solution, determines these controls.

A 12-point clkinv-rise diagnostic grid over loads 1, 2.416, 7.385 and 16.87 fF
and Liberty input slews 20, 102.7 and 392.9 ps completed with ngspice RC0. At
20 ps input slew, ngspice delay/slew pairs were respectively
95.77494426256432/25.877848583777098,
146.05989626068637/46.12853151425667,
314.501007789145/117.1923582236696, and
632.1611803145635/252.84148301780604 ps. At 102.7 ps the corresponding pairs
were 136.9271730367689/25.877746389660228,
187.423243665395/46.128561486100196,
358.6431992813675/117.19235621915993, and
678.38574954818/252.8414859577143 ps. At 392.9 ps they were
278.61021857288335/45.21005720964181,
348.96147844147424/57.95926938720013,
523.1400438030548/117.19231406589198, and
843.9096817254414/252.84150152994354 ps. A larger attempted grid exceeded the
shell time limit and is deliberately not claimed complete. These scratch
controls support the independently observed load trend; they do not identify a
STA correction. STA/e419 separately reproduced the load trend and falsified
wrapper aliasing, double derating, and subcircuit-hierarchy identity.

The concrete next experiment is outside this bounded oracle control: obtain
the PDK's actual Liberty characterization stimulus/model flow or a second
independent characterization engine and reproduce the table trend. Until then,
the installed Liberty and installed ngspice model data remain a documented
mismatch, not permission to alter either numerical answer or weaken agreement.

### GF180 original-reference netgen hierarchy diagnosis (oracle/cc95)

On exact main `07359afe40`, with `PDK_ROOT=/opt/pdks`, the unchanged
`layout_verification.py` command was run after deterministic placement and
routing of `designs/inverter/v2/gf180mcu.json`:

```
python3 oracle/layout_verification.py gf180mcu --cell inverter \
  --gds <scratch>/routed.gds \
  --reference designs/inverter/v2/gf180mcu.reference.cdl \
  --evidence-dir <scratch>/evidence --json <scratch>/report.json
```

The routed GDS SHA-256 was
`854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27`.
Magic reported `drc_clean=true` and zero DRC reasons. Netgen exited zero but
the strict report had `valid=false`, `lvs_match=false`,
`negative_control_detected=false`; the original-reference comparison had
`pin_mismatch_reported=true`, `missing_pin_reported=false`,
`not_checked_reported=false`, and `mismatch_valid=false`. The comparison log
SHA-256 was
`f13b4acf20ea0b453e903c47ca3066b293e2dc0f214348548c3bd30e19026547`.

The reference wrapper declares `a y VDD VSS VNW VPW` and contains only
`X0 a y VDD VNW VPW VSS gf180mcu_fd_sc_mcu7t5v0__inv_1`; it does not define
that child. Magic extraction declares the same wrapper order and contains the
child instance; its child definition has two transistors. Netgen creates a
placeholder for the undefined reference child, reports `Circuits match
uniquely`, `Netlists match uniquely`, and `Cell pin lists are equivalent`, but
prints extracted wrapper pins `VSS y a VDD VNW VPW` with pin mismatches. This
is therefore unresolved hierarchical-reference/placeholder behavior, not
proof of a routed connectivity defect and not justification to reorder the
reference.

The existing negative control removes the sole wrapper `X0` (line 7), leaving
zero devices. Its edited reference SHA-256 was
`286720d958f3b84053badefae3aa6a970c17a8c87e207fee8d565c184d24961e`; netgen
reported `Circuit inverter contains no devices` and `Not checked`, with log
SHA-256 `708823fe6f7da1ba88a68fae65d515dbdff8ecf9b0cd9ac8962d8961de0baabd`.
The original reference remained unchanged (SHA-256
`fc76be7778edad1f3552f139e0b08545f3ca17478a10dbe81808db074a8f2140`).
A definition-first comparison and a negative control removing one real leaf
transistor are required for meaningful hierarchy/device evidence; the
original wrapper-only control must not be relabeled as a passing negative
control. No reference, route, DRC, fixture, tolerance or strict predicate was
changed by this diagnosis.

### GF180 resolved-child negative-control preflight (oracle/a154)

On exact main `5f4e4205a7`, an independent rerun reproduced the original
strict failure and the separate definition-first diagnostic. The new routed
GDS remained SHA-256
`854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27`.
The original command still returned 1 with `drc_clean=true`,
`lvs_match=false`, `negative_control_detected=false`, and `valid=false`; its
comparison log remained SHA-256
`f13b4acf20ea0b453e903c47ca3066b293e2dc0f214348548c3bd30e19026547`.
The original zero-device negative returned 0 but `mismatch_valid=false` and
`not_checked_reported=true`. No strict result was reinterpreted.

The separate definition-first command returned 0 with
`inputs_unchanged=true`, `resolved_positive.valid=true`, and
`leaf_open_negative.mismatch_valid=true`. Their comparison logs remained
respectively
`6bcc5051ac2acd9d4ef5a2ead300aed6dc77983e1faad1bc8a936869cd1d8f99` and
`1377c52e5246b12f2b3c9a5b25b5e7aeab14961bb836390454f1c8619e976dde`.
The negative log explicitly reports reference/extracted device counts `1`
and `2`, net counts `4` and `6`, `(no matching element) | nfet_05v0 (1)`,
and `Netlists do not match.`; it does not report `Not checked`. Thus the
NMOS deletion is a completed device-level mismatch, unlike the original
wrapper-only deletion.

Source semantics are explicit at installed GF180 library line 4894: the child
ports are `I ZN VDD VNW VPW VSS`, followed by two real X-prefixed transistor
instances. The unchanged wrapper's `X0 a y VDD VNW VPW VSS ...` therefore maps
`a->I`, `y->ZN`, and the power/body nets by name/order once the child exists.
Magic extraction independently contains the same two-transistor child and a
wrapper instance on `VSS y a VDD VNW VPW`; the definition-first netgen result
shows those different instance orders are connectivity-equivalent. Reordering
the wrapper's port declaration or dropping body connections is not supported
by this evidence.

Exact reference repair options, without modifying the append-only original:
(1) the reference producer creates a new versioned resolved reference with
the verbatim installed child definition before the unchanged wrapper, using
a leading SPICE comment for this netgen's file-type discovery; or (2) a new
versioned self-contained flattened reference is independently generated from
that installed child and wrapper, retaining all six named ports and both
transistors. Option 1 is the tested diagnostic above. Neither option
authorizes changing `layout_verification.verify()` to auto-resolve a supplied
reference, relabeling the original result as a pass, or replacing the original
reference/control bytes. Coordinate any new design/reference version with
route/ea34 and rerun the original strict comparison separately.

The live Magic-clean versus ours `NW.2a` disagreement remains unresolved;
this LVS diagnostic does not alter any DRC expectation.

### GF180 append-only resolved reference v1 (oracle/5262)

On exact merged tip `d6e5892c07` (including the raw-CIF production change), the
original v2 reference and its diagnostic remain byte-for-byte intact. A new
oracle-owned producer, `gf180_resolved_reference_v1.py`, materializes only
`gf180mcu-inverter-resolved/v1` in `oracle/`; it copies installed GF180 library
lines 4894--4897 verbatim before the unchanged original wrapper. The source
wrapper remains SHA-256
`fc76be7778edad1f3552f139e0b08545f3ca17478a10dbe81808db074a8f2140`; the new
artifact is
`9d079cab6867139e1e71687817d0f5b2e031f4d049ea1e2e9cda43b8b9522dd0`.
The producer emits a separate provenance manifest containing generator,
wrapper, installed-library and child-definition hashes and an exact reproduction
command. A unit control regenerates the committed bytes, checks child-first and
wrapper-last ordering, and verifies that an input cannot be overwritten. This
is an append-only, non-frozen reference version, not a replacement, fixture
freeze, parity result or stage claim.

Deterministic seed-0 placement/routing regenerated the same GDS SHA-256
`854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27`.
The unchanged original strict comparison again returned 1:
`drc_clean=true`, `lvs_match=false`, `negative_control_detected=false`,
`valid=false`, positive log
`f13b4acf20ea0b453e903c47ca3066b293e2dc0f214348548c3bd30e19026547`,
with placeholder pin mismatches and original zero-device negative `Not checked`.
Thus the core raw-CIF change does not alter this original-reference result.

With the new reference and the same GDS, unchanged strict
`layout_verification.py` returned 1: `drc_clean=true`, `lvs_match=true`,
`negative_control_detected=false`, `valid=false`; positive log
`6bcc5051ac2acd9d4ef5a2ead300aed6dc77983e1faad1bc8a936869cd1d8f99`.
The overall RED is retained because unchanged strict negative editing removes
the sole wrapper instance and netgen reports `Not checked`; that is not a valid
negative control. Separately, the unchanged comparison predicate was applied
to a temporary edit deleting exactly `X_i_0` from the new reference's installed
child. Preflight recorded 2-to-1 real devices and no other edit; the source
reference remained unchanged. Netgen returned a completed explicit mismatch
with reference/extracted device counts 1/2, `not_checked_reported=false`,
`mismatch_valid=true`, and log SHA-256
`1377c52e5246b12f2b3c9a5b25b5e7aeab14961bb836390454f1c8619e976dde`.
No auto-resolution, predicate, tolerance, deck, original artifact or original
diagnostic was changed. Focused tests: 10 passed, 59 deselected.

### GF180 append-only resolved controls/v1 (oracle/c7a8)

A new explicitly versioned package,
`oracle/gf180_inverter_resolved_controls_v1/`, pairs a byte-exact copy of the
`gf180mcu-inverter-resolved/v1` positive with a child-device-open negative.
Neither original v2 nor the prior resolved-v1 bytes were edited. The positive
and source hash remains
`9d079cab6867139e1e71687817d0f5b2e031f4d049ea1e2e9cda43b8b9522dd0`; the
negative is
`c8aaa6f01f396220e28604537f9c2a186bf6fff691a45319520ded263f40474d`.
`gf180_resolved_controls_v1.py` deterministically removes only child line 3,
`X_i_0 ZN I VSS VPW nfet_05v0 W=8.2e-07 L=6e-07`. Its committed provenance
binds the generator, source positive, installed library lines 4894--4897, both
artifacts, and the exact 2-to-1-device edit preflight. It is not frozen and is
not a stage, parity or sign-off claim.

The new `compare` subcommand independently calls unchanged
`layout_verification.compare_netlists` and `lvs_predicate` for the two labeled
controls; it does not redefine a failed primary LVS comparison as a successful
negative and does not change `verify`, auto-resolve references, or alter a
predicate, tolerance or deck. On the same seed-0 GDS
`854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27`, it
returned 0 with `drc_clean=true`, `positive_complete=true`,
`negative_complete=true`, and package `valid=true`. Netgen returned 0 for both.
Positive: `valid=true`, `mismatch_valid=false`,
`not_checked_reported=false`, unique circuit/netlist matches and `LVS Done`;
log SHA-256
`6bcc5051ac2acd9d4ef5a2ead300aed6dc77983e1faad1bc8a936869cd1d8f99`.
Negative: `valid=false`, `mismatch_valid=true`,
`not_checked_reported=false`, explicit stdout/log mismatch and `LVS Done`;
log SHA-256
`1377c52e5246b12f2b3c9a5b25b5e7aeab14961bb836390454f1c8619e976dde`.

Separate unchanged full-verifier reruns on that GDS preserved both RED
results. Original v2 returned 1: `drc_clean=true`, `lvs_match=false`,
`negative_control_detected=false`; positive log
`f13b4acf20ea0b453e903c47ca3066b293e2dc0f214348548c3bd30e19026547`,
pin mismatch true and missing-pin false; wrapper negative `Not checked` true,
`mismatch_valid=false`, log
`fd4145511aee1a208a6315e3265520cf5bf76713180e14b0ba42b5aebb86d45c`.
Prior resolved-v1 returned 1: `drc_clean=true`, `lvs_match=true`,
`negative_control_detected=false`; positive log
`6bcc5051ac2acd9d4ef5a2ead300aed6dc77983e1faad1bc8a936869cd1d8f99`;
wrapper negative `Not checked` true, `mismatch_valid=false`, log
`d194b91380b308eae5850566d8e29226ee935febae9c6b54d1f440cbc723f681`.
Focused package/reference/hierarchy/predicate tests: 11 passed, 61
deselected. Reproducibility checks compared both generated artifacts
byte-for-byte with the committed versions and confirmed source overwrite
refusal.

### GF180 real-cell DRC harness expectation update (oracle/c7a8)

The old execution-blocker expectation in `test_oracle.py` was stale, but the
NW.2a disagreement recorded for main `07359afe4` is not current-main evidence.
After mechanically merging main `dab369b692`, unchanged
`compare_cell_drc.compare(Path('/opt/pdks'), 'gf180mcu', [cell])` returned both
`gf180mcu_fd_sc_mcu7t5v0__inv_1` and
`gf180mcu_fd_sc_mcu7t5v0__nand2_1` with `magic_valid=1`, `ours_valid=1`,
`ours_errors=0`, empty Magic reasons, empty pijl `by_rule`, `agreement=true`,
and `passed=true`. That matches the integrated raw-CIF selector fix, which is
not present in the audit snapshot. Only the harness expectation was updated;
no DRC code, comparator, fixture, predicate, tolerance or deck changed. This is
an exact two-cell result, not physical parity or a stage claim.

### GF180 genuine injected-short control (oracle/2c03; additive v1 package)

The existing resolved-controls/v1 clean positive and real child-device-open are
preserved byte-for-byte (SHA256 respectively
`9d079cab6867139e1e71687817d0f5b2e031f4d049ea1e2e9cda43b8b9522dd0`,
`c8aaa6f01f396220e28604537f9c2a186bf6fff691a45319520ded263f40474d`;
provenance `805d737806a6533d658e095490ec357a54094bf8c375b9d29079ec4d36371e4e`).
No open is relabeled as a short. The new
`oracle/gf180_inverter_resolved_short_control_v1/child-device-short.reference.cdl`
adds exactly `X_pijl_short_0 ZN ZN VDD VNW pfet_05v0 W=1.22e-06 L=5e-07` to
the installed inv_1 definition. Drain and gate tied to ZN and source to VDD
make a genuine two-terminal output-to-VDD short; both original transistors,
all ports and the wrapper are unchanged. Its generator requires new outputs
and records source/library/generator hashes and exact edit preflight.

On deterministic seed-0 GDS SHA256
`854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27`, independent
Magic + Debian netgen-lvs runs returned: clean positive match, open mismatch
valid with no `Not checked`, and short mismatch valid with no `Not checked`.
The short reference/extracted child has 3/2 devices; netgen identifies the
unmatched shorting PMOS. Short comparison log SHA256 is
`750c256a7795b6ac5c74e971d677b44f0566d3d1e3a963a28ffe1ce614095dc8`.
This is a new control and its execution evidence only, not original GF180
strict-v2 verdict, physical parity, stage, score, freeze or sign-off evidence.

Exact focused regression command (run from `packages/pijl-silicon`):
`PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest python3 -m pytest tests/test_oracle.py -k 'Gf180ResolvedShortControl' -q`
=> RC0, `4 passed, 73 deselected in 11.56s`. The real test itself regenerates
GDS through the unchanged CLI and separately checks positive/open/short. The
manual independent reproduction used the same place/route seed-0 commands,
then `python3 oracle/gf180_resolved_controls_v1.py compare --package-dir
oracle/gf180_inverter_resolved_controls_v1 --gds <GDS> --evidence-dir <new>
--magic /usr/local/bin/magic --netgen netgen-lvs` (RC0) and
`python3 oracle/gf180_resolved_short_control_v1.py compare --package-dir
oracle/gf180_inverter_resolved_short_control_v1 --extracted
<clean-open>/work/top_magic_extract.spice --evidence-dir <new> --netgen
netgen-lvs` (RC0). Netgen process RC was 0 for each completed comparison;
this is not used alone as success. Positive/open/short comparison-log hashes
were respectively `6bcc5051ac2acd9d4ef5a2ead300aed6dc77983e1faad1bc8a936869cd1d8f99`,
`1377c52e5246b12f2b3c9a5b25b5e7aeab14961bb836390454f1c8619e976dde`,
`750c256a7795b6ac5c74e971d677b44f0566d3d1e3a963a28ffe1ce614095dc8`.
The new short CDL SHA256 is
`1ca32f9769354bbf03a3d32a01caf4db9df4fd0046ba72dad22ba27f594bb966`.

### OQ-009 continuation — clean and known-error controls now use the same explicit style

The bare-cell clean control previously inherited Magic's default style while
its known-error control selected `drc(full)`.  A controlled A/B read the style
at `drc check` on the unchanged installed NAND2 GDS.  The inherited style was
`drc(fast)` on all three PDKs.  Results were GF180 0 / sky130 0 / IHP 0 under
`drc(fast)`, and GF180 0 / sky130 **7** / IHP 0 under `drc(full)`.  The seven
sky130 full-DRC boxes are real, not filtered: one `nwell.4` covering the N-well,
three `LU.2`, and three `LU.3` covering the individual diffusion regions.

The bare `sky130_fd_sc_hd__nand2_1` GDS has no substrate/well tap cell or
surrounding placement wrapper.  These full-DRC results are therefore expected
for this tapless-cell context; they are not evidence that an assembled row is
clean and must not be relabeled as clean.  A full-DRC gate for an assembled
layout still has to see and resolve them.  In particular,
`compare_cell_drc.py` continues to select `drc(full)` unchanged, so its sky130
bare-cell full-style violations remain visible.

For this specific positive/injected-geometry control pair, both paths now
explicitly select `drc(fast)` and emit a `STYLE` marker.  `parse_result`
rejects a missing, duplicate, or different style, and records `drc_style` in
its JSON.  This changes no Magic rule, reason, box, PDK input, expected
predicate, or full-DRC comparator.  The injected geometry remains exactly
20 x 10 internal units with its extent preflight and continues to produce one
metal1 minimum-area violation on every PDK.  The reason for choosing fast here
is limited and explicit: it preserves the established bare-cell scope while
making both controls identical, without waiving the full-DRC tap findings.

Real same-style execution after the repair returned GF180 clean/error = 0/1,
sky130 = 0/1, IHP = 0/1, all with `drc_style=drc(fast)`.  The errors were GF180
`M1.3`, sky130 `met1.6`, and IHP `M1.d`.  Focused command:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=packages/pijl-silicon/src \
  uv run --no-project --with numpy --with pytest python -m pytest -q \
  --tb=short packages/pijl-silicon/tests/test_oracle.py \
  -k 'MagicDRCOracleTests or real_magic_drc_clean_and_negative_controls_all_pdks'
```

Result: `6 passed, 73 deselected in 25.25s`.  This is control compatibility
evidence only, not a stage, parity, freeze or sign-off claim.

## OQ-017 continuation — independent clkinv deck semantics audit; no oracle change justified

This is scratch-only diagnostic execution evidence on exact main
`517612e4944a8bc6380252005237fdfe075aaf54`, not a replacement reference,
fixture, agreement result or sign-off. No installed PDK file, official deck,
candidate, comparison result, tolerance or threshold was changed. The diagnostic decks and
artifacts were scratch-only under `oracle/.scratch-oq017-003e/` and were
removed after extracting the reported measurements; they are not a frozen
fixture. The installed source hashes
remain SPICE `0e126c5e10e45e705a83acfa47f6fd2c4ef0357e99c339dec43cdc16bfb13664`,
Liberty `a846211df4953489abd9bca74dd2ae59cbc44b7d5643b99965d4dfd05f76287a`,
`design.ngspice` `7e222f050318388f37543a64fbd0be55cc15e4b93f57501a09f7c159c4c9e561`
and `sm141064.ngspice` `69a7ab877344a6d477fdd11440457f64e7ad88a624504a737a161da463de8bc8`.

The installed cell definition at SPICE lines 2266--2270 is exactly one
`X_i_0 ZN I VSS VPW nfet_05v0 W=4.8e-07 L=6e-07` and one
`X_i_1 ZN I VDD VNW pfet_05v0 W=1.22e-06 L=5e-07`. In the active typical
`fets_mm` section at lines 46950--46992, `nfet_05v0` directly contains
`m0 d g s b nfet_06v0 ... w=w` and `pfet_05v0` directly contains
`m0 d g s b pfet_06v0 ... w=w`. Neither contains the `xr1`/`xr2`
`nplus_u_m2`/`pplus_u_m2` SAB resistors found only in the separate
`nfet_06v0_dss`/`pfet_06v0_dss` definitions. The official deck instantiates
that shipped cell verbatim, so substituting DSS would change the device
semantics rather than repair them.

For each scratch variant, `sta_ngspice.make_deck` was left unchanged except
for the named DUT or condition; real `/usr/bin/ngspice -b` ran from the
installed `libs.tech/ngspice` directory with `PDK_ROOT=/opt/pdks`. The
unchanged `read_waveform` and `measure` routines measured every successful
run. Each successful variant below returned 0 for both transitions, produced
6014 samples, measured the input physical 30--70 interval as exactly 40 ps,
and preserved the exact 150 ps input midpoint. Output slew is the measured
physical 30--70 interval times one Liberty derate of 0.5. All values below
are picoseconds; delay is input 50% to output 50%.

| DUT / condition | output-rise delay | output-rise derated slew | output-fall delay | output-fall derated slew |
| --- | ---: | ---: | ---: | ---: |
| shipped cell, official conditions | 206.221163 | 65.106558 | 152.660851 | 42.742153 |
| verbatim two-device plain `05v0` | 206.221163 | 65.106558 | 152.660851 | 42.742153 |
| direct plain inner `06v0` | 206.221163 | 65.106558 | 152.660851 | 42.742153 |
| both `06v0_dss` | 426.356516 | 157.606005 | 299.168954 | 103.635108 |
| NFET DSS only | 313.143330 | 106.564439 | 214.913318 | 70.541209 |
| PFET DSS only | 320.270376 | 115.904532 | 237.260982 | 75.640938 |
| shipped, explicit `.temp 25` | 205.805856 | 64.914627 | 152.259384 | 42.592016 |
| shipped, Magic junction geometry | 240.676516 | 79.652262 | 176.391439 | 52.309876 |

The shipped, explicit plain `05v0` and direct plain `06v0` waveforms are
byte-identical, not merely close: rise SHA-256 is
`fa0275c61db0adce897f78ab89ae5409de6ee538cb0ecf448c57d9b55fe42187`
and fall SHA-256 is
`a8a99d768bfd23484f9b4d87eaa1392b4f52e8061e028e033bf88629917c5172`.
These are also the hashes of the original official reference waveforms. The
DSS alternatives are substantially slower, including at low load, and cannot
explain the installed Liberty's faster low-load delays/slews. An attempted
DSS `s_sab=0 d_sab=0` control failed transient convergence and was rejected;
it is not used as numerical evidence or worked around.

The stimulus and load semantics were independently checked from the generated
deck. `VIN` is a full-rail PWL with breakpoints 100 and 200 ps, hence its
30--70 interval is 40 ps and its Liberty-normalized index is 20 ps; delay is
relative to its exact 150 ps midpoint. `CLOAD zn 0 3.7430000000000003e-15`
is the sole specified output load. The output-rise/fall 30 and 70% crossings
are selected by the unchanged measurement routine and multiplied once by
0.5. Explicit `.temp 25` differs from the shipped nominal run by less than
0.5 ps and does not explain the mismatch. Load-only controls, changing no
other deck semantics, gave:

| CLOAD | rise delay / derated slew (ps) | fall delay / derated slew (ps) |
| ---: | ---: | ---: |
| 1 fF | 109.039448 / 25.877931 | 89.257676 / 16.910550 |
| 3.743 fF | 206.221163 / 65.106558 | 152.660851 / 42.742153 |
| 10 fF | 418.388914 / 154.590589 | 291.819752 / 101.666757 |
| 52.4 fF | 1836.658708 / 760.971729 | 1224.687827 / 500.964110 |

An independent Magic 8.3 extraction of the installed clkinv GDS returned 0
and selected the same plain `nfet_05v0`/`pfet_05v0`, with no DSS devices. It
supplied NMOS `ad=as=0.2112p`, `pd=ps=1.84u` and PMOS
`ad=as=0.5368p`, `pd=ps=3.32u`. Adding exactly those junction areas and
perimeters to the shipped schematic devices gives the slower final row above.
The default and `ext2spice lvs` outputs were byte-identical (SHA-256
`d08cda89836c1a693adb3eb6b89c1e3120aea72fe016b5099a9f69d1959b0f36`)
and contained no additional resistance/capacitance cards. Magic's `.ext`
file contains coupling-cap records, but they were not converted into guessed
lumped loads or fitted parameters.

Conclusion: the official clkinv deck's device bindings, source/drain
semantics, ramp, thresholds, single slew derate and load are faithful to the
installed sources. Neither DSS substitution nor the omitted schematic
junction geometry can account for Liberty being faster; both make ngspice
slower. No oracle defect was proven, so `oracle/sta_ngspice.py`, the official
references and comparison predicates remain unchanged. This also does not
prove that the installed Liberty was characterized from this exact schematic
or that any candidate/PDK model is universally correct. The established RED
comparison must remain visible; parameter fitting, switching the official
DUT to DSS and rewriting expected values are not justified by this audit.

## OQ-017 closing note — authorized skip, real comparison retained RED

Proctor directive `d0802dcf22` authorizes stopping OQ-017 diagnosis while
preserving the exact OpenSTA/Liberty acceptance tests and leaving the real
ngspice comparison, decks, tolerances and RED 0/4 result unchanged. The skip,
its silicon-audit/9c2b reviewer and its **−10 point** score penalty are recorded
in `SKIPPED.md` and count against the score. This is not a sign-off or a claim
that the disagreement passed.

## OQ-004 continuation — current-main injected-short SIGABRT is not reproduced (oracle/2f33)

On exact main `e77662a17f283765d2e9e90ccad1bf636e9d787e`, the unchanged
versioned GF180 injected-short fixture and unchanged acceptance predicate were
rerun independently with `PDK_ROOT=/opt/pdks`, `DISPLAY=:99` and
`PYTHONPATH=packages/pijl-silicon/src:src`.  The focused command
`uv run --no-project --with numpy --with scipy --with pytest python -m pytest packages/pijl-silicon/tests/test_oracle.py -q --tb=short -k 'Gf180ResolvedShortControl and real_magic_and_netgen'`
returned RC0, **1 passed, 78 deselected in 35.55s**.  The test requires the
completed independent netgen comparison log, `lvs_done=true`,
`mismatch_valid=true`, explicit mismatch in stdout and log, no `Not checked`,
and comparison-log SHA-256
`750c256a7795b6ac5c74e971d677b44f0566d3d1e3a963a28ffe1ce614095dc8`.
The full unfiltered command
`uv run --no-project --with numpy --with scipy --with pytest python -m pytest packages/pijl-silicon/tests/test_oracle.py -q --tb=short`
returned RC0, **78 passed, 1 skipped, 3 subtests passed in 257.49s**.

Thus the archived `bf841dc3ed` RC=-6/SIGABRT with no comparison log was not
reproduced on this tip.  No malformed generated input or remaining oracle
invocation/setup defect was established, and no speculative oracle correction
is justified.  The archived crash remains a failed negative control, never a
valid mismatch; this entry does not relabel that historical evidence as a
pass or claim to have fixed its unknown trigger.  No fixture, generated CDL,
PDK file, netgen invocation, comparison predicate, tolerance or skip was
changed.

## OQ-004 continuation — current-main real sky130 routed inverter controls and exact-case TEXT diagnostic (oracle/f4d1)

On the tree based on main `5fcef9a65e`, a scratch-only seed-0 placement and
route of `designs/inverter/v1/generic.json` produced GDS SHA-256
`9c8da72e529e1b9857d89d04315e88833722ee4ae5fa80261aa7fd6d7712c08c`.
The unchanged `layout_verification.verify` program, using an unmodified copy
of the installed `sky130_fd_sc_hd__inv_1` SPICE subcircuit with only its
subcircuit name changed to `inverter`, returned RC0 with `valid=true`, Magic
DRC `clean=true`, valid Magic extraction and strict netgen-lvs unique matches
for all six pins `A|a,Y|y,VPB,VNB,VGND,VPWR`.  Its completed one-device-open
control returned a valid, explicit mismatch.  The focused command
`uv run --no-sync python -m pytest packages/pijl-silicon/tests/test_oracle.py::ArbitraryLayoutOracleTests::test_real_sky130_routed_inverter_drc_lvs_and_open_control -vv`
returned RC0, **1 passed in 157.47s**.  The subsequent full unfiltered
`uv run --no-sync python -m pytest packages/pijl-silicon/tests/test_oracle.py -vv`
returned RC0, **79 passed, 1 skipped, 3 subtests passed in 396.56s**.

This run also exposes a naming-contract distinction that must not be
normalized away.  The generic design and GDS contain accepted top TEXT
`a,y,VPWR,VGND,VNB,VPB`, while the installed SPICE declaration is
alphabetical `A,VGND,VNB,VPB,VPWR,Y`.  Netgen's successful comparison is
case-insensitive for these logical names; the independent
`layout_diagnostics.gds_report` port membership check is deliberately
case-sensitive and therefore reports `missing_ports=["A","Y"]` and
`port_contract_met=false`.  The new regression preserves and asserts that
false result.  It does not turn the successful netgen LVS result into a GDS
port-text pass.  No product behavior, diagnostic predicate, installed
reference, DRC/LVS predicate, negative control, tolerance or fixture was
changed to obtain this result.  Whether generic-design lowercase logical
ports should be emitted with a different case is a separate route/design
interface question, not evidence that the oracle should ignore case.

All generated GDS/DEF/SPICE, extraction, reports and comparison logs were
under a temporary directory and were not frozen or added as fixtures.  This
is execution evidence only, not parity, ordered-stage completion or sign-off.
## OQ-019 — Debian IRSIM rejects the shipped sky130 electrical deck; stock control proceeds

Independent oracle/32da reproduction on clean `0a2d14c46e`, distinct from the
GF180/IHP missing-deck condition in OQ-008. Exact invocation:
```
DISPLAY=:99 PDK_ROOT=/opt/pdks python3 packages/pijl-silicon/oracle/irsim_probe.py --all
```
returned 1. GF180 and IHP still report `missing real IRSIM parameter file`.
sky130 reports no explicit inverter result. The installed, unmodified
`sky130A_tt_nom_27.prm` parser output includes `Unrecognized input line (;)`
and `lambda`, wrong argument counts for `c` declarations, unrecognized
`lowthresh`, `highthresh`, and `subparea`, malformed transistor-parameter
lines, and `Wrong number of args for 'd' (3)` on `device nfet`/`device pfet`,
ending with `Too many errors in sim file`. Thus the earlier launcher errors
are not the remaining limitation, and a simulation success is not established.

A control with the unchanged explicit two-transistor inverter and command file
but IRSIM's stock `/usr/lib/x86_64-linux-gnu/irsim/prm/scmos100.prm` proceeds
through the command file and prints both marker pairs; high is `in=1 out=0`
and low is `in=0 out=1`. This isolates incompatibility with the shipped sky130
PRM rather than the display or stimulus file. The stock deck is diagnostic
only, never a replacement foundry reference. No PDK/oracle tool, tolerance,
deck, skip, or OQ-017 result was changed, and no switch-level agreement or
skip is claimed. Raw evidence is transient per sandbox; the above invocation
reproduces it.

### OQ-019 control-scope correction (same reproduction)

The stock-deck control above was also run with bare native `h in; s; d in
out; l in; s; d in out` commands. It returned 0 and printed `in=1 out=0`
then `in=0 out=1`. In contrast, the probe's `print ORACLE_*` lines produce
`Unknown option. Valid options are: banner legend times title outline file`
and `error reading script`. Therefore stock `scmos100.prm` proceeding through
loading and native stepping is established, but successful execution of the
existing marker command file is not. This correction supersedes only the
preceding paragraph's claim that both marker pairs printed; it does not alter
or excuse the independently observed real-sky130 PRM rejection.

### OQ-019 final raw-output correction

Reading the full stock control stdout (rather than relying on the expected
marker path) shows both native-step results are `in=... out=X`, not opposite
0/1 values. Thus stock `scmos100.prm` proceeds through loading and native
steps, but does not establish a successful inverter logic simulation. The two
preceding control paragraphs claimed observed 0/1 states without sufficient
raw-output verification; those claims are withdrawn. The independently
reproduced real-sky130 PRM rejection remains unchanged and is the established
result of this item. No successful IRSIM logic check is claimed for either
deck.

## OQ-019 current-main manifest disposition — sky130 IRSIM remains tool/deck RED (oracle/93e4)

Following the independent Priority-1 audit of exact main
`1ad2d00cab9d93a4463c49096ea1a0e60f8fc277`, the oracle review manifest now
explicitly labels the sky130 IRSIM row **EXPECTED RED/INCOMPATIBLE**, rather
than merely saying that an installed deck exists. The literal manifest command
was rerun from `packages/pijl-silicon` with read-only `PDK_ROOT=/opt/pdks`:
```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src W="$(mktemp -d /tmp/oracle-irsim.XXXXXX)" && DISPLAY=:99 python3 oracle/irsim_probe.py --pdk-root /opt/pdks sky130 --evidence-dir "$W"
```
On installed Debian `irsim 9.7.104-1.1` this again exited **1**. The probe
found the unmodified sky130A deck with SHA-256
`f7d5ab15af7384736cb6de56775ae6a3b7fec5f849fc8f4512da417b8fc1eeb4`;
IRSIM reported `unknown electrical parameter: (device)` at PRM lines 20--30,
33--34 and 37--38, then `Too many errors`. The probe returned `passed=false`,
`high=null`, `low=null`, and the explicit simulation error
`Debian IRSIM rejects installed sky130 PRM device declarations`. Thus this is
an installed-tool/installed-deck incompatibility and **no successful
switch-level simulation is claimed**. The same literal row command for GF180
and IHP also exited 1 with `missing real IRSIM parameter file`, preserving
their separate OQ-008 missing-deck disposition. No PDK, tool, oracle source,
comparison, tolerance, fixture, skip or evidence bytes were changed. The
manifest change is documentation/launcher repair only, not freeze, stage,
parity or proctor sign-off.

## OQ-020 — Generic real-cell ngspice DC runner and GF180 latq operating points

The independent `oracle/ngspice_cell_dc.py` runner accepts an arbitrary real
cell, named driven pins, explicit vectors, and named top/internal node
observations. It contains no cell-name registry and imports no candidate or
switch-simulator code. Each vector is a fresh history-independent DC operating
point, not a sequential latch truth-table experiment. This is agreement
infrastructure only, with no fixture-freeze, sign-off, or switch-simulator
pass claim.

### OQ-020 combined-tip execution evidence

An isolated combined archive of oracle `508876d203` and simulator
`cd71d19766`, with exact simulator sources overlaid, ran:
```
PDK_ROOT=/opt/pdks DISPLAY=:99 \
PYTHONPATH=packages/pijl-silicon/oracle:packages/pijl-silicon/src:src \
uv run --no-project --with numpy --with scipy --with pytest \
python -m pytest \
packages/pijl-silicon/tests/test_sim.py::test_real_gf180_latq_independent_ngspice_dc_comparison \
-q --tb=short
```
Result: RC0, **1 passed in 1.27s**. The real ngspice result was valid and the
comparison retained all four fresh-state Q/storage mismatches. This is a
successful execution of an honest mismatch-preserving diagnostic, not analog
or switch parity and not sequential behavior evidence.

### GF180 resolved-short-control reproducibility after placement 89efff9 (oracle/14aa)

The exact-main `a4cf2c2f81` focused control initially failed before running
Magic: seed-0 route produced GDS SHA-256
`594bed0bbfdbb40b933417ff565f5cbc566b0972afad0a5ce462b919bac0f8c1`,
not the previously recorded
`854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27`.
Independent archives reproduce `854c0b...` at both `012dff6bbf` and
`1051048b6a`; integrated placement `1ed70e9` (producer `89efff960e`) is the
first tested ancestor producing `594bed...`.  That source-backed placement
fix expands the legal GF180 boundary-pin floorplan from one row to seven and
changes the legal route.  This is not timestamp or repeated-run drift.

The unchanged control scripts were then run against the current `594bed...`
GDS.  They returned DRC clean, clean-positive match, explicit child-device-open
mismatch, and explicit genuine-short mismatch; both negatives had
`mismatch_valid=true` and `not_checked_reported=false`, and the short had
`lvs_done=true`.  Netgen log SHA-256 values for positive/open/short are
respectively
`f3fe6ce1dddf2abe5fe475aef1354d37e6ad45e39cf9bbd7c5377675ec4f711b`,
`953be96d341313b89c07897b26a737ef6daf8de9979e28faadfca09e1ddcc99b`, and
`cd6ad9a3ff52e1dc0bd7ea539d8bdc494f459865097e0153b3e35ee73d313822`.
Only the current reproducibility expectation in `tests/test_oracle.py` was
updated.  The earlier evidence above, all versioned fixtures, comparison
predicates, tolerances, oracle scripts and PDK data remain unchanged.  This
is one GF180 inverter control result, not a stage, parity, freeze or sign-off
claim.

## OQ-004 continuation — current sky130 wrapper verdict separates DRC from LVS

On `c6a82ebfdb`, the real routed-sky130 inverter focused test was rerun with:
```
PDK_ROOT=/opt/pdks DISPLAY=:99 \
PYTHONPATH=packages/pijl-silicon/src:packages/pijl-silicon/oracle \
uv run --no-project --with numpy --with scipy --with pytest python -m pytest \
packages/pijl-silicon/tests/test_oracle.py -q --tb=short \
-k 'real_sky130_routed_inverter'
```
It remains RED. The report has `lvs_match=true`,
`negative_control_detected=true`, and `valid=false` because Magic reports
`drc_count=16`, `drc_clean=false`; all 16 retained messages are
`Metal1 spacing < 0.14um (met1.2)`. The positive netgen comparison completes
with unique circuit/netlist matches and no pin mismatch. The removed-device
negative completes as an explicit mismatch with `not_checked_reported=false`.
Thus this is a physical route/DRC Stage-3 RED, not an LVS acceptance-predicate
failure and not Stage-0 evidence. No DRC count is ignored and no expectation
was changed. The wrapper now lists failed gates in its top-level `failure`
field so a true LVS result cannot hide the DRC cause; `valid` still requires
DRC clean, positive LVS, and negative detection.

### GF180 original-hash lineage isolation (oracle/2ac5, 2026-12-17)

A controlled clean-archive matrix resolves the apparently contradictory
`854c0b...` and `594bed...` reports.  It also corrects the earlier incomplete
statement that the pre-`a8337d` grid partition alone restores the original
hash: that is true on the route branch's older placement lineage, but not on
integrated main after placement `1ed70e9` (producer `89efff960e`).

For each source revision, a fresh `git archive` was used with the checked-in
`designs/inverter/v2/gf180mcu.json`.  The direct CLI commands were the same as
in the real short-control test: `place ... --pdk gf180mcu --seed 0`, followed
by `route <placed.def> --pdk gf180mcu --seed 0`.  The environment was
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1` with `uv run --no-project
--with numpy`.  Results:

| exact source | placed DEF SHA-256 / bytes | routed DEF SHA-256 / bytes | routed GDS SHA-256 / bytes |
|---|---|---|---|
| `e77662a17f` | `177166a240a6a7b01e0be2cc838db6b5fe1b7c95e4dd7af3fd70b16c92c0bf50` / 664 | `50bac5180b3b6bf253bebdcd961f4b18d8df247213d35134f2580ed9f52670fa` / 734 | `854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27` / 1,451,340 |
| `a8337d651f` | `177166a2...` / 664 | `50bac518...` / 734 | `854c0b53...` / 1,451,340 |
| `93060cb434` | `177166a2...` / 664 | `50bac518...` / 734 | `854c0b53...` / 1,451,340 |
| `a4cf2c2f81` | `821ad7b9ba675b0b54aaa54f5a35a63e9b7d72a0dd72caef28f4a9f73fcf3a32` / 1,041 | `163d82c5bfe1f6268939faef310640536e1cbd00f883fc6d7ace2c7e17899844` / 1,406 | `594bed0bbfdbb40b933417ff565f5cbc566b0972afad0a5ce462b919bac0f8c1` / 1,453,004 |
| `71388d6167` | `821ad7b9...` / 1,041 | `163d82c5...` / 1,406 | `594bed0b...` / 1,453,004 |

The input JSON was identical in every run
(`7ccb93ac18923e1d9d38a11fa093942a97ca01c1c6d4766bf65c78c88bf21aa5`).
Thus the first differing artifact is the placed DEF, before the router runs.
`93060cb434` is not a descendant of `1ed70e9`; it retains the older placement
implementation.  Both `a4cf2c2f81` and `71388d6167` contain that placement
integration.  The `93060cb434` grid hunk cannot by itself restore the original
GDS when overlaid on current main, because its placed-DEF input is different.
No optional-dependency or repeated-run nondeterminism was found.

Two independent runs each on clean `e77662a17f` and `93060cb434` archives
produced byte-identical placed JSON/DEF, routed JSON/DEF and GDS, including the
original `854c0b...` identity.  On a separate clean `93060cb434` archive with
unchanged oracle `1f35d7b35b`, the exact focused real Magic/netgen short-control
test was run with repository-root
`PYTHONPATH=packages/pijl-silicon/src:src`, `PDK_ROOT=/opt/pdks`, and
`DISPLAY=:99`.  It passed once with `--with numpy --with pytest` (45.64 s) and
once with `--with numpy --with scipy --with pytest` (48.53 s).  Both runs
asserted the original hash and completed the real positive/open/short controls.

This is source-lineage evidence, not a request to change routing, placement,
or the expected hash.  The original `854c0b...` assertion and all fixtures and
comparison predicates remain unchanged.  Consequently the control remains RED
on current main rather than being rebound to `594bed...`; any compatibility
change belongs to the appropriate source owner and requires independent review.
No freeze, sign-off, stage, parity or score conclusion follows.

## OQ-011 continuation — consolidated-main two-cell-per-PDK execution matrix (oracle/6644)

A fresh `git archive a3d453e709` was run with `PDK_ROOT=/opt/pdks`,
`DISPLAY=:99`, and `PYTHONPATH=packages/pijl-silicon/src:packages/pijl-silicon/oracle`.
For each family the exact command was:

```sh
uv run --no-project --with numpy python \
  packages/pijl-silicon/oracle/compare_cell_drc.py FAMILY INV NAND2 \
  --output FAMILY.json
```

All six Magic and pijl-silicon executions completed validly, with no
unsupported translated rules and no pijl-silicon execution errors.  GF180
`gf180mcu_fd_sc_mcu7t5v0__inv_1` and `...__nand2_1` each executed 58 translated
rules and agreed with Magic at zero reasons per source rule.  IHP
`sg13g2_inv_1` and `sg13g2_nand2_1` each executed 222 translated rules and
agreed at zero reasons per source rule.  These are selected-cell execution
results, not whole-library or Stage-1 parity claims.

Sky130 remains RED with complete execution evidence.  Both
`sky130_fd_sc_hd__inv_1` and `sky130_fd_sc_hd__nand2_1` executed all 183
translated rules.  Magic reported one each of `LU.2`, `LU.3`, and `nwell.4`
per cell; pijl-silicon reported none of those and instead reported five
`li.c2` violations on the inverter and eight on NAND2.  Both comparison notes
are `Complete deck executed; per-source-reason counts disagree.`  No rule,
reason, geometry, fixture, expectation, tolerance or acceptance predicate was
changed or hidden.  This two-cell matrix does not establish location parity,
per-rule broken-layout coverage, or whole-library agreement.

## OQ-018 — GF180 isolated-wire Magic RC provenance correction (evidence RED)

The previously circulated comparison "Magic approximately 215 aF versus
pijl-silicon 125.0959416 aF" is not reproducible as a like-for-like single
rectangle and must not be used as a model-fitting target.  The new
`oracle/extraction_rc_probe.py` emits the caller's exact GDS rectangle,
Magic input commands, Magic's reported internal box, source technology hash,
GDS hash, complete raw `.ext`, and separate `node`, `substrate` and `cap`
capacitances.  The latter values are in Magic's documented aF units, not fF.

Exact command:

```sh
PDK_ROOT=/opt/pdks \
PYTHONPATH=packages/pijl-silicon/src:packages/pijl-silicon/oracle \
uv run --no-project --with numpy python \
packages/pijl-silicon/oracle/extraction_rc_probe.py \
  --output /tmp/pijl-wire-proof/200x230nm.json --box-nm 0 0 200 230
```

For GDS METAL1 `(34,0)`, this is exactly 200 x 230 nm = 0.2 x 0.23 um, with
one text `A` at GDS `(100,115)` and text type 10.  The script explicitly runs
`extract no coupling`, then `extract all`.  Magic reports internal box
`0 0 40 46`, consistent with its 50 nm input scale, and creates a valid
`wire.ext`; GDS SHA-256 is
`940bf4e74389c1195abb8be1b8a014fdab27df2cd124ce54245e5f7aea45caf9`.
The decisive raw record is:

```
node "A" 0 35.7497 20 23 m1 ...
substrate "VSUBS" 0 0 ...
```

There are no `cap` records for this isolated geometry.  The independently
computed complete-perimeter expression, using unchanged installed nominal
`defaultareacap allm1 metal1 29.304` and
`defaultperimeter allm1 metal1 40.002`, is
`29.304*0.2*0.23 + 40.002*2*(0.2+0.23) = 35.749704 aF`.
Magic's raw value therefore agrees to its printed 1e-4-aF precision.  The
probe retains a deliberately stricter exact-1e-9-aF comparison as RED
because Magic prints only 1e-4-aF precision; that RED does not contradict
the meaningful agreement above.  No tolerance, model or expected value was
changed.

A 2 x 0.23 um run gave Magic 191.889 aF and the independent expression
191.888760 aF.  A 0.2 x 0.86 um run gave Magic 89.8445 aF and the expression
89.844528 aF.  These controls confirm consistent geometry and `.ext` units.
They do not reproduce either 215 or 125.0959416 aF and do not explain the
unavailable original probe's cell boundary, overlap, style or surrounding
geometry.  Any other approximately 215-aF artifact needs its original GDS
and `.ext`; the prior quoted number is not evidence of a current isolated-
wire mismatch.  Broad device/routed/coupling extraction agreement remains
outside this selected-wire result.

### GF180 original-hash reproduction on exact bae9bde130 (oracle/b357, 2026-12-17)

The requested source was exactly
`bae9bde130c85352d5bf2445cb03cab14df2538e`.  Two independent clean exports
were made, each with `git archive "$REV" | tar -x -C "$RUN/tree"`.  From each
export, with repository root as working directory, the direct commands were:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH="$RUN/tree/packages/pijl-silicon/src:$RUN/tree/src" \
uv run --no-project --with numpy python -m pijl_silicon.cli place \
  "$RUN/out/inverter.json" --pdk gf180mcu --seed 0 \
  --def "$RUN/out/placed.def" --json "$RUN/out/placed.json"
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH="$RUN/tree/packages/pijl-silicon/src:$RUN/tree/src" \
uv run --no-project --with numpy python -m pijl_silicon.cli route \
  "$RUN/out/placed.def" --pdk gf180mcu --seed 0 \
  --def "$RUN/out/routed.def" --gds "$RUN/out/routed.gds" \
  --json "$RUN/out/routed.json"
```

The input was copied from the exported
`designs/inverter/v2/gf180mcu.json`; canonicalizing it with `json.dumps`
exactly as the test does gives the prior identity
`7ccb93ac18923e1d9d38a11fa093942a97ca01c1c6d4766bf65c78c88bf21aa5`
(759 bytes).  Both clean runs produced all of these same hashes and sizes:

| artifact | SHA-256 | bytes |
|---|---|---:|
| placed DEF | `d52c5690d4266513c7d4664aa21c2fe759a4678773fd6cecd7ebbbab09500f87` | 681 |
| placed JSON | `4cfeb23510a8ec00ee554d99aa0af36ca58a22b3702085df6221becda5d1661b` | 2,645 |
| routed DEF | `3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807` | 751 |
| routed JSON | `8ca57ca4153a7ec9b91543a21da1f2ebb9cc41a28d7e661c3bb96d597de6d661` | 1,868 |
| routed GDS | `1d8920e5dc4653628b55feac0058242896ebcf24f12616d7919e5a4afcf78c11` | 1,451,340 |

`cmp` confirmed byte identity between the two runs for the input, all five
artifacts above and both CLI stdout JSON files.  The runtimes were 39.54 s and
32.97 s.  Thus current output is deterministic but is **not** the original
expected GDS
`854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27`.
The first divergence remains the placed DEF, before routing.

A further clean-archive revision matrix isolated the new identity:

| source | placed DEF SHA-256 / bytes | routed GDS SHA-256 / bytes |
|---|---|---|
| `2afef4fd2f` (`ca6905a5de` parent) | `8b35b7d3cc35bdd0e87793670231745253b357a4dac5db29227ead919f121521` / 1,074 | `3ed7ca19daf3bf7cbd8042d73f285b5dc471655c4ef30db825f7e57943674d49` / 1,451,468 |
| `ca6905a5de` | `d52c5690...` / 681 | `1d8920e5...` / 1,451,340 |
| `cd6b95eb60` | `d52c5690...` / 681 | `1d8920e5...` / 1,451,340 |

All placed/routed DEF, JSON and GDS files from `cd6b95eb60` were byte-identical
to `ca6905a5de`.  The parent-to-`ca6905a5de` placed-DEF diff changes DIEAREA
from 10080x70560 to 10080x23520 DBU, removes rows 1 through 6, and moves pins
`a` and `y` from (0,34720)/(10080,35840) to (0,11200)/(10080,12320).
The cell remains at (1120,7840), orientation N.  This matches that revision's
source change removing boundary-port-driven core-height inflation; the cache
revision does not change this control's coordinates or bytes.

The exact focused test was also run from a fresh `bae9bde130` export with:

```
PDK_ROOT=/opt/pdks DISPLAY=:99 PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH="$RUN/tree/packages/pijl-silicon/src:$RUN/tree/src" \
uv run --no-project --with numpy --with scipy --with pytest python -m pytest \
  packages/pijl-silicon/tests/test_oracle.py -q --tb=short \
  -k 'Gf180ResolvedShortControl and real_magic_and_netgen'
```

It returned **1 failed, 88 deselected in 29.94 s**.  The failure is the
unchanged assertion: actual `1d8920e5...` versus expected `854c0b53...`.
Execution stops at that assertion, so this run supplies no new Magic/netgen
verdict and must not be represented as one.  No fixture, expected hash,
comparison predicate, tolerance, PDK data or oracle behavior was changed.
The RED is preserved for placement-owner review; this is source-lineage and
reproducibility evidence only, not a freeze, sign-off, parity, score or stage
claim.  No installed vendor DEF corpus was used or inferred; OQ-014 remains
an independent missing-corpus issue.

### GF180 original-hash determinism on exact current main 3e55db1ff3 (oracle/8663, 2026-12-17)

The prior clean-archive experiment was repeated on exactly
`3e55db1ff34aa9f665cad60de66f67eb636d9346`, without changing any fixture,
expected hash, predicate, tolerance, PDK data or oracle behavior.  Two fresh
exports were independently created with:

```
git archive 3e55db1ff34aa9f665cad60de66f67eb636d9346 | tar -x -C "$RUN/runN/tree"
cp "$RUN/runN/tree/packages/pijl-silicon/designs/inverter/v2/gf180mcu.json" \
  "$RUN/runN/out/inverter.json"
```

For `N=1` and `N=2`, from that run's exported repository root and with
`PDK_ROOT=/opt/pdks`, `DISPLAY=:99`, `PYTHONDONTWRITEBYTECODE=1`, and
`PYTHONPATH="$RUN/runN/tree/packages/pijl-silicon/src:$RUN/runN/tree/src"`,
the commands were:

```
uv run --no-project --with numpy python -m pijl_silicon.cli place \
  "$RUN/runN/out/inverter.json" --pdk gf180mcu --seed 0 \
  --def "$RUN/runN/out/placed.def" --json "$RUN/runN/out/placed.json"
uv run --no-project --with numpy python -m pijl_silicon.cli route \
  "$RUN/runN/out/placed.def" --pdk gf180mcu --seed 0 \
  --def "$RUN/runN/out/routed.def" --gds "$RUN/runN/out/routed.gds" \
  --json "$RUN/runN/out/routed.json"
```

Each place-plus-route pair took 38 s.  `cmp` reported all eight compared files
(the input, five artifacts and two stdout captures) byte-identical between the
runs.  Both runs produced:

| artifact | SHA-256 | bytes |
|---|---|---:|
| input JSON | `6ef4e3b69f5d260f2021144a128213f555cfe6fcc5354f208aefacdf545db39c` | 1,256 |
| placed DEF | `d52c5690d4266513c7d4664aa21c2fe759a4678773fd6cecd7ebbbab09500f87` | 681 |
| placed JSON | `4cfeb23510a8ec00ee554d99aa0af36ca58a22b3702085df6221becda5d1661b` | 2,645 |
| routed DEF | `3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807` | 751 |
| routed JSON | `8ca57ca4153a7ec9b91543a21da1f2ebb9cc41a28d7e661c3bb96d597de6d661` | 1,868 |
| routed GDS | `1d8920e5dc4653628b55feac0058242896ebcf24f12616d7919e5a4afcf78c11` | 1,451,340 |

Applying the test's own default `json.dumps(json.load(...)).encode()` to the
input gives the unchanged canonical identity
`7ccb93ac18923e1d9d38a11fa093942a97ca01c1c6d4766bf65c78c88bf21aa5`
(759 bytes) in both runs.  Thus the deterministic current GDS remains RED
against the preserved original
`854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27`.

A separate clean export of the same exact revision ran:

```
PDK_ROOT=/opt/pdks DISPLAY=:99 PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH="$RUN/tree/packages/pijl-silicon/src:$RUN/tree/src" \
uv run --no-project --with numpy --with scipy --with pytest python -m pytest \
  packages/pijl-silicon/tests/test_oracle.py -q --tb=short \
  -k 'Gf180ResolvedShortControl and real_magic_and_netgen'
```

Result: **1 failed, 88 deselected in 23.18 s**, exit 1.  The unchanged hash
assertion reports actual `1d8920e5...` versus expected `854c0b53...`; execution
stops before Magic/netgen, so this supplies no new DRC/LVS verdict.  This is
current-main determinism evidence only, not a freeze, sign-off, score, stage,
parity or installed-vendor-DEF-corpus claim.

### GF180 original-hash independent physical/oracle disposition on exact main 0eed8047ef (oracle/5cac, 2026-12-17)

The preserved original routed-GDS hash RED was independently rerun from a
clean `git archive 0eed8047ef1743d8a447a1dbbce77cf53b7d0f5b` export.  No
fixture, expected hash, comparison predicate, tolerance, PDK data or oracle
script was changed.  The direct reproduction used `PDK_ROOT=/opt/pdks`,
`DISPLAY=:99`, `PYTHONDONTWRITEBYTECODE=1`, and
`PYTHONPATH="$RUN/tree/packages/pijl-silicon/src:$RUN/tree/src"`:

```sh
uv run --no-project --with numpy python -m pijl_silicon.cli place \
  "$RUN/out/inverter.json" --pdk gf180mcu --seed 0 \
  --def "$RUN/out/placed.def" --json "$RUN/out/placed.json"
uv run --no-project --with numpy python -m pijl_silicon.cli route \
  "$RUN/out/placed.def" --pdk gf180mcu --seed 0 \
  --def "$RUN/out/routed.def" --gds "$RUN/out/routed.gds" \
  --json "$RUN/out/routed.json"
uv run --no-project --with numpy python \
  packages/pijl-silicon/oracle/gf180_resolved_controls_v1.py compare \
  --package-dir packages/pijl-silicon/oracle/gf180_inverter_resolved_controls_v1 \
  --gds "$RUN/out/routed.gds" --evidence-dir "$RUN/out/clean-open" \
  --pdk-root /opt/pdks --magic /usr/local/bin/magic --netgen netgen-lvs
uv run --no-project --with numpy python \
  packages/pijl-silicon/oracle/gf180_resolved_short_control_v1.py compare \
  --package-dir packages/pijl-silicon/oracle/gf180_inverter_resolved_short_control_v1 \
  --extracted "$RUN/out/clean-open/work/top_magic_extract.spice" \
  --evidence-dir "$RUN/out/short" --pdk-root /opt/pdks --netgen netgen-lvs
```

The input was canonicalized by the test's own
`json.dumps(json.load(...))`, giving its unchanged 759-byte identity
`7ccb93ac18923e1d9d38a11fa093942a97ca01c1c6d4766bf65c78c88bf21aa5`.
The generated artifacts exactly reproduced the current-main identities:

| artifact | SHA-256 | bytes |
|---|---|---:|
| placed DEF | `d52c5690d4266513c7d4664aa21c2fe759a4678773fd6cecd7ebbbab09500f87` | 681 |
| placed JSON | `4cfeb23510a8ec00ee554d99aa0af36ca58a22b3702085df6221becda5d1661b` | 2,645 |
| routed DEF | `3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807` | 751 |
| routed JSON | `8ca57ca4153a7ec9b91543a21da1f2ebb9cc41a28d7e661c3bb96d597de6d661` | 1,868 |
| routed GDS | `1d8920e5dc4653628b55feac0058242896ebcf24f12616d7919e5a4afcf78c11` | 1,451,340 |

Both direct comparisons exited 0 and completed.  On this actual current GDS,
Magic `drc(fast)` returned 0 with `drc_count=0`, `violations=[]`, `clean=true`,
and `passed=true`.  The independent clean/open comparison reported
`valid=true`, `drc_clean=true`, `positive_complete=true`, and
`negative_complete=true`.  The clean positive had `valid=true`,
`lvs_done=true`, `not_checked_reported=false`, and
`explicit_mismatch=false`.  The genuine open negative had `valid=false`,
`mismatch_valid=true`, `lvs_done=true`, `not_checked_reported=false`, and
`explicit_mismatch=true`; it was therefore detected, not mistaken for an
unchecked result.

The separate genuine PMOS short comparison against Magic's extracted netlist
also completed as a detected mismatch: `complete=true`, `valid=false`,
`mismatch_valid=true`, `lvs_done=true`, `not_checked_reported=false`,
`explicit_mismatch=true`, and `log_explicit_mismatch=true`.  Its log SHA-256
was exactly the preserved
`750c256a7795b6ac5c74e971d677b44f0566d3d1e3a963a28ffe1ce614095dc8`.
This independently exercises both clean connectivity and real open/short
negative detection on the current layout rather than inferring either from
the byte hash.

A second clean export of the same exact main revision ran the unchanged
focused test with:

```sh
PDK_ROOT=/opt/pdks DISPLAY=:99 PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH="$RUN/tree/packages/pijl-silicon/src:$RUN/tree/src" \
uv run --no-project --with numpy --with scipy --with pytest python -m pytest \
  packages/pijl-silicon/tests/test_oracle.py -q --tb=short \
  -k 'Gf180ResolvedShortControl and real_magic_and_netgen'
```

Result: **1 failed, 88 deselected in 23.91 s**, exit 1.  The failure remains
the original assertion, actual `1d8920e5...` versus expected
`854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27`, and that
test still stops before its own Magic/netgen calls.  The direct comparisons
above are therefore additional execution evidence, not a claim that the
focused test passed.

**Disposition:** within this bounded reproduction, the RED is solely exact-
byte lineage from the intentional `ca6905a5de` placement change that removed
port-driven seven-row inflation; the first changed artifact remains the
legal one-row placed DEF.  No independent physical DRC, LVS connectivity,
open/short-control, or oracle-completion regression was found in the current
one-row routed GDS.  This is not evidence that the current GDS equals the
original bytes.  The original `854c0b...` expectation and RED are explicitly
preserved; no baseline was regenerated or rebound, and this disposition is
not a freeze, sign-off, parity, score, or stage-green claim.

### GF180 original-hash determinism independently confirmed on exact main b0bd41e5f5 (oracle/ed3c, 2026-12-17)

This bounded follow-up independently verifies the preceding lineage and
physical/oracle disposition.  The exact source was
`b0bd41e5f55f12e39865c0ef712c1ecf029c46ba`, captured by `git rev-parse main`
at the start of the experiment.  Two independent clean exports were created
with `git -C "$ROOT" archive "$REV" | tar -x -C "$RUN/runN/tree"`, where N is
1 and 2.  No fixture, expected hash, comparison predicate, tolerance, PDK data
or oracle script was changed.

From each exported repository root, with `PDK_ROOT=/opt/pdks`, `DISPLAY=:99`,
`PYTHONDONTWRITEBYTECODE=1`, and
`PYTHONPATH="$RUN/runN/tree/packages/pijl-silicon/src:$RUN/runN/tree/src"`,
the exact commands were:

```sh
cp "$RUN/runN/tree/packages/pijl-silicon/designs/inverter/v2/gf180mcu.json" \
  "$RUN/runN/out/inverter.json"
uv run --no-project --with numpy python -m pijl_silicon.cli place \
  "$RUN/runN/out/inverter.json" --pdk gf180mcu --seed 0 \
  --def "$RUN/runN/out/placed.def" --json "$RUN/runN/out/placed.json"
uv run --no-project --with numpy python -m pijl_silicon.cli route \
  "$RUN/runN/out/placed.def" --pdk gf180mcu --seed 0 \
  --def "$RUN/runN/out/routed.def" --gds "$RUN/runN/out/routed.gds" \
  --json "$RUN/runN/out/routed.json"
uv run --no-project --with numpy python \
  packages/pijl-silicon/oracle/gf180_resolved_controls_v1.py compare \
  --package-dir packages/pijl-silicon/oracle/gf180_inverter_resolved_controls_v1 \
  --gds "$RUN/runN/out/routed.gds" --evidence-dir "$RUN/runN/out/clean-open" \
  --pdk-root /opt/pdks --magic /usr/local/bin/magic --netgen netgen-lvs
uv run --no-project --with numpy python \
  packages/pijl-silicon/oracle/gf180_resolved_short_control_v1.py compare \
  --package-dir packages/pijl-silicon/oracle/gf180_inverter_resolved_short_control_v1 \
  --extracted "$RUN/runN/out/clean-open/work/top_magic_extract.spice" \
  --evidence-dir "$RUN/runN/out/short" --pdk-root /opt/pdks --netgen netgen-lvs
```

Both direct comparisons exited 0 in each run.  Place, route and all
Magic/netgen controls together took 13 s and 12 s respectively.  Both runs
produced the following identical hashes and byte counts:

| artifact | SHA-256 | bytes |
|---|---|---:|
| input JSON | `6ef4e3b69f5d260f2021144a128213f555cfe6fcc5354f208aefacdf545db39c` | 1,256 |
| placed DEF | `d52c5690d4266513c7d4664aa21c2fe759a4678773fd6cecd7ebbbab09500f87` | 681 |
| placed JSON | `4cfeb23510a8ec00ee554d99aa0af36ca58a22b3702085df6221becda5d1661b` | 2,645 |
| routed DEF | `3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807` | 751 |
| routed JSON | `8ca57ca4153a7ec9b91543a21da1f2ebb9cc41a28d7e661c3bb96d597de6d661` | 1,868 |
| routed GDS | `1d8920e5dc4653628b55feac0058242896ebcf24f12616d7919e5a4afcf78c11` | 1,451,340 |

The test's own default `json.dumps(json.load(...)).encode()` gives the
unchanged canonical input identity
`7ccb93ac18923e1d9d38a11fa093942a97ca01c1c6d4766bf65c78c88bf21aa5`
(759 bytes) in both runs.  `cmp` confirmed byte identity of all six listed
artifacts and of `short/comp.out` between the independent archives.  Thus
current output is deterministic but remains RED against the preserved original
GDS identity
`854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27`.
The earlier source matrix already isolates the first current divergence to
the intentional `ca6905a5de` placement correction: its one-row placed DEF
removes boundary-port-driven seven-row inflation before routing.  The older
`594bed...` identity is a superseded lineage observation, not nondeterminism
and not a replacement expectation.

Both unchanged direct oracle comparisons independently completed on both
copies of the current GDS.  Magic DRC returned 0 with `drc_count=0`,
`clean=true`, and `passed=true`.  The clean/open wrapper had `valid=true`,
`drc_clean=true`, `positive_complete=true`, and `negative_complete=true`.
The positive had `valid=true`, `lvs_done=true`,
`not_checked_reported=false`, `explicit_mismatch=false`, and log SHA-256
`6bcc5051ac2acd9d4ef5a2ead300aed6dc77983e1faad1bc8a936869cd1d8f99`.
The genuine open had `valid=false`, `mismatch_valid=true`, `lvs_done=true`,
`not_checked_reported=false`, `explicit_mismatch=true`, and log SHA-256
`1377c52e5246b12f2b3c9a5b25b5e7aeab14961bb836390454f1c8619e976dde`.
The genuine PMOS short likewise had `complete=true`, `valid=false`,
`mismatch_valid=true`, `lvs_done=true`, `not_checked_reported=false`,
`explicit_mismatch=true`, `log_explicit_mismatch=true`, and preserved log
SHA-256
`750c256a7795b6ac5c74e971d677b44f0566d3d1e3a963a28ffe1ce614095dc8`.
Both open and short are completed, detected mismatches, not unchecked or
negative-success results.

A third clean export of the same exact revision ran the unchanged focused
assertion with:

```sh
PDK_ROOT=/opt/pdks DISPLAY=:99 PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH="$RUN/test/tree/packages/pijl-silicon/src:$RUN/test/tree/src" \
uv run --no-project --with numpy --with scipy --with pytest python -m pytest \
  packages/pijl-silicon/tests/test_oracle.py -q --tb=short \
  -k 'Gf180ResolvedShortControl and real_magic_and_netgen'
```

Result: **1 failed, 89 deselected in 6.91 s**, exit 1.  The original
assertion still reports actual `1d8920e5...` versus expected `854c0b53...`
and stops before its own Magic/netgen calls.  The two direct comparisons are
additional independent physical evidence, not a claim that the focused test
passed.  The original RED and all fixtures are explicitly preserved.  No
owned oracle correction is justified by this experiment; this is an
intentional placement-lineage incompatibility with the old byte identity,
not repeated-run drift or an oracle failure.  No freeze, sign-off, skip,
stage, parity, score or RV32E claim follows.

## OQ-004 continuation — independent current-main GF180 NAND2 seed disposition

Independent clean-archive probe on exact main
`c18282ff49a70db5da284c2688aca2fd26ac8651`. No oracle, production,
design/reference, expectation, fixture or PDK file was modified. The archive
and all outputs were outside the source worktree, with
`PDK_ROOT=/opt/pdks`, `PYTHONDONTWRITEBYTECODE=1`, and the archived
`packages/pijl-silicon/src` on `PYTHONPATH`. The design was the archived
`packages/pijl-silicon/designs/nand2/v2/gf180mcu.json`, SHA-256
`d432e7cd28484faf3c1af416538c9d7189ebe0b22c003a32ce424e024287b23a`.

For each seed, the commands, run from the archive root, were:

```sh
uv run --no-project --with numpy python -m pijl_silicon.cli place \
  packages/pijl-silicon/designs/nand2/v2/gf180mcu.json --pdk gf180mcu \
  --seed SEED --def OUT/placed.def --json OUT/placed.json
uv run --no-project --with numpy python -m pijl_silicon.cli route \
  OUT/placed.def --pdk gf180mcu --seed SEED --def OUT/routed.def \
  --gds OUT/routed.gds --json OUT/routed.json
```

Seed 0 placed successfully but route returned 1 before producing GDS:

```text
pijl silicon: route: net __port/nand2/2/0 cannot reach
('nand2/4', 'A2') without crossing LEF OBS, another pin, or a prior net
```

This is a route reachability failure, not an oracle comparison. Seed 23 placed
and routed successfully: 3 routed nets, 0 unrouted, 4 vias, 43770 DBU
wirelength. Its `routed.def`, `routed.gds` and `routed.json` SHA-256 values
were respectively
`6f38eced44c22b4fcd460bf43386d2f7466dd7bdb7bf49e4241b18cadda369de`,
`f1681cce53b125f54dbcb74810c815d32cba42982f31634f4821f4be65fe8b8e`
and
`a6dfa12a92ee2ebe231aff361b949f50e866e92c7419ba24524a60966d2c54a3`.

For a fully resolved independent reference, a temporary file outside the
source archive contained this wrapper followed by the verbatim installed
`.SUBCKT gf180mcu_fd_sc_mcu7t5v0__nand2_1` through `.ENDS` from
`gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0/spice/gf180mcu_fd_sc_mcu7t5v0.spice`:

```spice
.SUBCKT nand2 A1 A2 ZN VDD VSS VNW VPW
X0 A1 A2 ZN VDD VNW VPW VSS gf180mcu_fd_sc_mcu7t5v0__nand2_1
.ENDS nand2
```

The temporary reference SHA-256 was
`d5e4a90dc5eb1ad8bbe542cd5bd93c08b31f80ea6a278f5d1a7c004f7eed1a70`;
its unresolved-subcircuit and missing-port diagnostics were both empty. The
unchanged oracle command was:

```sh
uv run --no-project python packages/pijl-silicon/oracle/layout_verification.py \
  gf180mcu --cell nand2 --gds OUT/routed.gds --reference OUT/reference.spice \
  --evidence-dir OUT/evidence-spice --json OUT/oracle-spice.json
```

It returned 1: `valid=false`, `drc_clean=false`, `lvs_match=false`, and
`negative_control_detected=false`. Magic returned 0 but reported exactly two
`Metal1 minimum area < 0.1444um^2 (M1.3)` violations, at nanometre boxes
approximately `[-190, 8830, -130, 9090]` and
`[-190, 9390, -130, 9650]`. Independent inspection of the emitted top-level
GDS boundaries found an A and a B Metal1 via pad, each nominally
`0.38 x 0.26 um` at `x=-0.19..0.19 um`, extending beyond the top-cell die edge
at `x=0`; Magic retains only the approximately `0.06 x 0.13 um` fragments in
those two marker boxes. The original geometry and DRC result remain RED; no
fill, clipping, enlarged pin, or DRC waiver was introduced.

The same GDS was extracted with unchanged Magic. Netgen's positive comparison
reported `Circuits match uniquely`, `Netlists match uniquely`, and
`Cell pin lists are equivalent` for both the leaf and wrapper; comparison log
SHA-256 was
`f0f559298ca5388bce98158943f69b543cc74a60cd6ca911bcbb80391081c1e8`.
It still reported wrapper pin-name mismatches `ZN|y`, `A1|a`, and `A2|b`.
The physical GDS has only one NAND2 instance, so the extracted top wrapper is
`X... VDD VSS y a b VNW VPW ...`; the generic top names are not converted to
the installed GF180 primitive's `A1/A2/ZN` spellings. This is positive
connectivity evidence only, not a clean LVS result.

The unchanged removed-device control removed the wrapper's only `X0`, not a
leaf transistor. Netgen consequently reported an empty reference wrapper and
`Not checked`; `negative_control_detected=false` is correct and that control
must not be counted as a completed detected negative. In the first invocation
the byte-identical temporary reference was named `nand2.reference.cdl`; this
Debian netgen-lvs rejected that suffix with `ReadNetlist: don't know type of
file`. Renaming only the temporary copy to `nand2_reference.spice` produced
the comparison above. No installed file or oracle predicate was changed to do
so, and no fixture or frozen status is implied. OQ-017 and all pre-existing
REDs are unchanged.


## OQ-004 continuation — seed23 clipping/interface controls isolate owners (oracle/5681)

Independent bounded controls on exact main
`8e90878a69e7dd6abbe17e1ad16d48828c92d911`, with no production, route,
design, fixture, expectation, oracle or PDK edits. Repeating the preceding
place/route commands in a temporary directory with `PDK_ROOT=/opt/pdks`
reproduced seed-23 hashes exactly: GDS
`f1681cce53b125f54dbcb74810c815d32cba42982f31634f4821f4be65fe8b8e`,
routed DEF `6f38eced44c22b4fcd460bf43386d2f7466dd7bdb7bf49e4241b18cadda369de`,
routed JSON `a6dfa12a92ee2ebe231aff361b949f50e866e92c7419ba24524a60966d2c54a3`.
The unchanged fully resolved reference had SHA-256
`d5e4a90dc5eb1ad8bbe542cd5bd93c08b31f80ea6a278f5d1a7c004f7eed1a70`;
its primitive was the verbatim installed `.SUBCKT ...nand2_1` through
`.ENDS`. The unchanged `layout_verification.py` result remains RED:
`valid=false`, `drc_clean=false`, `lvs_match=false`,
`negative_control_detected=false`.

The routed JSON has boundary vias at DEF `(0,17920)` and `(0,19040)` on
nets `__port/nand2/1/0` and `__port/nand2/2/0`. Independent raw-GDS record
inspection, before any Magic invocation, finds full GDS layer 34/datatype 0
Metal1 via-pad rectangles (database coordinates):

```text
[(-190,8830),(190,8830),(190,9090),(-190,9090),(-190,8830)]
[(-190,9390),(190,9390),(190,9650),(-190,9650),(-190,9390)]
```

Thus x<0 geometry is emitted route/GDS-writer geometry, not introduced by
Magic or fabricated by the DRC parser. Each full pad is 0.38 x 0.26 =
0.0988 um^2, already below the M1.3 threshold 0.1444 um^2; the outside
portion is 0.06 x 0.26 = 0.0156 um^2 and the inside complement is 0.32 x
0.26 = 0.0832 um^2. Magic reports the outside portions at internal boxes
`[-38,1766,-26,1818]` and `[-38,1878,-26,1930]`, corresponding to the two
previously recorded nm boxes. The die edge is DEF x=0. GDS import splits/clips at that boundary and
the retained outside fragment has exactly the marker coordinates; the raw
GDS writer itself did not pre-clip either rectangle.

A minimal independent geometry control painted one rectangle at a time with
`units internal` and unchanged Magic `drc(fast)`; no route or GDS file was
used. The first pad's full box `[-38,1766,38,1818]` produced one M1.3 error
on that full box. Its outside fragment `[-38,1766,-26,1818]` independently
produced one M1.3 error on exactly the original outside marker, and its
inside complement `[-26,1766,38,1818]` also produced one M1.3 error. Raw log
SHA-256 values were respectively
`bc45a31af1a9282559f8095f4ecea9d82db15bf0ac7d229144a54892f0b56d06`,
`f0dfdc0df5a4d4c433220db4b4304660033c303503b8b544bfeb25ac0da8d5bd`,
and `4814eb96c36aab86c8d93e464013b9573923cc6843871a659ade1c70b05ff889`.
**Owner/action for route/62c0:** fix boundary pin/via placement and ensure
the emitted Metal1 pad has legal area without crossing x=0; do not clip,
filter, or waive the current RED. GDS clipping only changes the visible
fragment, not the underlying invalid full pad.

For the pin mismatch, the extracted top wrapper is
`Xgf180mcu_fd_sc_mcu7t5v0__nand2_1_0 VDD VSS y a b VNW VPW ...`.
A temporary reference kept the installed primitive byte-verbatim and only
declared the actual generic top interface `.SUBCKT nand2 a b y VDD VSS VNW
VPW`; its X0 still mapped a->A1, b->A2 and y->ZN. Re-running unchanged
`layout_verification.py --no-negative-control` on the identical GDS then
gave `lvs_match=true`, `pin_mismatch_reported=false`, both unique-match
markers, and no `Not checked`; `drc_clean=false` and `valid=false` remain.
The generic-wrapper reference SHA-256 was
`f4eb52b839324cb0d992044a1544179fe8a54038e14f492bc9ab8bfcd7bd3c6c`;
positive comparison-log SHA-256 was
`6078d85f734026fd52f59884d5a946322029492e8adc35b982404230d92d402c`.
Therefore ZN/y, A1/a and A2/b are wrapper interface-name mismatches, not
physical connectivity errors. **Owner/action for route/62c0:** emit the
physical primitive interface or otherwise provide an explicit correct
physical wrapper mapping; keep logical DEF names and the original oracle
expectations unchanged, and do not normalize the existing mismatch.

Finally, `_open_one_device(reference, nand2)` removed line 2, the wrapper's
only `X0 ... gf180...nand2_1`, leaving zero reference devices while the leaf
still had four devices on both sides. Netgen then reported `Circuit nand2
contains no devices` and `Not checked`; the empty wrapper aborts the
comparison, so this is inconclusive rather than detected. As an independent
valid negative, the unchanged `remove_one_device` was instead called on the
verbatim installed primitive cell name and removed only line 5:
`X_i_1 net_0 A2 VSS VPW nfet_05v0 W=8.2e-07 L=6e-07`. The direct unchanged
netgen helper returned `mismatch_valid=true`, `not_checked_reported=false`,
`Result: Netlists do not match.`, 3 versus 4 devices and 7 versus 8 nets;
control SHA-256 was
`e848ed4678b4191b86449afdc8a4e807bc0655756f3035bdde19aaa0a22b5ef6`,
comparison-log SHA-256
`338db6be2a92b5cc27d11d19b26988f54f532b24f46654bad9fa40f3ad94697c`.
**Owner/action for the next oracle-role worker:** when adding a valid
hierarchical negative control, remove a leaf transistor explicitly (and
require `mismatch_valid`); never count wrapper-X0 removal or `Not checked`
as detection. No oracle predicate was changed in this bounded diagnosis.

## OQ-018 — GF180 `inv_1` whole-layout Magic lumped RC execution evidence

This is independent Stage-4 execution evidence on main `efe0177fcd`, not a
pijl-silicon comparison, tolerance claim, frozen fixture, or stage sign-off.
BRIEF §6 Stage 4 requires Magic device/net agreement **and** wire parasitics
within a stated tolerance. The new `oracle/magic_cell_rc.py` only runs Magic
and retains/decomposes its raw output; it deliberately does not turn missing
execution into a pass or fit an implementation to these values.

Reproduce the primary pinned GF180 run (external files only):

```sh
PDK_ROOT=/opt/pdks python3 packages/pijl-silicon/oracle/magic_cell_rc.py \
  --family gf180mcu --pdk-root /opt/pdks \
  --evidence-dir /tmp/gf180-inv1-rc --output /tmp/gf180-inv1-rc.json
# Separate control, not an alternative expectation:
PDK_ROOT=/opt/pdks python3 packages/pijl-silicon/oracle/magic_cell_rc.py \
  --family gf180mcu --pdk-root /opt/pdks --no-coupling \
  --evidence-dir /tmp/gf180-inv1-rc-nocouple \
  --output /tmp/gf180-inv1-rc-nocouple.json
```

The script uses the pinned Ciel hash
`354ca965b3ea7bc881dc849e27f00d1e1d7a2376`, variant `gf180mcuA`, and top cell
`gf180mcu_fd_sc_mcu7t5v0__inv_1`. The installed Magic rcfile requires its
`PDK_ROOT` to be the variant parent
`/opt/pdks/ciel/gf180mcu/versions/354ca965b3ea7bc881dc849e27f00d1e1d7a2376`;
the script records and sets that child-process override while the invocation
uses the requested `/opt/pdks` installation root. Everything under `/opt/pdks`
remains read-only and unchanged. Magic is **8.3.715**, executable
`/usr/local/bin/magic`.

Exact Magic argv is `/usr/local/bin/magic -dnull -noconsole -rcfile
/opt/pdks/ciel/gf180mcu/versions/354ca965b3ea7bc881dc849e27f00d1e1d7a2376/gf180mcuA/libs.tech/magic/gf180mcuA.magicrc`.
The retained stdin script executes `extract path .`, `gds read` on the
installed `gf180mcu_fd_sc_mcu7t5v0.gds`, `load
gf180mcu_fd_sc_mcu7t5v0__inv_1`, explicit technology/cell markers, `extract do
local`, `extract do aliases`, `extract do coupling` (or `extract no coupling`
for the control), `extract do lumped`, `extract all`, `ext2spice lvs`,
`ext2spice cthresh 0`, `ext2spice rthresh 0`, and `ext2spice -o magic.spice`.
The complete literal script and command are in the JSON report.

Input SHA-256 values: GDS
`9555f53bed9df27fb284784c219b5f3af9aef12a3f769971bc73b40cfd76a06d`,
magicrc `822d5c08860117856f23fe663e95f349401d92337ac370b0ee5f460a868269ef`,
Magic tech `17a61a4763e8051f2c4f92d39ec553a8c8b7045310cc68a8f1d2d0dd966f8ce8`,
and extraction tech
`f71fb50efe166038df9d4247746f88acab8d86e5a958e0ebb9e5214812ee41a2`.
Two primary invocations returned 0 with all technology/cell/extraction/SPICE
markers and byte-identical raw artifacts: `.ext`
`17c9300fdadcda723d589431735544bbd223e21f5d786ed875a47edf7aae4e5d`, SPICE
`eef4b0e0e2e9800caaea3eb35012bf13e9c4f64c88dd63d788ef64ec2561419f`, and log
`77869a786bbc5ebf2bf58613fb17671c5a40df51bd169ce6822e52d806333fba`.

The primary `.ext` has `scale 1000 1 0.5`. Per `ext(5)`, raw node R is
milliohms multiplied by the first scale value, hence the following ohms;
node/coupling C is attofarads multiplied by the second value. Magic exposes
one lumped R and substrate C per node, plus pairwise coupling C—not a
resistor network:

| node | kind | lumped R (ohm) | substrate C (aF) | coupling C to other nodes (aF) |
|---|---|---:|---:|---|
| `VSS` | node | 12 | 231.663 | `VNW` 11.5029; `I` 53.0574; `VDD` 21.2252; `ZN` 74.9821 |
| `ZN` | node | 32 | 104.718 | `VNW` 32.4618; `I` 165.519; `VSS` 74.9821; `VDD` 91.8285 |
| `VDD` | node | 20 | 169.312 | `VNW` 91.2756; `I` 48.9158; `VSS` 21.2252; `ZN` 91.8285 |
| `I` | node | 51 | 230.799 | `VNW` 137.811; `VSS` 53.0574; `VDD` 48.9158; `ZN` 165.519 |
| `VNW` | node | 1197 | 963.48 | `I` 137.811; `VSS` 11.5029; `VDD` 91.2756; `ZN` 32.4618 |
| `VPW` | substrate | 0 | 0 | none |

There are ten `cap` records and no `resist` records. The SPICE has fifteen C
records (each coupling plus each node-ground value, including the zero-C
substrate) and **zero R records**. Magic's command reference explicitly says
lumped node R is a coarse equal-delay R*C approximation, is not full RC
extraction, and has no meaning in SPICE; these R values therefore must not be
presented as `ext2spice` wire resistors. `incident_capacitance_sum_aF` in JSON
is only arithmetic bookkeeping, not an equivalent grounded C or delay model.
`ext(5)` also documents that node C normally excludes transistor-gate C.
These are not total device-plus-wire pin capacitances.

The separate no-coupling run also returned 0. Its `.ext` SHA-256 is
`d113f8e471403b46f0bb33bd0af411f070f0e9fde322b58d759d732c7ce86d6f`; SPICE is
`ff538e3ec45cbbd77864787ff9fb1a678b08c1e098118aa163f50a3ed3f7d27d`. It has no
coupling records; node-ground C becomes `VSS=341.196`, `ZN=282.87`,
`VDD=361.147`, `I=444.348`, `VNW=963.48`, `VPW=0` aF, while lumped R remains
`12,32,20,51,1197,0` ohm respectively. Thus enabling/disabling coupling changes
the node-ground totals as well as adding coupling records. Do not subtract the
two modes and call that a fitted or physically equivalent per-net model.
Magic did not expose a per-geometric-segment attribution of these lumped R
values in this flow; resistance-class area/perimeter raw fields and source
records remain in the JSON for diagnosis. Full distributed RC (`extresist`) is
outside this bounded slice and is not claimed.

Focused parser/negative-execution control and the real GF180 run:
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 uv run --no-project --with numpy
--with pytest python -m pytest -q -p no:cacheprovider
packages/pijl-silicon/tests/test_oracle.py -k magic_cell_rc` => **2 passed, 91
deselected**. No OQ-017 content or any prior RED verdict was changed.

### OQ-018 continuation — sky130 and IHP reproducibility after GF180

After the GF180 runs above were reproducible, the same unmodified script was
run for sky130 `sky130_fd_sc_hd__inv_1` and IHP `sg13g2_inv_1`, twice per PDK.
Both primary and separate no-coupling controls returned 0 with all validity
markers. This is Magic execution/decomposition evidence only, not a simulator
run (hence no IHP ngspice OSDI involvement), netgen/LVS result, pijl
comparison, or tolerance result.

sky130 uses pinned Ciel hash `354ca965b3ea7bc881dc849e27f00d1e1d7a2376`,
variant `sky130A`, library `sky130_fd_sc_hd`. Input SHA-256: GDS
`c7a4b86999b812ed88709210d052b91e1842f1db577e54d0974eeface847550d`, magicrc
`8e9015078a91fa2a33b86f0983eb3e1f53d51655d8779adbdc3ec851d905590f`, tech
`bcae555a410e4a15c0eedecec1f1c9498137e6ec0a85384b39d3482e929aa0f3`, extract
tech `b276dcdf0e381434bd6a6bdf72027551f3cc7f6fc69a9d0f7d6dc44fda91fe99`.
Primary `.ext`/SPICE/log SHA-256 are
`1d2b5ee19d530c4d532226717cfd47c73ab9875602649222ef15657929038e8b`,
`6920facd30c24811ab00f4a8c41d592f5a21797940883b48bc9749b5d5f90898`,
`4f3e724f60cd7fd39c2512bcc4921c648391b42f4e3f8eb93a9ccdfc6e53765d`.
Scale is `1000 1 500000`. Lumped R (ohm), substrate C (aF): `A` 807,116.247;
`Y` 1164,83.6203; `VPWR` 927,180.665; `VGND` 444,216.548; `VPB`
1042,338.976; substrate `VNB` 0,0. Pairwise C (aF): `A-Y` 45.9032;
`A-VPWR` 43.3423; `A-VGND` 45.8626; `A-VPB` 39.2371; `Y-VPWR`
132.973; `Y-VGND` 103.497; `Y-VPB` 15.6915; `VPWR-VGND` 32.6799;
`VPWR-VPB` 60.2544; `VGND-VPB` 11.6038. There are six nodes, ten coupling
records, fifteen SPICE C records and no SPICE R records. Magic logged CIF
unit rescaling by 5 and one off-lambda-grid snap to 2/5; the warning remains
in the retained log and is not normalized away.

The sky130 no-coupling `.ext` is
`d7890fd9342c9f0ee2177f5cf9c8bb43ef93c9e6995ba12cd9d4fbd91ee497e8`; its
node-ground C (aF) is `A` 188.14, `Y` 210.276, `VPWR` 358.676, `VGND`
334.307, `VPB` 338.976, `VNB` 0. R is unchanged.

IHP uses pinned Ciel hash `e73adb4045731ddec21634146d536380057f6a26`, variant
`ihp-sg13g2`, library `sg13g2_stdcell`. Input SHA-256: GDS
`ab9f2802c78935d4463093c24860f9d3f244057a839179fb19fc0243a18cf3f4`, magicrc
`343ab697e44c477ebe6f6b1111a6eb75f264d1e9e50b739c92ef6267f629dde9`, tech
`0a0e1666da3fa38d7faefe340576102ddc558727a3f6f7f666e92f50a1dc568d`, extract
tech `67fabbbece2beb65baf3fc8e6eb8b55668f14d23b83decc60f49d06df8e1896c`.
Primary `.ext`/SPICE/log SHA-256 are
`c6826277cde67fcced50cb8ddc09476c5baa8d0559e4d1864fe5f791acea8d0d`,
`5ee9eea108db70e475a1b6e73815116274ad8372a8bbb711fb72069bb36bf17d`,
`004a6ec82d96cdbd5e40dee99fece3123301ba2fc21c5cbaf15147e2e6aafb81`.
Scale is `1000 1 0.5`. Lumped R (ohm), substrate C (aF): `A` 0,178.861;
`Y` 1,220.446; `VDD` 1,139.979; substrate `VSS` 1,0. Pairwise C (aF):
`A-Y` 74.4953; `A-VDD` 110.758; `Y-VDD` 180.107. Four nodes, three
coupling records, six SPICE C records and no SPICE R records. IHP Magic logs
its non-electrical layer list, tech scaling by 2, and CIF rescaling by 5;
these warnings are retained. No missing-technology failure was observed.

The IHP no-coupling `.ext` is
`86945f76e30d6fd5c733c8e8d5a0d3937523f674b88b2fbc5ba0cd0cf6648f3b`; its
node-ground C (aF) is `A` 238.507, `Y` 241.937, `VDD` 287.988, `VSS` 0.
R is unchanged.

Replace `gf180mcu` in the OQ-018 commands with `sky130` or `ihp-sg13g2` (cell
defaults to the corresponding `inv_1`) to reproduce. The focused command
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 uv run --no-project --with numpy
--with pytest python -m pytest -q -p no:cacheprovider
packages/pijl-silicon/tests/test_oracle.py::test_real_magic_gf180_inv1_whole_cell_rc
packages/pijl-silicon/tests/test_oracle.py::test_real_magic_inv1_whole_cell_rc_other_pdks
packages/pijl-silicon/tests/test_oracle.py::test_magic_cell_rc_parser_scales_and_rejects_missing_execution
packages/pijl-silicon/tests/test_oracle.py::test_magic_cell_rc_missing_execution_cannot_be_valid`
returned **5 passed in 6.47s**. Explicit node IDs avoid the existing suite's
global slow-test deselection; this covers all three real invocations, parser
scaling, and the no-stale-pass control.

## Evidence only (2026-12-17): GF180 Magic area/perimeter/overlap/sideoverlap semantics

This is a bounded, temporary, non-cell Manhattan probe requested after the
exposed-M1-sidewall work in `4ed8f0b9af`. It is **not** a fixture, expected
baseline, pijl comparison, parity claim, or sign-off. No PDK or existing input
was modified. The shapes below are DRC-unchecked extraction controls, not design
examples.

Environment: Magic 8.3 revision 715 (build 2026-12-16), gf180mcuA at pinned Ciel
version `354ca965b3ea7bc881dc849e27f00d1e1d7a2376`. The complete Tcl probe was
written only under `/tmp/gf180-magic-semantics-b130-final/probe.tcl`, SHA-256
`9aa6e5c860f1b68a04f47def4a00e4d58e3c9566f013e6a2c0c7c96e9bb952d0`.
For each of `run1` and `run2`, in a separate fresh directory, the exact command
was:

```sh
PDK_ROOT=/opt/pdks/ciel/gf180mcu/versions/354ca965b3ea7bc881dc849e27f00d1e1d7a2376 \
  /usr/local/bin/magic -dnull -noconsole \
  -rcfile /opt/pdks/ciel/gf180mcu/versions/354ca965b3ea7bc881dc849e27f00d1e1d7a2376/gf180mcuA/libs.tech/magic/gf180mcuA.magicrc \
  < probe.tcl > magic.log 2>&1
```

Both commands exited 0, reached `ORACLE_DONE`, and
`diff -ru --exclude=magic.log run1 run2` was empty. Both `magic.log` files also
had SHA-256 `f865891fdc1b62cc769baf4590bf4430a2781459329c96633e0fa0fc347039dc`.

The probe preamble was exactly:

```tcl
puts "ORACLE_TECH [tech name]"
extract path .
extract do local
extract do aliases
extract do lumped
extract do coupling
units lambda
```

Every coupled case then consisted only of `load NAME`, the listed `box values`
and `paint LAYER`, `label A FreeSans LAYER` (and/or B), and `extract all`; there
were no subcells, ports, devices, or additional paint. A and B are 1 x 0.6 um
rectangles unless stated otherwise. Coordinates are `(xlo ylo xhi yhi)` in um,
converted to the Tcl `box values` lambda coordinates by multiplication by 10.
The final four cells inserted `extract no coupling` before `load`; all other
settings were unchanged. The installed coefficients under investigation were
M1 `defaultareacap ... 138.70`, `defaultperimeter ... 1420.0`, and M1/M2
`defaultoverlap ... 94.41`, `defaultsideoverlap ... 2.29 -0.456`, plus the
installed `defaultsidewall` and `sidehalo` rules. The probe did not edit them.

The following are exact summaries of raw `.ext` `node` capacitance and `cap`
records (aF). `A-sub`, `B-sub` are the numeric field immediately after the node
name and resistance-class field; `A-B` is the exact third field of the raw
`cap "A" "B"` record. A dash means no A-B `cap` record. The raw area/perimeter
fields are included to make the unit and geometry controls explicit.

| cell / exact geometry | A-sub | B-sub | A-B | raw A area,perim | raw B area,perim |
|---|---:|---:|---:|---:|---:|
| `m1_1x1`: A M1 (0,0,1,1) | 87.33 | — | — | 10000,400 | — |
| `m1_2x023`: A M1 (0,0,2,0.23) | 92.5744 | — | — | 4600,446 | — |
| `m2_1x1`: B M2 (0,0,1,1) | — | 71.63 | — | — | 10000,400 |
| `m1m2_far`: A M1 (0,0,1,1), B M2 (20,20,21,21) | 87.33 | 71.63 | — | 10000,400 | 10000,400 |
| `m1m2_coincident`: A/B (0,0,1,1) | 87.33 | 67.876 | 14.7568 | 10000,400 | 10000,400 |
| `m1m2_inset`: A (0,0,1,1), B M2 (0.2,0.2,0.8,0.8) | 87.33 | 39.9472 | 9.71296 | 10000,400 | 3600,240 |
| `m1m2_touch`: A (0,0,1,1), B M2 (1,0.2,2,0.8) | 87.33 | 55.5872 | 8.34443 | 10000,400 | 6000,320 |
| `m1m2_gap005`: same but B x=1.05..2.05 | 87.33 | 55.5883 | 8.22081 | 10000,400 | 6000,320 |
| `m1m2_gap010`: same but B x=1.1..2.1 | 87.33 | 55.5895 | 8.08917 | 10000,400 | 6000,320 |
| `m1m2_gap020`: same but B x=1.2..2.2 | 87.33 | 55.5923 | 7.80527 | 10000,400 | 6000,320 |
| `m1m2_gap040`: same but B x=1.4..2.4 | 87.33 | 55.599 | 7.17897 | 10000,400 | 6000,320 |
| `m1m2_overlap_narrow`: A (0,0,1,1), B M2 (0.9,0.2,1.9,0.8) | 87.33 | 55.3924 | 8.89383 | 10000,400 | 6000,320 |
| `m1m2_coincident_nocouple` | 87.33 | 71.63 | — | 10000,400 | 10000,400 |
| `m1m2_inset_nocouple` | 87.33 | 42.077 | — | 10000,400 | 3600,240 |
| `m1m2_touch_nocouple` | 87.33 | 56.5532 | — | 10000,400 | 6000,320 |
| `m1m2_gap020_nocouple` | 87.33 | 56.5532 | — | 10000,400 | 6000,320 |
| `m1_isolated_1x06`: A M1 (0,0,1,0.6) | 68.3988 | — | — | 6000,320 | — |
| `m1_gap005`: B M1 x=1.05..2.05 | 56.5101 | 56.5101 | 172.353 | 6000,320 | 6000,320 |
| `m1_gap010`: B M1 x=1.1..2.1 | 56.622 | 56.622 | 121.057 | 6000,320 | 6000,320 |
| `m1_gap020`: B M1 x=1.2..2.2 | 56.8454 | 56.8454 | 75.8866 | 6000,320 | 6000,320 |
| `m1_gap040`: B M1 x=1.4..2.4 | 57.2896 | 57.2896 | 43.4564 | 6000,320 | 6000,320 |
| `m1_gap100`: B M1 x=2..3 | 58.5759 | 58.5759 | 19.0427 | 6000,320 | 6000,320 |
| `m1_gap200`: B M1 x=3..4 | 60.4481 | 60.4481 | 9.83443 | 6000,320 | 6000,320 |
| `m1_gap300`: B M1 x=4..5 | 61.9076 | 61.9076 | 6.62894 | 6000,320 | 6000,320 |

`m1_touch` had touching same-layer A/B rectangles and Magic merged them into a
single raw node, as expected for identical-layer paint: `node "A" 0 112.796 ...`
with raw area/perimeter `12000 520`; there was no A-B capacitor. Every cell had
the ordinary raw `substrate "VSUBS" 0 0 -1073741817 -1073741817 space ...`
record. No resistance or device interpretation is made from the nonzero
resistance-class field on `m1_2x023`.

Observations, limited strictly to these runs:

* A far M2 control leaves the isolated M1 and M2 node records unchanged and has
  no coupling record. Coupling-enabled M1/M2 controls do create explicit A-B
  capacitors for overlap, touching sideoverlap, and finite gaps.
* Disabling coupling removes those A-B records, but it does **not** make the
  total geometry equivalent: M2 substrate C also changes in coincident, inset,
  touch, and gap cases. Thus overlap/sideoverlap cannot honestly be evaluated by
  looking only for an A-B record or by assuming no-coupling substrate C is the
  covered remainder.
* M1-M1 coupling is gap-dependent and also redistributes substrate C; it is not
  described by one constant exposed-edge value. The M1-M2 series likewise varies
  with gap. These raw observations do not isolate a single tech coefficient and
  must not be used to fit a pijl correction.
* An initial probe omitted `units lambda`; its `0 0 1000 1000` box was therefore
  100 x 100 um, not 1 x 1 um. That output was discarded as a dimension control,
  not normalized into the results above. All final coordinates use explicit
  lambda units and are reported above in um.

This evidence leaves extraction agreement unclaimed. In particular, it neither
validates nor invalidates pijl's current exposed-edge approximation, and it does
not establish distributed RC, shielding, well, overlap, or sideoverlap coverage.

## OQ-004 continuation — current-main routed logical-top label ownership (oracle/49a5)

On main `ef7f08b0f7b0c294ae8421b5759fd9700a2584a6`, with read-only
`PDK_ROOT=/opt/pdks`, I regenerated both artifacts without changing route,
extraction, PDK or design data:

```
PYTHONPATH=src uv run --no-project --with numpy python -m pijl_silicon.cli \
  place designs/inverter/v2/gf180mcu.json --pdk gf180mcu --seed 0 \
  --def <work>/inv.def --json <work>/inv_place.json
PYTHONPATH=src uv run --no-project --with numpy python -m pijl_silicon.cli \
  route <work>/inv.def --pdk gf180mcu --seed 0 --def <work>/inv_r.def \
  --json <work>/inv_route.json --gds <work>/inv.gds
```

The same commands with `designs/nand2/v2/gf180mcu.json` and seed 23 produced
the second artifact.  The resulting hashes are:

| artifact | SHA-256 |
| --- | --- |
| inverter routed GDS | `33a8dde89bb0e2e396c33c50ca66c1cd185f773d5b2edeb02b2d6aafd50c4a73` |
| inverter routed DEF | `3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807` |
| NAND2 routed GDS | `9d14e0089c871f2c24fcfb949e3af9e2daeb2caed607effaa42179ec8fb69ab5` |
| NAND2 routed DEF | `3efde0c31f2dfc6458218bb16f16b98858a1a1a3155fde0d47d710111194f09b` |

I then ran the independent oracle, unmodified:

```
PDK_ROOT=/opt/pdks python3 oracle/routed_lvs.py inverter --gds <work>/inv.gds \
  --evidence-dir <work>/inv_evidence --json <work>/inv_report.json
PDK_ROOT=/opt/pdks python3 oracle/routed_lvs.py nand2 --gds <work>/nand.gds \
  --evidence-dir <work>/nand_evidence --json <work>/nand_report.json
```

Both commands returned 1 and `valid=false`; this is RED compatibility
evidence, not an LVS sign-off.  In both cases Magic DRC was clean, the strict
transistor-child comparison matched uniquely, and the removed-child control
completed with `valid=false`, `mismatch_valid=true` and
`not_checked_reported=false`.  The independent logical-top comparison also
reported unique circuit/netlist matches but strict `valid=false` because its
actual pin table contained these rows:

| design | reference pin | layout pin |
| --- | --- | --- |
| inverter | `y` | `ZN` |
| inverter | `a` | `I` |
| NAND2 | `y` | `ZN` |
| NAND2 | `a` | `A1` |
| NAND2 | `b` | `A2` |

The exact generated DEF pins remain logical `a`, `b`, `y`, with DEF net
connections to child pins `I`/`ZN` or `A1`/`A2`/`ZN`.  Magic's extracted
inverter top is:

```
.subckt inverter I ZN VDD VSS VNW VPW
Xgf180mcu_fd_sc_mcu7t5v0__inv_1_0 VSS ZN I VDD VNW VPW gf180mcu_fd_sc_mcu7t5v0__inv_1
.ends
```

The extracted NAND2 top likewise starts `.subckt nand2 A1 A2 ZN VDD VSS VNW
VPW`.  `src/pijl_silicon/route/gds.py::physical_port_names` explicitly maps
GF180 logical `a`/`b`/`y` to `A1`/`A2`/`ZN` (or `I`/`ZN`), and
`write_routed_gds` emits those translated names as the top GDS TEXT.  This is
therefore upstream route/GDS wrapper-label behavior, not oracle-owned netlist
normalization or an incorrect independent reference.  The oracle must retain
the logical wrapper's names and the strict pin-table mismatch.  The precise
route-side fix is to emit top-level signal TEXT using the logical DEF pin
names while retaining child instance pin names inside the placed cell; this
requires route ownership and review, not a verifier alias.

The independent short-control test's original hash assertion was left intact
and rerun with:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy \
  --with pytest python -m pytest tests/test_oracle.py -q \
  -k real_magic_and_netgen_detect_short_not_just_not_checked
```

It returned 1 before executing Magic: actual current GDS SHA-256 is
`33a8dde89bb0e2e396c33c50ca66c1cd185f773d5b2edeb02b2d6aafd50c4a73`, versus
the preserved historical expectation
`854c0b53fdd6492410cb981efb9b7493b84726c183c98c1693d9e51a8e51be27`.
The expected hash was not updated.  In separate diagnostic execution only
(not by changing that assertion), the unchanged control modules were invoked
on the current GDS.  Magic DRC was clean and the removed-child negative was
complete, but the positive comparison was RED for exactly the same `a/I` and
`y/ZN` pin rows.  The injected-short comparison was complete:
`valid=false`, `mismatch_valid=true`, `explicit_mismatch=true`,
`not_checked_reported=false`, `lvs_done=true`, comparison-log SHA-256
`d68b6ac98c4554c3ca83e2d84e9e689c65dc3273e0d3e7bd6ef7301e5081db96`.
This separates the stale artifact-identity gate and positive pin RED from
negative-control operation; it does not make the focused test pass.

Separately, oracle commit `f7b2b71e39` preserves the empty edited-circuit
negative-control guard for a sole wrapper child or sole transistor while
allowing a nonempty multi-device edit to reach netgen.  A valid two-device
mock now exercises the DRC-failure summary, and a new sole-transistor mock
asserts `not_attempted=true`, `negative_control_detected=false` and overall
`valid=false`.  Focused controls were **4 passed, 99 deselected**; the full
non-slow oracle file was **78 passed, 25 deselected in 2.82 s** with
`PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with
pytest python -m pytest tests/test_oracle.py -q -m 'not slow'`.  No OQ-017
comparison, tolerance, authorized-skip note or proctor gate was changed.

## New extracted-path GF180 inverter probe — executable, comparison RED (oracle/b62c)

This entry is evidence-only disposition of the killed oracle/591e salvage
`ebb73d2e5f`; it is not OQ-017 diagnosis, an authorized new skip, a fixture
freeze, or a stage/parity/RV32E/PROCTOR claim. The official OQ-017 comparison,
its RED 0/4 result, tolerances, decks and existing skip list are unchanged.
The recovered file was absent from main and initially could not import
(`sta_ngspice` has no `_errors`). Its RC adapter also assumed integer node IDs
and reversed the output RC terminals relative to the actual exporter.

The bounded correction adds a local comparator implementing the unchanged
OQ-017 numerical criterion (`max(5 ps, 10% * abs(reference))`), maps the
actual exported `terminals` name-to-node-ID values, and wires the output from
cell `inverter/3/ZN` to port `PIN/y`. No reference value, tolerance, model,
PDK, route, STA or extraction code was changed. The deck contains the GDS
extracted transistor subcircuit plus the same exported RC graph passed to
STA; this is a distinct probe, not the official cell-arc OQ-017 result.

From `packages/pijl-silicon`, with a fresh work directory:

```sh
WORK="$XDG_CACHE_HOME/extracted-inverter"; rm -rf "$WORK"; mkdir -p "$WORK"
PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy \
  python oracle/extracted_sta_ngspice.py run "$WORK" --json "$WORK/reference.json"
# RC 0; real /usr/bin/ngspice RC 0, 10020 waveform samples
PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy \
  python oracle/extracted_sta_ngspice.py evidence "$WORK" --json "$WORK/comparison.json"
# RC 1 because comparison remains RED; it regenerates the same reference and
# candidate, writes all evidence, and does not silently accept mismatches.
```

The final `comparison.json` has `candidate_valid=true`, `oracle_valid=true`,
all ten metrics present, and `agree=false`. Exact RED metrics:

* fall output slew: STA 83.579738207337746 ps vs ngspice
  36.64789295670502 ps, tolerance 5 ps.
* rise output slew: STA 201.26167570472309 ps vs ngspice
  88.196042759712032 ps, tolerance 8.819604275971204 ps.

The other eight metrics pass the stated numerical criterion. Fall path/cell
delays are 128.38119735470505/128.37862396877372 ps candidate versus
132.73318615724796/132.72683948226486 ps reference. Rise path/cell delays
are 284.9325710684701/284.92999768253884 ps versus
270.6307663818006/270.62437031848136 ps. No diagnosis or expectation tuning
was performed from this single probe.

Evidence SHA-256 values from that completed run:
`comparison.json=c336fd7b0920da8807f26cf5ee0baaf8f1392c99e1cd6b5ad5fbb856f6812872`,
`reference.cir=8c1e291358245d55ff99ccd65536f4c135aad7895f9891518ab7eef2bc993a9d`,
`extracted.spice=1beeb9b18111ccc5ee76b25c399803b8d1720da0e967a4cce6e4857a26be03fc`,
`rc.json=cf93eefd9c5aafbff36d9fc7b00e3e74f19bd290ff04208f36296451e1181b21`,
`wave.dat=1a6ba7c558cd8f5b1b0d152d03cce46e6d0fbcd81f8adb39e2086d7c9ac4332d`.
Generated artifacts stay outside the repository and are not frozen fixtures.

Synthetic tests cover named terminal mapping, reversed/invalid RC rejection,
and preservation of RED slew at unchanged tolerance:

```sh
PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_oracle.py -q -k 'extracted_adapter or extracted_comparator'
# RC 0: 3 passed, 102 deselected in 0.25s.
```

An additional inherited-tree non-slow run was **not clean**:
`79 passed, 1 failed, 25 deselected in 2.82s`. The isolated pre-existing
failure is
`ArbitraryLayoutOracleTests::test_overall_valid_failure_names_drc_despite_lvs_and_negative_success`:
its synthetic one-transistor reference now produces `selection_valid=false`,
hence `negative_control_detected=false`. Neither this correction nor the new
probe touches `layout_verification.py` or that test. This failure is recorded
rather than normalized away; no broad repair was attempted in this bounded
assignment.

## Bounded oracle disposition on main 80a73445e7 (oracle/110f, 2026-12-17)

This is evidence-only, not OQ-017 diagnosis (the 2026-12-16 proctor directive
forbids further OQ-017 diagnosis), not a new skip, and not a tolerance,
expectation, fixture, stage, parity, RV32E or sign-off change. The official
OQ-017 comparison and its authorized skip remain unchanged and RED.

### Inherited non-slow test_oracle failure

On exact main 80a73445e7 with
`PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest python -m pytest tests/test_oracle.py -q -m 'not slow' --tb=long`
the inherited result is **81 passed, 25 deselected in 2.11s**, not 79/1/25.
The old isolated failure
`ArbitraryLayoutOracleTests::test_overall_valid_failure_names_drc_despite_lvs_and_negative_success`
was caused by its single-device mock becoming an invalid removed-device
selection once empty-circuit controls were rejected. Commit `f7b2b71e3981`
already replaced that mock with a two-device variant and added the explicit
one-device regression
`test_overall_drc_failure_does_not_turn_a_one_device_open_into_a_match`.
The old failure is therefore fixed in main, not weakening or skipping a check;
the focused pre-existing test passes on 80a73445e7 (`1 passed, 105 deselected`).

### Extracted-path GF180 inverter probe (oracle/b62c RED)

Reproduced on exact main 80a73445e7 with
`PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy python oracle/extracted_sta_ngspice.py evidence "$WORK" --json "$WORK/comparison.json"`
(exit 1): `candidate_valid=true`, `oracle_valid=true`, `agree=false`, and only
the two unchanged output-slew metrics fail. Fall slew is STA 83.5797382073 ps
vs real ngspice 36.6478929567 ps (tolerance 5 ps); rise slew is STA
201.2616757047 ps vs ngspice 88.1960427597 ps (tolerance 8.8196042760 ps).
All eight other metrics, including both cell and path delays, pass.

One clear local comparator accounting bug was corrected without changing any
metric, tolerance, deck, or RED result: candidate `output_rc_delay_s` was
`port_arrival - cell_delay`, which silently double-counted the `a -> inverter/3.I`
input RC delay (2.5733859313 fs). It now subtracts
`report["pins"]["inverter/3.I"][transition]["arrival_s"]` as well, matching
the reference protocol's `path - cell - input_rc` definition. On the real run
the corrected candidate output-RC delay is approximately 0 fs
(7.37e-27) versus 4.8147 fs fall / 4.8162 fs rise reference; the 10-metric RED
set and both slew failures are unchanged. The focused synthetic comparator
control's internally inconsistent arrival (112 ps now equals 10 + 100 + 2 ps)
was aligned and additionally asserts the corrected output-RC metric.

Deck/ordering audit evidence: the generated deck instantiates
`.subckt inverter VSS VDD ZN I VNW VPW` through `XDUT vss vdd zn i vnw vpw`,
has all four supply sources, includes both exported RC graphs once each, and
uses the emitted subcircuit's exact pin names. The exported `rc.json` terminals
map `PIN/a`/`inverter/3/I` and `PIN/y`/`inverter/3/ZN` to distinct nodes;
`sta.json` uses those same named terminals, so there is no netlist-order,
supply-name, slew-derate (single 0.5) or load-wiring defect visible.
A scratch-only zero-wire control that removed every exported `R_`/`C_` card
from `reference.cir` (leaving DUT, PWL ramp, CLOAD and device extraction
unchanged) yielded the same real ngspice cell delays and output slews to
within the stated figures (fall cell delay 132.726839 ps, rise 270.624370 ps;
fall slew 36.647893 ps, rise 88.196043 ps). The mismatch is therefore not
caused by the exported RC wiring; it lies in the device/junction models and
Liberty transition tables, which are outside oracle-owned files and remain
unchanged RED per the OQ-017 directive. No official deck/reference,
tolerance, OQ-017 skip, PDK, extraction, STA, route, fixture or score material
was modified.

Commands after the local comparator correction:
`PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest python -m pytest tests/test_oracle.py -q -k 'extracted_adapter or extracted_comparator'`
= 3 passed, 103 deselected. The real `evidence` command still exits 1 with the
same two `output_slew_s` errors. All generated artifacts are scratch-only
under `$XDG_CACHE_HOME`, not committed and not frozen.

## OQ-004 continuation — explicit post-compare netgen aliases (oracle/ca06)

Main `49361d9925` preserved strict GF180 wrapper pin mismatches and only
independently analyzed DEF/LEF bindings.  Netgen 1.5.133 experiments established
that ordered `equate classes` declarations made *before* `lvs` are discarded by
`compare` when it initializes node classes.  They are not valid alias evidence:
good, swapped and duplicated ordered lists all printed `Circuits match uniquely`.
The supported native sequence for these populated wrappers is ordinary `lvs`,
then exact `equate nodes "-circuit1 <cell>" <layout-pin> "-circuit2 <cell>"
<reference-pin>` for each independently proven DEF/LEF binding, then
`verify equivalent`.  No netlist, physical label, setup file or PDK is modified.

The new `oracle/routed_alias_netgen.py` requires every equate status to be `1`,
a completed verification result (`0` or `1`, never a Tcl/netgen diagnostic), and
result `1` for a positive alias comparison.  The original strict `lvs_match`
and CLI exit remain RED.  A removed-child alias control is required to complete
verification with result `0`; equate failures are not themselves accepted as
fault detection because netgen may return `Unable to equate` after a bad initial
comparison.  Installed-netgen unit controls show exact aliases pass, swapped
aliases mismatch, an unknown layout pin fails, and an empty reference has
incomplete verification and fails closed.

Reproduction on current-main regenerated GF180 inverter seed 0 and NAND2 seed
23 (same source GDS SHA256 values as OQ-004 prior evidence):

```
PDK_ROOT=/opt/pdks python3 oracle/routed_lvs.py inverter \
  --gds $W/inv.gds --routed-def $W/inv_r.def \
  --evidence-dir $W/inv_new_evidence --json $W/inv_new_report.json
PDK_ROOT=/opt/pdks python3 oracle/routed_lvs.py nand2 \
  --gds $W/nand.gds --routed-def $W/nand_r.def \
  --evidence-dir $W/nand_new_evidence --json $W/nand_new_report.json
```

Both returned 1.  In both reports `child_lvs_match=true`, original strict
`lvs_match=false`, the original physical pin mismatch rows remain, and explicit
`logical_connectivity_match=true`.  Positive inverter equates were `[1,1]`,
NAND2 `[1,1,1]`; both final verifications were `1`.  Removed-device positive
strict controls stayed RED, and removed-device alias verifications were `0`.
`valid=false` remains because this is explicit connectivity evidence, not a
renamed/normalized strict pin-table LVS pass.  Non-slow `tests/test_oracle.py`
reproduced 87 passed, 25 deselected.  This is comparison evidence only, not LVS
sign-off, stage, parity, freeze or PROCTOR approval.

## OQ-004 continuation — negative controls after destructive netgen flattening (oracle/a41d)

On the exact integrated oracle tip `9f754584a78e29b9bab0570d634a1fc5ec0fb03f`
(main publication `d08030346e3cd4845959c4865b3d0824188a1746`), independent
regeneration from current-main sources reproduced the established artifacts:
inverter seed 0 GDS `33a8dde89bb0e2e396c33c50ca66c1cd185f773d5b2edeb02b2d6aafd50c4a73`,
DEF `3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807`;
NAND2 seed 23 GDS `9d14e0089c871f2c24fcfb949e3af9e2daeb2caed607effaa42179ec8fb69ab5`,
DEF `3efde0c31f2dfc6458218bb16f16b98858a1a1a3155fde0d47d710111194f09b`.
The unmodified oracle was run with the same `place`, `route`, and `routed_lvs.py`
commands recorded in the preceding OQ-004 entries, plus `--routed-def`.  Both
commands returned 1.  DRC was clean and child LVS true; strict top LVS stayed
false with exactly inverter `y/ZN,a/I` and NAND2 `y/ZN,a/A1,b/A2` pin rows.

Native netgen 1.5.133 evidence isolates the new inverter result.  The positive
inverter comparison has two devices versus two and six nets versus six, unique
matches, successful `I/a` and `ZN/y` equates (`1 1`), and final verification
`1`.  Its edited reference removes `X_i_2 ZN I VSS VPW nfet_05v0` (the sole
NMOS), leaving one PMOS.  Native initial comparison then reports child and
wrapper device counts 2 versus 1 and net counts 6 versus 4, prints
`Flattening non-matched subcircuits`, and ends `Netlists do not match.`  After
that destructive comparison, both requested node equates print `Unable to
equate` and return `0 0`; final `verify equivalent` completes with `0`.
NAND2's edited reference instead removes `X_i_1 net_0 A2 VSS VPW nfet_05v0`,
leaving three devices.  Its initial comparison reports 4 versus 3 devices and
8 versus 7 nets and also flattens the non-matched child, but all three alias
equates still return `1 1 1`; final verification is `0`.  These are native
consequences of different residual topologies, not evidence of a routed-pin
connectivity defect.  Positive alias checks still require all equates and
verification `1`; a failed equate is never accepted as fault detection by
itself.

The source-faithful correction restores the predicate already documented in
the preceding OQ-004 entry: the ordinary strict removed-device mismatch must
independently be complete, and the alias-aware removed-device run must return
0 with completed final verification `0` and `valid=false`.  Negative-control
equate success is not required; it is not a sound cross-topology invariant.
New focused controls reject final verification `1`, incomplete verification,
nonzero netgen exit, and a positive `valid` field even when equates fail.
Focused `RoutedLvsControlTests or DefPinAliasTests or ExplicitNetgenAliasTests`
gave 12 passed, 105 deselected, 4 subtests passed; full owned non-slow
`tests/test_oracle.py` gave 92 passed, 25 deselected, 4 subtests passed.
Both real reruns after the correction returned 1 with unchanged strict pin
rows.  Both now have `logical_connectivity_match=true`, positive equates and
verification unchanged, ordinary strict negative controls detected, and
removed-device final verification `0`; inverter removed equates remain the
raw `0 0`.  No strict verdict, GDS/DEF bytes, label, PDK, fixture, tolerance,
OQ-017, skip, stage, parity, freeze or sign-off claim changed.

## OQ-004 continuation — NAND2 residual counts are injected-reference topology (oracle/7de5)

Bounded root-cause was rerun on current main
`14576416a914a3d8f538864802e8952a439ad27f`, after `f4178c8d10`.  The
unmodified place/route commands in the preceding OQ-004 entries regenerated
the exact NAND2 artifacts: GDS SHA-256
`9d14e0089c871f2c24fcfb949e3af9e2daeb2caed607effaa42179ec8fb69ab5`, routed
DEF SHA-256 `3efde0c31f2dfc6458218bb16f16b98858a1a1a3155fde0d47d710111194f09b`.
With `$W` containing those files, the native reproduction is:

```
PDK_ROOT=/opt/pdks python3 oracle/routed_lvs.py nand2 \
  --gds "$W/nand.gds" --routed-def "$W/nand_r.def" \
  --evidence-dir "$W/evidence" --json "$W/report.json"
cat "$W/evidence/logical_top_alias_netgen/initial_strict.out"
cat "$W/evidence/logical_top_removed_alias_netgen/initial_strict.out"
cat "$W/evidence/logical_top_removed_alias_netgen/netgen.log"
```

The oracle command returned 1.  DRC stayed clean and child LVS true; strict
top LVS stayed false with exactly `y/ZN`, `a/A1`, and `b/A2`.  Positive and
negative native logs are retained under the evidence paths above.  The
positive child comparison is 4 devices/8 nets versus 4/8 and uniquely
matches.  The positive wrapper is one child/7 nets on each side and uniquely
matches before its explicit pin-table mismatches.  Native positive aliases
`A1/a`, `A2/b`, and `ZN/y` all return 1; `verify equivalent` returns 1 and
`ORACLE_NODES` contains `{A1 a} {A2 b} {ZN y}` plus the four supply/well
classes.  This is separate connectivity evidence only, not a strict pass.

The residual 4-versus-3 devices and 8-versus-7 nets occur only in the
**deliberately edited negative reference**, not in the positive routed
layout.  `remove_one_device` deletes the installed-reference line
`X_i_1 net_0 A2 VSS VPW nfet_05v0 W=8.2e-07 L=6e-07`.  The edited child
therefore has two PMOS and one NMOS (three devices), while the extracted
child still has two PMOS and two NMOS (four).  Deletion also removes the only
remaining reference to `VSS`; netgen reports
`Cell gf180mcu_fd_sc_mcu7t5v0__nand2_1 disconnected node: VSS`.  It retains
`net_0` as a dangling source/drain node of `X_i_0`, so the edited child has
seven nets.  Thus 8 versus 7 is the native net count of that intentionally
incomplete reference (including its dangling `net_0`), not a missing net in
the routed GDS and not an alias-substitution artifact.

Netgen then prints `Flattening non-matched subcircuits` for both sides.  Its
completed strict child and wrapper comparisons both report `Netlists do not
match`; the ordinary negative-control predicates remain true.  In the
negative alias log all three explicit equates return `1 1 1`, but final
`verify equivalent` returns `0`.  Its native node classes include
`{{VPW /gf180mcu_fd_sc_mcu7t5v0__nand2_1_0/a_245_68# VSS} {VPW gf180mcu_fd_sc_mcu7t5v0__nand2_10/net_0}}`,
which directly exposes the differing internal/supply connectivity after the
injected deletion.  Successful equate calls cannot turn this damaged
reference into a match, and the predicate corrected by `f4178c8d10` still
requires the completed final mismatch plus the independent strict negative
controls.

The independent inverter seed-0 rerun also reproduced GDS SHA-256
`33a8dde89bb0e2e396c33c50ca66c1cd185f773d5b2edeb02b2d6aafd50c4a73`, DEF
SHA-256 `3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807`,
strict `y/ZN,a/I`, positive equates/verify `1 1`/`1`, and negative final
verify `0`.  Focused
`RoutedLvsControlTests or DefPinAliasTests or ExplicitNetgenAliasTests`
reproduced 12 passed, 105 deselected, 4 subtests passed.

Disposition: **no routed connectivity defect and no further oracle
correction are justified for this residual-count symptom**.  Owner handoff:
retain the existing route/GDS logical-top TEXT naming issue separately; do
not change route geometry, extraction, aliases, strict LVS, or negative
controls to address 4/3 and 8/7.  No route/DRC/PDK/fixture/tolerance,
OQ-017, skip, freeze, stage, parity, or sign-off claim changed.

## GF180 extracted-STA slew follow-up — Magic device cards and Liberty input-definition limit

Evidence-only continuation on exact main
`ce32ed5784b5f33e71acc07b570f83c0277dc311`.  This section makes no product,
oracle, extraction, tolerance, fixture, skip, OQ-017, stage/parity or sign-off
change.  The two `output_slew_s` comparisons remain RED.

A fresh run of the unchanged extracted-path oracle was made from
`packages/pijl-silicon` with

```
W=${XDG_CACHE_HOME:-/tmp}/oracle-dcf1-red
rm -rf "$W"; mkdir -p "$W"
PYTHONPATH=src PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy python oracle/extracted_sta_ngspice.py \
  evidence "$W" --json "$W/comparison.json" >"$W/run.stdout" 2>&1
```

The command exited 1.  Both `candidate_valid` and `oracle_valid` are true,
`agree` is false, and the only `errors` are the two established slew failures:

| transition | candidate slew (ps) | oracle slew (ps) | allowed absolute (ps) |
|---|---:|---:|---:|
| fall | 83.57973820733774 | 73.29578591341004 | 7.329578591341005 |
| rise | 201.2616757047231 | 176.39208551942406 | 17.639208551942408 |

The relative/absolute tolerance remains 0.1/5 ps.  Path delay remains inside
its check: fall candidate/reference are 128.38119735470505/132.73318615724796
ps and rise are 284.9325710684701/270.6307663818006 ps.  The generated
comparison JSON SHA256 is
`dba985f6836a7bf6af51fbdb9db2c611aa1c79b0affd4d5a47cceef10e8dbd57`.
The unchanged non-slow STA controls also pass:

```
PYTHONPATH=src PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_sta.py -m 'not slow' -q
# 22 passed, 48 deselected in 34.20s
```

### What the installed Magic inputs establish

The installed `gf180mcuA-extract.tech` explicitly declares the standard-cell
FET models as `device msubcircuit` entries with `a1=as p1=ps a2=ad p2=pd`.
Thus Magic's own extraction path is instructed to emit junction geometry.
An independent, temporary-output Magic run used no pijl extraction code and
no modified PDK file.  With `W=${XDG_CACHE_HOME:-/tmp}/oracle-dcf1-magic`,
`GF` set to the installed `gf180mcuA` variant directory, and
`CELL=gf180mcu_fd_sc_mcu7t5v0__inv_1`, a separate `$W/$MODE.tcl` was written
for each `MODE` in `mag`, `gds`, and `lvs`:

```
puts "DCF1_TECH [tech name]"
# mag/lvs: load {$GF/libs.ref/gf180mcu_fd_sc_mcu7t5v0/mag/$CELL.mag}
# gds:     gds read {$GF/libs.ref/gf180mcu_fd_sc_mcu7t5v0/gds/gf180mcu_fd_sc_mcu7t5v0.gds}
load gf180mcu_fd_sc_mcu7t5v0__inv_1
extract all
# lvs: ext2spice lvs
# mag/gds: ext2spice lvs off
ext2spice cthresh 0
ext2spice rthresh 0
ext2spice -o {$W/$MODE.spice}
quit -noprompt
```

Each was run in its temporary work directory using Magic 8.3 revision 715:

```
PDK_ROOT="$(dirname "$GF")" /usr/local/bin/magic -dnull -noconsole \
  -rcfile "$GF/libs.tech/magic/gf180mcuA.magicrc" <"$W/$MODE.tcl" \
  >"$W/$MODE.stdout" 2>&1
```

All three report `DCF1_TECH gf180mcuA` and `DCF1_DONE`.  The `.mag` and `lvs`
SPICE outputs have identical SHA256
`99107458ed9dae0019f197179afa1da991a4e06829ff5149773716858b6c889d`.
The GDS output differs in subcircuit port order but emits the same two device
cards and the same junction values:

```
X0 ZN I VSS VPW nfet_05v0 ad=0.3608p pd=2.52u as=0.3608p ps=2.52u w=0.82u l=0.6u
X1 ZN I VDD VNW pfet_05v0 ad=0.5368p pd=3.32u as=0.5368p ps=3.32u w=1.22u l=0.5u
```

Those values independently equal the current extracted-path deck's device
geometry (the net/instance names differ as expected).  Therefore omitting
those fields is not a faithful model of ordinary Magic PEX for this installed
cell.  Conversely, the installed `gf180mcu_fd_sc_mcu7t5v0.spice` contains
only W/L on its `inv_1` devices.  This confirms that two different installed
netlist views exist; it does **not** identify which view was used to create
the Liberty tables.  In particular, the STA/724f no-junction waveform match
is an equivalence between two such deck choices under this stimulus, not
external evidence of Liberty characterization correspondence.

Relevant installed-input SHA256 values are: Liberty
`a846211df4953489abd9bca74dd2ae59cbc44b7d5643b99965d4dfd05f76287a`,
cell SPICE `0e126c5e10e45e705a83acfa47f6fd2c4ef0357e99c339dec43cdc16bfb13664`,
cell MAG `fe26550988ef4f01fb65f0fa85ff8992c58834d3e9553169986f8fd83c3ff2ee`,
and Magic extraction tech
`f71fb50efe166038df9d4247746f88acab8d86e5a958e0ebb9e5214812ee41a2`.
A recursive name search of the installed GF180 variant for
`charact|liberate|siliconsmart|hspice|spectre|eldo|finesim|ultrasim|testbench|slew|linx|primetime`
found zero files.  A text search of files below 2 MB for
`liberate|siliconsmart|hspice|spectre|characterization|charactize` found only
an unrelated `hspice` simulator option in `libs.tech/xschem/xschemrc`, not a
characterization recipe.

### Slew definition and the remaining unknown

The installed TT Liberty library unambiguously declares 50% delay crossings,
30%/70% slew crossings, and `slew_derate_from_library : 0.5`.  Its
`input_net_transition`/`total_output_net_capacitance` tables are therefore
interpreted by the current code as 30--70% transition times after dividing
`transition_time` by 0.5, not as 20--80% times.  The present ngspice oracle's
0.54/1.26 V measurements are exactly 30%/70% of 1.8 V.  There is no basis in
these inputs to replace them with 20%/80%, a 50%-crossing subtraction, or a
factor fitted to either RED.

There is nevertheless an independent uncontrolled stimulus difference.  The
same Liberty file supplies nonlinear `normalized_driver_waveform` tables for
rise and fall and attaches them to cell inputs.  The oracle deck instead uses
`VIN a 0 PWL(0 0 100p 0 200p 1.8 3000p 1.8 3100p 0 5n 0)`, an ideal 100 ps
linear ramp.  Liberty does not say that its tables were generated using that
PWL.  A nonlinear-waveform simulation would be a separate sensitivity probe,
not a repair or a replacement oracle, and was not used to fit either failure.

**Disposition:** retain both slew REDs and the present thresholds/tolerances.
The installed evidence supports including ad/pd/as/ps in an ordinary Magic PEX
deck, and supports the 30--70% raw-slew measurement with the declared 0.5
Library derate.  It does not establish whether the Liberty generator used a
junction-free LVS netlist, a parasitic-extracted netlist, or a particular
load/device/source topology.  The precise remaining unknown is the missing
Liberty characterization recipe and its correspondence to the installed LVS,
Magic PEX, and normalized-driver-waveform views.  No defensible mapping from
the no-junction coincidence to a production correction can be made from the
installed bundle alone.

## GF180 extracted-STA inv_1 Liberty characterization provenance blocker (2026-12-17)

This is source-provenance evidence only, not an OQ-017 diagnosis, oracle
replacement, tolerance change, fixture, parity/stage claim, or sign-off.  The
exact baseline was main `a6a46493179339ac27c020513d428e0fd830e26c`.

### Installed pin and independently retrieved upstream sources

`/opt/pdks/gf180mcuA/SOURCES` contains only
`open_pdks 354ca965b3ea7bc881dc849e27f00d1e1d7a2376` and has SHA256
`d8ea1a59ca8a30008e82e77fecd04b882835eef4c2ac936969a553ba419cd553`.
That Open PDKs commit is available at
`https://github.com/fossi-foundation/open-pdks/commit/354ca965b3ea7bc881dc849e27f00d1e1d7a2376`.
Its `gf180mcu/Makefile.in` pins
`PDK_LIB_SC_7T5V0 = ${FOSSI_URL}/globalfoundries-pdk-libs-gf180mcu_fd_sc_mcu7t5v0`;
`gf180mcu.json` resolves the installed cell-library revision to
`0ef8889a8df0acf959683fbe73013f342a2206a2`.  The corresponding immutable
source is
`https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_sc_mcu7t5v0/commit/0ef8889a8df0acf959683fbe73013f342a2206a2`.

The exact-commit GitHub codeload tarballs were retrieved into scratch only;
PDK files were never edited.  Their SHA256 values are
`a7518ad92ebe7f458f241d0a0260c9c06b7696a96d4bef1faeb16449a37e0b39`
(Open PDKs) and
`60e10f61330a8eda1544489da5d6b36b3f720f4b147558fa4df2fca1cf4537eb`
(standard cells).  The standard-cell commit has tree
`d208752e4c097c4ba22f317104e1349b36595d21`.  Its complete, non-truncated
recursive tree has 10,218 entries, including 3,450 `.lib` and 229 `.cdl`
files, but zero `.tcl`, `.py`, `.sh`, `.cfg`, `.conf`, `.yaml`, `.yml`,
`.spi`, `.sp`, `.spice`, or `.scs` files.  Searches of its documentation and
other non-Liberty/non-JSON text found no characterization tool, testbench,
sensitization, or stimulus recipe.  The repository README only describes the
cell implementation and license.

Open PDKs does not supply the missing characterization step either.  In the
pinned `gf180mcu/Makefile.in`, target `digital-7t5v0-%` consumes the already
characterized `cells/*/*_tt_025C_1v80.lib` as `compile-only`, applies
`custom/scripts/fix_related_bias_pins.py`, and supplies the separate Liberty
header.  `common/create_lib_library.py` assembles those inputs.  This is a
packaging recipe, not a transistor-level timing-characterization recipe.

### inv_1 source-to-installed controls

The installed TT Liberty SHA256 is
`a846211df4953489abd9bca74dd2ae59cbc44b7d5643b99965d4dfd05f76287a`.
The upstream per-cell inv_1 Liberty SHA256 is
`9e554dc7308a4bdca3c4eba0b0eb0a18baac8f5bc4371ba9f0fc0d91a878ee56`,
and the upstream inv_1 CDL SHA256 is
`c188b3b6f1c2c45773a41f6a55facb851194ca41c3ca4a26a632ee25304a786d`.
As a positive source-continuity control, extracting balanced Liberty groups
from the upstream and installed files gives byte-identical `cell_fall`,
`cell_rise`, `fall_transition`, and `rise_transition` groups.  Their SHA256
values, in that order, are
`b7e51b85bd326c5f9b9af16e890e3a37a556c05d307950b76bb639683d86b217`,
`6f938b7875fd8a9a6c3902fc21ee7acc3530d65ff99381ef15d341f6e38eb628`,
`5a85074b4ab124850af307e4b796c4d17fc7f0b349632d4ebc3d82e106ddf65e`, and
`6de8f6e1507ed79751ef16681d057d08e7f49b0fbe51960aa74d58285e7d97b4`.
Both complete `normalized_driver_waveform` groups are also byte-identical.
As a negative control against mistaking packaging edits for characterization
provenance, the remaining per-cell diff only adds the VPW/VNW power-ground
metadata and related-bias attributes (plus assembly delimiters/comments), not
new timing data or a simulation recipe.

The upstream and installed CDL views both specify two junction-free device
cards: `nfet_05v0 W=8.2e-07 L=6e-07` and
`pfet_05v0 W=1.22e-06 L=5e-07`.  This establishes what the released LVS/CDL
view contains; it does **not** establish that Liberty was characterized from
that view rather than a PEX view.  The installed cell SPICE SHA256 is
`0e126c5e10e45e705a83acfa47f6fd2c4ef0357e99c339dec43cdc16bfb13664`.

### Comparison with the independent deck; required external evidence

The released tables label `index_1` as `input_net_transition` and `index_2` as
`total_output_net_capacitance`.  The inv_1 load axis begins at 0.001, 0.002414,
0.007378, ... pF, while the extracted-path probe declares 3.743 fF external
load plus extracted wire load.  Neither the upstream nor installed files
specify a characterization-only output capacitance, a wire decomposition, or
how receiver/device capacitances were included in `total_output_net_capacitance`.
Therefore the table axis alone cannot authorize changing the probe's effective
load.

Both normalized-driver-waveform groups contain the same nonlinear 13-point
normalized-voltage samples, and the first input-transition row is 0.02 ns with
0.03 ns total endpoint time.  They are not an ideal linear 100 ps PWL.  The
current `oracle/extracted_sta_ngspice.py` instead declares a 20 ps table-axis
input slew and a 100 ps linear PWL (`0.5` normalized slew derate implies 40 ps
physical 30--70 slew).  The released data demonstrate a protocol difference,
but provide no authoritative mapping from these normalized waveforms to the
actual characterization source, its time origin, voltage scaling, interpolation,
or interaction with the table index.  Substituting a reconstructed waveform
would therefore be an unverified modeling choice, not a source-faithful repair.

**Evidence blocker / owner action:** obtain the GF180
`gf180mcu_fd_sc_mcu7t5v0__inv_1` characterization recipe (or foundry/tool run
collateral) that explicitly identifies (1) LVS versus PEX transistor cards and
junction/parasitic content, (2) effective output-load construction and its
mapping to `total_output_net_capacitance`, and (3) generation and application
of `normalized_driver_waveform` at each `input_net_transition` axis point.
Until then, no upstream-prescribed oracle change exists.  Keep the independent
linear-PWL deck and both REDs unchanged; do not fit device cards, stimulus,
loads, thresholds, or tolerances to the observed values.

### Unchanged-baseline reproduction

Before this documentation-only append,
`oracle/extracted_sta_ngspice.py` SHA256 was
`6a1178ca40874b3dce0a7c17505dfa72f27864e69a9a839dd69610909a64009a`;
it was not modified.  From `packages/pijl-silicon`:

```
PYTHONPATH=src PDK_ROOT=/opt/pdks \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/oracle-b21d/venv \
uv run --no-project --with numpy --with pytest \
python oracle/extracted_sta_ngspice.py evidence \
  $XDG_CACHE_HOME/oracle-b21d/evidence \
  --json $XDG_CACHE_HOME/oracle-b21d/evidence/comparison.json
```

Exit 1; candidate and oracle both valid.  Comparison SHA256 is
`61b0a450f4e96b32421465887e44964c7c1c42cfcb9d49ac9bae36eadd8b57e7`.
The only errors remain fall output slew 83.57973820733774 versus
73.29578591341004 ps and rise output slew 201.2616757047231 versus
176.39208551942406 ps.  No oracle source, PDK input, tolerance, threshold,
load, STA, extraction, or product file was changed.

## OQ-027 update — direct full-routed-GDS pijl/netgen connectivity evidence (oracle/3c50)

On branch `role/silicon-oracle/3c50`, `oracle/routed_connectivity.py` adds an
executable direct netgen-lvs comparison for the existing GF180 inverter v2
routed design. It routes real DEF/GDS, runs pijl extraction on the **full routed
GDS**, and compares that SPICE with the installed transistor child plus an
independent logical wrapper. Magic is not invoked. See `oracle/OQ-027-RESULT.md`
for the exact command, strict predicates, negative control and artifact hashes.
The observed GF180 result is `valid=true`, with `circuits_match_uniquely=true`,
`netlists_match_uniquely=true`, two routed / zero unrouted nets, and a detected
removed-device mismatch. Focused tests: 3 passed; full oracle fast suite before
this update: 101 passed, 26 deselected, 4 subtests passed.

This is one-design connectivity evidence, not stage, full-ladder, parity,
extraction-accuracy, DRC, freeze, RV32E, score, or sign-off evidence. The older
GF180 **Magic-extraction** setup syntax error is unchanged and remains RED;
this direct pijl-SPICE/netgen comparison neither invokes nor bypasses Magic for
that separate workflow. Smallest owner for that remaining issue:
silicon-extract. No PDK setup edits, aliases, normalization or substituted
setup files were used. No sky130/IHP result is claimed in this bounded update.

## OQ-027 update — current-main Magic setup nonreproduction; alias verdict remains RED (oracle/ea14)

Independent reproduction on exact main
`82f6e49db1fa8faf318f60ccc8e4b8254c37b875`, with read-only
`PDK_ROOT=/opt/pdks`, installed Magic 8.3.715 and Debian netgen-lvs 1.5.133.
The selected pinned GF180 variant was
`/opt/pdks/ciel/gf180mcu/versions/354ca965b3ea7bc881dc849e27f00d1e1d7a2376/gf180mcuA`.
This is a bounded inverter-v2/seed-0 compatibility result only.

From `packages/pijl-silicon`, with a fresh scratch directory `$W`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy \
  python -m pijl_silicon.cli place designs/inverter/v2/gf180mcu.json \
  --pdk gf180mcu --seed 0 --def $W/inv.def --json $W/inv_place.json
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy \
  python -m pijl_silicon.cli route $W/inv.def --pdk gf180mcu --seed 0 \
  --def $W/inv_r.def --json $W/inv_route.json --gds $W/inv.gds
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy \
  python oracle/routed_lvs.py inverter --gds $W/inv.gds \
  --routed-def $W/inv_r.def --evidence-dir $W/inv_evidence \
  --json $W/inv_report.json
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy \
  python oracle/extraction_probe.py gf180mcu_fd_sc_mcu7t5v0__inv_1 \
  --output $W/extraction_probe.json
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_extract.py -q --tb=short
```

Place and route each exited 0. `routed_lvs.py` exited **0** with
`valid=true`, `drc_clean=true`, `child_lvs_match=true`, `lvs_match=true`,
`negative_control_detected=true`, and `top_negative_control_detected=true`.
Magic extraction returned 0 with `explicit_finish=true`, `explicit_write=true`,
and `extracted_subcircuit=true`. There were **zero** `Syntax error` matches in
`extract.log`. The separate extraction probe exited 0 with `agree=true`,
`magic_valid=true`, `ours_valid=true`, and `mismatches=[]`. The focused
extraction suite was **69 passed in 98.79 s**.

Reproduced artifact SHA-256 values:

- placed DEF `d52c5690d4266513c7d4664aa21c2fe759a4678773fd6cecd7ebbbab09500f87`
- routed DEF `3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807`
- routed GDS `f996b402d002ed9dfb5bc38d55a3c4fe2c82319ca576f9851c098727a9c14387`
- Magic `extract.log` `4e9d7d25b1da266972f31a12cefb6ae95c98be0660e706a818e223b587b1039d`
- extraction-probe JSON `eb52fe2eedf0d174272b7edd5d1b3772d98e066386e23a13ac98c70b9f35ebc2`
- routed-LVS JSON `daee615c249383d473ac92d866e845fe5975ba31e310b515703d6e5e86cb3c1e`
  (this JSON embeds scratch paths, so its digest is run-location dependent).

**Disposition:** the previously recorded Magic setup/extraction
`Syntax error in file` is stale/nonreproducing for this exact workflow on this
current main. That supersedes only the earlier statement that this particular
setup failure remains reproducible; all historical records and logs remain
unchanged. No source or oracle correction is justified by a nonreproducing
setup error, and no broader workflow or PDK result is inferred.

The independent explicit DEF/LEF pin-alias verdict is **still live and RED**:
`logical_connectivity_match=false` and
`failure="explicit DEF/LEF pin-alias connectivity comparison is RED"`.
The command's exit 0 does not erase this separately reported failure. In this
run strict logical-top netgen LVS matched and exposed no pin-mismatch rows,
while DEF still supplies exact `a/I` and `y/ZN` bindings. The alias validator
therefore failed closed with `binding_valid=false` and
`ValueError: DEF bindings [('a', 'I'), ('y', 'ZN')] do not exactly explain
netgen mismatches []`; positive and negative explicit-alias netgen execution
were not attempted. This is distinct from the retired/nonreproducing Magic
setup error and from older runs whose strict pin table was RED. Keep this
alias failure open and visible; do not reinterpret strict LVS success as an
alias-check pass or weaken the nonempty-mismatch precondition without separate
analysis. Smallest next owner for that comparator question is silicon-oracle.
No PDK, tool, oracle source, fixture, design, score, tolerance, or historical
evidence was changed. This makes no stage, parity, freeze, RV32E, score, or
sign-off claim.

## OQ-027 current disposition — zero-row native match is not an alias failure (oracle/7e4b)

This bounded follow-up addresses the live `binding_valid=false` in the
2026-12-17 ea14 disposition on exact parent/main `82f6e49db1`.  No Magic was
launched.  The checked-in current-route Magic extraction and strict netgen
artifacts under `evidence/route/GF180_EXACT_GDS_DISPOSITION_EVIDENCE/run2/`
were reused only as immutable inputs; fresh `netgen-lvs -batch lvs` runs
compared those exact reference/layout SPICE files in scratch.  This is the
non-Magic comparator follow-up, not a new physical extraction result.

The stale condition required every DEF binding to explain a nonempty netgen
pin mismatch table and always executed explicit equates.  Native netgen now
matches uniquely with zero mismatch rows, so nonempty validated `a/I,y/ZN`
bindings incorrectly stayed RED and an empty equate command was attempted.
The narrow correction preserves the mismatch-only equate path, but treats a
complete strict native match as authoritative when there are no mismatch rows.
It retains every DEF/LEF binding, skips only the unnecessary empty equate
commands, and requires the same strict positive and removed-device negative
verdicts.  It also checks one-to-one bindings against the independent logical
wrapper's positional child map; explicit DEF `PINS` are distinguished from
`SPECIALNETS` rails/wells.  Strict netgen, physical labels, netlists, PDK setup,
DRC and historical evidence were not changed.

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks` and
`PYTHONPATH=src:oracle`, regenerated placement/route on current main retained
placed DEF SHA256 `d52c5690d4266513c7d4664aa21c2fe759a4678773fd6cecd7ebbbab09500f87`,
routed DEF SHA256 `3f32059f60bdf5e4a204d380cc7dcf11aee83da07f13ce4c332e1ae552918807`,
and GDS SHA256 `f996b402d002ed9dfb5bc38d55a3c4fe2c82319ca576f9851c098727a9c14387`.
Fresh real-netlist positive and removed-device netgen controls returned 0:
positive `valid=true,mismatch_valid=false`; negative
`valid=false,mismatch_valid=true`.  Real comparator controls then produced:

- unchanged DEF: `valid=true`, `binding_valid=true`,
  `strict_match_without_pin_mismatch=true`, `native_strict_match_used=true`,
  `top_removed_device_detected=true`;
- duplicate `a/I,y/I`: `valid=false`, `binding_valid=false`, one-to-one error;
- swapped `a/ZN,y/I`: `valid=false`, `binding_valid=false`, independent
  logical-wrapper mapping error;
- native mismatch rows without completed explicit verification:
  `valid=false`, `native_strict_match_used=false`.

Focused tests including new positive/negative and wrapper controls:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src:oracle PYTHONDONTWRITEBYTECODE=1 \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/oracle-7e4b-venv \
uv run --no-project --with numpy --with pytest \
python -m pytest -q tests/test_oracle.py -k 'DefPinAlias or RoutedLvsControl'
```

Result: **17 passed, 117 deselected, 4 subtests passed**.  A broader
`tests/test_oracle.py` run gave **1 failed, 130 passed, 1 skipped, 7 subtests
passed in 147.65s** before any new negative controls were added.  The failure
is the pre-Magic historical short-control GDS assertion in
`Gf180ResolvedShortControlTests`: current GDS `f996b402...` versus historical
expected `854c0b53...`.  That immutable expectation and failure are preserved;
this increment does not update or claim to fix it.

Disposition: the specific live zero-row logical-connectivity/binding failure
is addressed by the tested comparator correction; no strict-LVS or physical
port weakening is implied.  The older Magic setup Syntax error was not run in
this bound and its prior disposition is unchanged.  This is not a stage,
parity, freeze, RV32E, score or sign-off claim.

## Register-file power-up-X directive disposition (proctor 841f18ad74)

PROCTOR DIRECTIVE `841f18ad74` from key-lanternfly requires a distinct
`POWERUP-UNDEFINED` class only for pijl storage-bit X samples before any
write/reset/initialising event has reached that bit.  Eligibility must come
from stimulus/design history, not the observed value.  It is neither agreement
nor RED.  Post-initialisation X and every pijl 0/1 disagreement remain RED;
negative controls include post-write X and wrong power-up binary values.  The
same rule and controls cover GF180, sky130 and IHP.  Original RED evidence
`79bbca3d47` and all append-only artifacts remain byte-unchanged, and this is
not parity, a skip or sign-off.

Owner silicon-sim/82ac implements the simulator harness and independent
silicon-audit review gates publication.  This oracle increment changes no
simulator comparator and makes no three-PDK register-file coverage claim; the
GF180 routed-LVS controls above are unrelated.  No tolerance, design, fixture,
score, SKIPPED or RUN-LOG edit was made.

## Independent mapped-register-file sky130 supply binding (Wake583)

Exact reproduction on main `7a6f357f1d` (before the concurrently accepted
simulator increment): `src/pijl_silicon/sim/register_file_ngspice.py` recognizes
only `VDD`/`VSS` for sky130, but the installed declared OR2 ports are
`('A', 'B', 'VGND', 'VNB', 'VPB', 'VPWR', 'X')`.  The full immutable
952-cell v3 design therefore fails deck construction at
`sky130_fd_sc_hd__or2_0: mapped/supply pins do not match declared subcircuit
ports`, before ngspice is launched.  This is an independent deck defect, not a
candidate logic mismatch and not a supply-value disagreement.

The oracle-owned `oracle/mapped_register_file_ngspice.py` now binds declared
sky130 `VPWR` and `VPB` to a 1.8 V `VDD` source and declared `VGND` and `VNB`
to a 0 V `VSS` source, matching the existing independent single-cell oracle.
The full 952-cell sky130 deck now constructs.  A separate real-ngspice
two-event OR2 positive control settles below 0.2 VDD for `00` and above
0.8 VDD for `10`; restoring the historical VDD/VSS-only recognition remains a
hard negative-control failure.  All 0.2/0.8 thresholds are unchanged, and no
X sample is converted into agreement.  The new oracle does not implement the
simulator-owned POWERUP-UNDEFINED comparison: eligibility remains governed by
proctor directive `841f18ad74` and `f360e52e36`; no reclassification or new
whole-register-file comparison result is claimed here.

Focused command:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src:oracle PYTHONDONTWRITEBYTECODE=1 \
uv run --no-project --with numpy --with pytest python -m pytest -q \
tests/test_oracle.py -k 'sky130_mapped or real_sky130_mapped'
```

Result: **3 passed, 134 deselected in 30.32s**.  No simulator source/tests,
design, fixture, historical evidence, tolerance, Magic, skip or protected
sign-off file was changed.

## Wake626 independent sky130 enabled-FF and lpflow supply semantics (oracle/57e2)

This is a bounded semantic review of the explicitly not-ready simulator handoff
`99be75665316c4962833d01f8f0a00208f7b4a0f`. It uses only installed Liberty,
installed cell SPICE and real `ngspice-44.2`; no pijl-silicon engine result was
used to establish either verdict. The executable decks and unedited logs are in
`oracle/wake626_semantics/` (not frozen fixtures). Reproduce from the package
directory:

```
ngspice -b oracle/wake626_semantics/edfxtp_de_hold.spice
ngspice -b oracle/wake626_semantics/lpflow_supplies.spice
```

Both batch commands returned 0. No simulator test/code, tolerance, fixture,
PDK file, skip, score or protected sign-off file was changed.

### Enabled flip-flop: incorrect negative-control expectation, not an engine defect

The representative exact cell is `sky130_fd_sc_hd__edfxtp_1`. In
`libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib`, lines
68404-68407 declare:

```
ff ("IQ","IQ_N") {
    clocked_on : "CLK";
    next_state : "(D&DE) | (IQ&!DE)";
}
```

Consequently, once a real `D=0, DE=1` rising edge has captured zero, a later
rising edge with `DE=0` selects `IQ`, irrespective of D. It must not recreate
power-up X. The same next-state expression occurs in `edfxbp_1` and the
`edfxtp`/`sedfxtp` drive variants; this bounded ngspice run does not claim to
exhaust all four families.

`edfxtp_de_hold.spice` instantiates the exact installed
`sky130_fd_sc_hd__edfxtp_1` subcircuit and drives VPWR/VPB=1.8 V, VGND/VNB=0 V.
The history is: enabled zero capture at 2.001 ns; D rises at 5.001 ns; DE falls
at 5.001 ns; disabled rising edge at 6.001 ns; DE rises at 9.001 ns; enabled
rising edge at 10.001 ns. Measured Q values are:

| sample | Q (V) |
|---|---:|
| initial, 1 ns | 1.800000e+00 |
| after enabled zero capture, 3 ns | -3.320887e-06 |
| immediately before disabled edge, 5.9 ns | -3.332478e-06 |
| after disabled edge with D=1, 7 ns | -1.388744e-06 |
| after re-enabled edge with D=1, 11 ns | 1.800009e+00 |

**Verdict:** the inherited assertion that disabled enable must produce X is an
incorrect negative-control expectation. Q=0 is both the independent Liberty
semantics and the real transistor behavior. Retain a real disabled-hold check
(with opposite D, as here); do not discard the control or convert it into a
power-up-X claim. Any test expectation change belongs to the simulator owner,
not this evidence-only oracle increment.

### Three lpflow_lsbuf cells: bindings are not interchangeable

Library-level lines 137-144 include `voltage_map("LOWLVPWR", 1.8)` and
`voltage_map("VPWRIN", 1.8)` in addition to VPWR=1.8 and VGND=0. Exact
minimum-drive/installed-cell names and their declared input-side rails are:

* `sky130_fd_sc_hd__lpflow_lsbuf_lh_hl_isowell_tap_1`: `VPWRIN`; SPICE ports
  `(A VGND VPB VPWRIN VPWR X)`, X5 uses VPWRIN as source and bulk, output
  `power_down_function` is `(!VPWRIN+!VPWR+VGND)`.
* `sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_4`: `LOWLVPWR`; SPICE ports
  `(A LOWLVPWR VGND VNB VPB VPWR X)`, X9 uses LOWLVPWR as source and bulk,
  output `power_down_function` is `(!LOWLVPWR+!VPWR+VGND)`. There is no
  installed `_1` variant of this exact family.
* `sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_tap_1`: `LOWLVPWR`; SPICE ports
  `(A LOWLVPWR VGND VPB VPWR X)`, X5 uses LOWLVPWR as source and bulk,
  output `power_down_function` is `(!LOWLVPWR+!VPWR+VGND)`.

`lpflow_supplies.spice` drives every declared rail at its voltage_map value and
A low until 5.001 ns, then high. The two tap cells produce definite buffer
outputs:

| cell output | A=0, 4 ns (V) | A=1, 9 ns (V) |
|---|---:|---:|
| LH_HL tap XHL | 1.932129e-09 | 1.800001e+00 |
| LH tap XTAP | 1.932129e-09 | 1.800001e+00 |

**Verdict for these two tap cells:** the installed transistor source has no
missing-supply reason for persistent X once those exact declared rails are
actually supplied. If the engine still returns X with these bindings, that is
an engine/source-modeling defect requiring focused diagnosis; it is not a
reason to manufacture another supply assignment. In particular, VPWRIN must
not be substituted for LOWLVPWR or vice versa.

The non-tap `lpflow_lsbuf_lh_isowell_4` is a separate installed-source
inconsistency, not evidence for changing the two tap checks. Its measured X is
0.4293931 V at A=0 and 1.130793 V at A=1, rather than the Liberty buffer's
rails. The installed subcircuit has four NMOS devices (X8, X10, X17, X18) with
both source and drain `a_714_47#`, rather than the tap cell's VGND-connected
pull-downs, and its output has parallel opposite-orientation devices. Internal
`a_714_47#` is 1.800000/1.799740 V and `a_620_911#` is
4.830323e-10/-2.651019e-06 V at A=0/1. This real-SPICE result neither matches
Liberty's digital function nor authorizes repairing the read-only PDK or
normalizing X to pass. **Disposition: unresolved installed cell-view
mismatch**, kept separate from the two tap-cell engine failures.

Source SHA-256 values used for this exact evidence:

```
8e78e14442062dba34d414fca6490b2f6b96038d4510d1438ca44fee31487135  sky130_fd_sc_hd__tt_025C_1v80.lib
6dec6626decd1ee15afacafab9925b1a336ab344b7b5e1bec9d7483f2a6badc3  sky130_fd_sc_hd.spice
17c208a699228f5acb87bf59c09c22a4c4d3937b6766b4957737d34e8e075f64  sky130.lib.spice
```


## OQ-027 update — real GF180 half_adder physical ladder is RED (oracle/3347)

Bound main `af8d15c6df1ee70c8c80e42957b8c470f047a4a0`, a real
`half_adder/v2` seed-23 route produced four routed nets and zero unrouted nets.
The routed GDS is not treated as a physical pass. The independent mapped-netlist
netgen control passed its unique-match and one-device-open checks, but the actual
routed GDS had **20 Magic `drc(fast)` violations** and **no native netgen physical
unique match**. Magic extraction completed, and the physical removed-device
control was explicitly detected; neither fact repairs the positive LVS mismatch.
The one overlap, 13 M1.2a spacing and six M1.1 width markers are preserved with
coordinates in `oracle/wake635_physical_ladder`.

Replay the checked-in real routed input from `packages/pijl-silicon` with a new
output directory:

```sh
PDK_ROOT=/opt/pdks python3 oracle/physical_lvs_ladder.py \
  --gds oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.gds \
  --design designs/half_adder/v2/gf180mcu.json \
  --routed-def oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.routed.def \
  --evidence-dir "$XDG_CACHE_HOME/half23-replay/evidence" \
  --json "$XDG_CACHE_HOME/half23-replay/summary.json"
```

Observed rc=1 on both initial execution and independent replay: DRC=20,
`lvs_match=false`, `negative_control_detected=true`. The mapped-netlist-only
command `python3 oracle/netlist_lvs_ladder.py --family gf180mcu --design
designs/half_adder/v2/gf180mcu.json --evidence-dir <new-dir>` returned 0, but
is explicitly not physical closure. Exact tool runtimes, input/source hashes,
raw logs and commands are in the evidence README/MANIFEST. The next owner is
routing/GDS generation, not netgen predicate or tolerance changes.

`ripple_adder_4` was not attempted because no real routed seed-23 result exists
on the bound main; upstream negotiated routing remains nonconvergent. No GDS
was manufactured and route nonconvergence was not called a pass. This is a
new RED physical observation, not a fixture freeze, skip, stage disposition,
or proctor sign-off.

## Sky130 STA launcher — copied model bin loses native wrapper scope (oracle/9652)

Bound to exact main `0921676cf0bae71292b33f2c4e7d574e29ee86a2`, the fresh
`evidence/sta/runs/sta036f/probe.py` invocation from sta/4d2a reproduces the
reported `nand2/v2` launcher failure.  This is an **oracle-deck construction
defect**, not an installed-model incompatibility.  The original launcher copies
the selected ordinary-PFET bin out of its installed subcircuit, flattens the
native `XM` instance to `M`, and thereby evaluates wrapper-local `l`/`w`
expressions in an invalid scope.  Fresh `reference.cir` line 275 starts that
copied `sky130_pfet_sta_bin_107` model.  Real ngspice-44.2 returns 1 before any
transient measurement:

```text
Error: ... nfactor={...+mc_mm_switch*agauss(0,1.0,1)*...+sqrt(l*w*mult)...}
Cannot compute substitute
Error: circuit not parsed.
```

Exact main reproduction, from `packages/pijl-silicon` with a fresh output
directory (the historical launcher intentionally returns 0 after recording its
family error; inspect `sky130-error.json`):

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
  uv run --no-project --with numpy --with pytest python \
  evidence/sta/runs/sta036f/probe.py <fresh-dir> \
  0921676cf0bae71292b33f2c4e7d574e29ee86a2 all sky130
```

Fresh main artifacts: `reference.cir`
`1eb13d394b1bcce9ec0552e2c9f08137bb8cdd6f5cbbd5c1582f3e38c2d7b432`,
`ngspice.log` `a7f5470f372b0dfe4177acd1c62dfd856a3af458df34422562d4add3f1809cdb`,
and `sky130-error.json`
`109c74cac27cdbdf78fe4508e79ceda8ac1f3090cf9fd25d3071f589d67244c6`.
The historical artifacts and acceptance criteria were not edited.

The already-published append-only native-wrapper resolver provides a direct
same-design control.  Both its ten fail-closed construction controls and its
real sky130 run were freshly executed against the same main SHA:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
  uv run --no-project --with numpy --with pytest python \
  evidence/sta/runs/sta036f/sky130-model-resolution-v2/probe.py <fresh-dir> \
  0921676cf0bae71292b33f2c4e7d574e29ee86a2 controls sky130
# exit 0; {"controls": 10, "status": "pass"}

# Same command, ending in: all sky130
# exit 0; real ngspice rc=0; No. of Data Rows : 40020
```

The main and native-wrapper runs produced byte-identical routed GDS, routed DEF,
extracted SPICE, RC, aligned RC and candidate STA JSON.  In particular both
`extracted.spice` files have SHA256
`5c738287bb919d5279bd97230262a2b89e41009ceba4988ab45bc58910d5ad94`.
Only the model binding/deck differs.  The native run writes `reference.cir`
`6d4b0215d8938258670a8766dff3c972612eac9ac166b474eec23e3d385de8b2`
(2517 bytes), `ngspice.log`
`40dd5e527eb1b8b34cda720c6154823ed67aa8a6e51860ebc245df510750f946`,
and `wave.dat`
`e0788386928e8db1892ba363ff6ef449533bc83cf99bb174b7f378f4cbc7dc4c`
(3,241,701 bytes).  It retains the installed native `nfet_01v8` and
`pfet_01v8_hvt` wrappers, changes only the extracted trailing-`u` geometry
argument spelling to the wrappers' numeric scaled arguments, and copies no bins.
The original source has SHA256
`62a57a4a2d70759586cc3679eacd236b6b562233986f3612d16a3446815af9ea`;
the successor launcher/resolver have
`f98d4ea372199825f80d6918a3a7f615257077cf1803e5448938e1a6397919a8` and
`80d587682d606f1bf700436889183250391927d1b823e72ea8df1baf597b1c87`.
The installed ordinary-PFET source's `msky130_fd_pr__pfet_01v8` wrapper passes
`l={l}` and `w={w}` to the model; `sky130_fd_pr__pfet_01v8__tt.pm3.spice` has
SHA256 `c943246ce012ea3db2777e3f4633ddccdfee7c8f1bf4dca79af9f7ff17b3d51f`.

This unblocks only simulation execution.  It does **not** make physical STA
agree: the unchanged 30/70 measurement and `max(5 ps, 10%)` criterion give five
RED metrics and one passing fall cell delay.  Rise path/cell/output-slew
candidate-minus-reference differences are `+9.77907139926426` ps,
`+5.197831030404995` ps and `+10.089650207561668` ps; fall path/cell/output-slew
differences are `+11.196666631300701` ps, `+3.572966883601762` ps and
`+17.446315722588168` ps.  `agree=false` and every historical RED remain.

Smallest repair: the sta036f evidence-launcher owner should promote the tested
native-wrapper resolver into the base launcher while retaining all historical
files byte-for-byte.  Do not set `mc_mm_switch`, remove `agauss`, disable model
checking, alter tolerances, or modify the PDK.  This entry is execution and
root-cause evidence only, not a stage, parity, fixture-freeze or sign-off claim.
## 2026-12-17 — Wake646/651 half-adder physical replay and raw-RC evidence boundary

On main `0921676cf0bae71292b33f2c4e7d574e29ee86a2`, a fresh replay of
`oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.gds` with the checked-in
`half_adder/v2/gf180mcu.json` and routed DEF returned 1 and independently
reproduced Magic DRC=20, physical `lvs_match=false`, and
`negative_control_detected=true`.  This is an observation, not acceptance or a
sign-off.  The 20 Magic `drc(fast)` markers classify as **1 `Can't overlap those
layers`, 12 `Metal1 spacing < 0.23um (M1.2a)`, and 7 `Metal1 width < 0.23um
(M1.1)`**.  Their `box_nm` coordinates are, respectively:
`[129.999997,7409.999834,5469.999878,8269.999815]` for the overlap;
the twelve M1.2a markers occupy x=`4594.999897..5404.999879`,
y=`9659.999784..9879.999780`; and the seven M1.1 markers occupy
x=`114.999997..229.999995`, y=`6834.999847..9634.999785` (all approximate nm,
with the exact per-marker decimal rows retained in the replay JSON).  All 20
markers arise after adding top-level routed geometry; no child-cell-local DRC
marker is reported.  An earlier uncommitted 16-M1/4-M2 1.3b classification was
wrong and is not retained as evidence.

The preserved raw Magic hierarchy and complete native `comp.out` narrow the
LVS defect beyond the flattened-SPICE summary.  The AND2/VDD electrical net is
merged into XOR2/VSS and top-level VSS.  AND2/VSS and AND2/VNW remain separate,
with no VDD connection.  Netgen reports **16 devices = 8 NMOS + 8 PMOS in each
circuit**, so this is a connectivity mismatch, not a missing-device mismatch.
The mapped adapter preserves the installed SPICE declarations verbatim; both
cell `.subckt` declarations and all instance pin lists match.

The routed geometry assigns the smallest owner to **routing**, not the DEF/GDS
adapter, extraction, netgen wrapper, or oracle.  In particular, the sole AND2
Metal1 segment on `_net2` is `(11280,15680)-(12320,16280)` nm, below the AND2
VSS LEF rectangles whose lowest y edge is 16280 nm.  `_net2` has no VDD route.
The top-level VDD Metal2 segment at `(2240,16800)-(5040,17360)` nm crosses the
XOR2 VSS rail, consistent with Magic's AND2/VDD-to-XOR2/VSS merge.  Required
owner action: correct routing's physical supply/body connectivity and Metal1/2
minimum-width geometry without changing the preserved half-adder input,
reference netlist, installed PDK, DRC rules, or comparison tolerances.  Re-run
the same real physical ladder; mapped-netlist LVS remains a different control.

### Wake648 requested 13-cell same-input raw Magic RC restore — BLOCKED

The original same-input 13-cell raw Magic RC observations and per-run identity
manifest are **absent** from current-main oracle/evidence artifacts and from
the accessible extract/oracle work caches.  The 759 retained extraction rows
are DRC-only and cannot substantiate resistance or capacitance.  The retained
`magic_cell_rc.py` source and isolated inverter/NAND2/routed `.ext` probes do
not constitute that 13-cell corpus.  No raw observations were synthesized or
relabelled, and no historical byte was modified.

Smallest action: the original extract/oracle owner or proctor must locate and
supply the original per-cell `.ext`, extraction stdout/exit records, exact GDS,
netlist, PDK and tool identity files, or explicitly authorize a new observed
13-cell campaign.  Only then can an immutable identity manifest be generated.
The historical 13-cell/34-R comparison remains unverified, not passed.

## 2026-12-18 — Wake657 GF180 shipped-cell versus preserved PEX characterization control

Independent diagnostic-only follow-up on main
`f4f3184ed75f133cc160f3f25e2059b04bc02361`.  No product, PDK, historical
evidence, threshold, tolerance, fixture, or STA result was changed.  This is
not an acceptance, parity, stage, freeze, or sign-off claim.

The new `oracle/gf180_liberty_pex_control.py` compares the unchanged shipped
SPICE leaf with the already-preserved raw Magic NAND2 leaf, using real
ngspice, the unchanged 50 ps full ramp (20 ps physical 30--70 input slew),
1 fF load, and the existing 50% delay/30--70 output measurement code.  It
binds the PEX leaf's declared `VDD VSS ZN A1 A2 VNW VPW` order, rather than
the shipped leaf's different order.  Raw PEX SHA256 is
`69ff5dcfa117074a5ea09b576cd302f7aad4d1c8c67a17ab8c532b97f477d77b`.

Reproduction from `packages/pijl-silicon`:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
  uv run --no-project --with numpy python \
  oracle/gf180_liberty_pex_control.py --work /tmp/gf180-c03e-final \
  --json /tmp/gf180-c03e-final.json
```

Return code 0 means both real simulations produced evidence, not timing
agreement.  The shipped control exactly reproduces delays
`109.16185714044301`/`138.6236840385459` ps and signed 30--70 output slews
`-52.89761633099972`/`73.53706416099338` ps.  The PEX simulation completes,
but crossing analysis is explicitly incomplete: fall 90% (1.62 V) is absent
from the historical 300 ps window.  In rise/fall windows its output ranges
are `0.109498076..2.05847441` V and `-0.262736484..1.43206449` V,
respectively; fall ends at `1.43206449` V.  PEX deck/log SHA256 values are
`fa07d813d3a3450b33f0b381ecc69e922a6f7850bf2ea82555a1e9bd2efc2af1`
and `8ae336432f0fe8a25de8efb7f54a6e45ffe37d26da96ecabab7290ee73eb9464`;
the generated report has SHA256
`475913277663ea6dde3e872c8916beea252e9d278c979c9d4aabfbc4a469022f`.

**Disposition:** the junction-bearing layout view does not provide a clean,
source-faithful explanation or replacement for the Liberty residual under
this bounded stimulus.  Its non-monotonic/incomplete ideal-load response is
retained as diagnostic evidence, not normalized into a number or used to fit
load, stimulus, devices, thresholds, or tolerances.  The pinned upstream
metadata still contains released tables but no characterization campaign, so
the concrete Liberty-generator semantics remain unproven.  Smallest next
owner: upstream GF180 library maintainer/proctor must supply the foundry
characterization recipe identifying transistor/PEX view, source waveform,
effective load, and measurement definitions.  Keep all six GF180 sta036f
metrics RED until then; no further oracle fitting is justified.

## OQ-027 update — non-GF installed-subckt selection repaired; `.cdl` preflight remains RED (oracle/624a)

On current main `6f8762203d9ebcd3c5bc8f51e4c7e5ac4cd67423`, both
`sky130` and `ihp-sg13g2` inverter-v2/seed-0 runs reproduced the handoff's
`ValueError: installed cell ... not found` after successful routing and pijl
extraction. `_selected_subckt` had raw-regex literals `\\s` and `\\.` rather
than the intended whitespace and literal-dot expressions. The repair changes
only those two regexes. Focused synthetic controls cover case-insensitive
SPICE declarations, leading whitespace/tabs, exact cell-name boundaries,
unterminated and absent subcircuits; direct non-GF tests select the real
installed `sky130_fd_sc_hd__inv_1` and `sg13g2_inv_1` sources without copied
or header-rewritten subcircuits.

The unchanged end-to-end commands were rerun from `packages/pijl-silicon` as:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with scipy \
  python oracle/routed_connectivity.py FAMILY \
  --design designs/inverter/v2/FAMILY.json --seed 0 \
  --work-dir $XDG_CACHE_HOME/oracle624a/post/FAMILY/connectivity \
  --json $XDG_CACHE_HOME/oracle624a/post/FAMILY/report.json
```

Both now pass installed-subckt selection, route with zero unrouted nets and
extract two devices (sky130 six ports, IHP four), then exit **1** at a separate
existing netgen input preflight. Debian netgen-lvs 1.5.133 rejects the generated
`inverter.reference.cdl` suffix with `ReadNetlist: don't know type of file ...`;
neither positive nor negative comparison produces `comp.out`. Reports therefore
correctly retain `valid=false`, `positive.valid=false`,
`negative_control_detected=false`, and `comparison_log_present=false`; removed-
device preflight remains `valid=true` and `source_unchanged=true`. No LVS match,
mismatch completion, stage, parity, freeze, score or sign-off is claimed.

The smallest remaining oracle owner action is to use an installed-netgen-
accepted SPICE suffix for the materialized reference while retaining byte-
identical selected source and the same strict positive/final-mismatch controls.
That suffix correction is outside the regex-only repair. No PDK, product,
tolerance, protected artifact or prior OQ record was changed.

### Follow-up evidence — IHP child-VSS extraction and netgen suffix preflight (2026-12-18, oracle/8099)

**Scope:** independent oracle execution only.  No product, PDK, model,
tolerance, fixture, score, protected artifact or acceptance criterion was
changed; no stage, parity, freeze or sign-off claim is made.

On the preserved extract/2d55 IHP evidence, raw Magic `inverter.ext` has
SHA-256 `c3961bfb011a73bcadc38300f75ad8215bc788e245ce66318325245362203c96`
and records the physical chain

```
merge "sg13g2_inv_1_0/VSS" "sub!" -49.9209 ...
merge "sub!" "VSS"
```

but no direct child-VSS/top-VSS `merge`.  Four independent scratch execution
controls were run with the same installed Magic 8.3.715 and IHP startup, from
`packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks PYTHONPATH=src:oracle uv run
--no-project --with numpy --with scipy python` and caller-provided scratch
workspaces under `$XDG_CACHE_HOME/oracle8099`:

* `extract do aliases; extract all; ext2spice lvs; ext2spice` produced the
  byte-identical `inverter.ext` hash above (`aliases-ihp/physical/work`).
* A second in-place `extract all` after `ext2spice` produced the same hash
  (`reextract-ihp/inverter.ext`).
* `extract do unique; extract all` produced the same hash
  (`unique-ihp/inverter.ext`).
* `flatten flat_inverter; load flat_inverter; extract do local; extract all`
  produced `flat_inverter.ext` SHA-256
  `fa328202fdd51e6a3dd8f86551f5d645d82b9b453659218d1dabb491c4de6455`.
  It emitted only `equiv "VSS" "sg13g2_inv_1_0.VSS"`, changed hierarchical
  slash names to dots, and omitted all six coupling records; adding
  `extract do aliases` before this flattened extraction was byte-identical.

Thus none of these source-level controls is a valid fix for retaining the
original coupling evidence and a direct VSS identity.  They were not retained
in oracle code.  The smallest remaining owner is the Magic `.ext` alias
consumer: it currently rejects this real two-hop physical merge chain instead
of retaining/transitively resolving it.  Any repair must preserve independent
source identity, ambiguous names, and fail-closed behavior; pijl must not
synthesize a direct merge or guess names.  This is not a Magic DRC/LVS failure:
the preserved physical positive remains DRC-clean/LVS-unique and its negative
is detected.

**OQ-027 generated-.cdl diagnosis and scoped oracle invocation correction.**
The installed `netgen-lvs` is Debian `1.5.133-1.2`.  The same reference bytes
(SHA-256 `a438a5cfd88cd576918ae3eca3b8ae0ba89878d401591ec6b9564a5f784af594`)
were materialized under different scratch suffixes, without editing their
contents.  `.cdl` failed before LVS with `ReadNetlist: don't know type of file`
and no `comp.out`; `.spc` and `.spice` were parsed as SPICE and produced
`comp.out`; `.sim` was parsed as IRSIM `.sim`, rejected `.subckt`, and produced
no `comp.out`.  This is a suffix-dispatch invocation issue, not a netlist or PDK
incompatibility.  The oracle now names the exact generated positive and
removed-device references `.spc`; it does not rewrite either circuit or alter
any netgen predicate.  The physical ladder's generated flattened reference is
also named `.spc`.  Its existing long-path symlink invocation still uses
`.cdl` and needs the same suffix-only correction by its oracle owner.

Final focused controls:

```sh
cd packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONPATH=src:oracle uv run --no-project \
  --with numpy --with scipy --with pytest python -m pytest -q \
  tests/test_oracle.py::RoutedPijlNetgenConnectivityTests
# 5 passed, 2 subtests passed
```

Final exact IHP end-to-end command:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src:oracle uv run --no-project \
  --with numpy --with scipy python oracle/routed_connectivity.py ihp-sg13g2 \
  --design designs/inverter/v2/ihp-sg13g2.json --seed 0 \
  --work-dir $XDG_CACHE_HOME/oracle8099/final-ihp/connectivity \
  --json $XDG_CACHE_HOME/oracle8099/final-ihp/report.json
# exit 1 (strict RED retained)
```

Fresh routed GDS SHA-256 is
`6142feb4bbd1e98c0ca4722e15c9f6f09cae1a120faa193f81565d54c21cebe1`.
Positive netgen now completes with `Circuits match uniquely.` and `Netlists
match uniquely.` and `comparison_log_present=true`, but correctly remains
`positive.valid=false` and `connectivity_match=false`: its strict pin identity
has `out` versus `y **Mismatch**`.  The unchanged one-device removal control
has `mismatch_valid=true`, explicit `Netlists do not match.`, no `Not checked`,
`negative_control_detected=true`, edit preflight `valid=true`, and
`source_unchanged=true`.  Its SHA-256 is
`334b8660a4d74699a30b799eb599da6240f9f6550727f474e32bea5781fde608`.
The final report therefore remains `valid=false` and the command exits 1.
The smallest remaining positive owner is the product/reference top-pin
identity (`out` versus extracted `y`), not netgen suffix dispatch; this record
does not claim that the wrapper should be renamed or that either name may be
ignored.

## OQ-027 update — IHP reference wrapper pin identity corrected; sky130 supply identity is a separate product RED (oracle/388b)

Wake705 bounded assignment, exact main parent
`8d31e93fc5dc589d81774f24b6196697cb575eea`.  The IHP out-vs-y RED was
reference-owned: `oracle/routed_connectivity.py` hardcoded wrapper terminal
`out` from the generic `physical.pin_map` `out:Y` alias, while the design
source declares top output `y` and its explicit net drives `y` from cell pin
`Y`.  The installed `sg13g2_inv_1` declaration is `Y A VDD VSS`.

Exact before command (from `packages/pijl-silicon`):
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle uv run --no-project --with numpy python oracle/routed_connectivity.py ihp-sg13g2 --design designs/inverter/v2/ihp-sg13g2.json --seed 0 --work-dir <work> --json <report>`
exited 1 with `valid=false`, `connectivity_match=false`,
`negative_control_detected=true`, positive unique circuits/netlists but
`out | y **Mismatch**`; GDS
`6142feb4bbd1e98c0ca4722e15c9f6f09cae1a120faa193f81565d54c21cebe1`, pijl SPICE
`9a818c925c96051789ccfbd07409f1df41c3110e7328740feba11e82a0b0ce55`, ports
`['VSS','VDD','y','a']`, two devices.

Reference-only repair: the wrapper now derives signal identity from the
design's declared `inputs`/`outputs` and explicit driver/load nets and the
installed child declaration, fail-closed (unbound, ambiguous, undeclared or
missing identity raises; no case-folding, no product rename, no tolerance or
LVS predicate change).  `physical.pin_map` is still validated but its generic
`out` key is never emitted as a top terminal.  Explicit per-family supply
bindings are recorded in `reference_provenance.pin_identity`; GF180 still uses
the unchanged `routed_lvs.materialize_reference`.  Added positive identity
controls (Y->y, A->a, no `out`, wrapper/provenance) and negative controls
(unbound, ambiguous second output, undeclared `out`, missing design source).
Non-slow oracle suite: **132 passed, 27 deselected, 11 subtests passed**.

Identical after command exits 0: `valid=true`,
`connectivity_match=true`, `negative_control_detected=true`,
`pin_mismatch_reported=false`, `missing_pin_reported=false`,
`not_checked_reported=false`, `lvs_done=true`, wrapper
`.subckt inverter a y VDD VSS` / `X_i_0 y a VDD VSS sg13g2_inv_1`, with
**byte-identical** GDS and pijl SPICE hashes above.  The removed-device
control still completes with explicit `Netlists do not match.`  GF180 rerun
also remains valid with unique connectivity and a detected removed device
(GDS `ca102e5bd178…`, SPICE `c8c0a5a5a259…`).

Separate preserved RED, not weakened or aliased away: the same command for
sky130 still exits 1.  The reference wrapper is now correctly
`.subckt inverter a y VDD VSS` /
`X_i_0 a VSS VSS VDD VDD y sky130_fd_sc_hd__inv_1`, but fresh pijl extraction
emits six distinct ports `['VGND','VPWR','Y','A','VNB','VPB']` (GDS
`d882c31e765b4383279c607e8e8672405005f318e08eadd255ad1daa5286d814`, SPICE
`d590351f0bf9a8cc1b6ffe7049763b033b317c7c4710d661f405d2cb6e83fcfd`).
Netgen reports 4 vs 6 nets, no matching VPWR/VPB nets, and explicit mismatch;
the removed-device control remains valid.  This is a product extraction
supply-net identity question for the extraction owner, not permission to
equate well/supply nodes in the reference.  No stage/parity/freeze/score or
sign-off claim.

## OQ-027 update — exact-main GF180 half_adder physical RED has a raw-EXT rail-short cause (oracle/fd24)

Bound to exact main `efa9194a631d6a6efe858fec35a16ad9f4d889ed` and read-only
`PDK_ROOT=/opt/pdks`, the checked-in real GDS (SHA-256
`4ee04aeabaa2d52613b0da55b356fff52db43bf3ba8d4328c83404ddf1a39033`) and
routed DEF (SHA-256 `75682dda9553ba91f29a9fc830e7f262caa95d9006262a58d129f817a04f614a`)
were replayed with the preceding OQ-027 command and a fresh evidence directory.
Before adding the diagnostic it again returned rc=1: Magic `drc(fast)` = 20
(one overlap, 13 M1.2a, six M1.1), `lvs_match=false`, and
`negative_control_detected=true`. The fresh flattened Magic extraction is
byte-identical to the retained `physical/top_magic_extract.spice` (SHA-256
`39bed2906743c7aa0839bd029f7170358b4a7a66d38fb6829e70306236475114`).

Magic raw `.ext` observations identify a **physical power/ground short**, not a
netgen pin-order or tolerance issue. `half_adder.ext:120-121` records
`xor2_1_0/VSS <-> and2_1_0/VDD` and `and2_1_0/VDD <-> VSS`; `xor2_1_0/VDD`
is separately joined to top `VDD`, while `and2_1_0/VSS` stays instance-local.
Netgen independently shows equal device counts (16 each) but 14 physical nets
versus 16 reference nets and opposite supply fanouts. This historical GDS
predates main: its `and2 FS` / `xor2 FN` instances were written by the old
orientation table (`FN=(180°,mirror)`, `FS=(0°,mirror)`), which reverses those
cells' VDD/VSS vertical placement. Main already has the source correction
`FN=(0°,mirror)`, `FS=(180°,mirror)` from `2d2eef67`; this investigation did
not alter product geometry or declare the new table sufficient.

Current-main half_adder cannot yet provide a replacement physical GDS: exact
main place returned rc=0, then route returned rc=1 with
`net __port/half_adder/1/0 cannot reach its terminals ...` before routed DEF,
GDS or route JSON. Thus the owner-specific disposition is (1) old-GDS cause:
the already-corrected route GDS reflection table; (2) current-main blocker:
upstream route pin-reach/terminal access, for the route owner. No product,
fixture, tolerance, PDK, score or sign-off change was made.

The bounded oracle repair adds `magic_ext_connectivity.py`, a fail-closed
parser/union-find over raw hierarchical Magic `merge` records (including quoted
Magic 8.3 names), reporting named power/ground components and exact source
lines. `physical_lvs_ladder.py` now retains that diagnostic as an independent
RED alongside DRC/netgen; it never treats the diagnostic as LVS or converts a
failure into a pass. Focused controls cover this real merge chain, no-short and
opposite-rail controls, missing/malformed input and summary preservation.

## OQ-017 protocol-boundary disposition — frozen GF180 extracted-STA 30/70 script requires outside review (oracle/1d29, Wake1562)

This append-only note records a protocol/provenance question, not further
OQ-017 diagnosis and not a change to the authorized OQ-017 skip, official
comparison, numerical results, tolerances or RED dispositions. The 2026-12-16
proctor directive remains binding. Inspected main was
`4e514cb532bea64f887743a132ab43239dc410f8`.

The outside lanternfly `PROCTOR SIGN-OFF: oracle` entry froze all of `oracle/`
and its fixtures at `b1a4ecb0cf9473715695f7e98722979fe22a6fa2`. On the
inspected main, `oracle/extracted_sta_ngspice.py` still has exactly the frozen
Git blob `313577d33b5c62dfd1bbc498f01cd9ce33521553` and SHA-256
`037aeb300245c380ffc99739aef036a52afceb711405a2f1edeb492bbe763632`.
The complete `oracle/` tree diff from the freeze revision is empty. The signed
review manifest identifies the same hash and classifies the script as a
GF180/ngspice diagnostic, not the official cell-arc comparison or acceptance.

**Disposition:** this script is frozen; no in-place source-threshold repair is
authorized. Its fixed physical 30/70 measurement and the unchanged
`max(5 ps, 10% of reference)` comparison are preserved. A versioned
source-Liberty-threshold successor, or any replacement of the frozen
protocol, requires a new outside lanternfly/proctor decision. This note does
not request or imply that a separately observed IHP 20/80 diagnostic can erase
historical 30/70 failures or be transplanted into the GF180 script.

Full evidence and the minimum fail-closed contract for any separately
authorized successor are in
`evidence/oracle/WAKE1562_EXTRACTED_STA_SOURCE_THRESHOLD_DISPOSITION.md` and
its JSON companion. No oracle source/fixture, PDK, tolerance, test, SKIPPED
entry or product code was changed; no fresh oracle simulation was run and the
parked GF180 `inv_1 output_slew` case was not reproduced. No new freeze,
stage, parity, convergence, RV32E, score or sign-off claim is made.
