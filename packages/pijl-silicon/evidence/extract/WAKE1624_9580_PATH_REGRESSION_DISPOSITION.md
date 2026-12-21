# Wake1624 bounded extraction regression disposition — 9580

EVIDENCE ONLY / NOT READY. This note records two test-invocation path failures;
it is not a stage, parity, convergence, oracle-freeze, benchmark or sign-off
claim. No independent Magic, netgen, ngspice or IRSIM run was made.

## Exact baseline and reproduction

Base: main `31b09d505194b4e3feda7401570cac3dc56d6161` (the audited main
`4d27e854dd74abf39643dce81ffc5c764c420ab0` differs only by three additive DRC
evidence documents). The two named non-slow tests are:

- `test_channel_well_ownership_requires_enclosure_not_edge_overlap`
- `test_magic_node_mapper_uses_exact_gf180_point_layer_and_preserves_partial_failure`

From the repository root, with
`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=packages/pijl-silicon/src:src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`,
the command

```
uv run --no-project --with numpy --with scipy --with pytest \
  python -m pytest -q -p no:cacheprovider -m 'not slow' \
  packages/pijl-silicon/tests/test_extract.py --tb=short
```

reproduces 57 passed / 2 failed / 28 deselected. Both failures are
`FileNotFoundError`, respectively for
`oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.gds` and
`designs/inverter/v1/generic.json`. Neither reaches the extraction predicate or
Magic-node mapper under test.

From `packages/pijl-silicon`, the equivalent command against
`tests/test_extract.py` passes: 59 passed / 28 deselected / 0 failed. The exact
focused pair also passes: 2 passed / 85 deselected / 0 failed.

## Classification and bounded correction

These are test fixture paths interpreted relative to the process working
directory, not recent extraction-product regressions. The physical tests were
introduced with package-relative string paths; later RC-tree and self-capacitance
changes do not alter the enclosure predicate or exact Magic point/layer mapping.
No weakening, relabeling or semantic change is justified.

The correction anchors only the two existing fixture reads to the checked-in
package root derived from `__file__`. It does not add, remove, skip, reorder or
alter any physical assertion. In particular it preserves:

- complete channel enclosure (`subtract(channel, well)` must be empty), rather
  than edge overlap or any positive area overlap;
- exact Magic representative point and layer identity, with no name, nearest
  point, suffix or connectivity alias;
- explicit partial mappings and mapping failures for absent physical-pin
  identities, moved points, unknown nodes and missing coupling endpoints.

The checked-in GDS and design are read-only inputs. No oracle script, oracle
fixture, PDK file, routed artifact, product source or historical evidence is
modified.

## Validation boundary

After the correction, from both the repository root and `packages/pijl-silicon`:

- focused pair: **2 passed / 85 deselected / 0 failed** (17.93 s and 19.32 s);
- complete non-slow extraction file: **59 passed / 28 deselected / 0 failed**
  (35.61 s and 37.79 s).

The commands differ only in `PYTHONPATH` and the test path needed for each
working directory. Passing these controls demonstrates only fixture portability
and preservation of the existing unit-level physical semantics; it is not
independent physical validation.
