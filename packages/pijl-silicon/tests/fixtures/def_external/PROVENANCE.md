# OQ-014 external DEF corpus

These are third-party, read-only test inputs, not designs produced by
pijl-silicon. They were added after the outside proctor's explicit OQ-014
authorization (`swarm/inbox` message `1511bd0292`, 2026-12-17). The eight DEF
files listed in `manifest.json` are the complete vendored corpus. Their bytes
must not be regenerated, normalized, or edited; additions require a new
append-only entry and provenance.

## Fetch and integrity

The files were fetched without a working-tree checkout, using a partial clone
followed by `git show` for each pinned blob:

```sh
git clone --filter=blob:none --no-checkout https://github.com/The-OpenROAD-Project/OpenROAD.git <temporary-directory>
git -C <temporary-directory> show 6cfc71caed308df93d29c6af5e515e9d832be047:<source-path> > <destination>
git clone --filter=blob:none --no-checkout https://github.com/efabless/caravel.git <temporary-directory>
git -C <temporary-directory> show 27cbe49c90ba5362ad52c9968dd98e035c30c74f:<source-path> > <destination>
```

`manifest.json` pins every exact source repository, commit, repository path,
destination path, byte count and SHA-256. The tests check both the hash and the
exact file set so a missing, changed, or unrecorded fixture is an explicit
failure. Newline and trailing-byte spellings are those of the upstream blobs.

## Attribution and licences

* **OpenROAD**, The OpenROAD Project and contributors. Seven inputs come from
  <https://github.com/The-OpenROAD-Project/OpenROAD> at commit
  `6cfc71caed308df93d29c6af5e515e9d832be047`. OpenROAD is distributed under
  the **BSD 3-Clause License** (`BSD-3-Clause`); see the upstream `LICENSE`
  file at that commit and <https://github.com/The-OpenROAD-Project/OpenROAD/blob/6cfc71caed308df93d29c6af5e515e9d832be047/LICENSE>.
  These test-data copies retain this attribution; no OpenROAD source code is
  incorporated into pijl-silicon.
* **Caravel**, Efabless Corporation and contributors. One input comes from
  <https://github.com/efabless/caravel> at commit
  `27cbe49c90ba5362ad52c9968dd98e035c30c74f`. Caravel is distributed under
  the **Apache License 2.0** (`Apache-2.0`); see the upstream `LICENSE` file at
  that commit and <https://github.com/efabless/caravel/blob/27cbe49c90ba5362ad52c9968dd98e035c30c74f/LICENSE>.
  This test-data copy retains this attribution; no Caravel source code is
  incorporated into pijl-silicon.

The fixture licence notices govern the third-party inputs. They do not change
pijl-silicon's MIT licence.

## Scope and honest coverage limits

The per-file tests require preservation of every source token and comment,
semantic equality after write/re-read, and a second write byte-identical to
the first. They do not assert byte equality with the upstream input because
canonical DEF writers may legally change whitespace and statement layout.

This corpus supplements, and does not replace, the existing honest checks that
the installed PDK cell libraries themselves ship no vendor DEF. Only the
Caravel sky130 input is routed DEF coverage. The two IHP inputs are IO/macro
floorplans only, with no standard-cell placement or routed nets. The manifest names the exact installed LEF files and every unavailable macro.
Round-trip success is DEF I/O coverage only, never a macro-resolution pass for
an entry with missing macros:

* `openroad/grt/test/gcd_sky130.def`: 53 unique `sky130_fd_sc_hs__...` macros
  are missing; the installed standard-cell family is `sky130_fd_sc_hd`.
* `openroad/pdn/test/sky130_temp_sensor/4_cts.def`: custom macros `HEADER` and
  `SLC` are missing; all 26 sky130 `hd`/`ef` macros resolve.
* `openroad/tap/test/gf180/aes.def`: 38 unique
  `gf180mcu_fd_sc_mcu9t5v0__...` macros are missing; the installed family is
  `gf180mcu_fd_sc_mcu7t5v0`.
* `openroad/pdn/test/gf180_data/floorplan.def`: all nine referenced
  `gf180mcu_fd_io__...` IO/fill macros are missing.
* `openroad/pdn/test/ihp_tensorcore/floorplan.def`: all seven `sg13g2_IOPad...`
  and `sg13g2_Corner` macros are missing.
* `openroad/pdn/test/ihp_ethmac/floorplan.def`: SRAM macro
  `RM_IHPSG13_1P_256x48_c2_bm_bist` is missing.
* `openroad/drt/test/gcd_sky130hd.def` (23 unique macros) and
  `caravel/def/caravel_clocking.def` (68 unique macros) have no missing macros
  when both installed sky130 `hd` and `ef` LEF files are loaded.

No alternative-family name rewriting or macro substitution is performed.
Round-trip tests exercise DEF I/O and do not establish DRC, LVS, placement
validity, or routing correctness. The original PDK-vendor-empty checks remain
in `test_def.py` and are deliberately not changed by this external corpus.
