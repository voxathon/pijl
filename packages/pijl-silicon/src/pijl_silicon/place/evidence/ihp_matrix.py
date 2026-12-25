"""Execute one formerly-unrun IHP default-schedule placement matrix row.

Each invocation performs two independent public ``place()`` calls and records
legality, metrics and complete JSON/DEF repeat-byte evidence.  This is an
execution-evidence utility, not a stage, parity, score or sign-off gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex

from ...pdk import load
from .. import congestion, hpwl, place, validity

PDK = "ihp-sg13g2"
DESIGNS = ("ripple_adder_32", "mux_tree", "decoder", "alu", "register_file")
SEEDS = (0, 1, 2)
BASE_COMMIT = "778c4bd3b45f13911f2245d65b0ef21f703effc5"


def _root() -> Path:
    # place/evidence/ihp_matrix.py -> pijl_silicon -> src -> package root
    return Path(__file__).resolve().parents[4]


def command(design: str, seed: int, output: Path, base: str) -> str:
    """Return the exact standalone command for one matrix row."""
    return "PDK_ROOT=/opt/pdks PYTHONPATH=packages/pijl-silicon/src " + shlex.join([
        "uv", "run", "--no-project", "--with", "numpy", "python", "-m",
        "pijl_silicon.place.evidence.ihp_matrix", "--base", base,
        "--design", design, "--seed", str(seed), "--output", str(output)])


def _observation(design: str, seed: int):
    source = _root() / "designs" / design / "v1" / "generic.json"
    netlist = json.loads(source.read_text(encoding="utf-8"))
    result = place(load(PDK), netlist, seed=seed)
    rendered_json = result.dumps_json()
    rendered_def = result.dumps_def()
    history = result.history
    initial, final = history[0], history[-1]
    return {
        "source": source.relative_to(_root()).as_posix(),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "cells": len(result.cells),
        "rows": len(result.rows),
        "die_area": list(result.die_area),
        "validity": validity(result),
        "recomputed": {"hpwl_2x_dbu": hpwl(result), **congestion(result)},
        "initial": {"hpwl_2x_dbu": initial["hpwl_2x_dbu"],
                    "estimated_max": initial["estimated_max"],
                    "estimated_mean": initial["estimated_mean"]},
        "final": {"hpwl_2x_dbu": final["hpwl_2x_dbu"],
                  "estimated_max": final["estimated_max"],
                  "estimated_mean": final["estimated_mean"]},
        "json_sha256": hashlib.sha256(rendered_json.encode("utf-8")).hexdigest(),
        "def_sha256": hashlib.sha256(rendered_def.encode("utf-8")).hexdigest(),
        "json_bytes": len(rendered_json.encode("utf-8")),
        "def_bytes": len(rendered_def.encode("utf-8")),
        "_json": rendered_json,
        "_def": rendered_def,
    }


def run_row(design: str, seed: int, output: Path, base: str) -> dict:
    """Run one row twice; never convert an exception or invalid result to PASS."""
    row = {"format": "pijl-silicon-ihp-placement-row", "version": 1,
           "base_commit": base, "pdk": PDK, "design": design, "seed": seed,
           "iterations": "default", "command": command(design, seed, output, base)}
    try:
        first = _observation(design, seed)
        again = _observation(design, seed)
        deterministic = {
            "json_byte_equal": first["_json"] == again["_json"],
            "def_byte_equal": first["_def"] == again["_def"],
        }
        for item in (first, again):
            del item["_json"], item["_def"]
        row.update(first=first, second=again, deterministic=deterministic)
        row["pass"] = (all(deterministic.values())
                       and first["validity"]["valid"] and again["validity"]["valid"]
                       and first["recomputed"]["hpwl_2x_dbu"] == first["final"]["hpwl_2x_dbu"]
                       and again["recomputed"]["hpwl_2x_dbu"] == again["final"]["hpwl_2x_dbu"])
    except Exception as exc:  # retain the exact failing row and exception
        row.update(**{"pass": False, "error": f"{type(exc).__name__}: {exc}"})
    return row


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True,
                        help="Exact 40-character source commit used for this execution")
    parser.add_argument("--design", required=True, choices=DESIGNS)
    parser.add_argument("--seed", required=True, type=int, choices=SEEDS)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[0-9a-f]{40}", args.base):
        parser.error("--base must be an exact lowercase 40-character commit")
    row = run_row(args.design, args.seed, args.output, args.base)
    rendered = json.dumps(row, indent=2, sort_keys=True) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="", flush=True)
    return 0 if row["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
