# Wake1598 sta/28ef bounded current-main disposition

EVIDENCE-ONLY / NOT READY. This note makes no stage, parity, convergence,
freeze, RV32E, score, readiness or sign-off claim. It changes no product,
test, tolerance, threshold, oracle, fixture, design, PDK, score, SKIPPED or
RUN-LOG content. The parked GF180 `inv_1` output-slew case was neither run nor
diagnosed. The documented IHP extracted output-slew residual was not replayed.

## Base and reviewed handoffs

The worktree started at exact main
`023c9ef26819a6820b515b2660823fb3fe46f615`. The full BRIEF and CONTRACTS were
read before work. Reviewed historical tips were sta/d1e8
`d029ebcaa7f02c87d780347631447b5e56b0e941` plus its expanded evidence commit
`f39484c83725d6b801a3d00d788932bba33fa73a`, sta/ae3c
`ddda87bda39d3fb7c0207d2e0e09c57d57ce4ea2`, and sta/497f
`70c47a7176b8492716dd4a4d5bf173e510c5e61b`.

The d1e8 handoff records a source-domain IHP diagnostic whose historical
30/70 comparison remains RED and whose separate 20/80 control passes. It
assigns the unresolved measurement protocol to the proctor/oracle owner; it
does not establish a new STA source-model correction. The ae3c change only
exposes the existing Liberty slew domain in JSON. The 497f change binds the
IHP control to corrected extraction provenance without changing waveform
values. None justifies another threshold-probe replay.

## Current-main bounded owned selection

All commands ran from `packages/pijl-silicon` with
`PDK_ROOT=/opt/pdks PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1` and
`uv run --no-project --with numpy --with pytest python -m pytest -q
-p no:cacheprovider`.

1. Non-slow owned selection:

   ```sh
   tests/test_sta.py -m 'not slow' -k 'not output_slew and not gf180_inv_extracted' --tb=short
   ```

   Result: **33 passed, 52 deselected in 28.61 s**, exit 0.

2. Slow owned selection:

   ```sh
   tests/test_sta.py -m slow -k 'not output_slew and not gf180_inv_extracted' --tb=short
   ```

   Result: **45 passed, 40 deselected in 90.47 s**, exit 0.

3. Independent-control subset (the quoted OpenSTA chains/register loop plus
   the minimum-arrival hold control):

   ```sh
   tests/test_sta.py -k 'gf180_two_inverter_chain_matches_independent_opensta or gf180_register_loop_matches_independent_opensta or real_two_inverter_chains_match_independent_opensta or minimum_hold_uses_earliest_arrival or worst_hold_constraint' --tb=short
   ```

   Result: **3 passed, 82 deselected in 26.98 s**, exit 0.

The quoted independent OpenSTA controls remain green: GF180 two-inverter
chain, GF180 register loop, and sky130 two-inverter chain. The minimum-arrival
hold control is also green. No still-open non-forbidden graph, delay, slew or
constraint defect with a fresh reproducible oracle/control mismatch emerged
from this bounded selection.

## Oracle lookup bound and disposition

There is no `sta`/`opensta` executable on PATH in this worktree. A bounded
attempt to obtain a public OpenSTA artifact found release metadata but no
release binaries, and the unauthenticated nightly-artifact URL returned 404.
No result from that failed lookup is used as timing evidence. Existing
checked-in independent controls were not replaced with self-derived expected
values.

Accordingly there is no source-faithful product correction to submit for
accept. STA product and `tests/test_sta.py` are byte-identical to the starting
main; the only branch delta is this additive evidence note. A future
investigation needs a genuinely new source-model hypothesis and an
independent same-design control, not a tolerance change, probe fitting, or
repetition of the documented slew protocol checks.
