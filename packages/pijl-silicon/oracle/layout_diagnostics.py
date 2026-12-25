#!/usr/bin/env python3
"""Independent GDS TEXT and SPICE hierarchy contract diagnostics.

This does not perform LVS and never edits either artifact.  The tiny GDS
reader is independent of pijl_silicon.io.gds and rejects malformed records.
"""
from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path
import struct
from typing import Iterable

# Source: each installed *-cifin.tech.  Only identities explicitly declared
# ``labels ... port`` satisfy this diagnostic.  A TXT identity is intentionally
# omitted: Magic imports it as a node label, not a subcircuit port.  In
# particular GF180 34/0 is drawing, not text, and sky130 MET1TXT 68/5 is not
# MET1PIN 68/16.  sky130 substrate uses SUBPIN 122/16, not PWELLTXT 44/5.
TEXT_LAYERS = {
    "gf180mcu": {"m1": (34, 10), "m2": (36, 10), "m3": (42, 10),
                 "m4": (46, 10), "m5": (81, 10),
                 "nwell": (21, 10), "pwell": (204, 10)},
    "sky130": {"m1": (68, 16), "m2": (69, 16), "m3": (70, 16),
               "m4": (71, 16), "m5": (72, 16), "li1": (67, 16),
               "nwell": (64, 16), "pwell": (122, 16)},
    "ihp-sg13g2": {"m1": (8, 2), "m2": (10, 2), "m3": (30, 2),
                   "m4": (50, 2), "m5": (67, 2)},
}


def records(data: bytes):
    offset = 0
    while offset < len(data):
        if offset + 4 > len(data):
            raise ValueError(f"truncated GDS record header at byte {offset}")
        length, kind, dtype = struct.unpack_from(">HBB", data, offset)
        if length < 4 or length % 2 or offset + length > len(data):
            raise ValueError(f"invalid GDS record length {length} at byte {offset}")
        yield offset, kind, dtype, data[offset + 4:offset + length]
        offset += length


def text(payload: bytes) -> str:
    return payload.rstrip(b"\0").decode("ascii", errors="strict")


def integer2(payload: bytes) -> int:
    if len(payload) != 2:
        raise ValueError("GDS integer2 record has wrong size")
    return struct.unpack(">h", payload)[0]


def scan_gds(path: Path, cell: str) -> dict:
    """Return raw TEXT/SREF inventory for every structure in a GDS."""
    structures: dict[str, list[dict]] = {}
    current: list[dict] | None = None
    element: dict | None = None
    for offset, kind, dtype, payload in records(path.read_bytes()):
        if kind == 0x05:  # BGNSTR
            current = []
        elif kind == 0x06 and dtype == 0x06:  # STRNAME (ASCII)
            if current is None:
                raise ValueError(f"STRNAME outside structure at byte {offset}")
            name = text(payload)
            if name in structures:
                raise ValueError(f"duplicate GDS structure {name!r}")
            structures[name] = current
        elif kind == 0x07:  # ENDSTR
            current = None
            element = None
        elif current is None:
            continue
        elif kind == 0x11:  # ENDEL
            element = None
        elif kind in (0x08, 0x09, 0x0A, 0x0B, 0x0C) or (kind == 0x2D and dtype == 0x02):
            element = {"kind": kind, "fields": []}
            current.append(element)
        elif element is not None:
            element["fields"].append((kind, dtype, payload))
    if current is not None:
        raise ValueError("unterminated GDS structure")
    if cell not in structures:
        raise ValueError(f"GDS has no structure {cell!r}; available={sorted(structures)!r}")
    texts = []
    references = []
    boundaries = []
    counts = {}
    for structure, elements in structures.items():
        for item in elements:
            counts[f"{structure}:{item['kind']:02x}"] = counts.get(
                f"{structure}:{item['kind']:02x}", 0) + 1
            layer = datatype = name = xy = None
            for kind, _, payload in item["fields"]:
                if kind == 0x0D:
                    layer = integer2(payload)
                elif kind in (0x0E, 0x16):
                    datatype = integer2(payload)
                elif kind in (0x12, 0x19):
                    name = text(payload)
                elif kind == 0x10:
                    xy = payload
            if item["kind"] == 0x0C:
                if xy is None or len(xy) != 8:
                    raise ValueError("GDS TEXT must have one XY point")
                values = struct.unpack(">2i", xy)
                texts.append({"structure": structure, "layer": layer,
                              "texttype": datatype, "text": name,
                              "xy_dbu": [values[0], values[1]]})
            elif item["kind"] in (0x0A, 0x0B):
                references.append({"structure": structure, "reference": name})
            elif item["kind"] == 0x08:
                if xy is None or len(xy) % 8 or len(xy) < 32:
                    raise ValueError("GDS BOUNDARY requires closed XY points")
                points = [struct.unpack_from(">2i", xy, i)
                          for i in range(0, len(xy), 8)]
                if points[0] != points[-1]:
                    raise ValueError("GDS BOUNDARY is not closed")
                boundaries.append({"structure": structure, "layer": layer,
                                   "datatype": datatype, "xy_dbu": points})
    return {"path": str(path), "cell": cell, "structures": sorted(structures),
            "top_element_counts": {k: v for k, v in counts.items()
                                   if k.startswith(cell + ":")},
            "texts": [x for x in texts if x["structure"] == cell],
            "references": [x for x in references if x["structure"] == cell],
            "boundaries": [x for x in boundaries if x["structure"] == cell]}


