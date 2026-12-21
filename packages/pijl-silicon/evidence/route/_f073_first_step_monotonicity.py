"""Check whether any legal first-step direction pair can separate by extension."""
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.route import Point,RoutedNet,_layer_models,_via_models,_path_geometry
from pijl_silicon.route.negotiate import overuse,shapes_for
import json
pk=pdk.load('sky130'); layers=_layer_models(pk); models=_via_models(pk,layers); unit=2000; die=(0,0,11960,14080)
ports=[Point(1,0,10580),Point(1,0,10880)]
def conflicts(ends):
 nets=[RoutedNet(str(i),(),(p,e),()) for i,(p,e) in enumerate(zip(ports,ends))]
 shapes=[shapes_for(b,layers,unit) for n in nets for b in _path_geometry(n,layers,models,unit,die)]
 return len(overuse(shapes)[1])
rows=[]
for direction in ((1,0),(0,1),(0,-1)):
 length=min(round(l.pitch*unit) for l in layers if l.direction==('HORIZONTAL' if direction[0]==0 else 'VERTICAL'))
 distances=sorted(set([length,300,680,920,1380,2300,4600,11960] + ([10880 if direction[1]>0 else 10580] if direction[0]==0 else [])))
 values=[]
 for distance in distances:
  ends=[Point(1,p.x+direction[0]*distance,p.y+direction[1]*distance) for p in ports]
  if all(die[0]<=p.x<=die[2] and die[1]<=p.y<=die[3] for p in ends): values.append((distance,conflicts(ends)))
 rows.append((direction,values))
for a in rows:
 for b in rows:
  cross=[]
  for da,ca in a[1]:
   for db,cb in b[1]:
    ends=[Point(1,ports[0].x+a[0][0]*da,ports[0].y+a[0][1]*da),Point(1,ports[1].x+b[0][0]*db,ports[1].y+b[0][1]*db)]
    cross.append((da,db,conflicts(ends)))
  print(json.dumps({'a':a[0],'b':b[0],'all_conflict':all(x[2] for x in cross),'cross':cross}))
