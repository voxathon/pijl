"""Deterministic, bounded seed-23 placement evidence over the active ladder.

This module deliberately calls the public placement API and computes validity,
HPWL and estimated congestion from each returned checkpoint.  It is a reporting
helper, not a second placement implementation or an acceptance gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import time
from typing import Iterable

from ...pdk import load
from .. import congestion, hpwl, place, validity
from .. import engine as placement_engine

SEED = 23
ITERATIONS = 200
PDKS = ("gf180mcu", "sky130", "ihp-sg13g2")
FORMAT = "pijl-silicon-placement-evidence"
VERSION = 1


def _root() -> Path:
    # place/evidence/matrix.py -> pijl_silicon -> src -> package root
    return Path(__file__).resolve().parents[4]


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _newest_design(root: Path, name: str, pdk: str) -> Path:
    versions = sorted((root / name).glob(f"v*/{pdk}.json"),
                      key=lambda path: int(path.parent.name[1:]))
    if not versions:
        versions = sorted((root / name).glob("v*/generic.json"),
                          key=lambda path: int(path.parent.name[1:]))
    if not versions:
        raise FileNotFoundError(f"no placement input for {name}/{pdk}")
    return versions[-1]


def cases(root: Path | None = None) -> list[dict]:
    """The active manifest's newest available input for each PDK, in order."""
    root = _root() if root is None else root
    manifest = _read_json(root / "designs/manifest.json")
    result = []
    for design in manifest["designs"]:
        if design.get("status") != "active" or design["name"] == "rv32e":
            continue
        for pdk in PDKS:
            source = _newest_design(root / "designs", design["name"], pdk)
            result.append({"design": design["name"], "pdk": pdk,
                           "source": source.relative_to(root).as_posix(),
                           "sha256": hashlib.sha256(source.read_bytes()).hexdigest()})
    return result


def _checkpoint(entry: dict, elapsed_s: float) -> dict:
    """Select, rather than reinterpret, exact public history values."""
    return {"iteration": entry["iteration"],
            "elapsed_s": elapsed_s,
            "hpwl_2x_dbu": entry["hpwl_2x_dbu"],
            "congestion": {"estimated_max": entry["estimated_max"],
                           "estimated_mean": entry["estimated_mean"],
                           "method": entry["method"],
                           "fixed_point_scale": entry["fixed_point_scale"]},
            "final_legalized": bool(entry.get("final_legalized", False))}


def run_case(case: dict, root: Path | None = None, *, iterations: int = ITERATIONS) -> dict:
    root = _root() if root is None else root
    design = _read_json(root / case["source"])
    started = time.perf_counter()
    checkpoint_times = []
    original_history_entry = placement_engine._history_entry

    def timed_history_entry(iteration, placed, value):
        entry = original_history_entry(iteration, placed, value)
        checkpoint_times.append(time.perf_counter() - started)
        return entry

    # Observe the existing history boundary without putting nondeterministic
    # timestamps in Placement JSON/DEF. The matrix runner is serial.
    placement_engine._history_entry = timed_history_entry
    try:
        result = place(load(case["pdk"]), design, seed=SEED, iterations=iterations)
    finally:
        placement_engine._history_entry = original_history_entry
    placement_elapsed = time.perf_counter() - started
    report = validity(result)
    if len(checkpoint_times) != len(result.history):
        # A one-cell placement bypasses optimize(); its only point is initial.
        if len(result.history) == 1 and not checkpoint_times:
            checkpoint_times = [placement_elapsed]
        else:
            raise RuntimeError("checkpoint observer did not match placement history")
    checkpoints = [_checkpoint(entry, elapsed)
                   for entry, elapsed in zip(result.history, checkpoint_times)]
    initial, final = checkpoints[0], checkpoints[-1]
    return {**case, "seed": SEED, "iterations": iterations, "cells": len(result.cells),
            "runtime_s": {"placement": placement_elapsed},
            "validity": report, "checkpoints": checkpoints,
            "initial_final": {"hpwl_decreased": final["hpwl_2x_dbu"] < initial["hpwl_2x_dbu"],
                              "estimated_max_decreased":
                                  final["congestion"]["estimated_max"] < initial["congestion"]["estimated_max"],
                              "estimated_mean_decreased":
                                  final["congestion"]["estimated_mean"] < initial["congestion"]["estimated_mean"]},
            "recomputed_final": {"hpwl_2x_dbu": hpwl(result), **congestion(result)}}


