"""Bounded prefix probe of RV32E supply-short rejection (evidence only).

Does not call route/_route_once/negotiate.  Builds a prefix document from the
exact signed placed DEF so the all-pairs cost can be scaled without waiting for
the full case.  The output is JSON on stdout.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
import time


ROOT = Path(__file__).resolve().parents[2]
PLACED = ROOT / "evidence/route/rv32e_v3_gf180_seed23_run197e/placed.def"
EXPECTED = "320d39e995f646bb7f9e71f4ec6b5567caabd876db7a5509e0bfc7caecec6bad"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prefix", type=int, required=True)
    args = parser.parse_args()
    digest = hashlib.sha256(PLACED.read_bytes()).hexdigest()
    assert digest == EXPECTED
    sys.path.insert(0, str(ROOT / "src"))
    from importlib import import_module
    from pijl_silicon import pdk
    import pijl_silicon.route as routing
    from pijl_silicon.route.supplies import explicit_supply_nets, reject_supply_shorts
    def_io = import_module("pijl_silicon.io.def")
    process = pdk.load("gf180mcu")
    layers = routing._layer_models(process)
    macros = routing._macro_geometry(process)
    tick = time.monotonic()
    doc = def_io.read(PLACED)
    read_s = time.monotonic() - tick
    comps = doc.components
    section = doc.section("COMPONENTS")
    keep = comps[:args.prefix]
    section.statements = [c.statement for c in keep]
    section.count = len(keep)
    tick = time.monotonic()
    supplied = explicit_supply_nets(doc, macros, layers)
    supply_s = time.monotonic() - tick
    tick = time.monotonic()
    outcome = "return"
    message = None
    try:
        reject_supply_shorts(supplied, macros, layers)
    except Exception as exc:
        outcome = type(exc).__name__
        message = str(exc)
    reject_s = time.monotonic() - tick
    print(json.dumps({"prefix": args.prefix, "read_s": read_s,
                      "explicit_supply_s": supply_s, "reject_s": reject_s,
                      "outcome": outcome, "message": message,
                      "placed_sha256": digest}, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
