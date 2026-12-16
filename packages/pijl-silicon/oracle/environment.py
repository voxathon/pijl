#!/usr/bin/env python3
"""Inspect the external oracle environment without importing pijl-silicon.

This is an *inventory*, not a golden fixture. It deliberately reports missing
paths instead of choosing substitutes. The PDK definitions below are limited to
the three real PDKs and the one requested variant of each from BRIEF.md.

Run: python3 packages/pijl-silicon/oracle/environment.py --pdk-root /opt/pdks
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
from typing import Any

FAMILIES = ("gf180mcu", "sky130", "ihp-sg13g2")
# Hashes are recorded here only as a convenience for inspecting this installed
# environment. silicon-core owns the authoritative root pdks.lock.
INSTALLED = {
    "gf180mcu": {
        "ciel_family": "gf180mcu",
        "hash": "354ca965b3ea7bc881dc849e27f00d1e1d7a2376",
        "variant": "gf180mcuA",
        "library": "gf180mcu_fd_sc_mcu7t5v0",
        "models": "gf180mcu_fd_pr",
        "timing": "lib/gf180mcu_fd_sc_mcu7t5v0__tt_025C_1v80.lib",
        "nand": "gf180mcu_fd_sc_mcu7t5v0__nand2_1",
    },
    "sky130": {
        "ciel_family": "sky130",
        "hash": "354ca965b3ea7bc881dc849e27f00d1e1d7a2376",
        "variant": "sky130A",
        "library": "sky130_fd_sc_hd",
        "models": "sky130_fd_pr",
        "timing": "lib/sky130_fd_sc_hd__tt_025C_1v80.lib",
        "nand": "sky130_fd_sc_hd__nand2_1",
    },
    "ihp-sg13g2": {
        "ciel_family": "ihp-sg13",
        "hash": "e73adb4045731ddec21634146d536380057f6a26",
        "variant": "ihp-sg13g2",
        "library": "sg13g2_stdcell",
        "models": "sg13g2_pr",
        "timing": "lib/sg13g2_stdcell_typ_1p20V_25C.lib",
        "nand": "sg13g2_nand2_1",
    },
}


def variant_root(pdk_root: Path, name: str) -> Path:
    item = INSTALLED[name]
    return pdk_root / "ciel" / item["ciel_family"] / "versions" / item["hash"] / item["variant"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def pdk_inventory(root: Path, name: str) -> dict[str, Any]:
    item = INSTALLED[name]
    variant = variant_root(root, name)
    library = variant / "libs.ref" / item["library"]
    magic = variant / "libs.tech" / "magic"
    netgen = variant / "libs.tech" / "netgen"
    paths = {
        "variant": variant,
        "magicrc": magic / f"{item['variant']}.magicrc",
        "magic_tech": magic / f"{item['variant']}.tech",
        "magic_devices": magic / f"{item['variant']}.tcl",
        "magic_drc": magic / f"{item['variant']}-drc.tech",
        "magic_extract": magic / f"{item['variant']}-extract.tech",
        "netgen_setup": netgen / f"{item['variant']}_setup.tcl",
        "cell_gds": library / "gds" / f"{item['library']}.gds",
        "cell_lef": library / "lef" / f"{item['library']}.lef",
        "cell_spice": library / "spice" / f"{item['library']}.spice",
        "typical_lib": library / item["timing"],
        "nand_mag": library / "mag" / f"{item['nand']}.mag",
        "models_dir": variant / "libs.ref" / item["models"],
    }
    # Sky130's non-EF LEF has the library's real name. Keep this lookup generic:
    # if the ordinary name is absent, report that fact rather than selecting a
    # different family or a corner silently.
    details: dict[str, Any] = {}
    for key, path in paths.items():
        entry: dict[str, Any] = {
            "path": str(path),
            "exists": path.exists(),
            "is_file": path.is_file(),
        }
        if path.is_file():
            entry.update(size_bytes=path.stat().st_size, sha256=sha256(path))
        details[key] = entry
    # A missing conventional setup.tcl is noteworthy because a third-party
    # flow may assume it. The actual, variant-named hook is checked separately.
    conventional = netgen / "setup.tcl"
    details["netgen_conventional_setup"] = {
        "path": str(conventional),
        "exists": conventional.exists(),
        "is_file": conventional.is_file(),
    }
    details["netgen_alias"] = {
        "path": str(netgen / "setup.tcl"),
        "required_for_explicit_hook": False,
    }
    return {
        "family": name,
        "ciel_family": item["ciel_family"],
        "installed_hash": item["hash"],
        "variant": item["variant"],
        "library": item["library"],
        "paths": details,
        "missing_required": sorted(
            key for key, entry in details.items()
            if key not in ("netgen_conventional_setup", "netgen_alias")
            and not entry["exists"]
        ),
    }


def find_tools() -> dict[str, Any]:
    # Debian calls this netgen-lvs to avoid an unrelated executable named
    # netgen. We record the executable used and never pretend the bare name is
    # available on PATH.
    candidates = {
        "magic": (os.environ.get("MAGIC"), shutil.which("magic"), "/usr/local/bin/magic"),
        "netgen": (os.environ.get("NETGEN"), shutil.which("netgen-lvs"), "/usr/bin/netgen-lvs", "/usr/lib/netgen/bin/netgen"),
        "ngspice": (os.environ.get("NGSPICE"), shutil.which("ngspice"), "/usr/bin/ngspice"),
        "irsim": (os.environ.get("IRSIM"), shutil.which("irsim"), "/usr/bin/irsim"),
    }
    result: dict[str, Any] = {}
    for name, choices in candidates.items():
        executable = next((str(c) for c in choices if c and Path(c).is_file() and os.access(c, os.X_OK)), None)
        entry: dict[str, Any] = {"executable": executable, "path_lookup": shutil.which("netgen-lvs" if name == "netgen" else name)}
        if executable:
            if name == "magic":
                command = [executable, "-dnull", "-noconsole", "--version"]
            elif name == "ngspice":
                command = [executable, "--version"]
            elif name == "netgen":
                command = [executable, "-batch", "quit"]
            else:
                # IRSIM's wrapper starts Tk without -noconsole. This probe is
                # intentionally only an inventory; functional smoke tests use
                # -noconsole and a command file.
                command = [executable, "-noconsole"]
            try:
                run = subprocess.run(command, input="exit\n", text=True, capture_output=True, timeout=15)
                entry.update(command=command, returncode=run.returncode, output=(run.stdout + run.stderr)[-4000:])
            except (OSError, subprocess.TimeoutExpired) as error:
                entry["error"] = str(error)
        result[name] = entry
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk-root", default=os.environ.get("PDK_ROOT", "/opt/pdks"), help="Ciel's PDK root (contains ciel/)")
    parser.add_argument("--output", type=Path, help="Also write the complete inventory JSON here")
    args = parser.parse_args(argv)
    root = Path(args.pdk_root).expanduser().resolve()
    inventory = {
        "schema": "pijl-silicon-oracle-environment/1",
        "status": "inventory-not-signoff",
        "platform": platform.platform(),
        "python": sys.version,
        "pdk_root": str(root),
        "pdks": [pdk_inventory(root, name) for name in FAMILIES],
        "tools": find_tools(),
    }
    text = json.dumps(inventory, indent=2, sort_keys=True) + "\n"
    print(text, end="")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    missing = [p["family"] for p in inventory["pdks"] if p["missing_required"]]
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
