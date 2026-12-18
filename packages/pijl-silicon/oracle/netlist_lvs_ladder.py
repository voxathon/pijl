#!/usr/bin/env python3
"""Bounded mapped-netlist/netgen-lvs ledger; never an acceptance verdict.

Each design is flattened directly from its immutable mapped JSON and the
installed standard-cell SPICE definitions.  The positive input is compared
against an identical temporary copy and the negative input has exactly one
transistor removed.  Netgen must explicitly diagnose a unique match and a
completed mismatch respectively.  These are netlist-adapter controls, not
layout extraction, routed LVS, sign-off, or frozen fixtures.

Example (PDKs are read-only):
  PDK_ROOT=/opt/pdks python3 oracle/netlist_lvs_ladder.py \
      --family gf180mcu --evidence-dir /tmp/netgen-ladder-gf180
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any

try:
    from environment import INSTALLED, sha256
    from netgen_controls import comparison, device_edit_preflight, remove_one_device
    from netgen_probe import setup_path
    from layout_verification import compare_netlists
except ImportError:
    from .environment import INSTALLED, sha256
    from .netgen_controls import comparison, device_edit_preflight, remove_one_device
    from .netgen_probe import setup_path
    from .layout_verification import compare_netlists

SCHEMA = "pijl-silicon-netlist-netgen-ladder/1"
SUPPLY_ORDER = ("VDD", "VSS", "VNW", "VPW", "VPWR", "VGND", "VNB", "VPB")
_SUBCKT = re.compile(r"^\s*\.subckt\s+(\S+)([^\n]*)$", re.I | re.M)


def _source_cell(text: str, cell: str) -> tuple[list[str], list[str]]:
    """Return source pin order and device lines without changing device bytes."""
    matches = list(re.finditer(r"^\s*\.subckt\s+" + re.escape(cell) + r"(?:\s|$)[^\n]*$", text, re.I | re.M))
    if len(matches) != 1:
        raise ValueError(f"installed source must contain exactly one {cell}; found {len(matches)}")
    start = matches[0]
    end = re.search(r"^\s*\.ends(?:\s|$)", text[start.end():], re.I | re.M)
    if end is None:
        raise ValueError(f"unterminated installed {cell}")
    body = text[start.end():start.end() + end.start()]
    pins = matches[0].group(0).split()[2:]
    devices = []
    pending = ""
    for raw in body.splitlines():
        line = raw.strip()
        if not line or line.startswith("*"):
            continue
        if line.startswith("+"):
            if not pending:
                raise ValueError(f"{cell}: continuation without a device")
            pending += " " + line[1:].strip()
            continue
        if pending:
            devices.append(pending)
        pending = line
    if pending:
        devices.append(pending)
    if not devices or not all(re.match(r"^X\S+\s+", line, re.I) for line in devices):
        raise ValueError(f"{cell}: expected only nonempty X-device definitions")
    return pins, devices


def _validate_design(data: dict[str, Any], family: str) -> None:
    if data.get("format") != "pijl-silicon-cell-netlist":
        raise ValueError("input is not a pijl-silicon-cell-netlist")
    if data.get("version") != 1 or data.get("mapping_version") != 2:
        raise ValueError("only immutable mapped version-1/mapping-version-2 designs are supported")
    if data.get("pdk") != family:
        raise ValueError(f"design PDK {data.get('pdk')!r} is not {family!r}")
    if not isinstance(data.get("name"), str) or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", data["name"]):
        raise ValueError("design name must be a safe SPICE identifier")
    ids = [item.get("id") for item in data.get("cells", ())]
    if len(ids) != len(set(ids)) or any(not isinstance(item, str) or not item for item in ids):
        raise ValueError("cell ids must be unique nonempty strings")
    if any(not isinstance(net.get("name"), str) or not net["name"] for net in data.get("nets", ())):
        raise ValueError("every net needs a nonempty name")


def flatten_mapped(data: dict[str, Any], installed_text: str, family: str | None = None) -> tuple[str, dict[str, Any]]:
    """Flatten a mapped design using exact source pin order and device fields.

    A logical cell pin must have a mapped net.  Every other cell port is a
    supply/body port and becomes a global top-level net.  Internal nodes are
    instance-scoped.  No pin is inferred from its position or name.
    """
    family = data.get("pdk") if family is None else family
    _validate_design(data, family)
    cells = {item["id"]: item for item in data["cells"]}
    connections: dict[tuple[str, str], str] = {}
    top_membership: dict[str, set[str]] = {}
    for net in data["nets"]:
        name = net["name"]
        for group in ("drivers", "loads"):
            for endpoint in net.get(group, ()):
                cell, pin = endpoint.get("cell"), endpoint.get("pin")
                if cell is None:
                    if endpoint.get("lane", 0) != 0:
                        raise ValueError(f"{name}: nonzero port lane {endpoint}")
                    top_membership.setdefault(pin, set()).add(name)
                else:
                    if cell not in cells or not isinstance(pin, str) or not pin:
                        raise ValueError(f"{name}: invalid cell endpoint {endpoint}")
                    if endpoint.get("lane", 0) != 0:
                        raise ValueError(f"{name}: unsupported nonzero cell lane {endpoint}")
                    key = (cell, pin)
                    if key in connections and connections[key] != name:
                        raise ValueError(f"{cell}.{pin}: driven on multiple JSON nets")
                    connections[key] = name
    for port in data.get("inputs", ()) + data.get("outputs", ()):
        name = port["name"]
        width = port.get("width", 1)
        if not isinstance(width, int) or isinstance(width, bool) or width < 1:
            raise ValueError(f"{name}: invalid port width")
        for lane in range(width):
            pin = name if width == 1 else f"{name}[{lane}]"
            if len(top_membership.get(pin, ())) != 1:
                raise ValueError(f"{pin}: expected exactly one connected top-level net")
    logical_ports = []
    for port in data.get("inputs", ()) + data.get("outputs", ()):
        logical_ports.extend(port["name"] if port["width"] == 1 else f"{port['name']}[{lane}]"
                             for lane in range(port["width"]))
    # SPICE has no bus syntax at this boundary.  A one-lane port is represented
    # by its lane spelling consistently in the top declaration and instances.
    top_nets = {next(iter(top_membership[pin])) for pin in logical_ports}
    supplies: set[str] = set()
    output = ["* Flattened from mapped JSON; installed devices retain source order.",
              f"* Design {data['name']}; PDK {family}; adapter controls only."]
    device_count = 0
    source_cells = []
    for index, (cell_id, item) in enumerate(sorted(cells.items())):
        source_name = item.get("cell") or item.get("kind")
        pins, devices = _source_cell(installed_text, source_name)
        logical = {pin for values in item.get("pins", {}).values() for pin in values}
        declared_logical = {pin for values in item.get("pins", {}).values() for pin in values}
        unknown = declared_logical - set(pins)
        if unknown:
            raise ValueError(f"{cell_id}: JSON pins not in installed cell: {sorted(unknown)}")
        non_supplies = {pin for pin in pins if pin.upper() not in SUPPLY_ORDER}
        if logical != non_supplies:
            raise ValueError(f"{cell_id}: declared logical pins {sorted(logical)} do not exactly cover installed non-supply ports {sorted(non_supplies)}")
        for pin in logical:
            if (cell_id, pin) not in connections:
                raise ValueError(f"{cell_id}.{pin}: no mapped JSON net")
        rename: dict[str, str] = {}
        for pin in pins:
            if pin in logical:
                rename[pin] = connections[(cell_id, pin)]
            else:
                # Nonlogical ports are physical supplies/wells, not silently
                # discarded terminals.  Preserve their installed global names.
                rename[pin] = pin
                supplies.add(pin)
        for local in {node for line in devices for node in line.split()[1:-1]
                      if "=" not in node and node not in rename}:
            rename[local] = f"n{index}_{len(rename)}_{local}"
        for line in devices:
            fields = line.split()
            if len(fields) < 3:
                raise ValueError(f"{cell_id}: malformed device {line}")
            nodes = fields[1:-1]
            # Parameters follow the model; identify the model as the first
            # non-node token after the source's fixed device terminal list.
            model_index = next((i for i in range(1, len(fields))
                                if "=" in fields[i]), len(fields)) - 1
            if model_index < 2:
                raise ValueError(f"{cell_id}: device has no model {line}")
            nodes = fields[1:model_index]
            try:
                mapped = [rename[node] for node in nodes]
            except KeyError as error:
                raise ValueError(f"{cell_id}: unmapped device node {error}") from error
            output.append(" ".join([fields[0] + f"_c{index}", *mapped, *fields[model_index:]]))
            device_count += 1
        source_cells.append({"id": cell_id, "cell": source_name, "pins": pins,
                             "device_count": len(devices)})
    ordered_supplies = [pin for pin in SUPPLY_ORDER if pin in supplies]
    ordered_supplies.extend(sorted(supplies - set(ordered_supplies)))
    # Rename external top nets to their public lane spellings, but only when
    # unambiguous.  Internal net names remain deterministic and legal SPICE.
    external_rename = {next(iter(top_membership[pin])): pin for pin in logical_ports}
    for index, line in enumerate(output):
        if not line.startswith("X"):
            continue
        fields = line.split()
        for position in range(1, len(fields)):
            if fields[position] in external_rename:
                fields[position] = external_rename[fields[position]]
        output[index] = " ".join(fields)
    ports = [*logical_ports, *ordered_supplies]
    output.insert(2, f".subckt {data['name']} {' '.join(ports)}".rstrip())
    output.extend([".ends", ""])
    text = "\n".join(output)
    report = {"design": data["name"], "pdk": family, "cell_count": len(cells),
              "device_count": device_count, "logical_ports": logical_ports,
              "supply_ports": ordered_supplies, "source_cells": source_cells,
              "spice_sha256": hashlib.sha256(text.encode()).hexdigest()}
    return text, report


def _route_and_extract(design: Path, work: Path, timeout: int, family: str,
                       reference: Path, executable: str, pdk_root: Path,
                       cell: str, python: str) -> dict[str, Any]:
    """Route and extract with the current CLI; compare without invoking Magic."""
    package = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(package / "src"), PDK_ROOT=str(pdk_root))
    def_path, gds_path, spice_path = work / "routed.def", work / "routed.gds", work / "pijl.spice"
    report: dict[str, Any] = {"status": "incomplete", "physical_lvs": {"status": "not_run"}}
    started = time.monotonic()
    commands = [
        [python, "-m", "pijl_silicon.cli", "route", str(design), "--pdk", family,
         "--def", str(def_path), "--gds", str(gds_path), "--seed", "0"],
        [python, "-m", "pijl_silicon.cli", "extract", str(gds_path), "--pdk", family,
         "--top", cell, "--spice", str(spice_path)],
    ]
    for label, command in zip(("route", "extract"), commands):
        try:
            run = subprocess.run(command, cwd=work, env=env, text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 timeout=timeout, check=False)
            output, returncode, status = run.stdout, run.returncode, "pass" if run.returncode == 0 else "fail"
        except subprocess.TimeoutExpired as error:
            output = (error.stdout or b"").decode() if isinstance(error.stdout, bytes) else (error.stdout or "")
            returncode, status = None, "timeout"
        except OSError as error:
            output, returncode, status = str(error), None, "incomplete"
        (work / f"{label}.stdout.txt").write_text(output, encoding="utf-8")
        report[label] = {"status": status, "returncode": returncode, "command": command,
                         "elapsed_seconds": round(time.monotonic() - started, 3),
                         "output_tail": output[-4000:]}
        if status != "pass":
            report["status"] = status
            return report
    report["def_exists"], report["gds_exists"], report["spice_exists"] = (
        def_path.is_file(), gds_path.is_file(), spice_path.is_file())
    if not all((def_path.is_file(), gds_path.is_file(), spice_path.is_file())):
        report["status"], report["failure"] = "incomplete", "CLI returned zero without all declared outputs"
        return report
    physical = compare_netlists(reference, spice_path, cell, family, work,
                                netgen=executable, pdk_root=pdk_root)
    report["physical_lvs"] = physical | {"status": "pass" if physical.get("valid") else "fail"}
    report["status"] = "pass" if physical.get("valid") else "fail"
    return report


def run_one(design: Path, family: str, pdk_root: Path, executable: str,
            work: Path, netgen_timeout: int, route_timeout: int = 0, python: str = "python3") -> dict[str, Any]:
    data = json.loads(design.read_text(encoding="utf-8"))
    source = pdk_root / INSTALLED[family]["variant"] / "libs.ref" / INSTALLED[family]["library"] / "spice" / f"{INSTALLED[family]['library']}.spice"
    setup = setup_path(pdk_root, family)
    row = {"design": design.as_posix(), "name": data.get("name"), "pdk": family,
           "design_sha256": sha256(design), "installed_source": str(source),
           "installed_source_sha256": sha256(source), "netgen_setup": str(setup),
           "netgen_setup_sha256": sha256(setup), "netgen_executable": executable,
           "netlist": {}, "reference": {}, "negative": {}, "route": {"status": "not_run"},
           "status": "incomplete"}
    try:
        text, info = flatten_mapped(data, source.read_text(encoding="utf-8"))
        row["netlist"] = dict(info, status="pass")
        if not info["device_count"]:
            row["status"], row["failure"] = "incomplete", "zero-device netlist is not a meaningful netgen LVS comparison"
            return row
    except Exception as error:
        row.update(status="fail", failure=f"netlist construction: {type(error).__name__}: {error}")
        return row
    work.mkdir(parents=True, exist_ok=True)
    reference, copy, negative = work / "reference.spice", work / "copy.spice", work / "negative.spice"
    reference.write_text(text, encoding="utf-8")
    copy.write_text(text, encoding="utf-8")
    try:
        edited, removed, line = remove_one_device(text, data["name"])
        preflight = device_edit_preflight(text, edited, data["name"])
        if not preflight["valid"]:
            raise ValueError(preflight["failure"])
        negative.write_text(edited, encoding="utf-8")
        row["negative_edit"] = dict(preflight, line=line, removed=removed,
                                    negative_sha256=sha256(negative))
    except Exception as error:
        row.update(status="fail", failure=f"negative construction: {type(error).__name__}: {error}")
        return row
    # netgen_controls.comparison has a fixed 120-second historical bound.  The
    # ladder rejects smaller requested bounds rather than pretending to honor them.
    if netgen_timeout < 120:
        row.update(status="incomplete", failure="netgen_timeout below existing adapter's 120s bound")
        return row
    good = comparison(executable, reference, copy, data["name"], setup, work, "positive")
    bad = comparison(executable, reference, negative, data["name"], setup, work, "negative")
    for key, result, positive in (("reference", good, True), ("negative", bad, False)):
        passed = (result.get("returncode") == 0 and result.get("log_exists") and result.get("lvs_done")
                  and not result.get("explicit_mismatch") and not result.get("log_explicit_mismatch")
                  and result.get("explicit_unique_match") and result.get("log_explicit_match")) if positive else (
                  result.get("returncode") == 0 and result.get("log_exists") and result.get("lvs_done")
                  and not result.get("explicit_unique_match") and not result.get("log_explicit_match")
                  and result.get("explicit_mismatch") and result.get("log_explicit_mismatch"))
        row[key] = {k: v for k, v in result.items() if not k.startswith("_")} | {"status": "pass" if passed else "fail"}
        (work / f"{key}.stdout.txt").write_text(result.get("_output", ""), encoding="utf-8")
    if row["reference"]["status"] == "pass" and row["negative"]["status"] == "pass":
        row["status"] = "pass"
    else:
        row["status"], row["failure"] = "fail", "positive unique-match or negative explicit-mismatch control failed"
    if route_timeout:
        row["route"] = _route_and_extract(design, work, route_timeout, family, reference,
                                            executable, pdk_root, data["name"], python)
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=tuple(INSTALLED), required=True)
    parser.add_argument("--design", action="append", type=Path, help="repeat to bound selection")
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--python", default=os.environ.get("PYTHON") or shutil.which("python3") or "python3",
                        help="project interpreter with numpy for optional route/extract")
    parser.add_argument("--netgen", default=shutil.which("netgen-lvs") or "/usr/bin/netgen-lvs")
    parser.add_argument("--netgen-timeout", type=int, default=120)
    parser.add_argument("--route-timeout", type=int, default=0)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    package = Path(__file__).resolve().parents[1]
    designs = args.design or sorted(p for p in (package / "designs").glob(f"*/v*/{args.family}.json")
                                   if p.parent.parent.name != "rv32e")
    if not designs:
        parser.error("no selected mapped designs")
    args.evidence_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for design in designs:
        work = args.evidence_dir / design.parent.parent.name / design.parent.name
        row = run_one(design.resolve(), args.family, args.pdk_root.resolve(), args.netgen,
                      work, args.netgen_timeout, args.route_timeout, args.python)
        rows.append(row)
        print(json.dumps({key: row.get(key) for key in ("design", "status", "failure")}, sort_keys=True), flush=True)
    summary = {"schema": SCHEMA, "family": args.family,
               "netgen_executable": args.netgen, "python": args.python, "pdk_root": str(args.pdk_root),
               "counts": {status: sum(row["status"] == status for row in rows)
                          for status in ("pass", "fail", "incomplete")},
               "route_counts": {status: sum(row["route"]["status"] == status for row in rows)
                                for status in ("pass", "fail", "timeout", "not_run", "incomplete")},
               "scope": "mapped-netlist controls plus separately classified optional route/extract/physical netgen; no Magic; not stage acceptance",
               "rows": rows}
    text = json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n"
    (args.evidence_dir / "summary.json").write_text(text, encoding="utf-8")
    print(json.dumps({key: summary[key] for key in ("family", "counts", "route_counts")}, sort_keys=True))
    return 0 if summary["counts"] == {"pass": len(rows), "fail": 0, "incomplete": 0} else 1


if __name__ == "__main__":
    raise SystemExit(main())
