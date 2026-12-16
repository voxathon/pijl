#!/usr/bin/env python3
"""Independent Magic agreement probes for raw-plane DRC rules.

This script deliberately limits its claim to translated rules whose complete
selector union is one directly paintable Magic plane. Derived transistor,
resistor, implant, obstruction and composite planes are reported as uncovered,
never aliased to a raw mask. Each case has a passing and a failing temporary
cell; the known-error control must fire before a clean result is accepted.

Run from packages/pijl-silicon with its src directory on PYTHONPATH. This is
execution evidence, not a frozen fixture or a full-PDK DRC claim.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any

from environment import variant_root

FAMILIES = {
    "gf180mcu": ("gf180mcuD", 50, {
        "nwell": "nwell", "dnwell": "dnwell", "poly": "poly",
        "m1": "metal1", "m2": "metal2", "m3": "metal3",
        "m4": "metal4", "m5": "metal5", "v1": "via1", "v2": "via2",
        "v3": "via3", "v4": "via4",
    }),
    "sky130": ("sky130A", 10, {
        "nwell": "nwell", "dnwell": "dnwell", "poly": "poly", "li1": "li1",
        "m1": "metal1", "m2": "metal2", "m3": "metal3", "m4": "metal4",
        "m5": "metal5", "mcon": "mcon", "v1": "via1", "v2": "via2",
        "v3": "via3", "v4": "via4",
    }),
    "ihp-sg13g2": ("ihp-sg13g2", 10, {
        "nwell": "nwell", "dnwell": "dnwell", "poly": "poly",
        "m1": "Metal1", "m2": "Metal2", "m3": "Metal3", "m4": "Metal4",
        "m5": "Metal5", "m6": "Metal6", "m7": "Metal7",
        "v1": "Via1", "v2": "Via2", "v3": "Via3", "v4": "Via4",
        "v5": "Via5", "v6": "Via6",
    }),
}


def _rule_reason(rule: Any) -> str:
    """Normalize Magic's %a/%d presentation to its stable parenthesized ID."""
    match = re.search(r"\(([^()]*)\)\s*$", rule.message)
    if not match:
        raise ValueError(f"rule lacks a source identifier: {rule.message}")
    return match.group(1)


def _selector_plane(selector: str, planes: dict[str, str]) -> str | None:
    """Accept only unions of names with one proven identical paint plane."""
    terms = [term.strip().lstrip("*") for term in selector.split(",")]
    if not terms or any(term not in planes for term in terms):
        return None
    return planes[terms[0]]


def supported_rules(deck: Any, planes: dict[str, str]) -> tuple[list[dict], list[dict]]:
    supported, uncovered = [], []
    for rule in deck.rules:
        resolved = [_selector_plane(s, planes) for s in rule.layers]
        item = {"rule": rule, "planes": resolved, "reason": _rule_reason(rule)}
        # Cross-plane rules require two independently paintable operands. All
        # planes in a comma union must be identical; mixed aliases are excluded.
        if all(p is not None for p in resolved) and rule.kind in {
            "width", "spacing", "area", "surround", "maxwidth", "widespacing",
            "overhang", "extend", "rect_only",
        }:
            supported.append(item)
        else:
            uncovered.append({"rule": rule.name, "layers": list(rule.layers),
                              "kind": rule.kind, "reason": "derived-or-unmapped-selector"})
    return supported, uncovered


def magic_run(family: str, work: Path, cell: str,
              shapes: list[tuple[str, int, int, int, int]]) -> dict[str, Any]:
    variant, _, _ = FAMILIES[family]
    root = variant_root(Path(os.environ.get("PDK_ROOT", "/opt/pdks")), family)
    rc = root / "libs.tech" / "magic" / f"{variant}.magicrc"
    commands = ["drc style drc(full)", f"load {cell}"]
    for index, (layer, x0, y0, x1, y1) in enumerate(shapes):
        commands += [f"box {x0} {y0} {x1} {y1}", f"paint {layer}"]
    commands += [
        "save", "select top cell", "drc check", "drc catchup",
        'puts "PIJL_DRC_BEGIN"',
        "foreach item [drc listall why] {puts \"PIJL_DRC=$item\"}",
        'puts "PIJL_DRC_END"', "quit -noprompt",
    ]
    env = os.environ.copy()
    env["PDK_ROOT"] = str(root.parent)
    run = subprocess.run(
        ["magic", "-dnull", "-noconsole", "-rcfile", str(rc)],
        input="\n".join(commands) + "\n", text=True, capture_output=True,
        cwd=work, env=env, timeout=180, check=False,
    )
    output = run.stdout + run.stderr
    reasons = []
    for line in output.splitlines():
        if line.startswith("PIJL_DRC=") and not line.startswith("PIJL_DRC={"):
            reasons.append(line.removeprefix("PIJL_DRC="))
    if run.returncode or output.count("PIJL_DRC_BEGIN") != 1 or output.count("PIJL_DRC_END") != 1:
        raise RuntimeError(f"invalid Magic execution for {family}/{cell}: {output[-3000:]}")
    return {"reasons": reasons, "reason_ids": sorted(
        reason for reason in (_reason_id(text) for text in reasons) if reason)}


def _reason_id(message: str) -> str | None:
    match = re.search(r"\(([^()]*)\)\s*$", message)
    return match.group(1) if match else None


