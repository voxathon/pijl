"""Assemble real PDK cell GDS and routed geometry without normalising cells."""
from __future__ import annotations
import struct
from fractions import Fraction
from pathlib import Path
from ..io import gds as io
from ..io import lef
from .geometry import pin_access
from . import _top_pin_geometry, _via_models, _path_geometry, layer_by_index

# LEF routing/via names to source-tracked Magic raw-GDS names.  This table is
# deliberately explicit: numeric layer guessing and unknown-layer fallbacks
# are not acceptable in physical output.
ALIASES = {
 "gf180mcu": {"metal1":"m1", "metal2":"m2", "metal3":"m3", "metal4":"m4", "metal5":"m5", "via1":"via1", "via2":"via2", "via3":"via3", "via4":"via4"},
 "sky130": {"li1":"li1", "met1":"m1", "met2":"m2", "met3":"m3", "met4":"m4", "met5":"m5", "mcon":"mcon", "via":"via1", "via1":"via1", "via2":"via2", "via3":"via3", "via4":"via4"},
 "ihp-sg13g2": {"metal1":"m1", "metal2":"m2", "metal3":"m3", "metal4":"m4", "metal5":"m5", "topmetal1":"m6", "topmetal2":"m7", "cont":"cont", "via1":"via1", "via2":"via2", "via3":"via3", "via4":"via4", "topvia1":"via5", "topvia2":"via6"},
}
# Physical wrapper TEXT uses each design's logical top-level DEF port names.
# Child instances retain the installed cell's primitive interface; those names
# are not promoted to wrapper ports.  sky130 retains its established explicit
# connectivity-derived spelling mapping below, without a generic case fold or
# renaming unrelated user ports.

# DEF orientation to GDS rotation and reflection.  GDS reflects X (y -> -y)
# before applying its angle.
ORIENT = {"N":(0,False), "E":(270,False), "S":(180,False), "W":(90,False),
          "FN":(180,True), "FS":(0,True), "FE":(90,True), "FW":(270,True)}

