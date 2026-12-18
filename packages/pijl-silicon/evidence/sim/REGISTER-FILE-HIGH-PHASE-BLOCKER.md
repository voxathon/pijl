# Bounded GF180 event-17/19 own-engine investigation (evidence only)

This note does not replace or amend the append-only external-ngspice matrix.
It makes no parity, stage, score, fixture-freeze, or sign-off claim.  No
external deck, tolerance, XFAIL, fixture, engine source, architectural exact-low
check, or POWERUP-UNDEFINED rule was changed.

Starting at main `d93f042ff4ca41c57e94ece32ebd560eeb3dd4da`, the two failing
stimulus cases were each run alone through one fresh persistent
`MappedDesignSimulator`, first at `clk=0` and then at `clk=1`.  This avoids
another whole-design ngspice run and tests whether the own engine loses or
changes a selected read value specifically on the high phase.

The exact cases from the unchanged `register_file_vectors(2)` were:

- event 16/17 case: `wa=12, wd=215, we=0, ra0=8, ra1=15`; write disabled;
- event 18/19 case: `wa=12, wd=155, we=1, ra0=11, ra1=6`; enabled write is to
  word 12, not either selected read word.

For the first pair, all 16 observed read bits were X at both low and high.
For the second pair, all 16 observed read bits were likewise X at both low and
high.  Thus the smallest reproduction has **0/32 low-to-high output changes**;
all four events converged.  In the full history, event 17 has X on `rd0` and
event 19 has X on both ports, matching the reported RED samples.  The external
reference's settled binary values at those still-unwritten selected words do
not establish that an own-engine keeper previously held those binary values.

Reproduction from `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src:../../src:designs/tools \
PYTHONDONTWRITEBYTECODE=1 uv run --no-project --with numpy --with scipy \
python - <<'PY'
import json
from build_ladder import register_file_vectors
from pijl_silicon.sim.mapped import MappedDesignSimulator
vectors = register_file_vectors(2)
document = json.load(open('designs/register_file/v3/gf180mcu.json'))
for case_index in (8, 9):
    simulator = MappedDesignSimulator(document, pdk_root='/opt/pdks')
    low = simulator.step(dict(vectors[case_index], clk=0))
    high = simulator.step(dict(vectors[case_index], clk=1))
    changed = {pin: (low['outputs'][pin], high['outputs'][pin])
               for pin in low['outputs']
               if low['outputs'][pin] != high['outputs'][pin]}
    print(case_index, low['converged'], high['converged'], changed)
PY
```

Observed output was `(8, True, True, {})` and `(9, True, True, {})` in the
corresponding structured records.  There is therefore no isolated
source-faithful high-phase/keeper product correction justified by this bounded
reproduction.  The surviving post-init classification remains governed by the
existing independent history ledger; this note neither waives nor forces X.
The smallest remaining boundary, if pursued later, is independent analog
power-up semantics for an unwritten storage word versus explicit architectural
X, not a demonstrated high-phase state-loss defect.
