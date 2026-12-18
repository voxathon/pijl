# GF180 register-file analog power-up versus explicit-X (evidence only)

This note continues, without replacing, the append-only whole-register-file
matrix and the event-17/19 high-phase investigation.  It makes no parity,
stage, score, fixture-freeze, or sign-off claim.  No engine, comparator,
XFAIL, tolerance, PDK, oracle, design, fixture, or architectural contract was
changed.  POWERUP-UNDEFINED remains separate from AGREE, and every RED remains
RED.

## Exact full-history control

Starting at main `1d3cd70555753b5b04a7219050c154a02722b38780`, the unchanged
20 events from `register_file_vectors(2)` were applied low then high to the
unchanged `designs/register_file/v3/gf180mcu.json`, with 100 ns event periods
and samples at 50 ns.  The own engine ran first in one persistent instance;
the existing independent `reference()`/`make_deck()` API then ran one complete
ngspice transient history.  No state or expected value crossed between them.

The result reproduced the shipped ledger exactly: **320 samples = 200 AGREE +
80 POWERUP-UNDEFINED + 40 RED**, all events converged, and the independent
reference was valid.  At event 17, all eight `rd0` bits remained own-engine X;
ngspice measured from `-1.072782e-05` V to `-7.480831e-06` V (logic 0).  At
event 19, all sixteen read bits remained own-engine X; ngspice measured from
`1.799996` V to `1.799999` V (logic 1).  These raw values and RED dispositions
are retained, not waived or relabelled.

Reproduction from `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src:../../src:designs/tools \
PYTHONDONTWRITEBYTECODE=1 uv run --no-project --with numpy --with scipy \
python - <<'PY'
import json
from pathlib import Path
from build_ladder import register_file_vectors
from pijl_silicon.sim.register_file_events import candidate_events, compare_levels
import pijl_silicon.sim.register_file_ngspice as refmod
work = Path('/tmp/sim2cd2')
events = [dict(case, clk=clk)
          for case in register_file_vectors(2) for clk in (0, 1)]
doc = json.loads(Path('designs/register_file/v3/gf180mcu.json').read_text())
candidate = candidate_events('designs/register_file/v3/gf180mcu.json', events,
                             event_period_s=100e-9, sample_offset_s=50e-9)
original = refmod.make_deck
refmod.make_deck = lambda document, events, **kw: original(
    document, events, event_period_s=100e-9, sample_offset_s=50e-9,
    **{k: v for k, v in kw.items() if k in ('root', 'osdi_root')})
try:
    external = refmod.reference(doc, events, timeout_s=1200,
                                evidence=work / 'evidence')
finally:
    refmod.make_deck = original
ledger = compare_levels(candidate, external)
print({k: ledger[k] for k in ('sample_count', 'agree_count',
       'powerup_undefined_count', 'red_count')})
for row in ledger['dispositions']:
    if row['event'] in (17, 19) and row['classification'] == 'RED':
        print(row['event'], row['pin'], row['switch'],
              row['reference_volts'], row['classification'])
PY
```

Observed runtime was 111.957 s for the own-engine history and 110.551 s for
ngspice.  The temporary period wrapper is invocation code, not a source edit.

## Minimal failing event and independent power-up controls

The smallest event is a single real shipped
`gf180mcu_fd_sc_mcu7t5v0__sdffq_1` with the register file's actual Q-to-D
feedback, `SE=0`, `SI=0`, first `CLK=0`, then `CLK=1`, and no reset or state
injection.  This is not a replacement design or fixture; it is diagnostic
connectivity generated in `/tmp`.  The own engine returned converged `Q=X` at
both events.  The independent deck used the unchanged real GF180 typical
models and cell SPICE, 1.8 V supplies, a 50 ns rising clock edge, a 200 ns
transient, and measurements at 25 ns and 150 ns.

Independent ngspice results were:

| analog initialization | Q at 25 ns | Q at 150 ns |
|---|---:|---:|
| default DC operating point, no `.ic` | `1.085552e-08` V | `1.043962e-05` V |
| `.ic v(Q)=0`, transient UIC | `2.246970e-04` V | `1.342809e-05` V |
| `.ic v(Q)=1.8`, transient UIC | `1.800022e+00` V | `1.799941e+00` V |

For clarity, `.ic v(Q)=0` *without* UIC is not a stored-zero control: ngspice
computes the other DC operating-point nodes and this run produced
`1.799407` V / `1.799940` V.  The two UIC rows above are the explicit analog
initial-condition controls.  Their opposite settled values demonstrate that
the default operating-point zero is not a unique physical power-up state.

The own engine was also controlled through stimulus rather than state
injection.  For each scan bit 0 and 1, it was run through
`(SE=1,CLK=0)`, `(SE=1,CLK=1)`, `(SE=1,CLK=0)`, then two disabled events
`(SE=0,CLK=0)` and `(SE=0,CLK=1)`.  It respectively produced X, the written
bit, and then retained that bit through all three remaining events, with all
snapshots converged.  Thus both binary keeper states work after a real write;
only never-written power-up state remains X.

