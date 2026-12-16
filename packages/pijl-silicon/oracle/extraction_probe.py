#!/usr/bin/env python3
"""Compare Magic and pijl-silicon extraction on one installed GF180 cell.

This is execution evidence, not a frozen fixture or stage sign-off.  Magic
and our extractor are separate programs.  The comparator retains device
model, ordered terminals, and W/L and never turns missing execution into
agreement.  Run with ``PYTHONPATH=packages/pijl-silicon/src``.
"""
from __future__ import annotations
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any

try:
    from environment import INSTALLED, variant_root
except ImportError:
    from .environment import INSTALLED, variant_root


def parse_spice(text: str, top: str) -> dict[str, Any]:
    """Parse the deliberately simple subcircuit records emitted by either tool."""
    lines = []
    for raw in text.splitlines():
        if raw.startswith("*") or not raw.strip():
            continue
        if lines and raw.startswith("+"):
            lines[-1] += " " + raw[1:].strip()
        else:
            lines.append(raw.strip())
    in_top = False
    devices = []
    ports = None
    for line in lines:
        fields = line.split()
        if not fields:
            continue
        if fields[0].lower() == ".subckt" and len(fields) > 1 and fields[1] == top:
            in_top = True
            ports = fields[2:]
        elif in_top and fields[0].lower() == ".ends":
            in_top = False
        elif in_top and re.match(r"[xXmM]", fields[0]) and len(fields) >= 6:
            model_index = 5 if fields[0].lower().startswith("x") else 4
            # Some SPICE MOS records omit an explicit model before key/value
            # parameters; reject rather than guessing at their terminals.
            if len(fields) <= model_index or "=" in fields[model_index]:
                continue
            model = fields[model_index]
            terminals = fields[1:model_index]
            params = {}
            for token in fields[model_index + 1:]:
                if "=" in token:
                    key, value = token.split("=", 1)
                    params[key.lower()] = value.lower()
            def microns(key):
                value = params.get(key)
                if value is None:
                    return None
                match = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)([um]?)", value)
                if not match:
                    return {"unparsed": value}
                number = float(match[1])
                return number * (1.0 if match[2] == "u" else 0.001 if match[2] == "m" else 1e-6)
            devices.append({"name": fields[0], "model": model,
                            "terminals": terminals, "w_um": microns("w"), "l_um": microns("l")})
    return {"ports": ports, "devices": devices}


def magic_extract(root: Path, top: str, work: Path) -> tuple[dict[str, Any], str]:
    item = INSTALLED["gf180mcu"]
    variant = variant_root(root, "gf180mcu")
    rc = variant / "libs.tech/magic/gf180mcuA.magicrc"
    gds = variant / "libs.ref" / item["library"] / "gds" / (item["library"] + ".gds")
    output = work / "magic.spice"
    script = (f"gds read {{{gds}}}\nload {{{top}}}\nextract all\next2spice lvs\n"
              f"ext2spice -o {{{output}}}\nquit -noprompt\n")
    env = {**os.environ, "PDK_ROOT": str(variant.parent)}
    run = subprocess.run(["magic", "-dnull", "-noconsole", "-rcfile", str(rc)],
                         input=script, cwd=work, env=env, text=True, capture_output=True,
                         timeout=180, check=False)
    text = output.read_text(errors="replace") if output.is_file() else ""
    record = {"returncode": run.returncode, "exists": output.is_file(),
              "finished": "exttospice finished." in run.stdout + run.stderr,
              "parsed": parse_spice(text, top), "output_tail": (run.stdout + run.stderr)[-8000:]}
    return record, text


def ours(root: Path, top: str) -> dict[str, Any]:
    from pijl_silicon import pdk
    from pijl_silicon.extract import extract
    process = pdk.load("gf180mcu", root=root)
    try:
        result = extract(process.cell_gds_path, process, top=top)
        return {"valid": True, "parsed": parse_spice(result.spice(), top),
                "devices": [asdict(device) for device in result.devices]}
    except Exception as error:
        return {"valid": False, "error": f"{type(error).__name__}: {error}", "parsed": None}


def compare(root: Path, top: str) -> dict[str, Any]:
    report = {"schema": "pijl-silicon-extraction-agreement/1", "pdk": "gf180mcu", "cell": top,
              "scope": "device model, ordered connectivity and W/L; parasitics excluded and remain unimplemented"}
    with tempfile.TemporaryDirectory(prefix="pijl-extract-oracle-") as temporary:
        magic, _ = magic_extract(root, top, Path(temporary))
    own = ours(root, top)
    a = [d for d in magic["parsed"]["devices"] if "fet" in d["model"].lower()]
    b = [d for d in (own["parsed"] or {}).get("devices", []) if "fet" in d["model"].lower()]
    mismatches = []
    if len(a) != len(b):
        mismatches.append(f"device count Magic={len(a)} ours={len(b)}")
    for index, (left, right) in enumerate(zip(a, b)):
        for key in ("model", "terminals", "w_um", "l_um"):
            if left[key] != right[key]:
                mismatches.append(f"device {index} {key}: Magic={left[key]!r} ours={right[key]!r}")
    # Magic may canonicalize drain/source order; report it rather than hiding it.
    magic_valid = magic["returncode"] == 0 and magic["exists"] and magic["finished"] and magic["parsed"]["ports"] is not None
    report.update(magic=magic, ours=own, magic_valid=magic_valid,
                  ours_valid=own["valid"] and own["parsed"]["ports"] is not None,
                  mismatches=mismatches, agree=magic_valid and own["valid"] and not mismatches)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cell", nargs="?", default="gf180mcu_fd_sc_mcu7t5v0__inv_1")
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = compare(args.pdk_root.resolve(), args.cell)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(text)
    else:
        print(text, end="")
    return 0 if report["agree"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
