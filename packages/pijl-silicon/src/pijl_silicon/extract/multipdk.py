"""Additive sky130/IHP CMOS device extraction, independent of the GF180 path."""
from __future__ import annotations

from fractions import Fraction

import numpy as np

from ..io.gds import GDSLibrary, convert_to_dbu, flatten_gds, read
from .geometry import (diffusion_terminal_geometry, intersect, region_polygons,
                       subtract, touches_positive, union)


def _routed_supply_uses(library: GDSLibrary, top, pdk):
    """Return source-declared supplies for exactly one direct standard cell.

    A routed one-cell wrapper does not reproduce Magic's implicit subcircuit
    merge of same-USE well and rail pins.  Keep physical-cell extraction alone,
    but at this explicit hierarchical boundary use the pinned LEF pin USE to
    choose the wrapper spelling.  No label is manufactured and no two physical
    conductor components are merged: VNB/VPB remain separate devices' wells.
    """
    structures = {structure.name: structure for structure in library.structures}
    structure = structures.get(top)
    if structure is None:
        return None
    # SREF is record kind 10.  AREFs are deliberately outside this narrow,
    # one-instance routed-wrapper normalization until their LEF views are read.
    references = [element.sname for element in structure.elements
                  if element.kind == 10 and element.sname is not None]
    if len(references) != 1:
        return None
    from ..io.lef import read as read_lef
    macros = {macro.name: macro for macro in read_lef(pdk.cell_lef_path).macros}
    macro = macros.get(references[0])
    if macro is None:
        return None
    uses = {pin.name: pin.use for pin in macro.pins if pin.use in ("POWER", "GROUND")}
    return uses or None


def _routed_wrapper_ports(pdk, cell: str, ports: tuple[str, ...]) -> tuple[str, ...]:
    """Recover the pinned cell's logical interface for one routed instance.

    GDS text is a physical pin alias, not the logical wrapper's declared
    spelling. Liberty supplies signal spellings and primary supply semantics.
    Only exact present physical aliases are renamed; no arbitrary case fold.
    """
    if pdk.name != "sky130" or cell == "":
        return ports
    from ..pdk.cache import read_lib
    document = read_lib(pdk.cell_lib_path)
    cell_model = next((item for item in document.cells if item.name == cell), None)
    if cell_model is None:
        return ports
    by_fold = {pin.name.lower(): pin.name for pin in cell_model.pins}
    primary = {pg.get("pg_type"): name for name, pg in cell_model.pg_pins.items()}
    logical_supply = {"primary_power": "VDD", "primary_ground": "VSS"}
    aliases = {name: logical_supply[pg_type]
               for pg_type, name in primary.items() if pg_type in logical_supply}
    for name in ports:
        if name in cell_model.pins and name.lower() in by_fold:
            aliases[name] = by_fold[name.lower()]
    selected = {name: aliases.get(name, name) for name in ports}
    if len(set(selected.values())) != len(selected):
        raise ValueError(f"{cell}: routed physical aliases map to duplicate logical ports")
    return tuple(selected[name] for name in ports)


