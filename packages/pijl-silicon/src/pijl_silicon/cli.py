"""JSON command-line adapter for the silicon engine."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .cellgen import dumps as dump_parts, generate
from .pdk import available, load
from .score import null_score


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pijl silicon")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("drc", "place", "route", "extract", "render", "score"):
        command = sub.add_parser(name)
        command.add_argument("design")
        command.add_argument("--pdk", required=True, choices=available())
        command.add_argument("--seed", type=int, default=0)
        if name == "drc":
            command.add_argument("--json", action="store_true")
        if name == "render":
            command.add_argument("--svg", required=True)

    cells = sub.add_parser(
        "cells", aliases=["cellgen"],
        help="generate deterministic standard-cell family parts as JSON",
    )
    cells.add_argument("--pdk", required=True, choices=available())
    cells.add_argument("--output", type=Path, help="write JSON here instead of stdout")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        pdk = load(args.pdk)
        pdk.require()
    except (OSError, ValueError) as exc:
        print(f"pijl silicon: {exc}", file=sys.stderr)
        return 2
    if args.command == "score":
        print(json.dumps(null_score(args.design, pdk.name, args.seed), indent=2))
        return 0
    if args.command in ("cells", "cellgen"):
        try:
            text = dump_parts(generate(pdk.cell_lib_path, pdk.cell_lef_path))
            if args.output is None:
                print(text, end="")
            else:
                args.output.write_text(text, encoding="utf-8", newline="\n")
        except (OSError, ValueError) as exc:
            print(f"pijl silicon: cells: {exc}", file=sys.stderr)
            return 1
        return 0
    print(f"pijl silicon: {args.command} is not implemented yet", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
