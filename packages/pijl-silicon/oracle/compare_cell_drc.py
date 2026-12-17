#!/usr/bin/env python3
"""Execute Magic and pijl-silicon DRC for one or more real library cells.

The JSON report retains every Magic reason and our rule violation by cell. It
never reduces a comparison to a total count or silently treats a selector
resolution error as agreement. This is an independent oracle runner, not a
fixture or a stage sign-off. Requires PYTHONPATH=packages/pijl-silicon/src.
"""
from __future__ import annotations
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any
from environment import FAMILIES, INSTALLED, variant_root


def deck_for(family: str):
    if family == "gf180mcu":
        from pijl_silicon.drc.gf180mcu import deck
    elif family == "sky130":
        from pijl_silicon.drc.sky130 import deck
    else:
        from pijl_silicon.drc.ihp_sg13g2 import deck
    return deck()


def library_path(root: Path, family: str) -> Path:
    item = INSTALLED[family]
    return variant_root(root, family) / "libs.ref" / item["library"] / "gds" / (item["library"] + ".gds")


def cells(root: Path, family: str) -> list[str]:
    from pijl_silicon.io.gds import read
    return sorted(s.name for s in read(library_path(root, family)).structures)


def magic(root: Path, family: str, cell: str, work: Path) -> dict[str, Any]:
    variant = INSTALLED[family]["variant"]
    version_root = variant_root(root, family)
    rc = version_root / "libs.tech/magic" / (variant + ".magicrc")
    script = (
        'puts "ORACLE_TECH [tech name]"\n'
        f'gds read {{{library_path(root, family)}}}\n'
        f'load {{{cell}}}\n'
        'puts "ORACLE_CELL [cellname list self]"\n'
        'select top cell\n'
        'drc style drc(full)\n'
        'drc check\n'
        'drc catchup\n'
        'puts "ORACLE_COUNT [drc list count total]"\n'
        'puts "ORACLE_BEGIN"\n'
        'foreach item [drc listall why] {puts "ORACLE_REASON=$item"}\n'
        'puts "ORACLE_END"\n'
        'quit -noprompt\n'
    )
    env = os.environ.copy()
    env["PDK_ROOT"] = str(version_root.parent)
    run = subprocess.run(["magic", "-dnull", "-noconsole", "-rcfile", str(rc)],
                         input=script, cwd=work, env=env, text=True,
                         capture_output=True, timeout=300, check=False)
    output = run.stdout + run.stderr
    reasons = [line[len("ORACLE_REASON="):] for line in output.splitlines()
               if line.startswith("ORACLE_REASON=") and not line.startswith("ORACLE_REASON={")]
    tech = next((line.split(" ", 1)[1] for line in output.splitlines()
                 if line.startswith("ORACLE_TECH ")), None)
    loaded = next((line.split(" ", 1)[1] for line in output.splitlines()
                   if line.startswith("ORACLE_CELL ")), None)
    valid = (run.returncode == 0 and tech == variant and loaded == cell
             and output.count("ORACLE_BEGIN") == 1 and output.count("ORACLE_END") == 1)
    return {"valid": valid, "returncode": run.returncode, "tech": tech,
            "loaded_cell": loaded, "reasons": reasons,
            "reason_ids": sorted(x for x in (reason_id(r) for r in reasons) if x),
            "output_tail": output[-12000:] if not valid else None}


def reason_id(message: str) -> str | None:
    match = re.search(r"\(([^()]*)\)\s*$", message)
    return match.group(1) if match else None


def ours(root: Path, family: str, cell: str, deck: Any) -> dict[str, Any]:
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons
    from pijl_silicon.drc.engine import check
    pdk = load(family, root=root)
    # Ciel symlinks resolve to the actual installed variant; no PDK modification.
    try:
        geometry = gds_polygons(pdk, library_path(root, family), deck, top=cell)
        result = check(deck, geometry.polygons)
        by_rule = Counter(v["rule"] for v in result["violations"])
        return {"valid": True, "violations": result["violations"],
                "by_rule": dict(sorted(by_rule.items())),
                # Execution coverage is independent of whether a violation
                # happened to be emitted.  Empty geometry/rule totals alone
                # are not evidence that every translated rule was executed.
                "executed_rules": [m["rule"] for m in result["metrics"]
                                   if "kind" in m and "unsupported" not in m],
                "unsupported_rules": [m for m in result["metrics"]
                                      if "unsupported" in m],
                "geometry": geometry.as_dict()}
    except Exception as exc:
        return {"valid": False, "error_type": type(exc).__name__, "error": str(exc)}


