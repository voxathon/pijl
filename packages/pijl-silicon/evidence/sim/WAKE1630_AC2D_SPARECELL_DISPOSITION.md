# EVIDENCE ONLY — NOT READY — macro_sparecell public-mapper case is already fixed

## Exact scope

Source under test is current main `7f32e190f2b43dc932f3641a3e39291c8d943344`.
No product, test, fixture, score, PDK, oracle, frozen evidence, or RUN-LOG changes
are proposed. This is only the disposition of the bounded macro_sparecell case;
it makes no stage, parity, RV32E benchmark, or sign-off claim.

All commands below ran from `packages/pijl-silicon` with
`PDK_ROOT=/opt/pdks`, `PYTHONDONTWRITEBYTECODE=1`, and one BLAS/OpenMP thread.
The focused pytest command used `PYTHONPATH=src:../../src`; the mapper probes
used `PYTHONPATH=src:designs/tools`. Python commands used the same isolated
`uv run --no-project --with numpy --with scipy --with pytest` environment as
pytest. The signed source was not edited; its SHA-256 remains
`49735e8d45a121e56fa00539d45bbecd1ef06a09fee1303c24f6ffed399d7784`.

## Reproduction of the exact public case

The installed `designs/tools/map_cells.py` still has no source-PDK transformation:
`mapped()` loads generic cells, performs the original base mapping, translates
CONST cells with the installed PDK-aware `pijl_silicon.place.engine`
implementation, checks mapped functions, then checks structure. The public
entry point was invoked directly as:

```python
import json
from pathlib import Path
from map_cells import mapped
p = Path("designs/rv32e/v3/generic.json")
g = json.loads(p.read_text())
print("SOURCE", len(g["cells"]), len(g["nets"]))
d = mapped(g, "sky130")
print("UNEXPECTED SUCCESS", len(d["cells"]))
```

Current-main result (the diagnostic label predates the successful result and
was not changed to force a different outcome):

```text
SOURCE 1033 1035
UNEXPECTED SUCCESS 1036
```

There was no `ValueError`, no unknown family, no unmapped `comb:macro_sparecell`,
and no missing Liberty `function`. This directly rejects the historical public
rejection recorded by sim/92ed at `1e492011e8`: the CONST0/CONST1 cells now map
through the real PDK tie and its HI/LO functions instead of becoming
macro_sparecell. The whole mapped artifact passes both the mapper's independent
Liberty function check and its recursive structural check.

A separate public CONST0 control called `_expand_constants(load("sky130"), doc)`
on a one-cell generic CONST document and printed:

```text
EXPANDED {'id': 'c', 'kind': 'CONST', 'value': 0,
          'pins': {'ins': [], 'outs': ['out']},
          'physical': {'family': 'conb', 'pin_map': {'out': 'LO'}}}
```

This is existing upstream/public-mapper behavior, not a simulator correction.
The generic mapper alone still fails closed on an unexpanded synthetic CONST0
with `ValueError: spare: unsupported logical kind 'CONST'`; no such failure was
silenced or converted into a simulator override.

## Installed Liberty and the real existing model/mapping path

The inspected installed Liberty is
`/opt/pdks/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib`.
`sky130_fd_sc_hd__macro_sparecell` declares its only Liberty-visible logical
output `LO` with `function : "0"`; its other physical pins have no logical
function. Installed `build_parts()` therefore produces
`kind='comb:macro_sparecell'`, `inputs=()`, `outputs=('LO',)`, and the sole
variant `sky130_fd_sc_hd__macro_sparecell` drive 1. The tie family independently
provides `LO function='0'` and `HI function='1'` on
`sky130_fd_sc_hd__conb_1`, so the current public mapper has a source-faithful
mapping for both CONST values without inventing a spare-cell logical function.

The existing transistor path was queried through `flatten(Netlist.load(
"sky130"), "sky130_fd_sc_hd__macro_sparecell")`: it loads the real generated
model with **40 devices**, and the existing public `check_cell("sky130",
"sky130_fd_sc_hd__macro_sparecell")` returns `ok=True`, one converged vector,
`expected={'LO': '0'}` and `observed['LO']=='0'`, with `errors=[]`. Internal
unconnected spare subcircuits remain X as appropriate; LO is not inferred from
or forced to the expected value. Thus neither the model nor its Liberty-to-part
mapping needs a simulator patch for the reported public-mapper rejection.

A placement probe also confirmed that an explicit real macro_sparecell physical
annotation does not override the generic CONST expansion: `cells_for()` returns
`macro='sky130_fd_sc_hd__conb_1'` with `pin_map={'out':'LO'}`. No attempt was
made to change that behavior or to bypass public `_check_functions` /
`check_structure`.

## Required owned regression result

Exact command:

```sh
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:../../src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/pijl-sim-ac2d-venv \
uv run --no-project --with numpy --with scipy --with pytest \
pytest -q -p no:cacheprovider -m 'not slow' tests/test_sim.py
```

Result: **74 passed, 64 deselected in 194.06s (0:03:14)**.

This includes the real `macro_sparecell` Liberty/transistor control. There is
therefore no simulator-owned missing physical/function mapping to correct, and
broadening the bounded assignment into engine semantics would be unjustified.

## Disposition

**EVIDENCE-ONLY NOT READY.** The exact macro_sparecell structural open case is
already fixed on current main; no product or test delta is warranted. Earlier
upstream stages and the broader signed-design flow are not declared green by
this note. Follow-on work should use the current public mapper output and keep
any independent failure separate from this resolved macro_sparecell case.
