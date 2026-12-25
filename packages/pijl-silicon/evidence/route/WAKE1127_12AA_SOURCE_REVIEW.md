# Wake1127 bounded route/12aa source review

**Disposition: (c) UNPROVEN/HARMFUL — DO NOT MERGE OR REBASE.**
**Archive disposition: the dead `role/silicon-route/12aa` branch may be
archived after preserving this review and the two already-published evidence
files. Its unmerged source WIP must remain unmerged.**

Reviewed exact dead tip `ff29c26e443a4cff24a5a23bb0c3dc06f7a48329` and
source WIP `005f1da90a` (parent `a072212b0e6d6ee1d423842dfb0460f38d5fcf0d`).
Main `dd2aa5bed68812d4a428877917f20f4170b7bcd9` contains only the two
published evidence files. The route source and tests at that WIP parent are
identical to current main, so there is no later main route-source correction
to credit to this WIP. This is a bounded source review, not a merge or a new
convergence series.

## Why the WIP is rejected

The WIP adds all vertices of one stored prefix as zero-cost A* sources, but
retains the caller's old leaf as the scoring/acceptance key. `route_two` now
returns a path whose first point may be any added source. Immediately after
the new call, `_route_once` still executes:

```python
if trial[0] != source:
    continue
```

Consequently a shorter/legal attachment through any other vertex is silently
discarded, and the fallback may still choose the original leaf. The new
capability therefore cannot reliably implement the advertised all-vertex
attachment semantics. Preserving such a path without reconstructing
`trial_path`, `tree_sources`, and complete prior-via state would instead risk
an unconnected serialization, so removing that guard alone is not a valid
correction.

The same source loop repeats the multi-source A* once per `(source, candidate)`
pair even though each call already includes the entire prefix. This adds
redundant search work; it does not provide the consolidated source/target
state transition needed for a continuous-tree router. The optional
`anchor_points` / `terminal_points` parameters are unused by the proposed
caller. Existing two-pin tie-break and same-net-via controls never pass the
new `starts` or `prior_path` arguments and do not cover these semantics.

The later bounded state-difference experiment described in
`WAKE1121_12AA_BOUNDED.md` also remained RED and was reverted. Nothing in the
preserved WIP supplies measured before/after improvement that would justify a
rebased route increment.

## Reproduction on the exact WIP

The existing hard-geometry controls pass on WIP `005f1da90a`:

```sh
cd packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
uv run --no-project --with numpy --with pytest python -m pytest -q \
-p no:cacheprovider tests/test_route.py \
-k 'tie_break or same_net_via' --tb=short
```

Result: **2 passed, 81 deselected in 0.33 s**. This reproduces the published
control but, as noted above, does not validate the new arguments.

A one-layer, obstacle-free semantic control used a horizontal `met1` layer
(pitch/offset `1.0/0.0`, width/spacing `0.1/0.1`), unit `1000`, die
`(0, 0, 2000, 1000)`, old leaf `Point(0, 0, 0)`, alternate source
`Point(0, 900, 0)`, and target `Point(0, 1000, 0)`:

```python
route_two(start, end, (layer,), {}, 1000, die, {}, starts=(start, alternate))
```

Exact WIP result:

```text
[Point(layer=0, x=900, y=0), Point(layer=0, x=1000, y=0)]
accepted_by_wip_caller= False
```

The ordinary WIP call without `starts` still returns the full
`0 -> 1000` path. The exact parent source rejects the new keyword with
`TypeError`. Thus the focused control isolates the WIP's internally
contradictory acceptance behavior rather than an unrelated environment issue.

The focused real-design selection on the exact WIP tip was also rerun:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
uv run --no-project --with numpy --with pytest python -m pytest -q \
-p no:cacheprovider tests/test_route.py \
-k 'half_adder_orders_constrained_terminal_nets or full_adder_seed23' \
--tb=short
```

Result: **4 failed, 79 deselected in 175.61 s**. Half adder v1/v2 failed net
`__port/half_adder/1/0`; full adder seed23 ordinary/constrained failed net
`__port/full_adder/2/0`, and the joint-prefix case failed in its seed23 joint
branch. These are the preserved adder REDs, **not** the parked
GF180 ripple_adder_4/v2 seed23 PhysicalPresent series.

## Final file state

Both modified product files were restored byte-identically to current main;
no test was changed. The sole new change from this review is this evidence
file. No Magic/netgen run, parked-series replay, PDK edit, fixture/oracle edit,
append-only design/score/SKIPPED/RUN-LOG edit, readiness claim, or PROCTOR
SIGN-OFF was made. Any future tree-attachment work needs an explicitly new
algorithmic assignment, complete selected-attachment/tree-state semantics,
and focused before/after tests; this WIP should not be its starting patch.
