# sky130 half_adder/v1 source-access wiring control

**EVIDENCE-ONLY; NONCONVERGED; NOT a convergence, DRC/LVS, parity, stage,
score, freeze or sign-off claim.** Owner: silicon-route/2da1. Tested product
commit: `7aa8fcbaf2261d0bbc8959d477e2647b74cdb738`, based on exact rejected
tip `d43c95f321314ef84bba96c7d48062af7a82173f`. This bounded run follows the
audit/9971 wiring repair only; route/f282 separately owns residual-pair work.

## Controls

From `packages/pijl-silicon`, with `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`,
`PYTHONDONTWRITEBYTECODE=1`, `OPENBLAS_NUM_THREADS=1` and
`OMP_NUM_THREADS=1`:

```
uv run --no-project --with numpy --with scipy --with pytest \
  python -m pytest -q -p no:cacheprovider tests/test_route.py \
  -k 'source_access_emits or source_access_reaches_iteration' --no-header
# 2 passed, 86 deselected in 2.50s

SOURCE_TRACK_ACCESS=1 uv run --no-project --with numpy --with scipy \
  --with pytest python -m pytest -q -p no:cacheprovider tests/test_route.py \
  -m 'not slow' --no-header
# 63 passed, 25 deselected in 24.18s
```

The first focused invocation also had `SOURCE_TRACK_ACCESS=1`. The real
GF180 integration control enters public `route(... negotiated=True,
negotiated_force=True, negotiated_iterations=1)`, executes the real
`_route_once` and real `pin_access`, and asserts `source_track_access=True`
and `source_tracks=True` respectively for all three per-net iteration calls
and the independent final-gate call. Hard/default routing and strict/via/
complete-candidate gates are unchanged.

## Fresh bounded real run

Fresh process, no resume state, no prior output, seed 0, sky130
half_adder/v1, two iterations, using the existing unmodified probe:

```
PROBE_ITERS=2 \
PROBE_OUT=evidence/route/sky130_half_v1_2da1_source_access_wiring/result2.jsonl \
uv run --no-project --with numpy --with scipy python -u \
  evidence/route/_wake1323_f9ea_probe.py \
  > evidence/route/sky130_half_v1_2da1_source_access_wiring/result2.stdout \
  2> evidence/route/sky130_half_v1_2da1_source_access_wiring/result2.stderr
```

The same PDK/Python environment was used; command exit was 0 because the
probe records `RouteError` as a JSON result. The raw status is **FAIL**, not
a route success. Input design `designs/half_adder/v1/generic.json` SHA256 is
`fb656bebccb63164e23e4babea81065db7d0e1a89634cd97ee62ed4ec89fa6e9`;
probe SHA256 is
`d597ca96a972b0d28e70f43933b5860fbf76ff915d757e11201b310975e26750`.

Raw per-iteration ledger:

| iteration | physical overuse | conflict pairs | resource overuse | elapsed_s |
|---:|---:|---:|---:|---:|
| 1 | 24 | 12 | 0 | 17.163 |
| 2 | 8 | 4 | 0 | 23.471 |

`route_s=23.471705964999273`, total `elapsed_s=23.503672523016576`; stderr
is zero bytes. Raw output SHA256 values: JSONL
`4e8d5d8d9a6865b83e4fd1e373aa612629646d5a8d5d37d8f281e5872cda913a`,
stdout `53d1aaaf0849a69c53fa8d89d9037b654825397e75a35bad2479cebd181dbcee`,
stderr `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.

No prior evidence was edited or appended. The earlier d43c95f321 run did not
activate this production option and therefore is not a valid A/B performance
baseline; its historical RED remains preserved. The residual four conflict
pairs/eight physical overuse remain RED and require separate algorithmic
work, not broader search in this repair.
