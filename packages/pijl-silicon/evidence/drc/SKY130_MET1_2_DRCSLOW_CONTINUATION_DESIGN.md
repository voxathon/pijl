# sky130 `met1.2`: `drcTile` continuation eligibility before target search

Status: sole-owner pre-product design on main `36a140072e`; EVIDENCE-ONLY,
NOT READY. No readiness, stage, parity, convergence, freeze, score or sign-off
claim. This is a new bounded continuation, not a repeat of the rejected
prefilter-only candidate.

## Cause and exact source question

The installed Magic 8.3.717 source is `/home/agent/magic` at
`2d29aa6a8c54efd5b146f0a47826a9c10341e43c`. The rejected source-prefilter
candidate retained individual target clipping but emitted 116 boxes, including
remote false positives. The missing decision is earlier than `DBSrPaintArea`:
`DRCbasic.c:drcTile` enumerates one left or bottom edge segment per maximal
source tile and its neighbor. It does not start a rule search at every
corner-extended coordinate pair.

For each edge, `drcTile` first skips a same-type synthetic edge and requires
positive edge overlap. For an ordinary FORWARD vertical edge, the top search
corner is extended only when either the left-side continuation tile changes
right-side type (`TiGetRightType(tpl) != TiGetRightType(tpleft)`) or the
right-side continuation tile changes left-side type (`TiGetLeftType(tpr) !=
TiGetLeftType(tile)`), and the left continuation's bottom type is in
`drcc_corner`. BOTHCORNERS independently applies the analogous bottom test.
The REVERSE and horizontal loops use the corresponding mirrored tests. These
continuation checks constrain `errRect` before the immediate-neighbor
full-cover rejection and before `DBSrPaintArea`/`areaCheck`.

The source comment “Make sure the edge stops” means that a continuation with
unchanged types on both sides extends the original edge; that endpoint is not
a new corner trigger. If one side changes, a corner exists, but it extends the
search only if the material on the search side at that endpoint is in the
cookie corner mask. The narrow candidate is to replay these exact maximal-tile
edge segments and endpoint eligibility decisions, not to treat every exposed
endpoint or every local tile as an independent trigger.

`DRCcontin.c:drcCheckTile` supplies the enclosing checkerboard/check clip and
invokes the interaction/basic check; its CHECK/ERROR plane continuation does
not itself create an ordinary spacing diagnostic. `triggered`/`trigpending` in
`drcTile` belong to paired DRC_TRIGGER/widespacing cookies. They must not be
confused with the ordinary unequal-set touching_ok spacing cookies at issue;
for those cookies the controlling suppression is same-type/overlap, exact
endpoint continuation/corner masks, then the full-cover neighbor fast reject.

## One coherent candidate and controls

Retain the previously audited typed MCON/m1/TT_SPACE plane, unequal-set
FORWARD/REVERSE BOTHCORNERS cookies, immediate-neighbor rejection, independent
per-target clipping, radial checks, and final deduplication. Add only the
source `drcTile` maximal-edge enumeration and continuation/corner eligibility
gate before each target search. No prefilter-only replay, global/remote target
filter, cached-coordinate predicate, pairwise-gap fallback, cell/hash special
case, or batch of variants is permitted.

New generic shared-engine controls will pin (1) unchanged two-sided
continuation does not create a corner extension, (2) a one-sided type change
with a non-corner material does not extend, (3) a one-sided type change with
corner-mask material does extend, and (4) target clipping still occurs only
after that gate. Existing sky130-owned tests are not edited.

## Required success evidence and stop condition

The unchanged cached routed-inverter control must emit exactly these five
`met1.2` boxes and no others:

```
[1680,4335,1895,4440] [1755,4335,1895,4440]
[1680,4505,1695,4580] [1695,4505,1755,4580]
[1680,4475,1755,4505]
```

It must preserve exactly the existing five `met1.6` boxes. Run the focused
cached controls, the new generic controls, and the complete non-slow owned DRC
suite without changing its inherited RED/deselection accounting except for the
focused cached assertion becoming satisfied. Exact cache reproduction alone is
not parity; product/test handoff still requires different-role ACCEPT.

If the candidate emits any additional or missing cached box, or regresses
met1.6 or non-slow controls, stop this approach, restore all product/test bytes
to their starting-main blobs, and commit only measured blocker/evidence. No
independent Magic is launched. The immutable observations, focused five-box
assertion, fixture, met1.6 control and all existing tests remain untouched;
only new generic tests may be added to the owned original test file. No
per-PDK rule/test, oracle, design, score, SKIPPED, RUN-LOG, PDK or other
protected artifact is edited, and no GF180 work is performed.
