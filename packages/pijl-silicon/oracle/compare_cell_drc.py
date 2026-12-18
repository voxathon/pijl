#!/usr/bin/env python3
"""Execute Magic and pijl-silicon DRC for one or more real library cells.

The report retains every Magic reason and exact DRC rectangle and every our
violation by cell.  Agreement requires both source-rule multiplicities and
locations, not aggregate pass counts.  Selector errors, unidentifiable Magic
messages, fractional nanometre coordinates and incomplete execution are never
agreement.  This is an independent oracle runner, not a fixture or sign-off.
Requires PYTHONPATH=packages/pijl-silicon/src.
"""
from __future__ import annotations
import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
import base64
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


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def reason_id(message: str) -> str | None:
    match = re.search(r"\(([^()]*)\)\s*$", message)
    return match.group(1) if match else None


def _magic_violations(output: str) -> tuple[list[dict[str, Any]], str | None]:
    """Decode message/box records without letting Tcl braces discard data."""
    records: list[dict[str, Any]] = []
    try:
        for line in output.splitlines():
            if not line.startswith("ORACLE_VIOLATION "):
                continue
            encoded, coordinates = line[len("ORACLE_VIOLATION "):].split(" ", 1)
            message = base64.b64decode(encoded, validate=True).decode("utf-8")
            box = tuple(int(value) for value in coordinates.split(","))
            if len(box) != 4:
                return [], f"Magic DRC rectangle does not have four coordinates: {coordinates!r}"
            records.append({"message": message, "reason_id": reason_id(message),
                            "internal_box": list(box)})
    except (ValueError, UnicodeError) as exc:
        return [], f"Invalid Magic DRC violation record: {exc}"
    return records, None


def internal_nm_from_cif_scale(scale_text: str) -> int:
    """Validate Magic's printed um/internal scale and return integral nm.

    Tcl prints a float approximation (for example sky130 0.004999999888241291).
    Accept only a value within one printed-precision unit of an integer nm;
    never silently round a genuinely fractional or out-of-range conversion.
    """
    try:
        scale = Decimal(scale_text)
    except InvalidOperation as error:
        raise ValueError(f"Magic CIF scale is invalid: {scale_text!r}") from error
    nm = scale * 1000
    nearest = nm.to_integral_value()
    if not scale.is_finite() or scale <= 0 or abs(nm - nearest) > Decimal("0.000001"):
        raise ValueError(f"Magic CIF scale is not a safe integral-nm conversion: {scale_text!r}")
    value = int(nearest)
    if value <= 0 or value > 1000:
        raise ValueError(f"Magic CIF scale has unsupported nm/internal value: {value}")
    return value