def source_reason_ids(deck: Any) -> list[str]:
    """Map translated statements to their source Magic reason identifiers.

    ``#N`` is only the translator's duplicate-statement suffix, not part of
    the Magic reason ID.  Composite Magic messages have their own ID and are
    not split or guessed into vendor rule names.
    """
    ids = {reason_id(rule.message) for rule in deck.rules}
    if None in ids:
        raise ValueError("translated rule lacks a parseable Magic reason ID")
    return sorted(x for x in ids if x is not None)


def agreement(deck: Any, magic_result: dict[str, Any],
              ours_result: dict[str, Any]) -> tuple[bool | None, str]:
    """Return per-reason agreement only after complete execution is proven."""
    if not magic_result.get("valid") or not ours_result.get("valid"):
        return None, "Both programs must complete validly before agreement."
    executed = ours_result.get("executed_rules")
    expected = [rule.name for rule in deck.rules]
    if executed is None or Counter(executed) != Counter(expected):
        return None, "Full translated-deck execution evidence is missing."
    if ours_result.get("unsupported_rules"):
        return None, "Unsupported translated rules prevent agreement."
    # An unknown Magic message cannot be silently dropped from comparison.
    if len(magic_result.get("reason_ids", [])) != len(magic_result.get("reasons", [])):
        return None, "An unidentifiable Magic reason prevents agreement."
    source_ids = source_reason_ids(deck)
    magic_counts = Counter(magic_result["reason_ids"])
    untranslated = sorted(set(magic_counts) - set(source_ids))
    if untranslated:
        return False, ("Magic reported reasons outside the translated deck: "
                       + ", ".join(untranslated)
                       + "; zero translated violations cannot prove agreement.")
    our_counts = Counter()
    for statement, count in ours_result.get("by_rule", {}).items():
        rule = next((r for r in deck.rules if r.name == statement), None)
        if rule is None:
            return None, "A result references a rule outside the executed deck."
        our_counts[reason_id(rule.message)] += count
    same = all(magic_counts[rid] == our_counts[rid] for rid in source_ids)
    note = ("Complete deck executed; per-source-reason counts agree "
            "(including empty counts)." if same else
            "Complete deck executed; per-source-reason counts disagree.")
    return same, note


def compare(root: Path, family: str, selected: list[str]) -> dict[str, Any]:
    deck = deck_for(family)
    report = {"schema": "pijl-silicon-cell-drc-agreement/1", "family": family,
              "pdk_root": str(root), "gds": str(library_path(root, family)),
              "translated_rules": len(deck.rules), "cells": [], "passed": False}
    with tempfile.TemporaryDirectory(prefix="pijl-cell-drc-") as directory:
        work = Path(directory)
        for cell in selected:
            magic_result = magic(root, family, cell, work)
            ours_result = ours(root, family, cell, deck)
            cell_agreement, comparison_note = agreement(deck, magic_result, ours_result)
            magic_counts = Counter(magic_result["reason_ids"])
            our_counts = Counter(ours_result.get("by_rule", {}))
            report["cells"].append({"cell": cell, "magic": magic_result,
                                    "ours": ours_result,
                                    "magic_reason_counts": dict(sorted(magic_counts.items())),
                                    "ours_rule_counts": dict(sorted(our_counts.items())),
                                    "agreement": cell_agreement,
                                    "comparison_note": comparison_note})
    report["counts"] = {"cells": len(selected),
                        "magic_valid": sum(c["magic"]["valid"] for c in report["cells"]),
                        "ours_valid": sum(c["ours"]["valid"] for c in report["cells"]),
                        "ours_errors": sum(not c["ours"]["valid"] for c in report["cells"])}
    report["passed"] = bool(report["cells"]) and all(
        c["agreement"] is True for c in report["cells"])
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=FAMILIES)
    parser.add_argument("cells", nargs="*", help="GDS structure names; default: all structures")
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--limit", type=int, help="limit for diagnostics; report remains partial")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    selected = args.cells or cells(args.pdk_root, args.family)
    if args.limit is not None:
        selected = selected[:args.limit]
    report = compare(args.pdk_root.resolve(), args.family, selected)
    report["scope"] = "selected structures only; no full-library or parity claim"
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    # Exit nonzero unless both programs produced valid comparable results for
    # every requested cell. Agreement itself is left explicit in each record.
    return 0 if report["cells"] and report["counts"]["magic_valid"] == report["counts"]["ours_valid"] == len(report["cells"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
