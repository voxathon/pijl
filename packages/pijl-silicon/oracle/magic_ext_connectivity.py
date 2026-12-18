#!/usr/bin/env python3
"""Fail-closed connectivity diagnostics for Magic ``ext2spice off`` files.

This parser does not replace netgen-LVS or decide whether a layout passes.
It reports named power/ground nodes joined by Magic's ``merge`` records and
makes their provenance explicit.  In particular, a child-local rail joined to
an oppositely named top-level rail is a physical short, not a port-order issue.
No ``ext2spice on`` file is read because global-subcircuit collapsing can hide
the child-local nodes needed for this diagnostic.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import Iterable

SCHEMA = "pijl-silicon-magic-ext-connectivity/1"
# Deliberately explicit.  These are names, not transistor models or guessed
# signal semantics.  Body-bias supplies are separate from power and ground.
POWER = frozenset(("VDD", "VPWR"))
GROUND = frozenset(("VSS", "VGND"))
_NODE = re.compile(r"^(?P<name>.+)\s+(?P<y>-?\d+)\s+(?P<x>-?\d+)\s+"
                   r"(?P<layer>\S+)(?:\s+(?P<tail>.*))?$")
_SAFE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.#/\[\]-]*$")


def _nodes(line: str, *, path: Path, number: int) -> tuple[str, str]:
    fields = line.split()
    if len(fields) < 6 or fields[0] != "merge":
        raise ValueError(f"{path}:{number}: malformed merge record")
    # Standard merge records contain two node records.  Keep suffixes as part
    # of each record while locating the second one at its numeric y/x pair.
    starts = [index for index in range(1, len(fields) - 2)
              if re.fullmatch(r"-?\d+", fields[index])
              and re.fullmatch(r"-?\d+", fields[index + 1])]
    if len(starts) != 2 or starts[0] != 1:
        raise ValueError(f"{path}:{number}: expected exactly two merge node records")
    split = starts[1]
    parsed = []
    for value in (" ".join(fields[:split]), " ".join(fields[split:])):
        match = _NODE.fullmatch(value.removeprefix("merge "))
        if match is None:
            raise ValueError(f"{path}:{number}: unsupported merge node syntax")
        name = match.group("name")
        if not _SAFE.fullmatch(name):
            raise ValueError(f"{path}:{number}: unsafe or ambiguous node name")
        parsed.append(name)
    return parsed[0], parsed[1]


def analyze(files: Iterable[Path], *, top: str) -> dict:
    paths = sorted(Path(path) for path in files)
    if not paths:
        raise ValueError("at least one raw Magic .ext file is required")
    names: set[str] = set()
    edges: list[tuple[str, str, str, int]] = []
    seen_files: set[str] = set()
    for path in paths:
        if path.name in seen_files:
            raise ValueError(f"duplicate ext basename: {path.name}")
        seen_files.add(path.name)
        version = None
        for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            fields = raw.split()
            if not fields:
                continue
            if fields[0] == "version":
                if len(fields) != 2 or fields[1] != "5.2" or version is not None:
                    raise ValueError(f"{path}:{number}: unsupported ext version")
                version = fields[1]
            elif fields[0] == "merge":
                a, b = _nodes(raw, path=path, number=number)
                names.update((a, b))
                edges.append((a, b, path.name, number))
            elif fields[0] == "use":
                if len(fields) < 4:
                    raise ValueError(f"{path}:{number}: malformed use record")
                names.add(f"{fields[1]}_{fields[2]}")
            elif fields[0] == "port" and path.name == f"{top}.ext":
                if len(fields) < 3:
                    raise ValueError(f"{path}:{number}: malformed port record")
                names.add(fields[1])
        if version is None:
            raise ValueError(f"{path}: missing ext version 5.2")

    parent = {name: name for name in names}

    def find(name: str) -> str:
        root = name
        while parent[root] != root:
            root = parent[root]
        while parent[name] != name:
            parent[name], name = root, parent[name]
        return root

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            # Determinism only; connectivity does not depend on this choice.
            parent[max(ra, rb)] = min(ra, rb)

    for a, b, _path, _line in edges:
        union(a, b)
    aliases: dict[str, list[str]] = {}
    for name in sorted(names):
        aliases.setdefault(find(name), []).append(name)

    shorts = []
    for members in aliases.values():
        upper = {name.rsplit("/", 1)[-1].upper(): name for name in members}
        power = sorted(upper[name] for name in POWER if name in upper)
        ground = sorted(upper[name] for name in GROUND if name in upper)
        if power and ground:
            shorts.append({"power_nodes": power, "ground_nodes": ground,
                           "members": members})
    top_ports = {}
    for rail in sorted(POWER | GROUND):
        top_ports[rail] = find(rail) if rail in parent else None
    opposite_top_rails = bool(top_ports["VDD"] and top_ports["VDD"] == top_ports["VSS"])
    evidence = []
    for short in shorts:
        involved = set(short["members"])
        records = []
        for a, b, path, line in edges:
            if a in involved and b in involved:
                records.append({"file": path, "line": line, "merge": [a, b]})
        evidence.append({**short, "merge_records": records})
    return {
        "schema": SCHEMA,
        "top": top,
        "ext_files": [path.name for path in paths],
        "node_count": len(names),
        "merge_count": len(edges),
        "top_supply_components": top_ports,
        "opposite_top_rails_short": opposite_top_rails,
        "power_ground_short_count": len(evidence),
        "power_ground_shorts": evidence,
        "valid": True,
        "pass": not evidence,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ext", type=Path, nargs="+")
    parser.add_argument("--top", required=True)
    parser.add_argument("--json", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = analyze(args.ext, top=args.top)
    except (OSError, ValueError) as error:
        report = {"schema": SCHEMA, "valid": False, "pass": False,
                  "failure": str(error), "power_ground_shorts": []}
    args.json.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8")
    print(json.dumps(report, sort_keys=True))
    # Diagnostic completion is zero only for a clean parsed graph.  A detected
    # short returns 1; malformed/missing evidence returns 2.
    return 0 if report["valid"] and report["pass"] else (1 if report["valid"] else 2)


if __name__ == "__main__":
    raise SystemExit(main())