def magic(root: Path, family: str, cell: str, work: Path, gds: Path | None = None) -> dict[str, Any]:
    variant = INSTALLED[family]["variant"]
    version_root = variant_root(root, family)
    rc = version_root / "libs.tech/magic" / (variant + ".magicrc")
    script = (
        'proc oracle_b64 {s} { return [binary encode base64 -maxlen 0 [encoding convertto utf-8 $s]] }\n'
        'puts "ORACLE_TECH [tech name]"\n'
        'puts "ORACLE_CIF_SCALE [cif scale out]"\n'
        f'gds read {{{gds or library_path(root, family)}}}\n'
        f'load {{{cell}}}\n'
        'puts "ORACLE_CELL [cellname list self]"\n'
        'select top cell\n'
        'drc style drc(full)\n'
        'drc check\n'
        'drc catchup\n'
        'units internal\n'
        'puts "ORACLE_REASON_TOTAL [drc list count total]"\n'
        'set oracle_rectangle_total 0\n'
        'puts "ORACLE_BEGIN"\n'
        'set oracle_drc [drc listall why]\n'
        'dict for {oracle_message oracle_coords} $oracle_drc {\n'
        '  puts "ORACLE_REASON=[oracle_b64 $oracle_message]"\n'
        '  foreach oracle_box $oracle_coords {\n'
        '    if {[llength $oracle_box] != 4} { error "unexpected DRC box" }\n'
        '    puts "ORACLE_VIOLATION [oracle_b64 $oracle_message] [join $oracle_box ,]"\n'
        '    incr oracle_rectangle_total\n'
        '  }\n'
        '}\n'
        'puts "ORACLE_RECTANGLE_TOTAL $oracle_rectangle_total"\n'
        'puts "ORACLE_END"\n'
        'quit -noprompt\n'
    )
    env = os.environ.copy()
    env["PDK_ROOT"] = str(version_root.parent)
    run = subprocess.run(["magic", "-dnull", "-noconsole", "-rcfile", str(rc)],
                         input=script, cwd=work, env=env, text=True,
                         capture_output=True, timeout=300, check=False)
    output = run.stdout + run.stderr
    reasons = []
    for line in output.splitlines():
        if line.startswith("ORACLE_REASON="):
            try:
                reasons.append(base64.b64decode(line[len("ORACLE_REASON="):], validate=True).decode("utf-8"))
            except (ValueError, UnicodeError):
                reasons.append("")
    records, record_error = _magic_violations(output)
    tech = next((line.split(" ", 1)[1] for line in output.splitlines()
                 if line.startswith("ORACLE_TECH ")), None)
    loaded = next((line.split(" ", 1)[1] for line in output.splitlines()
                   if line.startswith("ORACLE_CELL ")), None)
    scale_text = next((line.split(" ", 1)[1] for line in output.splitlines()
                       if line.startswith("ORACLE_CIF_SCALE ")), None)
    reason_total = next((line.split(" ", 1)[1] for line in output.splitlines()
                         if line.startswith("ORACLE_REASON_TOTAL ")), None)
    count_text = next((line.split(" ", 1)[1] for line in output.splitlines()
                       if line.startswith("ORACLE_RECTANGLE_TOTAL ")), None)
    scale_error = None
    internal_nm = None
    try:
        if scale_text is None:
            raise ValueError("Magic CIF scale is missing")
        internal_nm = internal_nm_from_cif_scale(scale_text)
    except (InvalidOperation, ValueError) as error:
        scale_error = str(error)
    if internal_nm is not None:
        for record in records:
            # Decimal strings preserve the exact scale conversion; integral nm
            # is checked by location_agreement before comparison to our ints.
            record["box_nm"] = [str(Decimal(v) * internal_nm) for v in record["internal_box"]]
    count = int(count_text) if count_text is not None and count_text.isdigit() else None
    valid = (run.returncode == 0 and tech == variant and loaded == cell
             and output.count("ORACLE_BEGIN") == 1 and output.count("ORACLE_END") == 1
             and record_error is None and scale_error is None
             and count is not None and count == len(records)
             and len(reasons) == len({r["message"] for r in records})
             and all(r["reason_id"] for r in records))
    return {"valid": valid, "returncode": run.returncode, "tech": tech,
            "loaded_cell": loaded, "reasons": reasons,
            "reason_ids": sorted(x for x in (reason_id(r) for r in reasons) if x),
            "drc_count": count,
            "magic_reason_total": int(reason_total),
            "cif_scale_um_per_internal_unit_printed": scale_text,
            "internal_nm_per_unit": internal_nm,
            "violations": records, "record_error": record_error or scale_error,
            "output_tail": output[-12000:] if not valid else None}


def ours(root: Path, family: str, cell: str, deck: Any, gds: Path | None = None) -> dict[str, Any]:
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons
    from pijl_silicon.drc.engine import DrcLayerMapping, check
    pdk = load(family, root=root)
    try:
        geometry = gds_polygons(pdk, gds or library_path(root, family), deck, top=cell)
        layers = DrcLayerMapping(geometry.polygons, area_tiles=geometry.area_tiles)
        result = check(deck, layers, contact_images=geometry.contact_images)
        by_rule = Counter(v["rule"] for v in result["violations"])
        return {"valid": True, "violations": result["violations"],
                "by_rule": dict(sorted(by_rule.items())),
                "executed_rules": [m["rule"] for m in result["metrics"]
                                   if "kind" in m and "unsupported" not in m],
                "unsupported_rules": [m for m in result["metrics"]
                                      if "unsupported" in m],
                "geometry": geometry.as_dict()}
    except Exception as exc:
        return {"valid": False, "error_type": type(exc).__name__, "error": str(exc)}


def source_reason_ids(deck: Any) -> list[str]:
    ids = {reason_id(rule.message) for rule in deck.rules}
    if None in ids:
        raise ValueError("translated rule lacks a parseable Magic reason ID")
    return sorted(x for x in ids if x is not None)


def _execution_error(deck: Any, magic_result: dict[str, Any], ours_result: dict[str, Any]) -> str | None:
    if not magic_result.get("valid") or not ours_result.get("valid"):
        return "Both programs must complete validly before agreement."
    executed = ours_result.get("executed_rules")
    expected = [rule.name for rule in deck.rules]
    if executed is None or Counter(executed) != Counter(expected):
        return "Full translated-deck execution evidence is missing."
    if ours_result.get("unsupported_rules"):
        return "Unsupported translated rules prevent agreement."
    if len(magic_result.get("reason_ids", [])) != len(magic_result.get("reasons", [])):
        return "An unidentifiable Magic reason prevents agreement."
    if "drc_count" in magic_result and magic_result["drc_count"] != len(magic_result.get("violations", [])):
        return "Magic DRC total and expanded exact-location records disagree."
    return None


def agreement(deck: Any, magic_result: dict[str, Any], ours_result: dict[str, Any]) -> tuple[bool | None, str]:
    """Legacy source-reason multiplicity comparison, independent of boxes."""
    execution_error = _execution_error(deck, magic_result, ours_result)
    if execution_error:
        return None, execution_error
    source_ids = source_reason_ids(deck)
    magic_counts = Counter(v["reason_id"] for v in magic_result.get("violations", []))
    if "violations" not in magic_result:
        magic_counts = Counter(magic_result["reason_ids"])
    # The expanded rectangle multiset, not unique-reason labels, is authoritative.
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


