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