def extract_cmos(source, pdk, top):
    from .engine import Device, ExtractionError, ExtractionResult, _um, _um2, _label_net

    library = read(source) if not isinstance(source, GDSLibrary) else source
    declared_supplies = _routed_supply_uses(library, top, pdk)
    layout = convert_to_dbu(flatten_gds(library, top, include_text=True), Fraction(1000))
    sky = pdk.name == "sky130"
    identities = ({"active": (65, 20), "tap": (65, 44), "poly": (66, 20),
                   "nplus": (93, 44), "pplus": (94, 20), "nwell": (64, 20),
                   "hvt": (78, 44), "lvt": (125, 44), "licon": (66, 44),
                   "li1": (67, 20), "mcon": (67, 44), "metal1": (68, 20)} if sky else
                  {"active": (1, 0), "poly": (5, 0), "nplus": (7, 0),
                   "pplus": (14, 0), "nwell": (31, 0), "thickoxide": (22, 0),
                   "contact": (6, 0), "metal1": (8, 0),
                   "via1": (19, 0), "metal2": (10, 0),
                   "via2": (29, 0), "metal3": (30, 0),
                   "via3": (49, 0), "metal4": (50, 0),
                   "via4": (66, 0), "metal5": (67, 0),
                   "via5": (125, 0), "metal6": (126, 0),
                   "via6": (133, 0), "metal7": (134, 0)})
    by_identity = {}
    texts = []
    for shape in layout.shapes:
        if shape.kind == "text":
            texts.append(shape)
        elif shape.kind == "boundary":
            by_identity.setdefault((shape.layer, shape.datatype), []).append(shape.points)
        elif shape.kind == "path" and sky and (shape.layer, shape.datatype) == (68, 20):
            # Real sky130 supply rails are finite-width GDS paths.  Preserve
            # their physical rectangles; zero/negative widths are unsupported.
            if not shape.width or shape.width <= 0 or len(shape.points) != 2:
                raise ExtractionError("unsupported sky130 Metal1 path")
            (x0, y0), (x1, y1) = (map(int, point) for point in shape.points)
            half = int(shape.width) // 2
            if y0 == y1 and half > 0:
                polygon = [[min(x0, x1), y0-half], [max(x0, x1), y0-half],
                           [max(x0, x1), y0+half], [min(x0, x1), y0+half],
                           [min(x0, x1), y0-half]]
                by_identity.setdefault((68, 20), []).append(polygon)
            else:
                raise ExtractionError("only horizontal finite-width sky130 Metal1 paths are supported")
        else:
            raise ExtractionError(f"unsupported {shape.kind} on {shape.layer}/{shape.datatype}")

    def masks(name):
        return union(by_identity.get(identities[name], ()))

    active = union([*region_polygons(masks("active")), *region_polygons(masks("tap"))]) if sky else masks("active")
    poly, nwell = masks("poly"), masks("nwell")
    pplus = masks("pplus")
    nplus = masks("nplus")
    if not sky and not nplus:
        # The pinned IHP stdcell GDS has no NSD shapes.  Its Magic deck forms
        # ndiff from active outside PSD; do not infer a second implant from a
        # net name or power rail.
        nplus = subtract(region_polygons(active), region_polygons(pplus))
    channels = intersect(region_polygons(active), region_polygons(poly))
    terms = []
    for channel in channels:
        if not channel.rectangular:
            raise ExtractionError(f"non-rectangular channel at {channel.bbox}")
        is_p = any(touches_positive(channel, region) for region in pplus)
        is_n = any(touches_positive(channel, region) for region in nplus)
        if is_p == is_n:
            raise ExtractionError(f"ambiguous/missing implant at {channel.bbox}")
        if is_p != any(touches_positive(channel, region) for region in nwell):
            raise ExtractionError(f"channel/well mismatch at {channel.bbox}")
        if sky:
            if any(touches_positive(channel, region) for region in masks("lvt")):
                raise ExtractionError("sky130 LVT devices are not supported")
            hvt = any(touches_positive(channel, region) for region in masks("hvt"))
            model = ("sky130_fd_pr__pfet_01v8_hvt" if hvt else "sky130_fd_pr__pfet_01v8") if is_p else "sky130_fd_pr__nfet_01v8"
        else:
            if any(touches_positive(channel, region) for region in masks("thickoxide")):
                raise ExtractionError("IHP high-voltage devices are not supported")
            model = "sg13_lv_pmos" if is_p else "sg13_lv_nmos"
        terms.append((channel, is_p, model))
    nonfet = subtract(region_polygons(active), region_polygons([term[0] for term in terms]))
    if sky:
        layer_regions = [nonfet, masks("poly"), masks("li1"), masks("metal1")]
        kinds = ["diffusion"] * len(nonfet) + ["poly"] * len(masks("poly")) + ["li1"] * len(masks("li1")) + ["m1"] * len(masks("metal1"))
        contact_specs = [(masks("licon"), {"diffusion", "poly"}, "li1"),
                         (masks("mcon"), {"li1"}, "m1")]
    else:
        # Installed IHP raw-GDS stack: Metal1..Metal7 and Via1..TopVia2.
        # A routed child pin and wrapper port commonly meet through M1/Via1/M2;
        # dropping either layer silently splits one physical net into aliases.
        metal = [masks(f"metal{level}") for level in range(1, 8)]
        layer_regions = [nonfet, masks("poly"), *metal]
        kinds = (["diffusion"] * len(nonfet) + ["poly"] * len(masks("poly"))
                 + [f"m{level}" for level, regions in enumerate(metal, 1)
                    for _ in regions])
        contact_specs = [(masks("contact"), {"diffusion", "poly"}, "m1")]
        contact_specs.extend((masks(f"via{level}"), {f"m{level}"}, f"m{level + 1}")
                             for level in range(1, 7))
    conducting = [region for group in layer_regions for region in group]
    parent = list(range(len(conducting)))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def join(a, b):
        a, b = root(a), root(b)
        if a != b:
            parent[max(a, b)] = min(a, b)

    # Contacts connect only their intended adjacent conductor kinds.  A cut's
    # XY landing can overlap unrelated diffusion or an adjacent gate; blindly
    # joining every reached region turns that geometric overlap into a short.
    for contacts, lower_kinds, upper_kind in contact_specs:
        lower_indices = [i for i, kind in enumerate(kinds) if kind in lower_kinds]
        upper_indices = [i for i, kind in enumerate(kinds) if kind == upper_kind]
        lower_boxes = np.asarray([conducting[i].bbox for i in lower_indices])
        upper_boxes = np.asarray([conducting[i].bbox for i in upper_indices])
        for contact in contacts:
            x0, y0, x1, y1 = contact.bbox
            lower = [lower_indices[int(i)] for i in np.flatnonzero(
                (lower_boxes[:, 0] < x1) & (lower_boxes[:, 2] > x0)
                & (lower_boxes[:, 1] < y1) & (lower_boxes[:, 3] > y0))]
            upper = [upper_indices[int(i)] for i in np.flatnonzero(
                (upper_boxes[:, 0] < x1) & (upper_boxes[:, 2] > x0)
                & (upper_boxes[:, 1] < y1) & (upper_boxes[:, 3] > y0))]
            # Bounding boxes only cull candidates.  Exact positive-area
            # polygon contact prevents edge touch or a nonrectangular bbox
            # from fabricating connectivity.
            lower = [i for i in lower if touches_positive(contact, conducting[i])]
            upper = [i for i in upper if touches_positive(contact, conducting[i])]
            if not lower or not upper:
                raise ExtractionError(f"contact at {contact.bbox} reaches fewer than two conductors")
            # A LICON cut is either a gate contact or a diffusion contact, not
            # both.  Multiple active regions reached by one cut are likewise
            # not silently shorted together.
            if len(lower) != 1 or len(upper) != 1:
                raise ExtractionError(f"ambiguous contact at {contact.bbox}")
            join(lower[0], upper[0])
    components = {}
    for index in range(len(conducting)):
        components.setdefault(root(index), []).append(index)
    net_for_region = {}
    for net, members in enumerate(components.values()):
        for index in members:
            net_for_region[index] = net
    net_count = len(components)
    net_geometry = {net: {} for net in range(len(components))}
    for net, members in enumerate(components.values()):
        for index in members:
            net_geometry[net].setdefault(kinds[index], []).append(conducting[index])

    labels = {}
    public_labels = {}
    # Routed sky130 wrappers use the installed Magic PIN identities for
    # MET1/LI/POLY ports.  Accept those physical labels alongside TXT aliases;
    # only labels on the requested top level declare public wrapper ports.
    label_layers = ({(68, 5): "m1", (68, 16): "m1",
                     (67, 5): "li1", (67, 16): "li1",
                     (66, 5): "poly", (66, 16): "poly"} if sky else
                    {(8, 25): "m1", (8, 2): "m1", (5, 25): "poly"})
    for text in texts:
        kind = label_layers.get((text.layer, text.datatype))
        if kind is None or text.text is None:
            continue
        x, y = map(int, text.points[0])
        hits = sorted({net_for_region[i] for i, region in enumerate(conducting)
                       if kinds[i] == kind and region.contains(x, y)})
        if len(hits) != 1:
            raise ExtractionError(f"label {text.text!r} reaches {len(hits)} nets")
        labels.setdefault(hits[0], []).append(_label_net(text.text))
        # A routed wrapper carries both the child pin and external port on
        # one physical net.  Only text attached at the requested top level
        # declares a public wrapper port; preserve the child spelling as an
        # alias, exactly as the GF180 hierarchical extractor does.
        if text.path == (layout.top,):
            public_labels.setdefault(hits[0], []).append(_label_net(text.text))
    flattened = [label for values in labels.values() for label in values]
    if len(flattened) != len(set(flattened)):
        # Multiple identical texts on one physical net are ordinary redundant
        # labels; one label on different nets remains a hard error.
        if len(set(flattened)) != sum(len(set(values)) for values in labels.values()):
            raise ExtractionError("duplicate/conflicting physical net labels")
        labels = {net: sorted(set(values)) for net, values in labels.items()}
    aliases = {net: sorted(set(values)) for net, values in labels.items()}
    public = {net: sorted(set(values)) for net, values in public_labels.items()}
    flattened = [label for values in aliases.values() for label in values]
    if len(set(flattened)) != sum(len(values) for values in aliases.values()):
        raise ExtractionError("one physical port label occurs on multiple nets")
    names = {net: ((public.get(net) or aliases.get(net) or [f"__net_{net}"])[0])
             for net in range(net_count)}

    def labels_of(mapping):
        return {label for values in mapping.values() for label in values}

    def tied_nets(well_regions, implant):
        result = set()
        contact_regions = masks("licon") if sky else masks("contact")
        # In the pinned sky130 standard-cell GDS, tap contacts are active
        # shapes outside the core channel that are covered by n+ implant and
        # connected through LICON.  There is no separate 65/44 shape.
        tie_regions = nonfet
        for region in tie_regions:
            if not any(touches_positive(region, contact) for contact in contact_regions):
                continue
            if not any(touches_positive(region, imp) for imp in implant):
                continue
            index = nonfet.index(region)
            in_well = any(touches_positive(region, well) for well in (well_regions or ()))
            if (well_regions is not None and in_well) or (well_regions is None and not in_well):
                result.add(net_for_region[index])
        return result

    nwell_bulk = tied_nets(nwell, nplus) if not sky else set()
    pwell_bulk = tied_nets(None, nplus) if not sky else set()
    if sky:
        # Both bulk contacts in this stdcell stack are n+ taps (VNB and VPB).
        # The nwell tie is VPWR/VPB and substrate tie VGND/VNB; identify by
        # the actual well containment and LI/M1 connectivity.
        nwell_bulk = {net for net in nwell_bulk}
    if not sky and len(pwell_bulk) > 1:
        pwell_bulk = {net for net in pwell_bulk if any(label in labels.get(net, ()) for label in ("VSS", "VGND", "GND"))}
    if not sky and (len(nwell_bulk) > 1 or len(pwell_bulk) != 1):
        raise ExtractionError(f"well/substrate tie nets are ambiguous: n={sorted(nwell_bulk)} p={sorted(pwell_bulk)}")
    nwell_bulk_name = names[next(iter(nwell_bulk))] if nwell_bulk else None
    pwell_bulk_name = names[next(iter(pwell_bulk))] if pwell_bulk else None
    if sky:
        # sky130's well marker texts name the physical well nodes.  They are
        # copied to the public port list only when the GDS actually contains
        # them, never synthesized from a supply-name guess.
        for text in texts:
            if text.text in ("VPB", "VNB") and text.text not in labels_of(labels):
                if text.text == "VPB":
                    nwell_bulk_name = _label_net(text.text)
                else:
                    pwell_bulk_name = _label_net(text.text)

    if len([label for values in labels.values() for label in values]) != len(set(label for values in labels.values() for label in values)):
        raise ExtractionError("bulk/signal physical labels conflict")
    devices = []
    for index, (channel, is_p, model) in enumerate(terms):
        x0, y0, x1, y1 = channel.bbox
        adjacent = []
        for region_index, region in enumerate(nonfet):
            rx0, ry0, rx1, ry1 = region.bbox
            if min(y1, ry1) > max(y0, ry0) and (rx1 == x0 or rx0 == x1):
                adjacent.append(region_index)
        if len(adjacent) != 2:
            raise ExtractionError(f"channel at {channel.bbox} has {len(adjacent)} diffusion terminals")
        adjacent.sort(key=lambda i: nonfet[i].bbox)
        left, right = adjacent
        left_name, right_name = names[net_for_region[left]], names[net_for_region[right]]
        if left_name.upper() in {"VSS", "VDD", "VGND", "VPWR", "GND"} and right_name.upper() not in {"VSS", "VDD", "VGND", "VPWR", "GND"}:
            left, right = right, left
        gate = next(i for i, region in enumerate(conducting) if kinds[i] == "poly" and touches_positive(channel, region))
        bulk = nwell_bulk_name if is_p else pwell_bulk_name
        if bulk is None:
            raise ExtractionError("missing nwell tie")
        drain_area, drain_perimeter = diffusion_terminal_geometry(
            nonfet[left], channels)
        source_area, source_perimeter = diffusion_terminal_geometry(
            nonfet[right], channels)
        devices.append(Device(f"M{index}", model,
                              (names[net_for_region[left]], names[net_for_region[gate]], names[net_for_region[right]], bulk),
                              _um(y1-y0), _um(x1-x0), _um2(drain_area),
                              _um2(source_area), _um(drain_perimeter),
                              _um(source_perimeter)))
    all_labels = sorted({label for values in public.values() for label in values})
    ports = tuple(label for net in range(net_count) for label in public.get(net, ()))
    if sky:
        # Well-marker labels are not attached to routing metal.  Keep the
        # existing physical-cell behavior, but do not re-add child routing
        # aliases (A/Y) as public ports on a routed wrapper.
        for text in texts:
            if (text.text in ("VPB", "VNB") and text.path == (layout.top,)
                    and _label_net(text.text) not in ports):
                ports += (_label_net(text.text),)

    wrapper_ports = ports
    if declared_supplies:
        # Magic's flat standard-cell subcircuit uses one terminal for each
        # source-declared supply USE.  Rebind only the four-terminal device
        # view at this explicit one-cell routed boundary; do not short the
        # physically separate well and routing-metal components above.
        from dataclasses import replace
        physical_labels = labels_of(labels)
        binding = {}
        bound_wells = set()
        for well in (nwell_bulk_name, pwell_bulk_name):
            use = declared_supplies.get(well)
            if use is None:
                continue
            candidates = sorted(pin for pin, pin_use in declared_supplies.items()
                                if pin_use == use and pin in physical_labels)
            if len(candidates) == 1 and candidates[0] != well:
                rail = candidates[0]
                binding[rail] = {rail, well}
                bound_wells.add(well)
        if binding:
            def bound(terminal):
                for rail, pair in binding.items():
                    if terminal in pair:
                        return rail
                return terminal
            devices = [replace(device, terminals=tuple(bound(terminal)
                                                       for terminal in device.terminals))
                       for device in devices]
            physical_wrapper_ports = tuple(port for port in ports if port not in bound_wells)
            wrapper_ports = _routed_wrapper_ports(pdk, routed_cell, physical_wrapper_ports)
            logical_names = dict(zip(physical_wrapper_ports, wrapper_ports))
            nets = [dict(net, name=logical_names.get(net["name"], net["name"]),
                         labels=sorted(set(logical_names.get(label, label)
                                           for label in net["labels"])))
                    for net in nets]

    nets = [{"name": names[net], "port": names[net] in all_labels,
             "labels": aliases.get(net, []),
             "resistance_ohm": None, "capacitance_farad": None} for net in range(net_count)]
    diagnostics = {"device_count": len(devices), "wire_rc": "partial_connected_conductor_subsets",
                   "geometry_model": ("sky130 LICON/LI1/MCON" if sky else
                                      "IHP CONT/Metal1..Metal7/Via1..Via6"),
                   "bulk_policy": "physical well/tie connectivity; no extra bulk ports"}
    from .parasitics import physical_parasitics
    from .process import process as process_model
    measurements = [(net["name"], net_geometry[index]) for index, net in enumerate(nets)]
    report, capacitances = physical_parasitics(measurements, process_model(pdk.name))
    report["model_note"] = report.pop("note")
    diagnostics["parasitics"] = report
    nets = [dict(net, capacitance_farad=capacitances[net["name"]]) for net in nets]
    result = ExtractionResult(layout.top, pdk.name, layout.dbu_per_um,
                              wrapper_ports, tuple(devices), tuple(nets), diagnostics)
    return result
