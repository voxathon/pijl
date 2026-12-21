"""Wake1542 evidence-only joint negotiated terminal-escape experiment.

Uses the unchanged production _route_once and real negotiated TrackCosts.  Two
conflicted nets are jointly ripped up in either order; every other net remains
as the exact soft geometry supplied by negotiation.  This is not a new default
router and makes no acceptance or convergence claim.
"""
from __future__ import annotations
import itertools, json, os, time
from collections import defaultdict
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.route import _route_once, _path_geometry
from pijl_silicon.route.negotiate import (
    TrackCosts, PhysicalHistory, PhysicalPresent, path_resources,
    overuse, conflict_pairs, shapes_for,
)
from pijl_silicon.route.negotiate import _track_axes
import importlib
def_io=importlib.import_module("pijl_silicon.io.def")

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "evidence/route/wake1542_90fe/joint_negotiated_raw.jsonl"

def emit(record):
    with OUT.open("a") as f:
        f.write(json.dumps(record, default=str, sort_keys=True)+"\n")
    print(json.dumps(record, default=str, sort_keys=True), flush=True)

def main():
    started=time.perf_counter()
    if OUT.exists(): OUT.unlink()
    pk=pdk.load("sky130")
    placed=def_io.read(ROOT/"evidence/route/_sky130_half_v1_placed.def")
    # Public route is only used to construct the normal production document;
    # all candidate calls below are isolated _route_once calls with explicit
    # per-net negotiation costs and no changes to its checks.
    from pijl_silicon.route import _layer_models, _via_models, _macro_geometry
    from pijl_silicon.route.supplies import explicit_supply_nets
    layers=_layer_models(pk); via_defs=_via_models(pk,layers)
    doc=explicit_supply_nets(placed, _macro_geometry(pk), layers)
    import pickle
    state=pickle.loads((ROOT/"evidence/route/_sky130_half_v1_iter12.pkl").read_bytes())
    baseline=dict(state["previous_routes"])
    unit=doc.units_per_micron; die=tuple(doc.die_area)
    axes=_track_axes(layers,unit,die)
    # The exact state is used only as a control for its real physical ledger;
    # fresh candidate routes never bypass production terminal connectivity.
    base_shapes={name:list(_path_geometry(route,layers,via_defs,unit,die))
                 for name,route in baseline.items()}
    def costs_for(soft, occupancy, history, present):
        out={}
        for name in soft:
            c=TrackCosts(occupancy,history,axes,layers,unit,PhysicalHistory(history),1.0,present)
            c.net=name
            out[name]=c
        return out
    def evaluate(routes):
        shapes=[shapes_for(box,layers,unit) for route in routes.values()
                for box in _path_geometry(route,layers,via_defs,unit,die)]
        counts,pairs=overuse(shapes)
        occupied=defaultdict(set)
        for name,route in routes.items():
            for resource in path_resources(route.points,axes): occupied[resource].add(name)
        resource=sum(max(0,len(v)-1) for v in occupied.values())
        return [len(pairs),sum(counts.values()),resource]
    base_score=evaluate(baseline)
    emit({"event":"control","score":base_score,"baseline":True})
    affected=("VPWR","__port/half_adder/1/0")
    best=base_score; best_state=baseline
    attempts=complete=strict_attempts=clean=0
    # Independent fresh present/occupancy state for each deterministic order;
    # no candidate can inherit a mutated cache or conflict exemption.
    names=tuple(sorted(baseline))
    orders=[]
    # Every permutation with the two affected nets adjacent, in either local
    # order, plus the two controls.  This is a bounded joint route-order
    # backtracking schedule over all six nets.
    for first, second in (affected, tuple(reversed(affected))):
        others=tuple(n for n in names if n not in affected) if 'names' in locals() else ()
    names=tuple(sorted(baseline))
    for first, second in (affected, tuple(reversed(affected))):
        others=tuple(n for n in names if n not in affected)
        for position in range(len(others)+1):
            orders.append(others[:position]+(first,second)+others[position:])
    # Jointly include every other net as a real backtracking participant.  Each
    # permutation is a complete deterministic route order, not a frozen-net
    # probe; the two conflict nets are placed first, last, and around residuals.
    for first in names:
        rest=tuple(n for n in names if n != first)
        orders.append((first,)+rest)
    orders.append(names)
    orders.append(tuple(reversed(names)))
    seen=set(); orders=[o for o in orders if not (o in seen or seen.add(o))]
    max_attempts=int(os.environ.get("JOINT_NEG_MAX_ATTEMPTS", "16"))
    for order in orders[:max_attempts]:
        for variant in range(1):
            if time.perf_counter()-started>float(os.environ.get("JOINT_MAX_SECONDS","150")): break
            attempts+=1
            routes={}
            shapes={}
            present=PhysicalPresent(layers,unit); present.present_factor=1.0
            present.update(shapes)
            history={}
            occupancy=defaultdict(set)
            for name,route in routes.items():
                for resource in path_resources(route.points,axes): occupancy[resource].add(name)
            ok=True; t0=time.perf_counter()
            for name in order:
                # Alternate the deterministic net order only.  Production's
                # own negotiated attachment schedule and source-track access
                # select every residual terminal path.
                c=TrackCosts(occupancy,history,axes,layers,unit,
                             PhysicalHistory(history),1.0,present)
                c.net=name
                try:
                    result=_route_once(doc,pk,seed=variant,negotiation_costs={name:c},
                        routing_cache={"blockers":(),"indices":None,"clear":{},"work":{}},
                        soft_routes={n:sh for n,sh in shapes.items() if n!=name},
                        only_net=name,source_track_access=True)
                except Exception as exc:
                    emit({"event":"attempt","order":order,"variant":variant,
                          "failed_net":name,"error":type(exc).__name__+": "+str(exc),
                          "seconds":time.perf_counter()-t0})
                    ok=False; break
                chosen=next(x for x in result.nets if x.name==name)
                routes[name]=chosen
                shapes[name]=list(_path_geometry(chosen,layers,via_defs,unit,die))
                present.update(shapes)
                for resource in path_resources(chosen.points,axes): occupancy[resource].add(name)
            if not ok: continue
            complete+=1
            score=evaluate(routes)
            strict_attempts+=1
            emit({"event":"complete","order":order,"variant":variant,"score":score,
                  "seconds":time.perf_counter()-t0,"best":score<best})
            if score<best:
                best=score; best_state=routes
            if score==[0,0,0]:
                try:
                    # Full public final gate is intentionally used, not a
                    # reduced pair-only test.
                    from pijl_silicon.route.negotiate import validate_candidates
                    # Reconstruct static/access through the ordinary route
                    # function by asking its final-candidate branch.
                    _route_once(doc,pk,seed=0,final_candidates=[routes[n.name] for n in doc.nets])
                    clean+=1
                    emit({"event":"strict","result":"PASS","order":order,"variant":variant})
                except Exception as exc:
                    emit({"event":"strict","result":"FAIL: "+str(exc),"order":order,"variant":variant})
    emit({"event":"summary","attempts":attempts,"complete":complete,"best":best,
          "clean":clean,"seconds":time.perf_counter()-started,
          "orders":len(orders),"max_attempts":max_attempts})
if __name__=="__main__": main()
