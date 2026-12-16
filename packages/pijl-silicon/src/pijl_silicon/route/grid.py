"""Deterministic preferred-direction A* with explicit geometric blockers."""
from __future__ import annotations
import heapq
from math import ceil,floor

def values(lo,hi,step,base):
    return [base+k*step for k in range(ceil((lo-base)/step),floor((hi-base)/step)+1)]

def overlap(a,b):
    return max(a[0],b[0])<min(a[2],b[2]) and max(a[1],b[1])<min(a[3],b[3])

def route_two(start,end,layers,vias,unit,die,blockers,access=()):
    from . import Point
    if hasattr(start,"layer") or hasattr(end,"layer"):
        start=(start.layer,start.x,start.y) if hasattr(start,"layer") else start
        end=(end.layer,end.x,end.y) if hasattr(end,"layer") else end
    lo_x,lo_y,hi_x,hi_y=die
    coords={}
    for layer in layers:
        step=round(layer.pitch*unit);base=round(layer.offset*unit)
        if step<=0:raise ValueError("nonpositive routing pitch")
        xs=values(lo_x,hi_x,step,base) if layer.direction=="VERTICAL" else [lo_x,hi_x]
        ys=values(lo_y,hi_y,step,base) if layer.direction=="HORIZONTAL" else [lo_y,hi_y]
        for p in (start,end):
            if p[0]==layer.index:
                xs=sorted(set(xs+[p[1]]));ys=sorted(set(ys+[p[2]]))
        coords[layer.index]=(xs,ys,{x:i for i,x in enumerate(xs)},{y:i for i,y in enumerate(ys)})
    def wire_box(a,b):
        half=max(1,round(layers[a[0]].width*unit))/2
        return (min(a[1],b[1])-half,min(a[2],b[2])-half,max(a[1],b[1])+half,max(a[2],b[2])+half)
    def edge_clear(a,b):
        box=wire_box(a,b)
        for obstacle in blockers.get(a[0],()):
            if not overlap(box,obstacle):continue
            allowed=((a in (start,end) and (a[0],tuple(obstacle)) in access) or
                     (b in (start,end) and (b[0],tuple(obstacle)) in access))
            if not allowed:return False
        return True
    def via_clear(a,b):
        model=vias.get(tuple(sorted((a[0],b[0]))))
        if model is None:return False
        # Both via endpoints must lie on their real preferred-direction track.
        for layer in (layers[a[0]],layers[b[0]]):
            step=round(layer.pitch*unit);base=round(layer.offset*unit)
            coordinate=a[1] if layer.direction=="VERTICAL" else a[2]
            if (coordinate-base)%step:return False
        by_name={x.name.lower():x.index for x in layers}
        for name,rect in model.rectangles:
            if name.lower() not in by_name:continue  # cut layers have no wire grid
            l=by_name[name.lower()];x0,y0,x1,y1=rect
            box=(a[1]+round(x0*unit),a[2]+round(y0*unit),a[1]+round(x1*unit),a[2]+round(y1*unit))
            for other in blockers.get(l,()):
                if not overlap(box,other):continue
                allowed=a in (start,end) and (l,tuple(other)) in access
                if not allowed:return False
        return True
    serial=0;cost={start:0};parent={start:None};queue=[(0,0,start)];seen=set()
    while queue:
        _,_,p=heapq.heappop(queue)
        if p in seen:continue
        seen.add(p)
        if p==end:
            out=[]
            while p is not None:out.append(p);p=parent[p]
            return [Point(*p) for p in out[::-1]]
        l,x,y=p;xs,ys,xi,yi=coords[l];moves=[]
        if layers[l].direction=="HORIZONTAL":
            for j in (yi[y]-1,yi[y]+1):
                if 0<=j<len(ys):moves.append((l,x,ys[j]))
        else:
            for i in (xi[x]-1,xi[x]+1):
                if 0<=i<len(xs):moves.append((l,xs[i],y))
        # A pin may lie off-grid in its preferred axis; connect it to adjacent
        # tracks along the preferred direction, never diagonally.
        if layers[l].direction=="HORIZONTAL":
            moves.extend((l,q,y) for q in xs if q!=x)
        else:
            moves.extend((l,x,q) for q in ys if q!=y)
        moves.extend(((l-1,x,y),(l+1,x,y)))
        for q in moves:
            if not 0<=q[0]<len(layers):continue
            qxs,qys,_,_=coords[q[0]]
            if q[1] not in qxs or q[2] not in qys:continue
            if q[0]==l:
                if not edge_clear(p,q):continue
                distance=abs(q[1]-x)+abs(q[2]-y);extra=distance
                # Avoid expensive all-to-all off-grid edges on normal grids.
                if layers[l].direction=="HORIZONTAL" and x not in (lo_x,hi_x,start[1],end[1]) and q[1] not in (lo_x,hi_x,start[1],end[1]):continue
                if layers[l].direction=="VERTICAL" and y not in (lo_y,hi_y,start[2],end[2]) and q[2] not in (lo_y,hi_y,start[2],end[2]):continue
            else:
                if not via_clear(p,q):continue
                extra=round(2*layers[l].pitch*unit)
            new=cost[p]+extra
            if new<cost.get(q,10**30):
                cost[q]=new;parent[q]=p;serial+=1
                h=abs(q[1]-end[1])+abs(q[2]-end[2])+abs(q[0]-end[0])*round(2*layers[l].pitch*unit)
                heapq.heappush(queue,(new+h,serial,q))
    raise ValueError(f"no obstruction-free route from {start} to {end}")
