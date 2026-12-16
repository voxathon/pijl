#!/usr/bin/env python3
"""Independent ngspice truth tables for installed real GF180 NAND2/inverters.

Uses the installed foundry SPICE cell subcircuits and model libraries, plus all
six supplied IHP OSDI libraries in .control before op.  A result requires real
DC voltages; zero process status or an unknown model never passes.  This is
tool/PDK/model execution evidence, not a frozen fixture or STA agreement.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from environment import INSTALLED, variant_root
from ngspice_probe import SPECS

CELL = {
    "gf180mcu": ("gf180mcu_fd_sc_mcu7t5v0__nand2_1", ("A1", "A2"), "ZN", 1.8),
    "sky130": ("sky130_fd_sc_hd__clkinv_1", ("A",), "Y", 1.8),
    "ihp-sg13g2": ("sg13g2_inv_1", ("A",), "Q", 1.2),
}
OSDI = ("psp103", "psp103_nqs", "r3_cmc", "mosvar", "cap_cmomi", "cap_cmomf")


def make_deck(root: Path, family: str, root_osdi: Path = Path("/opt/ihp-osdi")) -> tuple[str, list[dict]]:
    item = INSTALLED[family]
    variant = variant_root(root, family)
    cell, inputs, output, vdd = CELL[family]
    spec = SPECS[family]
    dut = {
        "gf180mcu": f"XDUT A1 A2 ZN VDD VNW VPW VSS {cell}",
        "sky130": f"XDUT A VSS VSS VDD VDD {output} {cell}",
        "ihp-sg13g2": f"XDUT {output} A VDD VSS {cell}",
    }[family]
    lines = [f"* pijl-silicon independent truth table {family} {cell}"]
    lines += [f".include {variant / rel}" for rel in spec["models"]]
    lines += [f".lib {variant / rel} {section}" for rel, section in spec["libs"]]
    spi = variant / "libs.ref" / item["library"] / "spice" / (item["library"] + ".spice")
    if not spi.is_file():
        raise FileNotFoundError(spi)
    lines += [f".include {spi}", dut,
              f"VDD VDD 0 {vdd}", "VSS VSS 0 0"]
    if family == "gf180mcu":
        lines += [f"VNW VNW 0 {vdd}", "VPW VPW 0 0"]
    lines += [f"V{pin} {pin} 0 0" for pin in inputs]
    lines += [".control"]
    if family == "ihp-sg13g2":
        paths = [root_osdi / f"{name}.osdi" for name in OSDI]
        missing = [str(path) for path in paths if not path.is_file()]
        if missing:
            raise FileNotFoundError(f"missing IHP OSDI libraries: {missing}")
        lines += [f"pre_osdi {path}" for path in paths]
    vectors = [dict(zip(inputs, bits)) for bits in
               ((0,) * len(inputs),) + tuple((int((i >> k) & 1) for k in range(len(inputs)))
                                                for i in range(2 ** len(inputs)))[1:]]
    # Explicit order for one-input: 0, 1. For NAND2: 00, 10, 01, 11.
    if len(inputs) == 2:
        vectors = [{"A1": 0, "A2": 0}, {"A1": 1, "A2": 0},
                   {"A1": 0, "A2": 1}, {"A1": 1, "A2": 1}]
    for index, vector in enumerate(vectors):
        lines += [f"alter @V{pin}[dc]={vector[pin] * vdd}" for pin in inputs] + ["op",
                  f"echo TRUTH_{index}_BEGIN"] + [f"print v({pin})" for pin in inputs] + \
                 [f"print v({output})", f"echo TRUTH_{index}_END"]
    lines += ["quit", ".endc", ".end"]
    return "\n".join(lines) + "\n", vectors


def parse(output: str, vectors: list[dict], inputs: tuple[str, ...], output_pin: str,
          vdd: float) -> dict:
    blocks = re.findall(r"TRUTH_(\d+)_BEGIN\n(.*?)\nTRUTH_\1_END", output, re.S)
    errors = []
    for marker in ("Error:", "error:", "Unknown model", "Simulation interrupted",
                   "could not find", "aborted"):
        if marker in output:
            errors.append(f"ngspice output contains {marker!r}")
    if len(blocks) != len(vectors):
        errors.append(f"complete result count {len(blocks)} != {len(vectors)}")
    results = []
    for order, (number, block) in enumerate(blocks):
        fields = {}
        for line in block.splitlines():
            m = re.fullmatch(r"\s*v\(([^)]+)\)\s*=\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)\s*", line, re.I)
            if m:
                fields[m[1].lower()] = float(m[2])
        needed = list(inputs) + [output_pin]
        if any(pin.lower() not in fields for pin in needed):
            errors.append(f"missing measured voltages in block {number}: {fields}")
            continue
        vector = vectors[order]
        for pin, bit in vector.items():
            if abs(fields[pin.lower()] - bit * vdd) > 1e-4:
                errors.append(f"input {pin} expected {bit * vdd}, got {fields[pin.lower()]}")
        y = fields[output_pin.lower()]
        logic = 1 if y > 0.9 * vdd else 0 if y < 0.1 * vdd else None
        results.append({"inputs": vector, "output": y, "logic": logic})
    return {"vectors": results, "errors": errors}


def probe(root: Path, family: str, executable: str = "ngspice",
          root_osdi: Path = Path("/opt/ihp-osdi")) -> dict:
    cell, inputs, output_pin, vdd = CELL[family]
    deck, vectors = make_deck(root, family, root_osdi)
    with tempfile.TemporaryDirectory(prefix="pijl-truth-") as d:
        path = Path(d) / "truth.cir"
        path.write_text(deck)
        run = subprocess.run([executable, "-b", str(path)], text=True, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, cwd=d, timeout=240, check=False)
    parsed = parse(run.stdout, vectors, inputs, output_pin, vdd)
    if run.returncode != 0:
        parsed["errors"].append(f"ngspice exit status {run.returncode}")
    result = {"family": family, "cell": cell, "input_pins": list(inputs), "output_pin": output_pin,
              "vdd": vdd, "returncode": run.returncode, "vectors": parsed["vectors"],
              "errors": parsed["errors"], "deck": deck, "output": run.stdout}
    if family == "gf180mcu":
        # 4 vectors, expected NAND order for 00,10,01,11, both rails within 10%.
        expected = [1, 1, 1, 0]
    else:
        expected = [1, 0]
    result["expected_logic"] = expected
    result["passed"] = (run.returncode == 0 and not parsed["errors"] and
                        [v["logic"] for v in parsed["vectors"]] == expected)
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("families", nargs="*", choices=sorted(CELL))
    ap.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    args = ap.parse_args()
    families = args.families or list(CELL)
    results = []
    for family in families:
        try:
            results.append(probe(args.pdk_root.resolve(), family))
        except Exception as exc:
            results.append({"family": family, "passed": False, "error": f"{type(exc).__name__}: {exc}"})
    print(json.dumps(results, indent=2, sort_keys=True))
    return 0 if results and all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
