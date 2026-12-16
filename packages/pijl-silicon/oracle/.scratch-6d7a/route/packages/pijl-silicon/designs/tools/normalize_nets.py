#!/usr/bin/env python3
"""Append fanout-normalized netlists without altering the original exports.

The pijl exporter emitted one two-terminal net per load, repeating a source
pin on each net for mux_tree/decoder/alu.  That is logically meaningful but
not a valid STA net partition: one physical pin appeared to drive many nets.
This tool coalesces only nets whose complete driver list is identical.  It
preserves top-level ports, cells and every directed driver->load edge, adds
source provenance, and verifies a strict endpoint relation before writing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESIGNS = ("mux_tree", "decoder", "alu")


def endpoint_key(endpoint: dict) -> tuple:
    return (endpoint.get("cell", "PIN"), endpoint["pin"], endpoint.get("lane", 0))


def edges(nets: list[dict]) -> set[tuple]:
    result = set()
    for net in nets:
        for driver in net["drivers"]:
            for load in net["loads"]:
                result.add((endpoint_key(driver), endpoint_key(load)))
    return result


def normalized(source: dict, source_path: str) -> dict:
    groups = {}
    order = []
    for net in source["nets"]:
        key = tuple(sorted(endpoint_key(end) for end in net["drivers"]))
        if key not in groups:
            groups[key] = {"drivers": net["drivers"], "loads": [], "source_nets": []}
            order.append(key)
        group = groups[key]
        group["loads"].extend(net["loads"])
        group["source_nets"].append(net["name"])
    nets = []
    for key in order:
        group = groups[key]
        # A stable semantic name avoids depending on incidental old net order.
        digest = hashlib.sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()[:12]
        name = group["source_nets"][0] if len(group["source_nets"]) == 1 else f"__fanout/{digest}"
        nets.append({"name": name, "drivers": group["drivers"],
                     "loads": sorted(group["loads"], key=endpoint_key),
                     "source_nets": group["source_nets"]})
    assert edges(nets) == edges(source["nets"])
    assert len(nets) <= len(source["nets"])
    result = dict(source)
    result["source"] = source_path
    result["source_version"] = 1
    result["connectivity_version"] = 2
    result["connectivity_normalization"] = "coalesce-identical-driver-lists"
    result["nets"] = nets
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.write == args.check:
        parser.error("choose exactly one of --write/--check")
    report = []
    for name in DESIGNS:
        source = ROOT / name / "v1" / "generic.json"
        destination = ROOT / name / "v2" / "generic.normalized.json"
        original = json.loads(source.read_text())
        result = normalized(original, "../v1/generic.json")
        text = json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        if destination.exists() and destination.read_text() != text:
            raise AssertionError(f"append-only/stale: {destination}")
        if args.write and not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(text, encoding="utf-8", newline="\n")
        if args.check:
            assert destination.read_text() == text
        report.append({"design": name, "old_nets": len(original["nets"]),
                       "new_nets": len(result["nets"]),
                       "directed_edges": len(edges(result["nets"]))})
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
