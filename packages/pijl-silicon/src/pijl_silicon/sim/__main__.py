"""Run candidate transistor vectors: ``python -m pijl_silicon.sim --help``."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .vectors import VECTOR_SCHEMA, candidate_vectors, read_events
from .netlist import NetlistError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cell")
    parser.add_argument("--pdk", required=True)
    parser.add_argument("--events", required=True, help="JSON event file, or - for stdin")
    parser.add_argument("--pdk-root", default=os.environ.get("PDK_ROOT", "/opt/pdks"))
    parser.add_argument("--max-iterations", type=int, default=200)
    args = parser.parse_args(argv)
    try:
        report = candidate_vectors(args.pdk, args.cell, read_events(args.events),
                                   pdk_root=args.pdk_root, max_iterations=args.max_iterations)
    except (OSError, ValueError, NetlistError, json.JSONDecodeError) as error:
        report = {"schema": VECTOR_SCHEMA, "ok": False,
                  "diagnostics": {"code": "input-error", "errors": [str(error)]}}
    json.dump(report, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
