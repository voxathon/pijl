#!/usr/bin/env python3
"""Independent GF180 extracted-path timing evidence with real ngspice.

This is a *probe*, not a frozen fixture, parity/stage claim or sign-off. It
places/routes the checked-in GF180 inverter, extracts its GDS devices and the
routed Elmore RC network, runs ngspice against installed PDK models, and
compares the complete primary-input to primary-output path with pijl STA.

No tolerance or expected result is inferred from ngspice. The unchanged
OQ-017 comparison criterion (10% of reference OR 5 ps) is used. Delay and
slew are both checked; output slew is the physical 30/70 waveform interval,
matching STA reports after their single Liberty table-value conversion. A
nonzero exit denotes a failed comparison, not an oracle failure to execute. This extracted-path probe is separate from the
official OQ-017 cell-arc comparison and does not diagnose or replace it.

Standalone reproduction (from packages/pijl-silicon; /tmp is ephemeral):

    WORK="$XDG_CACHE_HOME/extracted-inverter"; mkdir -p "$WORK"
    PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy \
      python oracle/extracted_sta_ngspice.py run "$WORK" --json "$WORK/reference.json"
    PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy \
      python oracle/extracted_sta_ngspice.py candidate "$WORK" --json "$WORK/sta.json"

The first command regenerates GDS/SPICE/RC and runs ngspice. The second runs
STA independently and emits the candidate. `compare WORK --candidate ...`
compares saved artifacts without rerunning either tool. `evidence WORK`
reruns the complete workflow and records exact commands and input hashes.
"""
from __future__ import annotations

import argparse
import importlib
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any

# Do not tune these: OQ-017's criterion is intentionally reused verbatim.
# This is local because sta_ngspice has no exported per-metric comparator.
TOLERANCE = {"relative": 0.10, "absolute_s": 5.0e-12}
DESIGN = Path("designs/inverter/v2/gf180mcu.json")
VDD = 1.8
INPUT_TABLE_SLEW_S = 20.0e-12
OUTPUT_LOAD_F = 3.743e-15
DERATE = 0.5
# A 100 ps ramp has a 40 ps physical 30/70 slew and hence 20 ps table slew.
RAMP_START_S = 100.0e-12
RAMP_END_S = 200.0e-12
FALL_START_S = 3000.0e-12
FALL_END_S = 3100.0e-12
STOP_S = 5.0e-9
STEP_S = 0.5e-12


def _errors(values: dict[str, dict[str, float]], *, relative: float,
            absolute_s: float) -> list[str]:
    """Compare every supplied pair using max(absolute, relative*reference).

    Missing, nonnumeric and nonfinite values are errors.  The reference is
    never used to change a candidate value or the comparison criterion.
    """
    errors: list[str] = []
    for name, pair in values.items():
        if not isinstance(pair, dict) or "candidate" not in pair or "reference" not in pair:
            errors.append(f"{name}: missing candidate/reference")
            continue
        candidate, reference = pair["candidate"], pair["reference"]
        if (not isinstance(candidate, (int, float)) or isinstance(candidate, bool)
                or not isinstance(reference, (int, float)) or isinstance(reference, bool)
                or not math.isfinite(candidate) or not math.isfinite(reference)):
            errors.append(f"{name}: non-finite or nonnumeric candidate/reference")
            continue
        tolerance = max(absolute_s, relative * abs(reference))
        if abs(candidate - reference) > tolerance:
            errors.append(f"{name}: |{candidate:.17g}-{reference:.17g}|>{tolerance:.17g}")
    return errors


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _ps(value: float) -> float:
    return value * 1.0e12


def _load_engine():
    try:
        from pijl_silicon import pdk
        from pijl_silicon.place import place
        from pijl_silicon.place.defout import text
        from pijl_silicon.route import route_file
        from pijl_silicon.extract import extract_file
        from pijl_silicon.extract.rc import extract_routed_rc
        from pijl_silicon.sta import align_routed_rc_to_design, analyze
    except ImportError as exc:
        raise RuntimeError("use PYTHONPATH=src from packages/pijl-silicon") from exc
    return pdk, place, text, route_file, extract_file, extract_routed_rc, align_routed_rc_to_design, analyze


