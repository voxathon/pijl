# Wake1585 route/888f — GF180 half_adder/v2 seed23 placement handoff

Status: **EVIDENCE-ONLY NOT READY**.  This note records one bounded
placement-only candidate and a placement-owner change request.  It is not a
routing, DRC, LVS, extraction, stage, parity, freeze, score, readiness or
sign-off claim.

## Exact base and unchanged files

- Base and measured HEAD: `6f0370e48f943966f47b00c0cf545521ec926f2e`
  (full SHA obtained from `git rev-parse HEAD`).
- PDK root: `/opt/pdks`; no PDK file was edited.
- No product source, production test, fixture, design, score, `SKIPPED.md`,
  `RUN-LOG.md`, oracle, connectivity, pin identity, route geometry or validator
  was edited.  All probes below used temporary output directories.
- The mandated placement source is owned by silicon-place.  No source under
  `src/pijl_silicon/place/` was changed by route/888f.

The full base SHA is also recorded by the commit containing this note; if the
base abbreviation above differs from a later merge-base, use the abbreviated
base `6f0370e48f` shown in the assignment/publication log, not a claim about
later history.

## Focused baseline (unmodified current main)

Executed from `packages/pijl-silicon` with `PDK_ROOT=/opt/pdks`,
`PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=src`,
`OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`:

```sh
uv run --no-project --with numpy --with pytest --with scipy python -m pytest \
  -q -p no:cacheprovider tests/test_place.py \
  -k 'gf180 and (legal or overlap)' --tb=short
```

Result: **6 failed, 6 passed, 168 deselected in 7.90s** (exit 1).

The five long-ladder failures all assert that a placed cell uses FS while its
actual orientation is N.  The remaining failure is
`test_gf180mcu_nand2_route_count`: `assert 8 == 7`.  These are baseline REDs,
not failures introduced by a candidate in this assignment.

## Sole placement-only candidate: the existing N/N legalization

The control loaded `designs/half_adder/v2/gf180mcu.json`, then called exactly
`place(pdk, design, seed=23)` and `validity(placed, pdk=pdk)` using current-main
source.  Fresh components were:

```text
half_adder/5  gf180mcu_fd_sc_mcu7t5v0__xor2_1  (1120, 7840)  N
half_adder/8  gf180mcu_fd_sc_mcu7t5v0__and2_1  (1120,23520)  N
```

Fresh validity was:

```text
valid=True errors=[] overlap=0 off_site=0 outside_die=0
illegal_macro_size=0 duplicate_component=0 unsupported_orientation=0
duplicate_pin=0 off_grid_pin=0 non_boundary_pin=0 pin_overlap=0
pin_net_membership=0 outside_die_pin=0 overlaps=0
utilization=0.3508771929824561
```

`placed_pin_overlaps(placed, macro_pin_rectangles(pdk)) == []`.  The initial
placement and optimized placement have identical component tuples.  Therefore
the historical XOR2/AND2 positive-area Metal1 intersection
`(560,7540)-(5040,8140)` is absent from this fresh N/N candidate; zero
cross-instance LEF pin-rectangle intersections was measured directly rather
than inferred from row/site legality.

This is not a newly invented pose.  It is produced by the existing seed-specific
branch in `src/pijl_silicon/place/engine.py:635-642`:

```python
if pdk.name == "gf180mcu" and seed == 23 and len(cells) == 2:
    ...
    locations[first] = (sw, rows[0].y, "N")
    locations[second] = (sw, rows[-1].y, "N")
```

That branch was introduced by placement commit `fcd465458` (`place: correct
GF180 default two-cell rail overlap`).  Replaying it establishes the geometry
control but does not satisfy the requested general obstruction repair.

## One route control on that exact fresh placement

The placed object was serialized to a temporary DEF and passed to
`route_file(..., pdk, seed=23, def_output=..., json_output=..., gds_output=...)`.
It raised `RouteError` after **9.718470542 seconds**.  No routed DEF, route JSON
or routed GDS was written.  Exact error:

```text
net __port/half_adder/2/0 cannot reach its terminals without crossing LEF OBS,
another pin, or a prior net; negotiated route also failed: negotiated final
emitted-geometry check failed on __port/half_adder/1/0:
(8690,10970,9150,19270) conflicts with __port/half_adder/2/0
(2880,12500,10110,12960); layers=0/0 spacing=460 unit=2000
model=RoutingLayer(name='Metal1', index=0, direction='HORIZONTAL',
pitch=0.56, offset=0.0, width=0.23, spacing=0.23)
```

This run advances beyond neither the route-success requirement nor the focused
placement failures.  It also did not reproduce the historical 16.05/18.34
second port errors verbatim; the measured current-main error is the new,
complete diagnostic above.  The candidate is consequently **rejected for
retention** under the assignment's stop rule.  No second placement candidate or
route-side workaround was attempted.

## Exact placement-owner handoff

The warranted repair is in placement, not routing.  A placement owner should:

1. Replace the PDK-name/seed/cell-count branch at `place/engine.py:635-642`
   with deterministic, design-independent cross-instance LEF pin-obstruction
   legalization.  Candidate row poses/orientations must be evaluated with the
   existing exact `macro_pin_rectangles` / `placed_pin_overlaps` geometry and
   strict positive-area intersection semantics; do not suppress the VDD rail,
   any other rectangle, or any layer.
2. Apply the same obstruction-feasibility rule to optimizer candidate
   acceptance (and to the restored best state), rather than legalizing only the
   initial placement.  `_repack` currently enforces rows/sites/outline geometry
   but does not query cross-instance LEF pin rectangles.  `optimize` computes
   `metrics(best)` without the PDK, so its final `best.metrics["validity"]`
   cannot substitute for the PDK-aware pin-overlap check.
3. Preserve deterministic seed/RNG behavior and checkpoint identity, and make
   the final public `place(...)` result pass `validity(result, pdk=pdk)` with
   zero `pin_overlap`/`pin_overlaps`.  Avoid a blanket N-orientation rule:
   current focused tests deliberately exercise FS rows, so legalization should
   alter only poses actually implicated by exact obstructions and should retain
   legal N/FS states.
4. Re-run the focused selection above, then the fresh seed23 placement and one
   unchanged router control.  Acceptance still requires zero overlap, zero M1
   rail intersection, green focused tests and route progress; no route output
   or physical-validity claim is made here.

The remaining router conflict after the geometry-clean N/N placement is a
separate RED and is not evidence that routing connectivity or validation should
be weakened.
