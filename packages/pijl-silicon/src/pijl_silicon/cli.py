"""JSON command-line adapter for the silicon engine."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .cellgen import dumps as dump_parts, generate
from .pdk import available, load
from .score import DEFAULT_MANIFEST, null_score, score_grid


def _emit(text: str, output: Path | None = None) -> None:
    if output is None:
        print(text, end="" if text.endswith("\n") else "\n")
    else:
        output.write_text(text if text.endswith("\n") else text + "\n",
                          encoding="utf-8", newline="\n")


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

    grid = sub.add_parser(
        "score-grid", help="emit the checked-in design-manifest x PDK null grid",
    )
    grid.add_argument("manifest", nargs="?", type=Path, default=DEFAULT_MANIFEST)
    grid.add_argument("--seed", type=int, default=0)
    grid.add_argument("--output", type=Path, help="write JSON here instead of stdout")

    cells = sub.add_parser(
        "cells", aliases=["cellgen"],
        help="generate deterministic standard-cell family parts as JSON",
    )
    cells.add_argument("--pdk", required=True, choices=available())
    cells.add_argument("--output", type=Path, help="write JSON here instead of stdout")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "score-grid":
        try:
            result = score_grid(args.manifest, available(), seed=args.seed)
        except (OSError, ValueError, KeyError) as exc:
            print(f"pijl silicon: score-grid: {exc}", file=sys.stderr)
            return 1
        _emit(json.dumps(result, indent=2), args.output)
        return 0
    try:
        pdk = load(args.pdk)
        pdk.require()
    except (OSError, ValueError) as exc:
        print(f"pijl silicon: {exc}", file=sys.stderr)
        return 2
    if args.command == "score":
        _emit(json.dumps(null_score(args.design, pdk.name, args.seed), indent=2))
        return 0
    if args.command in ("cells", "cellgen"):
        try:
            _emit(dump_parts(generate(pdk.cell_lib_path, pdk.cell_lef_path)), args.output)
        except (OSError, ValueError) as exc:
            print(f"pijl silicon: cells: {exc}", file=sys.stderr)
            return 1
        return 0
    print(f"pijl silicon: {args.command} is not implemented yet", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
