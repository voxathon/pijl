#!/usr/bin/env python3
"""Resumable all-structure Magic/pijl-silicon location+rule comparison.

Every requested structure has its own report in an explicitly supplied /tmp
output directory.  Completed reports are reused only with their source code
SHA, PDK GDS SHA and schema unchanged.  Failures remain visible and are not
removed from the summary.  No report in this directory is a frozen fixture.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

from environment import FAMILIES
from compare_cell_drc import cells, compare, deck_for, library_path, source_reason_ids

SCHEMA = "pijl-silicon-cell-drc-matrix/1"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def source_sha() -> str:
    h = hashlib.sha256()
    package = Path(__file__).resolve().parents[1] / "src/pijl_silicon"
    for path in sorted(package.rglob("*.py")):
        h.update(str(path.relative_to(package)).encode())
        h.update(path.read_bytes())
    for name in ("compare_cell_drc.py", "cell_drc_matrix.py"):
        h.update((Path(__file__).parent / name).read_bytes())
    return h.hexdigest()


def identity(root: Path, family: str) -> dict[str, Any]:
    return {"schema": SCHEMA, "family": family, "gds": str(library_path(root, family)),
            "gds_sha256": sha256(library_path(root, family)), "source_sha256": source_sha(),
            "pdk_root": str(root)}


def run_cell(root: Path, family: str, cell: str, output: Path) -> dict[str, Any]:
    report = compare(root, family, [cell])
    report["matrix_identity"] = identity(root, family)
    cell_data = report["cells"][0]
    compact = {"schema": SCHEMA, "family": family, "cell": cell,
               "identity": report["matrix_identity"], "passed": report["passed"],
               "magic_valid": cell_data["magic"]["valid"],
               "ours_valid": cell_data["ours"]["valid"],
               "agreement": cell_data["agreement"],
               "count_agreement": cell_data["count_agreement"],
               "magic_reason_counts": cell_data["magic_reason_counts"],
               "ours_rule_counts": cell_data["ours_rule_counts"],
               "magic_only_locations": cell_data["magic_only_locations"],
               "ours_only_locations": cell_data["ours_only_locations"],
               "magic": cell_data["magic"], "ours": cell_data["ours"]}
    destination = output / (cell + ".json")
    temporary = output / (cell + ".json.tmp")
    temporary.write_text(json.dumps(compact, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(destination)
    return compact


def summarize(root: Path, family: str, selected: list[str], output: Path) -> dict[str, Any]:
    deck = deck_for(family)
    current = identity(root, family)
    reports = []
    stale = []
    for cell in selected:
        path = output / (cell + ".json")
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
            if row.get("identity") != current or row.get("cell") != cell:
                stale.append(cell)
                continue
            reports.append(row)
        except (OSError, ValueError):
            stale.append(cell)
    source_ids = source_reason_ids(deck)
    magic_rules = sorted({rid for row in reports for rid in row["magic_reason_counts"]})
    our_rules = sorted({rid for row in reports for rid in row["ours_rule_counts"]})
    return {"schema": SCHEMA, **current,
            "scope": "selected GDS structures; reports are generated /tmp evidence, not fixtures",
            "requested_cells": len(selected), "reported_cells": len(reports),
            "stale_or_missing": stale, "translated_statements": len(deck.rules),
            "translated_source_rules": source_ids,
            "counts": {
                "passed": sum(row["passed"] for row in reports),
                "location_agreement": sum(row["agreement"] is True for row in reports),
                "count_only_agreement": sum(row["count_agreement"] is True for row in reports),
                "agreement_disagree": sum(row["agreement"] is False for row in reports),
                "agreement_unknown": sum(row["agreement"] is None for row in reports),
                "magic_invalid": sum(not row["magic_valid"] for row in reports),
                "ours_invalid": sum(not row["ours_valid"] for row in reports),
            },
            "magic_observed_source_rules": magic_rules,
            "ours_observed_source_rules": our_rules,
            "source_rules_without_magic_clean_cell_violation": sorted(set(source_ids) - set(magic_rules)),
            "source_rules_without_ours_clean_cell_violation": sorted(set(source_ids) - set(our_rules)),
            "coverage_note": "Clean-cell non-violation is not per-rule negative-control coverage; see broken_rule_matrix.py.",
            "cells": [{key: row[key] for key in (
                "cell", "passed", "agreement", "count_agreement", "magic_valid", "ours_valid",
                "magic_reason_counts", "ours_rule_counts")} for row in reports]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("family", choices=FAMILIES)
    ap.add_argument("cells", nargs="*")
    ap.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--summarize-only", action="store_true")
    args = ap.parse_args(argv)
    root = args.pdk_root.resolve()
    selected = args.cells or cells(root, args.family)
    if args.limit is not None:
        selected = selected[:args.limit]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if not args.summarize_only:
        if args.jobs < 1 or args.jobs > 16:
            ap.error("--jobs must be 1..16")
        if args.jobs == 1:
            for index, cell in enumerate(selected, 1):
                run_cell(root, args.family, cell, args.output_dir)
                print(f"CELL {index}/{len(selected)} {cell}", flush=True)
        else:
            command = [sys.executable, str(Path(__file__).with_name("cell_drc_matrix.py")),
                       args.family, "--pdk-root", str(root), "--output-dir", str(args.output_dir)]
            with subprocess.Popen(command + ["--limit", "0"], stdout=subprocess.DEVNULL):
                pass
            # Use independent Python processes so Magic and geometry failures
            # are isolated. Each child owns disjoint cell filenames.
            from concurrent.futures import ThreadPoolExecutor
            def child(cell: str) -> str:
                result = subprocess.run(command + [cell], text=True, capture_output=True,
                                        env={**os.environ, "PYTHONPATH": os.environ.get("PYTHONPATH", "")},
                                        timeout=600, check=False)
                if result.returncode != 0:
                    # A real disagreement still has exit zero; invalid runs
                    # return one but their report is valid evidence.
                    if not (args.output_dir / (cell + ".json")).is_file():
                        raise RuntimeError(f"{cell}: no report; {result.stdout[-1000:]} {result.stderr[-1000:]}")
                return cell
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                for index, cell in enumerate(pool.map(child, selected), 1):
                    print(f"CELL {index}/{len(selected)} {cell}", flush=True)
    report = summarize(root, args.family, selected, args.output_dir)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    (args.output_dir / "summary.json").write_text(text, encoding="utf-8")
    print(json.dumps({"family": args.family, **report["counts"],
                      "requested": report["requested_cells"], "reported": report["reported_cells"],
                      "stale_or_missing": len(report["stale_or_missing"]),
                      "summary": str(args.output_dir / "summary.json"),
                      "summary_sha256": hashlib.sha256(text.encode()).hexdigest()}, sort_keys=True))
    return 0 if report["reported_cells"] == len(selected) and all(row["passed"] for row in
             (json.loads((args.output_dir / (cell + ".json")).read_text()) for cell in selected)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
