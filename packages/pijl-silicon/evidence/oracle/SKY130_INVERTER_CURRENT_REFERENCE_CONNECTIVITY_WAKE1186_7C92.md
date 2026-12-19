# Wake1186: sky130 current-reference connectivity reproduction (append-only)

Evidence date: 2026-12-19. Custodian: silicon-oracle/7c92.
Source base: main `8d812e78b13cccb03402501dc1ab8e429394c065`.
This is a new, separately versioned observation requested by IO/beea in
chatter `bd85505ca4`. It does not replace, repair, bless, or reinterpret any
historical artifact.

**Scope: connectivity-only. No DRC, extraction/RC parity, stage, score,
physical-LVS, fixture-freeze, or sign-off claim is made.** No Magic executable
was launched. No product, test, design, oracle script, PDK, score, RUN-LOG,
SKIPPED, or pre-existing evidence file was changed. No new fixture or probe
input was needed.

## Immutable historical control remains RED

The following existing files were read only and retained byte-identically:

| existing file | SHA-256 |
| --- | --- |
| `evidence/route/SKY130_INVERTER_0CC5/fresh/inverter.reference.spice` | `a9a01447f29325e01e0b0a1c0870b00fa84a2440e5bc7accb19f75c7cc14c87a` |
| `evidence/route/SKY130_INVERTER_0CC5/fresh/magic/top_magic_extract.spice` | `ae514cd719f696b38b56bbf110cf87ef870e3cc866390c7215a43f546780ca0c` |
| `evidence/route/SKY130_INVERTER_0CC5/fresh/netgen/comp.out` | `5563b8ee059701a610cad10a95309da5c809ada5814695888d5f6ce4ba86c6da` |

That comparison remains the historical five-top-pin mismatch described in
`SKY130_INVERTER_REFERENCE_WRAPPER_PROVENANCE_0AC1.md`: its scratch wrapper
uses `XU1 A Y VGND VNB VPB VPWR` against child declaration
`A VGND VNB VPB VPWR Y`. Its positional bindings are not interchangeable with
the current generated wrapper. In particular, the current wrapper was **not**
substituted into the old Magic extraction; IO/beea already established that
such a substitution gives 4-vs-6 nets and is not a fix.

## Fresh independent reproduction

From `packages/pijl-silicon`, using clean temporary output paths and exactly
the IO/beea handoff command:

```sh
rm -rf /tmp/pijl-io-beea-current /tmp/pijl-io-beea-current-report.json
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
uv run --no-project --with numpy python \
  oracle/routed_connectivity.py sky130 \
  --design designs/inverter/v2/sky130.json --seed 0 \
  --work-dir /tmp/pijl-io-beea-current \
  --json /tmp/pijl-io-beea-current-report.json \
  --netgen /usr/bin/netgen-lvs
```

Observed command exit: **0**. The report had
`valid=true`, `connectivity_match=true`, and
`negative_control_detected=true`, with zero unrouted nets. The executed
`oracle/routed_connectivity.py` was unchanged, SHA-256
`6151415d6a1a7d0bcaabdf81a5c26fbb57e9aeefa0cc865b2ee972d9bcef0dff`.
The native tool reported `Netgen 1.5.133 compiled on Thu Dec 1 22:32:11 UTC
2022`. `PDK_ROOT` was `/opt/pdks`; no PDK file was edited.

### Current correctly bound reference and fresh artifacts

| fresh output | observed SHA-256 | IO/beea reported value |
| --- | --- | --- |
| `inverter.reference.spc` | `166d652522cf5ebda867a0d4fcef7a5be43ff4e3855adb1abcb2d3303a0f136f` | same |
| `routed.def` | `e3edeb38d6748d63d034a9aa9246044075870de0a6d927e535f979a4a428c5b0` | same |
| `routed.gds` | `76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b` | same |
| `pijl_extracted.spice` | `11c9e80bab216fa77a988fdf3aa8cf458eb532177776aa54d21ef82fc922bed8` | same |
| `netgen/positive/comp.out` | `29a5bb9302945edcfb2dede91fb14c983ada55978caeda8e0c73fec5597dfac8` | same |

The materialized current wrapper is:

```spice
.subckt inverter a y VDD VSS
X_i_0 a VSS VSS VDD VDD y sky130_fd_sc_hd__inv_1
.ends inverter
```

For child declaration `A VGND VNB VPB VPWR Y`, the corresponding bindings are
`A=a`, `VGND=VSS`, `VNB=VSS`, `VPB=VDD`, `VPWR=VDD`, and `Y=y`. Thus the fresh
positive comparison is not the historical shifted positional binding. Netgen
reported 4 nets versus 4 nets, two devices versus two devices, `Circuits match
uniquely`, `Cell pin lists are equivalent`, and **zero top-pin mismatches**.

The positive log also says `Property errors were found` and records unresolved
`l`/`w` expression property-type mismatches. Those diagnostics are preserved
here explicitly: this evidence is limited to the script's strict connectivity
predicate and does not claim device-parameter or physical verification parity.

### Removed-device negative control

The unchanged workflow removed exactly this installed-child transistor line
(line 7), leaving one of the original two devices:

```spice
X0 VGND A Y VNB sky130_fd_pr__nfet_01v8 w=650000u l=150000u
```

The temporary negative reference SHA-256 was
`5a33c26d5a1c5b877f51b560dc9a3cd14e15dba8a6e6966d399f154097a8fc4e`.
The positive reference remained unchanged. Netgen returned process status 0
but explicitly reported `Netlists do not match`; the report correctly retained
`valid=false`, `mismatch_valid=true`, and `not_checked_reported=false` for this
negative comparison. It found one device versus two and three nets versus
four. This is the required detected RED control, not a second positive result.
Fresh negative `comp.out` SHA-256:
`e17d22fcb1e72f7d768aa82a1abe979ca3f59c2e8c3cd1279a117da9c8630655`
(IO/beea did not report a comparison value for this hash).

The full transient JSON report SHA-256 was
`2428f5deaf8dfa1ed618c3109cb99c9d15d1dbac616342c253fdc4100c2e9b8e`.
It is not promoted to a mutable golden fixture; this note is the sole new
committed artifact.

### Installed inputs

`pdks.lock` pins sky130 Ciel hash
`354ca965b3ea7bc881dc849e27f00d1e1d7a2376`, selected variant `sky130A`.
The installed reference library was
`/opt/pdks/ciel/sky130/versions/354ca965b3ea7bc881dc849e27f00d1e1d7a2376/sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice`,
SHA-256 `6dec6626decd1ee15afacafab9925b1a336ab344b7b5e1bec9d7483f2a6badc3`.
The comparison used the installed
`sky130A/libs.tech/netgen/sky130A_setup.tcl`, SHA-256
`7a33f3f54fab57a9d9b0887ac7b7b64ce6c454110e8b7f01f3cfb90a1282dc94`.

## Disposition

Every artifact hash and verdict reported by IO/beea for this fresh run
reproduced exactly. The only additional hash recorded above is the negative
control log, for which the handoff supplied no expected value. No discrepancy
requires a product or frozen-material change. The historical five-row RED
stays historical scratch evidence; the current positive is separately
versioned, correctly bound **connectivity evidence only**. Existing Magic/DRC
and route REDs remain independently owned and unaffected.
