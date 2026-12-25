#!/usr/bin/env python3
"""Fail-closed pijl + installed-Magic evidence for sky130 v2 fixtures.

Evidence-only.  One sequential Magic worker only, bounded by the existing
300-second subprocess timeout, and PDK_ROOT defaults to /opt/pdks read-only.
The ``--fresh`` mode writes immutable logs under evidence/drc_negative/
sky130_v2/logs.  Without it, valid cached observations for identical GDS
SHA-256 are reused.  Existing v1 files are never read or written.

Run from packages/pijl-silicon:
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
    uv run --no-project --with numpy python \
    designs/drc_negative/sky130_v2/verify_sky130_v2.py --fresh
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "oracle"))
sys.path.insert(0, str(ROOT / "designs/drc_negative"))
from environment import INSTALLED, variant_root  # noqa: E402
import verify as base  # noqa: E402

MANIFEST = HERE / "MANIFEST_SKY130_V2.json"
DEFAULT_OUTPUT = ROOT / "evidence/drc_negative/sky130_v2/sky130-v2.json"
DEFAULT_LOGS = ROOT / "evidence/drc_negative/sky130_v2/logs"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(manifest: dict, report: dict) -> None:
    if report["fixture_count"] != len(manifest["fixtures"]):
        raise ValueError("incomplete sky130 v2 fixture coverage")
    for case, row in zip(manifest["fixtures"], report["fixtures"]):
        if row["fixture_id"] != case["fixture_id"]:
            raise ValueError("sky130 v2 fixture ordering mismatch")
        path = HERE / case["gds"]
        if sha256(path) != case["gds_sha256"]:
            raise ValueError("GDS digest mismatch: " + case["fixture_id"])
        if row["pijl"]["valid"] is not True or row["magic"]["valid"] is not True:
            raise ValueError("invalid tool result: " + case["fixture_id"])
        pijl_rules = Counter(v["rule"] for v in row["pijl"]["violations"])
        magic_rules = Counter(v["reason_id"] for v in row["magic"]["violations"])
        pijl_classes = set(pijl_rules)
        magic_classes = set(magic_rules)
        if pijl_classes != {case["rule"]}:
            raise ValueError("extra or missing pijl rule: " + case["fixture_id"])
        if magic_classes != {case["source_rule"]}:
            raise ValueError("extra or missing Magic rule: " + case["fixture_id"])
        if sum(pijl_rules.values()) != sum(magic_rules.values()):
            raise ValueError("pijl/Magic violation count mismatch: " + case["fixture_id"])
        pijl_boxes = sorted([str(v) for v in violation["box"]]
                            for violation in row["pijl"]["violations"])
        magic_boxes = sorted(violation["box_nm"]
                             for violation in row["magic"]["violations"])
        if pijl_boxes != magic_boxes:
            raise ValueError("pijl/Magic box mismatch: " + case["fixture_id"])
        if row["magic"]["drc_count"] != len(row["magic"]["violations"]):
            raise ValueError("Magic count mismatch: " + case["fixture_id"])
        log = ROOT / row["magic"]["log"]
        if hashlib.sha256(log.read_bytes()).hexdigest() != row["magic"]["log_sha256"]:
            raise ValueError("Magic log digest mismatch: " + case["fixture_id"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk-root", type=Path,
                        default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--log-dir", type=Path, default=DEFAULT_LOGS)
    parser.add_argument("--fresh", action="store_true",
                        help="run every Magic observation; do not reuse cache")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT / "src"))
    import compare_cell_drc as production
    from pijl_silicon.drc.engine import DrcLayerMapping, check
    from pijl_silicon.pdk import load
    from pijl_silicon.pdk.gds_adapter import gds_polygons

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cached = {}
    if args.output.is_file() and not args.fresh:
        cached = {row["fixture_id"]: row
                  for row in json.loads(args.output.read_text())["fixtures"]}
    family = "sky130"
    pdk = load(family, root=args.pdk_root)
    deck = production.deck_for(family)
    version_root = variant_root(args.pdk_root, family)
    variant = INSTALLED[family]["variant"]
    magic_drc = version_root / "libs.tech/magic" / (variant + "-drc.tech")
    magic_tech = version_root / "libs.tech/magic" / (variant + ".tech")
    rows = []
    # One Magic child at a time, owned by this command.
    with tempfile.TemporaryDirectory(prefix="drc-negative-sky130-v2-") as temp:
        for case in manifest["fixtures"]:
            path = HERE / case["gds"]
            if sha256(path) != case["gds_sha256"]:
                raise ValueError("GDS digest mismatch: " + case["fixture_id"])
            geometry = gds_polygons(pdk, path, deck, top=case["top"])
            result = check(deck, DrcLayerMapping(
                               geometry.polygons, area_tiles=geometry.area_tiles),
                           contact_images=geometry.contact_images)
            old = cached.get(case["fixture_id"], {}).get("magic")
            if (not args.fresh and old
                    and old.get("gds_sha256") == case["gds_sha256"]
                    and old.get("valid")):
                observed = dict(old)
                observed["cache"] = "reused immutable-geometry Magic observation"
            else:
                observed = base.magic(path, case["top"], family, args.pdk_root,
                                      Path(temp),
                                      args.log_dir / (case["top"] + ".magic.log"))
                observed["gds_sha256"] = case["gds_sha256"]
                observed["cache"] = "fresh Magic observation"
            pijl_rules = Counter(v["rule"] for v in result["violations"])
            magic_rules = Counter(v["reason_id"]
                                  for v in observed.get("violations", []))
            pijl_boxes = sorted([str(v) for v in violation["box"]]
                                for violation in result["violations"])
            magic_boxes = sorted(violation["box_nm"]
                                 for violation in observed.get("violations", []))
            passed = (result["ok"] is False and observed.get("valid") is True
                      and set(pijl_rules) == {case["rule"]}
                      and set(magic_rules) == {case["source_rule"]}
                      and sum(pijl_rules.values()) == sum(magic_rules.values())
                      and sum(pijl_rules.values()) >= 1
                      and pijl_boxes == magic_boxes
                      and observed.get("drc_count") == len(observed.get("violations", [])))
            rows.append({"fixture_id": case["fixture_id"],
                         "intended_pijl_rule": case["rule"],
                         "intended_magic_source_rule": case["source_rule"],
                         "gds": case["gds"], "gds_sha256": case["gds_sha256"],
                         "pijl": {"valid": True,
                                  "by_rule": dict(sorted(pijl_rules.items())),
                                  "violations": result["violations"]},
                         "magic": observed,
                         "magic_by_rule": dict(sorted(magic_rules.items())),
                         "exact_box_match": pijl_boxes == magic_boxes,
                         "passed": passed})
            if not passed:
                print("FAILED " + case["fixture_id"] + " pijl=" +
                      json.dumps(dict(pijl_rules)) + " magic=" +
                      json.dumps(dict(magic_rules)) + " boxes=" +
                      json.dumps({"pijl": pijl_boxes, "magic": magic_boxes}),
                      file=sys.stderr)
    report = {
        "schema": "pijl-silicon-drc-negative-evidence/1",
        "batch": "sky130-v2", "evidence_only": True, "proctor_signoff": False,
        "family": family, "fixture_count": len(rows),
        "passed": bool(rows) and all(row["passed"] for row in rows),
        "pdk_root": str(args.pdk_root.resolve()),
        "installed_pdk": {"family": family, "variant": variant,
                          "lock_hash": INSTALLED[family]["hash"],
                          "magic_drc_sha256": sha256(magic_drc),
                          "magic_tech_sha256": sha256(magic_tech)},
        "deck": {"name": deck.name,
                 "sky130.py_sha256": sha256(
                     ROOT / "src/pijl_silicon/drc/sky130.py")},
        "fixtures": rows,
    }
    verify(manifest, report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(json.dumps({"batch": report["batch"], "fixtures": len(rows),
                      "passed": report["passed"], "output": str(args.output)}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
