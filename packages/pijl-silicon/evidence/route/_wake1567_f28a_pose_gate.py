"""Wake1567: score and strictly gate the exact met0-pose converged state."""
import argparse, collections, json, time
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.route import (_layer_models, _macro_geometry, _via_models,
    _top_pin_geometry, _path_geometry, Point, RouteBox)
from pijl_silicon.route.geometry import macro_geometry, pin_access, source_access_geometry, PinAccess
from pijl_silicon.route.negotiate import (shapes_for, overuse, path_resources,
    _track_axes, validate_candidates)
from pijl_silicon.route.supplies import explicit_supply_nets
import importlib, pickle
defio=importlib.import_module('pijl_silicon.io.def')
BASE=Path(__file__).resolve().parent

def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--state',required=True); ap.add_argument('--out',required=True)
 ap.add_argument('--pose',choices=('met0','met1'),default='met0'); args=ap.parse_args()
 out=Path(args.out).open('w')
 def emit(row): out.write(json.dumps(row,sort_keys=True)+'\n'); out.flush(); print(json.dumps(row,sort_keys=True),flush=True)
 pk=pdk.load('sky130'); layers=_layer_models(pk); vias=_via_models(pk,layers)
 doc=defio.read(BASE/'_sky130_half_v1_placed.def'); macros=_macro_geometry(pk)
 doc=explicit_supply_nets(doc,macros,layers); unit=doc.units_per_micron; die=tuple(doc.die_area)
 geo=macro_geometry(doc,macros,{x.name:x.index for x in layers})
 terminal_nets={t:n.name for n in doc.nets for t in n.connections}
 static=[RouteBox(*b,layer=layer) for layer,boxes in geo.blockers.items() for b in boxes]
 pin_points={}; pin_rects={}; top_rects={}
 witnesses=source_access_geometry(pk,doc,macros,layers)
 for key,rects in geo.pins.items():
  pin_rects[key]=list(rects)
  values=pin_access(rects,layers,unit,Point,source_tracks=True)
  names={index:layers[index].name for index,_ in rects}
  relevant={layer:(point,box) for (inst,pin,layer),(point,box) in witnesses.items() if (inst,pin)==key}
  corrected=[PinAccess(Point(index,*point),box) for index,name in names.items() for layer,(point,box) in relevant.items() if layer==name]
  other=[a for a in values if layers[a.point.layer].name not in relevant]
  pin_points[key]=[a.point for a in sorted(other+corrected,key=lambda a:a.point)]
  for layer,box in rects: static.append(RouteBox(*box,terminal_nets.get(key),layer))
 for pin in doc.pins:
  point,rect=_top_pin_geometry(pin,layers,unit); key=('PIN',pin.name)
  if args.pose=='met0' and pin.name=='a': point=Point(0,point.x,point.y)
  pin_points[key]=[point]; top_rects[key]=[(point.layer,rect)]
  static.append(RouteBox(*rect,terminal_nets.get(key),point.layer))
 access=[(layer,rect) for net in doc.nets for key in net.connections
         for layer,rect in pin_rects.get(key,top_rects.get(key,()))]
 state=pickle.loads(Path(args.state).read_bytes()); routes=state['previous_routes']
 shapes={n:[shapes_for(b,layers,unit) for b in _path_geometry(r,layers,vias,unit,die)] for n,r in routes.items()}
 counts,pairs=overuse([b for values in shapes.values() for b in values]); pairs=list(pairs)
 occ=collections.defaultdict(set)
 for n,r in routes.items():
  for resource in path_resources(r.points,_track_axes(layers,unit,die)): occ[resource].add(n)
 emit({'event':'complete_candidate','overuse':sum(counts.values()),'pairs':len(pairs),
       'resource_overuse':sum(max(0,len(v)-1) for v in occ.values()),
       'conflicts':[{'left':a.net,'left_box':a.key[2],'right':b.net,'right_box':b.key[2]} for a,b in pairs]})
 t=time.monotonic()
 try:
  validate_candidates(list(routes.values()),layers,vias,unit,die,static,access,pin_points)
  gate='PASS'
 except Exception as e: gate=str(e)
 emit({'event':'strict_final_gate','result':gate,'seconds':time.monotonic()-t})
 for n,r in routes.items():
  emit({'event':'route','net':n,'points':[(p.layer,p.x,p.y) for p in r.points],
        'vias':[(v.lower,v.upper,v.x,v.y) for v in r.vias]})
 out.close()
if __name__=='__main__': main()
