"""Assemble real PDK cell GDS and routed geometry without normalising cells."""
from __future__ import annotations
import struct
from pathlib import Path
from ..io import gds as io
from ..io import lef
from .geometry import pin_access
from . import _top_pin_geometry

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

# The GDS datatype used for labels is distinct from the drawing datatype.
# These are exact identities from each installed Magic GDS-input layer table,
# not a convention inferred from drawing numbers.  Missing PDK mappings are
# explicit rather than silently emitted as text on a drawing layer.
TEXT_LAYERS = {
 "gf180mcu": {"m1":(34,10), "m2":(36,10), "m3":(42,10),
              "m4":(46,10), "m5":(81,10), "nwell":(21,10),
              "pwell":(204,10)},
}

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

def label(layer:int, datatype:int, x:int, y:int, value:str):
    """One zero-size GDS text element, with explicit layer/texttype."""
    records=[rec(io.TEXT),rec(io.LAYER,2,i2(layer)),rec(io.TEXTTYPE,2,i2(datatype)),
             rec(io.XY,3,struct.pack(">ii",x,y)),rec(io.STRING,6,text(value)),rec(io.ENDEL)]
    return io.GDSElement(records)

def _transform_box(box, orient:str, unit:int):
    """Transform integer-DBU LEF rectangles using the GDS orientation."""
    angle,reflect=ORIENT[orient or "N"]
    out=[]
    for x,y in ((box[0],box[1]),(box[2],box[1]),(box[2],box[3]),(box[0],box[3])):
        if reflect: y=-y
        if angle==90: x,y=-y,x
        elif angle==180: x,y=-x,-y
        elif angle==270: x,y=y,-x
        out.append((x,y))
    return (min(p[0] for p in out),min(p[1] for p in out),
            max(p[0] for p in out),max(p[1] for p in out))

