"""Deterministic CLI/API for generating PDK standard-cell family parts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .cells.lef import read_macros
from .cells.liberty import load
from .cells.model import build_parts


def generate(lib_path: str | Path, lef_path: str | Path) -> list[dict[str, Any]]:
    library, cells = load(lib_path)
    return [part.to_dict() for part in build_parts(library.name, cells, read_macros(lef_path))]


def dumps(parts: list[dict[str, Any]]) -> str:
    return json.dumps(parts, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("liberty", type=Path)
    parser.add_argument("lef", type=Path)
    parser.add_argument("--output", type=Path, help="write stable JSON here (default: stdout)")
    args = parser.parse_args(argv)
    text = dumps(generate(args.liberty, args.lef))
    if args.output:
        args.output.write_text(text, encoding="utf-8", newline="\n")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
