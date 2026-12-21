"""Bounded phase-local route-initialization profile for signed RV32E v3.

Evidence-only driver: it never invokes negotiated routing or _route_once.
Run from packages/pijl-silicon under an external wall-clock timeout.  Each
completed public initialization phase is flushed as JSON before the next one.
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
DEFAULT_PLACED = ROOT / "evidence/route/rv32e_v3_gf180_seed23_run197e/placed.def"
EXPECTED_PLACED = "320d39e995f646bb7f9e71f4ec6b5567caabd876db7a5509e0bfc7caecec6bad"
EXPECTED_GENERIC = "49735e8d45a121e56fa00539d45bbecd1ef06a09fee1303c24f6ffed399d7784"
EXPECTED_MACRO = "7f98a4fbc23719456ecbfdc7924f7cd713f09dc12f72bd091cb624149a868fec"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--placed", type=Path, default=DEFAULT_PLACED)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    stream = args.output.open("w", encoding="utf-8", newline="\n")
    started = time.monotonic()

    def emit(phase: str, **values: object) -> None:
        row = {"phase": phase, "elapsed_s": time.monotonic() - started, **values}
        stream.write(json.dumps(row, sort_keys=True) + "\n")
        stream.flush()
        print(json.dumps(row, sort_keys=True), flush=True)

    placed = args.placed.resolve()
    identity = {
        "placed": str(placed), "placed_bytes": placed.stat().st_size,
        "placed_sha256": sha256(placed),
        "generic_sha256": sha256(ROOT / "designs/rv32e/v3/generic.json"),
        "macro_sha256": sha256(ROOT / "designs/rv32e/v3/macro.json"),
        "manifest_sha256": sha256(ROOT / "designs/manifest.json"),
    }
    assert identity["placed_sha256"] == EXPECTED_PLACED, identity
    assert identity["generic_sha256"] == EXPECTED_GENERIC, identity
    assert identity["macro_sha256"] == EXPECTED_MACRO, identity
    emit("identity-verified", **identity)
    sys.path.insert(0, str(ROOT / "src"))
    from importlib import import_module
    from pijl_silicon import pdk
    import pijl_silicon.route as routing
    from pijl_silicon.route.supplies import explicit_supply_nets, reject_supply_shorts
    def_io = import_module("pijl_silicon.io.def")

    process = pdk.load("gf180mcu")
    tick = time.monotonic()
    document = def_io.read(placed)
    emit("def-read", seconds=time.monotonic() - tick, components=len(document.components),
         nets=len(document.nets), pins=len(document.pins), units=document.units_per_micron,
         die_area=list(document.die_area))
    tick = time.monotonic()
    layers = routing._layer_models(process)
    emit("layer-model", seconds=time.monotonic() - tick,
         layers=[{"name": layer.name, "index": layer.index} for layer in layers])
    tick = time.monotonic()
    macros = routing._macro_geometry(process)
    emit("macro-model", seconds=time.monotonic() - tick, macros=len(macros))
    tick = time.monotonic()
    cache = {}
    document = explicit_supply_nets(document, macros, layers, cache=cache)
    emit("explicit-supplies", seconds=time.monotonic() - tick,
         nets=len(document.nets), pins=len(document.pins),
         supply_connections={net.name: len(net.connections) for net in document.nets
                             if net.name in {"VDD", "VSS"}})
    emit("supply-short-rejection-start")
    tick = time.monotonic()
    reject_supply_shorts(document, macros, layers, cache=cache)
    emit("supply-short-rejection-return", seconds=time.monotonic() - tick)
    emit("finished", outcome="initialization-phases-returned; no route attempted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
