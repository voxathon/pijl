# GF180 ripple_adder_4 seed-23 bounded handoff (30b2)

Evidence only. No routing correction is claimed. The starting evidence and
unchanged source are `a2d760fabbebe890f5d0cd5afac135486fff264d`, whose
source baseline is main `58e640f167164ddce2f87e9a3c20033d7b090f07`.
No Magic or netgen process was launched.

## Reproduced baseline

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`,
and `uv run --no-project --with numpy --with scipy`, the unchanged design
`designs/ripple_adder_4/v2/gf180mcu.json` was loaded and passed to
`place(process, design, seed=23, iterations=0).def_document()`.

- Git SHA: `a2d760fabbebe890f5d0cd5afac135486fff264d`.
- Real placement: 20 components, 29 nets, 13.309 s.
- The placed DEF was written to `$XDG_CACHE_HOME/route30b2/ripple4-seed23-placed.def`.
- Unchanged `_route_once` on a deep copy retaining only its first five DEF
  NETS statements failed closed at `__port/ripple_adder_4/1/3` ->
  `('PIN', 'a[3]')` in 372.107 s. This reproduces the preserved baseline RED.

Unchanged baseline regression:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest python -m pytest tests/test_route.py -q -m 'not slow' --tb=short
```

Result: 34 passed, 22 deselected in 36.87 s.

## Bounded general ordering experiments

A general alternate net order reserved every net containing a top-level PIN
before internal nets, then ordered those PIN nets by physical port track.
It was implemented without PDK/design/seed matching and retained the same
A*, obstacle, via and connectivity checks. Neither direction validated:

| experiment | result | elapsed s |
|---|---|---:|
| five-net prefix, descending port track | RED at `a[3]` | 119.497 |
| five-net prefix, ascending port track | RED at `a[1]` | 171.054 |
| all 29 nets, descending port track | RED at `b[3]` | 133.542 |

The ascending experiment also caused an IHP NAND2 non-slow regression
(1 failed, 33 passed, 22 deselected in 19.90 s), so it was abandoned.

Checkpoint `b5c3b22472` retained descending reservation only as a third
attempt after ordinary and constrained-order failure. Its non-slow result
was 34 passed, 22 deselected in 26.03 s. Because the full29 direct control
above remained RED, that experimental source was reverted; no ineffective
retry is shipped in the final handoff.

## Disposition

The final handoff has no product or test delta from `a2d760fabb`. The
original fail-closed evidence remains authoritative: net order alone does
not solve the prior-net-dependent terminal escape. A subsequent correction
needs genuine bounded rip-up/replan or a terminal-aware multi-branch tree,
with all prior terminals and foreign obstacles preserved. No design,
fixture, PDK, tolerance, skip, score, RUN-LOG or sign-off artifact was
changed. No DRC/LVS, stage, parity, freeze, RV32E or score claim is made.
