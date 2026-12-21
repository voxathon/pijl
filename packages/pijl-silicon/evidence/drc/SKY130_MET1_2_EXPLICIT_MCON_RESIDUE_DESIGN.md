# sky130 `met1.2`: explicit derived-MCON residue edges before plane construction

Status: single-owner pre-product design on main `50c1115c64`; NOT READY.
This continuation follows drc/85e0 `d84529aece`; it makes no stage, parity,
convergence, freeze, score or sign-off claim.

## Cause and one coherent source-faithful approach

The rejected stitched plane used only the transported MCON source tiles, whose
upper/lower bounds stop at y=4505/4675 while Magic's derived contact residues
reach y=4445/4735. Consequently the source tile set did not contain the edges
from which `DRCbasic.c:drcTile` can trigger and continue the cached spacing
cookies. This is missing source-plane topology, not a missing coordinate
heuristic or another candidate filter.

The sole new approach is to derive the contact image residues explicitly,
using the existing declared MCON contact/plane images and source-faithful
metal/contact type arithmetic, and insert those typed residue rectangles into
the local source plane **before** maximal paint/space tiles and stitch
neighbors are constructed. Then replay one `drcTile` FORWARD/REVERSE spacing
walk on that corrected plane, with the installed `areaCheck` corner/radial
clipping. No flat TT_SPACE enumeration, pairwise gap, stitched plane without
the added residues, cached-box predicate, or batch of heuristic variants will
be used. If the existing transported data cannot derive a required residue or
neighbor fact, the attempt will stop with that exact fact rather than infer
it from the expected boxes.

## Required success evidence

A retained candidate must emit exactly these five met1.2 boxes and no others:

```
[1680,4335,1895,4440] [1755,4335,1895,4440]
[1680,4505,1695,4580] [1695,4505,1755,4580]
[1680,4475,1755,4505]
```

It must preserve the existing exact five met1.6 boxes. The focused cached
sky130 control and the full non-slow `tests/test_drc.py` run must have no new
failure or changed deselection count. All work and probes are cache-only; an
exact five-box result alone is not a parity or stage claim.

## Untouched tests and protected material

No executable assertion, cached observation, fixture, per-PDK rule file,
score, skip, RUN-LOG, oracle, PDK or other protected artifact will be edited.
In particular `test_cached_sky130_met1_2_bothcorners_focused`, its five-box
assertion, and the met1.6 control remain untouched. No independent Magic will
be launched and no GF180 `inv_1` `output_slew` diagnosis or reproduction is
part of this work. Product changes will not be attempted before this note is
committed.
