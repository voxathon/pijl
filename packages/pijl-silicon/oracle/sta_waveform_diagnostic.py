#!/usr/bin/env python3
"""Non-control OQ-017 waveform diagnostics; never emits agreement/pass/freeze.

These experiments import only the independent ngspice reference, not candidate
STA code. The official comparator, tolerances, source decks and installed PDK
stay unchanged. Results are execution evidence, not a fixture or foundry model
correction.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any

try:
    import sta_ngspice
except ImportError:
    from . import sta_ngspice


def control_deck(deck: str, kind: str, output_transition: str,
                 name: str) -> str:
    """Change one named condition; ``nominal`` is byte-for-byte identity."""
    if name == "nominal":
        return deck
    if name == "no-uic":
        if kind != "dffnq":
            raise ValueError("no-uic is a dffnq control")
        return deck.replace(" 0.5p uic", " 0.5p")
    if name == "temp25":
        return deck.replace("VDD vdd 0 1.8", ".temp 25\nVDD vdd 0 1.8", 1)
    fractions = {"slew10_90": 0.8, "slew0_100": 1.0}
    if name not in fractions or kind != "clkinv":
        raise ValueError(f"unknown {kind} control {name!r}")
    ramp = 40e-12 / fractions[name]
    midpoint = 150e-12
    initial, final = ((sta_ngspice.VDD, 0.0) if output_transition == "rise"
                      else (0.0, sta_ngspice.VDD))
    points = [(0.0, initial), (midpoint-ramp/2, initial),
              (midpoint+ramp/2, final), (3e-9, final)]
    pwl = " ".join(f"{time:.17g} {voltage:.17g}" for time, voltage in points)
    return re.sub(r"^VIN .*$", f"VIN i 0 PWL({pwl})", deck,
                  count=1, flags=re.MULTILINE)


def measure_fixed_launch(rows: list[tuple[float, ...]], kind: str,
                         output_transition: str) -> dict[str, float]:
    """Measure output relative to the known 150 ps input 50% crossing."""
    spec = sta_ngspice.SPECS[kind]
    launch = 150e-12
    input_threshold = 0.5 * sta_ngspice.VDD
    select = min if output_transition == "rise" else max
    output_50 = select(t for t in sta_ngspice.crossings(
        rows, 2, input_threshold) if t >= launch)
    output_30 = select(t for t in sta_ngspice.crossings(
        rows, 2, 0.3 * sta_ngspice.VDD) if t >= launch)
    output_70 = select(t for t in sta_ngspice.crossings(
        rows, 2, 0.7 * sta_ngspice.VDD) if t >= launch)
    return {"input_50_s": launch, "output_50_s": output_50,
            "delay_s": output_50-launch,
            "output_slew_s": abs(output_70-output_30)*0.5}


def _run(root: Path, deck: str, kind: str, directory: Path) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=True)
    waveform = directory / "waveform.dat"
    spec = sta_ngspice.SPECS[kind]
    lines = deck.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("wrdata "):
            lines[index] = (f"wrdata {waveform} v({spec['input_node']}) "
                            f"v({spec['output_node']})")
    path = directory / "deck.cir"
    path.write_text("\n".join(lines) + "\n")
    process = subprocess.run(
        ["ngspice", "-b", str(path)],
        cwd=sta_ngspice.variant_root(root, "gf180mcu") / "libs.tech/ngspice",
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120,
    )
    (directory / "ngspice.stdout.txt").write_text(process.stdout)
    if process.returncode != 0:
        raise RuntimeError(f"{directory.name}: ngspice failed")
    return {"waveform": waveform}


def controlled_experiments(root: Path, evidence: Path) -> dict[str, Any]:
    """Run bounded source-shape, temperature and DFF initialization controls."""
    evidence.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "schema": "pijl-silicon-sta-waveform-diagnostic/1",
        "agreement_checked": False, "experiments": {},
    }
    cases = [("clkinv", "rise", "nominal"),
             ("clkinv", "rise", "slew10_90"),
             ("clkinv", "rise", "slew0_100"),
             ("clkinv", "rise", "temp25"),
             ("dffnq", "rise", "nominal"), ("dffnq", "rise", "no-uic"),
             ("dffnq", "fall", "nominal"), ("dffnq", "fall", "no-uic")]
    for kind, transition, name in cases:
        label = f"{kind}-{transition}-{name}"
        original = sta_ngspice.make_deck(
            root, kind, transition, evidence / "unused")
        deck = control_deck(original, kind, transition, name)
        run = _run(root, deck, kind, evidence / label)
        measured = sta_ngspice.measure(
            sta_ngspice.read_waveform(run["waveform"]), kind, transition)
        result["experiments"][label] = {
            "delay_s": measured["delay_s"],
            "output_slew_s": measured["output_slew_s"],
        }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk-root", type=Path,
                        default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    result = controlled_experiments(args.pdk_root, args.evidence_dir)
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