def build_design(work: Path) -> dict[str, Any]:
    """Generate fresh artifacts; no checked-in GDS/RC fixture is used."""
    pdk, place, def_text, route_file, extract_file, extract_routed_rc, _, _ = _load_engine()
    process = pdk.load("gf180mcu")
    source = DESIGN.resolve()
    placement = place(process, json.loads(source.read_text()), seed=0)
    defio = importlib.import_module("pijl_silicon.io.def")
    placed = defio.parse(def_text(placement))
    routed = route_file(placed, process, seed=0,
                        def_output=work / "routed.def",
                        json_output=work / "route.json",
                        gds_output=work / "routed.gds")
    top = routed.document.design
    extracted = extract_file(work / "routed.gds", process, top=top,
                             spice_output=work / "extracted.spice",
                             json_output=work / "extract.json")
    rc = extract_routed_rc(routed, work / "routed.gds", process)
    (work / "rc.json").write_text(json.dumps(rc, indent=2) + "\n")
    return {"design": source, "top": top, "rc": rc, "extracted": extracted,
            "route_metrics": routed.metrics, "pdk": process}


def make_deck(root: Path, top: str, rc: dict[str, Any], work: Path) -> str:
    """A flat deck preserving each exported RC edge/node and every device.

    The GDS SPICE supplies transistor-level extracted devices; its port order
    is read from that exact file. The RC export is added separately because
    the current GDS SPICE emitter intentionally omits wire parasitics. This
    is the same distributed_elmore network passed to STA, not a fitted RC.
    Exported terminals map terminal names to string node IDs; they are not a
    set of integer IDs.
    """
    variant = root / "gf180mcuA"
    subckt = (work / "extracted.spice").read_text()
    line = next(x for x in subckt.splitlines() if x.lower().startswith(".subckt "))
    ports = line.split()[2:]
    # The installed primitive uses I/ZN, while the current routed GF180
    # wrapper deliberately preserves the logical DEF ports a/y.  Bind only
    # those two explicitly equivalent source interfaces; never guess by
    # declaration position or accept arbitrary signal spellings.  Transistor
    # connectivity, geometry, stimulus, RC and load stay byte-for-byte intact.
    port_maps = (
        {"VSS": "vss", "VDD": "vdd", "ZN": "zn", "I": "i", "VNW": "vnw", "VPW": "vpw"},
        {"VSS": "vss", "VDD": "vdd", "y": "zn", "a": "i", "VNW": "vnw", "VPW": "vpw"},
    )
    port_for = next((item for item in port_maps
                     if len(ports) == len(item) and set(ports) == set(item)), None)
    if port_for is None:
        raise ValueError(f"unexpected extracted ports: {ports}")
    instance_nodes = " ".join(port_for[x] for x in ports)
    nets = rc["nets"]
    input_net = next(n for n in nets if "inverter/1" in n["name"])
    output_net = next(n for n in nets if "inverter/2" in n["name"])
    lines = [
        "* Independent extracted GF180 inverter path timing reference.",
        ".temp 25",
        f".include {variant / 'libs.tech/ngspice/design.ngspice'}",
        f".lib {variant / 'libs.tech/ngspice/sm141064.ngspice'} typical",
        f".include {work / 'extracted.spice'}",
        "VDD vdd 0 1.8", "VSS vss 0 0", "VNW vnw 0 1.8", "VPW vpw 0 0",
        "VIN a 0 PWL(0 0 100p 0 200p 1.8 3000p 1.8 3100p 0 5n 0)",
    ]
    node_names: dict[tuple[str, str], str] = {}

    def emit_net(net: dict[str, Any], root_node: str, leaf_node: str,
                 root_terminal: str, leaf_terminal: str) -> None:
        nodes = net["nodes"]
        terminals = net["terminals"]
        if root_terminal not in terminals or leaf_terminal not in terminals:
            raise ValueError(f"missing RC terminals for {net['name']}")
        root_id = terminals[root_terminal]
        leaf_id = terminals[leaf_terminal]
        if root_id == leaf_id or root_id not in {n["id"] for n in nodes} or leaf_id not in {n["id"] for n in nodes}:
            raise ValueError(f"invalid RC terminals for {net['name']}")

        def node_name(node_id: str) -> str:
            if node_id == root_id:
                return root_node
            if node_id == leaf_id:
                return leaf_node
            return "n_" + net["name"].replace("/", "_") + "_" + node_id.rsplit(":p", 1)[-1]

        for node in nodes:
            node_id = node["id"]
            node_names[(net["name"], node_id)] = node_name(node_id)
            capacitance = float(node["capacitance_farad"])
            if not math.isfinite(capacitance) or capacitance < 0:
                raise ValueError("invalid exported capacitance")
            if capacitance:
                lines.append(f"C_{node_name(node_id)} {node_name(node_id)} 0 {capacitance:.17g}")
        for index, edge in enumerate(net["edges"]):
            resistance = float(edge["resistance_ohm"])
            if not math.isfinite(resistance) or resistance < 0:
                raise ValueError("invalid exported resistance")
            lines.append(f"R_{net['name'].replace('/', '_')}_{index} "
                         f"{node_name(edge['from'])} {node_name(edge['to'])} {resistance:.17g}")

    def emit_supply_net(net: dict[str, Any], source_node: str) -> None:
        """Retain an extracted rail tree between its source and cell ports."""
        terminals = net.get("terminals", {})
        pin = f"PIN/{net['name']}"
        if set(terminals) != {pin, f"inverter/3/{net['name']}"}:
            raise ValueError(f"unexpected supply RC terminals for {net['name']}")
        nodes = net["nodes"]
        node_ids = {node["id"] for node in nodes}
        if (net.get("root") != terminals[pin] or not node_ids
                or net["root"] not in node_ids):
            raise ValueError(f"invalid supply RC root for {net['name']}")
        if not {terminals[pin], terminals[f"inverter/3/{net['name']}"]} <= node_ids:
            raise ValueError(f"invalid supply RC terminals for {net['name']}")
        connected = {net["root"]}
        edges = net["edges"]
        for _ in range(len(node_ids)):
            for edge in edges:
                if edge["from"] not in node_ids or edge["to"] not in node_ids:
                    raise ValueError(f"invalid supply RC edge for {net['name']}")
                if edge["from"] in connected:
                    connected.add(edge["to"])
                if edge["to"] in connected:
                    connected.add(edge["from"])
        if connected != node_ids:
            raise ValueError(f"disconnected supply RC records for {net['name']}")
        # The reference protocol has ideal sources directly at the cell rails.
        # Consequently every node of a rail tree is held at its source node;
        # this neither drops nor adds coupling to the measured signal nets.
        names = {node_id: source_node for node_id in node_ids}
        for node_index, node in enumerate(nodes):
            node_id = node["id"]
            node_names[(net["name"], node_id)] = names[node_id]
            capacitance = float(node["capacitance_farad"])
            if not math.isfinite(capacitance) or capacitance < 0:
                raise ValueError("invalid exported capacitance")
            if capacitance:
                lines.append(f"C_{names[node_id]}_{node_index} "
                             f"{names[node_id]} 0 {capacitance:.17g}")
        for index, edge in enumerate(net["edges"]):
            resistance = float(edge["resistance_ohm"])
            if not math.isfinite(resistance) or resistance < 0:
                raise ValueError("invalid exported resistance")
            lines.append(f"R_{net['name']}_{index} {names[edge['from']]} "
                         f"{names[edge['to']]} {resistance:.17g}")

    emit_net(input_net, "a", "i", "PIN/a", "inverter/3/I")
    lines.append(f"XDUT {instance_nodes} {top}")
    emit_net(output_net, "zn", "y", "inverter/3/ZN", "PIN/y")
    supply_nets = [net for net in rc["nets"] if net["name"] in {"VDD", "VSS"}]
    if {net["name"] for net in supply_nets} != {"VDD", "VSS"}:
        raise ValueError("extracted supply RC records are incomplete")
    for net in supply_nets:
        emit_supply_net(net, net["name"].lower())
    for index, coupling in enumerate(rc.get("coupling_capacitances", [])):
        try:
            left = node_names[(coupling["from_net"], coupling["from_node"])]
            right = node_names[(coupling["to_net"], coupling["to_node"])]
        except KeyError as error:
            raise ValueError(f"unmapped coupling endpoint: {error.args[0]}") from error
        capacitance = float(coupling["capacitance_farad"])
        if not math.isfinite(capacitance) or capacitance < 0:
            raise ValueError("invalid exported coupling capacitance")
        lines.append(f"C_COUPLING_{index} {left} {right} {capacitance:.17g}")
    lines += [
        f"CLOAD y 0 {OUTPUT_LOAD_F:.17g}",
        ".control", "set wr_singlescale", "set wr_vecnames",
        f"tran {STEP_S:.17g} {STOP_S:.17g} 0 {STEP_S:.17g}",
        f"wrdata {work / 'wave.dat'} v(a) v(i) v(zn) v(y)",
        ".endc", ".end", "",
    ]
    return "\n".join(lines)


