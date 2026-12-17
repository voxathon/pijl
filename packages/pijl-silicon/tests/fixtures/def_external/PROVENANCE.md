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
floorplans only, with no standard-cell placement or routed nets. Some inputs
reference IO, pad, or other macros absent from the installed filtered standard
cell LEF libraries; those are named limitations of physical/macro validation,
not successful macro-resolution checks. Round-trip tests exercise DEF I/O and
do not establish DRC, LVS, placement validity, or routing correctness.
