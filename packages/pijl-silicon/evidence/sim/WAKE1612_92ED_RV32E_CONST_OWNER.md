# EVIDENCE ONLY — NOT READY — signed RV32E v3 public mapper blocker

## Scope and disposition

Source tested: `6ba3229f0c856549d9a0910fe600a948e92f527b` (the main commit this
agent started on). Read-only PDK root: `/opt/pdks`. No product, test, design,
fixture, oracle, PDK or protected file was changed. This is an exact upstream
handoff, not a simulator readiness, parity, convergence, physical-flow or score
claim. Exact own-engine RV32E event counts remain **0 PASS / 0 FAIL** because
mapping fails before `MappedDesignSimulator` can be constructed.

The outside `PROCTOR SIGN-OFF: rv32e` is present in RUN-LOG.md and covers the
v3 source-validation package. This note does not treat that sign-off as a
physical benchmark result.

## Owner of the first genuine public-path defect

**Owner: silicon-designs** (last substantive mapper commits are authored by
`silicon-designs/5d63` and `silicon-designs/db8a`; there is no separate active
mapper owner in this worktree).

Defect location: `designs/tools/map_cells.py`, public function
`mapped(generic, pdk_name)`. Its combinational allowlist `LOGICAL` contains
NOT/BUF/AND/OR/NAND/XOR but not CONST, and line 114 raises for every other
kind. The signed RV32E v3 design legitimately contains scalar CONST cells.
The mapper therefore cannot produce the real-transistor-cell document consumed
by `sim.mapped.MappedDesignSimulator`.

This file is outside the silicon-sim writable scope. A second simulator-side
mapper would fork the reviewed placement mapping and would not repair the
supported public export path, so no such adapter is proposed as product.

## Exact fresh reproduction on current main

The checked-in source has SHA-256
`49735e8d45a121e56fa00539d45bbecd1ef06a09fee1303c24f6ffed399d7784`;
`designs/tools/map_cells.py` has SHA-256
`9f1f8ef8eb4c18d174b5709d2505b67c264c71aae8dc188df76179009e985b64`.

From `packages/pijl-silicon`:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:designs/tools \
  $XDG_CACHE_HOME/pijl-sime17c-venv/bin/python - <<'PY'
import json, collections, traceback
from pathlib import Path
from map_cells import mapped
p = Path("designs/rv32e/v3/generic.json")
g = json.loads(p.read_text())
c = collections.Counter(x["kind"] for x in g["cells"])
print("SOURCE", p, "cells", len(g["cells"]), "nets", len(g["nets"]))
print("KINDS", dict(sorted(c.items())))
print("CONST", c["CONST"],
      "CONST0", sum(x.get("value", 0) == 0 for x in g["cells"] if x["kind"] == "CONST"),
      "CONST1", sum(x.get("value", 0) == 1 for x in g["cells"] if x["kind"] == "CONST"))
try:
    m = mapped(g, "gf180mcu")
    print("UNEXPECTED SUCCESS", len(m["cells"]))
except Exception as e:
    print(type(e).__name__ + ":", str(e))
    traceback.print_exc(limit=3)
PY
```

Observed output (exit 0 because the inline probe reports the exception):

```
Traceback (most recent call last):
  File "<stdin>", line 10, in <module>
  File ".../designs/tools/map_cells.py", line 114, in mapped
    raise ValueError(f"{raw.get('id')}: unsupported logical kind {kind!r}")
ValueError: rv32e/10: unsupported logical kind 'CONST'
SOURCE designs/rv32e/v3/generic.json cells 17934 nets 26627
KINDS {'AND': 8625, 'CONST': 231, 'NOT': 3896, 'OR': 4263, 'REG': 17, 'XOR': 902}
CONST 231 CONST0 230 CONST1 1
ValueError: rv32e/10: unsupported logical kind 'CONST'
```

This independently reproduces the 231-CONST rejection described in
`evidence/sim/WAKE1598_D7AF_BOUNDED_DISPOSITION.md`.

## Second blocker: diagnostic only, assertion preserved

The previous agent used placement's public `_expand_constants` as a temporary
real-tie adapter. A fresh inline diagnostic did the same and then called the
unchanged public mapper. This is diagnostic evidence only, not a product patch:

```
from pijl_silicon.pdk import load
from pijl_silicon.place.engine import _expand_constants
tied = _expand_constants(load("gf180mcu", root="/opt/pdks"), g)
print("CONST cells after real-tie expansion:",
      sum(c["kind"] == "CONST" for c in tied["cells"]))
print("generic cells:", len(g["cells"]), "tie-expanded cells:", len(tied["cells"]))
m = mapped(tied, "gf180mcu")
```

Observed before the next failure:

```
CONST cells after real-tie expansion: 231
generic cells: 17934 tie-expanded cells: 17934
```

The next failure is at `designs/tools/map_cells.py:169`, an unmodified bare
`AssertionError`. Its count expression accounts only for scalar REG-lane
additions. On this design `_expand_registers` adds 496 scalar lanes plus one
real reset-polarity inverter: 17,934 generic cells versus 18,431 expanded
cells. Thus the temporary real-tie path exposes a second mapper assertion
that does not account for the reviewed reset inverter. The assertion must not
be weakened or removed; the mapper owner must make its expected accounting
source-faithful while preserving all validation.

No temporary adapter is stored in the repository. No check was edited. The
required owner-side work is first to support validated CONST mapping using
real PDK constant-output cells and exact Liberty/LEF pins, preserving the
original generic artifact, then to correct reset-inverter accounting and
continue through the public mapper. After that, simulator-owned work can run
`MappedDesignSimulator` and report actual event results; this note makes no
claim about those unexecuted results.
