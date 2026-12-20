"""Wake1353: one bounded VPWR/net1 topology reservation probe."""
import json, pickle, time
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import (_layer_models, _via_models, RouteError, _route_once, _path_geometry)
from pijl_silicon.route.negotiate import shapes_for, conflict_pairs
from pijl_silicon.route.supplies import explicit_supply_nets
started=time.perf_counter(); process=pdk.load('sky130')
design=json.loads(Path('designs/half_adder/v1/generic.json').read_text())
doc=place(process,design,seed=0,iterations=0).def_document(); layers=_layer_models(process); vias=_via_models(process,layers)
doc=explicit_supply_nets(doc,_route_once.__globals__['_macro_geometry'](process),layers)
with open('evidence/route/_sky130_half_v1_iter12.pkl','rb') as f: state=pickle.load(f)
previous=state['previous_routes']; reserved='VPWR'; signal='__port/half_adder/1/0'
for mode in ('others_soft','others_hard','all_soft_supply_hard'):
 soft={name: shapes for name, shapes in state['previous'].items() if name not in (reserved,signal)}
 hard={reserved:list(state['previous'][reserved])}
 if mode=='others_hard':
  hard.update(soft);soft={}
 cache={'blockers':(), 'indices':None, 'clear':{}}
 try:
  net=_route_once(doc,process,seed=0,negotiation_costs={signal:None},routing_cache=cache,soft_routes=soft,hard_routes=hard,only_net=signal).nets[0]
 except RouteError as exc:
  print('MODE',mode,'FAIL',str(exc)[:100],flush=True);continue
 candidates=[previous[n] for n in previous if n != signal]+[net]
 physical=[shapes_for(box,layers,doc.units_per_micron) for n in candidates for box in _path_geometry(n,layers,vias,doc.units_per_micron,doc.die_area)]
 pairs=list(conflict_pairs(physical))
 print('MODE',mode,'PATH',net.points,flush=True)
 print('MODE',mode,'OVERUSE',2*len(pairs),'PAIRS',sorted(set((a.net,b.net) for a,b in pairs)),flush=True)
 try:
  final=_route_once(doc,process,seed=0,final_candidates=candidates)
  print('MODE',mode,'FINAL PASS',final.metrics,flush=True)
 except Exception as exc: print('MODE',mode,'FINAL FAIL',str(exc)[:220],flush=True)
 print('SECONDS',time.perf_counter()-started,flush=True)