def _inside(point, box):
    return box[0]<=point[0]<=box[2] and box[1]<=point[1]<=box[3]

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
    library=lef.read(pdk.cell_lef_path)
    unit=result.document.units_per_micron
    macros={m.name:m for m in library.macros}
    # The last route segment enters a cell pin.  Use that LEF PORT's declared
    # width for the redundant final neck: GF180 inv_1 declares 230/330 nm M1
    # pins while its minimum routing width is only 115 nm.  The route points,
    # vias and Manhattan metrics remain unchanged.
    from . import Point
    physical_terminals={}
    for comp in result.document.components:
        place=comp.placement
        for pin in macros[comp.macro].pins:
            if pin.use in {"POWER","GROUND"}: continue
            boxes=[]
            for port in pin.ports:
                for geometry in port.layers:
                    if geometry.name not in {l.name for l in result.layers}: continue
                    for shape in geometry.shapes:
                        if shape.kind!="RECT": continue
                        dbu=tuple(round(v*unit) for v in shape.numbers())
                        b=_transform_box(dbu,place.orientation,unit)
                        boxes.append((b[0]+place.x,b[1]+place.y,b[2]+place.x,b[3]+place.y))
            if boxes:
                physical_terminals[(comp.name,pin.name)]=(geometry.name,boxes)
    # Signal labels are attached to an actual emitted route rectangle.  An
    # off-grid pin entry may be its endpoint; a missing route is an error.
    route_boxes={}
    for net in result.nets:
        boxes=[]
        for a,b in zip(net.points,net.points[1:]):
            if a.layer!=b.layer or (a.x==b.x and a.y==b.y): continue
            layer=result.layers[a.layer]
            width=max(1,round(layer.width*unit))
            for conn in net.connections:
                terminal=physical_terminals.get(conn)
                if terminal is None or terminal[0]!=layer.name: continue
                for pin_box in terminal[1]:
                    if _inside((b.x,b.y),pin_box):
                        width=max(width,pin_box[3]-pin_box[1])
            if a.y==b.y:
                box=(min(a.x,b.x),a.y-width//2,max(a.x,b.x),a.y+(width-width//2))
            elif a.x==b.x:
                box=(a.x-width//2,min(a.y,b.y),a.x+(width-width//2),max(a.y,b.y))
            else: raise ValueError(f"diagonal route edge on {net.name}")
            boxes.append((layer.name,box))
        route_boxes[net.name]=boxes
    # Power/body pins not present in placed DEF still need physical wrapper
    # labels for hierarchical LVS.  Their location comes only from actual
    # placed LEF PORT rectangles, never from a cell-name or coordinate guess.
    supply=[]
    for comp in result.document.components:
        macro=macros[comp.macro]
        place=comp.placement
        for pin in macro.pins:
            if pin.use not in {"POWER","GROUND"}: continue
            for port in pin.ports:
                for geometry in port.layers:
                    for shape in geometry.shapes:
                        if shape.kind!="RECT": continue
                        box=shape.numbers()
                        dbu=tuple(round(v*unit) for v in box)
                        transformed=_transform_box(dbu,place.orientation,unit)
                        supply.append((pin.name,geometry.name,
                                       (transformed[0]+place.x,transformed[1]+place.y,
                                        transformed[2]+place.x,transformed[3]+place.y)))
    text_layers=TEXT_LAYERS.get(pdk.name,{})
    labels=[]
    for pin in result.document.pins:
        point,_rect = _top_pin_geometry(pin,result.layers,unit)
        x,y=point.x,point.y
        candidates=[(name,box) for name,box in route_boxes.get(pin.net,())
                    if name.lower() in {"metal1","met1"} and _inside((x,y),box)]
        if not candidates:
            raise ValueError(f"DEF pin {pin.name} has no connected routed-metal label point")
        layer_name,box=candidates[0]
        labels.append((pin.name,layer_name,x,y))
    # One label per physical supply net, at a connected top-cell rail centre.
    # Well/body supplies have no rail, so their own well PORT is sufficient.
    for name,layer_name,box in supply:
        if name not in {pin.name for pin in result.document.pins}:
            if layer_name.lower() in {"nwell","pwell"}:
                labels.append((name,layer_name,(box[0]+box[2])//2,(box[1]+box[3])//2))
    for name in ("VDD","VSS","VPWR","VGND"):
        if any(item[0]==name for item in labels): continue
        candidates=[(layer,box) for pin_name,layer,box in supply if pin_name==name
                    and layer.lower() in {"metal1","met1"}]
        if candidates:
            layer_name,box=candidates[0]
            labels.append((name,layer_name,(box[0]+box[2])//2,(box[1]+box[3])//2))
    for name,layer_name,x,y in labels:
        # Well text does not require a routing-layer mapping.  Metal names
        # are canonicalized through the exact source-backed alias table.
        pdk_layer=layer_name.lower()
        if pdk_layer in {"metal1","met1"}:
            canonical=resolve(layer_name)
            pdk_layer={v.key:v.name for v in pdk.gds_layers()}[canonical]
        if pdk_layer not in text_layers:
            raise ValueError(f"no installed Magic text mapping for {pdk.name} {pdk_layer}")
    source=io.read(pdk.cell_gds_path)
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
    layer_ids={v.key:v.name for v in pdk.gds_layers()}
    for name,layer_name,x,y in labels:
        pdk_layer=layer_name.lower()
        if pdk_layer in {"metal1","met1"}:
            pdk_layer=layer_ids[resolve(layer_name)]
        lid,dt=text_layers[pdk_layer]
        elements.append(label(lid,dt,coord(x),coord(y),name))
    for net in result.nets:
        for a,b in zip(net.points,net.points[1:]):
            if a.layer!=b.layer or (a.x==b.x and a.y==b.y): continue
            layer=result.layers[a.layer]
            width_dbu=round(layer.width*unit)
            for conn in net.connections:
                terminal=physical_terminals.get(conn)
                if terminal is None or terminal[0]!=layer.name: continue
                for pin_box in terminal[1]:
                    if _inside((b.x,b.y),pin_box):
                        width_dbu=max(width_dbu,pin_box[3]-pin_box[1])
            # Do not flare a turn inside a cell PORT: child obstruction metal
            # does not merge with top metal for DRC.  The straight vertical
            # escape may widen; the horizontal trunk remains at LEF width.
            terminal_box=None
            if any(_inside((b.x,b.y),box) for name,boxes in physical_terminals.values()
                   if name==layer.name for box in boxes):
                if a.x!=b.x:
                    terminal_box=next(box for name,boxes in physical_terminals.values()
                                      if name==layer.name for box in boxes
                                      if _inside((b.x,b.y),box))
            width=max(1,coord(width_dbu))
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

__all__=["write_routed_gds","mappings","boundary","sref","label"]
