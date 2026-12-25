"""Exact state-12 transition probe; requires the rejected _route_once hook."""
import copy, json, pickle, time
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.route import (Point, RouteBox, _layer_models, _macro_geometry,
    _path_geometry, _top_pin_geometry, _via_models, _route_once, RouteError)
from pijl_silicon.route.geometry import macro_geometry, pin_access
from pijl_silicon.route.negotiate import conflict_pairs, shapes_for, validate_candidates, overuse
from pijl_silicon.route.supplies import explicit_supply_nets

ROOT = Path(__file__).resolve().parents[2]
STATE = Path(__file__).with_name('_sky130_half_v1_iter12.pkl')
NET1 = '__port/half_adder/1/0'

def emit(row):
    print(json.dumps(row, sort_keys=True, default=str), flush=True)

def as_json_points(points):
    return [[p.layer,p.x,p.y] for p in points]

def main():
    started=time.perf_counter()
    pk=pdk.load('sky130')
    doc=place(pk,json.loads((ROOT/'designs/half_adder/v1/generic.json').read_text()),seed=0,iterations=0).def_document()
    layers=_layer_models(pk); macros=_macro_geometry(pk); doc=explicit_supply_nets(doc,macros,layers)
    unit=doc.units_per_micron; vias=_via_models(pk,layers)
    state=pickle.loads(STATE.read_bytes())
    previous=state['previous_routes']
    all_shapes={n:[shapes_for(b,layers,unit) for b in _path_geometry(r,layers,vias,unit,doc.die_area)]
                for n,r in previous.items()}
    pairs=list(conflict_pairs([b for shapes in all_shapes.values() for b in shapes]))
    emit({'event':'before','pair_count':len(pairs),'unique_pairs':sorted(set((a.net,a.key,b.net,b.key) for a,b in pairs))})
    # The exact four hard rectangles are the rejected experiment's geometry,
    # not a newly generalized obstacle rule.  Keep other nets soft here.
    hard={}
    for i,(a,b) in enumerate(pairs):
        other=b.net if a.net==NET1 else a.net
        box=b.key[2] if a.net==NET1 else a.key[2]
        hard.setdefault(other,[]).append(RouteBox(*box,NET1, a.key[0] if a.net==NET1 else b.key[0]))
        emit({'event':'hard','index':i,'net':other,'box':box})
    soft={n:[RouteBox(*s.key[2],n,s.key[0]) for s in ss] for n,ss in all_shapes.items() if n!=NET1}
    results={}
    for name,old in previous.items():
        if name != 'VPWR':
            continue
        # VPWR's own saved shape is negotiable; only the foreign net1 shape is hard.
        self_soft={n:shapes for n,shapes in soft.items() if n!=name}
        trial_doc=copy.deepcopy(doc)
        try:
            trial=_route_once(trial_doc,pk,seed=0,only_net=name,
                              negotiation_costs={name:None}, routing_cache={"blockers":(),"indices":None,"clear":{}},
                              conflict_obstacles={name:hard.get(name,[])},
                              soft_routes=self_soft)
            new=trial.nets[0]
            results[name]=new
            emit({'event':'rerouted','net':name,'connections':new.connections,'points':as_json_points(new.points),
                  'vias':[[v.name,v.x,v.y] for v in new.vias]})
        except Exception as exc:
            emit({'event':'reroute_failed','net':name,'error':str(exc)})
            # Repeat with no saved soft shapes: distinguish a missing legal
            # topology from a candidate-preservation/ownership interaction.
            try:
                bare=_route_once(copy.deepcopy(doc),pk,seed=0,only_net=name, negotiation_costs={name:None}, routing_cache={"blockers":(),"indices":None,"clear":{}}, conflict_obstacles={name:[]})
                emit({'event':'bare_vpwr','ok':True,'points':as_json_points(bare.nets[0].points)})
            except Exception as bare_exc:
                emit({'event':'bare_vpwr','ok':False,'error':str(bare_exc)})
            results[name]=None
    for name,new in results.items():
        if new is None:
            continue
        trial_shapes={n:list(ss) for n,ss in all_shapes.items()}
        trial_shapes[name]=[shapes_for(b,layers,unit) for b in _path_geometry(new,layers,vias,unit,doc.die_area)]
        emit({'event':'new_geometry','net':name,'boxes':[list(b.box) for b in _path_geometry(new,layers,vias,unit,doc.die_area) if b.layer is not None]})
        trial_pairs=list(conflict_pairs([b for ss in trial_shapes.values() for b in ss]))
        emit({'event':'after_vpwr','pair_count':len(trial_pairs),
              'unique':sorted(set((a.net,a.key,b.net,b.key) for a,b in trial_pairs))})
        # Try net1 alone against the exact new VPWR geometry.  Other saved
        # candidates remain soft, so this is a terminal/topology isolation.
        other_soft={n:[RouteBox(*s.key[2],n,s.key[0]) for s in ss]
                    for n,ss in trial_shapes.items() if n not in (NET1,name)}
        other_soft[name]=[RouteBox(*s.key[2],name,s.key[0]) for s in trial_shapes[name]]
        try:
            net1=_route_once(copy.deepcopy(doc),pk,seed=0,only_net=NET1,
                             negotiation_costs={NET1:None}, routing_cache={"blockers":(),"indices":None,"clear":{}},
                             soft_routes=other_soft, conflict_obstacles={NET1:[]})
            emit({'event':'net1_after_vpwr','ok':True,'points':as_json_points(net1.nets[0].points),
                  'vias':[[v.name,v.x,v.y] for v in net1.nets[0].vias]})
        except Exception as exc:
            emit({'event':'net1_after_vpwr','ok':False,'error':str(exc)})
        # Exact final gate: all candidates, static geometry and terminal access.
        candidates=[]
        for n,old in previous.items():
            if n==name:
                candidates.append(new)
            elif n==NET1:
                try:
                    candidates.append(net1.nets[0])
                except NameError:
                    pass
            else:
                candidates.append(old)
        if len(candidates)==len(previous):
            geo=macro_geometry(doc,macros,{x.name:x.index for x in layers})
            blockers=[RouteBox(*b) for bs in geo.blockers.values() for b in bs]
            pin_rects={}; pin_points={}; access=[]; top_rects={}
            for key,rects in geo.pins.items():
                for aa in pin_access(rects,layers,unit,Point):
                    pin_points.setdefault(key,[]).append(aa.point)
                    pin_rects.setdefault(key,[]).append((aa.point.layer,aa.box))
                    access.append((aa.point.layer,aa.box))
                for layer,box in rects:
                    blockers.append(RouteBox(*box))
            for pin in doc.pins:
                pt,rect=_top_pin_geometry(pin,layers,unit)
                key=('PIN',pin.name);pin_points[key]=[pt];top_rects[key]=[(pt.layer,rect)]
                blockers.append(RouteBox(*rect));access.append((pt.layer,rect))
            try:
                validate_candidates(candidates,layers,vias,unit,doc.die_area,blockers,access,pin_points)
                emit({'event':'exact_final_gate','ok':True})
            except Exception as exc:
                emit({'event':'exact_final_gate','ok':False,'error':str(exc)})
    emit({'event':'done','elapsed_s':time.perf_counter()-started})

if __name__=='__main__': main()
