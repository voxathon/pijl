#!/usr/bin/env python3
"""Extract one installed standard cell with Magic and preserve its raw RC model.

This is independent execution evidence, not a fitted comparison, frozen fixture,
or stage claim.  The input is the installed library GDS, read without changes.
The report keeps Magic's node lumped resistance, node/substrate capacitance, and
pairwise coupling capacitance distinct.  In particular, a sum of incident
capacitors is *not* an equivalent grounded load and is not presented as one.

Run from the repository root, for example:

  python3 packages/pijl-silicon/oracle/magic_cell_rc.py \
    --family gf180mcu --evidence-dir /tmp/gf180-inv-rc \
    --output /tmp/gf180-inv-rc/report.json

The command returns zero only when Magic completed, the expected cell and tech
were loaded, and every RC record was parsed with its documented scale.  It does
not compare against pijl-silicon and therefore is not itself a parity verdict.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
from typing import Any

try:
    from environment import INSTALLED, variant_root
except ImportError:
    from .environment import INSTALLED, variant_root


DEFAULT_CELLS = {
    "gf180mcu": "gf180mcu_fd_sc_mcu7t5v0__inv_1",
    "sky130": "sky130_fd_sc_hd__inv_1",
    "ihp-sg13g2": "sg13g2_inv_1",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tokenize(line: str) -> list[str]:
    """Parse the simple shell-like quoting used by Magic .ext node names."""
    return shlex.split(line, posix=True)


def parse_ext(text: str) -> dict[str, Any]:
    scale = {"resistance_milliohm": Decimal(1),
             "capacitance_attofarad": Decimal(1),
             "length_centimicron": Decimal(1)}
    nodes: list[dict[str, Any]] = []
    couplings: list[dict[str, Any]] = []
    resistors: list[dict[str, Any]] = []
    environment: list[list[str]] = []
    unhandled: list[str] = []
    for line in text.splitlines():
        fields = tokenize(line)
        if not fields:
            continue
        kind = fields[0]
        if kind == "scale":
            if len(fields) != 4:
                raise ValueError(f"invalid scale record: {line}")
            scale = {"resistance_milliohm": Decimal(fields[1]),
                     "capacitance_attofarad": Decimal(fields[2]),
                     "length_centimicron": Decimal(fields[3])}
        elif kind in ("node", "substrate"):
            if len(fields) < 8:
                raise ValueError(f"invalid {kind} record: {line}")
            nodes.append({
                "kind": kind,
                "name": fields[1],
                "raw_resistance": fields[2],
                "raw_capacitance": fields[3],
                "resistance_ohm": str(Decimal(fields[2]) * scale["resistance_milliohm"] / 1000),
                "substrate_capacitance_aF": str(Decimal(fields[3]) * scale["capacitance_attofarad"]),
                "point_raw": [fields[4], fields[5]],
                "point_layer": fields[6],
                "resistance_class_area_perimeter_raw": fields[7:],
                "source_record": line,
            })
        elif kind == "cap":
            if len(fields) != 4:
                raise ValueError(f"invalid cap record: {line}")
            couplings.append({
                "nodes": fields[1:3],
                "raw_capacitance": fields[3],
                "capacitance_aF": str(Decimal(fields[3]) * scale["capacitance_attofarad"]),
                "source_record": line,
            })
        elif kind == "resist":
            if len(fields) != 4:
                raise ValueError(f"invalid resist record: {line}")
            resistors.append({
                "nodes": fields[1:3],
                "raw_resistance": fields[3],
                "resistance_ohm": str(Decimal(fields[3]) * scale["resistance_milliohm"] / 1000),
                "source_record": line,
            })
        elif kind in ("timestamp", "version", "tech", "style", "resistclasses"):
            environment.append(fields)
        elif kind in ("parameters", "port", "device", "fet", "equiv", "attr",
                      "use", "merge", "adjust", "killnode", "distance"):
            # These records are retained verbatim in the artifact .ext file.
            # They are not needed for the RC decomposition.
            continue
        else:
            unhandled.append(line)
    if unhandled:
        raise ValueError(f"unhandled .ext records: {unhandled!r}")
    by_net: dict[str, Any] = {}
    for node in nodes:
        name = node["name"]
        if name in by_net:
            raise ValueError(f"duplicate node/substrate name requires explicit handling: {name}")
        by_net[name] = {
            "node_kind": node["kind"],
            "lumped_resistance_ohm": node["resistance_ohm"],
            "substrate_capacitance_aF": node["substrate_capacitance_aF"],
            "coupling_capacitances": [],
            "incident_capacitance_sum_aF": node["substrate_capacitance_aF"],
        }
    for cap in couplings:
        endpoints = cap["nodes"]
        if len(set(endpoints)) != 2 or any(endpoint not in by_net for endpoint in endpoints):
            raise ValueError(f"coupling endpoint is absent or degenerate: {cap}")
        for endpoint in endpoints:
            by_net[endpoint]["coupling_capacitances"].append({
                "other_node": endpoints[1] if endpoint == endpoints[0] else endpoints[0],
                "capacitance_aF": cap["capacitance_aF"],
            })
        for endpoint in endpoints:
            previous = Decimal(by_net[endpoint]["incident_capacitance_sum_aF"])
            by_net[endpoint]["incident_capacitance_sum_aF"] = str(previous + Decimal(cap["capacitance_aF"]))
    return {
        "scale": {key: str(value) for key, value in scale.items()},
        "nodes": nodes,
        "coupling_capacitances": couplings,
        "explicit_resist_records": resistors,
        "per_net": by_net,
        "environment_records": environment,
        "limitations": [
            "Node R is Magic's coarse lumped R*C delay approximation, not a distributed wire RC network.",
            "Magic documents lumped node R as having no meaning in SPICE; ext2spice does not emit those node R values as resistors.",
            "Node capacitance excludes some device-related capacitance as documented by ext(5); this is not total device-plus-wire input capacitance.",
            "The substrate record denotes Magic's substrate node; it is not evidence of zero physical substrate parasitics.",
            "incident_capacitance_sum_aF is bookkeeping only, not an equivalent grounded capacitance or delay model.",
        ],
    }


def parse_spice_rc(text: str) -> dict[str, Any]:
    capacitors = []
    resistors = []
    for raw in text.splitlines():
        line = raw.strip()
        fields = line.split()
        if not fields or line.startswith("*"):
            continue
        if fields[0].upper().startswith("C") and len(fields) >= 4:
            capacitors.append({"name": fields[0], "nodes": fields[1:3], "value": fields[3], "source_record": raw})
        elif fields[0].upper().startswith("R") and len(fields) >= 4:
            resistors.append({"name": fields[0], "nodes": fields[1:3], "value": fields[3], "source_record": raw})
    return {"capacitors": capacitors, "resistors": resistors}


def run_probe(family: str, cell: str, pdk_root: Path, evidence: Path, *, coupling: bool = True, run_magic: bool = True) -> dict[str, Any]:
    item = INSTALLED[family]
    variant = variant_root(pdk_root, family)
    magic_dir = variant / "libs.tech/magic"
    rc = magic_dir / f"{item['variant']}.magicrc"
    tech = magic_dir / f"{item['variant']}.tech"
    extract_tech = magic_dir / f"{item['variant']}-extract.tech"
    library = variant / "libs.ref" / item["library"]
    gds = library / "gds" / f"{item['library']}.gds"
    for path in (rc, tech, extract_tech, gds):
        if not path.is_file():
            raise FileNotFoundError(path)
    evidence.mkdir(parents=True, exist_ok=True)
    ext = evidence / f"{cell}.ext"
    spice = evidence / "magic.spice"
    log = evidence / "magic.log"
    commands = evidence / "magic.tcl"
    for artifact in (ext, spice, log, commands):
        if artifact.exists():
            artifact.unlink()
    # ext2spice thresholds of zero retain even small capacitors.  Lumped R is
    # intentionally obtained from .ext, because ext2spice does not emit it.
    script = f"""extract path .