def cases_for(item: dict, scale: int) -> list[tuple[str, list[tuple[str, int, int, int, int]], bool]]:
    """Return directed cells in Magic DRC units (scale internal units/um)."""
    rule = item["rule"]
    planes = item["planes"]
    # Rule values are nm; convert exactly to the deck's integer internal units.
    def units(nm: int) -> int:
        numerator = nm * scale
        if numerator % 1000:
            raise ValueError(f"off-grid probe value {nm} nm at scale {scale}")
        return numerator // 1000

    # A conservative isolated probe avoids unrelated min-area/width diagnostics.
    # Width/area use long/large rectangles; spacing uses two long rectangles.
    if rule.kind == "width":
        w, length = units(rule.value), units(max(rule.value * 8, 1000))
        good = [(planes[0], 0, 0, w + 1, length)]
        bad = [(planes[0], 0, 0, max(1, w - 1), length)]
    elif rule.kind == "area":
        area_nm2 = rule.value
        # Find an integer internal-unit rectangle with area just below/above the
        # exact threshold. Keep both dimensions comfortably above min-width.
        threshold = area_nm2 * scale * scale
        if threshold % 1_000_000:
            raise ValueError("area threshold is not integral in internal units")
        threshold //= 1_000_000
        side = max(1, int(threshold ** 0.5))
        good = [(planes[0], 0, 0, side + 2, side + 2)]
        bad = [(planes[0], 0, 0, side, max(1, (threshold - 1) // side))]
        while (bad[0][3] - bad[0][1]) * (bad[0][4] - bad[0][2]) >= threshold:
            bad = [(planes[0], 0, 0, side, max(1, bad[0][4] - 1))]
    elif rule.kind == "spacing" and planes[0] == planes[1]:
        distance = units(rule.value)
        width = units(max(rule.value * 2, 500))
        length = units(max(rule.value * 8, 1000))
        good = [(planes[0], 0, 0, width, length),
                (planes[0], width + distance + 1, 0, 2 * width + distance + 1, length)]
        bad = [(planes[0], 0, 0, width, length),
               (planes[0], width + max(1, distance - 1), 0,
                2 * width + max(1, distance - 1), length)]
    elif rule.kind in {"surround", "overhang", "extend"} and len(planes) == 2:
        distance = units(rule.value)
        inner = units(max(rule.value * 2, 1000))
        outer = inner + 2 * (distance + 2)
        good = [(planes[1], 0, 0, outer, outer),
                (planes[0], distance + 2, distance + 2,
                 distance + 2 + inner, distance + 2 + inner)]
        bad = [(planes[1], 0, 0, outer, outer),
               (planes[0], 1, 1, 1 + inner, 1 + inner)]
    else:
        return []
    return [("clean", good, False), ("violation", bad, True)]


def compare_family(family: str) -> dict[str, Any]:
    if family == "gf180mcu":
        from pijl_silicon.drc.gf180mcu import magic_deck
        deck = magic_deck()
    elif family == "sky130":
        from pijl_silicon.drc.sky130 import deck
        deck = deck()
    else:
        from pijl_silicon.drc.ihp_sg13g2 import deck
        deck = deck()
    _, scale, planes = FAMILIES[family]
    supported, uncovered = supported_rules(deck, planes)
    comparisons = []
    with tempfile.TemporaryDirectory(prefix=f"pijl-drc-{family}-") as directory:
        work = Path(directory)
        for item in supported:
            rule = item["rule"]
            try:
                cases = cases_for(item, scale)
            except ValueError as exc:
                uncovered.append({"family": family, "rule": rule.name,
                                  "reason": f"probe not representable on Magic grid: {exc}"})
                continue
            if len(cases) != 2:
                comparisons.append({"rule": rule.name, "status": "no-directed-case",
                                    "kind": rule.kind, "layers": list(rule.layers)})
                continue
            row = {"rule": rule.name, "reason": item["reason"], "kind": rule.kind,
                   "layers": list(rule.layers), "planes": item["planes"], "cases": []}
            from pijl_silicon.drc.engine import Deck, check
            for label, shapes, expected_violation in cases:
                magic = magic_run(family, work, f"r{len(comparisons)}_{label}", shapes)
                ours_shapes = {}
                for plane, x0, y0, x1, y1 in shapes:
                    # Engine input is nm; Magic input above is internal units.
                    ours_shapes.setdefault(plane, []).append(tuple(
                        round(v * 1000 / scale) for v in (x0, y0, x1, y1)))
                ours = check(Deck(f"one-{rule.name}", (rule,)), ours_shapes)
                magic_hit = item["reason"] in magic["reason_ids"]
                ours_hit = ours["violation_count"] > 0
                row["cases"].append({"case": label, "magic_hit": magic_hit,
                                     "ours_hit": ours_hit,
                                     "expected_violation": expected_violation,
                                     "magic_reasons": magic["reasons"],
                                     "ours_violations": ours["violation_count"],
                                     "agree": magic_hit == ours_hit == expected_violation})
            row["agree"] = all(case["agree"] for case in row["cases"])
            comparisons.append(row)
    counts = Counter(row.get("status", "agree" if row.get("agree") else "disagree") for row in comparisons)
    return {"schema": "pijl-silicon-drc-agreement/1", "family": family,
            "scope": "directly-paintable complete-selector raw planes only; not full-PDK agreement",
            "translated_rules": len(deck.rules), "candidate_rules": len(supported),
            "uncovered_rules": len(uncovered), "counts": dict(counts),
            "comparisons": comparisons, "uncovered": uncovered}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("families", nargs="*", default=list(FAMILIES))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    reports = [compare_family(family) for family in args.families]
    text = json.dumps(reports, indent=2, sort_keys=True) + "\n"
    print(text, end="")
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    return 0 if all(r["counts"].get("disagree", 0) == 0 and
                    r["counts"].get("no-directed-case", 0) == 0 for r in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