def read_waveform(path: Path) -> list[tuple[float, ...]]:
    rows: list[tuple[float, ...]] = []
    for line in path.read_text().splitlines():
        try:
            values = tuple(float(x) for x in line.split())
        except ValueError:
            continue
        if len(values) == 5 and all(math.isfinite(x) for x in values):
            rows.append(values)
    if len(rows) < 100:
        raise RuntimeError(f"ngspice waveform too short: {path}")
    return rows


def _cross(rows: list[tuple[float, ...]], column: int, level: float,
           lo: float, hi: float) -> float:
    for previous, current in zip(rows, rows[1:]):
        a, b = previous[column], current[column]
        if a != b and min(a, b) <= level <= max(a, b):
            t = previous[0] + (level - a) / (b - a) * (current[0] - previous[0])
            if lo <= t <= hi:
                return t
    raise RuntimeError(f"missing {level} crossing in column {column} [{lo}, {hi}]")


def measure(rows: list[tuple[float, ...]]) -> dict[str, dict[str, float]]:
    result: dict[str, dict[str, float]] = {}
    for transition, lo, hi in (("fall", 100e-12, 1e-9), ("rise", 2900e-12, 4500e-12)):
        values = {name: {pct: _cross(rows, column, VDD * pct / 100,
                                    lo if name in ("a", "i") else lo + 80e-12, hi)
                         for pct in (30, 50, 70)}
                  for name, column in (("a", 1), ("i", 2), ("zn", 3), ("y", 4))}
        result[transition] = {
            "input50_s": values["a"][50], "cell_input50_s": values["i"][50],
            "cell_output50_s": values["zn"][50], "port_output50_s": values["y"][50],
            "path_delay_s": values["y"][50] - values["a"][50],
            "cell_delay_s": values["zn"][50] - values["i"][50],
            "input_rc_delay_s": values["i"][50] - values["a"][50],
            "output_rc_delay_s": values["y"][50] - values["zn"][50],
            "physical_output_slew_s": abs(values["y"][70] - values["y"][30]),
            # This is already the physical 30--70 interval. Liberty's derate
            # converts normalized transition-table values to this unit; it is
            # not a second conversion of a directly measured waveform.
            "output_slew_s": abs(values["y"][70] - values["y"][30]),
            "crossings_s": {k: v for k, v in values.items()},
        }
    return result