# These are exact port-label identities from each installed Magic CIF input
# layer table, not conventions inferred from drawing numbers.  In particular,
# sky130 imports datatype 16 with ``labels ...PIN port`` while datatype 5 is
# ``labels ...TXT text`` and therefore does not declare an extracted port.
# GF180 uses its port-bearing TXT identity; IHP likewise uses PIN datatype 2.
# Missing PDK mappings fail explicitly rather than emitting drawing text.
TEXT_LAYERS = {
 "gf180mcu": {"m1":(34,10), "m2":(36,10), "m3":(42,10),
              "m4":(46,10), "m5":(81,10), "nwell":(21,10),
              "pwell":(204,10)},
 "sky130": {"m1":(68,16), "m2":(69,16), "m3":(70,16),
            "m4":(71,16), "m5":(72,16), "nwell":(64,16),
            "pwell":(122,16), "li1":(67,16)},
 "ihp-sg13g2": {"m1":(8,2), "m2":(10,2), "m3":(30,2),
                "m4":(50,2), "m5":(67,2), "m6":(126,2),
                "m7":(134,2), "nwell":(31,2), "pwell":(40,2)},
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
        records.append(rec(io.STRANS,1,(0x8000 if reflect else 0).to_bytes(2,"big")))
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

def physical_port_names(document, pdk_name: str):
    """Return physical GDS TEXT spellings for logical top-level DEF ports.

    Logical net and pin names remain untouched for extraction/RC consumers.
    """
    if pdk_name != "sky130":
        return {}
    names = {}
    for net in document.nets:
        logical = [pin for instance, pin in net.connections if instance == "PIN"]
        physical = [pin for instance, pin in net.connections if instance != "PIN"]
        for name in logical:
            for primitive_pin in physical:
                previous = names.setdefault(name, primitive_pin)
                if previous != primitive_pin:
                    raise ValueError(
                        f"ambiguous physical top port {name!r}: "
                        f"{previous!r} versus {primitive_pin!r}")
    owners = {}
    for logical, physical in names.items():
        previous = owners.setdefault(physical, logical)
        if previous != logical:
            raise ValueError(
                f"physical top port {physical!r} is shared by "
                f"logical ports {previous!r} and {logical!r}")
    return names


def mappings(pdk):
    ids={v.name:v.key for v in pdk.gds_layers()}
    aliases=ALIASES[pdk.name]
    def resolve(name:str):
        try: return ids[aliases[name.lower()]]
        except KeyError as exc:
            raise KeyError(f"no exact GDS mapping for routed layer {name}") from exc
    return resolve

def def_dbu_to_gds(value: int, units_per_micron: int, gds_db_unit: float) -> int:
    """Convert one DEF DBU coordinate to GDS database units exactly.

    ``value / units_per_micron`` is micrometres; GDS coordinates are divided
    by the library's database-unit size in metres.  A decimal-rational scale
    avoids binary-float drift and uses one deterministic half-away-from-zero
    rule for both positive and negative coordinates.
    """
    if units_per_micron <= 0 or gds_db_unit <= 0:
        raise ValueError("DEF and GDS database units must be positive")
    scale = Fraction(1, units_per_micron * 1_000_000) / Fraction(str(gds_db_unit))
    scaled = abs(value * scale)
    quotient, remainder = divmod(scaled.numerator, scaled.denominator)
    rounded = quotient + int(2 * remainder >= scaled.denominator)
    return rounded if value >= 0 else -rounded


def route_geometry_boxes(result, pdk, *, gds_db_unit: float | None = None):
    """Canonical centreline/via GDS-unit rectangles for routing and RC.

    Returns ``(net_name, (gds_layer, datatype), (x0,y0,x1,y1))``.  This is
    the sole centreline/via-to-polygon conversion used by the writer and
    physical extraction; cell SREFs and text labels are not route rectangles.
    Coordinates use the installed cell GDS library's actual ``UNITS`` record.
    """
    resolve=mappings(pdk)
    unit=result.document.units_per_micron
    via_models=_via_models(pdk,result.layers)
    if gds_db_unit is None:
        _user, gds_db_unit = io.read(pdk.cell_gds_path).units
    def coord(value):
        return def_dbu_to_gds(value, unit, gds_db_unit)
    # Resolve every cut before emitting anything. Cut rectangles use the via
    # master's actual cut layer, not a routing-layer index (which is None).
    for net in result.nets:
        for via in net.vias:
            resolve(via.cut)
    out=[]
    for net in result.nets:
        for box in _path_geometry(net,result.layers,via_models,unit,result.document.die_area):
            if box.layer is None:
                assert box.layer_name is not None
                layer_name=box.layer_name
            else:
                layer_name=layer_by_index(result.layers, box.layer).name
            out.append((net.name,resolve(layer_name),
                        (coord(box.x0),coord(box.y0),coord(box.x1),coord(box.y1))))
    return tuple(out)


def _disjoint_rectangles(boxes):
    """Exact cover of same-net rectangles with no positive-area overlaps.

    Splitting on existing integer rectangle edges removes artificial internal
    GDS seams.  It never enlarges, rounds, or moves occupied geometry.
    """
    boxes = tuple(dict.fromkeys(tuple(map(int, box)) for box in boxes))
    if not boxes:
        return []
    if any(x1 <= x0 or y1 <= y0 for x0, y0, x1, y1 in boxes):
        raise ValueError("route GDS cover requires positive-area rectangles")
    xs = sorted({x for box in boxes for x in (box[0], box[2])})
    ys = sorted({y for box in boxes for y in (box[1], box[3])})
    xi, yi = {x: i for i, x in enumerate(xs)}, {y: i for i, y in enumerate(ys)}
    occupied = set()
    for x0, y0, x1, y1 in boxes:
        for ix in range(xi[x0], xi[x1]):
            for iy in range(yi[y0], yi[y1]):
                occupied.add((ix, iy))
    rows = []
    for iy in range(len(ys) - 1):
        ix = 0
        while ix < len(xs) - 1:
            if (ix, iy) not in occupied:
                ix += 1
                continue
            start = ix
            while ix + 1 < len(xs) - 1 and (ix + 1, iy) in occupied:
                ix += 1
            rows.append((xs[start], ys[iy], xs[ix + 1], ys[iy + 1]))
            ix += 1
    # Merge equal-width vertically adjacent rows, preserving disjointness.
    pending = set(rows)
    out = []
    while pending:
        x0, y0, x1, y1 = min(pending)
        pending.remove((x0, y0, x1, y1))
        changed = True
        while changed:
            changed = False
            for box in sorted(pending):
                if box[:3] == (x0, y1, x1):
                    pending.remove(box)
                    y1 = box[3]
                    changed = True
                    break
        out.append((x0, y0, x1, y1))
    expected = sum((xs[ix + 1] - xs[ix]) * (ys[iy + 1] - ys[iy])
                   for ix, iy in occupied)
    actual = sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in out)
    if actual != expected:
        raise ValueError("route GDS cover changed occupied area")
    return sorted(out)


