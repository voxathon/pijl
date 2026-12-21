# Wake1616/1618 — signed RV32E v3 GF180 route vertical slice

**Disposition: PRODUCT INCREMENT / ROUTE NOT READY.**  Base main is
`0a532bc6a78e32b9fa6639e83ef0b5e77b1e86aa`; first checkpoint `80fa68192f`.
This is not an RV32E benchmark or a PROCTOR sign-off.

## Inputs and exact command

The public deterministic baseline driver regenerated the signed placement.
`placed.def` is 3,079,797 bytes, SHA256
`320d39e995f646bb7f9e71f4ec6b5567caabd876db7a5509e0bfc7caecec6bad`,
identical to route/2018 and run197e.  Generic and macro SHA256 values are
`49735e8d45a121e56fa00539d45bbecd1ef06a09fee1303c24f6ffed399d7784`
and `7f98a4fbc23719456ecbfdc7924f7cd713f09dc12f72bd091cb624149a868fec`.
The expanded design has 18,431 cells and 27,141 DEF nets before supplies.
Placement took 38.051957353 s and reports all validity categories zero.

Run from `packages/pijl-silicon`; exact commands are in `COMMANDS.txt`.
The driver output is in `driver.stdout`, `status.json`, and `route-error.txt`.
`PIJL_NEGOTIATION_NET_LEDGER=1` was enabled.  The driver imported the same
public `place` and `route` entry points; no frozen input or design was edited.

## Numeric outcome

* total: **383.847275935 s**; placement: **38.051957353 s**;
  route call to terminal-identity rejection: **329.692172529 s**.
* requested iterations: 2.  **Completed iterations: 0.**  The error occurs
  while constructing the first candidate net, before a routed result or
  negotiation reporter invocation; `route-calls.jsonl` and
  `iterations.jsonl` are empty.
* physical overuse: **unmeasured**; directed pairs: **unmeasured**;
  resource overuse: **unmeasured**.  No routed DEF, GDS, DRC or LVS result.
  Zero values are deliberately not fabricated and there is no convergence
  claim.

First blocker, verbatim:

```
terminal ('rv32e/445[0]', 'Q') belongs to nets __place_q_feedback/rv32e/445[0] and __port/rv32e/50035/0
```

An independent scan of the signed DEF found **3,117 duplicate terminal/net
ownerships** (`terminal-duplicates.json`).  The same Q terminal also belongs
to `__port/rv32e/50214/0` and `__split/rv32e/446/0`; its D terminal belongs to
both the feedback net and `__split/rv32e/49219/0`.  Fresh public placement
reproduces the two-pin feedback-net source record in
`source-terminal-identity.json`.  This is an upstream placement connectivity
model defect, not permission to merge distinct physical nets or suppress the
router check.  `place/engine.py` remains untouched for its owner.

## Narrow tested product correction

Initialization profiling showed route/2018's grouped supply-short sweep at
146.402015519 s.  Restoring only the packed rectangle-tree measured
99.791504336 s.  A phase-local breakdown attributed rail construction to
147.790136537 s and the exact pair predicate to 3.950867400 s under cProfile.
Further inspection found repeated whole-DEF semantic view reconstruction:
`document.nets` and every net connection view were rebuilt per supply cell.

`route/supplies.py` now accepts an optional explicit initialization cache;
the public route initialization shares one semantic net/terminal snapshot
between explicit supply synthesis and supply-short rejection.  Default direct
calls retain their behavior.  It also uses direct layer-index names and the
packed rectangle tree, retaining strict positive-area overlap and original
pair ordering.  This is a runtime correction only; it does not alter geometry,
connectivity or validation strength.

Focused cache and independent pairwise controls: **3 passed, 0 failed,
1.71 s**.  Full non-slow route controls: **66 passed, 0 failed, 25 deselected,
22.33 s**.  The broad `-k supply` attempt had one inherited unrelated failure:
`test_gf180_physical_pin_granular_access_keeps_vias_distinct` expects only
signal nets although the production route explicitly emits VDD/VSS; it was not
weakened.  No DRC/LVS control is claimed.

`rv32e_v3_gf180_seed23_runc4df_init/` preserves the numeric attempts, including
slow and timed-out candidates.  Those incomplete profiles are evidence, not
accepted speedups.  No binary profiler or pickle artifacts are included.

## Handoff

A different-role reviewer should ACCEPT the exact supply-cache/product commit
before integration.  The placement owner must repair terminal ownership at
its source and regenerate a valid signed DEF before this exact route can
produce an honest two-iteration physical/resource ledger.  Do not patch the
DEF or weaken the duplicate-terminal guard.

The standalone phase numbers above are from diagnostic drivers and vary with
machine load; the end-to-end public 2-iteration command is the authoritative
route outcome.  The initialization cache does not bypass or defer the terminal
identity rejection shown above.
