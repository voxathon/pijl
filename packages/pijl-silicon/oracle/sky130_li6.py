#!/usr/bin/env python3
"""Independent real-Magic regression for the reported sky130 li.6 conflict.

This is a source-probe, not a frozen fixture.  It creates two temporary cells
with explicit Magic *lambda* coordinates: a sub-minimum LI square and a large
LI rectangle.  A metal1 known-error control must fire, otherwise no zero-DRC
result is accepted.  No PDK file is read for writing or modified.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile

from environment import variant_root

MAGICROOT = Path("libs.tech/magic")


def probe(root: Path, cell: str, layer: str, width: int, height: int) -> dict:
    """Paint lambda-unit geometry and return independently parsed Magic why."""
    rc = root / MAGICROOT / "sky130A.magicrc"
    script = (
        "drc style drc(full)\n"
        f"load {cell}\n"
        f"box 0 0 {width} {height}\n"
        f"paint {layer}\n"
        "save\n"
        "select top cell\n"
        "drc check\n"
        "drc catchup\n"
        'puts "PIJL_COUNT=[drc list count total]"\n'
        'puts "PIJL_WHY_BEGIN"\n'
        "foreach item [drc listall why] {puts \"PIJL_WHY=$item\"}\n"
        'puts "PIJL_WHY_END"\n'
        "quit -noprompt\n"
    )
    env = os.environ.copy()
    env["PDK_ROOT"] = str(root.parent)
    run = subprocess.run(
        ["magic", "-dnull", "-noconsole", "-rcfile", str(rc)],
        input=script, text=True, capture_output=True, cwd=root.parent,
        env=env, timeout=120, check=False,
    )
    output = run.stdout + run.stderr
    messages = [line.removeprefix("PIJL_WHY=") for line in output.splitlines()
                if line.startswith("PIJL_WHY=") and not line.startswith("PIJL_WHY={")]
    return {"returncode": run.returncode, "messages": messages,
            "marker_count": output.count("PIJL_WHY_BEGIN"), "output": output}


def run(pdk_root: Path) -> dict:
    root = variant_root(pdk_root, "sky130")
    with tempfile.TemporaryDirectory(prefix="pijl-oq010-") as directory:
        work = Path(directory)
        results = {}
        for name, layer, width, height in (
            ("known_error_metal1", "metal1", 10, 10),
            ("small_li", "li1", 10, 10),
            ("large_li", "li1", 1000, 100),
        ):
            # Magic reads/writes the temporary cell in cwd, never the PDK.
            rc = root / MAGICROOT / "sky130A.magicrc"
            script = (
                "drc style drc(full)\n"
                f"load {name}\nbox 0 0 {width} {height}\npaint {layer}\n"
                "save\nselect top cell\ndrc check\ndrc catchup\n"
                'puts "PIJL_COUNT=[drc list count total]"\n'
                'puts "PIJL_WHY_BEGIN"\n'
                "foreach item [drc listall why] {puts \"PIJL_WHY=$item\"}\n"
                'puts "PIJL_WHY_END"\nquit -noprompt\n'
            )
            env = os.environ.copy()
            env["PDK_ROOT"] = str(root.parent)
            completed = subprocess.run(
                ["magic", "-dnull", "-noconsole", "-rcfile", str(rc)],
                input=script, text=True, capture_output=True, cwd=work,
                env=env, timeout=120, check=False,
            )
            output = completed.stdout + completed.stderr
            messages = [line.removeprefix("PIJL_WHY=") for line in output.splitlines()
                        if line.startswith("PIJL_WHY=") and not line.startswith("PIJL_WHY={")]
            results[name] = {"returncode": completed.returncode,
                             "messages": messages, "marker_count": output.count("PIJL_WHY_BEGIN")}
    return {
        "schema": "pijl-silicon-oq010/1",
        "style": "drc(full)",
        "commands": "paint lambda boxes; save; select top cell; drc check; drc catchup; drc listall why",
        "results": results,
        "valid": all(r["returncode"] == 0 and r["marker_count"] == 1 for r in results.values()),
        "known_error_detected": any("(met1.6)" in m for m in results["known_error_metal1"]["messages"]),
        "li6_detected": any("(li.6)" in m for m in results["small_li"]["messages"]),
        "large_li_clean": not results["large_li"]["messages"],
    }


def main() -> int:
    report = run(Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if all(report[k] for k in ("valid", "known_error_detected", "li6_detected", "large_li_clean")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
