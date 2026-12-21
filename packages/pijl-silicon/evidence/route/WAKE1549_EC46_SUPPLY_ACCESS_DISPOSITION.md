# Wake1549 route/ec46 synthesized supply-access candidate disposition

**EVIDENCE-ONLY NOT READY.** The only tested production correction was measured
and rejected. Final owned product/tests are restored byte-identically to main
`d82a2f775c1bce030eaaa283f664b60348e92f74`. No Magic, stage, parity,
convergence, freeze, score or sign-off claim. No f073/90fe search or parked
GF180 series was replayed.

## Exact candidate and controls

WIP commit `582c83cc39` changed only `route/supplies.py` and
`tests/test_route.py`. For a missing external POWER/GROUND port, it retained
the natural widest-rail access when clear; otherwise it selected the nearest
same-edge/same-layer coordinate with default-width-plus-spacing separation
from existing boundary ports (lower coordinate on an exact tie). It did not
move a placed pin, cell terminal, net connection, check, PDK or fixture.

The focused real-sky130 regression passed: VGND remained `(met1,0,5440)`, all
source signal ports remained unchanged, and VPWR moved from its natural
`(met1,0,10880)` to `(met1,0,10020)`, exactly 560 DBU from `a`. The complete
non-slow candidate suite was **66 passed, 25 deselected in 21.01s**.

The unchanged production default probe was run from `packages/pijl-silicon`
with `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1`,
`OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`, `PROBE_ITERS=2`, and
`evidence/route/_wake1323_f9ea_probe.py`. A repeated candidate run additionally
set `PIJL_NEGOTIATION_STATE=evidence/route/wake1549_ec46_candidate_i2.pkl` and
`PROBE_OUT=evidence/route/wake1549_ec46_candidate_i2.jsonl`.

| candidate | physical overuse | directed pairs | resource overuse | route seconds |
|---|---|---|---|---:|
| retained main control, 90fe | 24 -> 8 | 12 -> 4 | 0 -> 0 | 23.225925471 |
| rejected first run | 16 -> 16 | 8 -> 8 | 0 -> 0 | 21.682406189 |
| rejected checkpointed run | 16 -> 16 | 8 -> 8 | 0 -> 0 | 21.574089426 |

This is worse than the retained best. Commit `3c76037d55` preserves the WIP
history and the two raw final files; it is not a product candidate.

## Inspected final conflict and source-level reason

The candidate state has four duplicate directed reports between
`__port/half_adder/1/0` met1 `(0,10440,2440,10720)` and VPWR at `x=1380`:

* VPWR `(1240,9880,1520,10680)`;
* VPWR `(1240,10400,1520,11020)`.

The generated port moved, but the negotiated VPWR tree still has two vertical
met1 attachments from its cell/source-track access toward both the old natural
rail row and the new external row. Input `a` now takes a longer horizontal
lead-in and crosses their spacing regions. Thus isolated port-to-port spacing
is insufficient: it does not model or coordinate the complete generated
supply-tree geometry. Retaining this edit would only trade one conflict shape
for a worse one. The candidate test was removed with the candidate; restored
non-slow verification is **65 passed, 25 deselected in 20.95s**.

## Next single actionable experiment

Do not repeat port-row shifts, permutations, scalar cost changes or local met1
splits. A future narrowly scoped correction must jointly choose the synthesized
external VPWR access and its cell attachment topology, then measure the exact
complete emitted candidate set with the unchanged physical/resource and final
strict gates. Specifically, prevent an unnecessary second vertical VPWR
attachment to the obsolete natural rail row when a synthesized external access
is relocated; derive that topology from actual generated supply connectivity,
not net names or this design's coordinates. Compare old and new complete-set
pair/overuse/resource counts and preserve every currently routing design.
Without that additional algorithmic direction, no supply-access correction is
justified.

## Integrity and raw hashes

Final restoration check:

```
git diff --exit-code d82a2f775c1bce030eaaa283f664b60348e92f74 -- \
  src/pijl_silicon/route tests/test_route.py
# exit 0
```

SHA256:

* restored `src/pijl_silicon/route/supplies.py`:
  `852b831ad3590d5e1857e47028b707fab4b03083ce5914ffee108b5c7b86934a`;
* restored `tests/test_route.py`:
  `7aad3445f39d3f09b12a8aa58736b133157cb924273d243d3bf124d7aba5c819`;
* candidate JSONL:
  `33f44ec5871c3c2344e597cd6aef68aec3dacbdccbd1c0947f3f5e457bfeefa0`;
* candidate pickle:
  `d5945f44002ac416e1992cfedc66841348fd3054cd96125f786053590377f55e`;
* restored test stdout:
  `971520440570c296720318b3def2c2f5bafdee02d6735a0c723fa85f5aa5df4b`.

The raw stdout for the checkpointed candidate is the three JSON records in
`wake1549_ec46_candidate_i2.jsonl`; the final status remains FAIL.
