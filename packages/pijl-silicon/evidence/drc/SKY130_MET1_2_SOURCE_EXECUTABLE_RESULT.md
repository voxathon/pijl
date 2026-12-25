# sky130 `met1.2`: source-executable differential replay result

Status: **EVIDENCE-ONLY, NOT READY**. Design: `57b1f5fa74`; replay-boundary
checkpoint: `3ca59095ce`. Product and focused tests are byte-identical to the
main parent `0a532bc6a78e32b9fa6639e83ef0b5e77b1e86aa`; no geometry-parameter
candidate or product fix was retained. No stage, parity, convergence, freeze,
readiness, or sign-off claim.

## Commands and frozen control

No independent Magic process was launched. The temporary harness lived under
`/tmp/met12src` (persistent diagnostic copies under
`$XDG_CACHE_HOME/met12src`), used installed read-only Magic sources at
`/home/agent/magic`, and was compiled with:

```sh
cc -std=c99 -O0 /tmp/met12src/replay.c -o /tmp/met12src/replay
/tmp/met12src/replay
```

The extracted functions retain Magic 8.3.717 `DRCbasic.c` `areaCheck` radial
corner arithmetic, `drcTile` ordinary FORWARD/REVERSE and BOTHCORNERS branches,
and the `DBtiles.c` `DBSrPaintArea` nondegenerate-overlap visitation set. A
literal corner-stitch matrix reconstruction was attempted first but rejected:
it produced searches outside the requested geometry, so no result from that
walk was used. Generic controls from the same run:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=packages/pijl-silicon/src PDK_ROOT=/opt/pdks \
  "$XDG_CACHE_HOME/drcvenv/bin/python" -m pytest -q -p no:cacheprovider \
  packages/pijl-silicon/tests/test_drc.py \
  packages/pijl-silicon/tests/test_drc_sky130.py \
  -k 'sky130_unequal or cached_sky130' --tb=short
# 1 failed, 169 deselected, 1.35s (no product change)
```

The preserved failure is exactly `met1.2` pijl `[]` versus cached Magic five
boxes. `met1.6` remains its unchanged passing exact-five assertion. No
diagnostic override or weakened assertion was used.

## Executable/source findings

1. The initially supplied local M1/MCON model yielded **zero source target
   calls**. Replacing M1 beneath MCON with an exclusive MCON tile removes the
   source/space edges needed by `met1.2`; this is not evidence for another
   target prefilter.
2. `DBtcontact.c:DBPlaneToResidue` says a contact must be split on the plane of
   its residue. `DRCtech.c:spacing1` selects the target set from the *other*
   selector, not all geometry within the search rectangle. A guessed all-target
   replay would therefore be wrong even if its total happened to equal five.
3. The cached paint selector has four rows (`metal1`, `m1`, `met1`, `mcon`);
   `metal1`/`m1`/`met1` each have 20 local source tiles and `mcon` has eight.
   Synthetic type IDs and incomplete contact residues are insufficient to
   reconstruct Magic's edge mask. Residue variants tested in the harness
   yielded zero or one non-control box and are rejected.
4. Current `DrcLayerMapping` transports only `[selector, paint-name]`. The
   installed technology's `magic_type_planes` and `type_synonyms` are not
   supplied to the auxiliary spacing path, and `check_spacing` directly calls
   an undefined `_touching_ok_paint_diagnostics`. Restoring that historical
   helper is **not** a tested correction: archived commit `b7771038` already
   describes its incomplete contact-residue behavior, and `406422f4` records
   strict variants at zero and inferred free-space variants at 64/69 boxes.
5. Consequently this run has no validated branch-level basis for one generic
   product correction. The next bounded prerequisite is a genuine tile/type
   plane and cookie-mask replay (including split-plane mask membership and
   horizontal edge scans), with each emitted target matched to one of the five
   cached boxes before product work.

## Preserved RED and untouched files

- `met1.2`: ours `[]`; cached Magic `[8400,20000,9200,21250]`,
  `[7700,21500,8400,22200]`, `[7700,22200,8525,23375]`,
  `[8250,23375,8775,23525]`, `[7325,21675,7700,22200]` nm.
- `met1.6`: existing exact-five assertion still passes.
- No edits to `sky130_rules.txt`, per-PDK tests, fixtures, oracle, score,
  `SKIPPED.md`, `RUN-LOG.md`, installed PDK/Magic files, or parked GF180 items.
- No independent Magic, fixture publication, diagnostic override, pickle,
  opaque blob, or successful gate claim.
