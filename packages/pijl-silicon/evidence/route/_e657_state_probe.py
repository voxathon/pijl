import os,pickle
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.route import _layer_models
from pijl_silicon.route.negotiate import shapes_for,conflict_pairs
st=pickle.load(open(os.environ['PROBE_STATE'],'rb'))
layers=_layer_models(pdk.load('sky130'))
for name,r in st['previous_routes'].items():
 print('ROUTE',name,[(p.layer,p.x,p.y) for p in r.points])
physical=[shapes_for(b,layers,2000) for values in st['previous'].values() for b in values]
print('PAIRS',[(a.net,a.key,b.net,b.key) for a,b in conflict_pairs(physical)])
