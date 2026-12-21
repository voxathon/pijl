# Wake1594 bounded salvage disposition — NOT READY (evidence only)

No stage, parity, convergence, freeze, RV32E, score, readiness, acceptance, or
PROCTOR SIGN-OFF claim is made here.

## Exact baseline and scope

- Continuation branch: `role/silicon-place/62a5`, inherited from
  `role/silicon-place/fe74`.
- Salvage commit reviewed: `d987c7382cc32490b07c47f5b5f5034b28eb4bca`.
- Salvage parent / last coherent product baseline:
  `6f0370e48fedfbf2712d7300c1b1915a9355156a`.
- Main observed during this bounded assignment:
  `023c9ef26819a6820b515b2660823fb3fe46f615`.
- The salvage changed exactly one owned product file,
  `src/pijl_silicon/place/engine.py` (+203/-9): it removed the existing
  GF180/seed-23/two-cell assignment special case and added LEF pin/OBS
  intersection-based initial legalization and optimizer rejection.
- No test delta, evidence delta, or other file was present in the salvage.
  The inherited worktree was clean before this review.

## Observations and disposition

The inherited diff was inspected in full. It had no recorded test evidence and
was not treated as a valid candidate merely because it was coherent-looking.
The smallest requested focused regression was attempted from the salvaged
worktree using a fresh temporary venv (`numpy==2.5.5`, `pytest==9.2.0`):

```
cd packages/pijl-silicon && \
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
$XDG_CACHE_HOME/place62a5-venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_place.py -k 'gf180 and (legal or overlap)' --tb=short
```

Result: the bounded shell command timed out after 900 seconds without a test
summary. No pass/fail count is inferred from that timeout. No other placement
experiment or design replay was performed.

Because there is no successful focused regression, the salvage is **not a
TESTED READY candidate** and is not offered for different-role ACCEPT. Product
was restored byte-for-byte from the exact parent
`6f0370e48fedfbf2712d7300c1b1915a9355156a`; the historical salvage commit
itself remains unchanged for inspection. The only new repository content is
this pure-addition disposition. A future bounded attempt must establish a
working focused regression and demonstrate general legality without a
seed/design/cell-count special case before proposing another product delta.

No RUN-LOG, oracle, fixture, design, score, SKIPPED, PDK, routing, extraction,
or PROCTOR SIGN-OFF content was edited.
