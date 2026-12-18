"""Deterministic command line for the evidence-only whole-library DRC sweep."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .core import FAMILIES, build_ledger, context, inventory, run_sweep


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("command", choices=("inventory", "identity", "run", "ledger"))
    result.add_argument("--pdk-root", type=Path, required=True)
    result.add_argument("--output", type=Path)
    result.add_argument("--family", choices=FAMILIES, action="append")
    result.add_argument("--limit", action="append", metavar="FAMILY:N")
    result.add_argument("--jobs", type=int, default=2)
    result.add_argument("--batch-size", type=int, default=8)
    result.add_argument("--no-resume", action="store_true")
    return result


def limits(values: list[str] | None) -> dict[str, int]:
    answer: dict[str, int] = {}
    for value in values or []:
        family, count = value.split(":", 1)
        if family not in FAMILIES or not count.isdigit() or int(count) < 1:
            raise ValueError(f"invalid limit {value!r}")
        if family in answer:
            raise ValueError(f"duplicate limit for {family}")
        answer[family] = int(count)
    return answer


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    families = tuple(args.family or FAMILIES)
    if len(set(families)) != len(families):
        raise ValueError("duplicate family")
    if args.command == "inventory":
        value = {family: {"count": len(cells), "cells": cells}
                 for family, cells in inventory(args.pdk_root).items()}
        value["total"] = sum(row["count"] for row in value.values())
    elif args.command == "identity":
        value = {family: context(args.pdk_root, family) for family in families}
    else:
        if args.output is None:
            raise ValueError("--output is required for run/ledger")
        if args.command == "run":
            value = run_sweep(args.pdk_root, args.output, families=families,
                              jobs=args.jobs, batch_size=args.batch_size,
                              resume=not args.no_resume, limits=limits(args.limit))
        else:
            value = build_ledger(args.pdk_root, args.output, families=families,
                                 limits=limits(args.limit))
    print(json.dumps(value, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