The complete minimal reproduction is below.  It uses only public simulator
and deck-generation code plus the installed PDK, and writes solely to `/tmp`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src:../../src PYTHONDONTWRITEBYTECODE=1 \
uv run --no-project --with numpy --with scipy python - <<'PY'
import json, subprocess
from pathlib import Path
from pijl_silicon.sim.mapped import MappedDesignSimulator
from pijl_silicon.sim.register_file_ngspice import SPECS, _variant
work = Path('/tmp/sim2cd2/minimal'); work.mkdir(parents=True, exist_ok=True)
kind = 'gf180mcu_fd_sc_mcu7t5v0__sdffq_1'
doc = {'name':'register_file', 'pdk':'gf180mcu',
 'inputs':[{'name':'se','width':1},{'name':'si','width':1},{'name':'clk','width':1}],
 'outputs':[{'name':'q','width':1}],
 'cells':[{'id':'u','kind':kind,'pins':{'ins':['D','SE','SI','CLK'],'outs':['Q']}}],
 'nets':[{'name':'se','drivers':[{'pin':'se'}],'loads':[{'cell':'u','pin':'SE'}]},
 {'name':'si','drivers':[{'pin':'si'}],'loads':[{'cell':'u','pin':'SI'}]},
 {'name':'clk','drivers':[{'pin':'clk'}],'loads':[{'cell':'u','pin':'CLK'}]},
 {'name':'q','drivers':[{'cell':'u','pin':'Q'}],
  'loads':[{'cell':'u','pin':'D'},{'pin':'q'}]}]}
sim = MappedDesignSimulator(doc, pdk_root='/opt/pdks')
for event in ({'se':0,'si':0,'clk':0}, {'se':0,'si':0,'clk':1}):
    row = sim.step(event); print('OWN', row['converged'], row['outputs'])
for bit in (0, 1):
    sim = MappedDesignSimulator(doc, pdk_root='/opt/pdks')
    events = [{'se':1,'si':bit,'clk':0},{'se':1,'si':bit,'clk':1},
              {'se':1,'si':bit,'clk':0},{'se':0,'si':bit,'clk':0},
              {'se':0,'si':bit,'clk':1}]
    print('OWN write', bit, [sim.step(e)['outputs']['q'] for e in events])
root = Path('/opt/pdks'); variant = _variant(root, 'gf180mcu')
spec = SPECS['gf180mcu']; library = spec['library']
spice = variant/'libs.ref'/library/'spice'/f'{library}.spice'
base = [f'.include {variant/spec["models"][0]}',
 f'.lib {variant/spec["libs"][0][0]} {spec["libs"][0][1]}', f'.include {spice}',
 'VVDD VDD 0 1.8', 'VVNW VNW 0 1.8', 'VVPW VPW 0 0', 'VVSS VSS 0 0',
 'VSE SE 0 0', 'VSI SI 0 0',
 'VCLK CLK 0 PWL(0 0 49.999999999n 0 50.000000001n 1.8 200n 1.8)',
 'XU Q SE SI CLK Q VDD VNW VPW VSS '+kind, '.tran 5n 200n',
 '.control', 'set noaskquit', 'run', 'meas tran low FIND v(Q) AT=25n',
 'meas tran high FIND v(Q) AT=150n', 'quit', '.endc', '.end']
for name, ic, uic in [('operating_point',None,False),
                      ('initial_zero_uic',0,True), ('initial_one_uic',1.8,True)]:
    lines = ['* one shipped disabled sdffq with Q-D feedback; '+name] + base[:]
    if ic is not None: lines.insert(-11, f'.ic v(Q)={ic}')
    if uic: lines = [line+(' uic' if line == '.tran 5n 200n' else '') for line in lines]
    path = work/f'{name}.spice'; path.write_text('\n'.join(lines)+'\n')
    run = subprocess.run(['ngspice','-b',str(path)], text=True,
                         capture_output=True, timeout=120)
    print(name, run.returncode, [line.strip() for line in
          (run.stdout+run.stderr).splitlines()
          if line.strip().lower().startswith(('low','high'))])
PY
```

## Boundary and next owner

The source-faithful expectation for a never-written storage bit is **not a
unique analog 0 or 1**.  ngspice supplies a deterministic analog trajectory
for each chosen initial condition, but its default DC operating point does
not establish an architectural initial bit.  Conversely, forcing ngspice to X
is impossible and forcing the switch engine to its default binary value would
invent state.  There is therefore no smallest engine correction justified by
this boundary, and the 40 high-clock REDs must remain visible.

The next concrete hypothesis is a **comparison-contract boundary**, not a
keeper defect: the ledger currently assigns binary RED/AGREE outcomes at high
clock to reads of never-written words even though the independent
architectural read contract samples only low clock and analog power-up is
initialization-dependent.  Owner: **silicon-core** (or whichever role owns the
cross-engine event-comparison contract) should specify source-faithful
high-clock semantics for never-written storage before any simulator change or
ledger reclassification.  That future decision must not silently turn these
samples into POWERUP-UNDEFINED or AGREE; the existing 40 REDs stay unchanged.