def summarize(rows: Iterable[dict]) -> dict:
    rows = list(rows)
    completed = [row for row in rows if "error" not in row]
    improved = [row for row in completed if all(row["initial_final"].values())]
    unchanged = [row for row in completed if row not in improved]
    return {"cases": len(rows), "completed": len(completed), "errors": len(rows) - len(completed),
            "valid": sum(row["validity"]["valid"] for row in completed),
            "hpwl_decreased": sum(row["initial_final"]["hpwl_decreased"] for row in completed),
            "estimated_max_decreased": sum(row["initial_final"]["estimated_max_decreased"] for row in completed),
            "estimated_mean_decreased": sum(row["initial_final"]["estimated_mean_decreased"] for row in completed),
            "all_metrics_decreased": len(improved),
            "unchanged_or_regressed": [f'{row["design"]}/{row["pdk"]}' for row in unchanged],
            "failed_cases": [f'{row["design"]}/{row["pdk"]}' for row in rows
                             if "error" in row or not row["validity"]["valid"]
                             or not all(row["initial_final"].values())]}


def report(selected: list[dict], *, base: str, command: str,
           complete: bool, started_utc: str) -> dict:
    return {"format": FORMAT, "version": VERSION, "base_commit": base,
            "command": command, "seed": SEED, "iterations": ITERATIONS,
            "started_utc": started_utc, "complete": complete,
            "environment": {"python": platform.python_version()},
            "timing_note": "Checkpoint elapsed_s values are observed when the optimizer emits history; runtime is host-dependent and excluded from deterministic placement outputs.",
            "summary": summarize(selected), "cases": selected}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base", required=True, help="Exact source commit used for the run")
    parser.add_argument("--design", action="append", help="Optional exact design name; repeatable")
    parser.add_argument("--pdk", action="append", choices=PDKS, help="Optional PDK; repeatable")
    parser.add_argument("--iterations", type=int, default=ITERATIONS)
    args = parser.parse_args(argv)
    if args.iterations != ITERATIONS:
        parser.error(f"this evidence protocol fixes --iterations {ITERATIONS}")
    from datetime import datetime, timezone
    selected = [case for case in cases()
                if (not args.design or case["design"] in args.design)
                and (not args.pdk or case["pdk"] in args.pdk)]
    command = "PYTHONPATH=packages/pijl-silicon/src:src PDK_ROOT=/opt/pdks python -m pijl_silicon.place.evidence.matrix --output " + str(args.output) + " --base " + args.base
    rows = []
    failures = []
    for case in selected:
        try:
            row = run_case(case)
        except Exception as exc:  # preserve exact failing coordinates for a bounded sweep
            row = {**case, "seed": SEED, "iterations": ITERATIONS,
                   "error": f"{type(exc).__name__}: {exc}"}
            failures.append(row)
        rows.append(row)
        print(f'{case["design"]}/{case["pdk"]}: ' +
              (f'error={row["error"]}' if "error" in row else
               f'valid={row["validity"]["valid"]} metrics={row["initial_final"]} '
               f'runtime={row["runtime_s"]["placement"]:.3f}s'), flush=True)
    result = report(rows, base=args.base, command=command,
                    complete=len(rows) == len(cases()) and not failures,
                    started_utc=datetime.now(timezone.utc).isoformat())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
