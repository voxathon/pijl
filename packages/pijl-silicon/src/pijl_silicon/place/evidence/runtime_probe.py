"""Externally bounded, read-only timing probe for the public placement path.

This is diagnostic tooling, not a placement implementation or acceptance gate.
It observes existing history, checkpoint, and serialization boundaries without
putting timings into deterministic Placement output.  ``--iterations`` must be
kept small and the caller must impose an external timeout.

With ``--observe-iterations`` the existing checkpoint hook is replaced by a
non-writing observer.  Checkpointing does not consume RNG or change moves, so
this exposes every iteration boundary while avoiding large checkpoint JSON
writes that would otherwise dominate the measurement.  The final placement is
still produced by the unchanged public ``place`` API.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import time

from ...pdk import load
from .. import defout
from .. import engine
from ..model import Placement


def _root() -> Path:
    return Path(__file__).resolve().parents[4]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path, help="existing scalar cell-netlist JSON")
    parser.add_argument("--pdk", default="gf180mcu")
    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--iterations", type=int, default=1)
    parser.add_argument("--observe-iterations", action="store_true")
    parser.add_argument("--serialize", action="store_true",
                        help="also time canonical DEF and JSON serialization")
    args = parser.parse_args(argv)
    if args.iterations < 0:
        parser.error("--iterations must be non-negative")

    started = time.perf_counter()
    last = started
    counts = {"history": 0, "iterations": 0}

    def emit(event, **fields):
        nonlocal last
        now = time.perf_counter()
        record = {"event": event, "elapsed_s": now - started,
                  "delta_s": now - last, **fields}
        last = now
        print(json.dumps(record, sort_keys=True), flush=True)

    source = args.design.resolve()
    design = json.loads(source.read_text(encoding="utf-8"))
    emit("input", source=str(source), sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
         logical_cells=len(design.get("cells", ())), logical_nets=len(design.get("nets", ())))

    original_history = engine._history_entry
    original_checkpoint = engine._write_checkpoint
    original_dumps = defout.dumps

    def history(iteration, placed, value):
        counts["history"] += 1
        inner = time.perf_counter()
        result = original_history(iteration, placed, value)
        emit("history", iteration=iteration, cells=len(placed.cells),
             nets=len(placed.nets), hpwl_2x_dbu=value,
             congestion_s=time.perf_counter() - inner)
        return result

    def checkpoint(directory, state):
        counts["iterations"] += 1
        emit("iteration", completed=state["next_iteration"] - 1,
             next_iteration=state["next_iteration"], history=len(state["history"]))

    def dumps(placement):
        inner = time.perf_counter()
        result = original_dumps(placement)
        emit("def", bytes=len(result.encode("utf-8")),
             sha256=hashlib.sha256(result.encode("utf-8")).hexdigest(),
             serialize_s=time.perf_counter() - inner)
        return result

    engine._history_entry = history
    if args.observe_iterations:
        engine._write_checkpoint = checkpoint
    if args.serialize:
        defout.dumps = dumps
    try:
        options = {}
        if args.observe_iterations:
            # The observer replaces this path; no diagnostic files are written.
            options = {"checkpoint_dir": source.parent / ".runtime-probe-unwritten",
                       "checkpoint_interval": 1}
        result = engine.place(load(args.pdk), design, seed=args.seed,
                              iterations=args.iterations, **options)
        assert isinstance(result, Placement)
        emit("place_returned", cells=len(result.cells), nets=len(result.nets),
             pins=len(result.pins), rows=len(result.rows),
             history=len(result.history), observed_iterations=counts["iterations"],
             valid=result.metrics["validity"]["valid"],
             hpwl_2x_dbu=result.metrics["hpwl_2x_dbu"])
        if args.serialize:
            # Use the public model methods; defout.dumps above observes DEF.
            inner = time.perf_counter()
            canonical_def = result.dumps_def()
            def_elapsed = time.perf_counter() - inner
            inner = time.perf_counter()
            document = result.dumps_json()
            json_elapsed = time.perf_counter() - inner
            emit("serialization_returned", def_s=def_elapsed, json_s=json_elapsed,
                 def_bytes=len(canonical_def.encode("utf-8")),
                 json_bytes=len(document.encode("utf-8")))
    finally:
        engine._history_entry = original_history
        engine._write_checkpoint = original_checkpoint
        defout.dumps = original_dumps
    emit("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
