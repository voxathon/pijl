# sky130 met1.2 source-executable replay checkpoint

Status: EVIDENCE-ONLY, NOT READY; no product/test edit and no parity/stage/readiness/sign-off claim. Owner branch `role/silicon-drc/4b79`, design commit `57b1f5fa74`, parent main `0a532bc6a7`.

## Immutable input and control

The frozen `SKY130_INVERTER_0CC5/fresh/routed.gds` was read through the current source binding only. The focused command remains 1 failed, 169 deselected: `met1.2` is `[]` against the exact cached five; the same test's `met1.6` exact-five assertion passes. No Magic process, PDK edit, GF180 work, or fixture/design/score/SKIPPED/RUN-LOG edit occurred.

The relevant cached-region paint input has 20 maximal m1 tiles and 8 mcon tiles. Locally around the five errors, internal units (nm/5) are:

- bottom m1: `[0,420,736,888]` (display `[0,2100,3680,4440]`);
- m1 `[308,860,736,888]`;
- m1 `[293,895,351,901]`;
- m1 `[293,901,305,935]` and `[305,935,351,941]`;
- mcon `[305,901,339,935]`.

The five expected boxes are target intersections at m1 `[308,860,736,888]` and the four m1 tiles surrounding mcon. `drcMaskSpacing` sets `DRC_FORWARD | DRC_BOTHCORNERS`, plus the explicit reverse rule, distance/corner distance 28 internal units. `drcTile` clips every target in `areaCheck`; this is not a contact transport operation.

## Replay boundary established

A temporary C harness under `/tmp/met12src` (also copied to `$XDG_CACHE_HOME/met12src` because `/tmp` is per-command) contains the installed 8.3.717 `areaCheck` non-trigger/non-derived path, including exact clipped rectangle, all four radial tests and `int64_t` squared arithmetic, and the `drcTile` vertical FORWARD/REVERSE/BOTHCORNERS branch order. It compiles with `cc -std=c99 -O0`.

Initial execution attempts exposed an instrumentation-harness limitation: naïve point stitching of maximal space tiles does not reproduce Magic's canonical tile-plane stitches and caused invalid/out-of-plane searches. No product inference was drawn from those runs. In particular, an early apparent giant reverse constraint is a consequence of a maximal vertical source-space edge and is not itself evidence of a Magic error; only per-target `areaCheck` decides emission.

The next replay keeps `drcTile` and `areaCheck` unchanged but enumerates target maximal tiles overlapping each constraint, the exact semantic result of non-degenerate `DBSrPaintArea` independent of hint/search order. This avoids treating broken artificial stitches as DRC evidence. Every candidate and clear/empty/emit branch remains printed. The intended comparison is the exact set of clipped target boxes, not a count or DRCcontin approximation.

Existing focused tests and all product files remain byte-identical to main. No correction is authorized by this checkpoint alone.
