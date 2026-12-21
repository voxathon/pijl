"""Run the bounded two-net escape solver on retained sky130 half_v1 state."""
from collections import defaultdict
import json,pickle,time
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import Point,RouteBox,_layer_models,_macro_geometry,_top_pin_geometry,_via_models
from pijl_silicon.route.geometry import macro_geometry,pin_access
from pijl_silicon.route.supplies import explicit_supply_nets
from pijl_silicon.route.grid import route_two
from pijl_silicon.route.negotiate import validate_candidates
from pijl_silicon.route.escape import solve,initial_escape_conflicts
ROOT=Path(__file__).resolve().parents[2]
def main():
 t=time.perf_counter(); pk=pdk.load('sky130'); layers=_layer_models(pk); models=_via_models(pk,layers)
 design=json.loads((ROOT/'designs/half_adder/v1/generic.json').read_text())
 doc=place(pk,design,seed=0,iterations=0).def_document(); macros=_macro_geometry(pk)
 doc=explicit_supply_nets(doc,macros,layers); unit=doc.units_per_micron; die=tuple(doc.die_area)
 geo=macro_geometry(doc,macros,{l.name:l.index for l in layers}); terminal={k:n.name for n in doc.nets for k in n.connections}
 static=[RouteBox(*b) for bs in geo.blockers.values() for b in bs]; pins={}; pin_rects={}; top_rects={}
 for key,rects in geo.pins.items():
  pin_rects[key]=list(rects); pins[key]=[i.point for i in pin_access(rects,layers,unit,Point)]
  for layer,box in rects: static.append(RouteBox(*box,terminal.get(key)))
 for pin in doc.pins:
  point,rect=_top_pin_geometry(pin,layers,unit); key=('PIN',pin.name); pins[key]=[point]; top_rects[key]=[(point.layer,rect)]; static.append(RouteBox(*rect,terminal.get(key)))
 access=[(l,b) for n in doc.nets for k in n.connections for l,b in pin_rects.get(k,top_rects.get(k,()))]
 state=pickle.loads((ROOT/'evidence/route/_sky130_half_v1_iter12.pkl').read_bytes())
 routes=dict(state['previous_routes'])
 necessary=initial_escape_conflicts({'a':pins[('PIN','a')][0],'VPWR':pins[('PIN','VPWR')][0]},layers,models,unit,die)
 print(json.dumps({'event':'necessary_first_steps','records':necessary,'all_conflict':all(r['pairs'] for r in necessary)},sort_keys=True))
 def validate(values): return validate_candidates(values,layers,models,unit,die,static,access,pins)
 observed=[]
 def observer(record,state):
  if tuple(record.get('score',())) == (19,38,3) and not observed:
   pickle.dump(state,open(ROOT/'evidence/route/_f073_best_debug.pkl','wb'))
   observed.append(record)
 result=solve(routes,('__port/half_adder/1/0','VPWR'),layers,models,unit,die,static,access,pins,route_two,validate,max_x=22,max_plans=48,observer=observer)
 accepted=result.pop('accepted',None)
 if accepted:
  pickle.dump(accepted,open(ROOT/'evidence/route/_f073_accepted_debug.pkl','wb'))
 print(json.dumps({'event':'bounded_escape','seconds':time.perf_counter()-t,**result},sort_keys=True,default=str))
if __name__=='__main__': main()
