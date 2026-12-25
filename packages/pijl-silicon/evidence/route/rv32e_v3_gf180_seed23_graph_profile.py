"""Bounded physical graph/grid initialization profile for signed RV32E v3.

Evidence-only driver.  It executes public source initialization in production
order and stops before _route_once or any routing call.  Every phase is
flushed with wall time, cardinalities, and its own cProfile leaders.
"""
from __future__ import annotations

import cProfile
import hashlib
import json
from pathlib import Path
import pstats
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
    output = Path(sys.argv[1])
    output.parent.mkdir(parents=True, exist_ok=True)
    stream = output.open("w", encoding="utf-8", newline="\n")
    started = time.monotonic()

    def emit(phase: str, **values: object) -> None:
        row = {"phase": phase, "elapsed_s": time.monotonic() - started, **values}
        stream.write(json.dumps(row, sort_keys=True) + "\n")
        stream.flush()
        print(json.dumps(row, sort_keys=True), flush=True)

    def measured(phase: str, function, **counts: object):
        tick = time.monotonic()
        profiler = cProfile.Profile()
        profiler.enable()
        result = function()
        profiler.disable()
        seconds = time.monotonic() - tick
        stats = pstats.Stats(profiler)
        leaders = sorted(stats.stats.items(), key=lambda item: (-item[1][3], item[0]))[:15]
        emit(phase, seconds=seconds,
             profile=[{"function": f"{key[0]}:{key[1]}({key[2]})",
                       "primitive_calls": value[0], "calls": value[1],
                       "total_s": value[2], "cumulative_s": value[3]}
                      for key, value in leaders], **counts)
        return result

    placed = DEFAULT_PLACED.resolve()
    identity = {
        "placed": str(placed), "placed_bytes": placed.stat().st_size,
        "placed_sha256": sha256(placed),
        "generic_sha256": sha256(ROOT / "designs/rv32e/v3/generic.json"),
        "macro_sha256": sha256(ROOT / "designs/rv32e/v3/macro.json"),
        "manifest_sha256": sha256(ROOT / "designs/manifest.json"),
        "git_sha": "589a1fde80",
    }
    assert identity["placed_sha256"] == EXPECTED_PLACED, identity
    assert identity["generic_sha256"] == EXPECTED_GENERIC, identity
    assert identity["macro_sha256"] == EXPECTED_MACRO, identity
    emit("identity-verified", **identity)
    sys.path.insert(0, str(ROOT / "src"))
    from importlib import import_module
    from pijl_silicon import pdk
    import pijl_silicon.route as routing
    from pijl_silicon.route.geometry import (macro_geometry, pin_access,
        physical_pin_geometry, source_access_geometry)
    from pijl_silicon.route.supplies import explicit_supply_nets, reject_supply_shorts
    def_io = import_module("pijl_silicon.io.def")

    process = pdk.load("gf180mcu")
    document = measured("def-read", lambda: def_io.read(placed))
    emit("def-counts", components=len(document.components), nets=len(document.nets),
         pins=len(document.pins), units=document.units_per_micron, die_area=list(document.die_area))
    layers = measured("layer-model", lambda: routing._layer_models(process))
    macros = measured("macro-model", lambda: routing._macro_geometry(process), macros=None)
    layer_names = {layer.name: layer.index for layer in layers}
    geometry = measured("macro-geometry-before-supplies",
                        lambda: macro_geometry(document, macros, layer_names))
    emit("macro-geometry-before-supplies-counts", pin_keys=len(geometry.pins),
         pin_rectangles=sum(map(len, geometry.pins.values())),
         blocker_layers=len(geometry.blockers),
         blocker_rectangles=sum(map(len, geometry.blockers.values())))
    witnesses = measured("source-access-geometry",
                         lambda: source_access_geometry(process, document, macros, layers),
                         witnesses=None)
    physical_pins = measured("physical-pin-geometry",
        lambda: physical_pin_geometry(document, macros, layers, witnesses))
    emit("physical-pin-count", physical_pins=len(physical_pins))
    document = measured("explicit-supplies",
                        lambda: explicit_supply_nets(document, macros, layers))
    emit("explicit-supply-counts", nets=len(document.nets), pins=len(document.pins),
         supply_connections={net.name: len(net.connections) for net in document.nets
                             if net.name in {"VDD", "VSS"}})
    geometry = measured("macro-geometry-after-supplies",
                        lambda: macro_geometry(document, macros, layer_names))
    measured("supply-short-rejection",
             lambda: reject_supply_shorts(document, macros, layers))

    # Continue the exact pre-routing production sequence after rejection.
    pin_rects = geometry.pins
    def make_blockers():
        return {i: [routing.RouteBox(*box) for box in values]
                for i, values in geometry.blockers.items()}
    blockers = measured("blocker-box-construction", make_blockers)
    emit("blocker-box-count", blocker_boxes=sum(map(len, blockers.values())))
    def make_terminal_nets():
        terminal_nets = {}
        for routed_net in document.nets:
            for terminal in routed_net.connections:
                previous = terminal_nets.get(terminal)
                if previous is not None and previous != routed_net.name:
                    raise routing.RouteError(
                        f"terminal {terminal} belongs to nets {previous} and {routed_net.name}")
                terminal_nets[terminal] = routed_net.name
        for net in document.nets:
            for terminal in net.connections:
                terminal_nets[terminal] = net.name
        return terminal_nets
    terminal_nets = measured("terminal-net-map", make_terminal_nets)
    emit("terminal-net-count", terminals=len(terminal_nets))
    def add_pin_blockers():
        for key, rects in pin_rects.items():
            for layer, box in rects:
                blockers.setdefault(layer, []).append(
                    routing.RouteBox(*box, terminal_nets.get(key), layer))
        return blockers
    blockers = measured("pin-blocker-augmentation", add_pin_blockers)
    emit("pin-blocker-count", blocker_boxes=sum(map(len, blockers.values())))
    accesses = measured("pin-access-grid", lambda: {
        key: pin_access(rects, layers, document.units_per_micron, routing.Point)
        for key, rects in pin_rects.items()})
    emit("pin-access-grid-count", pin_keys=len(accesses),
         access_points=sum(map(len, accesses.values())))
    def replace_witnesses():
        for key, value in tuple(accesses.items()):
            layer_names_by_index = {index: layers[index].name
                                    for index, _box in pin_rects.get(key, ())}
            local = {layer: (point, box)
                     for (instance, pin, layer), (point, box) in witnesses.items()
                     if (instance, pin) == key}
            if local:
                corrected = [routing.PinAccess(routing.Point(layer_index, *point), box)
                             for layer_index, layer_name in layer_names_by_index.items()
                             for name, (point, box) in local.items() if name == layer_name]
                other = [access for access in value
                         if layers[access.point.layer].name not in local]
                accesses[key] = tuple(sorted(other + corrected, key=lambda item: item.point))
        return accesses
    accesses = measured("source-witness-access-replacement", replace_witnesses)
    pin_points = measured("pin-point-map", lambda: {
        key: [access.point for access in value] for key, value in accesses.items() if value})
    emit("pin-point-count", pin_keys=len(pin_points), points=sum(map(len, pin_points.values())))
    def top_pin_geometry():
        top_rects = {}
        for pin in document.pins:
            point, rect = routing._top_pin_geometry(pin, layers, document.units_per_micron)
            key = ("PIN", pin.name)
            pin_points[key] = [point]
            top_rects[key] = [(point.layer, rect)]
            blockers.setdefault(point.layer, []).append(
                routing.RouteBox(*rect, terminal_nets.get(key), point.layer))
        return top_rects
    top_rects = measured("top-pin-grid-geometry", top_pin_geometry)
    emit("top-pin-grid-count", top_pins=len(top_rects),
         blocker_boxes=sum(map(len, blockers.values())))
    via_defs = measured("via-models", lambda: routing._via_models(process, layers))
    emit("finished", outcome="physical graph/grid initialization returned; no routing attempted",
         via_models=len(via_defs), final_pin_point_keys=len(pin_points))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
