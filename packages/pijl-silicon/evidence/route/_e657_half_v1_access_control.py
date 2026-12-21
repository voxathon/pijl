import pickle,json
from pathlib import Path
from pijl_silicon import pdk
import importlib
d=importlib.import_module("pijl_silicon.io.def")
from pijl_silicon.route import _layer_models,_macro_geometry,_via_models,_path_geometry
from pijl_silicon.route.geometry import macro_geometry
root=Path(__file__).resolve().parents[2]
pk=pdk.load('sky130'); doc=d.read(root/'evidence/route/_sky130_half_v1_placed.def'); layers=_layer_models(pk); vias=_via_models(pk,layers)
st=pickle.loads((root/'evidence/route/_sky130_half_v1_iter12.pkl').read_bytes())
for n in doc.nets: print('NET',n.name,'CONN',n.connections,'STMT',d.DEFDocument._words(n.statement))
for n in doc.pins: print('PIN',n.name,d.DEFDocument._words(n.statement))
print('PREV ROUTES')
for n,r in st['previous_routes'].items():
 print(n,[(p.layer,p.x,p.y) for p in r.points]);print('VIAS',[(v.name,v.x,v.y) for v in r.vias]);print('BOXES',[(b.box,b.layer,b.layer_name) for b in _path_geometry(r,layers,vias,doc.units_per_micron,tuple(doc.die_area))])
print('CELLS',[(c.name,c.macro,c.placement) for c in doc.components])
mac=_macro_geometry(pk); g=macro_geometry(doc,mac,{l.name:l.index for l in layers})
for k,v in sorted(g.pins.items()):
 if 'VPWR' in k or 'VGND' in k: print('RAILPIN',k,v)
import pijl_silicon.route as r
orig=r._route_once
counter=0
def capture(*args,**kwargs):
 global counter
 counter+=1
 print('CALL',counter,'SOURCE_TRACK',kwargs.get('source_track_access'),'ONLY',kwargs.get('only_net'), flush=True)
 result=orig(*args,**kwargs)
 if counter == 6:
  doc=result.document
  from pijl_silicon.route.geometry import macro_geometry,pin_access
  g=macro_geometry(doc,r._macro_geometry(pk),{l.name:l.index for l in layers})
  print('ACCESS',[(k,[(a.point,a.box) for a in pin_access(v,layers,doc.units_per_micron,r.Point,source_tracks=True)]) for k,v in g.pins.items()],flush=True)
 return result
r._route_once=capture
try:r.route(doc,pk,seed=0,negotiated=True,negotiated_force=True,negotiated_iterations=1)
except Exception as e:print(type(e).__name__,str(e)[:500])
import pijl_silicon.route.negotiate as nm
import json
saved={}
def save(entry):
 saved[entry['iteration']]=entry
oldreport=nm.negotiate
# Wrap production route to expose the same physical points at the plateau.
oldonce=r._route_once
cc=0
def ccapture(*args,**kwargs):
 global cc
 cc+=1
 result=oldonce(*args,**kwargs)
 if kwargs.get('only_net')=='VPWR':
  print('VPWR_RESULT',cc,[(n.name,[(p.layer,p.x,p.y) for p in n.points]) for n in result.nets],flush=True)
 return result
r._route_once=ccapture
try:r.route(doc,pk,seed=0,negotiated=True,negotiated_force=True,negotiated_iterations=12,negotiation_reporter=save)
except Exception as e:print('RUN',type(e).__name__)
print('LEDGER',saved,flush=True)
