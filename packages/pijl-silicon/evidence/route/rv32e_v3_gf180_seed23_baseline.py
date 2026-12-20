"""Bounded signed-RV32E-v3 GF180 place->route evidence driver.

This is an evidence harness, not a benchmark/score runner.  It deliberately
uses only public placement and routing entry points.  Run from the package
root with an explicit output directory and external wall-clock timeout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback


ROOT = Path(__file__).resolve().parents[2]
GENERIC = ROOT / "designs/rv32e/v3/generic.json"
MACRO = ROOT / "designs/rv32e/v3/macro.json"
MANIFEST = ROOT / "designs/manifest.json"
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
    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--iterations", type=int, default=1)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT / "src"))

    import numpy  # noqa: F401 -- record the actual numerical dependency.
    import scipy  # noqa: F401 -- placement requires scipy at runtime.
    from pijl_silicon import pdk
    from pijl_silicon.place import place
    import pijl_silicon.route as route_module
    from pijl_silicon.route import route
    import pijl_silicon.route.negotiate as negotiated

    started = time.monotonic()
    status_path = out / "status.json"
    ledger_path = out / "iterations.jsonl"
    calls_path = out / "route-calls.jsonl"
    for path in (ledger_path, calls_path):
        path.write_text("", encoding="utf-8")

    def append(path: Path, value: dict) -> None:
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(value, sort_keys=True) + "\n")
            stream.flush()

    def status(phase: str, **values) -> None:
        payload = {"phase": phase, "elapsed_s": time.monotonic() - started,
                   **values}
        temporary = status_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
        os.replace(temporary, status_path)
        print(json.dumps(payload, sort_keys=True), flush=True)

    identity = {
        "generic": str(GENERIC.relative_to(ROOT)),
        "generic_sha256": sha256(GENERIC),
        "macro": str(MACRO.relative_to(ROOT)),
        "macro_sha256": sha256(MACRO),
        "manifest_sha256": sha256(MANIFEST),
    }
    assert identity["generic_sha256"] == EXPECTED_GENERIC, identity
    assert identity["macro_sha256"] == EXPECTED_MACRO, identity
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    rows = [row for row in manifest["designs"] if row.get("name") == "rv32e"]
    assert len(rows) == 1
    row = rows[0]
    assert row["version"] == 3
    assert row["generic_netlist_sha256"] == EXPECTED_GENERIC
    assert row["macro_sha256"] == EXPECTED_MACRO
    assert row["artifacts"] == {"generic_netlist": "rv32e/v3/generic.json",
                                "macro": "rv32e/v3/macro.json"}
    source = json.loads(GENERIC.read_text(encoding="utf-8"))
    assert source["name"] == "rv32e" and source["version"] == 1
    assert len(source["cells"]) == 17934
    assert len(source["nets"]) == 26627
    status("identity-verified", identity=identity, logical_cells=len(source["cells"]),
           logical_nets=len(source["nets"]), seed=args.seed,
           negotiated_iterations=args.iterations)

    process = pdk.load("gf180mcu")
    place_started = time.monotonic()
    placed = place(process, source, seed=args.seed, iterations=0)
    place_seconds = time.monotonic() - place_started
    placed_path = out / "placed.def"
    placed.write_def(placed_path)
    placement_path = out / "placement.json"
    placement_path.write_text(placed.dumps_json(), encoding="utf-8", newline="\n")
    placement_metrics = placed.to_dict()["validity"]
    status("placed", place_seconds=place_seconds,
           placed_def=str(placed_path), placed_def_bytes=placed_path.stat().st_size,
           placed_def_sha256=sha256(placed_path),
           placement_json_sha256=sha256(placement_path),
           expanded_cells=len(placed.cells), def_nets=len(placed.nets),
           die_area=list(placed.die_area), placement_validity=placement_metrics)

    # Observation only: count calls carrying the exact final candidate set.
    # The wrapped production function and every argument remain unchanged.
    original_route_once = route_module._route_once
    call_index = 0

    def observed_route_once(*call_args, **call_kwargs):
        nonlocal call_index
        call_index += 1
        strict = call_kwargs.get("final_candidates") is not None
        entry = {"call": call_index, "kind": "strict-gate" if strict else "candidate",
                 "net": call_kwargs.get("only_net"),
                 "started_elapsed_s": time.monotonic() - started}
        append(calls_path, {**entry, "event": "start"})
        try:
            result = original_route_once(*call_args, **call_kwargs)
        except BaseException as exc:
            append(calls_path, {**entry, "event": "error", "error_type": type(exc).__name__,
                                "error": str(exc), "elapsed_s": time.monotonic() - started})
            raise
        append(calls_path, {**entry, "event": "return",
                            "elapsed_s": time.monotonic() - started})
        return result

    negotiated._route_once = observed_route_once

    def reporter(entry: dict) -> None:
        append(ledger_path, {"elapsed_s": time.monotonic() - started, **entry})
        status("iteration", iteration=entry)

    os.environ["PIJL_NEGOTIATION_NET_LEDGER"] = "1"
    route_started = time.monotonic()
    try:
        result = route(placed_path, process, seed=args.seed, negotiated=True,
                       negotiated_force=True, negotiated_iterations=args.iterations,
                       negotiation_reporter=reporter)
    except BaseException as exc:
        status("route-error", route_seconds=time.monotonic() - route_started,
               error_type=type(exc).__name__, error=str(exc),
               traceback=traceback.format_exc())
        status("finished", outcome="NOT-READY", total_seconds=time.monotonic() - started)
        return 2
    def_path = out / "routed.def"
    json_path = out / "route.json"
    from pijl_silicon.route import route_file  # noqa: F401 -- public adapter exists.
    from importlib import import_module
    def_io = import_module("pijl_silicon.io.def")
    def_io.write(result.document, def_path)
    json_path.write_text(result.json(), encoding="utf-8", newline="\n")
    status("route-returned", route_seconds=time.monotonic() - route_started,
           routed_def_sha256=sha256(def_path), route_json_sha256=sha256(json_path),
           metrics=result.metrics)
    status("finished", outcome="route-returned", total_seconds=time.monotonic() - started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
