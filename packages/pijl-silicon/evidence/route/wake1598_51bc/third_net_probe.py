import copy,json,pickle,time
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import _layer_models,_via_models,_route_once,_path_geometry,_macro_geometry
from pijl_silicon.route.negotiate import conflict_pairs,shapes_for
from pijl_silicon.route.supplies import explicit_supply_nets
A='__port/half_adder/1/0';B='__port/half_adder/2/0';S='VPWR'
def main():
 t=time.perf_counter();pk=pdk.load('sky130');layers=_layer_models(pk);vias=_via_models(pk,layers)
 design=json.loads(Path('designs/half_adder/v1/generic.json').read_text())
 doc=explicit_supply_nets(place(pk,design,seed=0,iterations=0).def_document(),_macro_geometry(pk),layers)
 state=pickle.load(open('evidence/route/wake1598_51bc/baseline_iter2.pkl','rb'));orig=state['previous_routes']
 out=open('evidence/route/wake1598_51bc/third_net_probe_v3.jsonl','w')
 def emit(x):print(json.dumps(x),file=out,flush=True)
 emit({'event':'input','ledger':state['report'][-1],'neighborhood':[A,B,S]})
 def physical(cs):return [shapes_for(b,layers,doc.units_per_micron) for n in cs for b in _path_geometry(n,layers,vias,doc.units_per_micron,doc.die_area)]
 def record(event,cs,**kw):
  pairs=list(conflict_pairs(physical(cs)));emit({'event':event,'overuse':2*len(pairs),'pairs':len(pairs),'resource_overuse':0,'seconds':time.perf_counter()-t,'conflicts':[{'a':x.net,'b':y.net} for x,y in pairs],**kw})
 record('baseline',list(orig.values()))
 for label,order in [('third-net-b-before-a',(B,A,S)),('pair-control-a-before-b',(A,B,S))]:
  st=time.perf_counter()
  try:
   cs=[orig[n] for n in orig if n not in {A,B,S}]
   for n in order:
    r=_route_once(doc,pk,seed=0,only_net=n,negotiation_costs={n:None},routing_cache={'blockers':(),'indices':None,'clear':{}})
    cs.extend(r.nets);emit({'event':label+'-subnet','net':n,'points':[[p.layer,p.x,p.y] for p in r.nets[0].points]})
   by={n.name:n for n in cs};ordered=[by[n] for n in orig]
   record(label+'-raw',ordered)
   final=_route_once(doc,pk,seed=0,final_candidates=ordered)
   record(label+'-final',final.nets,status='PASS',metrics=final.metrics)
  except Exception as e:emit({'event':label+'-final','status':'FAIL','error':str(e),'seconds':time.perf_counter()-st})
  emit({'event':label+'-timing','seconds':time.perf_counter()-st})
 emit({'event':'complete','seconds':time.perf_counter()-t})
if __name__=='__main__':main()
