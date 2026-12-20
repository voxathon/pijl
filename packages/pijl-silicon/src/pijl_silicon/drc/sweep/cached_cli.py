"""Run cached-Magic-only bounded fresh-pijl evidence; never launch Magic."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .cached import build_complete_ledger, compare_chunks


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("command", choices=("run", "finalize"))
    result.add_argument("--pdk-root", type=Path, required=True)
    result.add_argument("--evidence", type=Path, required=True)
    result.add_argument("--main-sha", required=True)
    result.add_argument("--stream", default="current_main",
                        help="isolated current_main or main_<10 hex> evidence stream")
    result.add_argument("--family", choices=("gf180mcu", "sky130", "ihp-sg13g2"))
    result.add_argument("--chunk-size", type=int, default=8)
    result.add_argument("--max-chunks", type=int)
    result.add_argument("--no-resume", action="store_true")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "run":
        if args.family is None:
            raise ValueError("run requires exactly one --family")
        value = compare_chunks(args.pdk_root, args.evidence, args.family, args.main_sha,
                               chunk_size=args.chunk_size, max_chunks=args.max_chunks,
                               resume=not args.no_resume, stream=args.stream)
    else:
        if args.family is not None or args.max_chunks is not None or args.no_resume:
            raise ValueError("finalize accepts no family/chunk execution options")
        value = build_complete_ledger(args.pdk_root, args.evidence, args.main_sha,
                                      stream=args.stream)
    print(json.dumps(value, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