def gds_report(path: Path, family: str, cell: str, ports: Iterable[str]) -> dict:
    raw = scan_gds(path, cell)
    try:
        layers = TEXT_LAYERS[family]
    except KeyError as exc:
        raise ValueError(f"no source-backed TEXT identity inventory for {family!r}") from exc
    identities = set(layers.values())
    required = list(ports)
    top = [item for item in raw["texts"] if item["structure"] == cell]
    accepted = [item for item in top
                if (item["layer"], item["texttype"]) in identities]
    importable = [dict(item, accepted_layer_name=next(
        name for name, identity in layers.items()
        if identity == (item["layer"], item["texttype"])))
        for item in accepted]
    accepted_ids = {id(item) for item in accepted}
    names = [item["text"] for item in importable]
    raw.update(family=family, accepted_port_text_layers=layers,
               top_text_count=len(top), importable_top_texts=importable,
               non_importable_top_texts=[t for t in top if id(t) not in accepted_ids],
               required_ports=required,
               missing_ports=[p for p in required if p not in names],
               duplicate_importable_ports=sorted(
                   p for p, n in Counter(names).items() if n > 1))
    raw["port_contract_met"] = (not raw["missing_ports"]
                                and not raw["duplicate_importable_ports"])
    return raw


def logical_spice_lines(source: str) -> list[str]:
    lines: list[str] = []
    for raw in source.splitlines():
        if raw.startswith("+") and lines:
            lines[-1] += " " + raw[1:].strip()
        elif raw.strip() and not raw.lstrip().startswith(("*", ";")):
            lines.append(raw.strip())
    return lines


def spice_report(path: Path, top: str, ports: Iterable[str]) -> dict:
    """Inspect declared interfaces and named child instances, not connectivity."""
    subcircuits: dict[str, dict] = {}
    current = None
    for line in logical_spice_lines(path.read_text()):
        fields = line.split()
        if fields[0].lower() == ".subckt" and len(fields) >= 2:
            current = fields[1]
            subcircuits[current] = {"ports": fields[2:], "instances": []}
        elif fields[0].lower() == ".ends":
            current = None
        elif current is not None and fields[0].lower().startswith("x"):
            subcircuits[current]["instances"].append(
                {"name": fields[0], "nets": fields[1:-1], "subckt": fields[-1]})
    body = subcircuits.get(top, {"ports": [], "instances": []})
    top_nets = set(body["ports"])
    local = []
    unresolved = []
    for instance in body["instances"]:
        child = subcircuits.get(instance["subckt"])
        if child is None:
            unresolved.append(instance["subckt"])
            continue
        if len(child["ports"]) != len(instance["nets"]):
            unresolved.append(f"{instance['name']}: terminal count differs")
            continue
        for pin, net in zip(child["ports"], instance["nets"]):
            if net not in top_nets:
                local.append({"instance": instance["name"], "pin": pin, "net": net})
    return {"path": str(path), "top": top, "top_found": top in subcircuits,
            "subcircuit_names": sorted(subcircuits), "ports": body["ports"],
            "required_ports": list(ports),
            "missing_ports": [p for p in ports if p not in body["ports"]],
            "instances": body["instances"],
            "unresolved_instance_subcircuits": sorted(set(unresolved)),
            "instance_nets_not_top_ports": local}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("gds", "spice"):
        child = sub.add_parser(mode)
        if mode == "gds":
            child.add_argument("family", choices=sorted(TEXT_LAYERS))
        child.add_argument("path", type=Path)
        child.add_argument("top")
        child.add_argument("--ports", nargs="+", required=True)
        child.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.mode == "gds":
        report = gds_report(args.path, args.family, args.top, args.ports)
    else:
        report = spice_report(args.path, args.top, args.ports)
    output = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output)
    print(output, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
