"""Deterministic bounded own-engine/Liberty family-matrix JSON CLI.

This command never invokes or substitutes for an external transistor oracle.
Use repeated ``--family`` options for exact generated family names; omitting
the option retains the original complete-matrix behavior.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .matrix import MATRIX_SCHEMA, run_family_matrix


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk", required=True,
                        choices=("gf180mcu", "sky130", "ihp-sg13g2"))
    parser.add_argument("--mode", required=True,
                        choices=("combinational", "sequential"))
    parser.add_argument("--family", dest="families", action="append",
                        help="exact generated family name; repeat for a bounded batch")
    parser.add_argument("--pdk-root", default=os.environ.get("PDK_ROOT", "/opt/pdks"))
    parser.add_argument("--output", type=Path,
                        help="write canonical report here (otherwise stdout)")
    args = parser.parse_args(argv)
    try:
        report = run_family_matrix(args.pdk, pdk_root=args.pdk_root,
                                   mode=args.mode, families=args.families)
    except (OSError, ValueError, KeyError) as error:
        # Keep an explicit machine-readable input failure instead of emitting a
        # vacuous zero-family report which could be mistaken for coverage.
        report = {"schema": MATRIX_SCHEMA, "pdk": args.pdk, "mode": args.mode,
                  "ok": False, "errors": [{"kind": "input-error", "message": str(error)}]}
    text = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False,
                      allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)
    return 0 if "families" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
