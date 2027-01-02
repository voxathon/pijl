"""Per-net detailed-route timing with and without global-route corridors.

Each sampled net is routed alone against the static cell geometry, first
on the whole die and then inside its GCell corridor, so the numbers show
how search cost scales with die size rather than with routing order.

    PYTHONPATH=src python tools/bench_global_route.py --synthetic 24x24 --nets 30
    PDK_ROOT=/opt/pdks PYTHONPATH=src python tools/bench_global_route.py \
        --def evidence/route/_sky130_half_v1_placed.def --pdk sky130 --nets 0

``--nets 0`` routes every net.  ``--synthetic RxC`` needs no installed PDK.
"""
from __future__ import annotations

import argparse
from importlib import import_module
import json
from pathlib import Path
import sys
import tempfile
import time

from pijl_silicon import route as route_pkg

defio = import_module("pijl_silicon.io.def")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--synthetic", help="RxC grid of synthetic cells (no PDK needed)")
    parser.add_argument("--def", dest="def_path", type=Path)
    parser.add_argument("--pdk")
    parser.add_argument("--nets", type=int, default=30)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    if args.synthetic:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
        from _synthetic_route import placed_def, write_pdk
        rows, cols = (int(v) for v in args.synthetic.lower().split("x"))
        pdk = write_pdk(Path(tempfile.mkdtemp(prefix="synpdk-")))
        doc = defio.parse(placed_def(rows, cols, seed=args.seed, max_fanout=2, reach=2))
    else:
        from pijl_silicon.pdk import load
        pdk = load(args.pdk)
        doc = defio.read(args.def_path)
    names = [net.name for net in doc.nets]
    if args.nets:
        step = max(1, len(names) // args.nets)
        names = names[::step][:args.nets]
    # One global pass for the whole design, reused by every per-net call.
    started = time.monotonic()
    global_result = route_pkg._route_once(doc, pdk, global_only=True)
    global_seconds = time.monotonic() - started
    original = route_pkg._global_pass
    route_pkg._global_pass = lambda *a, **k: global_result
    rows = []
    try:
        for name in names:
            row = {"net": name}
            for mode in ("die", "corridor"):
                t = time.monotonic()
                try:
                    result = route_pkg._route_once(doc, pdk, only_net=name,
                                                   global_route=(mode == "corridor"))
                    row[mode] = {"seconds": time.monotonic() - t,
                                 "wirelength": result.metrics["wirelength_dbu"],
                                 "vias": result.metrics["via_count"]}
                    if mode == "corridor":
                        row[mode]["searches"] = result.metrics["corridor_searches"]
                except route_pkg.RouteError as exc:
                    row[mode] = {"seconds": time.monotonic() - t, "error": str(exc)[:120]}
            rows.append(row)
            print(json.dumps(row), flush=True)
    finally:
        route_pkg._global_pass = original
    def total(mode):
        return sum(r[mode]["seconds"] for r in rows)
    both = [r for r in rows if "error" not in r["die"] and "error" not in r["corridor"]]
    summary = {
        "design": doc.design, "pdk": pdk.name, "nets_timed": len(rows),
        "gcells": global_result.stats["gcells"],
        "global_seconds": global_seconds,
        "global_overflow": global_result.stats["overflow"],
        "die_seconds": total("die"), "corridor_seconds": total("corridor"),
        "both_routed": len(both),
        "die_only_failures": sum("error" in r["corridor"] and "error" not in r["die"] for r in rows),
        "corridor_only_failures": sum("error" in r["die"] and "error" not in r["corridor"] for r in rows),
        "wirelength_die": sum(r["die"]["wirelength"] for r in both),
        "wirelength_corridor": sum(r["corridor"]["wirelength"] for r in both),
        "vias_die": sum(r["die"]["vias"] for r in both),
        "vias_corridor": sum(r["corridor"]["vias"] for r in both),
    }
    print(json.dumps(summary, indent=2))
    if args.json:
        args.json.write_text(json.dumps({"summary": summary, "nets": rows}, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