def run_reference(work: Path, *, pdk_root: Path | None = None) -> dict[str, Any]:
    work.mkdir(parents=True, exist_ok=True)
    built = build_design(work)
    root = pdk_root or Path(os.environ.get("PDK_ROOT", "/opt/pdks"))
    deck = make_deck(root, built["top"], built["rc"], work)
    (work / "reference.cir").write_text(deck)
    executable = shutil.which("ngspice")
    if not executable:
        raise RuntimeError("ngspice not found")
    # design.ngspice includes its model deck by a relative path. The PDK is
    # read-only; running in its original directory preserves that include.
    run = subprocess.run([executable, "-b", str(work / "reference.cir")],
                         cwd=root / "gf180mcuA/libs.tech/ngspice",
                         text=True, capture_output=True)
    (work / "ngspice.log").write_text(run.stdout + run.stderr)
    if run.returncode or not (work / "wave.dat").is_file():
        raise RuntimeError(f"ngspice failed ({run.returncode}); see {work / 'ngspice.log'}")
    rows = read_waveform(work / "wave.dat")
    references = measure(rows)
    result = {"schema": "pijl-silicon-extracted-ngspice/1", "status": "complete",
              "top": built["top"], "pdk": "gf180mcu", "corner": "typical",
              "temperature_c": 25.0, "vdd_v": VDD, "ngspice": executable,
              "command": [executable, "-b", str(work / "reference.cir")],
              "cwd": str(root / "gf180mcuA/libs.tech/ngspice"),
              "returncode": run.returncode, "samples": len(rows),
              "input_table_slew_s": INPUT_TABLE_SLEW_S,
              "input_physical_slew_s": 40e-12, "slew_derate": DERATE,
              "output_load_f": OUTPUT_LOAD_F,
              "ramp_s": {"rise": [RAMP_START_S, RAMP_END_S], "fall": [FALL_START_S, FALL_END_S]},
              "thresholds": {"delay_pct": 50, "slew_pct": [30, 70]},
              "references": references, "route_metrics": built["route_metrics"],
              "inputs": {name: {"sha256": _sha(work / name), "bytes": (work / name).stat().st_size}
                         for name in ("routed.gds", "extracted.spice", "rc.json", "reference.cir", "wave.dat")},
              "design": str(built["design"]),
              "design_sha256": _sha(built["design"]),
              "extracted_spice": (work / "extracted.spice").read_text(),
              "deck": deck,
              "ngspice_log_sha256": _sha(work / "ngspice.log")}
    (work / "reference.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def run_candidate(work: Path) -> dict[str, Any]:
    pdk, _, _, _, _, _, align, analyze = _load_engine()
    process = pdk.load("gf180mcu")
    source = DESIGN.resolve()
    rc = json.loads((work / "rc.json").read_text())
    parasitics = align(rc, source)
    report = analyze(source, process, parasitics=parasitics,
                     input_slew_s=INPUT_TABLE_SLEW_S,
                     output_loads_f={"y": OUTPUT_LOAD_F})
    (work / "sta.json").write_text(json.dumps(report, indent=2) + "\n")
    (work / "parasitics.json").write_text(json.dumps(parasitics, indent=2) + "\n")
    return report


def compare(work: Path, candidate: Path | None = None) -> dict[str, Any]:
    reference = json.loads((work / "reference.json").read_text())
    report = json.loads((candidate or work / "sta.json").read_text())
    values: dict[str, dict[str, Any]] = {}
    for transition in ("fall", "rise"):
        arcs = [a for a in report["arc_delays"] if a.get("cell")
                and a.get("output_transition") == transition]
        if len(arcs) != 1:
            raise ValueError(f"expected exactly one {transition} cell arc, got {len(arcs)}")
        arc = arcs[0]
        output = report["pins"]["y"][transition]
        ref = reference["references"][transition]
        # Arrival is the whole a->y path, including both RC wire contributions.
        candidate_delay = output["arrival_s"]
        input_rc_delay = report["pins"]["inverter/3.I"][transition]["arrival_s"]
        values[transition] = {
            "path_delay_s": {"candidate": candidate_delay, "reference": ref["path_delay_s"]},
            "output_slew_s": {"candidate": output["slew_s"], "reference": ref["output_slew_s"]},
            "cell_delay_s": {"candidate": arc["delay_s"], "reference": ref["cell_delay_s"]},
            "input_rc_delay_s": {"candidate": input_rc_delay,
                                 "reference": ref["input_rc_delay_s"]},
            # Port arrival already includes the a->I input wire delay.
            # Subtract it as well as the cell delay; otherwise this metric
            # silently counts the input RC contribution a second time.
            "output_rc_delay_s": {"candidate": output["arrival_s"] - arc["delay_s"] - input_rc_delay,
                                  "reference": ref["output_rc_delay_s"]},
            "arc_extrapolated": arc.get("extrapolated", []),
            "candidate_raw": {"arc_delay_s": arc["delay_s"], "arc_slew_s": arc["output_slew_s"],
                              "port_arrival_s": output["arrival_s"], "port_slew_s": output["slew_s"]},
        }
    metrics = [{"transition": transition, "metric": metric, "candidate": pair["candidate"],
                "reference": pair["reference"]}
               for transition, data in values.items() for metric, pair in data.items()
               if isinstance(pair, dict) and "candidate" in pair]
    result = {"schema": "pijl-silicon-extracted-sta-ngspice-comparison/1",
              "design": "inverter/v2/gf180mcu", "top": reference["top"],
              "candidate": str(candidate or work / "sta.json"),
              "reference": str(work / "reference.json"),
              "tolerance": TOLERANCE, "criterion": "unchanged OQ-017: 10% reference OR 5 ps",
              "metrics": metrics, "details": values,
              "candidate_thresholds": report.get("thresholds"),
              "reference_protocol": {k: reference[k] for k in
                                     ("corner", "temperature_c", "vdd_v", "input_table_slew_s",
                                      "input_physical_slew_s", "slew_derate", "output_load_f",
                                      "ramp_s", "thresholds", "samples", "command", "returncode")},
              "reference_inputs": reference["inputs"]}
    # All 10 metrics are checked; no missing metric is silently dropped.
    errors = _errors({f"{m['transition']}.{m['metric']}": {"candidate": m["candidate"], "reference": m["reference"]}
                      for m in metrics}, **TOLERANCE)
    if len(metrics) != 10:
        errors.append(f"incomplete comparison: {len(metrics)} metrics instead of 10")
    result["errors"] = errors
    result["agree"] = not errors
    result["candidate_valid"] = not report.get("errors")
    result["oracle_valid"] = reference.get("status") == "complete" and reference.get("returncode") == 0
    if not result["candidate_valid"] or not result["oracle_valid"]:
        result["agree"] = False
    result["summary_ps"] = {f"{m['transition']}.{m['metric']}": {
        "candidate": _ps(m["candidate"]), "reference": _ps(m["reference"]),
        "candidate_minus_reference": _ps(m["candidate"] - m["reference"])} for m in metrics}
    return result


def evidence(work: Path, *, pdk_root: Path | None = None) -> dict[str, Any]:
    run_reference(work, pdk_root=pdk_root)
    candidate = run_candidate(work)
    comparison = compare(work)
    comparison["engine_command"] = "PYTHONPATH=src PDK_ROOT=/opt/pdks uv run --no-project --with numpy python oracle/extracted_sta_ngspice.py evidence WORK"
    comparison["candidate_valid"] = not candidate.get("errors")
    (work / "comparison.json").write_text(json.dumps(comparison, indent=2) + "\n")
    return comparison


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "candidate", "compare", "evidence"):
        cmd = sub.add_parser(name)
        cmd.add_argument("work", type=Path)
        cmd.add_argument("--json", type=Path)
        if name == "compare":
            cmd.add_argument("--candidate", type=Path)
        if name in ("run", "evidence"):
            cmd.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            result = run_reference(args.work, pdk_root=args.pdk_root)
        elif args.command == "candidate":
            result = run_candidate(args.work)
        elif args.command == "compare":
            result = compare(args.work, args.candidate)
        else:
            result = evidence(args.work, pdk_root=args.pdk_root)
    except Exception as exc:
        result = {"schema": "pijl-silicon-extracted-ngspice-error/1", "error": str(exc), "agree": False}
        text = json.dumps(result, indent=2) + "\n"
        if args.json:
            args.json.write_text(text)
        else:
            print(text, end="")
        return 2
    text = json.dumps(result, indent=2) + "\n"
    if args.json:
        args.json.write_text(text)
    else:
        print(text, end="")
    return 1 if args.command in ("compare", "evidence") and not result.get("agree") else 0


if __name__ == "__main__":
    raise SystemExit(main())
