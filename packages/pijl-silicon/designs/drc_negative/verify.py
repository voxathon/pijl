#!/usr/bin/env python3
"""Fail-closed pijl + installed-Magic evidence for one-rule negative GDS.

Only Magic observations are cached in the committed result.  Pijl is rerun for
verification.  One family is executed by one process and one Magic child at a
time.  This is evidence-only, not a freeze, score, or proctor sign-off.

cd packages/pijl-silicon
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PDK_ROOT=/opt/pdks \
  uv run --no-project --with numpy python designs/drc_negative/verify.py \
  --family gf180mcu --output evidence/drc_negative/gf180mcu-v1.json \
  --log-dir evidence/drc_negative/logs/gf180mcu-v1
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
FAMILIES = ("gf180mcu", "sky130", "ihp-sg13g2")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def reason_id(message: str) -> str | None:
    match = re.search(r"\(([^()]*)\)\s*$", message)
    return match.group(1) if match else None


def internal_nm(text: str) -> int:
    from decimal import Decimal
    value = Decimal(text) * 1000
    nearest = value.to_integral_value()
    if value <= 0 or abs(value - nearest) > Decimal("0.000001"):
        raise ValueError(f"unsafe Magic scale: {text}")
    return int(nearest)


def magic(gds: Path, top: str, family: str, pdk_root: Path, work: Path,
          log: Path) -> dict[str, Any]:
    sys.path.insert(0, str(ROOT / "oracle"))
    from environment import INSTALLED, variant_root
    variant = INSTALLED[family]["variant"]
    version_root = variant_root(pdk_root, family)
    rc = version_root / "libs.tech/magic" / (variant + ".magicrc")
    script = f'''proc drc_negative_b64 {{s}} {{return [binary encode base64 -maxlen 0 [encoding convertto utf-8 $s]]}}
puts "DRC_NEGATIVE_BEGIN"
puts "DRC_NEGATIVE_TECH [tech name]"
puts "DRC_NEGATIVE_SCALE [cif scale out]"
gds read {{{gds.resolve()}}}
load {{{top}}}
puts "DRC_NEGATIVE_LOADED [cellname list self]"
select top cell
puts "DRC_NEGATIVE_EXTENT [box values]"
drc style drc(full)
puts "DRC_NEGATIVE_STYLE [drc list style]"
drc check
drc catchup
box grow c 10000
puts "DRC_NEGATIVE_QUERY_BOX [box values]"
units internal
puts "DRC_NEGATIVE_REASON_TOTAL [drc list count total]"
set drc_negative_dict [drc listall why]
set drc_negative_count 0
dict for {{drc_negative_message drc_negative_coords}} $drc_negative_dict {{
  foreach drc_negative_box $drc_negative_coords {{
    if {{[llength $drc_negative_box] != 4}} {{error "unexpected DRC box"}}
    puts "DRC_NEGATIVE_VIOLATION [drc_negative_b64 $drc_negative_message] [join $drc_negative_box ,]"
    incr drc_negative_count
  }}
}}
puts "DRC_NEGATIVE_RECTANGLE_TOTAL $drc_negative_count"
puts "DRC_NEGATIVE_END"
quit -noprompt
'''
    env = os.environ.copy()
    env["PDK_ROOT"] = str(pdk_root.resolve())
    run = subprocess.run(["magic", "-dnull", "-noconsole", "-rcfile", str(rc)],
                         input=script, cwd=work, env=env, text=True,
                         capture_output=True, timeout=300, check=False)
    output = run.stdout + run.stderr
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(output, encoding="utf-8")
    violations = []
    try:
        for line in output.splitlines():
            if not line.startswith("DRC_NEGATIVE_VIOLATION "):
                continue
            encoded, coords = line[len("DRC_NEGATIVE_VIOLATION "):].split(" ", 1)
            message = base64.b64decode(encoded, validate=True).decode("utf-8")
            box = [int(v) for v in coords.split(",")]
            if len(box) != 4:
                raise ValueError("non-rectangle Magic DRC record")
            violations.append({"message": message, "reason_id": reason_id(message),
                               "internal_box": box})
    except (ValueError, UnicodeError) as error:
        return {"valid": False, "error": str(error), "log": str(log.resolve().relative_to(ROOT))}
    def marker(name: str) -> str | None:
        prefix = "DRC_NEGATIVE_" + name + " "
        return next((line[len(prefix):] for line in output.splitlines()
                     if line.startswith(prefix)), None)
    errors = []
    if run.returncode != 0:
        errors.append(f"Magic return code {run.returncode}")
    if output.count("DRC_NEGATIVE_BEGIN") != 1 or output.count("DRC_NEGATIVE_END") != 1:
        errors.append("incomplete Magic execution")
    if marker("TECH") != variant:
        errors.append(f"wrong technology {marker('TECH')!r}")
    if marker("LOADED") != top:
        errors.append(f"wrong loaded cell {marker('LOADED')!r}")
    if marker("STYLE") != "drc(full)":
        errors.append(f"wrong DRC style {marker('STYLE')!r}")
    try:
        scale_text = marker("SCALE")
        if scale_text is None:
            raise ValueError("missing scale")
        nm = internal_nm(scale_text)
        for record in violations:
            record["box_nm"] = [str(v * nm) for v in record["internal_box"]]
    except (ValueError, ArithmeticError) as error:
        errors.append(str(error))
    count_text = marker("RECTANGLE_TOTAL")
    count = int(count_text) if count_text is not None and count_text.isdigit() else None
    if count != len(violations):
        errors.append(f"record count {count!r} != {len(violations)}")
    total_text = marker("REASON_TOTAL")
    total = int(total_text) if total_text is not None and total_text.isdigit() else None
    if total is None or total < count:
        errors.append(f"invalid DRC total {total!r}")
    if any(record["reason_id"] is None for record in violations):
        errors.append("unidentifiable Magic reason")
    return {"valid": not errors, "errors": errors, "returncode": run.returncode,
            "technology": marker("TECH"), "loaded_cell": marker("LOADED"),
            "drc_style": marker("STYLE"), "extent_internal": marker("EXTENT"),
            "query_box_internal": marker("QUERY_BOX"),
            "magic_reason_total": total, "drc_count": count,
            "cif_scale_um_per_internal_unit_printed": scale_text,
            "violations": violations, "log": str(log.resolve().relative_to(ROOT)),
            "log_sha256": sha256(output.encode("utf-8")),
            "magic_version": next((line for line in output.splitlines()
                                   if line.startswith("Magic ")), None)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=FAMILIES, required=True)
    parser.add_argument("--pdk-root", type=Path,
                        default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--log-dir", type=Path, required=True)
    parser.add_argument("--fresh", action="store_true",
                        help="require fresh Magic; without this a valid cached Magic row is reused")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "oracle"))
    import compare_cell_drc as production
    cases = json.loads((HERE / "MANIFEST.json").read_text(encoding="utf-8"))["fixtures"]
    cases = [case for case in cases if case["family"] == args.family]
    cached = {}
    if args.output.is_file() and not args.fresh:
        cached = {row["fixture_id"]: row for row in json.loads(args.output.read_text())["fixtures"]}
    deck = production.deck_for(args.family)
    from environment import INSTALLED, variant_root
    pdk_variant = variant_root(args.pdk_root, args.family)
    magic_drc = pdk_variant / "libs.tech/magic" / (INSTALLED[args.family]["variant"] + "-drc.tech")
    magic_tech = pdk_variant / "libs.tech/magic" / (INSTALLED[args.family]["variant"] + ".tech")
    rows = []
    with tempfile.TemporaryDirectory(prefix="drc-negative-") as temp:
        for case in cases:
            path = HERE / case["gds"]
            payload = path.read_bytes()
            if sha256(payload) != case["gds_sha256"]:
                raise ValueError(f"GDS digest mismatch: {case['fixture_id']}")
            pijl = production.ours(args.pdk_root, args.family, case["top"], deck, gds=path)
            old = cached.get(case["fixture_id"], {}).get("magic")
            if old and old.get("gds_sha256") == case["gds_sha256"] and old.get("valid"):
                observed = dict(old)
                observed["cache"] = "reused immutable-geometry Magic observation"
            else:
                observed = magic(path, case["top"], args.family, args.pdk_root,
                                 Path(temp), args.log_dir / (case["top"] + ".magic.log"))
                observed["gds_sha256"] = case["gds_sha256"]
                observed["cache"] = "fresh Magic observation"
            pijl_rules = Counter(v["rule"] for v in pijl.get("violations", []))
            magic_rules = Counter(v["reason_id"] for v in observed.get("violations", []))
            passed = (pijl.get("valid") is True and observed.get("valid") is True
                      and pijl_rules == Counter({case["rule"]: 1})
                      and magic_rules == Counter({case["source_rule"]: 1}))
            rows.append({"fixture_id": case["fixture_id"], "family": args.family,
                         "gds": case["gds"], "gds_sha256": case["gds_sha256"],
                         "intended_pijl_rule": case["rule"],
                         "intended_magic_source_rule": case["source_rule"],
                         "pijl": {"valid": pijl.get("valid"), "by_rule": dict(sorted(pijl_rules.items())),
                                  "violations": pijl.get("violations", []), "error": pijl.get("error")},
                         "magic": observed, "magic_by_rule": dict(sorted(magic_rules.items())),
                         "passed": passed})
    report = {"schema": "pijl-silicon-drc-negative-evidence/1",
              "evidence_only": True, "proctor_signoff": False,
              "family": args.family, "fixture_count": len(rows),
              "passed": bool(rows) and all(row["passed"] for row in rows),
              "pdk_root": str(args.pdk_root.resolve()),
              "installed_pdk": {"family": args.family,
                                "variant": INSTALLED[args.family]["variant"],
                                "lock_hash": INSTALLED[args.family]["hash"],
                                "magic_drc_sha256": sha256(magic_drc.read_bytes()),
                                "magic_tech_sha256": sha256(magic_tech.read_bytes())},
              "deck": {"name": deck.name or args.family + ".curated.core",
                       f"{args.family}.py_sha256": sha256((ROOT / f"src/pijl_silicon/drc/{args.family.replace('-', '_')}.py").read_bytes())},
              "fixtures": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"family": args.family, "fixtures": len(rows),
                      "passed": report["passed"], "output": str(args.output)}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
