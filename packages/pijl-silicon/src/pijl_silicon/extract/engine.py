"""GDS-to-SPICE extraction; no external tool is used by this engine."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import json
import math
import os
from pathlib import Path

import numpy as np

from ..io.gds import GDSLibrary, convert_to_dbu, flatten_gds, read
from ..pdk.layers import layer_name
from .geometry import (diffusion_terminal_geometry, intersect,
                       region_polygons, subtract, touches_positive, union)
from .process import Process, process as process_model
from .parasitics import physical_parasitics


@dataclass(frozen=True, slots=True)
class Device:
    name: str
    model: str
    terminals: tuple[str, str, str, str]  # drain, gate, source, bulk
    width_um: float
    length_um: float
    ad_um2: float
    as_um2: float
    pd_um: float
    ps_um: float

    def spice(self, family: str | None = None) -> str:
        """Serialize physical dimensions without a deck-global unit assumption.

        GF180 and IHP model subcircuits consume SI lengths.  Explicit ``u``
        suffixes are therefore required; a unitless ``0.82`` means 0.82 m.
        The optional family argument retains the low-level caller while
        ``ExtractionResult.spice()`` always supplies the PDK family.
        """
        if family not in (None, "gf180mcu", "sky130", "ihp-sg13g2"):
            raise ExtractionError(f"unsupported SPICE device unit family: {family!r}")
        d, g, s, b = self.terminals
        if family == "sky130":
            # Its model decks use .option scale=1u and bin subcircuit literals
            # before applying that scale.  A literal 0.65u therefore misses
            # the 0.65 um model bin.  The evaluated ratio is dimensionless,
            # retains the explicit physical unit, and becomes 0.65 for the
            # deck's documented micrometre scale (ngspice 44.2 verified).
            dimensions = (f"w={{ {_float(self.width_um)}u/1u }} "
                          f"l={{ {_float(self.length_um)}u/1u }}")
        else:
            dimensions = f"w={_float(self.width_um)}u l={_float(self.length_um)}u"
        return (f"X{self.name} {d} {g} {s} {b} {self.model} "
                f"ad={_float(self.ad_um2)}p pd={_float(self.pd_um)}u "
                f"as={_float(self.as_um2)}p ps={_float(self.ps_um)}u "
                + dimensions + "")

    def as_dict(self):
        return {"name": self.name, "model": self.model,
                "terminals": dict(zip(("drain", "gate", "source", "bulk"), self.terminals)),
                "width_um": self.width_um, "length_um": self.length_um,
                "ad_um2": self.ad_um2, "as_um2": self.as_um2,
                "pd_um": self.pd_um, "ps_um": self.ps_um}


def _float(value: float) -> str:
    # Geometry is integer nm, so 9 decimal places is exact enough for all
    # representable um values and avoids binary-float repr noise.
    text = f"{value:.9f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _um2(value_nm2: int) -> float:
    return value_nm2 / 1_000_000.0


def _um(value_nm: int) -> float:
    return value_nm / 1000.0


def _label_net(value: str) -> str:
    # SPICE identifiers in these PDKs are ordinary non-whitespace labels.
    value = value.strip()
    if not value or any(c.isspace() for c in value) or ";" in value:
        raise ExtractionError(f"invalid physical port label: {value!r}")
    return value


@dataclass(slots=True)
class ExtractionResult:
    design: str
    pdk: str
    dbu_per_um: Fraction
    ports: tuple[str, ...]
    devices: tuple[Device, ...]
    nets: tuple[dict, ...]
    diagnostics: dict

    def spice(self) -> str:
        lines = [f"* pijl-silicon deterministic GDS extraction: {self.design}",
                 f"* PDK: {self.pdk}; coordinates: integer nm",
                 f".subckt {self.design} {' '.join(self.ports)}"]
        lines.extend(device.spice(self.pdk) for device in self.devices)
        # This initial engine extracts devices/connectivity.  Wire parasitics
        # are not invented or silently omitted from the JSON status.
        lines.extend((".ends", ""))
        return "\n".join(lines)

    def as_dict(self):
        return {"schema": 1, "design": self.design, "pdk": self.pdk,
                "dbu_per_um": str(self.dbu_per_um), "ports": list(self.ports),
                "devices": [d.as_dict() for d in self.devices],
                "nets": list(self.nets),
                "parasitics": dict(self.diagnostics.get("parasitics", {
                    "status": "not_implemented", "nets": [],
                    "magic_agreement": None,
                    "note": "No wire R/C values are emitted until a supported physical model is implemented."})),
                "oracle": {"magic": None, "lvs": None},
                "diagnostics": dict(self.diagnostics)}

    def json(self) -> str:
        return json.dumps(self.as_dict(), indent=2, sort_keys=True,
                          ensure_ascii=False, allow_nan=False) + "\n"


def _parasitic_layer(kind: str) -> str:
    """Translate connectivity names to installed deck conductor aliases."""
    return {"metal1": "m1", "metal2": "m2", "metal3": "m3"}.get(kind, kind)


def _physical_parasitics(result: ExtractionResult, net_geometry, pdk) -> ExtractionResult:
    """Attach connectivity-owned conductor parasitic subsets to a result."""
    measurements = [(net["name"], net_geometry[index]) for index, net in enumerate(result.nets)]
    report, capacitances = physical_parasitics(measurements, process_model(pdk.name))
    report["model_note"] = report.pop("note")
    diagnostics = dict(result.diagnostics)
    diagnostics["parasitics"] = report
    nets = tuple(dict(net, capacitance_farad=capacitances[net["name"]])
                 for net in result.nets)
    return ExtractionResult(result.design, result.pdk, result.dbu_per_um,
                            result.ports, result.devices, nets, diagnostics)


class ExtractionError(ValueError):
    pass


def extract(source, pdk, top: str | None = None, *, design=None) -> ExtractionResult:
    """Extract devices and physical nets from a GDS file or parsed library.

    Currently implements the GF180 low-voltage/5V CMOS device forms used by
    the standard-cell vertical slice.  Unsupported PDKs and ambiguous device
    geometry are errors, not empty successful netlists.  Magic agreement is
    deliberately unset until independently measured.
    """
    if pdk.name in ("sky130", "ihp-sg13g2"):
        from .multipdk import extract_cmos
        result = extract_cmos(source, pdk, top)
        from .supplies import normalize_routed_supplies
        return normalize_routed_supplies(result, source, design)
    if pdk.name != "gf180mcu":
        raise ExtractionError(f"{pdk.name}: extraction process model not implemented yet")
    process = process_model(pdk.name)
    library = read(source) if not isinstance(source, GDSLibrary) else source
    layout = convert_to_dbu(flatten_gds(library, top, include_text=True), Fraction(1000))
    by_identity: dict[tuple[int, int], list] = {}
    texts = []
    for shape in layout.shapes:
        if shape.kind == "text":
            texts.append(shape)
        elif shape.kind != "boundary":
            raise ExtractionError(f"GDS {shape.kind} is unsupported on extraction layer "
                                  f"{shape.layer}/{shape.datatype}")
        else:
            by_identity.setdefault((shape.layer, shape.datatype), []).append(shape.points)
    for name, identity in process.layers.items():
        by_identity.setdefault(identity, [])
    active = union(by_identity[(22, 0)])
    poly = union(by_identity[(30, 0)])
    nplus, pplus = union(by_identity[(32, 0)]), union(by_identity[(31, 0)])
    nwell, pwell = union(by_identity[(21, 0)]), union(by_identity[(204, 0)])
    dualgate = union(by_identity[(55, 0)])
    contacts = union(by_identity[(33, 0)])
    m1 = union(by_identity[(34, 0)])
    # Raw identities for every conductor/via layer emitted by the installed
    # GF180 GDS interface (35/0 Via1 ... 82/0 Via5).
    metal_regions = [union(by_identity.get(identity, ())) for identity in
                     ((34, 0), (36, 0), (42, 0), (46, 0), (81, 0))]
    via_regions = [union(by_identity.get(identity, ())) for identity in
                   ((35, 0), (38, 0), (40, 0), (41, 0), (82, 0))]

    # Every poly/implant channel is a candidate.  Later net assignment also
    # proves that its source/drain diffusion and gate are physically reached.
    channels = intersect(region_polygons(active), region_polygons(poly))
    devices = []
    gate_regions = []
    diffusion_terms = []
    for index, channel in enumerate(channels):
        if not channel.rectangular:
            raise ExtractionError(f"non-rectangular MOS channel at {channel.bbox}")
        x0, y0, x1, y1 = channel.bbox
        width_nm, length_nm = y1 - y0, x1 - x0
        if width_nm <= 0 or length_nm <= 0:
            raise ExtractionError(f"degenerate MOS channel at {channel.bbox}")
        is_p = any(touches_positive(channel, r) for r in pplus)
        is_n = any(touches_positive(channel, r) for r in nplus)
        if is_p == is_n:
            raise ExtractionError(f"ambiguous/missing implant on MOS channel at {channel.bbox}")
        # An adjacent well may overlap a channel at its boundary; ownership
        # requires the complete channel, not an arbitrary positive overlap.
        # In particular, XOR2's NMOS strip overlaps the neighbouring AND2
        # nwell by 90 nm at its upper edge in the retained half-adder.
        def encloses(well, channel):
            return not subtract(region_polygons((channel,)),
                                region_polygons((well,)))
        in_nwell = any(encloses(r, channel) for r in nwell)
        in_pwell = any(encloses(r, channel) for r in pwell)
        if is_p != in_nwell or is_n == in_nwell or (is_n and not in_pwell):
            raise ExtractionError(f"MOS channel/well mismatch at {channel.bbox}")
        voltage = "05v0" if any(touches_positive(channel, r) for r in dualgate) else "03v3"
        model = ("pfet_" if is_p else "nfet_") + voltage
        # A channel splits its owning diffusion polygon into exactly two
        # source/drain regions.  Use all active minus all channels to avoid
        # special casing a nearby unrelated transistor.
        gate_regions.append(channel)
        diffusion_terms.append((channel, is_p, model))
    nonfet = subtract(region_polygons(active), region_polygons(gate_regions))
    if len(gate_regions) != len(channels):
        raise ExtractionError("internal channel accounting failure")

    # Connectivity initially consists of independent physical regions on each
    # conducting layer.  Contacts join the overlapping regions in a union-find.
    poly_regions = union(region_polygons(poly))
    metal_count = [len(regions) for regions in metal_regions]
    conducting = [*nonfet, *poly_regions,
                  *(region for regions in metal_regions for region in regions)]
    kinds = (["diffusion"] * len(nonfet) + ["poly"] * len(poly_regions) +
             [f"metal{level + 1}" for level, regions in enumerate(metal_regions)
              for _ in regions])
    parent = list(range(len(conducting)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(a, b):
        a, b = root(a), root(b)
        if a != b:
            parent[max(a, b)] = min(a, b)

    metal_start = len(nonfet) + len(poly_regions)
    metal_offsets = [metal_start]
    for count in metal_count:
        metal_offsets.append(metal_offsets[-1] + count)
    for contact in contacts:
        # GDS Contact is the overlap of one M1 landing and either one poly or
        # one diffusion landing.  It is not a same-layer metal stitch: several
        # independently named M1 shapes can overlap a contact enclosure (XOR2
        # A1/A2 is a compact real example).  Determine the lower landing from
        # geometry rather than joining every conductor touched by the cut.
        lower = [i for i, region in enumerate(conducting[:metal_start])
                 if touches_positive(contact, region)]
        # Poly crossing active forms a channel and is never a contact.  A cut
        # with both lower types therefore has no legal lower landing.
        if len(lower) != 1:
            raise ExtractionError(
                f"contact at {contact.bbox} needs exactly one poly/diffusion landing; "
                f"found {len(lower)}")
        lower_index = lower[0]
        # Match the M1 landing by its intersection with the cut itself.
        # Testing a clipped union against the original region is insufficient:
        # its bounding-box slabs can touch an adjacent, unrelated M1 net.
        hits = []
        for i in range(metal_start, metal_offsets[1]):
            overlap = intersect(region_polygons((contact,)),
                                region_polygons((conducting[i],)))
            if overlap:
                hits.append((i, sum(region.area_nm2 for region in overlap)))
        if not hits:
            raise ExtractionError(f"contact at {contact.bbox} has no metal1 landing")
        # A legal contact cut is covered by one M1 landing.  Select the landing
        # actually covering the cut; do not merge every M1 shape that grazes it.
        covering = [(i, area) for i, area in hits
                    if area == contact.area_nm2]
        if len(covering) != 1:
            raise ExtractionError(
                f"contact at {contact.bbox} needs one full metal1 landing; "
                f"found {len(covering)} of {len(hits)} overlapping regions")
        join(lower_index, covering[0][0])
    # The installed Magic stack connects adjacent metals only through its
    # explicit via layer.  Routed cell wrappers need this physical stack:
    # their M2 access wires can overlap a child pin even when its GDS TEXT
    # attachment point is outside that pin.  Label placement must never
    # substitute for conductor connectivity.  Index the boundaries so a large
    # route does not introduce an O(vias * all-metal-regions) hot loop.
    for level, vias in enumerate(via_regions):
        if not vias:
            continue
        lower_indices = range(metal_offsets[level], metal_offsets[level + 1])
        upper_indices = range(metal_offsets[level + 1], metal_offsets[level + 2])
        lower_boxes = np.asarray([conducting[i].bbox for i in lower_indices])
        upper_boxes = np.asarray([conducting[i].bbox for i in upper_indices])
        for via in vias:
            x0, y0, x1, y1 = via.bbox
            # touches_positive requires area overlap, not merely an edge.
            lower = np.flatnonzero((lower_boxes[:, 0] < x1) & (lower_boxes[:, 2] > x0) &
                                   (lower_boxes[:, 1] < y1) & (lower_boxes[:, 3] > y0))
            upper = np.flatnonzero((upper_boxes[:, 0] < x1) & (upper_boxes[:, 2] > x0) &
                                   (upper_boxes[:, 1] < y1) & (upper_boxes[:, 3] > y0))
            # Bounding boxes only cull candidates: non-rectangular metal
            # regions still require exact positive-area polygon contact.
            lower = [metal_offsets[level] + int(i) for i in lower
                     if touches_positive(via, conducting[metal_offsets[level] + int(i)])]
            upper = [metal_offsets[level + 1] + int(j) for j in upper
                     if touches_positive(via, conducting[metal_offsets[level + 1] + int(j)])]
            for i in lower:
                for j in upper:
                    join(i, j)
    # Merge roots, retaining deterministic geometry order.
    components: dict[int, list[int]] = {}
    for i in range(len(conducting)):
        components.setdefault(root(i), []).append(i)
    net_for_region = {}
    net_shapes = []
    for members in components.values():
        net_index = len(net_shapes)
        for i in members:
            net_for_region[i] = net_index
        net_shapes.append(members)
    labels: dict[int, list[str]] = {}
    public_labels: dict[int, list[str]] = {}
    child_identities: dict[int, list[tuple[str, str]]] = {}
    unmapped_text = []
    port_identities = {(34, 10), (21, 10), (204, 10)}
    for text in texts:
        if (text.layer, text.datatype) not in port_identities or text.text is None:
            continue
        if len(text.points) != 1:
            raise ExtractionError("port text must have one attachment point")
        x, y = (int(v) for v in text.points[0])
        if (text.layer, text.datatype) in ((21, 10), (204, 10)):
            # Well labels are handled after bulk net assignment below.
            continue
        hits = [net_for_region[i] for i in range(metal_start, metal_offsets[1])
                if conducting[i].contains(x, y)]
        if len(hits) != 1:
            raise ExtractionError(f"metal port label {text.text!r} at {(x, y)} has {len(hits)} nets")
        # Cell-local labels are hierarchical identities, not implicit global
        # connections.  Preserve the placed child path in the netlist so that
        # two instances may both have VDD/Z without being shorted by spelling.
        # Top-level text remains the public port identity.
        name = (_label_net(text.text) if text.path == (layout.top,) else
                "/".join((*text.path[1:], _label_net(text.text))))
        labels.setdefault(hits[0], []).append(name)
        if text.path != (layout.top,):
            child_identities.setdefault(hits[0], []).append(
                (text.path[-1], _label_net(text.text)))
        # A routed wrapper carries both the child pin (I/ZN) and its external
        # port (a/y) on the same physical conductor.  Only text attached at
        # the requested top level declares a public wrapper port; the child
        # spelling remains an alias, not a second port or an error.
        if text.path == (layout.top,):
            public_labels.setdefault(hits[0], []).append(name)
    public = {i: sorted(set(values)) for i, values in public_labels.items()}
    # Resolve local spellings after connectivity, not before it.  On the
    # public net with the same name, retain the established short alias (I/ZN
    # on an inverter).  A local VDD/VSS/Z that survives on a different public
    # net must retain its child identity: that discrepancy is real evidence,
    # and flattening it to the public name would hide the short.  Child-only
    # nets retain their simple local names for backwards-compatible SPICE.
    public_occurrences = {}
    for i, values in public.items():
        for value in values:
            public_occurrences.setdefault(value, set()).add(i)
    repeated_public = {value for value, owners in public_occurrences.items()
                       if len(owners) > 1}
    if repeated_public:
        raise ExtractionError("one physical port label occurs on multiple nets")
    # Count same-spelling local labels on different components.  A singleton
    # child I/ZN or VDD is just an alias and remains short.  Repetition is not
    # a connection rule; qualifying those occurrences simply prevents two
    # distinct child nets from being emitted under one ambiguous SPICE name.
    local_occurrences = {}
    for i, values in labels.items():
        for value in values:
            local_occurrences.setdefault(value.rsplit("/", 1)[-1], set()).add(i)
    # A public label and one child label with the same spelling on separate
    # components is a misplaced/duplicated port identity.  Repeated child
    # ports are different: half_adder has XOR2 VSS on public VSS and a separate
    # AND2 VSS.  Count child occurrences independently of public ownership;
    # subtracting public owners would erase the XOR2 occurrence and reject the
    # real physical short.  Names never create a union-find edge.
    child_local_occurrences = {}
    for i, values in child_identities.items():
        for _structure, local in values:
            child_local_occurrences.setdefault(local, set()).add(i)
    identity_collisions = []
    for local, public_owners in public_occurrences.items():
        child_owners = child_local_occurrences.get(local, set())
        if len(child_owners) == 1:
            child_owner = next(iter(child_owners))
            if public_owners - {child_owner}:
                identity_collisions.append(local)
    if identity_collisions:
        raise ExtractionError(
            f"one physical port label occurs on multiple nets: {sorted(identity_collisions)}")
    aliases = {}
    for i, values in labels.items():
        resolved = []
        for value in values:
            local = value.rsplit("/", 1)[-1]
            if len(local_occurrences[local]) > 1 and "/" in value:
                resolved.append(value)
            else:
                resolved.append(local)
        aliases[i] = sorted(set(resolved))
    all_labels = sorted({label for values in public.values() for label in values})
    names = {i: ((public.get(i) or aliases.get(i) or [f"__net_{i}"])[0])
             for i in range(len(net_shapes))}

    # Well/substrate nets can be independent of signal metal.  Their physical
    # labels are required for this flat-cell slice; unlabeled wells are errors.
    well_net = {}
    for well_kind, regions, identity in (("nwell", nwell, (21, 10)),
                                         ("pwell", pwell, (204, 0))):
        text_identity = (well_kind == "nwell" and (21, 10) or (204, 10))
        for region in regions:
            found = []
            for text in texts:
                if (text.layer, text.datatype) == text_identity and text.text and region.contains(*map(int, text.points[0])):
                    found.append(_label_net(text.text))
            if len(set(found)) != 1:
                raise ExtractionError(f"{well_kind} at {region.bbox} needs exactly one well label")
            well_net[(well_kind, region.bbox)] = found[0]
    def bulk_name(is_p, channel):
        kind, regions = ("nwell", nwell) if is_p else ("pwell", pwell)
        hits = [well_net[(kind, r.bbox)] for r in regions if touches_positive(channel, r)]
        if len(set(hits)) != 1:
            raise ExtractionError(f"cannot determine MOS bulk at {channel.bbox}")
        return hits[0]

    # Locate source/drain regions bordering each channel.  A transistor with
    # missing active on either side is malformed, not a zero-area terminal.
    for index, (channel, is_p, model) in enumerate(diffusion_terms):
        x0, y0, x1, y1 = channel.bbox
        adjacent = []
        for i, region in enumerate(nonfet):
            rx0, ry0, rx1, ry1 = region.bbox
            vertical_overlap = min(y1, ry1) > max(y0, ry0)
            if vertical_overlap and (rx1 == x0 or rx0 == x1):
                adjacent.append((i, rx1 <= x0))
        if len(adjacent) != 2 or adjacent[0][1] == adjacent[1][1]:
            raise ExtractionError(f"MOS at {channel.bbox} does not have two source/drain regions")
        adjacent.sort(key=lambda item: conducting[item[0]].bbox[0])
        left, right = adjacent[0][0], adjacent[1][0]
        # Magic uses the power/ground-connected side as source for a single
        # finger.  MOS D/S are otherwise symmetric; retain left-to-right as
        # a deterministic tie-break rather than sorting terminal names.
        def is_supply(net):
            return net.upper() in {"VSS", "GND", "VGND", "VDD", "VPWR", "VNW", "VPW"}
        left_net, right_net = names[net_for_region[left]], names[net_for_region[right]]
        if is_supply(left_net) and not is_supply(right_net):
            left, right = right, left
        dnet = names[net_for_region[left]]
        snet = names[net_for_region[right]]
        gate_index = len(nonfet) + next(i for i, r in enumerate(poly_regions) if touches_positive(r, channel))
        gnet = names[net_for_region[gate_index]]
        bnet = bulk_name(is_p, channel)
        # A diffusion island between adjacent gates is shared: Magic divides
        # its junction area and perimeter by the number of adjacent channels.
        # Charging the whole island to every device doubles junction loading
        # on series stacks (for example, the internal node of a NAND2).
        drain_area, drain_perimeter = diffusion_terminal_geometry(
            conducting[left], gate_regions)
        source_area, source_perimeter = diffusion_terminal_geometry(
            conducting[right], gate_regions)
        devices.append(Device(f"M{index}", model, (dnet, gnet, snet, bnet),
                              _um(y1 - y0), _um(x1 - x0),
                              _um2(drain_area), _um2(source_area),
                              _um(drain_perimeter), _um(source_perimeter)))

    # Preserve deterministic, geometry-derived order, not incidental union-find
    # dictionary order.  Port order follows the first net index, as in labels.
    devices.sort(key=lambda d: int(d.name[1:]))
    ports = sorted(all_labels, key=lambda label: min(i for i, values in public.items() if label in values))
    ports.extend(sorted({name for name in well_net.values() if name not in ports}))
    nets = [{"name": names[i], "port": names[i] in all_labels or names[i] in well_net.values(),
             "labels": aliases.get(i, []),
             "layers": sorted({kinds[j] for j in members}),
             "resistance_ohm": None, "capacitance_farad": None}
            for i, members in enumerate(net_shapes)]
    diagnostics = {"ignored_identities": [
        {"layer": layer, "datatype": datatype,
         "name": layer_name(pdk.name, layer, datatype), "shapes": len(shapes)}
        for (layer, datatype), shapes in sorted(by_identity.items())
        if (layer, datatype) not in set(process.layers.values()) and shapes],
        "device_count": len(devices),
        "unsupported_device_types": [],
        "note": "Device/connectivity slice only; no Magic agreement or parasitic claim."}
    net_geometry = {net: {} for net in range(len(net_shapes))}
    for net, members in enumerate(net_shapes):
        for index in members:
            net_geometry[net].setdefault(_parasitic_layer(kinds[index]), []).append(conducting[index])
    result = _physical_parasitics(
        ExtractionResult(layout.top, pdk.name, layout.dbu_per_um,
                         tuple(ports), tuple(devices), tuple(nets), diagnostics),
        net_geometry, pdk)
    from .supplies import normalize_routed_supplies
    return normalize_routed_supplies(result, source, design)


def extract_file(source, pdk, top: str | None = None, *, spice_output=None,
                 json_output=None, design=None) -> ExtractionResult:
    result = extract(source, pdk, top, design=design)
    if spice_output is not None:
        Path(spice_output).write_text(result.spice(), encoding="utf-8", newline="\n")
    if json_output is not None:
        Path(json_output).write_text(result.json(), encoding="utf-8", newline="\n")
    return result
