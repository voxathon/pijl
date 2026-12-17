#!/usr/bin/env python3
"""Compare independent Magic and the pijl substrate-only RC formula on one wire.

This probe deliberately does not claim equivalent extraction models or stage
parity.  It fixes a single axis-aligned GDS rectangle for both programs,
retains Magic's .ext records, and reports their disagreement.  No PDK file,
extracted value, expected value, fixture or tolerance is modified.

The Magic cell has one explicit label A and no devices or subcells.  Magic
extraction is performed with the installed nominal GF180 technology.  The pijl value is
computed independently from the parsed Process constants using the same
rectangle and the complete-perimeter expression; it is not extracted from
Magic output.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import struct
from typing import Any

try:
    from environment import variant_root
except ImportError:
    from .environment import variant_root


def _gds_boundary(points: tuple[tuple[int, int], ...], layer: int, datatype: int):
    from pijl_silicon.io import gds
    def rec(kind: int, data_type: int = 0, payload: bytes = b""):
        return gds.GDSRecord(kind, data_type, payload)
    def text_record(kind: int, value: str):
        raw = value.encode("ascii") + (b"\0" if len(value) % 2 else b"")
        return rec(kind, 6, raw)
    xy = b"".join(int(v).to_bytes(4, "big", signed=True) for point in points for v in point)
    return gds.GDSElement([
        rec(gds.BOUNDARY), rec(gds.LAYER, 2, layer.to_bytes(2, "big")),
        rec(gds.DATATYPE, 2, datatype.to_bytes(2, "big")),
        rec(gds.XY, 3, xy), rec(gds.ENDEL),
    ])



def _gds_text(label: str, point: tuple[int, int], layer: int, texttype: int):
    from pijl_silicon.io import gds
    raw = label.encode("ascii") + (b"\0" if len(label) % 2 else b"")
    xy = b"".join(int(v).to_bytes(4, "big", signed=True) for v in point)
    return gds.GDSElement([
        gds.GDSRecord(gds.TEXT, 0), gds.GDSRecord(gds.LAYER, 2, layer.to_bytes(2, "big")),
        gds.GDSRecord(gds.TEXTTYPE, 2, texttype.to_bytes(2, "big")),
        gds.GDSRecord(gds.XY, 3, xy), gds.GDSRecord(gds.STRING, 6, raw),
        gds.GDSRecord(gds.ENDEL, 0),
    ])

def magic_wire(root: Path, work: Path, box_nm: tuple[int, int, int, int], layer: str, *, coupling: bool = False) -> dict[str, Any]:
    """Read a caller-created GDS rectangle in unmodified Magic and extract it."""
    from pijl_silicon.io import gds
    from pijl_silicon.extract.process import process

    variant = variant_root(root, "gf180mcu")
    rc = variant / "libs.tech/magic/gf180mcuA.magicrc"
    extract_tech = variant / "libs.tech/magic/gf180mcuA-extract.tech"
    text = extract_tech.read_text(encoding="utf-8")
    source = re.compile(r"^ *default(?:areacap|perimeter|sidewall)\s+(\S+)\s+" + re.escape("metal1" if layer == "m1" else layer) + r"\s+.*$", re.M)
    source_values = [match.group(0).split() for match in source.finditer(text)]
    nominal = dict(zip(("defaultsidewall", "defaultareacap", "defaultperimeter"), source_values[:3]))
    if len(nominal) != 3 or list(nominal) != ["defaultsidewall", "defaultareacap", "defaultperimeter"]:
        raise ValueError(f"cannot identify three nominal capacitance records for {layer}")
    if float(nominal["defaultareacap"][-1]) != process("gf180mcu").area_cap_af_um2[layer]:
        raise ValueError("pijl area constant differs from installed nominal Magic deck")
    if float(nominal["defaultperimeter"][-1]) != process("gf180mcu").perimeter_cap_af_um[layer]:
        raise ValueError("pijl perimeter constant differs from installed nominal Magic deck")
    identity = process("gf180mcu").layers[layer]
    x1, y1, x2, y2 = box_nm
    def rec(kind: int, data_type: int = 0, payload: bytes = b""):
        return gds.GDSRecord(kind, data_type, payload)
    def text_record(kind: int, value: str):
        raw = value.encode("ascii") + (b"\0" if len(value) % 2 else b"")
        return rec(kind, 6, raw)
    points = ((x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1))
    structure = gds.GDSStructure(
        "wire", prefix=[rec(gds.BGNSTR, 0, struct.pack(">12h", *([2026, 12, 17, 0, 0, 0] * 2))), text_record(gds.STRNAME, "wire")],
        elements=[_gds_boundary(points, *identity), _gds_text("A", ((x1+x2)//2, (y1+y2)//2), identity[0], 10)], suffix=[rec(gds.ENDSTR)])
    library = gds.GDSLibrary(
        prefix=[rec(gds.HEADER, 2, (600).to_bytes(2, "big")), rec(gds.BGNLIB), text_record(gds.LIBNAME, "probe"),
                rec(gds.UNITS, 5, gds.encode_real8(0.001) + gds.encode_real8(1e-9))],
        structures=[structure], suffix=[rec(gds.ENDLIB)])
    gds_path = work / "wire.gds"
    gds.write(library, gds_path)
    ext = work / "wire.ext"
    log = work / "magic.log"
    commands = work / "magic.tcl"
    script = (f"gds read {{{gds_path}}}\nload wire\nselect top cell\n"
              'puts "ORACLE_WIRE_BOX [box values]"\n' +
              ("extract do coupling\n" if coupling else "extract no coupling\n") +
              'extract all\nputs "ORACLE_EXTRACT_END"\nquit -noprompt\n')
    commands.write_text(script, encoding="utf-8")
    run = subprocess.run(["magic", "-dnull", "-noconsole", "-rcfile", str(rc)],
                         input=script, cwd=work, env={**os.environ, "PDK_ROOT": str(variant.parent)},
                         text=True, capture_output=True, timeout=180, check=False)
    log.write_text(run.stdout + run.stderr, encoding="utf-8")
    ext_text = ext.read_text(encoding="utf-8") if ext.is_file() else ""
    capacitances = []
    node_capacitances = []
    for line in ext_text.splitlines():
        fields = line.split()
        if fields and fields[0] == "cap":
            try:
                capacitances.append({"nodes": fields[1:3], "capacitance_aF": float(fields[3])})
            except (IndexError, ValueError):
                capacitances.append({"unparsed": line})
        elif fields and fields[0] in ("node", "substrate"):
            try:
                node_capacitances.append({"kind": fields[0], "name": fields[1],
                                          "resistance_ohm": float(fields[2]),
                                          "capacitance_aF": float(fields[3])})
            except (IndexError, ValueError):
                node_capacitances.append({"unparsed": line})
    total_aF = (sum(row["capacitance_aF"] for row in capacitances if "capacitance_aF" in row)
                + sum(row["capacitance_aF"] for row in node_capacitances if "capacitance_aF" in row))
    stream = run.stdout + run.stderr
    return {"command": ["magic", "-dnull", "-noconsole", "-rcfile", str(rc)],
            "input_script": script, "returncode": run.returncode,
            "gds": str(gds_path), "gds_sha256": __import__("hashlib").sha256(gds_path.read_bytes()).hexdigest(),
            "ext_path": str(ext), "ext_text": ext_text, "log_path": str(log),
            "log_tail": stream[-12000:], "finished": "ORACLE_EXTRACT_END" in stream,
            "reported_box": re.findall(r"ORACLE_WIRE_BOX ([^\n]*)", stream),
            "coupling": coupling, "capacitances": capacitances,
            "node_capacitances": node_capacitances, "total_capacitance_aF": total_aF,
            "source_capacitance_records": source_values,
            "nominal_source_capacitance_records": list(nominal.values()),
            "source_tech": str(extract_tech),
            "source_tech_sha256": __import__("hashlib").sha256(extract_tech.read_bytes()).hexdigest()}


def ours_wire(box_nm: tuple[int, int, int, int], layer: str) -> dict[str, Any]:
    from pijl_silicon.extract.process import process
    model = process("gf180mcu")
    x1, y1, x2, y2 = box_nm
    length_um = abs(x2 - x1) / 1000.0
    width_um = abs(y2 - y1) / 1000.0
    area = model.area_cap_af_um2[layer]
    perimeter = model.perimeter_cap_af_um[layer]
    value = area * length_um * width_um + perimeter * 2.0 * (length_um + width_um)
    return {"length_um": length_um, "width_um": width_um,
            "area_cap_aF_um2": area, "perimeter_cap_aF_um": perimeter,
            "formula": "area*L*W + perimeter*2*(L+W)",
            "total_capacitance_aF": value,
            "source": model.source}


def compare(root: Path, work: Path, box_nm: tuple[int, int, int, int], layer: str, *, coupling: bool = False) -> dict[str, Any]:
    magic = magic_wire(root, work, box_nm, layer, coupling=coupling)
    ours = ours_wire(box_nm, layer)
    finite = math.isfinite(magic["total_capacitance_aF"])
    return {"schema": "pijl-silicon-independent-wire-rc/1", "family": "gf180mcu",
            "box_nm": list(box_nm), "layer": layer,
            "scope": "one isolated labeled rectangle; compare raw Magic node/cap records in their documented aF units with the pijl substrate-only expression; not broad extraction agreement",
            "magic": magic, "ours": ours,
            "magic_valid": (
                magic["returncode"] == 0 and magic["finished"] and finite
                and len(magic["reported_box"]) == 1
                and len(magic["node_capacitances"]) >= 1
                and all("capacitance_aF" in row and math.isfinite(row["capacitance_aF"])
                        for row in magic["node_capacitances"])
                and any(row.get("kind") == "node" for row in magic["node_capacitances"])
                and all("capacitance_aF" in row and math.isfinite(row["capacitance_aF"])
                        for row in magic["capacitances"])
                and "Cell wire couldn't be read" not in magic["log_tail"]
                and "There is nothing here to extract" not in magic["log_tail"]),
            "ours_valid": math.isfinite(ours["total_capacitance_aF"]),
            "magic_matches_ours_at_printed_1e-4_aF_precision": round(magic["total_capacitance_aF"], 4) == round(ours["total_capacitance_aF"], 4),
            "equal_within_1e-9_aF": abs(magic["total_capacitance_aF"] - ours["total_capacitance_aF"]) <= 1e-9}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--box-nm", nargs=4, type=int, default=(0, 0, 200, 230), metavar=("X1", "Y1", "X2", "Y2"))
    parser.add_argument("--layer", default="m1")
    parser.add_argument("--magic-coupling", action="store_true")
    args = parser.parse_args()
    work = args.output.resolve().parent / (args.output.stem + "-artifacts")
    work.mkdir(parents=True, exist_ok=True)
    for artifact in ("wire.ext", "wire.gds", "magic.log", "magic.tcl"):
        if (work / artifact).exists():
            (work / artifact).unlink()
    report = compare(args.pdk_root.resolve(), work, tuple(args.box_nm), args.layer, coupling=args.magic_coupling)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("schema", "box_nm", "magic_valid", "ours_valid", "magic_matches_ours_at_printed_1e-4_aF_precision", "equal_within_1e-9_aF")}, indent=2))
    print("Magic aF:", report["magic"]["total_capacitance_aF"])
    print("ours aF:", report["ours"]["total_capacitance_aF"])
    return 0 if (report["magic_valid"] and report["ours_valid"]
                 and report["equal_within_1e-9_aF"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