def _box_nm(value: Any) -> tuple[int, int, int, int] | None:
    try:
        if len(value) != 4:
            return None
        coordinates = []
        for item in value:
            decimal = Decimal(str(item))
            integral = decimal.to_integral_value()
            if decimal != integral:
                return None
            coordinates.append(int(integral))
        return tuple(coordinates)
    except (InvalidOperation, ValueError, TypeError):
        return None


def location_events(deck: Any, magic_result: dict[str, Any], ours_result: dict[str, Any]) -> tuple[Counter, Counter, str | None]:
    """Return (source rule, exact nm box) multisets for both programs."""
    by_statement = {rule.name: reason_id(rule.message) for rule in deck.rules}
    magic_events = Counter()
    for violation in magic_result.get("violations", []):
        rid = violation.get("reason_id")
        box = _box_nm(violation.get("box_nm"))
        if not rid or box is None:
            return magic_events, Counter(), "Magic has an unidentifiable or non-integral-nm violation location."
        magic_events[(rid, box)] += 1
    our_events = Counter()
    for violation in ours_result.get("violations", []):
        rid = by_statement.get(violation.get("rule"))
        box = _box_nm(violation.get("box"))
        if not rid or box is None:
            return magic_events, our_events, "Our result has an unidentifiable or invalid violation location."
        our_events[(rid, box)] += 1
    return magic_events, our_events, None


def location_agreement(deck: Any, magic_result: dict[str, Any], ours_result: dict[str, Any]) -> tuple[bool | None, str]:
    execution_error = _execution_error(deck, magic_result, ours_result)
    if execution_error:
        return None, execution_error
    magic_events, our_events, error = location_events(deck, magic_result, ours_result)
    if error:
        return None, error
    if magic_events == our_events:
        return True, "Complete source-rule and exact-nm-location multisets agree."
    only_magic = magic_events - our_events
    only_ours = our_events - magic_events
    return False, (f"Location/rule multisets disagree: Magic-only={sum(only_magic.values())}, "
                   f"ours-only={sum(only_ours.values())}.")


def compare(root: Path, family: str, selected: list[str], gds: Path | None = None) -> dict[str, Any]:
    deck = deck_for(family)
    report = {"schema": "pijl-silicon-cell-drc-agreement/2", "family": family,
              "pdk_root": str(root), "gds": str(gds or library_path(root, family)),
              "translated_rules": len(deck.rules), "cells": [], "passed": False}
    with tempfile.TemporaryDirectory(prefix="pijl-cell-drc-") as directory:
        work = Path(directory)
        for cell in selected:
            # Magic reads the installed library by design for clean-cell runs.
            # Generated-layout comparisons use magic_gds below instead.
            magic_result = magic(root, family, cell, work, gds=gds)
            ours_result = ours(root, family, cell, deck, gds=gds)
            count_agreement, comparison_note = agreement(deck, magic_result, ours_result)
            exact_agreement, location_note = location_agreement(deck, magic_result, ours_result)
            magic_counts = (Counter(v["reason_id"] for v in magic_result["violations"])
                            if "violations" in magic_result
                            else Counter(magic_result["reason_ids"]))
            our_counts = Counter(ours_result.get("by_rule", {}))
            magic_events, our_events, _ = location_events(deck, magic_result, ours_result)
            report["cells"].append({"cell": cell, "magic": magic_result,
                                    "ours": ours_result,
                                    "magic_reason_counts": dict(sorted(magic_counts.items())),
                                    "ours_rule_counts": dict(sorted(our_counts.items())),
                                    "agreement": exact_agreement,
                                    "count_agreement": count_agreement,
                                    "comparison_note": comparison_note,
                                    "location_agreement": exact_agreement,
                                    "location_note": location_note,
                                    "magic_only_locations": [{"rule": r, "box_nm": list(b), "count": n}
                                        for (r, b), n in sorted((magic_events - our_events).items())],
                                    "ours_only_locations": [{"rule": r, "box_nm": list(b), "count": n}
                                        for (r, b), n in sorted((our_events - magic_events).items())]})
    report["counts"] = {"cells": len(selected),
                        "magic_valid": sum(c["magic"]["valid"] for c in report["cells"]),
                        "ours_valid": sum(c["ours"]["valid"] for c in report["cells"]),
                        "ours_errors": sum(not c["ours"]["valid"] for c in report["cells"]),
                        "count_agreement": sum(c["count_agreement"] is True for c in report["cells"]),
                        "location_agreement": sum(c["agreement"] is True for c in report["cells"])}
    report["passed"] = bool(report["cells"]) and all(c["agreement"] is True for c in report["cells"])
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
    return 0 if report["cells"] and report["counts"]["magic_valid"] == report["counts"]["ours_valid"] == len(report["cells"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
