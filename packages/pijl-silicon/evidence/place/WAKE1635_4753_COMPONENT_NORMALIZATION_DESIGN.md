# Wake1635 place/4753 — electrical-component normalization design

## Scope and cause

This is a bounded correction in placement-owned netlist preprocessing, not a
placement, routing, stage, parity, benchmark or sign-off claim. The immutable
input is `designs/rv32e/v3/generic.json`, SHA256
`49735e8d45a121e56fa00539d45bbecd1ef06a09fee1303c24f6ffed399d7784`.
The public GF180 call `place(load("gf180mcu"), source, seed=23, iterations=0)`
currently emits aliases of one electrical terminal as separate DEF nets. The
first reported conflict is `('rv32e/445[0]', 'Q')`, shared by
`__place_q_feedback/rv32e/445[0]` and `__port/rv32e/50035/0`; the baseline has
3,117 multi-net terminal owners. The prior narrow Q/D experiment still left
2,092 distinct logical terminals, including source `rv32e/48875/out` shared by
a `__port/*` and a `__split/*` net. Thus the defect is not specific to REG Q/D:
any cell or top-level terminal referenced by several logical nets establishes
that those nets are electrical aliases.

## Approach

Build a deterministic undirected union-find graph over logical nets. Each
connection `(cell, pin)` unions all nets containing that exact terminal; each
declared top-level terminal does likewise. Replace every component with one
physical net whose connection list is the stable union of all original
endpoints. Preserve every endpoint, including top-level pins, fanout and scan
connections, and never choose by dropping an alias. Choose canonical names and
ordering deterministically. Run this normalization after register expansion so
its synthetic feedback nets participate in the same components. Reject an
actual multi-driver electrical component rather than hiding it, and retain a
fail-closed check that no physical terminal has more than one net owner.

## Success evidence and controls

1. Re-run the exact public GF180 signed-source call and parse the returned DEF;
   count terminal owners with multiple net memberships. Target: **0**, with
   all 18,431 cells and all declared top-level terminals retained.
2. Add focused synthetic regressions covering general combinational
   `__port/*`/`__split/*` aliases, REG Q/D/SI feedback components, transitive
   aliases, deterministic naming/order, and preservation of every endpoint.
   Keep negative controls for duplicate cell/net names, disconnected or
   undeclared top terminals, and genuinely conflicting drivers.
3. Run the owned non-slow `tests/test_place.py` suite unchanged apart from the
   new focused regressions, and report exact passed/failed/deselected counts
   and elapsed time. Existing tests are not weakened or removed.
4. Re-check the signed source SHA256 above. Do not modify designs, fixtures,
   PDK/oracle data, route code, scores or RUN-LOG.md.

If residual duplicates remain, product and tests will be restored
byte-identically and only additive NOT-READY evidence with exact residuals
will be retained.
