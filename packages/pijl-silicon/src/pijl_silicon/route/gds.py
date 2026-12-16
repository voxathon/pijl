"""Assemble real PDK cell GDS and routed geometry without normalising cells."""
from __future__ import annotations
import struct
from pathlib import Path
from ..io import gds as io

# LEF routing/via names to source-tracked Magic raw-GDS names.  This table is
# deliberately explicit: numeric layer guessing and unknown-layer fallbacks
# are not acceptable in physical output.
ALIASES = {
 "gf180mcu": {"metal1":"m1", "metal2":"m2", "metal3":"m3", "metal4":"m4", "metal5":"m5", "via1":"via1", "via2":"via2", "via3":"via3", "via4":"via4"},
 "sky130": {"li1":"li1", "met1":"m1", "met2":"m2", "met3":"m3", "met4":"m4", "met5":"m5", "mcon":"mcon", "via":"via1", "via1":"via1", "via2":"via2", "via3":"via3", "via4":"via4"},
 "ihp-sg13g2": {"metal1":"m1", "metal2":"m2", "metal3":"m3", "metal4":"m4", "metal5":"m5", "topmetal1":"m6", "topmetal2":"m7", "cont":"cont", "via1":"via1", "via2":"via2", "via3":"via3", "via4":"via4", "via5":"via5", "via6":"via6"},
}
# DEF orientation to GDS rotation and reflection.  GDS reflects X (y -> -y)
# before applying its angle.
ORIENT = {"N":(0,False), "E":(90,False), "S":(180,False), "W":(270,False),
          "FN":(0,True), "FS":(180,True), "FE":(270,True), "FW":(90,True)}

def rec(kind:int, dtype:int=0, payload:bytes=b""):
    return io.GDSRecord(kind,dtype,payload)

def i2(value:int):
    return int(value).to_bytes(2,"big",signed=True)

def text(value:str):
    raw=value.encode("ascii")
    return raw+(b"\0" if len(raw)%2 else b"")

def sref(name:str, x:int, y:int, orient:str):
    angle, reflect=ORIENT[orient or "N"]
    records=[rec(io.SREF),rec(io.SNAME,6,text(name))]
    if reflect or angle:
        records.append(rec(io.STRANS,1,i2(0x8000 if reflect else 0)))
    if angle:
        records.append(rec(io.ANGLE,5,io.encode_real8(angle)))
    records += [rec(io.XY,3,struct.pack(">ii",x,y)),rec(io.ENDEL)]
    return io.GDSElement(records)

def boundary(layer:int, datatype:int, box:tuple[int,int,int,int]):
    x0,y0,x1,y1=box
    if x1<=x0 or y1<=y0:
        raise ValueError(f"degenerate GDS rectangle {box}")
    points=((x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0))
    records=[rec(io.BOUNDARY),rec(io.LAYER,2,i2(layer)),rec(io.DATATYPE,2,i2(datatype)),
             rec(io.XY,3,b"".join(struct.pack(">ii",x,y) for x,y in points)),rec(io.ENDEL)]
    return io.GDSElement(records)

def mappings(pdk):
    ids={v.name:v.key for v in pdk.gds_layers()}
    aliases=ALIASES[pdk.name]
    def resolve(name:str):
        try: return ids[aliases[name.lower()]]
        except KeyError as exc:
            raise KeyError(f"no exact GDS mapping for routed layer {name}") from exc
    return resolve

def write_routed_gds(result, path, pdk):
    resolve=mappings(pdk)
    # Validate all mappings before creating an output file.
    used={l.name for n in result.nets for p in n.points for l in [result.layers[p.layer]]}
    used |= {name for n in result.nets for v in n.vias for model in [next(m for m in result.vias.values() if m.name==v.name)] for name,_ in model.rectangles}
    for name in sorted(used): resolve(name)
    source=io.read(pdk.cell_gds_path)
    unit=result.document.units_per_micron
    user,db=source.units
    gds_per_def=(1e-6/unit)/db
    if gds_per_def<=0: raise ValueError("invalid DEF/GDS database units")
    def coord(v): return int(round(v*gds_per_def))
    names={s.name for s in source.structures}
    elements=[]
    for comp in result.document.components:
        if comp.macro not in names: raise ValueError(f"macro {comp.macro} absent from PDK cell GDS")
        place=comp.placement
        if place is None or place.x is None or place.y is None or place.orientation not in ORIENT:
            raise ValueError(f"component {comp.name} lacks supported placement")
        elements.append(sref(comp.macro,coord(place.x),coord(place.y),place.orientation))
    for net in result.nets:
        for a,b in zip(net.points,net.points[1:]):
            if a.layer!=b.layer or (a.x==b.x and a.y==b.y): continue
            layer=result.layers[a.layer]
            width=max(1,coord(round(layer.width*unit)))
            ax,ay,bx,by=coord(a.x),coord(a.y),coord(b.x),coord(b.y)
            if ay==by:
                box=(min(ax,bx),ay-width//2,max(ax,bx),ay+(width-width//2))
            elif ax==bx:
                box=(ax-width//2,min(ay,by),ax+(width-width//2),max(ay,by))
            else: raise ValueError(f"diagonal route edge on {net.name}")
            lid,dt=resolve(layer.name); elements.append(boundary(lid,dt,box))
        for via in net.vias:
            models=[m for m in result.vias.values() if m.name==via.name]
            if len(models)!=1: raise ValueError(f"no unique geometry for via {via.name}")
            for layer_name,rect in models[0].rectangles:
                x0,y0,x1,y1=rect
                box=(coord(via.x+round(x0*unit)),coord(via.y+round(y0*unit)),coord(via.x+round(x1*unit)),coord(via.y+round(y1*unit)))
                lid,dt=resolve(layer_name); elements.append(boundary(lid,dt,box))
    top=io.GDSStructure(result.document.design,prefix=[rec(io.BGNSTR),rec(io.STRNAME,6,text(result.document.design))],elements=elements,suffix=[rec(io.ENDSTR)])
    out=io.GDSLibrary(prefix=source.prefix,structures=source.structures+[top],suffix=source.suffix)
    io.write(out,path)

__all__=["write_routed_gds","mappings","boundary","sref"]
