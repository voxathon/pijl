"""One bounded sky130 half_v1 state-12 conflict-legalization experiment."""
import json, pickle, time
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import _layer_models, _via_models, _route_once, _path_geometry, RouteError
from pijl_silicon.route.negotiate import conflict_pairs, shapes_for
from pijl_silicon.route.legalize import legalize
started=time.perf_counter(); process=pdk.load('sky130')
design=json.loads(Path('designs/half_adder/v1/generic.json').read_text())
doc=place(process,design,seed=0,iterations=0).def_document(); layers=_layer_models(process); vias=_via_models(process,layers)
with open('evidence/route/_sky130_half_v1_iter12.pkl','rb') as f: state=pickle.load(f)
candidates=list(state['previous_routes'].values())
def physical(nets):
 return [shapes_for(box,layers,doc.units_per_micron) for n in nets for box in _path_geometry(n,layers,vias,doc.units_per_micron,doc.die_area)]
before=list(conflict_pairs(physical(candidates)))
print(json.dumps({'event':'before','pairs':len(before),'overuse':2*len(before),'resource_overuse':state['ledger'][-1]['resource_overuse'],'nets':sorted(set((a.net,b.net) for a,b in before))}),flush=True)
try:
 result=legalize(doc,process,0,candidates,layers,vias,doc.units_per_micron,tuple(doc.die_area),_route_once,rounds=2,reporter=lambda x:print(json.dumps({'attempt':x}),flush=True))
 print(json.dumps({'ledger':result.ledger}),flush=True)
 final=_route_once(doc,process,seed=0,final_candidates=result.candidates)
 print(json.dumps({'status':'PASS','metrics':final.metrics,'elapsed_s':time.perf_counter()-started}),flush=True)
except Exception as exc:
 print(json.dumps({'status':'FAIL','error':str(exc),'elapsed_s':time.perf_counter()-started}),flush=True)

