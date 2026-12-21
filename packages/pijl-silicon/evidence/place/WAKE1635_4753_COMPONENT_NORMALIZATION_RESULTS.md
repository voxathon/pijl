# Wake1635 place/4753 — electrical-component normalization results

## Scope

Placement-owned connectivity correction only. No routing, stage, parity,
benchmark, convergence or sign-off claim is made. The signed source and all
PDK/oracle/fixture data remain untouched.

Product commits: `d4156cbe61` (component normalization and focused tests) and
`b1d13d3fde` (retain the frozen mapping-v2 optimizer control). Design note:
`WAKE1635_4753_COMPONENT_NORMALIZATION_DESIGN.md`.

## Correction

`place/connectivity.py` unions complete logical-net components through every
shared physical terminal, including transitive aliases. Connections are stable
sets, canonical net names are the lexicographically least member names, and
components with distinct drivers fail closed. `_nets` still rejects duplicate
net names, unknown cells and undeclared top-level terminals, and checks unique
physical ownership after normalization.

Register expansion now maps bused external `d` loads to `scan_d` just as the
existing scalar path does. This was necessary: leaving them on D created real
multi-driver feedback components after the correct union. Top pins and every
original fanout endpoint are retained.

The pre-existing `mapping_version == 2` physical netlist retains its old
logical-net view solely to keep the frozen register-file HPWL/RUDY trajectory
control unchanged. It is not the signed generic RV32E path and is not presented
as electrically normalized. Current generic and mapping-v3 inputs use the new
normalization.

## Exact signed GF180 reproduction

From `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 \
OMP_NUM_THREADS=1 PYTHONPATH=src \
"$XDG_CACHE_HOME/pub-e17c-venv/bin/python" reproduce.py
```

The reproduction imports public `pijl_silicon.place.place`, reads
`designs/rv32e/v3/generic.json`, calls
`place(load("gf180mcu"), source, seed=23, iterations=0)`, serializes and parses
the returned DEF, and counts terminals owned by multiple distinct nets.

Signed source SHA256:
`49735e8d45a121e56fa00539d45bbecd1ef06a09fee1303c24f6ffed399d7784`.

Result:

* cells **18,431**, physical nets **18,307**, top pins **271**;
* duplicate terminal owners **0** (baseline 3,117);
* `rv32e/445[0]/Q` and `/D` each have sole owner
  `__place_q_feedback/rv32e/445[0]`; `/SI` has sole owner
  `__port/rv32e/50070/0`;
* placement validity reports `valid: true`, no errors, utilization
  `0.68379069141781`;
* DEF **2,765,085 bytes**, SHA256
  `dcc7423aef787560171ab17d9fdb4a7965f1f4016e16f56db20ee410031b217e`;
* public place **25.87455727404449 s**; place + DEF serialize/parse/check
  **32.00068027002271 s** (informational runtime, not a benchmark).

No residual bused-REG SI/D/enable/top-pin failure was observed in this bounded
check. No route was run and no route-readiness conclusion follows.

## Tests

Focused component/alias/self-loop/multi-driver/bused-lane tests:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 \
OMP_NUM_THREADS=1 PYTHONPATH=src \
"$XDG_CACHE_HOME/pub-e17c-venv/bin/python" -m pytest -p no:cacheprovider \
tests/test_place.py -q -m 'not slow' \
-k 'electrical_component_normalization or bused_scan_register or duplicate_net_name or undeclared_top_terminal or top_pins_reference'
```

Worktree result: **4 passed, 183 deselected in 0.32 s**.

Full owned non-slow suite (same environment, without `-k`):

* worktree: **84 passed, 0 failed, 103 deselected in 174.07 s**;
* clean `git archive` of `b1d13d3fde69a3e26cfac21292b696016d6124bf`:
  **84 passed, 0 failed, 103 deselected in 173.58 s**.

Existing tests were not removed or weakened. Four focused regressions cover
transitive aliases, endpoint preservation and deterministic input-order
independence, scan-feedback self-loops, genuine multiple-driver rejection, and
bused external-D-to-scan-D expansion. The signed source SHA256 was rechecked
after all runs.
