# EVIDENCE-ONLY NOT READY — GF180 icgtn closing-edge event ordering

Branch base and investigation tip: `4b4d9fecec6a7fcdae94fe4b5a858fa3e0f87bd1`.
`main` at final investigation was `f824657ef019a973a2f26ecd943181bab23b8993`.
The predecessor's accepted evidence-only tip was used as the starting point, not
republished as a new claim. Product and tests are restored byte-identical.

## Exact distinct RED

Use the retained independent artifact, unchanged:

`packages/pijl-silicon/evidence/sim/current-main-00eedbcd75-external-matrix/ngspice-gf180mcu-combinational.json`

Family `icgtn`, cell `gf180mcu_fd_sc_mcu7t5v0__icgtn_1`, case `function` has
`valid=true`, `returncode=0`, `errors=[]`, and one mismatch:

```
event=2, time_s=2.8e-08, pin=Q,
reference_level=0, reference_volts=-0.0001649904, switch=1
```

The exact five 10 ns public input events, sampled 8 ns after each event, are:

1. `CLKN=1,E=0,TE=0`
2. `CLKN=1,E=1,TE=0`
3. `CLKN=0,E=0,TE=0`
4. `CLKN=1,E=0,TE=0`
5. `CLKN=0,E=0,TE=0`

This is not the previously closed `icgtp` storage-precondition case, and is not
WE=X, isowell, lpflow, or a register-file campaign.

## Reproduction and rejected correction

On the unchanged candidate, Q is `0,1,1,0,1` at the five events. At event 2,
applying only `CLKN=0` first gives Q=0, while the ordinary semantic event split
applies `E=0` first and gives Q=1. The physical interpretation is that the
transparent input latch should close before its enable is released; the extra
enable-first delta briefly clocks the released data into the output latch.

The Liberty source table is `statetable("CLKN E TE", "IQ3 IQN3")`: the only
all-state hold row is `L - - : - - : N N`, and every changing row requires
`CLKN=H`. The independent Liberty matrix cannot catch this public-Q mismatch:
this statetable cell has no Q `function`, so that matrix retains `expected={}`.

A narrowly scoped `event_order.py` correction was attempted: derive a clock
rank only when a statetable has a unique explicit input level whose row holds
all state bits with every other input wildcard, and all changing rows select
the complementary level. A focused real-cell regression was added for the
exact five events. **It failed under the system CPython 3.13.5: focused 1F/1P.**
The expected closing order `CLKN,E` was returned as `E,CLKN`. Both product and
test were then restored; neither is part of this handoff.

## Runtime blocker (independent minimal control)

The supplied `/usr/bin/python3.13` identifies itself as CPython 3.13.5 and gives
this impossible ascending-key result even outside the repository:

```
sorted(["CLKN", "E"],
       key=lambda n: ({"CLKN": 2, "E": 1}.get(n, 1),
                      -("CLKN", "E", "TE").index(n)))
# observed: ["E", "CLKN"]
# computed keys: CLKN -> (2, 0), E -> (1, -1)
```

`python -O` has the same result. The installed uv CPython 3.12.13 is used for
valid test evidence below. This runtime anomaly must be independently checked
before any scheduler correction based on tuple-key ordering is accepted.

## Full non-slow restored-tree evidence

Command (from repository root):

```
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=packages/pijl-silicon/src \
UV_PROJECT_ENVIRONMENT="$XDG_CACHE_HOME/pijl-sim-1fe1-venv-312" \
uv run --project . --frozen --group dev \
--python /home/agent/.local/share/uv/python/cpython-3.12-linux-x86_64-gnu/bin/python3.12 \
python -m pytest -q -p no:cacheprovider \
packages/pijl-silicon/tests/test_sim.py -m 'not slow'
```

Result: **67 passed, 64 deselected in 134.85 s**, exit 0. This is a restored
baseline result, not evidence that the retained `icgtn` RED is fixed.

## Exact next hypothesis / owner

Next simulator owner: validate the tuple-sort runtime anomaly on a clean
supported interpreter, then retry only the conservative statetable-derived
closing-clock rank with the exact five-event regression. Require Q sequence
`0,1,0,0,0`, preserve the existing DFF enable-before-clock regression, and run
all non-slow simulator tests. If the correction does not pass, restore
product/tests and preserve NOT READY. Do not force Q/X/Z, select a bistable
power-up state, weaken comparison tolerances, or broaden to another cell
campaign. Different-role audit is required for this evidence and any future
product correction. No stage, parity, RV32E, freeze, or sign-off claim is made.