def net_gds_boxes(result, pdk, *, gds_db_unit: float | None = None):
    """Exact non-overlapping rectangles emitted by ``write_routed_gds``.

    Via cuts stay individual.  Different nets/layers and disconnected
    components are never combined.  ``route_geometry_boxes`` remains the
    original centreline/via model for connectivity and RC extraction.
    """
    source = route_geometry_boxes(result, pdk, gds_db_unit=gds_db_unit)
    resolve = mappings(pdk)
    cut_ids = {resolve(via.cut) for net in result.nets for via in net.vias}
    groups = {}
    order = []
    for net, identity, box in source:
        key = ("cut", len(order)) if identity in cut_ids else (net, identity)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append((net, identity, box))
    out = []
    for key in order:
        items = groups[key]
        if key[0] == "cut":
            out.extend(items)
            continue
        pending = list(items)
        while pending:
            component = [pending.pop(0)]
            changed = True
            while changed:
                changed = False
                for item in list(pending):
                    box = item[2]
                    if any(box[0] <= other[2][2] and other[2][0] <= box[2]
                           and box[1] <= other[2][3] and other[2][1] <= box[3]
                           for other in component):
                        pending.remove(item)
                        component.append(item)
                        changed = True
            net, identity = component[0][:2]
            out.extend((net, identity, box)
                       for box in _disjoint_rectangles([item[2] for item in component]))
    return tuple(out)


def extract_serialized_rc(result, source, pdk, top: str | None = None):
    """Verify the exact serialized cover, then extract canonical route RC.

    The temporary in-memory library contains the original route rectangles,
    not modified physics or inferred connectivity.  The public extractor's
    complete top-level GDS equality check runs on this source model; via
    association and all electrical computations remain unchanged.  Actual
    output bytes are produced separately by ``write_routed_gds`` and checked
    by the same net-attributed cover function.
    """
    from ..extract.rc import extract_routed_rc
    from ..io.gds import GDSLibrary, read
    from . import RouteResult
    # The public extractor consumes a GDSLibrary, so use the installed cells
    # and labels but substitute only the top-level route boundary rectangles.
    library = read(source) if not isinstance(source, GDSLibrary) else source
    # Avoid copying/mutating caller objects.  ``copy.deepcopy`` is exact for
    # the small in-memory record graph and preserves every non-route record.
    import copy
    checked = copy.deepcopy(library)
    resolve = mappings(pdk)
    route_ids = {identity for _net, identity, _box in
                 route_geometry_boxes(result, pdk)}
    # Retain cuts as well as metal: all canonical route shapes are rebuilt.
    top_name = top or result.document.design
    cell = next((cell for cell in checked.structures if cell.name == top_name), None)
    if cell is None:
        raise ValueError(f"missing top cell {top_name}")
    kept = []
    for element in cell.elements:
        if element.kind != io.BOUNDARY:
            kept.append(element)
            continue
        identity = (element.layer, element.datatype)
        if identity not in route_ids:
            kept.append(element)
    # Reinsert canonical boundaries in deterministic route/net order.  Labels,
    # SREFs and all child cells are byte-for-byte the original parsed records.
    user_unit, db = checked.units
    for net, (layer, datatype), box in route_geometry_boxes(result, pdk, gds_db_unit=db):
        kept.append(boundary(layer, datatype, box))
    cell.elements = kept
    return extract_routed_rc(result, checked, pdk, top)