gds read {{{gds}}}
load {{{cell}}}
puts "ORACLE_TECH [tech name]"
puts "ORACLE_CELL [cellname list self]"
extract do local
extract do aliases
extract {"do" if coupling else "no"} coupling
extract do lumped
extract all
puts "ORACLE_EXTRACT_DONE"
ext2spice lvs
ext2spice cthresh 0
ext2spice rthresh 0
ext2spice -o {{{spice}}}
puts "ORACLE_SPICE_DONE"
quit -noprompt
"""
    commands.write_text(script, encoding="utf-8")
    argv = ["/usr/local/bin/magic", "-dnull", "-noconsole", "-rcfile", str(rc)]
    env = {**os.environ, "PDK_ROOT": str(variant.parent)}
    if run_magic:
        run = subprocess.run(argv, input=script, cwd=evidence, env=env, text=True,
                             capture_output=True, timeout=180, check=False)
        returncode = run.returncode
        stream = run.stdout + run.stderr
        log.write_text(stream, encoding="utf-8")
    else:
        returncode = None
        stream = log.read_text(encoding="utf-8") if log.is_file() else ""
    ext_text = ext.read_text(encoding="utf-8") if ext.is_file() else ""
    spice_text = spice.read_text(encoding="utf-8") if spice.is_file() else ""
    parsed = parse_ext(ext_text) if ext_text else None
    version_run = subprocess.run([argv[0], "-dnull", "-noconsole", "--version"],
                                 text=True, capture_output=True, timeout=15, check=False)
    version = (version_run.stdout + version_run.stderr).strip()
    input_files = {}
    for name, path in (("gds", gds), ("magicrc", rc), ("magic_tech", tech),
                       ("magic_extract_tech", extract_tech), ("input_script", commands)):
        input_files[name] = {"path": str(path), "sha256": sha256(path)}
    artifacts = {}
    for name, path in (("ext", ext), ("spice", spice), ("magic_log", log)):
        artifacts[name] = {"path": str(path), "exists": path.is_file(),
                           "sha256": sha256(path) if path.is_file() else None}
    valid = bool(
        returncode == 0 and ext.is_file() and spice.is_file() and parsed
        and f"ORACLE_TECH {item['variant']}" in stream
        and f"ORACLE_CELL {cell}" in stream
        and "ORACLE_EXTRACT_DONE" in stream and "ORACLE_SPICE_DONE" in stream
        and "exttospice finished." in stream
        and len(parsed["nodes"]) > 0
    )
    return {
        "schema": "pijl-silicon-magic-cell-rc/1",
        "status": "execution-evidence-not-comparison-not-signoff",
        "family": family,
        "cell": cell,
        "coupling_enabled": coupling,
        "magic_executed": run_magic,
        "pdk": {"root": str(pdk_root), "variant_root": str(variant),
                "installed_hash": item["hash"], "variant": item["variant"],
                "library": item["library"]},
        "tool": {"executable": argv[0], "version_command": [argv[0], "-dnull", "-noconsole", "--version"],
                 "version_returncode": version_run.returncode, "version": version},
        "command": argv,
        "working_directory": str(evidence),
        "environment_override": {"PDK_ROOT": str(variant.parent)},
        "stdin_script": script,
        "returncode": returncode,
        "input_files": input_files,
        "artifacts": artifacts,
        "magic_valid": valid,
        "ext": parsed,
        "spice_rc": parse_spice_rc(spice_text),
        "log_tail": stream[-4000:],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=tuple(DEFAULT_CELLS), default="gf180mcu")
    parser.add_argument("--cell", help="Installed top cell (default: the family's inv_1)")
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--no-coupling", action="store_true", help="Also supported for a separate raw no-coupling control; not a normalization")
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    cell = args.cell or DEFAULT_CELLS[args.family]
    report = run_probe(args.family, cell, args.pdk_root.resolve(), args.evidence_dir.resolve(), coupling=not args.no_coupling)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print(json.dumps({"schema": report["schema"], "family": family_name(args.family),
                      "cell": cell, "magic_valid": report["magic_valid"],
                      "nodes": len(report["ext"]["nodes"]) if report["ext"] else 0,
                      "couplings": len(report["ext"]["coupling_capacitances"]) if report["ext"] else 0,
                      "spice_capacitors": len(report["spice_rc"]["capacitors"]),
                      "spice_resistors": len(report["spice_rc"]["resistors"]),
                      "output": str(args.output)}, indent=2))
    return 0 if report["magic_valid"] else 1


def family_name(name: str) -> str:
    return name


if __name__ == "__main__":
    raise SystemExit(main())
