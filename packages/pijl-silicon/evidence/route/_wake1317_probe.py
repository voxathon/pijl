import json, sys, time, traceback
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import route

family = sys.argv[1]
only = sys.argv[2] if len(sys.argv)>2 else None
out = Path(__import__('os').environ.get('PROBE_OUT', f'evidence/route/_wake1317_{family}_baseline.jsonl'))

out.parent.mkdir(parents=True, exist_ok=True)
existing = set()
if out.exists():
 for line in out.read_text().splitlines():
  if line:
   existing.add(json.loads(line)['case'])

cases = [
 ('half_v1', 'half_adder/v1/generic.json', 0, None),
 ('half_v2', f'half_adder/v2/{family}.json', 0, None),
 ('full_prefix', f'full_adder/v2/{family}.json', 23, 2),
 ('full_complete', f'full_adder/v2/{family}.json', 23, None),
]
for name, rel, seed, prefix in cases:
 if (only and name != only) or name in existing: continue
 started = time.perf_counter()
 rec = {'pdk':family, 'case':name, 'design':rel, 'seed':seed}
 try:
  design = json.loads(Path('designs',rel).read_text())
  placement = place(pdk.load(family), design, seed=seed, iterations=0)
  placed = placement.def_document()
  if prefix is not None:
   placed.section('NETS').statements[:] = [n.statement for n in placed.nets[:prefix]]
  t = time.perf_counter()
  result = route(placed, pdk.load(family), seed=seed, negotiated_iterations=int(__import__('os').environ.get('PROBE_ITERS', '30')))
  rec.update(status='PASS', route_s=time.perf_counter()-t,
   nets=result.metrics['routed_nets'], wirelength_dbu=result.metrics['wirelength_dbu'],
   vias=result.metrics['via_count'], metrics=result.metrics)
 except Exception as exc:
  rec.update(status='FAIL', error=repr(exc), traceback=traceback.format_exc())
 rec['elapsed_s']=time.perf_counter()-started
 if 'PROBE_STATE' in __import__('os').environ:
  import pickle
  with open(__import__('os').environ['PROBE_STATE'], 'rb') as stream: rec['resume'] = pickle.load(stream)
 if 'PROBE_DEF' in __import__('os').environ and 'placed' in locals():
  from pijl_silicon.place.defout import text
  from pijl_silicon.place.defout import text
  Path(__import__('os').environ['PROBE_DEF']).write_text(text(placement))
 with out.open('a') as f: f.write(json.dumps(rec, sort_keys=True)+'\n')
 print(name, rec['status'], rec['elapsed_s'], rec.get('error',''), flush=True)