def write_routed_gds(result, path, pdk):
    resolve=mappings(pdk)
    # Validate all mappings before creating an output file.
    used={l.name for n in result.nets for p in n.points for l in [layer_by_index(result.layers, p.layer)]}
    via_models = _via_models(pdk, result.layers)
    used |= {name for model in via_models.values() for name, _ in model.rectangles}
    used |= {via.cut for net in result.nets for via in net.vias}
    for name in sorted(used): resolve(name)
    library=lef.read(pdk.cell_lef_path)
    unit=result.document.units_per_micron
    macros={m.name:m for m in library.macros}
    # RouteResult points are canonical centrelines.  Use exactly the router's
    # LEF-width rectangles for GDS and for downstream physical extraction.
    from . import _path_geometry
    route_boxes={}
    for net in result.nets:
        route_boxes[net.name]=[
            ((box.layer_name if box.layer is None
              else layer_by_index(result.layers, box.layer).name),
             (box.x0,box.y0,box.x1,box.y1))
            for box in _path_geometry(net,result.layers,via_models,unit,result.document.die_area)]
    # Power/body pins not present in placed DEF still need physical wrapper
    # labels for hierarchical LVS.  Their location comes only from actual
    # placed LEF PORT rectangles, never from a cell-name or coordinate guess.
    # Track declaration order: Magic preserves GDS text order in .subckt.
    # Physical power precedes body bias supplies in the standard-cell wrapper;
    # placed DEF signal order is retained ahead of both groups.
    # GF180 hierarchical wrappers declare VDD,VSS,VNW,VPW.  Magic uses
    # top-cell text order for the extracted port order; do not separate the
    # ground rail from the other power rail with body labels.
    supply_order = ("VDD", "VSS", "VNW", "VPW", "VPWR", "VGND")
    port_names = physical_port_names(result.document, pdk.name)
    port_order = [port_names.get(pin.name, pin.name)
                  for pin in result.document.pins]
    port_order.extend(name for name in supply_order if name not in port_order)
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
                    if ALIASES[pdk.name].get(name.lower(), name.lower()) in text_layers
                    and _inside((x,y),box)]
        if not candidates:
            raise ValueError(f"DEF pin {pin.name} has no connected routed-metal label point")
        # The DEF pin's declared layer is authoritative for text identity.
        # A later route segment may be on a different metal even at the same
        # point (sky130 top I/Os are placed on li1 but access through mcon to
        # met1); choosing that later segment would emit MET1PIN where Magic
        # requires LIPIN and silently lose the top-level port.
        pin_layer = layer_by_index(result.layers, point.layer).name.lower()
        same_layer=[item for item in candidates
                    if item[0].lower() == pin_layer]
        if not same_layer:
            raise ValueError(f"DEF pin {pin.name} has no routed metal on its declared layer {pin_layer}")
        layer_name,box=same_layer[0]
        labels.append((port_names.get(pin.name, pin.name),layer_name,x,y))
    # One label per physical supply net, at a connected top-cell rail centre.
    # Well/body supplies have no rail, so their own well PORT is sufficient.
    body_labels = set()
    for name,layer_name,box in supply:
        if name not in {pin.name for pin in result.document.pins}:
            if layer_name.lower() in {"nwell","pwell"} and name not in body_labels:
                # Multiple LEF well rectangles implement one logical body
                # terminal.  Repeating its text creates duplicate Magic ports
                # (and triplicate VNB in sky130), not additional connectivity.
                labels.append((name,layer_name,(box[0]+box[2])//2,(box[1]+box[3])//2))
                body_labels.add(name)
                if name not in port_order:
                    port_order.append(name)
    for name in ("VDD","VSS","VPWR","VGND"):
        if any(item[0]==name for item in labels): continue
        candidates=[(layer,box) for pin_name,layer,box in supply if pin_name==name
                    and layer.lower() in {"metal1","met1"}]
        if candidates:
            layer_name,box=candidates[0]
            labels.append((name,layer_name,(box[0]+box[2])//2,(box[1]+box[3])//2))
            if name not in port_order:
                port_order.append(name)
    order = {name: index for index, name in enumerate(port_order)}
    labels.sort(key=lambda item: order[item[0]])
    for name,layer_name,x,y in labels:
        # Well text does not require a routing-layer mapping.  Metal names
        # are canonicalized through the exact source-backed alias table.
        pdk_layer=layer_name.lower()
        if pdk_layer in {"metal1","met1"}:
            canonical=resolve(layer_name)
            pdk_layer={v.key:v.name for v in pdk.gds_layers()}[canonical]
        if pdk_layer not in text_layers:
            raise ValueError(f"no installed Magic port-label mapping for {pdk.name} {pdk_layer}")
    source=io.read(pdk.cell_gds_path)
    user,db=source.units
    def coord(v): return def_dbu_to_gds(v, unit, db)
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
    for net_name,(lid,dt),box in net_gds_boxes(result,pdk,gds_db_unit=db):
        elements.append(boundary(lid,dt,box))
    top=io.GDSStructure(result.document.design,prefix=[rec(io.BGNSTR),rec(io.STRNAME,6,text(result.document.design))],elements=elements,suffix=[rec(io.ENDSTR)])
    out=io.GDSLibrary(prefix=source.prefix,structures=source.structures+[top],suffix=source.suffix)
    io.write(out,path)

__all__=["write_routed_gds","net_gds_boxes","def_dbu_to_gds","mappings","boundary","sref","label"]
