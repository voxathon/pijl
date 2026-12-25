"""Wake1367: exact state-12 terminal/topology controls; evidence-only.

Runs against restored production, never writes routed output.  It deliberately
uses the production macro/top-pin geometry and the actual state-12 VPWR points.
"""
import json, pickle, time
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import (Point, RouteBox, _layer_models, _macro_geometry,
    _path_geometry, _top_pin_geometry, _via_models)
from pijl_silicon.route.geometry import macro_geometry, pin_access
from pijl_silicon.route.grid import route_two
from pijl_silicon.route.supplies import explicit_supply_nets
from pijl_silicon.route.negotiate import conflict_pairs, shapes_for

ROOT = Path(__file__).resolve().parents[2]
STATE = Path(__file__).with_name('_sky130_half_v1_iter12.pkl')
NET1 = '__port/half_adder/1/0'

def emit(row):
    print(json.dumps(row, sort_keys=True, default=str), flush=True)

def main():
    started=time.perf_counter()
    pk=pdk.load('sky130')
    doc=place(pk,json.loads((ROOT/'designs/half_adder/v1/generic.json').read_text()),seed=0,iterations=0).def_document()
    layers=_layer_models(pk); macros=_macro_geometry(pk); doc=explicit_supply_nets(doc,macros,layers)
    unit=doc.units_per_micron; vias=_via_models(pk,layers)
    geo=macro_geometry(doc,macros,{x.name:x.index for x in layers})
    blockers={i:[RouteBox(*b) for b in v] for i,v in geo.blockers.items()}
    access=[]
    for rects in geo.pins.values():
        access.extend((a.point.layer,a.box) for a in pin_access(rects,layers,unit,Point))
        for layer,box in rects:
            blockers.setdefault(layer,[]).append(RouteBox(*box))
    for pin in doc.pins:
        pt,rect=_top_pin_geometry(pin,layers,unit)
        blockers.setdefault(pt.layer,[]).append(RouteBox(*rect))
        access.append((pt.layer,rect))
    state=pickle.loads(STATE.read_bytes())
    emit({'control':'identity','state_sha256':__import__('hashlib').sha256(STATE.read_bytes()).hexdigest(),
          'identity':state['identity'],'die':doc.die_area,'unit':unit})
    emit({'control':'vpwr_state12_points','points':state['previous_routes']['VPWR'].points})
    source=Point(1,0,10580); target=Point(0,3220,7790)
    for label,aa in [('all_pins_access',access),('only_net1_pin_access',[(1,(0,10580,1,10581)),(0,(1090,12410,1780,13950)),(0,(2600,7590,3700,7990))])]:
        try:
            path=route_two(source,target,layers,vias,unit,doc.die_area,blockers,aa)
            emit({'control':'same_terminal_minimal','access':label,'ok':True,'points':path})
        except ValueError as exc:
            emit({'control':'same_terminal_minimal','access':label,'ok':False,'error':str(exc)})
    # Restore true same-net ownership.  The real net1 connections are a + both A pins.
    owned={i:list(bs) for i,bs in blockers.items()}
    for pin in doc.pins:
        pt,rect=_top_pin_geometry(pin,layers,unit)
        owned[pt.layer]=[RouteBox(b.x0,b.y0,b.x1,b.y1,NET1 if pin.name=='a' else None) for b in owned[pt.layer]]
    for key,rects in geo.pins.items():
        for layer,box in rects:
            owned[layer]=[RouteBox(b.x0,b.y0,b.x1,b.y1,NET1 if key[1] in ('A',) or key==('PIN','a') else None)
                          for b in owned[layer]]
    try:
        path=route_two(source,target,layers,vias,unit,doc.die_area,owned,access,net=NET1)
        emit({'control':'same_terminal_with_real_ownership','ok':True,'points':path})
    except ValueError as exc:
        emit({'control':'same_terminal_with_real_ownership','ok':False,'error':str(exc)})
    # Every emitted saved-state rectangle and actual measured conflict.
    previous=state['previous_routes']
    all_shapes={n:[shapes_for(b,layers,unit) for b in _path_geometry(r,layers,vias,unit,doc.die_area)]
                for n,r in previous.items()}
    pairs=list(conflict_pairs([b for shapes in all_shapes.values() for b in shapes]))
    unique=sorted(set((a.net,a.key,b.net,b.key) for a,b in pairs))
    emit({'control':'state12_conflicts','pair_count':len(pairs),'unique':unique})
    for i,(a,b) in enumerate(pairs):
        other=b.net if a.net==NET1 else a.net
        box=b.key[2] if a.net==NET1 else a.key[2]
        emit({'control':'hard_obstacle','index':i,'net':NET1,'other':other,'box':box})
    emit({'control':'done','elapsed_s':time.perf_counter()-started})

if __name__=='__main__': main()
