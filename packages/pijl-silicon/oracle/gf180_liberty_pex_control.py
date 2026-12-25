#!/usr/bin/env python3
"""Bounded GF180 NAND2 shipped-LVS versus preserved Magic-PEX view control.

This runs real ngspice at the unchanged 50 ps full-ramp stimulus (20 ps
physical 30--70 slew) and 1 fF load.  It is diagnostic only: no Liberty table,
threshold, tolerance, historical evidence, PDK input, or product code changes.
An incomplete/non-monotonic PEX crossing is reported, never treated as a pass.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
PEX_SOURCE = (PACKAGE / "evidence/route/GF180_EXACT_GDS_DISPOSITION_EVIDENCE/"
              "run2/nand2/evidence/work/top_magic_extract.spice")


def _base_module():
    spec = importlib.util.spec_from_file_location(
        "gf180_liberty_characterization_base", HERE / "gf180_liberty_characterization.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load base GF180 characterization probe")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _subckt(text: str, cell: str) -> str:
    match = re.search(rf"(?ims)^\.subckt\s+{re.escape(cell)}\s.*?^\.ends(?:\s+\S+)?\s*$", text)
    if match is None:
        raise ValueError(f"missing complete subckt {cell}")
    return match.group(0)


def _deck(base, work: Path, variant: Path, source: Path, port_order: str) -> dict:
    timing = {"rise_s": [100e-12, 150e-12], "fall_s": [1000e-12, 1050e-12]}
    lines = [
        "* Bounded preserved-PEX-view diagnostic; no fitting.",
        ".temp 25",
        f".include {variant / 'libs.tech/ngspice/design.ngspice'}",
        f".lib {variant / 'libs.tech/ngspice/sm141064.ngspice'} typical",
        f".include {source}",
        "Vvdd vdd 0 1.8", "Vvnw vnw 0 1.8", "Vvpw vpw 0 0", "Vvss vss 0 0",
        "Va2 a2 0 1.8",
        "Va1 a1 0 PWL(0 0 100p 0 150p 1.8 1000p 1.8 1050p 0 2n 0)",
        f"Xdut {port_order} {base.CELL}", "Cload zn 0 1e-15",
        ".control", "set wr_singlescale", "set wr_vecnames",
        "tran 0.05p 1.4n 0 0.05p", f"wrdata {work / 'wave.csv'} v(a1) v(zn)",
        ".endc", ".end", ""]
    (work / "deck.cir").write_text("\n".join(lines))
    return timing


def _rows(path: Path) -> list[tuple[float, float, float]]:
    rows = []
    for line in path.read_text().splitlines():
        try:
            values = tuple(float(value) for value in line.split())
        except ValueError:
            continue
        if len(values) == 3 and all(math.isfinite(value) for value in values):
            rows.append(values)
    if len(rows) < 100:
        raise ValueError("waveform too short")
    return rows


def _window_summary(rows, start, stop):
    selected = [row for row in rows if start <= row[0] <= stop]
    if not selected:
        raise ValueError("empty waveform window")
    voltages = [row[2] for row in selected]
    return {"minimum_v": min(voltages), "maximum_v": max(voltages),
            "last_v": voltages[-1], "samples": len(selected)}


def _run_pex(base, work, variant, source, executable):
    work.mkdir(parents=True, exist_ok=True)
    # The preserved Magic leaf declares VDD VSS ZN A1 A2 VNW VPW, which is
    # intentionally not the shipped SPICE leaf's A1 A2 ZN VDD VNW VPW VSS.
    timing = _deck(base, work, variant, source, "vdd vss zn a1 a2 vnw vpw")
    command = [executable, "-b", "-o", str(work / "ngspice.log"), str(work / "deck.cir")]
    run = subprocess.run(command, cwd=variant / "libs.tech/ngspice", text=True,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
    (work / "stdout.txt").write_text(run.stdout)
    result = {"command": command, "returncode": run.returncode, "timing": timing,
              "deck_sha256": base.sha(work / "deck.cir")}
    log = work / "ngspice.log"
    result["log_sha256"] = base.sha(log) if log.is_file() else None
    if run.returncode != 0 or not (work / "wave.csv").is_file():
        result["status"] = "incomplete"
        result["log_tail"] = log.read_text()[-3000:] if log.is_file() else ""
        return result
    rows = _rows(work / "wave.csv")
    result["status"] = "simulation_complete"
    result["output_windows"] = {
        edge: _window_summary(rows, start, start + 300e-12)
        for edge, start in (("rise", 100e-12), ("fall", 1000e-12))}
    try:
        result["measurements"] = base.read_wave(work / "wave.csv", timing)
        result["crossing_status"] = "complete"
    except (ValueError, IndexError) as error:
        result["crossing_status"] = "incomplete"
        result["crossing_diagnostic"] = str(error)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk-root", type=Path, default=Path("/opt/pdks"))
    parser.add_argument("--ngspice", default="ngspice")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    if not PEX_SOURCE.is_file():
        raise FileNotFoundError(f"preserved PEX input is missing: {PEX_SOURCE}")
    base = _base_module()
    variant, liberty, spice = base.root_paths(args.pdk_root)
    _subckt(spice.read_text(), base.CELL)
    _subckt(PEX_SOURCE.read_text(), base.CELL)
    shipped = base.run_case(args.work / "shipped", variant, spice, 50e-12, args.ngspice)
    pex = _run_pex(base, args.work / "preserved_magic_pex", variant, PEX_SOURCE, args.ngspice)
    report = {
        "schema": "pijl-silicon-gf180-liberty-pex-control/1",
        "scope": "diagnostic only; not an acceptance comparison or fitted oracle",
        "cell": base.CELL, "arc": "A1->ZN; A2=VDD",
        "stimulus": {"full_ramp_s": 50e-12, "physical_30_70_s": 20e-12,
                     "output_load_f": 1e-15},
        "source": {"variant": str(variant), "liberty_sha256": base.sha(liberty),
                   "shipped_spice_sha256": base.sha(spice),
                   "preserved_pex_path": str(PEX_SOURCE.relative_to(PACKAGE)),
                   "preserved_pex_sha256": base.sha(PEX_SOURCE)},
        "shipped": shipped, "preserved_magic_pex": pex,
        "disposition": (
            "The preserved junction-bearing Magic-PEX leaf is a distinct installed-layout view. "
            "Its ideal-load waveform is recorded without fitting or replacing the shipped-cell "
            "control. Incomplete threshold crossings remain diagnostic RED/incomplete, not a "
            "Liberty agreement claim. Characterization-generator semantics remain unproven."),
    }
    args.json.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    # Zero means both real simulator executions produced evidence.  It does not
    # mean timing agreement; crossing_status and shipped.status remain explicit.
    complete = (shipped.get("status") == "pass" and
                pex.get("status") == "simulation_complete")
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
